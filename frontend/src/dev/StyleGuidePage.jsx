import React, { useMemo, useState } from "react";
import tokensCssRaw from "../styles/tokens.css?raw";
import {
  DECLARED_CONTRAST_PAIRS,
  contrastRatio,
  parseTokensCss,
} from "../styles/contrastMath";
import { EVIDENCE_KIND_ORDER, EVIDENCE_KINDS } from "../data/evidenceKinds";
import EvidenceBadge from "../components/EvidenceBadge";
import {
  EmptyState,
  ErrorState,
  LoadingState,
  OfflineState,
  OfflineStrip,
} from "../components/RequestStates";
import {
  Badge,
  Button,
  Card,
  Checkbox,
  DataTable,
  Divider,
  Drawer,
  Field,
  ICON_NAMES,
  Icon,
  IconButton,
  KeyValueList,
  NumberInput,
  SegmentedControl,
  Select,
  Stat,
  Switch,
  Tabs,
  TextInput,
} from "../ui";

// Unique sentinel verified absent from production `dist/` builds in STEP 5.
const DEV_SENTINEL = "DEV_ONLY_STYLEGUIDE_SENTINEL_DO_NOT_SHIP";

const TYPE_SCALE_ITEMS = [
  { token: "--text-2xl (32px / 1.15)", size: "var(--text-2xl)", lh: "var(--leading-2xl)", font: "var(--font-serif)", sample: "₹9,428.26 / sq ft — Survey Headline Figure (Serif)" },
  { token: "--text-xl (24px / 1.25)", size: "var(--text-xl)", lh: "var(--leading-xl)", font: "var(--font-serif)", sample: "Madurai Parcel Valuation Register (Page Title Serif)" },
  { token: "--text-lg (20px / 1.35)", size: "var(--text-lg)", lh: "var(--leading-lg)", font: "var(--font-sans)", sample: "Section Heading — Locality & Conformal Range" },
  { token: "--text-md (16px / 1.5)", size: "var(--text-md)", lh: "var(--leading-md)", font: "var(--font-sans)", sample: "Card Title — Three-Way Benchmark Comparison" },
  { token: "--text-base (14px / 1.5)", size: "var(--text-base)", lh: "var(--leading-base)", font: "var(--font-sans)", sample: "Body text — Split conformal 80% interval calibrated on 1,200 held-out synthetic parcels." },
  { token: "--text-sm (13px / 1.4)", size: "var(--text-sm)", lh: "var(--leading-sm)", font: "var(--font-sans)", sample: "Table cell & field label — Distance to Madurai Junction: 1.59 km" },
  { token: "--text-xs (12px / 1.35)", size: "var(--text-xs)", lh: "var(--leading-xs)", font: "var(--font-sans)", sample: "UPPERCASE METADATA & PROVENANCE TAGS · AS OF 2026-10-01" },
];

const SAMPLE_COMPARABLES = [
  {
    id: "S-104",
    surveyRef: "SAMPLE-123/4A",
    locality: "Simmakkal (Sample)",
    zone: "Urban Core",
    landType: "Residential",
    areaSqft: "1,724.00",
    roadFt: "30",
    distCentreKm: "0.98",
    rateInr: "₹9,505.84",
    totalInr: "₹1,63,88,068.16",
  },
  {
    id: "S-209",
    surveyRef: "SAMPLE-88/2B1",
    locality: "Tallakulam (Sample)",
    zone: "Urban Core",
    landType: "Commercial",
    areaSqft: "12,450.50",
    roadFt: "60",
    distCentreKm: "2.35",
    rateInr: "₹14,280.00",
    totalInr: "₹17,77,93,140.00",
  },
  {
    id: "S-315",
    surveyRef: "SAMPLE-41/7C",
    locality: "Othakadai (Sample)",
    zone: "Peri-Urban",
    landType: "Residential",
    areaSqft: "2,400.00",
    roadFt: "24",
    distCentreKm: "8.40",
    rateInr: "₹1,410.38",
    totalInr: "₹33,84,912.00",
  },
];

