import test from "node:test";
import assert from "node:assert/strict";
import { combineSpeechSegments } from "../src/speechUtils.js";

test("deduplicates cumulative Android WebSpeech segments", () => {
  const merged = combineSpeechSegments([
    "My",
    "My full name is",
    "My full name is Virendra",
    "My full name is Virendra Berajado",
  ]);
  assert.equal(merged, "My full name is Virendra Berajado");
});

test("keeps distinct sequential speech segments in order", () => {
  const merged = combineSpeechSegments([
    "My soybean crop was damaged",
    "due to heavy rain yesterday.",
  ]);
  assert.equal(merged, "My soybean crop was damaged due to heavy rain yesterday.");
});

test("skips empty segments and exact suffix repeats", () => {
  const merged = combineSpeechSegments(["", "   ", "Hi I'm vising", "Hi I'm vising", "  "]);
  assert.equal(merged, "Hi I'm vising");
});
