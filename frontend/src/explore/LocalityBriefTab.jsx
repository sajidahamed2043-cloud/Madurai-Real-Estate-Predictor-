import React, { useEffect, useMemo, useRef } from "react";
import { fetchLocalityBriefWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import { Badge, Divider } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import { adaptLocalityBrief } from "./localityBriefLogic";

function briefStatusTone(status) {
  const s = String(status || "").toLowerCase();
  if (s === "completed") return "success";
  if (s === "on_hold" || s === "cancelled") return "danger";
  if (s === "proposed" || s === "announced") return "warning";
  return "info";
}

/**
 * Phase 5b Locality Brief tab ("why is the price here").
 * Fetches on open per locality, caches per locality id, uses deterministic templates only.
 */
export default function LocalityBriefTab({ localityId }) {
  const cacheRef = useRef({});
  const req = useApiRequest(
    async ({ signal, args }) => {
      const id = args[0];
      if (cacheRef.current[id]) {
        return cacheRef.current[id];
      }
      const data = await fetchLocalityBriefWithClient(id, { signal });
      cacheRef.current[id] = data;
      return data;
    },
    { immediate: false }
  );

  useEffect(() => {
    if (localityId != null) {
      req.execute(localityId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [localityId]);

  const brief = useMemo(() => adaptLocalityBrief(req.data), [req.data]);

  if (req.state === "loading" && !brief) {
    return <LoadingState label="Loading locality brief…" compact />;
  }
  if (req.state === "offline") {
    return (
      <OfflineState
        message="Locality brief unavailable while the backend is offline."
        onRetry={() => req.execute(localityId)}
      />
    );
  }
  if (req.state === "error") {
    return (
      <ErrorState
        error={req.error}
        fallbackMessage="Could not load the locality brief."
        onRetry={() => {
          delete cacheRef.current[localityId];
          req.execute(localityId);
        }}
      />
    );
  }
  if (!brief) {
    return <LoadingState label="Loading locality brief…" compact />;
  }

  return (
    <div className="exp-brief-stack">
      {/* 1. Price today */}
      <section className="exp-brief-section" aria-label="Price today">
        <div className="exp-detail-price-head">
          <span className="exp-detail-label">Price today</span>
          <EvidenceBadge
            kind={
              brief.priceOrigin === "synthetic"
                ? "synthetic"
                : resolveEvidenceKindFromProvenance(req.data?.price?.provenance)
            }
          />
        </div>
        <div className="exp-detail-price exp-tabular">{brief.pricePerSqftText}</div>
        <div className="exp-detail-meta">
          {brief.priceBasisText} · {brief.parcelCountText}
        </div>
        <div className="exp-brief-stat-row">
          <Badge tone="neutral">{brief.rankText}</Badge>
          <Badge tone="neutral">{brief.vsMedianText}</Badge>
        </div>
      </section>

      {/* 2. What the model responds to here */}
      <Divider label="What the model responds to here" />
      <section className="exp-brief-section" aria-label="Model response drivers">
        <div className="exp-detail-price-head">
          <span className="exp-muted">{brief.driversIntroText}</span>
          <EvidenceBadge
            kind={
              brief.driversOrigin === "synthetic"
                ? "synthetic"
                : resolveEvidenceKindFromProvenance(req.data?.drivers?.provenance)
            }
          />
        </div>
        <div className="exp-detail-meta">
          Base value: <strong className="exp-tabular">{brief.driversBaseText}</strong>
          {brief.driversSampleText ? ` · ${brief.driversSampleText}` : ""}
        </div>
        <p className="exp-muted">{brief.driversMethodText}</p>
        {brief.driverItems.length === 0 ? (
          <p className="exp-muted">No driver breakdown returned for this locality.</p>
        ) : (
          <ul className="exp-brief-drivers">
            {brief.driverItems.map((d) => (
              <li key={d.group} className="exp-brief-driver-row">
                <div className="exp-brief-driver-head">
                  <span className="exp-brief-driver-label">{d.label}</span>
                  <span
                    className={`exp-brief-driver-val exp-tabular exp-dir-${d.direction}`}
                  >
                    {d.direction === "neutral" ? "Near neutral" : d.signedText}
                  </span>
                </div>
                <div className="exp-brief-bar-track" aria-hidden="true">
                  <div
                    className={`exp-brief-bar-fill exp-bar-${d.direction}`}
                    style={{ width: `${d.widthPct}%` }}
                  />
                </div>
                <div className="exp-muted">{d.sentence}</div>
                {d.caption && <div className="exp-muted exp-brief-driver-caption">{d.caption}</div>}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 3. Linked infrastructure */}
      <Divider label={`Linked infrastructure (${brief.projects.length})`} />
      <section className="exp-brief-section" aria-label="Linked infrastructure">
        <p className="exp-muted">{brief.infraNoteText}</p>
        {brief.projects.length === 0 ? (
          <p className="exp-muted">{brief.emptyProjectsText}</p>
        ) : (
          <ul className="exp-project-list">
            {brief.projects.map((p, idx) => (
              <li key={`${p.id || "proj"}-${p.name}-${idx}`} className="exp-project-item">
                <div className="exp-project-name">{p.name}</div>
                <div className="exp-project-meta">
                  <Badge tone={briefStatusTone(p.status)}>Status: {p.statusText}</Badge>
                  <EvidenceBadge
                    kind={resolveEvidenceKindFromProvenance(p.provenance, {
                      context: "project",
                    })}
                  />
                  {p.verified ? (
                    <Badge tone="success">Reviewer approved</Badge>
                  ) : (
                    <Badge tone="neutral">Not verified</Badge>
                  )}
                </div>
                <div className="exp-project-foot">
                  {p.announcedDate && (
                    <span className="exp-muted">Date: {p.announcedDate}</span>
                  )}
                  {p.sourceUrl ? (
                    <a
                      href={p.sourceUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="exp-source-link"
                    >
                      {p.sourceLabel}
                    </a>
                  ) : (
                    <span className="exp-muted">{p.sourceLabel}</span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 4. Guideline value */}
      <Divider label="Guideline value" />
      <section className="exp-brief-section" aria-label="Guideline value">
        <div className="exp-detail-price-head">
          <span className={brief.guidelineAvailable ? "exp-brief-gv-val exp-tabular" : "exp-muted"}>
            {brief.guidelineText}
          </span>
          <EvidenceBadge kind={brief.guidelineAvailable ? "user_entered" : "missing"} />
        </div>
      </section>

      {/* 5. Reference landmarks */}
      <Divider label="Reference landmarks" />
      <section className="exp-brief-section" aria-label="Reference landmarks">
        <p className="exp-muted exp-landmark-disclaimer">{brief.landmarkDisclaimer}</p>
        {brief.landmarks.length === 0 ? (
          <p className="exp-muted">No reference landmarks returned.</p>
        ) : (
          <ul className="exp-landmark-list">
            {brief.landmarks.map((lm) => (
              <li key={lm.category} className="exp-landmark-row">
                <span className="exp-landmark-label">{lm.categoryLabel}</span>
                <span className="exp-landmark-val exp-tabular">
                  {lm.name} — {lm.distanceText}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 6. What we don't know (always shown, never collapsed) */}
      <Divider label="What we don't know" />
      <section className="exp-brief-section" aria-label="Data gaps">
        <ul className="exp-brief-gaps">
          {brief.dataGaps.map((gap) => (
            <li key={gap}>{gap}</li>
          ))}
        </ul>
      </section>

      {/* 7. Trend */}
      <Divider label="Price trend" />
      <section className="exp-brief-section" aria-label="Price trend">
        <p className="exp-muted">{brief.trendReasonText}</p>
      </section>
    </div>
  );
}
