import React from "react";
import { getTranslations, translateStatus, translateUrgency } from "../i18n.js";
import { isOfficialStatus, STATUS_BADGE_CLASSES, URGENCY_BADGE_CLASSES } from "../statusRules.js";

export function Badge({ label, className = "" }) {
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold border leading-snug ${className}`}
    >
      {label}
    </span>
  );
}

/**
 * Renders status badge paired with explicit "Internal" vs "Verified Official" classification tag
 * to enforce Kisan Saathi's honesty guarantee on every screen.
 */
export function StatusWithTier({ status, uiLang = "en", showTierTag = true }) {
  const t = getTranslations(uiLang);
  const official = isOfficialStatus(status);
  return (
    <div className="inline-flex flex-wrap items-center gap-1.5">
      {showTierTag && (
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider border ${
            official
              ? "bg-tertiary text-on-tertiary border-tertiary"
              : "bg-surface-container-high text-on-surface-variant border-outline/40"
          }`}
        >
          {official ? t.common.verifiedOfficialBadge : t.common.internalBadge}
        </span>
      )}
      <Badge
        label={translateStatus(status, uiLang)}
        className={STATUS_BADGE_CLASSES[status] || "bg-surface-container text-on-surface border-paper-border"}
      />
    </div>
  );
}

export function UrgencyBadge({ urgency, uiLang = "en" }) {
  return (
    <Badge
      label={translateUrgency(urgency, uiLang)}
      className={URGENCY_BADGE_CLASSES[urgency] || "bg-surface-container text-on-surface border-paper-border"}
    />
  );
}
