import React, { useEffect, useMemo, useRef, useState } from "react";
import { postSensitivityWithClient } from "../api/httpClient";
import EvidenceBadge from "../components/EvidenceBadge";
import { EmptyState, ErrorState, LoadingState, OfflineState } from "../components/RequestStates";
import { useApiRequest } from "../hooks/useApiRequest";
import { Button, Card, DataTable, Icon, SegmentedControl } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import { formatInr } from "./formatters";
import {
  adaptSensitivityResponse,
  buildSensitivityPayload,
  computeChartGeometry,
} from "./sensitivityLogic";

const VARY_OPTIONS = [
  { value: "road_width", label: "Road width" },
  { value: "area", label: "Plot area" },
];

function formatXLabel(val, unit) {
  const num = Number(val);
  if (!Number.isFinite(num)) return String(val);
  const rounded = Math.abs(num - Math.round(num)) < 0.05 ? Math.round(num) : Number(num.toFixed(1));
  return `${rounded.toLocaleString("en-IN")}${unit === "ft" ? " ft" : ""}`;
}

/**
 * Hand-built responsive SVG line chart (zero chart libraries) for sensitivity curves.
 */
function SensitivitySvgChart({ viewModel }) {
  const { points, userPoint, inRange, unit, isDiscrete } = viewModel;
  const geom = useMemo(
    () => computeChartGeometry(points, { width: 680, height: 264 }),
    [points]
  );

  if (points.length === 0) {
    return null;
  }

  const userX = userPoint ? Number(userPoint.x) : null;
  const highlighted =
    inRange && userX != null
      ? geom.coords.find((c) => Math.abs(Number(c.x) - userX) < 1e-6) || null
      : null;

  const axisBottomY = geom.padTop + geom.innerHeight;
  const axisRightX = geom.padLeft + geom.innerWidth;
  const xLabelStep = isDiscrete ? 1 : Math.max(1, Math.ceil(geom.coords.length / 6));

  return (
    <div className="val-sens-chart-wrap">
      <svg
        viewBox={`0 0 ${geom.width} ${geom.height}`}
        className="val-sens-svg"
        role="img"
        aria-label={`Model estimate sensitivity curve by ${
          viewModel.vary === "area" ? "plot area" : "road width"
        }`}
      >
        {/* Horizontal gridlines and Y-axis ticks */}
        {geom.yTicks.map((t) => (
          <g key={t.val}>
            <line
              x1={geom.padLeft}
              y1={t.y}
              x2={axisRightX}
              y2={t.y}
              className="val-sens-gridline"
            />
            <text
              x={geom.padLeft - 8}
              y={t.y + 4}
              textAnchor="end"
              className="val-sens-axis-text"
            >
              {formatInr(t.val)}
            </text>
          </g>
        ))}

        {/* Axes */}
        <line
          x1={geom.padLeft}
          y1={geom.padTop}
          x2={geom.padLeft}
          y2={axisBottomY}
          className="val-sens-axis-line"
        />
        <line
          x1={geom.padLeft}
          y1={axisBottomY}
          x2={axisRightX}
          y2={axisBottomY}
          className="val-sens-axis-line"
        />

        {/* Model curve */}
        <polyline points={geom.linePoints} fill="none" className="val-sens-line" />

        {/* Data markers & X-axis labels */}
        {geom.coords.map((pt, idx) => {
          const isUser = highlighted && Math.abs(pt.x - highlighted.x) < 1e-6;
          const showXLabel = isDiscrete || idx % xLabelStep === 0 || idx === geom.coords.length - 1;
          return (
            <g key={`${pt.x}-${idx}`}>
              <circle
                cx={pt.cx}
                cy={pt.cy}
                r={isUser ? 6 : isDiscrete ? 4 : 3}
                className={isUser ? "val-sens-dot-user" : "val-sens-dot"}
              >
                <title>
                  {`${formatXLabel(pt.x, unit)} ${unit === "sq ft" ? "sq ft" : ""}: ${formatInr(
                    pt.price_per_sqft
                  )} / sq ft`}
                </title>
              </circle>
              {showXLabel && (
                <text
                  x={pt.cx}
                  y={axisBottomY + 18}
                  textAnchor="middle"
                  className="val-sens-axis-text"
                >
                  {formatXLabel(pt.x, unit)}
                </text>
              )}
            </g>
          );
        })}

        {/* User point label */}
        {highlighted && (
          <text
            x={Math.min(Math.max(highlighted.cx, geom.padLeft + 36), axisRightX - 36)}
            y={Math.max(highlighted.cy - 12, geom.padTop + 10)}
            textAnchor="middle"
            className="val-sens-user-label"
          >
            Your plot ({formatInr(highlighted.price_per_sqft)})
          </text>
        )}

        {/* X-axis title */}
        <text
          x={geom.padLeft + geom.innerWidth / 2}
          y={geom.height - 6}
          textAnchor="middle"
          className="val-sens-axis-title"
        >
          {viewModel.vary === "area" ? "Plot area (sq ft)" : "Road width (ft)"}
        </text>
      </svg>
    </div>
  );
}

/**
 * "Sensitivity" tab on the Valuate results workspace.
 * Fetches only the active curve on open/toggle, caches repeat requests per valuation.
 */
