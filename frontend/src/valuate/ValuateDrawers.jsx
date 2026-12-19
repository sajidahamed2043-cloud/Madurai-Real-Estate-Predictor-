import React from "react";
import EvidenceBadge from "../components/EvidenceBadge";
import { Badge, Button, Divider, Drawer, Field, NumberInput, TextInput } from "../ui";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";
import {
  INFRA_DERIVED_FIELDS,
  LOCATION_DERIVED_FIELDS,
  STRING_DERIVED_FIELDS,
} from "./valuateLogic";

const LANDMARK_DISPLAY_ORDER = [
  { key: "main_road", feature: "dist_main_road_km", label: "Main road (major junction)" },
  { key: "bus_stand", feature: "dist_bus_stand_km", label: "Bus stand" },
  { key: "railway", feature: "dist_railway_km", label: "Railway station" },
  { key: "hospital", feature: "dist_hospital_km", label: "Major hospital" },
  { key: "school", feature: "dist_school_km", label: "Major school" },
  { key: "commercial_hub", feature: "dist_commercial_hub_km", label: "Commercial hub" },
  { key: "city_centre", feature: "dist_city_centre_km", label: "City centre" },
];

function formatFieldLabel(field) {
  return field.replace(/_/g, " ");
}

/**
 * Read-only drawer showing auto-derived landmarks & location context with provenance badges.
 */
export function DerivedContextDrawer({
  open = false,
  onClose,
  context = null,
  effectiveDerived = {},
  overriddenKeys = new Set(),
}) {
  const landmarks = context?.nearest_landmarks || null;
  const contextKind = resolveEvidenceKindFromProvenance(context?.provenance);

  return (
    <Drawer open={open} title="Derived locality context" onClose={onClose}>
      {!context ? (
        <p className="val-muted">Select a locality first to inspect derived landmark distances.</p>
      ) : (
        <div className="val-drawer-stack">
          <div className="val-drawer-meta-row">
            <span className="val-drawer-loc">
              {context.locality_name} · {context.zone_type} ({context.urban_rural})
            </span>
            <div className="val-badge-row">
              <EvidenceBadge
                kind={contextKind}
                sourceNote="Approximate reference points computed from locality centroid"
              />
              <EvidenceBadge
                kind="seeded_project"
                date={context.as_of_date || ""}
                sourceNote="Infrastructure proximity features from training-time project snapshot"
              />
            </div>
          </div>

          <Divider label="Reference landmarks" />

          {landmarks ? (
            <ul className="val-landmark-list">
              {LANDMARK_DISPLAY_ORDER.map(({ key, feature, label }) => {
                const lm = landmarks[key];
                const isOverridden = overriddenKeys.has(feature);
                const kmVal = isOverridden
                  ? Number(effectiveDerived[feature])
                  : lm
                  ? Number(lm.distance_km)
                  : NaN;
                const kmText = Number.isFinite(kmVal) ? `${kmVal.toFixed(2)} km` : "—";
                return (
                  <li key={key} className="val-landmark-item">
                    <div className="val-landmark-left">
                      <span className="val-landmark-label">{label}</span>
                      <span className="val-landmark-name">{lm?.name || "—"}</span>
                    </div>
                    <div className="val-landmark-right">
                      {isOverridden && <Badge tone="warning">Overridden</Badge>}
                      <span className="val-tabular val-landmark-km">{kmText}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="val-muted">No landmark summary returned for this locality.</p>
          )}

          {context.note && <p className="val-muted val-drawer-note">{context.note}</p>}
        </div>
      )}
    </Drawer>
  );
}

/**
 * Grouped drawer for inspecting and overriding the 24 auto-derived model features.
 */
export function AdvancedOverridesDrawer({
  open = false,
  onClose,
  context = null,
  baseDerived = {},
  effectiveDerived = {},
  overriddenKeys = new Set(),
  onOverride,
  onResetField,
  onResetAll,
}) {
  const overrideCount = overriddenKeys.size;

  function renderFieldGroup(fields) {
    return (
      <div className="val-override-list">
        {fields.map((field) => {
          const isOverridden = overriddenKeys.has(field);
          const isString = STRING_DERIVED_FIELDS.has(field);
          const baseVal = baseDerived[field];
          const currentVal = effectiveDerived[field] ?? "";
          return (
            <div key={field} className="val-override-item">
              <div className="val-override-head">
                <span className="val-override-name">{formatFieldLabel(field)}</span>
                <div className="val-override-actions">
                  {isOverridden && (
                    <>
                      <Badge tone="warning">Overridden</Badge>
                      <Button
                        variant="quiet"
                        size="sm"
                        onClick={() => onResetField && onResetField(field)}
                      >
                        Reset
                      </Button>
                    </>
                  )}
                </div>
              </div>
              <Field
                hint={`Derived: ${baseVal != null ? String(baseVal) : "—"}`}
                className="val-override-field"
              >
                {isString ? (
                  <TextInput
                    value={String(currentVal)}
                    onChange={(e) => onOverride && onOverride(field, e.target.value)}
                  />
                ) : (
                  <NumberInput
                    step="any"
                    value={String(currentVal)}
                    onChange={(e) => onOverride && onOverride(field, e.target.value)}
                  />
                )}
              </Field>
            </div>
          );
        })}
      </div>
    );
  }

  return (
    <Drawer
      open={open}
      title={`Advanced overrides (${overrideCount} active)`}
      onClose={onClose}
      footer={
        overrideCount > 0 ? (
          <Button variant="secondary" size="sm" onClick={onResetAll}>
            Reset all overrides ({overrideCount})
          </Button>
        ) : null
      }
    >
      {!context ? (
        <p className="val-muted">Select a locality first to inspect or override derived values.</p>
      ) : (
        <div className="val-drawer-stack">
          <p className="val-muted val-drawer-note">
            Adjust any auto-derived distance or project snapshot feature for what-if sensitivity.
            Overrides reset automatically when you change locality.
          </p>

          <Divider label="Location & distances (9)" />
          {renderFieldGroup(LOCATION_DERIVED_FIELDS)}

          <Divider label={`Infrastructure snapshot (${context.as_of_date || "snapshot"})`} />
          <p className="val-muted val-drawer-note">
            Project fields reflect the training-time snapshot as of{" "}
            <strong>{context.as_of_date || "2026-10-01"}</strong>.
          </p>
          {renderFieldGroup(INFRA_DERIVED_FIELDS)}
        </div>
      )}
    </Drawer>
  );
}
