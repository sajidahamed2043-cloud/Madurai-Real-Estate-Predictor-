"""Offline tests for /api/v1/infrastructure notices queue, manual entry, admin key, and scrape runs."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import app.main as app_main  # noqa: E402
from app.api.routers import infrastructure as infra_router  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.infrastructure.config import LiveScraperConfig  # noqa: E402
from backend.infrastructure.models import NoticeRecord, ReviewStatus, ScrapeRun  # noqa: E402
from backend.infrastructure.review_cli import run_cli  # noqa: E402
from backend.infrastructure.review_service import (  # noqa: E402
    NoticeConflictError,
    NoticeNotFoundError,
    NoticeValidationError,
    approve_notice,
    reject_notice,
)
from backend.infrastructure.sources.live_scraper import LiveScraperNoticeSource  # noqa: E402

FIXTURE_HTML_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "madurai_nic_announcements.html"
)
LISTING_URL = "https://madurai.nic.in/notice_category/announcements/"


def _make_mock_scraper() -> LiveScraperNoticeSource:
    html = FIXTURE_HTML_PATH.read_text(encoding="utf-8")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(204)
        if url == LISTING_URL:
            return httpx.Response(200, text=html)
        return httpx.Response(404)

    cfg = LiveScraperConfig(
        category_urls=(LISTING_URL,),
        min_delay_seconds=0.0,
        extract_pdf_text=False,
    )
    return LiveScraperNoticeSource(
        config=cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch):
    """Isolated in-memory SQLite DB + TestClient with mock live scraper and no admin key by default."""
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.setattr(infra_router.settings, "ADMIN_API_KEY", None)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as seed_db:
        seed_db.add_all(
            [
                Locality(
                    id=2,
                    name="Goripalayam",
                    latitude=9.9315,
                    longitude=78.1310,
                    zone_type="core",
                ),
                Locality(
                    id=7,
                    name="Tallakulam",
                    latitude=9.9365,
                    longitude=78.1345,
                    zone_type="developed",
                ),
            ]
        )
        seed_db.commit()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    test_app = app_main.create_app()
    test_app.dependency_overrides[get_db] = override_get_db
    test_app.dependency_overrides[infra_router.get_live_scraper_factory] = lambda: _make_mock_scraper

    with TestClient(test_app) as client:
        yield client, TestingSessionLocal


# --- 1. review_service typed exceptions & reject-approved guard ---


def test_review_service_typed_exceptions_and_reject_approved_refused(env) -> None:
    _, SessionLocal = env
    with SessionLocal() as db:
        with pytest.raises(NoticeNotFoundError):
            approve_notice(db, 9999)
        with pytest.raises(NoticeNotFoundError):
            reject_notice(db, 9999)

        no_loc = NoticeRecord(
            title="Flyover without locality",
            project_type="flyover",
            status="announced",
            locality_id=None,
            source_name="madurai.nic.in",
            source_url="https://madurai.nic.in/n/no-loc.pdf",
            raw_text="Flyover notice with unresolved locality.",
            confidence=0.4,
            review_status=ReviewStatus.PENDING.value,
            is_sample=False,
        )
        valid_notice = NoticeRecord(
            title="Goripalayam Real Flyover",
            project_type="flyover",
            status="tendered",
            locality_id=2,
            source_name="madurai.nic.in",
            source_url="https://madurai.nic.in/n/real-flyover.pdf",
            raw_text="Tender floated for Goripalayam flyover.",
            confidence=0.9,
            review_status=ReviewStatus.PENDING.value,
            is_sample=False,
        )
        db.add_all([no_loc, valid_notice])
        db.commit()

        with pytest.raises(NoticeValidationError):
            approve_notice(db, no_loc.id)

        approved, project = approve_notice(db, valid_notice.id)
        assert approved.review_status == "approved"
        assert project.is_synthetic is False

        # Deliberate guard: rejecting an already-approved notice is refused (service & CLI)
        with pytest.raises(NoticeConflictError):
            reject_notice(db, valid_notice.id)
        assert run_cli(["reject", str(valid_notice.id)], session=db) == 1
        db.refresh(valid_notice)
        assert valid_notice.review_status == "approved"


# --- 2. Admin key set vs unset ---


def test_admin_key_enforcement_when_set_vs_unset(env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _ = env

    # Unset -> open, admin_key_required=False
    runs_unset = client.get("/api/v1/infrastructure/scrape/runs")
    assert runs_unset.status_code == 200
    assert runs_unset.json()["admin_key_required"] is False

    # Set ADMIN_API_KEY -> 401 when missing or wrong, 201 when valid
    monkeypatch.setenv("ADMIN_API_KEY", "super-secret-admin-key")
    runs_set = client.get("/api/v1/infrastructure/scrape/runs")
    assert runs_set.status_code == 200
    assert runs_set.json()["admin_key_required"] is True

    valid_payload = {
        "title": "Goripalayam Grade Separator Tender",
        "source_url": "https://madurai.nic.in/notices/goripalayam-2026.pdf",
        "source_name": "madurai.nic.in",
        "raw_text": "Official tender floated for four-lane flyover at Goripalayam junction.",
    }
    assert client.post("/api/v1/infrastructure/notices", json=valid_payload).status_code == 401
    assert (
        client.post(
            "/api/v1/infrastructure/notices",
            json=valid_payload,
            headers={"X-Admin-Key": "wrong-key"},
        ).status_code
        == 401
    )
    ok_res = client.post(
        "/api/v1/infrastructure/notices",
        json=valid_payload,
        headers={"X-Admin-Key": "super-secret-admin-key"},
    )
    assert ok_res.status_code == 201


# --- 3. Manual-entry validation matrix & duplicate 409 ---


@pytest.mark.parametrize(
    "bad_overrides",
    [
        {"source_url": "ftp://madurai.nic.in/file.pdf"},
        {"source_url": "javascript:alert(1)"},
        {"source_url": "https://example.madurai.gov.in/notices/sample.pdf"},
        {"source_url": "https://sub.example.invalid/notices/sample.pdf"},
        {"source_url": "http://localhost/notices/local.pdf"},
        {"source_url": "http://127.0.0.1:8001/notices/loopback.pdf"},
        {"source_url": "http://10.0.0.5/notices/private.pdf"},
        {"source_url": "http://192.168.1.20/notices/private.pdf"},
        {"source_url": "http://172.16.0.9/notices/private.pdf"},
        {"title": "Hi"},
        {"raw_text": "Too short"},
        {"locality_id": 9999},
        {"project_type": "spaceship"},
        {"status": "not_a_stage"},
    ],
)
def test_manual_notice_validation_matrix_rejects_invalid_inputs(env, bad_overrides: dict) -> None:
    client, _ = env
    base_payload = {
        "title": "Valid Goripalayam Flyover Notice",
        "source_url": "https://madurai.nic.in/notices/valid-flyover.pdf",
        "source_name": "madurai.nic.in",
        "raw_text": "Official tender floated for flyover construction near Goripalayam junction.",
    }
    base_payload.update(bad_overrides)
    res = client.post("/api/v1/infrastructure/notices", json=base_payload)
    assert res.status_code == 400, f"Expected 400 for {bad_overrides}, got {res.status_code}: {res.text}"


def test_manual_notice_creation_extraction_detail_and_duplicate_409(env) -> None:
    client, _ = env
    long_text = (
        "Official notice for tender floated for four-lane flyover construction near Goripalayam "
        "junction in Madurai. " + ("Details of alignment and schedule. " * 20)
    )
    payload = {
        "title": "Goripalayam Four-Lane Flyover Tender",
        "source_url": "https://madurai.nic.in/notices/goripalayam-flyover-2026.pdf",
        "source_name": "TN Highways Dept",
        "raw_text": long_text,
    }
    create_res = client.post("/api/v1/infrastructure/notices", json=payload)
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    assert created["is_sample"] is False
    assert created["review_status"] == "pending"
    assert created["locality_id"] == 2
    assert created["locality_name"] == "Goripalayam"
    assert created["project_type"] == "flyover"
    assert created["status"] == "tendered"
    assert created["can_approve"] is True
    assert created["approve_block_reason"] is None
    assert len(created["raw_text_preview"]) == 500
    assert created["raw_text"] == long_text.strip()

    # Duplicate (source_url, title) -> 409 Conflict
    dup_res = client.post("/api/v1/infrastructure/notices", json=payload)
    assert dup_res.status_code == 409

    # GET /notices/{id} returns full raw_text; unknown -> 404
    detail_res = client.get(f"/api/v1/infrastructure/notices/{created['id']}")
    assert detail_res.status_code == 200
    assert detail_res.json()["raw_text"] == long_text.strip()
    assert client.get("/api/v1/infrastructure/notices/99999").status_code == 404


# --- 4. List filters, pagination, sample hiding, can_approve / approve_block_reason ---


def test_list_notices_filters_pagination_and_approve_eligibility(env) -> None:
    client, SessionLocal = env
    with SessionLocal() as db:
        db.add_all(
            [
                NoticeRecord(
                    title="Sample Hidden Notice",
                    project_type="flyover",
                    status="announced",
                    locality_id=2,
                    source_name="fixture",
                    source_url="https://example.madurai.gov.in/sample.pdf",
                    raw_text="Sample notice hidden by default.",
                    confidence=0.9,
                    review_status=ReviewStatus.PENDING.value,
                    is_sample=True,
                ),
                NoticeRecord(
                    title="Real Pending Missing Locality",
                    project_type="flyover",
                    status="announced",
                    locality_id=None,
                    source_name="madurai.nic.in",
                    source_url="https://madurai.nic.in/n/missing-loc.pdf",
                    raw_text="Pending notice missing locality.",
                    confidence=0.4,
                    review_status=ReviewStatus.PENDING.value,
                    is_sample=False,
                ),
                NoticeRecord(
                    title="Real Pending Ready For Approval",
                    project_type="flyover",
                    status="tendered",
                    locality_id=2,
                    source_name="madurai.nic.in",
                    source_url="https://madurai.nic.in/n/ready.pdf",
                    raw_text="Ready for approval at Goripalayam.",
                    confidence=0.9,
                    review_status=ReviewStatus.PENDING.value,
                    is_sample=False,
                ),
                NoticeRecord(
                    title="Real Rejected Notice",
                    project_type="flyover",
                    status="announced",
                    locality_id=7,
                    source_name="madurai.nic.in",
                    source_url="https://madurai.nic.in/n/rejected.pdf",
                    raw_text="Previously rejected notice.",
                    confidence=0.8,
                    review_status=ReviewStatus.REJECTED.value,
                    is_sample=False,
                ),
            ]
        )
        db.commit()

    # Default: review_status=pending, include_sample=false -> 2 real pending notices
    res_default = client.get("/api/v1/infrastructure/notices")
    assert res_default.status_code == 200
    body = res_default.json()
    assert body["total"] == 2
    assert len(body["items"]) == 2
    by_title = {item["title"]: item for item in body["items"]}
    assert "Sample Hidden Notice" not in by_title
    assert by_title["Real Pending Ready For Approval"]["can_approve"] is True
    assert by_title["Real Pending Ready For Approval"]["approve_block_reason"] is None
    assert by_title["Real Pending Missing Locality"]["can_approve"] is False
    assert by_title["Real Pending Missing Locality"]["low_confidence"] is True
    assert "locality" in by_title["Real Pending Missing Locality"]["approve_block_reason"].lower()

    # include_sample=true -> includes sample with can_approve=False
    res_with_sample = client.get("/api/v1/infrastructure/notices?include_sample=true")
    assert res_with_sample.json()["total"] == 3
    sample_item = next(
        i for i in res_with_sample.json()["items"] if i["title"] == "Sample Hidden Notice"
    )
    assert sample_item["can_approve"] is False
    assert "sample" in sample_item["approve_block_reason"].lower()

    # Pagination
    res_page = client.get("/api/v1/infrastructure/notices?review_status=all&include_sample=true&limit=2&offset=1")
    page_body = res_page.json()
    assert page_body["total"] == 4
    assert page_body["limit"] == 2
    assert page_body["offset"] == 1
    assert len(page_body["items"]) == 2

    # Locality filter
    res_loc = client.get("/api/v1/infrastructure/notices?review_status=all&locality_id=7")
    assert res_loc.json()["total"] == 1
    assert res_loc.json()["items"][0]["title"] == "Real Rejected Notice"
    assert res_loc.json()["items"][0]["can_approve"] is False
    assert "rejected" in res_loc.json()["items"][0]["approve_block_reason"].lower()


# --- 5. End-to-end: manual create -> PATCH locality -> approve -> appears in GET /projects ---


def test_patch_approve_surfaces_notice_in_projects_endpoint_and_reject_after_approve_409(
    env,
) -> None:
    client, _ = env
    create_res = client.post(
        "/api/v1/infrastructure/notices",
        json={
            "title": "New Grade Separator Tender Phase 2",
            "source_url": "https://madurai.nic.in/notices/grade-sep-2.pdf",
            "source_name": "madurai.nic.in",
            "raw_text": "Official notice for grade separator tender in central Madurai division.",
        },
    )
    assert create_res.status_code == 201
    nid = create_res.json()["id"]
    assert create_res.json()["locality_id"] is None

    # Approving without locality -> 400
    assert client.post(f"/api/v1/infrastructure/notices/{nid}/approve").status_code == 400

    # PATCH assigns locality + type + status
    patch_res = client.patch(
        f"/api/v1/infrastructure/notices/{nid}",
        json={"locality_id": 2, "project_type": "flyover", "status": "tendered"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["locality_id"] == 2
    assert patch_res.json()["can_approve"] is True

    # Approve -> 200, promotes into infrastructure_projects
    approve_res = client.post(f"/api/v1/infrastructure/notices/{nid}/approve")
    assert approve_res.status_code == 200
    assert approve_res.json()["notice"]["review_status"] == "approved"
    assert approve_res.json()["promoted_project_id"] > 0

    # Reject after approve -> 409 Conflict
    assert client.post(f"/api/v1/infrastructure/notices/{nid}/reject").status_code == 409

    # Appears in GET /api/v1/infrastructure/projects with source_kind="approved_notice"
    proj_res = client.get("/api/v1/infrastructure/projects?locality_id=2")
    assert proj_res.status_code == 200
    approved_items = [
        p
        for p in proj_res.json()["projects"]
        if p["name"] == "New Grade Separator Tender Phase 2"
    ]
    assert len(approved_items) == 1
    assert approved_items[0]["source_kind"] == "approved_notice"
    assert approved_items[0]["is_synthetic"] is False
    assert approved_items[0]["provenance_status"] == "unverified"


# --- 6. Scrape run recording, cooldown 429, concurrent lock 409 ---


def test_scrape_run_records_audit_row_enforces_cooldown_429_and_concurrent_409(env) -> None:
    client, SessionLocal = env

    # 1. Trigger dry_run=True -> 201, records ScrapeRun row, stages 0 notices
    run_res = client.post("/api/v1/infrastructure/scrape/run", json={"dry_run": True})
    assert run_res.status_code == 201, run_res.text
    run_body = run_res.json()
    assert run_body["trigger"] == "api"
    assert run_body["dry_run"] is True
    assert run_body["rows_fetched"] == 5
    assert run_body["rows_kept"] == 2
    assert run_body["rows_skipped_irrelevant"] == 2
    assert run_body["rows_staged"] == 0

    # 2. GET /scrape/runs reflects the recorded run and active cooldown
    list_res = client.get("/api/v1/infrastructure/scrape/runs?limit=5")
    assert list_res.status_code == 200
    list_body = list_res.json()
    assert len(list_body["runs"]) == 1
    assert list_body["cooldown_remaining_seconds"] > 0
    assert len(list_body["configured_category_urls"]) >= 1

    # 3. Immediate second trigger -> 429 Too Many Requests with Retry-After header
    cd_res = client.post("/api/v1/infrastructure/scrape/run", json={"dry_run": False})
    assert cd_res.status_code == 429
    assert int(cd_res.headers.get("Retry-After", "0")) > 0

    # 4. Concurrent lock held -> 409 Conflict
    assert infra_router._SCRAPE_LOCK.acquire(blocking=False) is True
    try:
        conc_res = client.post("/api/v1/infrastructure/scrape/run", json={"dry_run": True})
        assert conc_res.status_code == 409
    finally:
        infra_router._SCRAPE_LOCK.release()

    # 5. Age the recorded run past cooldown and trigger a real staging run -> stages 2 notices
    with SessionLocal() as db:
        first_run = db.scalar(select(ScrapeRun))
        assert first_run is not None
        first_run.started_at = datetime.datetime.now(datetime.timezone.utc).replace(
            tzinfo=None
        ) - datetime.timedelta(seconds=600)
        db.commit()

    real_run = client.post("/api/v1/infrastructure/scrape/run", json={"dry_run": False})
    assert real_run.status_code == 201
    assert real_run.json()["dry_run"] is False
    assert real_run.json()["rows_staged"] == 2


def test_scrape_run_counts_add_up_on_fixture_run(env) -> None:
    """Verify fetched == kept + skipped_irrelevant + skipped_no_url and dry_run stages 0."""
    client, _ = env

    run_res = client.post("/api/v1/infrastructure/scrape/run", json={"dry_run": True})
    assert run_res.status_code == 201, run_res.text
    body = run_res.json()
    assert body["rows_fetched"] == 5
    assert body["rows_kept"] == 2
    assert body["rows_skipped_irrelevant"] == 2
    assert body["rows_skipped_no_url"] == 1
    assert body["rows_staged"] == 0
    assert (
        body["rows_fetched"]
        == body["rows_kept"] + body["rows_skipped_irrelevant"] + body["rows_skipped_no_url"]
    )

    runs_res = client.get("/api/v1/infrastructure/scrape/runs?limit=5")
    assert runs_res.status_code == 200
    latest = runs_res.json()["runs"][0]
    assert latest["rows_skipped_no_url"] == 1
    assert (
        latest["rows_fetched"]
        == latest["rows_kept"] + latest["rows_skipped_irrelevant"] + latest["rows_skipped_no_url"]
    )


def _capture_real_frontend_client_request(call_expr: str) -> dict[str, object]:
    """Execute the real frontend/src/api/noticesApi.js in Node with Web Request/fetch to capture what the browser sends."""
    import json as _json
    import subprocess

    repo_root = Path(__file__).resolve().parents[2]
    client_js_path = (repo_root / "frontend" / "src" / "api" / "noticesApi.js").as_posix()
    node_script = f"""
