import assert from "node:assert/strict";
import test from "node:test";
import {
  EMPTY_PLAN_FORM,
  PLAN_DISCLAIMER,
  SAMPLE_PLOT_VALUES,
  buildPlanPayload,
  computeEnvelopeSvg,
  planFormSignature,
  validatePlanForm,
} from "../planLogic.js";

test("validatePlanForm rejects blank defaults and accepts explicit sample plot", () => {
  const emptyErrs = validatePlanForm(EMPTY_PLAN_FORM);
  assert.ok(emptyErrs.plotWidthFt && emptyErrs.plotDepthFt && emptyErrs.roadWidthFt && emptyErrs.floors);
  assert.deepEqual(validatePlanForm(SAMPLE_PLOT_VALUES), {});
  assert.ok(PLAN_DISCLAIMER.includes("not an approval"));
});

test("planFormSignature changes when any plot input changes", () => {
  const current = planFormSignature(SAMPLE_PLOT_VALUES);
  assert.equal(current, planFormSignature({ ...SAMPLE_PLOT_VALUES }));
  assert.notEqual(
    current,
    planFormSignature({ ...SAMPLE_PLOT_VALUES, plotWidthFt: "41" })
  );
});

test("buildPlanPayload omits blank setbacks instead of assuming zero", () => {
  const payload = buildPlanPayload({
    ...SAMPLE_PLOT_VALUES,
    userFrontSetbackFt: "",
    userRearSetbackFt: "",
    userLeftSetbackFt: "5",
  });
  assert.equal(Object.prototype.hasOwnProperty.call(payload, "user_front_setback_ft"), false);
  assert.equal(Object.prototype.hasOwnProperty.call(payload, "user_rear_setback_ft"), false);
  assert.equal(payload.user_left_setback_ft, "5");
});

test("computeEnvelopeSvg scales feasible buildable rect and suppresses impossible plots", () => {
  const feasible = computeEnvelopeSvg({
    plot_width_ft: "40.00",
    plot_depth_ft: "60.00",
    road_side: "south",
    feasible: true,
    setbacks: {
      front: { value_ft: "10.00" },
      rear: { value_ft: "5.00" },
      left: { value_ft: "5.00" },
      right: { value_ft: "5.00" },
    },
  });
  assert.ok(feasible.buildableRect && feasible.buildableRect.w > 0 && feasible.buildableRect.h > 0);
  assert.ok(feasible.roadRect.y > feasible.plotRect.y + feasible.plotRect.h - 1);

  const impossible = computeEnvelopeSvg({
    plot_width_ft: "20.00",
    plot_depth_ft: "20.00",
    road_side: "north",
    feasible: false,
    setbacks: {
      front: { value_ft: "15.00" },
      rear: { value_ft: "15.00" },
      left: { value_ft: "5.00" },
      right: { value_ft: "5.00" },
    },
  });
  assert.equal(impossible.buildableRect, null);
});
