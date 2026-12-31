import Illustration from "../ui/Illustration";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  approveInfrastructureNotice,
  createManualNotice,
  fetchInfrastructureNotice,
  fetchInfrastructureNotices,
  fetchScrapeRuns,
  fetchSeededProjects,
  patchInfrastructureNotice,
  rejectInfrastructureNotice,
  triggerScrapeRun,
} from "../api/noticesApi";
import { Button } from "../ui";
import "../data/notices.css";
import ErrorNotice from "./ErrorNotice";
import EvidenceBadge from "./EvidenceBadge";
import {
  NEWS_REPORT_BADGE_LABEL,
  getNewsNoteSourceDescription,
  getSourceLinkLabel,
  getSubmittedNoticeLinkLabel,
  getProjectEvidenceKind,
  shouldShowNewsNoteBadge,
} from "../utils/sourceProvenance";

const PAGE_SIZE = 20;

const PROJECT_TYPES = [
  "metro",
  "ring_road",
  "highway",
  "it_park",
  "hospital",
  "airport",
  "bus_terminus",
  "industrial_corridor",
  "education",
  "civic",
  "flyover",
  "road_widening",
  "railway",
  "water_supply",
  "drainage",
  "other",
];

const PROJECT_STATUSES = [
  "announced",
  "tendered",
  "under_construction",
  "completed",
  "cancelled",
  "on_hold",
];

const BLOCKED_SAMPLE_HOSTS = ["example.madurai.gov.in", "example.invalid"];