import fs from "node:fs";
let src = fs.readFileSync({client_js_path!r}, "utf8").replace(
  /import\\.meta\\.env\\.VITE_API_BASE_URL/g,
  '"http://testserver"'
);
const httpPath = new URL("./httpClient.js", "file:///" + {client_js_path!r});
src = src.replace('"./httpClient"', JSON.stringify(httpPath.href));
const dataUrl = "data:text/javascript;base64," + Buffer.from(src, "utf8").toString("base64");
const clientMod = await import(dataUrl);

let captured = null;
globalThis.fetch = async (url, opts) => {{
  const req = new Request(url, opts);
  const headersObj = {{}};
  req.headers.forEach((v, k) => {{ headersObj[k] = v; }});
  captured = {{
    path: new URL(req.url).pathname + new URL(req.url).search,
    method: req.method,
    headers: headersObj,
    body: await req.text(),
  }};
  return new Response(JSON.stringify({{ id: 1, dry_run: true, rows_staged: 0 }}), {{
    status: 201,
    headers: {{ "Content-Type": "application/json" }},
  }});
}};

await ({call_expr});
process.stdout.write(JSON.stringify(captured));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        capture_output=True,
        text=True,
        check=True,
    )
    return _json.loads(proc.stdout)


def test_frontend_client_scrape_run_request_succeeds_for_preview_true_and_false_and_malformed_422(
    env,
) -> None:
    """Regression for Portal Monitor 422: verify exact request built by frontend/src/api/noticesApi.js succeeds."""
    client, SessionLocal = env

    # 1. Exact request built by client.js for "Preview only (don't save)" ticked (dryRun=true)
    req_preview = _capture_real_frontend_client_request(
        'clientMod.triggerScrapeRun({ dryRun: true }, "")'
    )
    res_preview = client.request(
        str(req_preview["method"]),
        str(req_preview["path"]),
        content=str(req_preview["body"]),
        headers=dict(req_preview["headers"]),  # type: ignore[arg-type]
    )
    assert res_preview.status_code == 201, res_preview.text
    assert res_preview.json()["dry_run"] is True
    assert res_preview.json()["rows_staged"] == 0

    # Age cooldown in DB so we can immediately test preview_only=false without disabling cooldown logic
    with SessionLocal() as db:
        first_run = db.scalar(select(ScrapeRun))
        assert first_run is not None
        first_run.started_at = datetime.datetime.now(datetime.timezone.utc).replace(
            tzinfo=None
        ) - datetime.timedelta(seconds=600)
        db.commit()

    # 2. Exact request built by client.js for preview_only unticked (dryRun=false) + X-Admin-Key
    req_stage = _capture_real_frontend_client_request(
        'clientMod.triggerScrapeRun({ dryRun: false }, "")'
    )
    res_stage = client.request(
        str(req_stage["method"]),
        str(req_stage["path"]),
        content=str(req_stage["body"]),
        headers=dict(req_stage["headers"]),  # type: ignore[arg-type]
    )
    assert res_stage.status_code == 201, res_stage.text
    assert res_stage.json()["dry_run"] is False
    assert res_stage.json()["rows_staged"] == 2

    # 2b. Confirm client.js preserves Content-Type: application/json with or without X-Admin-Key
    req_with_key = _capture_real_frontend_client_request(
        'clientMod.triggerScrapeRun({ dryRun: true }, "test-key")'
    )
    assert "application/json" in str(dict(req_with_key["headers"]).get("content-type", ""))  # type: ignore[arg-type]
    assert dict(req_with_key["headers"]).get("x-admin-key") == "test-key"  # type: ignore[arg-type]

    # 3. Genuinely malformed bodies still return 422 (validation is NOT loosened)
    # 3a. text/plain raw string body (the original unfixed browser bug)
    bad_text_plain = client.post(
        "/api/v1/infrastructure/scrape/run",
        content='{"dry_run":true}',
        headers={"Content-Type": "text/plain;charset=UTF-8"},
    )
    assert bad_text_plain.status_code == 422

    # 3b. JSON array instead of object
    bad_array = client.post(
        "/api/v1/infrastructure/scrape/run",
        content="[1, 2, 3]",
        headers={"Content-Type": "application/json"},
    )
    assert bad_array.status_code == 422

    # 3c. Invalid boolean field value
    bad_field = client.post(
        "/api/v1/infrastructure/scrape/run",
        json={"dry_run": "not-a-boolean"},
    )
    assert bad_field.status_code == 422

    # 3d. Unexpected extra field
    bad_extra = client.post(
        "/api/v1/infrastructure/scrape/run",
        json={"dry_run": True, "unexpected_field": 123},
    )
    assert bad_extra.status_code == 422


