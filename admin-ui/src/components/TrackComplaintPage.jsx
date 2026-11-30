import React, { useEffect, useState } from "react";
import { getTranslations, translateCategory, translateStatus } from "../i18n.js";
import {
  ChatIcon,
  MicIcon,
  PhoneIcon,
  PrintIcon,
  SearchIcon,
  ShieldIcon,
  VerifiedSealIcon,
} from "./Icons.jsx";
import { StatusWithTier, UrgencyBadge } from "./StatusBadge.jsx";

const STAGE_LADDER = [
  { status: "REGISTERED_INTERNAL", official: false, stageKey: "s1" },
  { status: "READY_FOR_SUBMISSION", official: false, stageKey: "s2" },
  { status: "SUBMITTED_OFFICIAL", official: true, stageKey: "s3" },
  { status: "ACKNOWLEDGED_OFFICIAL", official: true, stageKey: "s4" },
  { status: "UNDER_REVIEW", official: true, stageKey: "s5" },
  { status: "RESOLVED", official: true, stageKey: "s6" },
];

export default function TrackComplaintPage({
  initialCode = "",
  initialPhone = "",
  publicConfig = null,
  uiLang = "en",
}) {
  const t = getTranslations(uiLang);
  const [code, setCode] = useState(initialCode);
  const [phone, setPhone] = useState(initialPhone || "+91");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function lookup(e) {
    if (e) e.preventDefault();
    setError("");
    setResult(null);
    if (!code.trim() || !phone.trim()) {
      setError(t.track.errMissingInputs);
      return;
    }
    setLoading(true);
    try {
      const resp = await fetch(
        `/api/complaints/${encodeURIComponent(code.trim().toUpperCase())}?phone=${encodeURIComponent(phone.trim())}`
      );
      const data = await resp.json();
      if (!resp.ok) {
        setError(data.detail || t.track.errNotFound);
        return;
      }
      setResult(data);
    } catch {
      setError(t.track.errNetwork);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (initialCode && initialPhone && initialPhone.length >= 10) {
      lookup();
    }
  }, [initialCode]);

  const activeLadderIndex = result
    ? STAGE_LADDER.findIndex((item) => item.status === result.status)
    : -1;

  const isRejected = result?.status === "REJECTED";
  const ladderItems = isRejected
    ? [
        ...STAGE_LADDER.slice(0, 5),
        { status: "REJECTED", official: true, stageKey: "s7", rejected: true },
      ]
    : STAGE_LADDER;

  const currentIdx = result ? ladderItems.findIndex((item) => item.status === result.status) : -1;

  return (
    <div className="flex flex-col w-full">
      {/* Top Archival Ledger Search Banner */}
      <section className="w-full bg-surface-container-high border-b border-outline-variant/50 py-10 sm:py-12">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col items-center text-center">
          <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-surface-container-lowest border border-paper-border shadow-card mb-4">
            <VerifiedSealIcon className="w-4 h-4 text-primary shrink-0" />
            <span className="font-display text-[11px] font-bold uppercase tracking-widest text-on-surface">
              {t.track.badge}
            </span>
          </div>

          <h1 className="font-display font-bold text-3xl sm:text-4xl lg:text-[42px] text-on-surface tracking-tight mb-2">
            {t.track.title}
          </h1>
          <p className="font-display text-base sm:text-lg text-on-surface-variant max-w-2xl leading-relaxed">
            {t.track.subtitle}
          </p>

          {/* Query Ledger Form Card */}
          <div className="w-full max-w-3xl mt-7 ks-stitched-panel rounded-2xl p-5 sm:p-6 text-left">
            <form onSubmit={lookup} className="grid grid-cols-1 md:grid-cols-12 gap-4 items-end">
              <div className="md:col-span-5 space-y-1.5">
                <label
                  htmlFor="ks-track-code"
                  className="block text-xs font-bold uppercase tracking-wider text-on-surface"
                >
                  {t.track.codeLabel}
                </label>
                <input
                  id="ks-track-code"
                  type="text"
                  placeholder={t.track.codePlaceholder}
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  className="ks-input w-full px-3.5 py-2.5 text-sm font-mono uppercase"
                />
              </div>

              <div className="md:col-span-4 space-y-1.5">
                <label
                  htmlFor="ks-track-phone"
                  className="block text-xs font-bold uppercase tracking-wider text-on-surface"
                >
                  {t.common.phoneLabel}
                </label>
                <input
                  id="ks-track-phone"
                  type="tel"
                  placeholder={t.common.phonePlaceholder}
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="ks-input w-full px-3.5 py-2.5 text-sm font-medium"
                />
              </div>

              <div className="md:col-span-3">
                <button
                  type="submit"
                  disabled={loading}
                  className="ks-btn-primary w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-xs font-bold uppercase tracking-wider disabled:opacity-60"
                >
                  <SearchIcon className="w-4 h-4 shrink-0" />
                  <span>{loading ? t.track.checkingBtn : t.track.checkBtn}</span>
                </button>
              </div>
            </form>

            {error && (
              <div
                role="alert"
                className="mt-4 rounded-lg bg-error-container border border-error/40 px-4 py-3 text-xs sm:text-sm font-medium text-on-error-container"
              >
                {error}
              </div>
            )}

            <div className="mt-4 pt-3 border-t border-paper-border flex items-start gap-2 text-xs text-on-surface-variant leading-relaxed">
              <ShieldIcon className="w-4 h-4 text-tertiary shrink-0 mt-0.5" />
              <span>{t.track.emptyDesc}</span>
            </div>
          </div>
        </div>
      </section>

      {/* Main Content Area: Real Verified Dossier OR Empty Guidance Workspace */}
      <section className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 sm:py-10 w-full space-y-8">
        {result ? (
          <>
            {/* Active Docket Overview Card */}
            <div className="ks-card-paper rounded-2xl p-5 sm:p-7 space-y-5">
              <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4 pb-5 border-b border-paper-border">
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold uppercase tracking-widest px-2.5 py-1 rounded bg-surface-container-high border border-paper-border text-on-surface">
                      {result.code}
                    </span>
                    <StatusWithTier status={result.status} uiLang={uiLang} />
                    <UrgencyBadge urgency={result.urgency} uiLang={uiLang} />
                  </div>

                  <h2 className="font-display font-bold text-2xl sm:text-3xl text-on-surface leading-snug">
                    {translateCategory(result.category, uiLang)}
                  </h2>

                  <div
                    className={`rounded-xl px-4 py-3 text-xs sm:text-sm font-semibold border ${
                      result.is_official_submission
                        ? "bg-tertiary-fixed/40 border-tertiary/40 text-on-tertiary-fixed"
                        : "bg-secondary-fixed/50 border-mustard-border/60 text-on-secondary-fixed"
                    }`}
                  >
                    {result.disclaimer}
                  </div>
                </div>

                {/* Quick Actions */}
                <div className="flex flex-wrap items-center gap-2.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-surface-container border border-paper-border text-xs font-bold uppercase tracking-wider text-on-surface hover:bg-surface-container-high transition-colors"
                  >
                    <PrintIcon className="w-4 h-4" />
                    <span>{t.track.printBtn}</span>
                  </button>
                  <a
                    href="/call.html"
                    className="ks-btn-secondary inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                  >
                    <MicIcon className="w-4 h-4" />
                    <span>{t.track.voiceFollowupBtn}</span>
                  </a>
                </div>
              </div>

              {/* 4-Tile Real Metrics Strip */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                <div className="bg-surface-container-low border border-paper-border rounded-xl p-4">
                  <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant mb-1">
                    {t.track.categoryLabel}
                  </span>
                  <span className="font-display font-bold text-base text-on-surface leading-snug block">
                    {translateCategory(result.category, uiLang)}
                  </span>
                </div>

                <div className="bg-surface-container-low border border-paper-border rounded-xl p-4">
                  <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant mb-1">
                    {t.track.schemeLabel}
                  </span>
                  <span className="font-display font-bold text-base text-on-surface leading-snug block">
                    {result.scheme || result.recommended_channels?.primary?.name || t.common.none}
                  </span>
                </div>

                <div className="bg-surface-container-low border border-paper-border rounded-xl p-4">
                  <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant mb-1">
                    {t.track.officialRefLabel}
                  </span>
                  {result.official_ref ? (
                    <span className="font-mono font-bold text-base text-tertiary block">
                      {result.official_ref}
                    </span>
                  ) : (
                    <span className="text-sm font-semibold text-on-surface-variant block">
                      {t.track.pendingVerificationHint}
                    </span>
                  )}
                </div>

                <div className="bg-surface-container-low border border-paper-border rounded-xl p-4">
                  <span className="block text-[11px] font-bold uppercase tracking-wider text-on-surface-variant mb-1">
                    {t.track.createdLabel} / {t.track.updatedLabel}
                  </span>
                  <span className="font-display font-bold text-sm text-on-surface block">
                    {new Date(result.created_at).toLocaleDateString()}
                  </span>
                  <span className="text-xs text-on-surface-variant block mt-0.5">
                    {t.track.updatedLabel}: {new Date(result.updated_at).toLocaleString()}
                  </span>
                </div>
              </div>
            </div>

            {/* Asymmetrical Split: Real Progression Ladder + Official Channels & Help */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
              {/* Left 7 Cols: Stage Ladder */}
              <div className="lg:col-span-7 space-y-4">
                <h3 className="font-display font-bold text-xl sm:text-2xl text-on-surface">
                  {t.track.pipelineTitle}
                </h3>

                <div className="relative pl-6 space-y-4 before:content-[''] before:absolute before:left-2.5 before:top-3 before:bottom-3 before:w-0.5 before:bg-outline-variant">
                  {ladderItems.map((step, idx) => {
                    const isCompleted = currentIdx >= 0 && idx < currentIdx;
                    const isCurrent = idx === currentIdx;
                    const stageCopy = {
                      title: t.home.trustStages[`${step.stageKey}Title`],
                      desc: t.home.trustStages[`${step.stageKey}Desc`],
                    };
                    return (
                      <div key={step.status} className="relative pl-5">
                        <div
                          className={`absolute -left-6 top-2 w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold border ${
                            isCurrent
                              ? step.rejected
                                ? "bg-error text-on-error border-error"
                                : step.official
                                  ? "bg-tertiary text-on-tertiary border-tertiary"
                                  : "bg-secondary-container text-on-secondary-container border-mustard-border"
                              : isCompleted
                                ? "bg-primary text-on-primary border-primary"
                                : "bg-surface-container-high text-on-surface-variant border-outline-variant"
                          }`}
                        >
                          {idx + 1}
                        </div>

                        <div
                          className={`rounded-xl p-4 border transition-colors ${
                            isCurrent
                              ? "ks-stitched-panel border-primary"
                              : isCompleted
                                ? "ks-card-paper"
                                : "bg-surface-container-low/70 border-paper-border opacity-85"
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                            <span className="font-display font-bold text-base text-on-surface">
                              {translateStatus(step.status, uiLang)}
                            </span>
                            <span
                              className={`px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider ${
                                step.official
                                  ? "bg-tertiary text-on-tertiary"
                                  : "bg-surface-container-high text-on-surface-variant"
                              }`}
                            >
                              {step.official ? t.common.verifiedOfficialBadge : t.common.internalBadge}
                            </span>
                          </div>
                          <div className="text-xs font-bold text-primary mb-0.5">{stageCopy.title}</div>
                          <p className="text-sm text-on-surface-variant leading-relaxed">{stageCopy.desc}</p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Right 5 Cols: Recommended Channels + Safeguard + Assistance */}
              <div className="lg:col-span-5 space-y-5">
                {result.recommended_channels?.primary && (
                  <div className="ks-card-paper rounded-2xl p-5 space-y-3">
                    <h3 className="font-display font-bold text-lg text-on-surface">
                      {t.track.portalHelplineLabel}
                    </h3>
                    <div className="rounded-xl bg-surface-container-low border border-paper-border p-4 space-y-1.5">
                      <div className="font-display font-bold text-base text-primary">
                        {result.recommended_channels.primary.name}
                      </div>
                      <div className="text-xs text-on-surface-variant">
                        {t.common.helpline}:{" "}
                        <span className="font-semibold text-on-surface">
                          {result.recommended_channels.primary.helpline}
                        </span>
                      </div>
                      <a
                        href={result.recommended_channels.primary.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-block text-xs font-bold text-primary underline break-all"
                      >
                        {result.recommended_channels.primary.url}
                      </a>
                    </div>

                    {Array.isArray(result.recommended_channels.secondary) &&
                      result.recommended_channels.secondary.length > 0 && (
                        <div className="space-y-2 pt-1">
                          <div className="text-xs font-bold uppercase tracking-wider text-on-surface-variant">
                            {t.track.altChannelsLabel}
                          </div>
                          {result.recommended_channels.secondary.map((ch, i) => (
                            <div
                              key={i}
                              className="rounded-lg bg-surface-container-low/70 border border-paper-border px-3 py-2 text-xs space-y-0.5"
                            >
                              <div className="font-bold text-on-surface">{ch.name}</div>
                              <div className="text-on-surface-variant">
                                {ch.helpline ? `${t.common.helpline}: ${ch.helpline} • ` : ""}
                                <a
                                  href={ch.url}
                                  target="_blank"
                                  rel="noreferrer"
                                  className="text-primary underline break-all"
                                >
                                  {ch.url}
                                </a>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                  </div>
                )}

                <HelpDeskDarkCard t={t} publicConfig={publicConfig} />

                <div className="rounded-xl bg-surface-container border border-paper-border p-4 flex gap-3 items-start">
                  <ShieldIcon className="w-5 h-5 text-primary shrink-0 mt-0.5" />
                  <div>
                    <div className="text-xs font-bold uppercase tracking-wider text-on-surface">
                      {t.track.safeguardTitle}
                    </div>
                    <p className="text-xs sm:text-sm text-on-surface-variant mt-1 leading-relaxed">
                      {t.track.safeguardDesc}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </>
        ) : (
          /* Clean Empty / Before-Lookup State (no fake complaints!) */
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
            <div className="lg:col-span-7 ks-card-paper rounded-2xl p-6 space-y-5">
              <div>
                <h2 className="font-display font-bold text-2xl text-on-surface">{t.track.emptyTitle}</h2>
                <p className="text-sm text-on-surface-variant mt-1.5 leading-relaxed">
                  {t.track.emptyDesc}
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                <div className="rounded-xl bg-surface-container-low border border-paper-border p-4 space-y-1.5">
                  <span className="inline-block px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider bg-surface-container-high text-on-surface-variant">
                    {t.common.internalBadge}
                  </span>
                  <h3 className="font-display font-bold text-base text-on-surface">
                    {t.track.internalGroupLabel}
                  </h3>
                  <p className="text-xs text-on-surface-variant leading-relaxed">
                    {t.home.trustStages.s1Desc}
                  </p>
                </div>

                <div className="rounded-xl bg-tertiary-fixed/30 border border-tertiary/30 p-4 space-y-1.5">
                  <span className="inline-block px-2 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider bg-tertiary text-on-tertiary">
                    {t.common.verifiedOfficialBadge}
                  </span>
                  <h3 className="font-display font-bold text-base text-on-surface">
                    {t.track.officialGroupLabel}
                  </h3>
                  <p className="text-xs text-on-surface-variant leading-relaxed">
                    {t.home.trustStages.s3Desc}
                  </p>
                </div>
              </div>
            </div>

            <div className="lg:col-span-5 space-y-5">
              <HelpDeskDarkCard t={t} publicConfig={publicConfig} />
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

function HelpDeskDarkCard({ t, publicConfig }) {
  return (
    <div className="bg-inverse-surface text-inverse-on-surface rounded-2xl p-6 shadow-card space-y-4">
      <div className="inline-flex items-center gap-1.5 text-secondary-fixed text-xs font-bold uppercase tracking-widest">
        <PhoneIcon className="w-4 h-4" />
        <span>{t.home.voiceChannelTag}</span>
      </div>
      <div>
        <h3 className="font-display font-bold text-xl text-wood-white">{t.track.helpTitle}</h3>
        <p className="text-xs sm:text-sm text-surface-variant mt-1.5 leading-relaxed">
          {t.track.helpDesc}
        </p>
      </div>
      <div className="space-y-2.5">
        {publicConfig?.tel_url && (
          <a
            href={publicConfig.tel_url}
            className="ks-btn-primary w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-xs font-bold uppercase tracking-wider"
          >
            <PhoneIcon className="w-4 h-4" />
            <span>{publicConfig.call_number}</span>
          </a>
        )}
        <a
          href="/call.html"
          className="ks-btn-primary w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg text-xs font-bold uppercase tracking-wider"
        >
          <MicIcon className="w-4 h-4" />
          <span>{t.track.voiceFollowupBtn}</span>
        </a>
        {publicConfig?.whatsapp_url && (
          <a
            href={publicConfig.whatsapp_url}
            target="_blank"
            rel="noreferrer"
            className="min-h-[44px] w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg bg-white/10 hover:bg-white/20 text-wood-white text-xs font-bold uppercase tracking-wider transition-colors"
          >
            <ChatIcon className="w-4 h-4" />
            <span>{publicConfig.whatsapp_number}</span>
          </a>
        )}
      </div>
    </div>
  );
}