function formatUtcTimestamp(isoString) {
  if (!isoString) {
    return "Never";
  }
  const normalized =
    /[zZ]$|[+-]\d{2}:\d{2}$/.test(isoString) ? isoString : `${isoString}Z`;
  const parsed = new Date(normalized);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return parsed.toLocaleString("en-IN", {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatIsoDate(isoDate) {
  if (!isoDate) {
    return "";
  }
  const parts = String(isoDate).slice(0, 10).split("-");
  if (parts.length !== 3) {
    return String(isoDate);
  }
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!year || !month || !day) {
    return String(isoDate);
  }
  const localDate = new Date(year, month - 1, day);
  if (Number.isNaN(localDate.getTime())) {
    return String(isoDate);
  }
  return localDate.toLocaleDateString("en-IN", {
    year: "numeric",
    month: "short",
    day: "2-digit",
  });
}

function formatCountdown(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  if (mins > 0) {
    return `${mins}m ${String(rem).padStart(2, "0")}s`;
  }
  return `${rem}s`;
}

function formatLabel(value) {
  if (!value) {
    return "Unspecified";
  }
  return String(value).replace(/_/g, " ");
}

function isPrivateOrReservedIpv4(host) {
  const match = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
  if (!match) {
    return false;
  }
  const octets = match.slice(1).map((n) => Number.parseInt(n, 10));
  if (octets.some((n) => n < 0 || n > 255)) {
    return false;
  }
  const [a, b] = octets;
  return (
    a === 0 ||
    a === 10 ||
    a === 127 ||
    (a === 169 && b === 254) ||
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 168) ||
    a >= 224
  );
}

function isBlockedIpv6Literal(host) {
  const cleaned = host.replace(/^\[|\]$/g, "").toLowerCase();
  if (!cleaned.includes(":")) {
    return false;
  }
  return (
    cleaned === "::1" ||
    cleaned === "::" ||
    cleaned.startsWith("fe80:") ||
    cleaned.startsWith("fc") ||
    cleaned.startsWith("fd") ||
    cleaned.startsWith("ff")
  );
}

function validateManualNoticeClient(form) {
  const errors = {};
  const title = form.title.trim();
  const sourceUrl = form.source_url.trim();
  const sourceName = form.source_name.trim();
  const rawText = form.raw_text.trim();

  if (title.length < 5 || title.length > 255) {
    errors.title = "Title must be between 5 and 255 characters.";
  }

  if (!sourceName || sourceName.length > 160) {
    errors.source_name = "Source authority must be between 1 and 160 characters.";
  }

  if (rawText.length < 20) {
    errors.raw_text = "Pasted notice text must be at least 20 characters.";
  }

  if (!sourceUrl || sourceUrl.length > 255) {
    errors.source_url = "Source URL must be a non-empty URL of at most 255 characters.";
  } else {
    let parsed = null;
    try {
      parsed = new URL(sourceUrl);
    } catch {
      errors.source_url = "Enter a valid http:// or https:// URL.";
    }
    if (parsed) {
      const protocol = parsed.protocol.toLowerCase();
      const host = parsed.hostname.trim().toLowerCase().replace(/\.$/, "");
      if (protocol !== "http:" && protocol !== "https:") {
        errors.source_url = "Source URL must use http:// or https://.";
      } else if (!host) {
        errors.source_url = "Source URL must include a valid hostname.";
      } else if (
        host === "localhost" ||
        host.endsWith(".localhost") ||
        host.endsWith(".local")
      ) {
        errors.source_url = `Host "${host}" is not allowed (localhost/local hosts are rejected).`;
      } else if (isPrivateOrReservedIpv4(host) || isBlockedIpv6Literal(host)) {
        errors.source_url = `IP address "${host}" is not allowed (loopback/private IPs are rejected).`;
      } else if (
        BLOCKED_SAMPLE_HOSTS.some(
          (blocked) => host === blocked || host.endsWith(`.${blocked}`)
        )
      ) {
        errors.source_url = `Host "${host}" is a blocked sample/example host.`;
      }
    }
  }

  return errors;
}

function formatActionError(err, fallback = "Request failed.") {
  if (!err) {
    return fallback;
  }
  if (err.status === 401) {
    return "Unauthorized (401): enter a valid Admin API key above and retry.";
  }
  if (err.status === 409) {
    return `Conflict (409): ${err.detail || "Action could not be completed in the current state."}`;
  }
  if (err.status === 429) {
    const waitMsg = err.retryAfter
      ? ` Wait ${formatCountdown(err.retryAfter)} before retrying.`
      : "";
    return `Cooldown active (429): ${err.detail || "Please wait before running again."}${waitMsg}`;
  }
  if (err.status === 422) {
    return `Validation error (422): ${err.detail || "Please check the highlighted fields."}`;
  }
  return err.message || fallback;
}

function provenanceLabel(project) {
  if (project.source_kind === "approved_notice") {
    return `Approved notice — ${project.provenance_status || "unverified"}`;
  }
  return "Seeded — assumed/synthetic";
}

export default function NoticesPanel({
  offline = false,
  localities = [],
  projects = [],
  onRefreshProjects = null,
  onSimulateProject = null,
}) {
  // Admin key kept in React state ONLY (never localStorage, never logged, never in URLs)
  const [adminKey, setAdminKey] = useState("");
  const [adminKeyRequired, setAdminKeyRequired] = useState(false);

  // Card A: Portal monitor state
  const [runs, setRuns] = useState([]);
  const [configuredUrls, setConfiguredUrls] = useState([]);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);
  const [runsLoading, setRunsLoading] = useState(true);
  const [runsError, setRunsError] = useState("");
  const [dryRun, setDryRun] = useState(true);
  const [triggeringRun, setTriggeringRun] = useState(false);
  const [triggerError, setTriggerError] = useState("");
  const [triggerSuccess, setTriggerSuccess] = useState("");

  // Card B: Review queue state
  const [reviewStatus, setReviewStatus] = useState("pending");
  const [includeSample, setIncludeSample] = useState(false);
  const [page, setPage] = useState(0);
  const [notices, setNotices] = useState([]);
  const [noticesTotal, setNoticesTotal] = useState(0);
  const [noticesLoading, setNoticesLoading] = useState(true);
  const [noticesError, setNoticesError] = useState("");
  const [queueBanner, setQueueBanner] = useState("");

  // Per-notice interactive state
  const [expandedTextById, setExpandedTextById] = useState({});
  const [expandingId, setExpandingId] = useState(null);
  const [localityDraftById, setLocalityDraftById] = useState({});
  const [savingLocalityId, setSavingLocalityId] = useState(null);
  const [confirmAction, setConfirmAction] = useState(null); // { id, type: "approve" | "reject" }
  const [submittingActionId, setSubmittingActionId] = useState(null);
  const [rowErrorById, setRowErrorById] = useState({});

  // Card C: Add a real notice (collapsible)
  const [addFormOpen, setAddFormOpen] = useState(false);
  const [manualForm, setManualForm] = useState({
    title: "",
    source_url: "",
    source_name: "",
    raw_text: "",
    locality_id: "",
    project_type: "",
    status: "",
    published_date: "",
  });
  const [manualFieldErrors, setManualFieldErrors] = useState({});
  const [manualSubmitting, setManualSubmitting] = useState(false);
  const [manualError, setManualError] = useState("");
  const [manualSuccess, setManualSuccess] = useState("");

  // Card D: Approved & seeded projects filters & recovery state
  const [projectSourceFilter, setProjectSourceFilter] = useState("all");
  const [projectLocalityFilter, setProjectLocalityFilter] = useState("all");
  const [fallbackProjects, setFallbackProjects] = useState([]);
  const [projectsLoading, setProjectsLoading] = useState(false);
  const [projectsError, setProjectsError] = useState("");

  const effectiveProjects = projects.length > 0 ? projects : fallbackProjects;

  const loadProjects = useCallback(async () => {
    setProjectsLoading(true);
    setProjectsError("");
    try {
      if (onRefreshProjects) {
        const refreshed = await onRefreshProjects({ throwOnError: true });
        if (Array.isArray(refreshed)) {
          setFallbackProjects(refreshed);
        }
      } else {
        const data = await fetchSeededProjects();
        setFallbackProjects(Array.isArray(data?.projects) ? data.projects : []);
      }
    } catch (err) {
      setProjectsError(formatActionError(err, "Failed to load approved and seeded projects."));
    } finally {
      setProjectsLoading(false);
    }
  }, [onRefreshProjects]);

  const loadRuns = useCallback(async () => {
    setRunsLoading(true);
    setRunsError("");
    try {
      const data = await fetchScrapeRuns(10);
      setRuns(Array.isArray(data?.runs) ? data.runs : []);
      setConfiguredUrls(
        Array.isArray(data?.configured_category_urls) ? data.configured_category_urls : []
      );
      setCooldownSeconds(Math.max(0, Number(data?.cooldown_remaining_seconds || 0)));
      setAdminKeyRequired(Boolean(data?.admin_key_required));
    } catch (err) {
      setRunsError(formatActionError(err, "Failed to load portal monitor status."));
    } finally {
      setRunsLoading(false);
    }
  }, []);

  const loadNotices = useCallback(
    async ({ preserveBanner = false } = {}) => {
      setNoticesLoading(true);
      setNoticesError("");
      setRowErrorById({});
      if (!preserveBanner) {
        setQueueBanner("");
      }
      try {
        const data = await fetchInfrastructureNotices({
          reviewStatus,
          includeSample,
          limit: PAGE_SIZE,
          offset: page * PAGE_SIZE,
        });
        const items = Array.isArray(data?.items) ? data.items : [];
        setNotices(items);
        setNoticesTotal(Number(data?.total || 0));
        setLocalityDraftById({});
      } catch (err) {
        setNoticesError(formatActionError(err, "Failed to load notice review queue."));
      } finally {
        setNoticesLoading(false);
      }
    },
    [reviewStatus, includeSample, page]
  );

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  useEffect(() => {
    loadNotices();
  }, [loadNotices]);

  useEffect(() => {
    if (projects.length === 0) {
      loadProjects();
    }
  }, [projects.length, loadProjects]);

  // Live 1-second cooldown countdown timer
  useEffect(() => {
    if (cooldownSeconds <= 0) {
      return undefined;
    }
    const timer = window.setInterval(() => {
      setCooldownSeconds((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldownSeconds > 0]);

  async function handleRunCheckNow() {
    setTriggeringRun(true);
    setTriggerError("");
    setTriggerSuccess("");
    try {
      const run = await triggerScrapeRun({ dryRun }, adminKey);
      const modeText = run.dry_run
        ? "Preview check completed (no notices saved)."
        : `Portal check completed — ${run.rows_staged} new notice(s) staged.`;
      setTriggerSuccess(modeText);
      await Promise.all([loadRuns(), loadNotices()]);
    } catch (err) {
      if (err.status === 429 && err.retryAfter) {
        setCooldownSeconds(err.retryAfter);
      }
      setTriggerError(formatActionError(err, "Portal check failed."));
    } finally {
      setTriggeringRun(false);
    }
  }

  async function handleToggleExpandNotice(noticeId) {
    if (expandedTextById[noticeId] !== undefined) {
      setExpandedTextById((prev) => {
        const next = { ...prev };
        delete next[noticeId];
        return next;
      });
      return;
    }
    setExpandingId(noticeId);
    setRowErrorById((prev) => ({ ...prev, [noticeId]: "" }));
    try {
      const detail = await fetchInfrastructureNotice(noticeId);
      setExpandedTextById((prev) => ({
        ...prev,
        [noticeId]: detail?.raw_text || "",
      }));
    } catch (err) {
      setRowErrorById((prev) => ({
        ...prev,
        [noticeId]: formatActionError(err, "Could not load full notice text."),
      }));
    } finally {
      setExpandingId(null);
    }
  }

  async function handleSaveLocality(notice) {
    const selected =
      localityDraftById[notice.id] ?? (notice.locality_id != null ? String(notice.locality_id) : "");
    if (!selected) {
      setRowErrorById((prev) => ({
        ...prev,
        [notice.id]: "Select a locality before saving.",
      }));
      return;
    }
    setSavingLocalityId(notice.id);
    setRowErrorById((prev) => ({ ...prev, [notice.id]: "" }));
    setQueueBanner("");
    try {
      await patchInfrastructureNotice(
        notice.id,
        { locality_id: Number(selected) },
        adminKey
      );
      setQueueBanner(`Updated locality for notice #${notice.id}.`);
      await loadNotices({ preserveBanner: true });
    } catch (err) {
      setRowErrorById((prev) => ({
        ...prev,
        [notice.id]: formatActionError(err, "Failed to update locality."),
      }));
    } finally {
      setSavingLocalityId(null);
    }
  }

  async function handleConfirmReviewAction(notice, actionType) {
    setSubmittingActionId(notice.id);
    setRowErrorById((prev) => ({ ...prev, [notice.id]: "" }));
    setQueueBanner("");
    try {
      if (actionType === "approve") {
        const res = await approveInfrastructureNotice(notice.id, adminKey);
        setQueueBanner(
          `Approved notice #${notice.id} and promoted "${res?.promoted_project_name || notice.title}" (project #${res?.promoted_project_id}) to approved projects.`
        );
        if (onRefreshProjects) {
          await onRefreshProjects();
        }
      } else {
        await rejectInfrastructureNotice(notice.id, adminKey);
        setQueueBanner(`Rejected notice #${notice.id}.`);
      }
      setConfirmAction(null);
      await loadNotices({ preserveBanner: true });
    } catch (err) {
      setRowErrorById((prev) => ({
        ...prev,
        [notice.id]: formatActionError(err, `Failed to ${actionType} notice.`),
      }));
    } finally {
      setSubmittingActionId(null);
    }
  }

  async function handleSubmitManualNotice(event) {
    event.preventDefault();
    setManualError("");
    setManualSuccess("");

    const clientErrors = validateManualNoticeClient(manualForm);
    setManualFieldErrors(clientErrors);
    if (Object.keys(clientErrors).length > 0) {
      return;
    }

    const payload = {
      title: manualForm.title.trim(),
      source_url: manualForm.source_url.trim(),
      source_name: manualForm.source_name.trim(),
      raw_text: manualForm.raw_text.trim(),
    };
    if (manualForm.locality_id) {
      payload.locality_id = Number(manualForm.locality_id);
    }
    if (manualForm.project_type) {
      payload.project_type = manualForm.project_type;
    }
    if (manualForm.status) {
      payload.status = manualForm.status;
    }
    if (manualForm.published_date) {
      payload.published_date = manualForm.published_date;
    }

    setManualSubmitting(true);
    try {
      const created = await createManualNotice(payload, adminKey);
      setManualSuccess(
        `Staged notice #${created.id} ("${created.title}") as pending for review.`
      );
      setManualForm({
        title: "",
        source_url: "",
        source_name: "",
        raw_text: "",
        locality_id: "",
        project_type: "",
        status: "",
        published_date: "",
      });
      setManualFieldErrors({});
      setPage(0);
      await loadNotices();
    } catch (err) {
      if (err.fieldErrors) {
        setManualFieldErrors(err.fieldErrors);
      }
      setManualError(formatActionError(err, "Could not stage notice."));
    } finally {
      setManualSubmitting(false);
    }
  }

  const latestRun = runs.length > 0 ? runs[0] : null;
  const totalPages = Math.max(1, Math.ceil(noticesTotal / PAGE_SIZE));
  const rangeStart = noticesTotal === 0 ? 0 : page * PAGE_SIZE + 1;
  const rangeEnd = Math.min(noticesTotal, page * PAGE_SIZE + notices.length);

  const approvedProjectCount = useMemo(
    () => effectiveProjects.filter((p) => p.source_kind === "approved_notice").length,
    [effectiveProjects]
  );
  const seededProjectCount = useMemo(
    () => effectiveProjects.filter((p) => p.source_kind !== "approved_notice").length,
    [effectiveProjects]
  );

  const filteredProjects = useMemo(() => {
    return effectiveProjects.filter((p) => {
      if (projectSourceFilter !== "all" && p.source_kind !== projectSourceFilter) {
        return false;
      }
      if (
        projectLocalityFilter !== "all" &&
        String(p.locality_id ?? "") !== projectLocalityFilter
      ) {
        return false;
      }
      return true;
    });
  }, [effectiveProjects, projectSourceFilter, projectLocalityFilter]);

  return (
    <div className="notices-workspace">
      {/* Admin key bar: rendered ONLY when backend reports admin_key_required === true */}
      {adminKeyRequired && (
        <section className="panel-card notices-card notices-admin-bar" aria-label="Admin authentication">
          <div className="notices-admin-row">
            <div>
              <h2 className="subsection-title" style={{ marginBottom: "0.2rem" }}>
                Admin API Key Required
              </h2>
              <p className="muted-note" style={{ margin: 0 }}>
                Mutating actions (run check, add notice, save locality, approve, reject) require the
                server&apos;s <code>X-Admin-Key</code>. Kept in memory for this tab only.
              </p>
            </div>
            <label className="form-field notices-admin-input">
              <span>Admin key</span>
              <input
                type="password"
                autoComplete="off"
                placeholder="Enter X-Admin-Key"
                value={adminKey}
                onChange={(e) => setAdminKey(e.target.value)}
              />
            </label>
          </div>
        </section>
      )}

      {/* Card A: Portal Monitor */}
      <section className="panel-card notices-card" aria-label="Portal monitor">
        <div className="panel-header">
          <div>
            <h2>Portal Monitor</h2>
            <p className="muted-note" style={{ margin: "0.2rem 0 0 0" }}>
              Polite live checks against configured government notice boards (respects robots.txt and
              cooldown).
            </p>
          </div>
          <span className="zone-chip">
            Last checked: {latestRun ? formatUtcTimestamp(latestRun.finished_at) : "Never"}
          </span>
        </div>

        <div className="notices-portal-urls">
          <div className="metric-label">Configured portal URLs</div>
          {configuredUrls.length === 0 ? (
            <p className="muted-note" style={{ margin: 0 }}>
              {runsLoading
                ? "Loading configured portals…"
                : runsError
                  ? "Portal configuration unavailable."
                  : "No portal URLs configured."}
            </p>
          ) : (
            <ul className="portal-url-list">
              {configuredUrls.map((url) => (
                <li key={url}>
                  <a
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="external-link"
                  >
                    {url} ↗
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="monitor-controls">
          <Button
            type="button"
            className="btn-primary"
            disabled={offline || triggeringRun || cooldownSeconds > 0}
            onClick={handleRunCheckNow}
          >
            {triggeringRun
              ? "Checking portals..."
              : cooldownSeconds > 0
                ? `Cooldown (${formatCountdown(cooldownSeconds)})`
                : "Run check now"}
          </Button>

          <label className="inline-checkbox">
            <input
              type="checkbox"
              checked={dryRun}
              disabled={triggeringRun}
              onChange={(e) => setDryRun(e.target.checked)}
            />
            <span>Preview only (don&apos;t save)</span>
          </label>

          {triggeringRun && (
            <span className="muted-note">
              Fetching pages politely (may take several seconds)...
            </span>
          )}
        </div>

        {triggerError && (
          <div className="alert-error" role="alert">
            {triggerError}
          </div>
        )}
        {triggerSuccess && (
          <div className="alert-success" role="status">
            {triggerSuccess}
          </div>
        )}
        {runsError && (
          <div className="alert-error" role="alert">
            {runsError}
          </div>
        )}

        {runsLoading && !latestRun ? (
          <p className="muted-note" style={{ marginTop: "0.75rem" }}>
            Loading run history...
          </p>
        ) : !latestRun ? (
          <div className="empty-state-box">
            {offline ? "Portal checks are unavailable while the server is offline." : <>
              No portal checks have been run yet. Click <strong>Run check now</strong> to inspect the
              configured government portals.
            </>}
          </div>
        ) : (
          <div className="result-box">
            <div className="monitor-run-meta">
              <EvidenceBadge
                kind="system_log"
                date={latestRun.finished_at ? String(latestRun.finished_at).slice(0, 10) : ""}
                sourceNote="Live portal scrape audit counters recorded by backend"
              />
              <span className="zone-chip">
                Run #{latestRun.id} ({latestRun.trigger})
              </span>
              <span className="zone-chip">
                Mode: {latestRun.dry_run ? "Preview (dry run)" : "Stage to queue"}
              </span>
              <span className="zone-chip">Source: {latestRun.source_name}</span>
            </div>

            {latestRun.rows_kept === 0 && (
              <div className="info-banner" role="status">
                Last check found <strong>0 relevant infrastructure notices</strong> across{" "}
                {latestRun.rows_fetched} fetched row(s).
              </div>
            )}

            <div className="metric-grid monitor-metrics-grid">
              <div className="metric-card">
                <div className="metric-label">Fetched</div>
                <div className="metric-value">{latestRun.rows_fetched}</div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Kept (relevant)</div>
                <div className="metric-value">{latestRun.rows_kept}</div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Skipped (irrelevant)</div>
                <div className="metric-value">{latestRun.rows_skipped_irrelevant}</div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Skipped (no link)</div>
                <div className="metric-value">{latestRun.rows_skipped_no_url}</div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Failed URLs</div>
                <div className="metric-value">{latestRun.urls_failed}</div>
                {latestRun.urls_blocked_by_robots > 0 && (
                  <div className="field-hint">
                    Robots blocked: {latestRun.urls_blocked_by_robots}
                  </div>
                )}
              </div>
              <div className="metric-card">
                <div className="metric-label">Staged to queue</div>
                <div className="metric-value">{latestRun.rows_staged}</div>
                <div className="field-hint">
                  {latestRun.dry_run
                    ? "Preview only — kept rows not saved"
                    : latestRun.skipped_duplicates > 0
                      ? `${latestRun.skipped_duplicates} duplicate(s) skipped`
                      : "New notices saved"}
                </div>
              </div>
            </div>

            {Array.isArray(latestRun.errors) && latestRun.errors.length > 0 && (
              <div className="warning-box" role="status">
                <div className="warning-box-title">Run warnings / notices</div>
                <ul className="warning-list">
                  {latestRun.errors.map((msg, idx) => (
                    <li key={`${idx}-${msg}`}>{msg}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Card B: Review Queue */}
      <section className="panel-card notices-card" aria-label="Notice review queue">
        <div className="panel-header">
          <div>
            <h2>Review Queue</h2>
            <p className="muted-note" style={{ margin: "0.2rem 0 0 0" }}>
              Human-in-the-loop staging queue. Notices only become approved projects after review.
            </p>
          </div>
          <span className="zone-chip">Total matching: {noticesTotal}</span>
        </div>

        {!noticesLoading && !noticesError && (
          <div className="status-counts">
            On this page
            {["pending", "approved", "rejected"].map(status => (
              <span key={status}>{status} <strong>{notices.filter(n => n.review_status === status).length}</strong></span>
            ))}
          </div>
        )}
        <div className="queue-toolbar">
          <div className="status-filter-group" role="group" aria-label="Filter by review status">
            {["pending", "approved", "rejected", "all"].map((st) => (
              <Button
                key={st}
                type="button"
                className={`filter-pill ${reviewStatus === st ? "active" : ""}`}
                onClick={() => {
                  setReviewStatus(st);
                  setPage(0);
                  setConfirmAction(null);
                }}
              >
                {st.charAt(0).toUpperCase() + st.slice(1)}
              </Button>
            ))}
          </div>

          <label className="inline-checkbox">
            <input
              type="checkbox"
              checked={includeSample}
              onChange={(e) => {
                setIncludeSample(e.target.checked);
                setPage(0);
                setConfirmAction(null);
              }}
            />
            <span>Show sample fixture notices</span>
          </label>
        </div>

        {queueBanner && (
          <div className="alert-success" role="status">
            {queueBanner}
          </div>
        )}
        {noticesError && (
          <div className="alert-error" role="alert">
            <Illustration kind="error"/> {noticesError}
          </div>
        )}

        {noticesLoading ? (
          <p className="muted-note" style={{ marginTop: "0.85rem" }}>
            Loading notices...
          </p>
        ) : notices.length === 0 ? (
          <div className="empty-state-box">
            <Illustration kind="empty"/> No <strong>{reviewStatus === "all" ? "" : `${reviewStatus} `}</strong>
            {includeSample ? "notices" : "real notices"} in the queue.
            {!includeSample && (
              <>
                {" "}
                Run a portal check above, add a verified notice below, or toggle{" "}
                <em>Show sample fixture notices</em> to inspect demo fixtures.
              </>
            )}
          </div>
        ) : (
          <ul className="notice-list">
            {notices.map((notice) => {
              const isExpanded = expandedTextById[notice.id] !== undefined;
              const isEditable = notice.review_status === "pending" && !notice.is_sample;
              const isConfirmingApprove =
                confirmAction?.id === notice.id && confirmAction?.type === "approve";
              const isConfirmingReject =
                confirmAction?.id === notice.id && confirmAction?.type === "reject";
              const isBusy =
                submittingActionId === notice.id || savingLocalityId === notice.id;

              return (
                <li key={notice.id} className="notice-item">
                  <div className="notice-item-header">
                    <div className="notice-title-block">
                      <h3 className="notice-title">{notice.title}</h3>
                      <div className="notice-source-row">
                        <span className="muted-note">Source: {notice.source_name}</span>
                        {notice.source_url && (
                          <a
                            href={notice.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="external-link"
                          >
                            {getSubmittedNoticeLinkLabel()} ↗
                          </a>
                        )}
                        {notice.published_date && (
                          <span className="muted-note">
                            Published {formatIsoDate(notice.published_date)}
                          </span>
                        )}
                        <span className="muted-note">
                          Staged: {formatUtcTimestamp(notice.extracted_at)}
                        </span>
                      </div>
                    </div>

                    <div className="notice-badges">
                      <EvidenceBadge
                        kind={
                          !notice.provenance
                            ? "unverified"
                            : notice.provenance.is_sample
                              ? "seeded_project"
                              : notice.provenance.verified
                                ? "notice_approved"
                                : notice.review_status === "pending"
                                  ? "notice_pending"
                                  : "unverified"
                        }
                        date={
                          notice.provenance?.as_of ||
                          notice.published_date ||
                          (notice.extracted_at ? String(notice.extracted_at).slice(0, 10) : "")
                        }
                      />
                      {shouldShowNewsNoteBadge(notice) && (
                        <EvidenceBadge
                          kind="news_note"
                          label={NEWS_REPORT_BADGE_LABEL}
                          sourceNote={getNewsNoteSourceDescription(notice)}
                        />
                      )}
                      <span className={`review-status-badge status-${notice.review_status}`}>
                        {notice.review_status}
                      </span>
                      {notice.project_type && (
                        <span className="zone-chip">Type: {formatLabel(notice.project_type)}</span>
                      )}
                      {notice.status && (
                        <span className="zone-chip">Stage: {formatLabel(notice.status)}</span>
                      )}
                      {notice.low_confidence && (
                        <span className="low-confidence-badge">
                          Low confidence ({Math.round(notice.confidence * 100)}%)
                        </span>
                      )}
                      {(notice.provenance?.is_sample ?? notice.is_sample) && (
                        <span className="demo-chip">Sample fixture</span>
                      )}
                    </div>
                  </div>

                  {/* Preview or expanded full text */}
                  <div className="notice-text-box">
                    <p className="notice-text-content">
                      {isExpanded ? expandedTextById[notice.id] : notice.raw_text_preview}
                    </p>
                    <Button
                      type="button"
                      className="btn-link-sm"
                      disabled={expandingId === notice.id}
                      onClick={() => handleToggleExpandNotice(notice.id)}
                    >
                      {expandingId === notice.id
                        ? "Loading full text..."
                        : isExpanded
                          ? "Hide full text"
                          : "Show full text"}
                    </Button>
                  </div>

                  {/* Locality assignment + Approve / Reject */}
                  <div className="notice-actions-bar">
                    <div className="notice-locality-control">
                      {isEditable ? (
                        <>
                          <label className="sr-only" htmlFor={`loc-${notice.id}`}>
                            Locality for notice {notice.id}
                          </label>
                          <select
                            id={`loc-${notice.id}`}
                            className="compact-select"
                            value={
                              localityDraftById[notice.id] ??
                              (notice.locality_id != null ? String(notice.locality_id) : "")
                            }
                            disabled={isBusy}
                            onChange={(e) =>
                              setLocalityDraftById((prev) => ({
                                ...prev,
                                [notice.id]: e.target.value,
                              }))
                            }
                          >
                            <option value="">-- Unassigned locality --</option>
                            {notice.locality_id != null &&
                              !localities.some(
                                (loc) => String(loc.locality_id) === String(notice.locality_id)
                              ) && (
                                <option value={String(notice.locality_id)}>
                                  {notice.locality_name || `Locality #${notice.locality_id}`}
                                </option>
                              )}
                            {localities.map((loc) => (
                              <option key={loc.locality_id} value={String(loc.locality_id)}>
                                {loc.locality_name}
                              </option>
                            ))}
                          </select>
                          <Button
                            type="button"
                            className="btn-secondary"
                            disabled={isBusy}
                            onClick={() => handleSaveLocality(notice)}
                          >
                            {savingLocalityId === notice.id ? "Saving..." : "Save locality"}
                          </Button>
                        </>
                      ) : (
                        <span className="muted-note">
                          Locality: <strong>{notice.locality_name || "Unassigned"}</strong>
                        </span>
                      )}
                    </div>

                    <div className="notice-review-buttons">
                      {notice.review_status === "pending" && (
                        <>
                          {isConfirmingApprove ? (
                            <span className="inline-confirm-group">
                              <span className="confirm-prompt">Promote to approved projects?</span>
                              <Button
                                type="button"
                                className="btn-confirm-sm"
                                disabled={isBusy}
                                onClick={() => handleConfirmReviewAction(notice, "approve")}
                              >
                                {submittingActionId === notice.id ? "Approving..." : "Confirm approve"}
                              </Button>
                              <Button
                                type="button"
                                className="btn-secondary"
                                disabled={isBusy}
                                onClick={() => setConfirmAction(null)}
                              >
                                Cancel
                              </Button>
                            </span>
                          ) : isConfirmingReject ? (
                            <span className="inline-confirm-group">
                              <span className="confirm-prompt">Reject this notice?</span>
                              <Button
                                type="button"
                                className="btn-reject-sm"
                                disabled={isBusy}
                                onClick={() => handleConfirmReviewAction(notice, "reject")}
                              >
                                {submittingActionId === notice.id ? "Rejecting..." : "Confirm reject"}
                              </Button>
                              <Button
                                type="button"
                                className="btn-secondary"
                                disabled={isBusy}
                                onClick={() => setConfirmAction(null)}
                              >
                                Cancel
                              </Button>
                            </span>
                          ) : (
                            <>
                              <Button
                                type="button"
                                className="btn-confirm-sm"
                                disabled={!notice.can_approve || isBusy}
                                title={notice.approve_block_reason || "Approve notice"}
                                onClick={() =>
                                  setConfirmAction({ id: notice.id, type: "approve" })
                                }
                              >
                                Approve
                              </Button>
                              <Button
                                type="button"
                                className="btn-reject-sm"
                                disabled={isBusy}
                                onClick={() =>
                                  setConfirmAction({ id: notice.id, type: "reject" })
                                }
                              >
                                Reject
                              </Button>
                            </>
                          )}
                        </>
                      )}
                    </div>
                  </div>

                  {notice.review_status === "pending" &&
                    !notice.can_approve &&
                    notice.approve_block_reason && (
                      <div className="approve-block-reason">
                        Approve blocked: {notice.approve_block_reason}
                      </div>
                    )}

                  {rowErrorById[notice.id] && (
                    <div className="alert-error" role="alert" style={{ marginTop: "0.5rem" }}>
                      {rowErrorById[notice.id]}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}

        {/* Pagination */}
        {noticesTotal > PAGE_SIZE && (
          <div className="pagination-bar">
            <span className="muted-note">
              Showing {rangeStart}–{rangeEnd} of {noticesTotal}
            </span>
            <div className="pagination-buttons">
              <Button
                type="button"
                className="btn-secondary"
                disabled={page === 0 || noticesLoading}
                onClick={() => setPage((p) => Math.max(0, p - 1))}
              >
                ← Previous
              </Button>
              <span className="muted-note">
                Page {page + 1} of {totalPages}
              </span>
              <Button
                type="button"
                className="btn-secondary"
                disabled={page + 1 >= totalPages || noticesLoading}
                onClick={() => setPage((p) => p + 1)}
              >
                Next →
              </Button>
            </div>
          </div>
        )}
      </section>

      {/* Card C: Add a Real Notice (Collapsible) */}
      <section className="panel-card notices-card" aria-label="Add a real notice">
        <div className="panel-header" style={{ marginBottom: addFormOpen ? "0.75rem" : 0 }}>
          <div>
            <h2>Add a Real Notice</h2>
            <p className="muted-note" style={{ margin: "0.2rem 0 0 0" }}>
              Stage a hand-collected government notice into the pending review queue.
            </p>
          </div>
          <Button
            type="button"
            className="btn-secondary"
            aria-expanded={addFormOpen}
            onClick={() => setAddFormOpen((open) => !open)}
          >
            {addFormOpen ? "Collapse form ▲" : "Add notice ▼"}
          </Button>
        </div>

        {addFormOpen && (
          <>
            <div className="info-banner" role="note">
              Only add notices you have checked on the official page. Example and local URLs are
              rejected.
            </div>

            <form className="panel-form" onSubmit={handleSubmitManualNotice} noValidate>
              <div className="form-grid notices-form-grid">
                <label className="form-field">
                  <span>Title *</span>
                  <input
                    type="text"
                    required
                    maxLength={255}
                    placeholder="e.g., Grade separator tender at Goripalayam"
                    value={manualForm.title}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, title: e.target.value }))
                    }
                  />
                  {manualFieldErrors.title && (
                    <span className="field-error-text">{manualFieldErrors.title}</span>
                  )}
                </label>

                <label className="form-field">
                  <span>Source URL *</span>
                  <input
                    type="url"
                    required
                    maxLength={255}
                    placeholder="https://madurai.nic.in/..."
                    value={manualForm.source_url}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, source_url: e.target.value }))
                    }
                  />
                  {manualFieldErrors.source_url && (
                    <span className="field-error-text">{manualFieldErrors.source_url}</span>
                  )}
                </label>

                <label className="form-field">
                  <span>Source authority *</span>
                  <input
                    type="text"
                    required
                    maxLength={160}
                    placeholder="e.g., madurai.nic.in / CMRL / NHAI"
                    value={manualForm.source_name}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, source_name: e.target.value }))
                    }
                  />
                  {manualFieldErrors.source_name && (
                    <span className="field-error-text">{manualFieldErrors.source_name}</span>
                  )}
                </label>

                <label className="form-field">
                  <span>Locality (optional)</span>
                  <select
                    value={manualForm.locality_id}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, locality_id: e.target.value }))
                    }
                  >
                    <option value="">Auto-detect from text</option>
                    {localities.map((loc) => (
                      <option key={loc.locality_id} value={String(loc.locality_id)}>
                        {loc.locality_name}
                      </option>
                    ))}
                  </select>
                  {manualFieldErrors.locality_id && (
                    <span className="field-error-text">{manualFieldErrors.locality_id}</span>
                  )}
                </label>

                <label className="form-field">
                  <span>Project type (optional)</span>
                  <select
                    value={manualForm.project_type}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, project_type: e.target.value }))
                    }
                  >
                    <option value="">Auto-detect from text</option>
                    {PROJECT_TYPES.map((pt) => (
                      <option key={pt} value={pt}>
                        {formatLabel(pt)}
                      </option>
                    ))}
                  </select>
                  {manualFieldErrors.project_type && (
                    <span className="field-error-text">{manualFieldErrors.project_type}</span>
                  )}
                </label>

                <label className="form-field">
                  <span>Project status (optional)</span>
                  <select
                    value={manualForm.status}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, status: e.target.value }))
                    }
                  >
                    <option value="">Auto-detect from text</option>
                    {PROJECT_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {formatLabel(st)}
                      </option>
                    ))}
                  </select>
                  {manualFieldErrors.status && (
                    <span className="field-error-text">{manualFieldErrors.status}</span>
                  )}
                </label>

                <label className="form-field">
                  <span>Published date (optional)</span>
                  <input
                    type="date"
                    value={manualForm.published_date}
                    onChange={(e) =>
                      setManualForm((prev) => ({ ...prev, published_date: e.target.value }))
                    }
                  />
                  {manualFieldErrors.published_date && (
                    <span className="field-error-text">{manualFieldErrors.published_date}</span>
                  )}
                </label>
              </div>

              <label className="form-field">
                <span>Pasted notice text * (min 20 characters)</span>
                <textarea
                  rows={4}
                  required
                  placeholder="Paste the official notice description or tender excerpt..."
                  value={manualForm.raw_text}
                  onChange={(e) =>
                    setManualForm((prev) => ({ ...prev, raw_text: e.target.value }))
                  }
                />
                {manualFieldErrors.raw_text && (
                  <span className="field-error-text">{manualFieldErrors.raw_text}</span>
                )}
              </label>

              <div className="form-actions">
                <Button type="submit" className="btn-primary" disabled={manualSubmitting}>
                  {manualSubmitting ? "Staging notice..." : "Stage notice for review"}
                </Button>
              </div>
            </form>

            {manualError && (
              <div className="alert-error" role="alert">
                {manualError}
              </div>
            )}
            {manualSuccess && (
              <div className="alert-success" role="status">
                {manualSuccess}
              </div>
            )}
          </>
        )}
      </section>

      {/* Card D: Approved & Seeded Projects */}
      <section className="panel-card notices-card" aria-label="Approved and seeded projects">
        <div className="panel-header">
          <div>
            <h2>Approved &amp; Seeded Projects</h2>
            <p className="muted-note" style={{ margin: "0.2rem 0 0 0" }}>
              Combined view of human-approved real notices and seeded synthetic demo projects.
            </p>
          </div>
          <span className="zone-chip">
            {approvedProjectCount} approved · {seededProjectCount} seeded
          </span>
        </div>

        <div className="queue-toolbar">
          <div className="status-filter-group" role="group" aria-label="Filter projects by source">
            {[
              { id: "all", label: "All sources" },
              { id: "approved_notice", label: "Approved notices" },
              { id: "seed", label: "Seeded / synthetic" },
            ].map((opt) => (
              <Button
                key={opt.id}
                type="button"
                className={`filter-pill ${projectSourceFilter === opt.id ? "active" : ""}`}
                onClick={() => setProjectSourceFilter(opt.id)}
              >
                {opt.label}
              </Button>
            ))}
          </div>

          <label className="form-field compact-inline-field">
            <span className="sr-only">Filter projects by locality</span>
            <select
              className="compact-select"
              value={projectLocalityFilter}
              onChange={(e) => setProjectLocalityFilter(e.target.value)}
            >
              <option value="all">All localities</option>
              {localities.map((loc) => (
                <option key={loc.locality_id} value={String(loc.locality_id)}>
                  {loc.locality_name}
                </option>
              ))}
            </select>
          </label>
        </div>

        {approvedProjectCount === 0 && seededProjectCount > 0 && (
          <div className="info-banner" role="status">
            There are currently <strong>0 approved real-notice projects</strong>. The projects shown
            below are seeded/synthetic demo entries until a real notice is approved from the queue
            above.
          </div>
        )}

        {projectsError ? (
          <ErrorNotice message={projectsError} onRetry={loadProjects} />
        ) : projectsLoading && effectiveProjects.length === 0 ? (
          <p className="muted-note" style={{ marginTop: "0.85rem" }}>
            Loading approved and seeded projects...
          </p>
        ) : filteredProjects.length === 0 ? (
          <div className="empty-state-box">
            {seededProjectCount === 0 && projectSourceFilter !== "approved_notice" ? (
              <>
                No seeded demo projects found. Run <code>scripts\reset_demo.ps1</code> (and confirm{" "}
                <code>data/seed/infrastructure_projects.json</code> is present) to load them.
              </>
            ) : (
              <>
                No projects match the current filter.
                {projectSourceFilter === "approved_notice" && approvedProjectCount === 0 && (
                  <> Approve a real notice in the Review Queue above to see it here.</>
                )}
              </>
            )}
          </div>
        ) : (
          <div className="projects-grid">
            {filteredProjects.map((proj, idx) => {
              const isApprovedNotice = proj.source_kind === "approved_notice";
              const canSimulate = Boolean(
                onSimulateProject && proj.simulator_status && proj.simulator_project_type
              );
              return (
                <article
                  key={`${proj.source_kind}-${proj.name}-${proj.locality_id ?? idx}`}
                  className="project-card"
                >
                  <div className="project-card-top">
                    <h3 className="project-card-title">{proj.name}</h3>
                    <div className="evidence-inline-row">
                      <EvidenceBadge
                        kind={getProjectEvidenceKind(proj)}
                        sourceNote={
                          isApprovedNotice
                            ? `Approved notice promoted by reviewer (${proj.source_authority || "local queue"})`
                            : proj.note || "Seeded synthetic infrastructure project"
                        }
                      />
                      {shouldShowNewsNoteBadge(proj) && (
                        <EvidenceBadge
                          kind="news_note"
                          label={NEWS_REPORT_BADGE_LABEL}
                          sourceNote={getNewsNoteSourceDescription(proj)}
                        />
                      )}
                    </div>
                  </div>

                  <div className="project-card-meta">
                    <span className="zone-chip">Type: {formatLabel(proj.project_type)}</span>
                    <span className="zone-chip">Status: {formatLabel(proj.status)}</span>
                    {proj.locality_name && (
                      <span className="zone-chip">Locality: {proj.locality_name}</span>
                    )}
                  </div>

                  <div className="project-card-footer">
                    <div className="project-source-info">
                      <span className="muted-note">Source: {proj.source_authority}</span>
                      {proj.source_url && (
                        <a
                          href={proj.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="external-link"
                        >
                          {isApprovedNotice
                            ? getSubmittedNoticeLinkLabel()
                            : getSourceLinkLabel(proj)}{" "}↗
                        </a>
                      )}
                    </div>

                    {canSimulate && (
                      <Button
                        type="button"
                        className="btn-simulate-sm"
                        onClick={() => onSimulateProject(proj)}
                      >
                        Simulate in What-If →
                      </Button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
