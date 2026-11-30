import React, { useEffect, useState } from "react";
import {
  formatT,
  getTranslations,
  translateCategory,
  translateStatus,
} from "../i18n.js";
import {
  ALL_STATUSES,
  NOTE_REQUIRED_STATUSES,
  OFFICIAL_STATUSES,
  validateStatusUpdate,
} from "../statusRules.js";
import {
  AttachIcon,
  ClipboardIcon,
  MicIcon,
  RefreshIcon,
  SearchIcon,
  ShieldIcon,
  VerifiedSealIcon,
} from "./Icons.jsx";
import { StatusWithTier, UrgencyBadge } from "./StatusBadge.jsx";

const CATEGORIES = [
  "SEED_FERTILIZER",
  "CROP_INSURANCE",
  "PM_KISAN",
  "IRRIGATION_WATER",
  "CROP_DAMAGE_DISEASE",
];

function LoginPage({ onLogin, uiLang = "en" }) {
  const t = getTranslations(uiLang);
  const [email, setEmail] = useState("admin@kisansaathi.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const resp = await fetch("/api/admin/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setError(data.detail || t.admin.loginFailed);
        return;
      }
      localStorage.setItem("ks_admin_token", data.access_token);
      localStorage.setItem("ks_admin_user", JSON.stringify(data.user));
      onLogin(data.access_token, data.user);
    } catch {
      setError(t.admin.loginNetwork);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="w-full bg-surface-container-low py-12 sm:py-16 px-4">
      <div className="max-w-md mx-auto">
        <div className="ks-stitched-panel rounded-2xl p-6 sm:p-8 space-y-6">
          <div className="space-y-2.5 text-center sm:text-left">
            <div className="flex items-center justify-center sm:justify-start gap-2.5">
              <img
                src="/assets/images/heritage-seal.webp"
                alt="Kisan Saathi Seal"
                width="36"
                height="36"
                className="w-9 h-9 rounded-full object-cover border border-paper-border"
              />
              <span className="inline-flex items-center px-2.5 py-0.5 rounded bg-primary text-on-primary text-[11px] font-bold uppercase tracking-wider">
                {t.admin.consoleBadge}
              </span>
            </div>
            <h1 className="font-display font-bold text-2xl sm:text-3xl text-on-surface">
              {t.admin.signInTitle}
            </h1>
            <p className="text-sm text-on-surface-variant leading-relaxed">{t.admin.signInDesc}</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="ks-admin-email" className="block text-xs font-bold uppercase tracking-wider text-on-surface mb-1.5">
                {t.admin.emailLabel}
              </label>
              <input
                id="ks-admin-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="ks-input w-full px-3.5 py-2.5 text-sm"
              />
            </div>

            <div>
              <label htmlFor="ks-admin-password" className="block text-xs font-bold uppercase tracking-wider text-on-surface mb-1.5">
                {t.admin.passwordLabel}
              </label>
              <input
                id="ks-admin-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="ks-input w-full px-3.5 py-2.5 text-sm"
              />
            </div>

            {error && (
              <div
                role="alert"
                className="rounded-lg bg-error-container border border-error/40 px-3.5 py-2.5 text-xs sm:text-sm font-medium text-on-error-container"
              >
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="ks-btn-primary w-full rounded-lg py-2.5 px-4 text-sm font-bold uppercase tracking-wider disabled:opacity-60"
            >
              {loading ? t.admin.signingInBtn : t.admin.signInBtn}
            </button>
          </form>
        </div>
      </div>
    </section>
  );
}

function ComplaintDetail({ code, token, onBack, onUnauthorized, uiLang = "en" }) {
  const t = getTranslations(uiLang);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [toStatus, setToStatus] = useState("");
  const [officialRef, setOfficialRef] = useState("");
  const [verified, setVerified] = useState(false);
  const [note, setNote] = useState("");
  const [submitError, setSubmitError] = useState("");
  const [submitSuccess, setSubmitSuccess] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function loadDetail() {
    setLoading(true);
    setError("");
    try {
      const resp = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (resp.status === 401) {
        onUnauthorized();
        return;
      }
      const data = await resp.json();
      if (!resp.ok) {
        setError(data.detail || t.admin.detailLoadError);
        return;
      }
      setDetail(data);
      if (data.allowed_next_statuses?.length > 0) {
        setToStatus(data.allowed_next_statuses[0]);
      } else {
        setToStatus("");
      }
    } catch {
      setError(t.admin.detailNetworkError);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDetail();
  }, [code]);

  async function handleStatusSubmit(e) {
    e.preventDefault();
    setSubmitError("");
    setSubmitSuccess("");

    const validationErr = validateStatusUpdate(
      {
        to_status: toStatus,
        note,
        official_ref: officialRef,
        verified,
      },
      uiLang
    );
    if (validationErr) {
      setSubmitError(validationErr);
      return;
    }

    setSubmitting(true);
    try {
      const resp = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}/status`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          to_status: toStatus,
          note: note.trim() || null,
          official_ref: officialRef.trim() || null,
          verified,
        }),
      });
      if (resp.status === 401) {
        onUnauthorized();
        return;
      }
      const data = await resp.json();
      if (!resp.ok) {
        setSubmitError(data.detail || t.admin.updateFailed);
        return;
      }
      setSubmitSuccess(formatT(t.admin.updateSuccess, { status: translateStatus(data.status, uiLang) }));
      setNote("");
      setVerified(false);
      await loadDetail();
    } catch {
      setSubmitError(t.admin.updateNetwork);
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 text-sm text-on-surface-variant font-medium">
        {formatT(t.admin.detailLoading, { code })}
      </div>
    );
  }
  if (error || !detail) {
    return (
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-4">
        <button
          type="button"
          onClick={onBack}
          className="ks-btn-ghost px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
        >
          {t.admin.backToComplaints}
        </button>
        <div
          role="alert"
          className="rounded-xl bg-error-container border border-error/40 p-4 text-sm font-medium text-on-error-container"
        >
          {error || t.admin.notFound}
        </div>
      </div>
    );
  }

  const needsOfficial = OFFICIAL_STATUSES.has(toStatus);
  const needsNote = NOTE_REQUIRED_STATUSES.has(toStatus);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="ks-btn-ghost px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
        >
          {t.admin.backToList}
        </button>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-base sm:text-lg font-bold px-3 py-1 rounded-lg bg-surface-container-high border border-paper-border text-primary">
            {detail.code}
          </span>
          <StatusWithTier status={detail.status} uiLang={uiLang} />
          <UrgencyBadge urgency={detail.urgency} uiLang={uiLang} />
        </div>
      </div>

      {/* Explicit Official vs Internal Status Banner */}
      <div
        className={`rounded-2xl border p-4 sm:p-5 text-sm ${
          detail.is_official_submission
            ? "bg-tertiary-fixed/40 border-tertiary/40 text-on-tertiary-fixed"
            : "bg-secondary-fixed/50 border-mustard-border/60 text-on-secondary-fixed"
        }`}
      >
        <p className="font-display font-bold text-base">
          {detail.is_official_submission ? t.admin.officialStatusBanner : t.admin.internalStatusBanner}
        </p>
        <p className="mt-1 text-xs sm:text-sm font-medium">{detail.status_meaning}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left 7 Cols: Dossier Details, Evidence & Transcript */}
        <div className="lg:col-span-7 space-y-6">
          <div className="ks-card-paper rounded-2xl p-5 sm:p-6 space-y-5">
            <h2 className="font-display font-bold text-xl text-on-surface border-b border-paper-border pb-3">
              {t.admin.farmerDetailsTitle}
            </h2>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-sm">
              <div className="bg-surface-container-low rounded-lg p-3 border border-paper-border">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.farmerLabel}
                </span>
                <span className="font-semibold text-on-surface">{detail.farmer.name || t.common.none}</span>
              </div>
              <div className="bg-surface-container-low rounded-lg p-3 border border-paper-border">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.phoneLabel}
                </span>
                <span className="font-mono font-semibold text-primary">{detail.farmer.phone}</span>
              </div>
              <div className="bg-surface-container-low rounded-lg p-3 border border-paper-border">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.locationLabel}
                </span>
                <span className="font-semibold text-on-surface">
                  {[detail.farmer.village, detail.farmer.taluka, detail.farmer.district]
                    .filter(Boolean)
                    .join(", ") || t.common.none}
                </span>
              </div>
              <div className="bg-surface-container-low rounded-lg p-3 border border-paper-border">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.categoryLabel}
                </span>
                <span className="font-semibold text-on-surface">{translateCategory(detail.category, uiLang)}</span>
              </div>
              <div className="bg-surface-container-low rounded-lg p-3 border border-paper-border">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.schemeLabel}
                </span>
                <span className="font-semibold text-on-surface">{detail.scheme || t.common.none}</span>
              </div>
              <div className="bg-surface-container-low rounded-lg p-3 border border-paper-border">
                <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.languageLabel}
                </span>
                <span className="font-semibold uppercase text-on-surface">{detail.farmer.preferred_lang}</span>
              </div>
            </div>

            <div className="space-y-1.5 text-sm">
              <div className="text-xs font-bold uppercase tracking-wider text-on-surface-variant">
                {t.admin.descriptionLabel}
              </div>
              <p className="text-on-surface bg-surface-container-low rounded-xl p-4 border border-paper-border leading-relaxed">
                {detail.description}
              </p>
            </div>

            <div className="space-y-1.5">
              <div className="text-xs font-bold uppercase tracking-wider text-on-surface-variant">
                {t.admin.collectedSlotsLabel}
              </div>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs bg-surface-container-low p-4 rounded-xl border border-paper-border">
                {Object.entries(detail.slots || {}).map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2 border-b border-outline-variant/40 pb-1.5">
                    <dt className="font-bold text-on-surface-variant">{k}</dt>
                    <dd className="text-on-surface font-medium text-right break-words">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            </div>

            {detail.formal_text && (
              <div className="space-y-1.5">
                <div className="text-xs font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.formalDraftLabel}
                </div>
                <pre className="whitespace-pre-wrap text-xs bg-surface-container-low p-4 rounded-xl border border-paper-border text-on-surface font-body leading-relaxed">
                  {detail.formal_text}
                </pre>
              </div>
            )}
          </div>

          {/* Evidence Gallery (Signed URLs only) */}
          <div className="ks-card-paper rounded-2xl p-5 sm:p-6 space-y-4">
            <h2 className="font-display font-bold text-lg text-on-surface">
              {formatT(t.admin.evidenceTitle, { count: detail.evidence?.length || 0 })}
            </h2>
            {!detail.evidence || detail.evidence.length === 0 ? (
              <p className="text-sm text-on-surface-variant">{t.admin.noEvidence}</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {detail.evidence.map((ev) => (
                  <div
                    key={ev.id}
                    className="bg-surface-container-low border border-paper-border rounded-xl p-3.5 space-y-2.5"
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="inline-flex items-center gap-1 font-bold uppercase text-primary">
                        <AttachIcon className="w-3.5 h-3.5" />
                        <span>{ev.kind}</span>
                      </span>
                      <span className="text-on-surface-variant font-mono">{ev.mime}</span>
                    </div>
                    {ev.kind === "photo" && ev.signed_url && (
                      <img
                        src={ev.signed_url}
                        alt={`Evidence ${ev.id}`}
                        loading="lazy"
                        className="w-full h-40 object-cover rounded-lg border border-paper-border bg-surface-container"
                      />
                    )}
                    <a
                      href={ev.signed_url}
                      target="_blank"
                      rel="noreferrer"
                      className="min-h-[44px] inline-flex items-center text-xs font-bold text-primary hover:underline"
                    >
                      {t.admin.openSignedLink}
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Conversation Transcript */}
          <div className="ks-card-paper rounded-2xl p-5 sm:p-6 space-y-4">
            <h2 className="font-display font-bold text-lg text-on-surface">
              {t.admin.transcriptTitle}
            </h2>
            {!detail.conversation_transcript || detail.conversation_transcript.length === 0 ? (
              <p className="text-sm text-on-surface-variant">{t.admin.noTranscript}</p>
            ) : (
              <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
                {detail.conversation_transcript.map((m) => (
                  <div
                    key={m.id}
                    className={`p-3 rounded-xl text-sm border ${
                      m.role === "farmer"
                        ? "bg-secondary-fixed/35 border-mustard-border/40 ml-6"
                        : "bg-surface-container-low border-paper-border mr-6"
                    }`}
                  >
                    <div className="text-[11px] font-bold uppercase tracking-wider text-on-surface-variant mb-1">
                      {m.role}
                      {m.stt_confidence != null
                        ? ` ${formatT(t.admin.sttPct, { pct: Math.round(m.stt_confidence * 100) })}`
                        : ""}
                    </div>
                    <div className="text-on-surface leading-relaxed">{m.content}</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Right 5 Cols: Verification Status Update Form & Status Timeline */}
        <div className="lg:col-span-5 space-y-6">
          <div className="ks-stitched-panel rounded-2xl p-5 sm:p-6 space-y-4">
            <h2 className="font-display font-bold text-xl text-on-surface">
              {t.admin.updateStatusTitle}
            </h2>

            <div className="rounded-xl bg-secondary-fixed/35 border border-mustard-border/50 p-3.5 text-xs text-on-secondary-fixed leading-relaxed">
              <strong>{t.admin.verificationWarningLead}</strong> {t.admin.verificationWarningBody}
            </div>

            {detail.allowed_next_statuses?.length === 0 ? (
              <p className="text-sm text-on-surface-variant font-medium">
                {formatT(t.admin.terminalStatusMsg, { status: translateStatus(detail.status, uiLang) })}
              </p>
            ) : (
              <form onSubmit={handleStatusSubmit} className="space-y-3.5">
                <div>
                  <label htmlFor="ks-admin-next-status" className="block text-xs font-bold uppercase tracking-wider text-on-surface mb-1">
                    {t.admin.nextStatusLabel}
                  </label>
                  <select
                    id="ks-admin-next-status"
                    value={toStatus}
                    onChange={(e) => setToStatus(e.target.value)}
                    className="ks-input w-full px-3 py-2.5 text-sm"
                  >
                    {ALL_STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {translateStatus(s, uiLang)}
                        {detail.allowed_next_statuses.includes(s) ? ` ${t.admin.nextSuffix}` : ""}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="ks-admin-official-ref" className="block text-xs font-bold uppercase tracking-wider text-on-surface mb-1">
                    {t.admin.officialRefLabel} {needsOfficial ? t.admin.requiredTag : t.admin.optionalTag}
                  </label>
                  <input
                    id="ks-admin-official-ref"
                    type="text"
                    placeholder={t.admin.officialRefPlaceholder}
                    value={officialRef}
                    onChange={(e) => setOfficialRef(e.target.value)}
                    required={needsOfficial}
                    className="ks-input w-full px-3.5 py-2.5 text-sm font-mono"
                  />
                </div>

                <div>
                  <label htmlFor="ks-admin-review-note" className="block text-xs font-bold uppercase tracking-wider text-on-surface mb-1">
                    {t.admin.reviewNoteLabel} {needsNote ? t.admin.requiredTag : t.admin.optionalTag}
                  </label>
                  <textarea
                    id="ks-admin-review-note"
                    rows={3}
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    required={needsNote}
                    placeholder={t.admin.reviewNotePlaceholder}
                    className="ks-input w-full px-3.5 py-2.5 text-sm"
                  />
                </div>

                <label className="min-h-[44px] flex items-start gap-2.5 p-3 rounded-xl bg-surface-container-low border border-paper-border text-xs text-on-surface cursor-pointer">
                  <input
                    type="checkbox"
                    checked={verified}
                    onChange={(e) => setVerified(e.target.checked)}
                    className="w-5 h-5 mt-0.5 rounded border-2 border-on-surface accent-tertiary shrink-0"
                  />
                  <span className="leading-snug">
                    {formatT(t.admin.verifiedCheckboxText, {
                      req: needsOfficial ? t.admin.verifiedCheckboxRequired : "",
                    })}
                  </span>
                </label>

                {submitError && (
                  <div
                    role="alert"
                    className="rounded-lg bg-error-container border border-error/40 p-3 text-xs font-medium text-on-error-container"
                  >
                    {submitError}
                  </div>
                )}
                {submitSuccess && (
                  <div
                    role="status"
                    className="rounded-lg bg-tertiary-fixed/40 border border-tertiary/40 p-3 text-xs font-bold text-on-tertiary-fixed"
                  >
                    {submitSuccess}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="ks-btn-primary w-full rounded-lg py-2.5 px-4 text-xs font-bold uppercase tracking-wider disabled:opacity-60"
                >
                  {submitting ? t.admin.updatingBtn : t.admin.updateBtn}
                </button>
              </form>
            )}
          </div>

          {/* Chronological Timeline */}
          <div className="ks-card-paper rounded-2xl p-5 sm:p-6 space-y-4">
            <h2 className="font-display font-bold text-lg text-on-surface">{t.admin.timelineTitle}</h2>
            <ol className="space-y-4 border-l-2 border-outline-variant pl-4">
              {(detail.status_events || []).map((ev) => (
                <li key={ev.id} className="text-xs space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-display font-bold text-sm text-on-surface">
                      {translateStatus(ev.to_status, uiLang)}
                    </span>
                    {ev.verified ? (
                      <span className="px-2 py-0.5 rounded bg-tertiary text-on-tertiary font-bold text-[10px] uppercase tracking-wider">
                        {t.common.verified}
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded bg-surface-container-high text-on-surface-variant font-bold text-[10px] uppercase tracking-wider">
                        {t.common.internalBadge}
                      </span>
                    )}
                  </div>
                  <div className="text-on-surface-variant font-medium">
                    {t.admin.actorLabel} {ev.actor}
                    {ev.official_ref ? ` • ${t.admin.refLabel} ${ev.official_ref}` : ""}
                  </div>
                  {ev.note && (
                    <div className="text-on-surface bg-surface-container-low rounded-lg p-2.5 border border-paper-border">
                      {ev.note}
                    </div>
                  )}
                  <div className="text-[11px] text-on-surface-variant">
                    {new Date(ev.created_at).toLocaleString()}
                  </div>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function AdminSection({ uiLang = "en" }) {
  const t = getTranslations(uiLang);
  const [token, setToken] = useState(() => localStorage.getItem("ks_admin_token") || "");
  const [user, setUser] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("ks_admin_user") || "null");
    } catch {
      return null;
    }
  });

  const [complaints, setComplaints] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [statusFilter, setStatusFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [urgencyFilter, setUrgencyFilter] = useState("");
  const [search, setSearch] = useState("");
  const [selectedCode, setSelectedCode] = useState(null);

  function logout() {
    localStorage.removeItem("ks_admin_token");
    localStorage.removeItem("ks_admin_user");
    setToken("");
    setUser(null);
    setSelectedCode(null);
  }

  async function fetchComplaints() {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams();
      if (statusFilter) params.set("status", statusFilter);
      if (categoryFilter) params.set("category", categoryFilter);
      if (urgencyFilter) params.set("urgency", urgencyFilter);
      if (search.trim()) params.set("search", search.trim());

      const resp = await fetch(`/api/admin/complaints?${params.toString()}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (resp.status === 401) {
        logout();
        return;
      }
      const data = await resp.json();
      setComplaints(data.items || []);
      setTotal(data.total || 0);
    } catch {
      setError(t.admin.loadError);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (token && !selectedCode) {
      fetchComplaints();
    }
  }, [token, statusFilter, categoryFilter, urgencyFilter, selectedCode]);

  if (!token) {
    return (
      <LoginPage
        uiLang={uiLang}
        onLogin={(tk, u) => {
          setToken(tk);
          setUser(u);
        }}
      />
    );
  }

  if (selectedCode) {
    return (
      <ComplaintDetail
        code={selectedCode}
        token={token}
        uiLang={uiLang}
        onBack={() => setSelectedCode(null)}
        onUnauthorized={logout}
      />
    );
  }

  const officialCount = complaints.filter((c) => c.is_official_submission).length;
  const internalCount = complaints.length - officialCount;
  const hasFilters = Boolean(statusFilter || categoryFilter || urgencyFilter || search.trim());

  return (
    <div className="flex flex-col w-full">
      {/* Top Heritage Ledger Header with Live Counters */}
      <section className="w-full bg-surface-container-high border-b border-outline-variant/50 py-6">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col lg:flex-row lg:items-center justify-between gap-5">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="px-2.5 py-0.5 rounded bg-primary text-on-primary text-[11px] font-bold uppercase tracking-widest">
                {t.admin.consoleBadge}
              </span>
              <span className="text-xs font-medium text-on-surface-variant">
                {formatT(t.admin.signedInAs, { email: user?.email || "" })}
              </span>
            </div>
            <h1 className="font-display font-bold text-2xl sm:text-3xl text-primary">
              {formatT(t.admin.consoleHeading, { count: total })}
            </h1>
            <p className="text-xs sm:text-sm text-on-surface-variant max-w-2xl">{t.admin.intakeLead}</p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="bg-surface-container-lowest border border-paper-border px-4 py-2.5 rounded-xl flex items-center gap-2.5 shadow-card">
              <ClipboardIcon className="w-5 h-5 text-primary shrink-0" />
              <div>
                <span className="block font-display font-bold text-lg leading-none text-on-surface">
                  {total}
                </span>
                <span className="text-[10px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.statTotal}
                </span>
              </div>
            </div>

            <div className="bg-surface-container-lowest border border-paper-border px-4 py-2.5 rounded-xl flex items-center gap-2.5 shadow-card">
              <RefreshIcon className="w-5 h-5 text-secondary shrink-0" />
              <div>
                <span className="block font-display font-bold text-lg leading-none text-on-surface">
                  {internalCount}
                </span>
                <span className="text-[10px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.statInternal}
                </span>
              </div>
            </div>

            <div className="bg-surface-container-lowest border border-paper-border px-4 py-2.5 rounded-xl flex items-center gap-2.5 shadow-card">
              <VerifiedSealIcon className="w-5 h-5 text-tertiary shrink-0" />
              <div>
                <span className="block font-display font-bold text-lg leading-none text-tertiary">
                  {officialCount}
                </span>
                <span className="text-[10px] font-bold uppercase tracking-wider text-on-surface-variant">
                  {t.admin.statOfficial}
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={logout}
              className="ks-btn-ghost px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
            >
              {t.admin.logoutBtn}
            </button>
          </div>
        </div>
      </section>

      {/* Search & Filters Controls */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 w-full pt-6 space-y-5">
        <div className="bg-surface-container border border-paper-border rounded-2xl p-4 shadow-card space-y-3">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                fetchComplaints();
              }}
              className="flex flex-1 gap-2"
            >
              <div className="relative flex-1 min-w-[200px]">
                <SearchIcon className="w-4 h-4 text-on-surface-variant absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder={t.admin.searchPlaceholder}
                  aria-label={t.admin.searchPlaceholder}
                  className="ks-input w-full pl-10 pr-3.5 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                className="ks-btn-primary px-5 py-2 rounded-lg text-xs font-bold uppercase tracking-wider shrink-0"
              >
                {t.admin.searchBtn}
              </button>
            </form>

            {hasFilters && (
              <button
                type="button"
                onClick={() => {
                  setStatusFilter("");
                  setCategoryFilter("");
                  setUrgencyFilter("");
                  setSearch("");
                }}
                className="ks-btn-ghost px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider self-start lg:self-auto"
              >
                {t.admin.noSearchReset}
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <select
              aria-label={t.admin.allStatuses}
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="ks-input px-3 py-2 text-sm"
            >
              <option value="">{t.admin.allStatuses}</option>
              {ALL_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {translateStatus(s, uiLang)}
                </option>
              ))}
            </select>

            <select
              aria-label={t.admin.allCategories}
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="ks-input px-3 py-2 text-sm"
            >
              <option value="">{t.admin.allCategories}</option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {translateCategory(c, uiLang)}
                </option>
              ))}
            </select>

            <select
              aria-label={t.admin.allUrgencies}
              value={urgencyFilter}
              onChange={(e) => setUrgencyFilter(e.target.value)}
              className="ks-input px-3 py-2 text-sm"
            >
              <option value="">{t.admin.allUrgencies}</option>
              <option value="HIGH">{t.urgencies.HIGH}</option>
              <option value="MEDIUM">{t.urgencies.MEDIUM}</option>
              <option value="LOW">{t.urgencies.LOW}</option>
            </select>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl bg-error-container border border-error/40 p-3.5 text-sm font-medium text-on-error-container"
          >
            {error}
          </div>
        )}

        {/* Active Farmer Queue Table */}
        <div className="ks-stitched-panel rounded-2xl overflow-hidden">
          <div className="px-4 sm:px-5 py-3.5 bg-surface-container-low border-b border-paper-border flex flex-wrap items-center justify-between gap-2">
            <span className="font-display font-bold text-sm sm:text-base text-primary uppercase tracking-wide">
              {t.admin.queueTitle}
            </span>
            <span className="text-xs font-semibold text-on-surface-variant">
              {formatT(t.admin.consoleHeading, { count: total })}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-sm">
              <thead>
                <tr className="bg-surface-container border-b border-paper-border text-[11px] font-bold uppercase tracking-wider text-on-surface-variant">
                  <th className="py-3 px-4">{t.admin.colCode}</th>
                  <th className="py-3 px-4">{t.admin.colFarmer}</th>
                  <th className="py-3 px-4 hidden md:table-cell">{t.admin.colLocation}</th>
                  <th className="py-3 px-4">{t.admin.colCategory}</th>
                  <th className="py-3 px-4">{t.admin.colUrgency}</th>
                  <th className="py-3 px-4">{t.admin.colStatus}</th>
                  <th className="py-3 px-4 text-right">{t.admin.colAction}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-surface-container">
                {loading ? (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-on-surface-variant font-medium">
                      {t.admin.loadingRows}
                    </td>
                  </tr>
                ) : complaints.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-10 text-center text-on-surface-variant font-medium px-4">
                      {t.admin.emptyRows}
                    </td>
                  </tr>
                ) : (
                  complaints.map((c) => (
                    <tr
                      key={c.code}
                      onClick={() => setSelectedCode(c.code)}
                      className="hover:bg-surface-container-low/80 cursor-pointer transition-colors"
                    >
                      <td className="py-3.5 px-4 font-mono font-bold text-primary whitespace-nowrap">
                        {c.code}
                      </td>
                      <td className="py-3.5 px-4">
                        <div className="font-display font-bold text-on-surface leading-snug">
                          {c.farmer.name || t.common.none}
                        </div>
                        <div className="text-xs font-mono text-primary font-semibold">{c.farmer.phone}</div>
                      </td>
                      <td className="py-3.5 px-4 hidden md:table-cell text-on-surface-variant">
                        {[c.farmer.village, c.farmer.district].filter(Boolean).join(", ") || t.common.none}
                      </td>
                      <td className="py-3.5 px-4 text-xs font-semibold text-on-surface">
                        {translateCategory(c.category, uiLang)}
                      </td>
                      <td className="py-3.5 px-4">
                        <UrgencyBadge urgency={c.urgency} uiLang={uiLang} />
                      </td>
                      <td className="py-3.5 px-4">
                        <StatusWithTier status={c.status} uiLang={uiLang} />
                      </td>
                      <td className="py-3.5 px-4 text-right whitespace-nowrap">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedCode(c.code);
                          }}
                          className="ks-btn-secondary px-3.5 py-2 rounded-lg text-xs font-bold"
                        >
                          {t.admin.reviewActionBtn}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Divisional Protocols Strip */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pb-10">
          <div className="bg-surface-container border border-paper-border rounded-xl p-4 space-y-1.5">
            <div className="flex items-center gap-2 text-primary font-display font-bold text-sm">
              <MicIcon className="w-4 h-4 shrink-0" />
              <span>{t.admin.protocol1Title}</span>
            </div>
            <p className="text-xs text-on-surface-variant leading-relaxed">{t.admin.protocol1Desc}</p>
          </div>

          <div className="bg-surface-container border border-paper-border rounded-xl p-4 space-y-1.5">
            <div className="flex items-center gap-2 text-tertiary font-display font-bold text-sm">
              <ShieldIcon className="w-4 h-4 shrink-0" />
              <span>{t.admin.protocol2Title}</span>
            </div>
            <p className="text-xs text-on-surface-variant leading-relaxed">{t.admin.protocol2Desc}</p>
          </div>

          <div className="bg-surface-container border border-paper-border rounded-xl p-4 space-y-1.5">
            <div className="flex items-center gap-2 text-secondary font-display font-bold text-sm">
              <AttachIcon className="w-4 h-4 shrink-0" />
              <span>{t.admin.protocol3Title}</span>
            </div>
            <p className="text-xs text-on-surface-variant leading-relaxed">{t.admin.protocol3Desc}</p>
          </div>
        </div>
      </section>
    </div>
  );
}
