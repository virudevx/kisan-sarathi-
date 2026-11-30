import test from "node:test";
import assert from "node:assert/strict";
import { validateStatusUpdate } from "../src/statusRules.js";

test("blocks official status without official_ref", () => {
  const err = validateStatusUpdate({
    to_status: "SUBMITTED_OFFICIAL",
    note: "Submitted",
    official_ref: "   ",
    verified: true,
  });
  assert.match(err, /official_ref/i);
});

test("blocks official status when verified checkbox is unchecked", () => {
  const err = validateStatusUpdate({
    to_status: "SUBMITTED_OFFICIAL",
    note: "Submitted",
    official_ref: "PMFBY-123",
    verified: false,
  });
  assert.match(err, /verified/i);
});

test("requires review note for post-submission transitions", () => {
  const err = validateStatusUpdate({
    to_status: "ACKNOWLEDGED_OFFICIAL",
    note: "",
    official_ref: "PMFBY-123",
    verified: true,
  });
  assert.match(err, /note/i);
});

test("allows READY_FOR_SUBMISSION without official_ref and SUBMITTED_OFFICIAL when verified", () => {
  assert.equal(
    validateStatusUpdate({
      to_status: "READY_FOR_SUBMISSION",
      note: "Checklist complete",
      official_ref: "",
      verified: false,
    }),
    null
  );
  assert.equal(
    validateStatusUpdate({
      to_status: "SUBMITTED_OFFICIAL",
      note: "Portal filed",
      official_ref: "PMFBY-2026-991",
      verified: true,
    }),
    null
  );
});
