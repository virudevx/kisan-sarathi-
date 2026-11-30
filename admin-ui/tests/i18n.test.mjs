import test from "node:test";
import assert from "node:assert/strict";
import {
  formatT,
  getStatusValidationError,
  getTranslations,
  translateCategory,
  translateStatus,
  translateUrgency,
  UI_LANGS,
} from "../src/i18n.js";

function collectLeafKeys(obj, prefix = "") {
  const keys = [];
  for (const [k, v] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      keys.push(...collectLeafKeys(v, path));
    } else {
      keys.push(path);
    }
  }
  return keys.sort();
}

test("all three UI languages have identical complete key coverage and non-empty strings", () => {
  const baseKeys = collectLeafKeys(getTranslations("en"));
  assert.ok(baseKeys.length > 100);

  for (const lang of UI_LANGS) {
    const dict = getTranslations(lang);
    const keys = collectLeafKeys(dict);
    assert.deepEqual(keys, baseKeys, `Missing/extra i18n keys for ${lang}`);
    for (const k of keys) {
      const val = k.split(".").reduce((acc, part) => acc[part], dict);
      assert.equal(typeof val, "string");
      assert.ok(val.trim().length > 0, `Empty translation string for ${lang}.${k}`);
    }
  }
});

test("category, status, urgency, and template formatting helpers work across en, hi, mr", () => {
  for (const lang of UI_LANGS) {
    assert.ok(translateCategory("PM_KISAN", lang).length > 3);
    assert.ok(translateStatus("REGISTERED_INTERNAL", lang).length > 3);
    assert.ok(translateUrgency("HIGH", lang).length > 1);
    assert.ok(getStatusValidationError("missing_official_ref", lang).length > 5);
  }
  assert.equal(formatT("Hello {name} ({count})", { name: "Kisan", count: 2 }), "Hello Kisan (2)");
});
