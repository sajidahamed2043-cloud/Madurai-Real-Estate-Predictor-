import assert from "node:assert/strict";
import test from "node:test";
import { nextRadioIndex, resolveFocusableRadioIndex } from "../segmentedControlLogic.js";

const OPTS = [
  { value: "a", label: "A" },
  { value: "b", label: "B" },
  { value: "c", label: "C", disabled: true },
  { value: "d", label: "D" },
];

test("resolveFocusableRadioIndex picks active enabled option or falls back to first enabled", () => {
  assert.equal(resolveFocusableRadioIndex(OPTS, "b"), 1);
  assert.equal(resolveFocusableRadioIndex(OPTS, "c"), 0); // disabled falls back to first enabled
  assert.equal(resolveFocusableRadioIndex(OPTS, "missing"), 0);
});

test("nextRadioIndex wraps arrows cleanly, skips disabled, and handles Space/Enter/Home/End", () => {
  assert.equal(nextRadioIndex(OPTS, 0, "ArrowRight"), 1);
  assert.equal(nextRadioIndex(OPTS, 1, "ArrowRight"), 3); // skips disabled index 2
  assert.equal(nextRadioIndex(OPTS, 3, "ArrowRight"), 0); // wraps to start
  assert.equal(nextRadioIndex(OPTS, 0, "ArrowLeft"), 3); // wraps to end
  assert.equal(nextRadioIndex(OPTS, 3, "ArrowUp"), 1); // skips disabled index 2
  assert.equal(nextRadioIndex(OPTS, 1, "ArrowDown"), 3);
  assert.equal(nextRadioIndex(OPTS, 1, " "), 1);
  assert.equal(nextRadioIndex(OPTS, 1, "Enter"), 1);
  assert.equal(nextRadioIndex(OPTS, 1, "Home"), 0);
  assert.equal(nextRadioIndex(OPTS, 1, "End"), 3);
  assert.equal(nextRadioIndex(OPTS, 1, "Tab"), null);
});
