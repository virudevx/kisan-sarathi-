import React, { useState } from "react";
import { getTranslations, UI_LANG_LABELS, UI_LANGS } from "../i18n.js";
import { CloseIcon, MenuIcon, ShieldIcon } from "./Icons.jsx";

export function HeaderNav({
  route,
  uiLang,
  onNavigate,
  onReportClick,
  onChangeLang,
}) {
  const t = getTranslations(uiLang);
  const [menuOpen, setMenuOpen] = useState(false);

  function go(targetRoute, path) {
    setMenuOpen(false);
    onNavigate(targetRoute, path);
  }

  function handleReportAction() {
    setMenuOpen(false);
    if (onReportClick) {
      onReportClick();
    } else {
      onNavigate("home", "/");
    }
  }

  const desktopNavCls = (active) =>
    `min-h-[44px] inline-flex items-center px-3 py-2 rounded-lg text-xs font-bold uppercase tracking-wider transition-colors whitespace-nowrap ${
      active
        ? "bg-surface-container-high text-on-surface"
        : "text-on-surface-variant hover:text-on-surface hover:bg-surface-container-low"
    }`;

  return (
    <header className="sticky top-0 z-40 w-full bg-surface/[0.97] backdrop-blur-md shadow-nav border-b border-outline-variant/60">
      <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8 min-h-[68px] lg:h-20 flex items-center justify-between gap-2 sm:gap-4">
        {/* Desktop Left Navigation */}
        <nav className="hidden lg:flex items-center gap-2" aria-label="Primary left navigation">
          <button
            type="button"
            onClick={handleReportAction}
            className={desktopNavCls(route === "home")}
          >
            {t.nav.report}
          </button>
          <button
            type="button"
            onClick={() => go("track", "/track")}
            className={desktopNavCls(route === "track")}
          >
            {t.nav.track}
          </button>
        </nav>

        {/* Brand Identity + Circular Heritage Seal */}
        <button
          type="button"
          onClick={() => go("home", "/")}
          className="min-h-[44px] inline-flex items-center gap-2 sm:gap-2.5 text-left group shrink-0"
        >
          <span className="p-0.5 rounded-full bg-surface-container shadow-card border border-paper-border shrink-0">
            <img
              src="/assets/images/heritage-seal.webp"
              alt="Kisan Saathi Heritage Seal"
              width="36"
              height="36"
              className="w-8 h-8 sm:w-9 sm:h-9 rounded-full object-cover"
            />
          </span>
          <span className="flex flex-col leading-tight">
            <span className="font-display font-bold text-base sm:text-lg text-primary group-hover:text-primary-container transition-colors">
              {t.brandName}
            </span>
            <span className="hidden sm:block text-[10px] font-bold uppercase tracking-widest text-on-surface-variant">
              {t.brandSubtitle}
            </span>
          </span>
        </button>

        {/* Right Controls: Desktop Nav + Always-Visible Language Switcher + Report CTA / Mobile Toggle */}
        <div className="flex items-center gap-1.5 sm:gap-2.5">
          <nav className="hidden lg:flex items-center gap-1.5" aria-label="Primary right navigation">
            <a href="/call.html" className={desktopNavCls(false)}>
              {t.nav.voiceCall}
            </a>
            <button
              type="button"
              onClick={() => go("admin", "/admin")}
              className={desktopNavCls(route === "admin")}
            >
              {t.nav.staffAdmin}
            </button>
          </nav>

          {/* Persistent EN / HI / MR Switcher (visible on all screen widths) */}
          <div
            className="inline-flex items-center bg-surface-container-low border border-outline-variant/60 rounded-lg p-0.5"
            role="group"
            aria-label={t.common.langSwitcherLabel}
          >
            {UI_LANGS.map((code) => {
              const active = uiLang === code;
              const shortLabel = code === "en" ? "EN" : UI_LANG_LABELS[code];
              return (
                <button
                  key={code}
                  type="button"
                  onClick={() => onChangeLang(code)}
                  aria-pressed={active}
                  className={`min-h-[38px] sm:min-h-[36px] px-2 sm:px-2.5 py-1 rounded-md text-xs font-bold whitespace-nowrap ${
                    active
                      ? "bg-surface-container-lowest text-primary shadow-card border border-paper-border"
                      : "text-on-surface-variant hover:text-on-surface"
                  }`}
                >
                  {shortLabel}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={handleReportAction}
            className="hidden sm:inline-flex items-center justify-center ks-btn-primary px-4 rounded-lg text-xs font-bold uppercase tracking-wider whitespace-nowrap"
          >
            {t.nav.reportShort}
          </button>

          {/* Mobile Hamburger Toggle */}
          <button
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            aria-expanded={menuOpen}
            aria-label={menuOpen ? t.nav.closeMenu : t.nav.openMenu}
            className="lg:hidden min-h-[44px] min-w-[44px] inline-flex items-center justify-center rounded-lg bg-surface-container-low border border-outline-variant/60 text-on-surface hover:bg-surface-container transition-colors"
          >
            {menuOpen ? <CloseIcon className="w-5 h-5" /> : <MenuIcon className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Collapsible Menu */}
      {menuOpen && (
        <nav
          className="lg:hidden border-t border-outline-variant/50 bg-surface-container-low px-4 py-3 space-y-1.5"
          aria-label="Mobile navigation"
        >
          <button
            type="button"
            onClick={handleReportAction}
            className={`w-full min-h-[44px] text-left px-3.5 py-2.5 rounded-lg text-sm font-bold flex items-center justify-between ${
              route === "home"
                ? "bg-surface-container-lowest text-primary border border-paper-border"
                : "text-on-surface hover:bg-surface-container"
            }`}
          >
            <span>{t.nav.report}</span>
          </button>
          <button
            type="button"
            onClick={() => go("track", "/track")}
            className={`w-full min-h-[44px] text-left px-3.5 py-2.5 rounded-lg text-sm font-bold flex items-center justify-between ${
              route === "track"
                ? "bg-surface-container-lowest text-primary border border-paper-border"
                : "text-on-surface hover:bg-surface-container"
            }`}
          >
            <span>{t.nav.track}</span>
          </button>
          <a
            href="/call.html"
            onClick={() => setMenuOpen(false)}
            className="w-full min-h-[44px] px-3.5 py-2.5 rounded-lg text-sm font-bold text-on-surface hover:bg-surface-container flex items-center justify-between"
          >
            <span>{t.nav.voiceCall}</span>
          </a>
          <button
            type="button"
            onClick={() => go("admin", "/admin")}
            className={`w-full min-h-[44px] text-left px-3.5 py-2.5 rounded-lg text-sm font-bold flex items-center justify-between ${
              route === "admin"
                ? "bg-surface-container-lowest text-primary border border-paper-border"
                : "text-on-surface hover:bg-surface-container"
            }`}
          >
            <span>{t.nav.staffAdmin}</span>
          </button>
        </nav>
      )}
    </header>
  );
}

export function SiteFooter({ uiLang, publicConfig, route, onNavigate, onReportClick, onChangeLang }) {
  const t = getTranslations(uiLang);

  return (
    <footer className="w-full bg-inverse-surface text-inverse-on-surface py-10 sm:py-12 border-t border-white/10">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 space-y-8">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-8">
          {/* Brand & Live Channel Card */}
          <div className="md:col-span-5 space-y-4">
            <div className="flex items-center gap-3">
              <span className="p-1 rounded-full bg-white/10 shrink-0">
                <img
                  src="/assets/images/heritage-seal.webp"
                  alt="Kisan Saathi Seal"
                  width="36"
                  height="36"
                  loading="lazy"
                  className="w-9 h-9 rounded-full object-cover"
                />
              </span>
              <span className="font-display font-bold text-xl text-wood-white">{t.brandName}</span>
            </div>
            <p className="text-sm text-surface-variant/90 max-w-sm leading-relaxed">
              {t.footer.description}
            </p>
            <div className="rounded-xl bg-white/[0.06] border border-white/10 p-4 space-y-1.5">
              <div className="text-[11px] font-bold uppercase tracking-widest text-secondary-fixed">
                {t.footer.helplineHeading}
              </div>
              {publicConfig?.call_number ? (
                <a
                  href={publicConfig.tel_url}
                  className="block font-display font-bold text-lg text-wood-white hover:text-secondary-fixed transition-colors"
                >
                  {publicConfig.call_number}
                </a>
              ) : (
                <a
                  href="/call.html"
                  className="inline-block font-display font-bold text-base text-wood-white hover:text-secondary-fixed underline underline-offset-4"
                >
                  {t.footer.webCallLabel}
                </a>
              )}
              {publicConfig?.whatsapp_number && (
                <div className="text-sm text-surface-variant">
                  {t.footer.waLabel}{" "}
                  <a
                    href={publicConfig.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-semibold text-secondary-fixed hover:underline"
                  >
                    {publicConfig.whatsapp_number}
                  </a>
                </div>
              )}
              <div className="text-xs text-secondary-fixed-dim pt-0.5">{t.footer.helpSubnote}</div>
            </div>
          </div>

          {/* Agrarian Access Links */}
          <div className="md:col-span-3 space-y-3">
            <h2 className="font-display font-bold text-base text-wood-white">{t.footer.navHeading}</h2>
            <nav className="flex flex-col gap-1.5" aria-label="Footer navigation">
              <button
                type="button"
                onClick={onReportClick || (() => onNavigate("home", "/"))}
                className={`min-h-[44px] inline-flex items-center text-left text-sm transition-colors ${
                  route === "home" ? "text-secondary-fixed font-bold" : "text-surface-variant hover:text-wood-white"
                }`}
              >
                {t.nav.report}
              </button>
              <button
                type="button"
                onClick={() => onNavigate("track", "/track")}
                className={`min-h-[44px] inline-flex items-center text-left text-sm transition-colors ${
                  route === "track" ? "text-secondary-fixed font-bold" : "text-surface-variant hover:text-wood-white"
                }`}
              >
                {t.nav.track}
              </button>
              <a
                href="/call.html"
                className="min-h-[44px] inline-flex items-center text-sm text-surface-variant hover:text-wood-white transition-colors"
              >
                {t.nav.voiceCall}
              </a>
              <button
                type="button"
                onClick={() => onNavigate("admin", "/admin")}
                className={`min-h-[44px] inline-flex items-center text-left text-sm transition-colors ${
                  route === "admin" ? "text-secondary-fixed font-bold" : "text-surface-variant hover:text-wood-white"
                }`}
              >
                {t.nav.staffAdmin}
              </button>
            </nav>
          </div>

          {/* Language Selection & Honesty Notice */}
          <div className="md:col-span-4 space-y-4">
            <div className="space-y-2.5">
              <h2 className="font-display font-bold text-base text-wood-white">{t.footer.langHeading}</h2>
              <div className="flex flex-wrap gap-2">
                {UI_LANGS.map((code) => {
                  const active = uiLang === code;
                  return (
                    <button
                      key={code}
                      type="button"
                      onClick={() => onChangeLang(code)}
                      className={`min-h-[44px] px-3.5 py-2 rounded-lg text-xs font-bold transition-colors ${
                        active
                          ? "bg-secondary-container text-on-secondary-container"
                          : "bg-white/10 text-wood-white hover:bg-white/20"
                      }`}
                    >
                      {UI_LANG_LABELS[code]}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="rounded-xl bg-white/[0.06] border border-white/10 p-3.5 space-y-1">
              <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-secondary-fixed">
                <ShieldIcon className="w-4 h-4" />
                <span>{t.footer.trustHeading}</span>
              </div>
              <p className="text-xs text-surface-variant leading-relaxed">{t.footer.trustBody}</p>
            </div>
          </div>
        </div>

        <div className="rounded-xl bg-white/[0.06] border border-white/10 p-4 flex flex-col md:flex-row items-center justify-between gap-3 text-xs">
          <p className="text-surface-variant text-center md:text-left">{t.footer.officialNotice}</p>
          <p className="text-surface-dim font-semibold text-center md:text-right">{t.footer.copyright}</p>
        </div>
      </div>
    </footer>
  );
}