def test_frontend_client_projects_and_manual_notice_requests_preserve_json_headers_and_return_seeded_projects(
    env,
) -> None:
    """Verify client.js fetchSeededProjects, createManualNotice, and patchInfrastructureNotice match FastAPI."""
    client, _ = env

    # 1. Exact GET /api/v1/infrastructure/projects request from client.js returns 32 seeded rows
    req_projects = _capture_real_frontend_client_request("clientMod.fetchSeededProjects()")
    res_projects = client.request(
        str(req_projects["method"]),
        str(req_projects["path"]),
        headers=dict(req_projects["headers"]),  # type: ignore[arg-type]
    )
    assert res_projects.status_code == 200, res_projects.text
    proj_list = res_projects.json()["projects"]
    seeded = [p for p in proj_list if p["source_kind"] == "seed"]
    approved = [p for p in proj_list if p["source_kind"] == "approved_notice"]
    assert len(seeded) == 32
    assert all(p["is_synthetic"] is True for p in seeded)
    assert len(approved) == 0

    # 2. Exact POST /api/v1/infrastructure/notices and PATCH from client.js (with empty adminKey) preserve Content-Type
    req_create = _capture_real_frontend_client_request(
        'clientMod.createManualNotice({'
        'title: "Storm water drain upgrade at Simmakkal",'
        'source_url: "https://madurai.nic.in/notices/swd-simmakkal.pdf",'
        'source_name: "madurai.nic.in",'
        'raw_text: "Official tender notice for storm water drainage upgrade works in Simmakkal ward."'
        '}, "")'
    )
    res_create = client.request(
        str(req_create["method"]),
        str(req_create["path"]),
        content=str(req_create["body"]),
        headers=dict(req_create["headers"]),  # type: ignore[arg-type]
    )
    assert res_create.status_code == 201, res_create.text
    created_id = res_create.json()["id"]

    req_patch = _capture_real_frontend_client_request(
        f'clientMod.patchInfrastructureNotice({created_id}, {{ locality_id: 2 }}, "")'
    )
    res_patch = client.request(
        str(req_patch["method"]),
        str(req_patch["path"]),
        content=str(req_patch["body"]),
        headers=dict(req_patch["headers"]),  # type: ignore[arg-type]
    )
    assert res_patch.status_code == 200, res_patch.text
    assert res_patch.json()["locality_id"] == 2


