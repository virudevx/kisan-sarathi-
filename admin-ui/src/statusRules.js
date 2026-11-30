import { getStatusValidationError } from "./i18n.js";

export const ALL_STATUSES = [
  "REGISTERED_INTERNAL",
  "READY_FOR_SUBMISSION",
  "SUBMITTED_OFFICIAL",
  "ACKNOWLEDGED_OFFICIAL",
  "UNDER_REVIEW",
  "RESOLVED",
  "REJECTED",
];

export const OFFICIAL_STATUSES = new Set([
  "SUBMITTED_OFFICIAL",
  "ACKNOWLEDGED_OFFICIAL",
  "UNDER_REVIEW",
  "RESOLVED",
  "REJECTED",
]);

export const NOTE_REQUIRED_STATUSES = new Set([
  "ACKNOWLEDGED_OFFICIAL",
  "UNDER_REVIEW",
  "RESOLVED",
  "REJECTED",
]);

export function isOfficialStatus(status) {
  return OFFICIAL_STATUSES.has(status);
}

export const STATUS_BADGE_CLASSES = {
  REGISTERED_INTERNAL: "bg-secondary-fixed/60 text-on-secondary-fixed border-mustard-border/60",
  READY_FOR_SUBMISSION: "bg-surface-container-high text-on-surface border-outline/40",
  SUBMITTED_OFFICIAL: "bg-tertiary text-on-tertiary border-tertiary",
  ACKNOWLEDGED_OFFICIAL: "bg-tertiary-fixed text-on-tertiary-fixed border-tertiary/40",
  UNDER_REVIEW: "bg-secondary-container text-on-secondary-container border-mustard-border",
  RESOLVED: "bg-tertiary text-on-tertiary border-on-tertiary-fixed-variant",
  REJECTED: "bg-error-container text-on-error-container border-error/40",
};

export const URGENCY_BADGE_CLASSES = {
  HIGH: "bg-error-container text-on-error-container border-error/40",
  MEDIUM: "bg-secondary-fixed/60 text-on-secondary-fixed border-mustard-border/60",
  LOW: "bg-surface-container-high text-on-surface-variant border-paper-border",
};

export function validateStatusUpdate({ to_status, note, official_ref, verified }, lang = "en") {
  if (!to_status) {
    return getStatusValidationError("missing_status", lang);
  }
  if (OFFICIAL_STATUSES.has(to_status)) {
    if (!official_ref || !official_ref.trim()) {
      return getStatusValidationError("missing_official_ref", lang);
    }
    if (!verified) {
      return getStatusValidationError("missing_verified", lang);
    }
  }
  if (NOTE_REQUIRED_STATUSES.has(to_status) && (!note || !note.trim())) {
    return getStatusValidationError("missing_note", lang);
  }
  return null;
}