export default function SensitivityTab({ baseParcelPayload = null, connection = null }) {
  const [vary, setVary] = useState("road_width");
  const [showTable, setShowTable] = useState(false);
  const [cache, setCache] = useState({});
  const lastBaseKeyRef = useRef("");

  const baseKey = baseParcelPayload ? JSON.stringify(baseParcelPayload) : "";
  const reconnectCount = connection?.reconnectCount || 0;

  useEffect(() => {
    if (baseKey !== lastBaseKeyRef.current) {
      lastBaseKeyRef.current = baseKey;
      setCache({});
    }
  }, [baseKey]);

  const sensReq = useApiRequest(
    ({ signal, args }) => postSensitivityWithClient(args[0], { signal }),
    { immediate: false }
  );

  const cachedResponse = cache[vary] || null;
  const activePayload = useMemo(
    () => buildSensitivityPayload(baseParcelPayload, vary),
    [baseParcelPayload, vary]
  );

  useEffect(() => {
    if (!activePayload || cachedResponse) {
      return;
    }
    sensReq.execute(activePayload).then((res) => {
      if (res) {
        setCache((prev) => ({ ...prev, [res.vary]: res }));
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activePayload, cachedResponse, baseKey, vary]);

  // Auto-refetch on offline -> online recovery
  const prevReconnectRef = useRef(reconnectCount);
  useEffect(() => {
    if (reconnectCount <= prevReconnectRef.current) {
      return;
    }
    prevReconnectRef.current = reconnectCount;
    if (activePayload && !cachedResponse && sensReq.state === "offline") {
      sensReq.execute(activePayload).then((res) => {
        if (res) {
          setCache((prev) => ({ ...prev, [res.vary]: res }));
        }
      });
    }
  }, [reconnectCount, activePayload, cachedResponse, sensReq]);

  const viewModel = useMemo(
    () => adaptSensitivityResponse(cachedResponse),
    [cachedResponse]
  );
  const isLoading = !cachedResponse && (sensReq.state === "loading" || sensReq.isRefetching);

  const tableColumns = [
    {
      key: "x",
      header: viewModel?.vary === "area" ? "Plot area (sq ft)" : "Road width (ft)",
      numeric: true,
      render: (row) => {
        const isUser =
          viewModel?.userPoint && Math.abs(Number(row.x) - Number(viewModel.userPoint.x)) < 1e-6;
        return `${Number(row.x).toLocaleString("en-IN")}${isUser ? " (your plot)" : ""}`;
      },
    },
    {
      key: "price_per_sqft",
      header: "Estimate / sq ft",
      numeric: true,
      render: (row) => formatInr(row.price_per_sqft),
    },
    {
      key: "total_value",
      header: "Total value",
      numeric: true,
      render: (row) => formatInr(row.total_value),
    },
  ];

  return (
    <Card
      title="Price sensitivity"
      subtitle="How the model's estimate changes when only this input changes. It describes the model, not the market."
      actions={
        viewModel ? (
          <EvidenceBadge
            kind={
              viewModel.trainingDataOrigin === "synthetic"
                ? "synthetic"
                : resolveEvidenceKindFromProvenance(viewModel.provenance)
            }
            sourceNote={`Trained on ${viewModel.trainingDataOrigin} data`}
          />
        ) : null
      }
    >
      <div className="val-sens-stack">
        <div className="val-sens-controls">
          <SegmentedControl
            label="Input to vary"
            options={VARY_OPTIONS}
            value={vary}
            onChange={(val) => setVary(val)}
          />
        </div>

        {!baseParcelPayload && (
          <EmptyState
            title="Run a valuation first to explore sensitivity."
            nextStep="Submit the plot form on the left, then switch back to this tab."
          />
        )}

        {isLoading && <LoadingState label="Computing sensitivity curve…" compact />}

        {!isLoading && !cachedResponse && sensReq.state === "offline" && (
          <OfflineState
            message="Cannot compute sensitivity curve while the backend is offline."
            note="Your selection is preserved and will load automatically when reconnected."
            onRetry={() => activePayload && sensReq.execute(activePayload)}
          />
        )}

        {!isLoading && !cachedResponse && sensReq.state === "error" && (
          <ErrorState
            error={sensReq.error}
            fallbackMessage="Could not compute the sensitivity curve right now."
            onRetry={() => activePayload && sensReq.execute(activePayload)}
          />
        )}

        {viewModel && viewModel.points.length === 0 && (
          <EmptyState
            title="No sensitivity points were returned."
            nextStep="Retry the request or adjust the plot inputs."
          />
        )}

        {viewModel && viewModel.points.length > 0 && (
          <>
            {!viewModel.inRange && (
              <div className="val-acq-notice" role="status">
                <Icon name="warning" size={16} />
                <p className="val-acq-notice-title">{viewModel.outOfRangeNote}</p>
              </div>
            )}

            {viewModel.isNonMonotone && (
              <div className="val-acq-guideline-note" role="status">
                <Icon name="info" size={16} />
                <span>{viewModel.nonMonotoneNote}</span>
              </div>
            )}

            {viewModel.isFlat && (
              <div className="val-acq-guideline-note" role="status">
                <Icon name="info" size={16} />
                <span>{viewModel.flatNote}</span>
              </div>
            )}

            <SensitivitySvgChart viewModel={viewModel} />

            <div className="val-sens-footer-row">
              <span className="val-muted">
                {viewModel.trainingRange
                  ? `Training range: ${Number(viewModel.trainingRange.min).toLocaleString(
                      "en-IN"
                    )}–${Number(viewModel.trainingRange.max).toLocaleString("en-IN")} ${
                      viewModel.unit
                    }`
                  : ""}
              </span>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowTable((prev) => !prev)}
                aria-expanded={showTable}
              >
                {showTable ? "Hide table" : "Show as table"}
              </Button>
            </div>

            {showTable && (
              <DataTable
                caption={`Sensitivity points for ${
                  viewModel.vary === "area" ? "plot area" : "road width"
                }`}
                columns={tableColumns}
                rows={viewModel.points}
                rowKey={(row, idx) => `${row.x}-${idx}`}
              />
            )}
          </>
        )}
      </div>
    </Card>
  );
}