const WIDE_COLUMNS = [
  { key: "id", header: "Ref ID" },
  { key: "surveyRef", header: "Sample Survey No." },
  { key: "locality", header: "Locality" },
  { key: "zone", header: "Zone" },
  { key: "landType", header: "Classification" },
  { key: "areaSqft", header: "Plot Area (sq ft)", numeric: true },
  { key: "roadFt", header: "Road Width (ft)", numeric: true },
  { key: "distCentreKm", header: "Centre Dist (km)", numeric: true },
  { key: "rateInr", header: "Rate / sq ft", numeric: true },
  { key: "totalInr", header: "Total Value (INR)", numeric: true },
];

export default function StyleGuidePage() {
  const [activeTab, setActiveTab] = useState("overview");
  const [segMode, setSegMode] = useState("locality");
  const [locality, setLocality] = useState("simmakkal");
  const [area, setArea] = useState("1724");
  const [excludeSnap, setExcludeSnap] = useState(true);
  const [liveRecheck, setLiveRecheck] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const parsedTokens = useMemo(() => parseTokensCss(tokensCssRaw), []);

  const contrastRows = useMemo(
    () =>
      DECLARED_CONTRAST_PAIRS.map((pair, idx) => {
        const fgHex = parsedTokens[pair.fg] || "#000000";
        const bgHex = parsedTokens[pair.bg] || "#FFFFFF";
        const ratio = contrastRatio(fgHex, bgHex);
        return {
          id: idx + 1,
          ...pair,
          fgHex,
          bgHex,
          ratioText: `${ratio.toFixed(2)}:1`,
          passes: ratio >= pair.minRatio,
        };
      }),
    [parsedTokens]
  );

  return (
    <div
      data-styleguide-sentinel={DEV_SENTINEL}
      style={{
        minHeight: "100vh",
        backgroundColor: "var(--color-page)",
        color: "var(--color-text)",
        fontFamily: "var(--font-sans)",
      }}
    >
      <div
        style={{
          backgroundColor: "var(--color-amber-soft)",
          color: "var(--color-amber)",
          borderBottom: "1px solid var(--color-amber-border)",
          padding: "var(--space-2) var(--space-6)",
          fontSize: "var(--text-xs)",
          fontWeight: 600,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "var(--space-3)",
          flexWrap: "wrap",
        }}
      >
        <span>
          DEV-ONLY DESIGN SYSTEM &amp; STYLE GUIDE (#styleguide) — All figures on this page are
          labelled sample values for visual inspection. Excluded from production builds.
        </span>
        <a
          href="#"
          style={{ color: "var(--color-amber)", textDecoration: "underline" }}
        >
          Return to live app
        </a>
      </div>

      <div
        style={{
          maxWidth: "1280px",
          margin: "0 auto",
          padding: "var(--space-6) var(--space-4) var(--space-12)",
          display: "flex",
          flexDirection: "column",
          gap: "var(--space-6)",
        }}
      >
        <header
          style={{
            borderBottom: "1px solid var(--color-border-strong)",
            paddingBottom: "var(--space-4)",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-end",
            gap: "var(--space-4)",
            flexWrap: "wrap",
          }}
        >
          <div>
            <p
              style={{
                margin: 0,
                fontSize: "var(--text-xs)",
                fontWeight: 700,
                letterSpacing: "0.06em",
                textTransform: "uppercase",
                color: "var(--color-muted)",
              }}
            >
              Madurai Land Intelligence · Survey-Sheet Visual Foundation
            </p>
            <h1
              style={{
                margin: "4px 0 0",
                fontFamily: "var(--font-serif)",
                fontSize: "var(--text-2xl)",
                lineHeight: "var(--leading-2xl)",
              }}
            >
              Forest &amp; Sand Design System
            </h1>
          </div>
          <Button
            variant="primary"
            leadingIcon="layers"
            onClick={() => setDrawerOpen(true)}
          >
            Open Slide-Over Drawer
          </Button>
        </header>

        {/* 1. Realistic Survey Result Panel Composition */}
        <Card
          title="1. Sample Survey Valuation Result Composition (Sample Data)"
          subtitle="Demonstrates typographic hierarchy, single serif headline figure, tabular numerals, KeyValueList, and DataTable without nested box clutter."
          actions={<EvidenceBadge kind="synthetic" label="Sample composition only" />}
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
              gap: "var(--space-5)",
              alignItems: "start",
            }}
          >
            <Stat
              headline
              label="Estimated Land Rate (Sample)"
              value="₹9,428.26"
              unit="/ sq ft"
              subtext="80% conformal band: ₹7,924.17 – ₹10,932.34 / sq ft"
              badge={<EvidenceBadge kind="ml_estimate" />}
            />
            <Stat
              label="Estimated Plot Total (1,724 sq ft)"
              value="₹1,62,54,320"
              subtext="Asking gap: -9.85% (Within Fair Band)"
              badge={<Badge tone="success">Fair Band</Badge>}
            />
            <Stat
              emphasis="accent"
              label="Infrastructure Scenario (+5.2%)"
              value="₹9,918.53"
              unit="/ sq ft"
              subtext="Sample rule-based base overlay"
              badge={<EvidenceBadge kind="rule_based" />}
            />
          </div>

          <Divider label="Parcel Register Summary (Sample)" />

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
              gap: "var(--space-6)",
            }}
          >
            <KeyValueList
              items={[
                { label: "Locality (Sample)", value: "Simmakkal (Urban Core)" },
                { label: "Plot Area", value: "1,724.00 sq ft" },
                { label: "Fronting Road Width", value: "30.0 ft" },
              ]}
            />
            <KeyValueList
              items={[
                { label: "Guideline Reference (Sample)", value: "₹7,800.00 / sq ft" },
                { label: "Comparable Median (5 rows)", value: "₹9,659.55 / sq ft" },
                { label: "Estimate Reliability", value: "High (In-range)" },
              ]}
            />
          </div>
        </Card>

        {/* 2. Colour Swatches & Live Measured WCAG Contrast */}
        <Card
          title="2. Forest & Sand Tokens & Measured WCAG 2.1 Contrast Ratios"
          subtitle="Parsed directly from tokens.css. Every normal text pair >= 4.5:1; large text (>=24px) & interactive boundaries >= 3.0:1."
        >
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))",
              gap: "var(--space-3)",
            }}
          >
            {contrastRows.slice(0, 18).map((row) => (
              <div
                key={row.id}
                style={{
                  border: "1px solid var(--color-border)",
                  borderRadius: "var(--radius-sm)",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    backgroundColor: row.bgHex,
                    color: row.fgHex,
                    padding: "var(--space-3)",
                    borderBottom: "1px solid var(--color-border)",
                    fontWeight: 700,
                    fontSize: row.category === "large-text" ? "var(--text-xl)" : "var(--text-base)",
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "baseline",
                  }}
                >
                  <span>Aa ₹9,428</span>
                  <span className="ui-tabular" style={{ fontSize: "var(--text-xs)" }}>
                    {row.ratioText}
                  </span>
                </div>
                <div
                  style={{
                    padding: "var(--space-2) var(--space-3)",
                    backgroundColor: "var(--color-surface)",
                    fontSize: "var(--text-xs)",
                  }}
                >
                  <div style={{ fontWeight: 600 }}>{row.label}</div>
                  <div style={{ color: "var(--color-muted)", fontFamily: "var(--font-mono)" }}>
                    {row.fgHex} on {row.bgHex}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </Card>

        {/* 3. Typography & Icons */}
        <Card
          title="3. System Typography Scale & Inline Stroke SVG Icons"
          subtitle="Offline-safe system font stacks only. 15 hand-written stroke icons at 16px and 20px."
        >
          <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
            {TYPE_SCALE_ITEMS.map((t) => (
              <div
                key={t.token}
                style={{
                  borderBottom: "1px solid var(--color-border)",
                  paddingBottom: "var(--space-2)",
                }}
              >
                <div
                  style={{
                    fontSize: "var(--text-xs)",
                    fontFamily: "var(--font-mono)",
                    color: "var(--color-muted)",
                  }}
                >
                  {t.token}
                </div>
                <div
                  style={{
                    fontSize: t.size,
                    lineHeight: t.lh,
                    fontFamily: t.font,
                    marginTop: "2px",
                  }}
                >
                  {t.sample}
                </div>
              </div>
            ))}
          </div>

          <Divider label="Inline Stroke Icons (16px & 20px)" />

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(145px, 1fr))",
              gap: "var(--space-2)",
            }}
          >
            {ICON_NAMES.map((name) => (
              <div
                key={name}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "var(--space-2)",
                  padding: "var(--space-2)",
                  border: "1px solid var(--color-border)",
                  borderRadius: "var(--radius-xs)",
                  fontSize: "var(--text-xs)",
                  fontFamily: "var(--font-mono)",
                }}
              >
                <Icon name={name} size={16} />
                <Icon name={name} size={20} />
                <span>{name}</span>
              </div>
            ))}
          </div>
        </Card>

        {/* 4. Buttons, Inputs, Selection Controls & Non-Wrapping Tabs */}
        <Card
          title="4. Interactive Primitives & States (Default, Loading, Disabled, Error)"
          subtitle="Minimum 36px desktop / 44px touch hit targets, 3:1 control borders, 2px forest focus rings."
        >
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "var(--space-3)",
              alignItems: "center",
            }}
          >
            <Button variant="primary" leadingIcon="check">
              Primary Action
            </Button>
            <Button variant="secondary" leadingIcon="filter">
              Secondary
            </Button>
            <Button variant="quiet" trailingIcon="external-link">
              Quiet Link
            </Button>
            <Button variant="danger">Danger</Button>
            <Button variant="primary" size="sm">
              Small
            </Button>
            <Button variant="primary" loading loadingLabel="Calculating…">
              Submit
            </Button>
            <Button variant="secondary" disabled>
              Disabled
            </Button>
            <IconButton icon="refresh" label="Refresh sample" />
            <IconButton icon="key" label="Open evidence key" variant="quiet" />
            <IconButton icon="close" label="Remove item" variant="danger" />
          </div>

          <Divider label="Form Fields & Validation States" />

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))",
              gap: "var(--space-4)",
            }}
          >
            <Field label="Locality" required hint="18 covered Madurai micro-markets">
              <Select
                value={locality}
                onChange={(e) => setLocality(e.target.value)}
                options={[
                  { value: "simmakkal", label: "Simmakkal (Urban Core)" },
                  { value: "tallakulam", label: "Tallakulam (Urban Core)" },
                  { value: "othakadai", label: "Othakadai (Peri-Urban)" },
                ]}
              />
            </Field>

            <Field label="Plot Area" required hint="Tabular lining numerals">
              <NumberInput
                unit="sq ft"
                min="1"
                value={area}
                onChange={(e) => setArea(e.target.value)}
              />
            </Field>

            <Field
              label="Asking Rate (Error State)"
              error="Enter a positive rate per sq ft."
            >
              <NumberInput unit="₹ / sq ft" defaultValue="-250" invalid />
            </Field>

            <Field label="Survey Reference (Disabled)">
              <TextInput value="SAMPLE-123/4A (Read-only)" disabled />
            </Field>
          </div>

          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "var(--space-6)",
              alignItems: "center",
              marginTop: "var(--space-4)",
            }}
          >
            <SegmentedControl
              label="Location input mode"
              value={segMode}
              onChange={setSegMode}
              options={[
                { value: "locality", label: "By Locality" },
                { value: "pin", label: "By Map Pin" },
                { value: "disabled_opt", label: "Unavailable", disabled: true },
              ]}
            />
            <Checkbox
              label="Exclude snapshot projects"
              checked={excludeSnap}
              onChange={(e) => setExcludeSnap(e.target.checked)}
            />
            <Switch
              label="Auto-recheck connection"
              checked={liveRecheck}
              onChange={(e) => setLiveRecheck(e.target.checked)}
            />
          </div>

          <Divider label="Keyboard-Accessible Tabs (Never Wraps — Scrolls Horizontally on Narrow Widths)" />

          <Tabs
            label="Sample result sections"
            activeId={activeTab}
            onChange={setActiveTab}
            items={[
              { id: "overview", label: "Summary & Three-Way Check" },
              { id: "drivers", label: "Price Drivers (SHAP)" },
              { id: "comparables", label: "Comparable Parcels (5)" },
              { id: "surroundings", label: "Plot & Nearby Projects" },
              { id: "metadata", label: "Calibration & Provenance" },
            ]}
          />
          <p
            style={{
              margin: "var(--space-3) 0 0",
              fontSize: "var(--text-sm)",
              color: "var(--color-muted)",
            }}
          >
            Active tab panel: <strong>{activeTab}</strong> (use Left/Right Arrow, Home, or End keys
            when focused).
          </p>
        </Card>

        {/* 5. Badges & All 14 Evidence Kinds */}
        <Card
          title="5. Semantic Badges & All 14 EvidenceBadge Provenance Kinds"
          subtitle="Every kind pairs text with a distinct geometric marker: synthetic = amber triangle, official = solid forest shield, unverified = neutral dashed outline."
        >
          <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
            <Badge tone="neutral">Neutral</Badge>
            <Badge tone="success">Confirmed / In-Range</Badge>
            <Badge tone="warning">Low Support</Badge>
            <Badge tone="danger">Outside Coverage</Badge>
            <Badge tone="info">System Audit</Badge>
          </div>

          <Divider label="All 14 Evidence Kinds (13 Core + Unverified Fallback)" />

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fill, minmax(270px, 1fr))",
              gap: "var(--space-3)",
            }}
          >
            {EVIDENCE_KIND_ORDER.map((k) => (
              <div
                key={k}
                style={{
                  padding: "var(--space-2) var(--space-3)",
                  border: "1px solid var(--color-border)",
                  borderRadius: "var(--radius-xs)",
                  display: "flex",
                  flexDirection: "column",
                  gap: "4px",
                  alignItems: "flex-start",
                }}
              >
                <EvidenceBadge kind={k} date="2026-10-01" />
                <span
                  style={{
                    fontSize: "var(--text-xs)",
                    color: "var(--color-muted)",
                    fontFamily: "var(--font-mono)",
                  }}
                >
                  kind="{k}"
                </span>
                <span style={{ fontSize: "var(--text-xs)", color: "var(--color-muted)" }}>
                  {EVIDENCE_KINDS[k].meaning}
                </span>
              </div>
            ))}
          </div>
        </Card>

        {/* 6. DataTable: Wide Overflow + Empty Slot */}
        <Card
          title="6. DataTable — Right-Aligned Tabular Figures, Horizontal Overflow & Empty Slot"
          subtitle="Wide 10-column table scrolls inside its own bordered container without causing page-level horizontal overflow."
        >
          <DataTable
            caption="Sample wide parcel register"
            columns={WIDE_COLUMNS}
            rows={SAMPLE_COMPARABLES}
          />
          <Divider label="Empty Table Slot" />
          <DataTable
            caption="Empty sample table"
            columns={WIDE_COLUMNS.slice(0, 5)}
            rows={[]}
            empty="No matching guideline street records in this locality (sample empty state)."
          />
        </Card>

        {/* 7. Shared Request States */}
        <Card
          title="7. Shared Request States & Global Offline Strip"
          subtitle="Restyled onto tokens & primitives with role='status' / role='alert' preserved."
        >
          <LoadingState label="Loading Madurai locality benchmarks…" />
          <EmptyState
            title="No staged notices match this filter."
            nextStep="Switch the filter to All or run a portal check."
            actionLabel="Reset filter"
            onAction={() => {}}
          />
          <OfflineState
            message="Cannot reach the valuation server while offline."
            note="Showing cached reference locality pins until automatic recheck succeeds."
            onRetry={() => {}}
          />
          <ErrorState
            error={{
              userMessage: "The server encountered a temporary problem while computing comparables.",
              kind: "server",
              status: 503,
              requestId: "sample-req-503-99",
            }}
            onRetry={() => {}}
          />
          <div style={{ border: "1px solid var(--color-border)", borderRadius: "var(--radius-sm)", overflow: "hidden" }}>
            <OfflineStrip visible={true} onRecheck={() => {}} />
          </div>
        </Card>
      </div>

      <Drawer
        open={drawerOpen}
        title="Sample Locality Survey Drawer"
        onClose={() => setDrawerOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setDrawerOpen(false)}>
              Close
            </Button>
            <Button variant="primary" onClick={() => setDrawerOpen(false)}>
              Apply Selection
            </Button>
          </>
        }
      >
        <p style={{ marginTop: 0, fontSize: "var(--text-sm)", color: "var(--color-muted)" }}>
          Keyboard focus is trapped inside this slide-over drawer while open. Press{" "}
          <code>Escape</code> or click the backdrop to close and restore focus to the trigger
          button.
        </p>
        <KeyValueList
          items={[
            { label: "Sample Locality", value: "Simmakkal" },
            { label: "Zone Classification", value: "Urban Core" },
            { label: "Reference Centroid", value: "9.9260° N, 78.1215° E" },
            { label: "Elevation Shadow", value: "var(--shadow-drawer) only" },
          ]}
        />
      </Drawer>
    </div>
  );
}
