import React, { Suspense, lazy, useEffect, useState } from "react";
import { normalizeUiLang } from "./i18n.js";
import FarmerHome from "./components/FarmerHome.jsx";
import { HeaderNav, SiteFooter } from "./components/Layout.jsx";

const TrackComplaintPage = lazy(() => import("./components/TrackComplaintPage.jsx"));
const AdminSection = lazy(() => import("./components/AdminSection.jsx"));

function getRouteFromPath() {
  const path = window.location.pathname;
  if (path.startsWith("/admin")) return "admin";
  if (path.startsWith("/track")) return "track";
  return "home";
}

export default function App() {
  const [route, setRoute] = useState(getRouteFromPath);
  const [uiLang, setUiLang] = useState(() => normalizeUiLang(localStorage.getItem("ks_ui_lang") || "en"));
  const [publicConfig, setPublicConfig] = useState(null);
  const [trackInit, setTrackInit] = useState({ code: "", phone: "" });

  function handleChangeUiLang(nextLang) {
    const normalized = normalizeUiLang(nextLang);
    localStorage.setItem("ks_ui_lang", normalized);
    setUiLang(normalized);
  }

  useEffect(() => {
    document.documentElement.lang = uiLang;
  }, [uiLang]);

  useEffect(() => {
    fetch("/api/public/config")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setPublicConfig(data);
      })
      .catch(() => {});

    const onPop = () => setRoute(getRouteFromPath());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  function navigate(targetRoute, path) {
    window.history.pushState({}, "", path);
    setRoute(targetRoute);
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  function handleReportClick() {
    if (route !== "home") {
      window.history.pushState({}, "", "/");
      setRoute("home");
      setTimeout(() => {
        document.getElementById("report-interactive")?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 100);
    } else {
      document.getElementById("report-interactive")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-surface text-on-surface">
      <HeaderNav
        route={route}
        uiLang={uiLang}
        onNavigate={navigate}
        onReportClick={handleReportClick}
        onChangeLang={handleChangeUiLang}
      />

      <main className="flex-1">
        {route === "home" && (
          <FarmerHome
            publicConfig={publicConfig}
            uiLang={uiLang}
            onNavigate={navigate}
            onTrackCode={(code, phone) => {
              setTrackInit({ code, phone });
              navigate("track", "/track");
            }}
          />
        )}
        {route === "track" && (
          <Suspense fallback={<div className="max-w-5xl mx-auto px-4 py-12 text-sm text-on-surface-variant">Loading...</div>}>
            <TrackComplaintPage
              initialCode={trackInit.code}
              initialPhone={trackInit.phone}
              publicConfig={publicConfig}
              uiLang={uiLang}
            />
          </Suspense>
        )}
        {route === "admin" && (
          <Suspense fallback={<div className="max-w-5xl mx-auto px-4 py-12 text-sm text-on-surface-variant">Loading...</div>}>
            <AdminSection uiLang={uiLang} />
          </Suspense>
        )}
      </main>

      <SiteFooter
        uiLang={uiLang}
        publicConfig={publicConfig}
        route={route}
        onNavigate={navigate}
        onReportClick={handleReportClick}
        onChangeLang={handleChangeUiLang}
      />
    </div>
  );
}
