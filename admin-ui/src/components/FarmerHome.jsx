import React, { useEffect, useRef, useState } from "react";
import { formatT, getTranslations, translateCategory } from "../i18n.js";
import { combineSpeechSegments } from "../speechUtils.js";
import {
  ArrowDownIcon,
  ArrowRightIcon,
  AttachIcon,
  ChatIcon,
  ClipboardIcon,
  CloseIcon,
  DamagePestEtchIcon,
  InsuranceEtchIcon,
  IrrigationEtchIcon,
  MicIcon,
  PhoneIcon,
  PmKisanEtchIcon,
  RouteIcon,
  ScallopSealBg,
  SearchIcon,
  SeedEtchIcon,
  SendIcon,
  ShieldIcon,
  SproutBadgeIcon,
  UserIcon,
  VerifiedSealIcon,
} from "./Icons.jsx";
import { StatusWithTier } from "./StatusBadge.jsx";

const CATEGORIES = [
  "SEED_FERTILIZER",
  "CROP_INSURANCE",
  "PM_KISAN",
  "IRRIGATION_WATER",
  "CROP_DAMAGE_DISEASE",
];

const CATEGORY_CARDS_META = [
  {
    key: "SEED_FERTILIZER",
    Icon: SeedEtchIcon,
    accentClass: "text-primary group-hover:text-primary-container",
    chipBgClass: "bg-surface-container text-primary",
  },
  {
    key: "CROP_INSURANCE",
    Icon: InsuranceEtchIcon,
    accentClass: "text-tertiary group-hover:text-tertiary-container",
    chipBgClass: "bg-tertiary-fixed/40 text-tertiary",
  },
  {
    key: "PM_KISAN",
    Icon: PmKisanEtchIcon,
    accentClass: "text-secondary group-hover:text-on-secondary-fixed-variant",
    chipBgClass: "bg-secondary-fixed/50 text-secondary",
  },
  {
    key: "IRRIGATION_WATER",
    Icon: IrrigationEtchIcon,
    accentClass: "text-primary group-hover:text-primary-container",
    chipBgClass: "bg-surface-container text-primary",
  },
  {
    key: "CROP_DAMAGE_DISEASE",
    Icon: DamagePestEtchIcon,
    accentClass: "text-tertiary group-hover:text-tertiary-container",
    chipBgClass: "bg-tertiary-fixed/40 text-tertiary",
  },
];

const SPEECH_LOCALE = {
  mr: "mr-IN",
  hi: "hi-IN",
  en: "en-IN",
};

function speakBrowserFallback(text, lang) {
  if (!text || typeof window === "undefined" || !("speechSynthesis" in window)) return;
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = SPEECH_LOCALE[lang] || "mr-IN";
    window.speechSynthesis.speak(utter);
  } catch {
    // Ignore browser speech synthesis failures cleanly.
  }
}

export default function FarmerHome({ publicConfig, onTrackCode, onNavigate, uiLang = "en" }) {
  const t = getTranslations(uiLang);
  const [phone, setPhone] = useState("+91");
  const [lang, setLang] = useState(uiLang);
  const [conversationId, setConversationId] = useState(null);
  const [inputText, setInputText] = useState("");
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      content: t.home.greetingInitial,
      isGreeting: true,
    },
  ]);
  const [stage, setStage] = useState("GREETING");
  const [registeredInfo, setRegisteredInfo] = useState(null);
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState("");
  const [recording, setRecording] = useState(false);
  const [reportMode, setReportMode] = useState("chat");
  const [whatsappNotice, setWhatsappNotice] = useState(null);
  const [directForm, setDirectForm] = useState({
    farmer_name: "",
    village: "",
    taluka: "",
    district: "",
    category: "CROP_DAMAGE_DISEASE",
    urgency: "MEDIUM",
    description: "",
    extra_detail: "",
    send_whatsapp: true,
  });
  const [directFiles, setDirectFiles] = useState([]);
  const [directSubmitting, setDirectSubmitting] = useState(false);
  const [directError, setDirectError] = useState("");
  const [directResult, setDirectResult] = useState(null);

  const phoneInputRef = useRef(null);
  const chatStreamRef = useRef(null);
  const chatFileRef = useRef(null);
  const directFileRef = useRef(null);
  const recorderRef = useRef(null);
  const speechRecRef = useRef(null);
  const chunksRef = useRef([]);
  const audioRef = useRef(null);
  const conversationIdRef = useRef(conversationId);
  conversationIdRef.current = conversationId;
  const langRef = useRef(lang);
  langRef.current = lang;
  const phoneRef = useRef(phone);
  phoneRef.current = phone;
  const speechCommittedRef = useRef("");
  const speechCurrentRef = useRef("");
  const userStoppedMicRef = useRef(false);

  useEffect(() => {
    setLang(uiLang);
    setMessages((prev) => {
      if (prev.length === 1 && prev[0]?.isGreeting) {
        return [{ role: "assistant", content: t.home.greetingInitial, isGreeting: true }];
      }
      return prev;
    });
  }, [uiLang]);

  useEffect(() => {
    if (chatStreamRef.current) {
      chatStreamRef.current.scrollTop = chatStreamRef.current.scrollHeight;
    }
  }, [messages.length]);

  function scrollToWorkbench() {
    const el = document.getElementById("report-interactive");
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function handleHeroSpeak() {
    setReportMode("chat");
    scrollToWorkbench();
    setTimeout(() => {
      if (phoneRef.current.trim().length >= 10 && !recording) {
        toggleMic();
      } else {
        phoneInputRef.current?.focus();
      }
    }, 350);
  }

  function handleSelectCategoryCard(categoryKey) {
    setDirectForm((p) => ({ ...p, category: categoryKey }));
    scrollToWorkbench();
  }

  function extractRegistration(actions) {
    const reg = (actions || []).find((a) => a.tool === "confirm_and_register" && a.registered);
    if (reg) {
      setRegisteredInfo(reg);
    }
  }

  async function submitTextTurn(trimmed, cleanPhone, { speakReply = false } = {}) {
    setMessages((prev) => [...prev, { role: "farmer", content: trimmed }]);
    setSending(true);
    try {
      const activeLang = langRef.current;
      const resp = await fetch("/api/webchat/turn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          phone: cleanPhone,
          text: trimmed,
          conversation_id: conversationIdRef.current,
          lang_hint: activeLang,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setChatError(data.detail || t.home.errors.sendFailed);
        return;
      }
      conversationIdRef.current = data.conversation_id;
      setConversationId(data.conversation_id);
      setStage(data.stage);
      setMessages((prev) => [...prev, { role: "assistant", content: data.reply_text }]);
      extractRegistration(data.actions);
      if (data.whatsapp_notified) {
        setWhatsappNotice(t.home.waSentNotice);
      } else if (data.whatsapp_error) {
        setWhatsappNotice(formatT(t.home.waSkippedNotice, { error: data.whatsapp_error }));
      }
      if (speakReply) {
        speakBrowserFallback(data.reply_text, data.lang || activeLang);
      }
    } catch {
      setChatError(t.home.errors.networkChat);
    } finally {
      setSending(false);
    }
  }

  async function handleChatFileUpload(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setChatError("");
    const cleanPhone = phoneRef.current.trim();
    if (cleanPhone.length < 10) {
      setChatError(t.home.errors.phoneBeforeAttach);
      return;
    }
    const caption = inputText.trim();
    const attachTag = formatT(t.home.attachedFileTag, { name: file.name });
    setMessages((prev) => [
      ...prev,
      { role: "farmer", content: caption ? `${caption} ${attachTag}` : attachTag },
    ]);
    setSending(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("phone", cleanPhone);
      form.append("lang_hint", langRef.current);
      if (conversationIdRef.current) form.append("conversation_id", String(conversationIdRef.current));
      if (caption) {
        form.append("caption", caption);
        setInputText("");
      }
      const resp = await fetch("/api/webchat/evidence", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        setChatError(data.detail || t.home.errors.uploadFailed);
        return;
      }
      conversationIdRef.current = data.conversation_id;
      setConversationId(data.conversation_id);
      setStage(data.stage);
      setMessages((prev) => [...prev, { role: "assistant", content: data.reply_text }]);
      extractRegistration(data.actions);
    } catch {
      setChatError(t.home.errors.networkUpload);
    } finally {
      setSending(false);
    }
  }

  async function handleDirectSubmit(e) {
    e.preventDefault();
    setDirectError("");
    setDirectResult(null);
    const cleanPhone = phone.trim();
    if (cleanPhone.length < 10) {
      setDirectError(t.home.errors.invalidPhoneDirect);
      return;
    }
    if (
      !directForm.farmer_name.trim() ||
      !directForm.village.trim() ||
      !directForm.taluka.trim() ||
      !directForm.district.trim() ||
      !directForm.description.trim()
    ) {
      setDirectError(t.home.errors.missingDirectFields);
      return;
    }
    setDirectSubmitting(true);
    try {
      const form = new FormData();
      form.append("phone", cleanPhone);
      form.append("lang", lang);
      form.append("farmer_name", directForm.farmer_name);
      form.append("village", directForm.village);
      form.append("taluka", directForm.taluka);
      form.append("district", directForm.district);
      form.append("category", directForm.category);
      form.append("urgency", directForm.urgency);
      form.append("description", directForm.description);
      form.append("extra_detail", directForm.extra_detail);
      form.append("send_whatsapp", String(Boolean(directForm.send_whatsapp)));
      for (const f of directFiles) {
        form.append("files", f);
      }
      const resp = await fetch("/api/complaints/direct", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        setDirectError(data.detail || t.home.errors.directFailed);
        return;
      }
      setDirectResult(data);
      setDirectFiles([]);
      if (directFileRef.current) directFileRef.current.value = "";
    } catch {
      setDirectError(t.home.errors.networkDirect);
    } finally {
      setDirectSubmitting(false);
    }
  }

  async function sendTextTurn(e) {
    e.preventDefault();
    setChatError("");
    const trimmed = inputText.trim();
    const cleanPhone = phone.trim();
    if (cleanPhone.length < 10) {
      setChatError(t.home.errors.invalidPhoneChat);
      return;
    }
    if (!trimmed) return;
    setInputText("");
    await submitTextTurn(trimmed, cleanPhone);
  }

  async function flushSpeechTurn() {
    const finalText = combineSpeechSegments([speechCommittedRef.current, speechCurrentRef.current]);
    speechCommittedRef.current = "";
    speechCurrentRef.current = "";
    setRecording(false);
    setInputText("");
    if (!finalText) {
      setChatError(t.home.errors.unclearSpeech);
      return;
    }
    const cleanPhone = phoneRef.current.trim();
    if (cleanPhone.length < 10) {
      setChatError(t.home.errors.phoneBeforeMic);
      return;
    }
    await submitTextTurn(finalText, cleanPhone, { speakReply: true });
  }

  function startSpeechSession(SpeechRec) {
    const rec = new SpeechRec();
    rec.lang = SPEECH_LOCALE[langRef.current] || "mr-IN";
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    speechRecRef.current = rec;

    rec.onresult = (ev) => {
      const segs = [];
      for (let i = 0; i < ev.results.length; i++) {
        const seg = (ev.results[i]?.[0]?.transcript || "").trim();
        if (seg) segs.push(seg);
      }
      speechCurrentRef.current = combineSpeechSegments(segs);
      const preview = combineSpeechSegments([speechCommittedRef.current, speechCurrentRef.current]);
      if (preview) setInputText(preview);
    };

    rec.onerror = (ev) => {
      if (ev.error === "no-speech" && !userStoppedMicRef.current) {
        return;
      }
      userStoppedMicRef.current = true;
      speechRecRef.current = null;
      speechCommittedRef.current = "";
      speechCurrentRef.current = "";
      setRecording(false);
      if (ev.error === "network") {
        setChatError(t.home.errors.speechBlockedEdge);
      } else {
        setChatError(formatT(t.home.errors.speechGeneric, { error: ev.error || "unknown" }));
      }
    };

    rec.onend = () => {
      speechRecRef.current = null;
      if (speechCurrentRef.current) {
        speechCommittedRef.current = combineSpeechSegments([
          speechCommittedRef.current,
          speechCurrentRef.current,
        ]);
        speechCurrentRef.current = "";
      }
      if (!userStoppedMicRef.current) {
        setTimeout(() => {
          if (!userStoppedMicRef.current) {
            try {
              startSpeechSession(SpeechRec);
            } catch {
              flushSpeechTurn();
            }
          }
        }, 80);
        return;
      }
      flushSpeechTurn();
    };

    rec.start();
  }

  async function toggleMic() {
    setChatError("");
    const cleanPhone = phone.trim();
    if (cleanPhone.length < 10) {
      setChatError(t.home.errors.phoneBeforeMic);
      return;
    }
    if (recording) {
      userStoppedMicRef.current = true;
      if (speechRecRef.current) {
        speechRecRef.current.stop();
        return;
      }
      if (recorderRef.current && recorderRef.current.state === "recording") {
        recorderRef.current.stop();
        setRecording(false);
        return;
      }
      await flushSpeechTurn();
      return;
    }

    const useServerStt = publicConfig?.stt_provider && publicConfig.stt_provider !== "mock";
    if (!useServerStt) {
      const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SpeechRec) {
        setChatError(t.home.errors.speechUnsupported);
        return;
      }
      speechCommittedRef.current = "";
      speechCurrentRef.current = "";
      userStoppedMicRef.current = false;
      setInputText("");
      setRecording(true);
      startSpeechSession(SpeechRec);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      chunksRef.current = [];
      const mr = new MediaRecorder(stream);
      recorderRef.current = mr;
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.onstop = async () => {
        stream.getTracks().forEach((tTrack) => tTrack.stop());
        const blob = new Blob(chunksRef.current, { type: mr.mimeType || "audio/webm" });
        const form = new FormData();
        form.append("audio", blob, "turn.webm");
        form.append("phone", cleanPhone);
        form.append("lang_hint", lang);
        if (conversationId) form.append("conversation_id", String(conversationId));
        setSending(true);
        try {
          const resp = await fetch("/api/webcall/turn", { method: "POST", body: form });
          const data = await resp.json();
          if (!resp.ok) {
            setChatError(data.detail || t.home.errors.voiceTurnFailed);
            return;
          }
          setConversationId(data.conversation_id);
          setStage(data.stage);
          if (data.transcript) {
            setMessages((prev) => [...prev, { role: "farmer", content: data.transcript }]);
          }
          setMessages((prev) => [...prev, { role: "assistant", content: data.reply_text }]);
          extractRegistration(data.actions);
          const spokenReply = data.spoken_text || data.reply_text;
          if (publicConfig?.tts_provider !== "mock" && data.audio_base64 && audioRef.current) {
            audioRef.current.src = `data:${data.audio_mime || "audio/wav"};base64,${data.audio_base64}`;
            audioRef.current.play().catch(() => speakBrowserFallback(spokenReply, lang));
          } else {
            speakBrowserFallback(spokenReply, lang);
          }
        } catch {
          setChatError(t.home.errors.networkVoice);
        } finally {
          setSending(false);
        }
      };
      mr.start();
      setRecording(true);
    } catch {
      setChatError(t.home.errors.micDenied);
    }
  }

  function startNewConversation() {
    setConversationId(null);
    setStage("GREETING");
    setRegisteredInfo(null);
    setWhatsappNotice(null);
    setMessages([
      {
        role: "assistant",
        content: t.home.greetingNew,
        isGreeting: true,
      },
    ]);
  }

  const trustCards = [
    {
      num: "01",
      title: t.home.trustStages.s1Title,
      desc: t.home.trustStages.s1Desc,
      foot: t.home.trustStages.s1Foot,
      official: false,
      statusCode: "REGISTERED_INTERNAL",
    },
    {
      num: "02",
      title: t.home.trustStages.s2Title,
      desc: t.home.trustStages.s2Desc,
      foot: t.home.trustStages.s2Foot,
      official: false,
      statusCode: "READY_FOR_SUBMISSION",
    },
    {
      num: "03",
      title: t.home.trustStages.s3Title,
      desc: t.home.trustStages.s3Desc,
      foot: t.home.trustStages.s3Foot,
      official: true,
      statusCode: "SUBMITTED_OFFICIAL",
    },
    {
      num: "04",
      title: t.home.trustStages.s4Title,
      desc: t.home.trustStages.s4Desc,
      foot: t.home.trustStages.s4Foot,
      official: true,
      statusCode: "ACKNOWLEDGED_OFFICIAL",
    },
    {
      num: "05",
      title: t.home.trustStages.s5Title,
      desc: t.home.trustStages.s5Desc,
      foot: t.home.trustStages.s5Foot,
      official: true,
      statusCode: "UNDER_REVIEW",
    },
    {
      num: "06",
      title: t.home.trustStages.s6Title,
      desc: t.home.trustStages.s6Desc,
      foot: t.home.trustStages.s6Foot,
      official: true,
      statusCode: "RESOLVED",
    },
    {
      num: "07",
      title: t.home.trustStages.s7Title,
      desc: t.home.trustStages.s7Desc,
      foot: t.home.trustStages.s7Foot,
      official: true,
      statusCode: "REJECTED",
      rejected: true,
    },
  ];

  return (
    <div className="flex flex-col w-full">
      {/* ===================================================================== */}
      {/* 1. HERO SECTION (Editorial farmer portrait + scrim + dual CTAs)       */}
      {/* Compact vertical rhythm keeps Honesty Guarantee banner above the fold */}
      {/* ===================================================================== */}
      <section className="relative w-full overflow-hidden bg-charcoal text-inverse-on-surface">
        <picture className="pointer-events-none select-none">
          <source media="(max-width: 767px)" srcSet="/assets/images/hero-farmer-mobile.webp" />
          <img
            src="/assets/images/hero-farmer.webp"
            alt="Indian farmer standing in a green soybean field checking agricultural support on his smartphone"
            width="1280"
            height="714"
            fetchPriority="high"
            decoding="sync"
            className="absolute inset-0 w-full h-full object-cover object-center"
          />
        </picture>
        {/* Warm Linocut & Wood-Smoke Scrim for high contrast text legibility */}
        <div
          className="absolute inset-0"
          style={{
            background:
              "linear-gradient(180deg, rgba(30,26,23,0.68) 0%, rgba(34,26,20,0.78) 55%, rgba(30,26,23,0.92) 100%)",
          }}
        />

        <div className="relative max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 pt-6 pb-8 sm:py-14 lg:py-20 flex flex-col items-center text-center">
          {/* Mustard Overline Pill */}
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded bg-secondary-container text-on-secondary-container shadow-card mb-3 sm:mb-5">
            <SproutBadgeIcon className="w-4 h-4 shrink-0" />
            <span className="font-display text-[11px] font-bold uppercase tracking-wider">
              {t.home.heroTag}
            </span>
          </div>

          <h1 className="font-display font-bold text-2xl sm:text-4xl lg:text-[46px] text-inverse-on-surface max-w-4xl tracking-tight leading-tight mb-2.5 sm:mb-4">
            {t.home.heroTitle}
          </h1>

          <p className="font-display text-sm sm:text-lg text-surface-container-high max-w-2xl leading-relaxed mb-4 sm:mb-6">
            {t.home.heroDesc}
          </p>

          {/* Primary & Secondary CTAs */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 sm:gap-4 w-full sm:w-auto">
            <button
              type="button"
              onClick={scrollToWorkbench}
              className="ks-btn-primary inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-lg text-sm font-bold uppercase tracking-wider"
            >
              <ClipboardIcon className="w-5 h-5 shrink-0" />
              <span>{t.home.heroPrimaryCta}</span>
            </button>

            <button
              type="button"
              onClick={handleHeroSpeak}
              className="ks-btn-secondary inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg text-sm font-bold uppercase tracking-wider"
            >
              <MicIcon className="w-5 h-5 shrink-0" />
              <span>{t.home.heroSpeakCta}</span>
              <span className="text-[11px] bg-charcoal/85 border border-white/25 px-2 py-0.5 rounded font-mono text-white">
                {t.home.heroLangPill}
              </span>
            </button>
          </div>

          {/* Honest Dynamic Channel Status Line */}
          <div className="mt-3 sm:mt-5 inline-flex items-center gap-2 text-xs font-semibold text-surface-variant">
            <span className="inline-block w-2.5 h-2.5 rounded-full bg-tertiary-fixed-dim shrink-0" />
            <span>
              {publicConfig?.call_number
                ? formatT(t.home.heroDialerStatus, { number: publicConfig.call_number })
                : t.home.heroActiveStatus}
            </span>
          </div>
        </div>
      </section>

      {/* ===================================================================== */}
      {/* 2. HONESTY GUARANTEE RIBBON (Prominent above the fold)                */}
      {/* ===================================================================== */}
      <section
        id="honesty-guarantee"
        aria-label={t.home.honestyBadgeTitle}
        className="w-full bg-secondary-fixed/40 border-y border-mustard-border/40 py-2.5 sm:py-3.5 shadow-card"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-center gap-2 sm:gap-4 text-center sm:text-left">
          <div className="inline-flex items-center gap-2 shrink-0">
            <span className="w-8 h-8 sm:w-9 sm:h-9 rounded-full bg-surface-container-high border border-paper-border flex items-center justify-center text-primary">
              <VerifiedSealIcon className="w-5 h-5" />
            </span>
            <span className="font-display font-bold text-sm sm:text-base text-on-surface">
              {t.home.honestyBadgeTitle}
            </span>
          </div>
          <p className="text-xs sm:text-sm text-on-surface-variant max-w-3xl leading-snug font-medium">
            {t.home.honestyGuarantee}
          </p>
        </div>
      </section>

      {/* ===================================================================== */}
      {/* 3. 'WHAT CAN WE HELP WITH?' 5-CATEGORY CATALOG                        */}
      {/* ===================================================================== */}
      <section className="w-full bg-surface-container-low py-10 sm:py-12 border-b border-outline-variant/40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 mb-6 sm:mb-8">
            <div>
              <span className="font-display text-[11px] font-bold text-primary uppercase tracking-widest block mb-1">
                {t.home.catalogEyebrow}
              </span>
              <h2 className="font-display font-bold text-2xl sm:text-3xl text-on-surface tracking-tight">
                {t.home.catalogTitle}
              </h2>
            </div>
            <p className="text-sm text-on-surface-variant max-w-md leading-relaxed">
              {t.home.catalogSubtitle}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {CATEGORY_CARDS_META.map(({ key, Icon, accentClass, chipBgClass }) => {
              const cardCopy = t.home.catalogCards[key];
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => handleSelectCategoryCard(key)}
                  className="group text-left ks-card-paper rounded-xl p-4 sm:p-5 hover:border-primary/60 transition-all flex flex-col justify-between"
                >
                  <div>
                    <div
                      className={`w-12 h-12 rounded-lg flex items-center justify-center mb-3 transition-transform group-hover:scale-105 ${chipBgClass}`}
                    >
                      <Icon className="w-7 h-7" />
                    </div>
                    <h3 className="font-display font-bold text-lg text-on-surface mb-1.5 leading-snug">
                      {cardCopy.title}
                    </h3>
                    <p className="text-sm text-on-surface-variant leading-relaxed">
                      {cardCopy.desc}
                    </p>
                  </div>
                  <div className={`mt-4 pt-2 border-t border-paper-border flex items-center justify-between text-xs font-bold ${accentClass}`}>
                    <span>{cardCopy.routeLabel}</span>
                    <ArrowRightIcon className="w-4 h-4 shrink-0" />
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* ===================================================================== */}
      {/* 4. 'HOW IT WORKS' DARK RUSTIC SPLIT SECTION                           */}
      {/* ===================================================================== */}
      <section className="w-full bg-charcoal text-wood-white py-12 sm:py-16">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
          <div className="lg:col-span-5 space-y-4">
            <div className="inline-flex items-center gap-1.5 text-secondary-fixed">
              <RouteIcon className="w-4 h-4" />
              <span className="font-display text-[11px] font-bold uppercase tracking-widest">
                {t.home.howEyebrow}
              </span>
            </div>
            <h2 className="font-display font-bold text-2xl sm:text-3xl text-wood-white tracking-tight leading-tight">
              {t.home.howTitle}
            </h2>
            <p className="text-sm sm:text-base text-surface-variant leading-relaxed">
              {t.home.howDesc}
            </p>
            <div className="pt-2">
              <button
                type="button"
                onClick={scrollToWorkbench}
                className="ks-btn-primary inline-flex items-center gap-2 px-6 py-2.5 rounded-lg text-sm font-bold uppercase tracking-wider"
              >
                <span>{t.home.howCta}</span>
                <ArrowDownIcon className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="lg:col-span-7 space-y-4">
            <div className="flex items-start gap-4 bg-white/[0.06] border border-white/10 rounded-xl p-4 sm:p-5">
              <div className="w-11 h-11 shrink-0 rounded-full bg-mustard text-mustard-ink flex items-center justify-center font-display font-bold text-lg">
                1
              </div>
              <div>
                <span className="font-display text-[11px] font-bold text-secondary-fixed uppercase tracking-wider block mb-1">
                  {t.home.howSteps.s1Tag}
                </span>
                <h3 className="font-display font-bold text-lg text-wood-white mb-1">
                  {t.home.howSteps.s1Title}
                </h3>
                <p className="text-sm text-surface-dim leading-relaxed">{t.home.howSteps.s1Desc}</p>
              </div>
            </div>

            <div className="flex items-start gap-4 bg-white/[0.06] border border-white/10 rounded-xl p-4 sm:p-5">
              <div className="w-11 h-11 shrink-0 rounded-full bg-primary-container text-on-primary-container flex items-center justify-center font-display font-bold text-lg">
                2
              </div>
              <div>
                <span className="font-display text-[11px] font-bold text-primary-fixed uppercase tracking-wider block mb-1">
                  {t.home.howSteps.s2Tag}
                </span>
                <h3 className="font-display font-bold text-lg text-wood-white mb-1">
                  {t.home.howSteps.s2Title}
                </h3>
                <p className="text-sm text-surface-dim leading-relaxed">{t.home.howSteps.s2Desc}</p>
              </div>
            </div>

            <div className="flex items-start gap-4 bg-white/[0.06] border border-white/10 rounded-xl p-4 sm:p-5">
              <div className="w-11 h-11 shrink-0 rounded-full bg-tertiary text-on-tertiary flex items-center justify-center font-display font-bold text-lg">
                3
              </div>
              <div>
                <span className="font-display text-[11px] font-bold text-tertiary-fixed uppercase tracking-wider block mb-1">
                  {t.home.howSteps.s3Tag}
                </span>
                <h3 className="font-display font-bold text-lg text-wood-white mb-1">
                  {t.home.howSteps.s3Title}
                </h3>
                <p className="text-sm text-surface-dim leading-relaxed">{t.home.howSteps.s3Desc}</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ===================================================================== */}
      {/* 5. 'MORE FROM KISAN SAATHI' SCALLOPED SEAL OMNICHANNEL CARDS          */}
      {/* ===================================================================== */}
      <section className="w-full bg-surface-container-high py-12 sm:py-14 border-b border-outline-variant/40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <span className="font-display text-[11px] font-bold text-primary uppercase tracking-widest block mb-1">
            {t.home.moreEyebrow}
          </span>
          <h2 className="font-display font-bold text-2xl sm:text-3xl text-on-surface tracking-tight mb-8">
            {t.home.moreTitle}
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {/* Card 1: Track Status */}
            <div className="ks-card-paper rounded-2xl p-6 flex flex-col items-center text-center">
              <div className="relative w-24 h-24 mb-4 flex items-center justify-center">
                <ScallopSealBg className="w-24 h-24 text-secondary-fixed motion-safe:animate-[spin_60s_linear_infinite]" />
                <div className="absolute w-16 h-16 rounded-full bg-surface-container border border-paper-border flex items-center justify-center text-primary">
                  <SearchIcon className="w-7 h-7" />
                </div>
              </div>
              <h3 className="font-display font-bold text-xl text-on-surface mb-2">{t.nav.track}</h3>
              <p className="text-sm text-on-surface-variant max-w-xs mb-5 flex-1 leading-relaxed">
                {t.home.trackCardDesc}
              </p>
              <button
                type="button"
                onClick={() => onNavigate("track", "/track")}
                className="ks-btn-primary px-5 py-2.5 rounded-lg text-xs font-bold uppercase tracking-wider"
              >
                {t.home.trackCardBtn}
              </button>
            </div>

            {/* Card 2: Web Voice Call / Dialer */}
            <div className="ks-card-paper rounded-2xl p-6 flex flex-col items-center text-center">
              <div className="relative w-24 h-24 mb-4 flex items-center justify-center">
                <ScallopSealBg className="w-24 h-24 text-primary-fixed motion-safe:animate-[spin_45s_linear_infinite_reverse]" />
                <div className="absolute w-16 h-16 rounded-full bg-surface-container border border-paper-border flex items-center justify-center text-primary">
                  <PhoneIcon className="w-7 h-7" />
                </div>
              </div>
              <div className="text-[11px] font-bold uppercase tracking-widest text-primary mb-1">
                {t.home.voiceChannelTag}
              </div>
              <h3 className="font-display font-bold text-xl text-on-surface mb-2">
                {publicConfig?.tel_url ? t.home.voiceTitleTel : t.home.voiceTitleWeb}
              </h3>
              <p className="text-sm text-on-surface-variant max-w-xs mb-5 flex-1 leading-relaxed">
                {publicConfig?.tel_url ? t.home.voiceDescTel : t.home.voiceDescWeb}
              </p>
              <div className="flex flex-wrap justify-center gap-2">
                {publicConfig?.tel_url ? (
                  <>
                    <a
                      href={publicConfig.tel_url}
                      className="ks-btn-primary inline-flex items-center justify-center px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                    >
                      {formatT(t.home.callDialerBtn, { number: publicConfig.call_number })}
                    </a>
                    <a
                      href="/call.html"
                      className="ks-btn-ghost inline-flex items-center justify-center px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                    >
                      {t.home.openWebCallBtn}
                    </a>
                  </>
                ) : (
                  <a
                    href="/call.html"
                    className="ks-btn-primary inline-flex items-center justify-center px-5 py-2.5 rounded-lg text-xs font-bold uppercase tracking-wider"
                  >
                    {t.home.startWebCallBtn}
                  </a>
                )}
              </div>
            </div>

            {/* Card 3: WhatsApp Channel */}
            <div className="ks-card-paper rounded-2xl p-6 flex flex-col items-center text-center">
              <div className="relative w-24 h-24 mb-4 flex items-center justify-center">
                <ScallopSealBg className="w-24 h-24 text-tertiary-fixed motion-safe:animate-[spin_55s_linear_infinite]" />
                <div className="absolute w-16 h-16 rounded-full bg-surface-container border border-paper-border flex items-center justify-center text-tertiary">
                  <ChatIcon className="w-7 h-7" />
                </div>
              </div>
              <div className="text-[11px] font-bold uppercase tracking-widest text-tertiary mb-1">
                {t.home.waChannelTag}
              </div>
              <h3 className="font-display font-bold text-xl text-on-surface mb-2">{t.home.waTitle}</h3>
              <p className="text-sm text-on-surface-variant max-w-xs mb-4 flex-1 leading-relaxed">
                {t.home.waDesc}
              </p>
              <div className="space-y-2 w-full">
                <div className="flex flex-wrap justify-center gap-2">
                  {publicConfig?.whatsapp_sandbox_join_url && (
                    <a
                      href={publicConfig.whatsapp_sandbox_join_url}
                      target="_blank"
                      rel="noreferrer"
                      className="ks-btn-ghost inline-flex items-center justify-center px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                    >
                      {t.home.joinSandboxBtn}
                    </a>
                  )}
                  {publicConfig?.whatsapp_url ? (
                    <a
                      href={publicConfig.whatsapp_url}
                      target="_blank"
                      rel="noreferrer"
                      className="ks-btn-forest inline-flex items-center justify-center px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                    >
                      {publicConfig?.whatsapp_sandbox_join_url ? "2. " : ""}
                      {formatT(t.home.chatWaBtn, { number: publicConfig.whatsapp_number })}
                    </a>
                  ) : (
                    <span className="text-xs text-on-surface-variant bg-surface-container-low border border-paper-border px-3 py-2 rounded-lg inline-block">
                      {t.home.waConfigHint}
                    </span>
                  )}
                </div>
                {(publicConfig?.messaging_provider === "twilio" ||
                  String(publicConfig?.whatsapp_number || "").replace(/\D/g, "") === "14155238886") &&
                  publicConfig?.whatsapp_number &&
                  !publicConfig?.whatsapp_sandbox_join_url && (
                    <p className="text-xs text-on-surface-variant leading-snug">
                      {formatT(t.home.twilioSandboxNote, { number: publicConfig.whatsapp_number })}
                    </p>
                  )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ===================================================================== */}
      {/* 6. 'REPORT A GRIEVANCE ONLINE' INTERACTIVE PAPER CARD                 */}
      {/* ===================================================================== */}
      <section className="w-full bg-surface py-12 sm:py-14 scroll-mt-20" id="report-interactive">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="ks-stitched-panel rounded-2xl overflow-hidden">
            {/* Header Bar with Live Stage & Engine + New Complaint Reset */}
            <div className="bg-surface-container-high px-4 sm:px-6 py-4 border-b border-outline-variant/60 flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-tertiary shrink-0" />
                  <h2 className="font-display font-bold text-lg sm:text-xl text-on-surface">
                    {t.home.reportTitle}
                  </h2>
                </div>
                <p className="text-xs text-on-surface-variant mt-0.5">
                  {reportMode === "chat" ? (
                    <>
                      {t.home.liveStageLabel}{" "}
                      <span className="font-mono font-bold text-primary">{stage}</span>
                      {publicConfig?.llm_provider ? ` • ${t.home.engineLabel} ${publicConfig.llm_provider}` : ""}
                    </>
                  ) : (
                    t.home.directSubtitle
                  )}
                </p>
              </div>

              {reportMode === "chat" && (
                <button
                  type="button"
                  onClick={startNewConversation}
                  className="min-h-[44px] px-4 py-2 rounded-lg bg-surface-container-lowest border border-input-border text-xs font-bold text-on-surface hover:bg-surface-container transition-colors"
                >
                  {t.home.newComplaintBtn}
                </button>
              )}
            </div>

            {/* Mode Tabs */}
            <div className="bg-surface-container-low px-4 sm:px-6 pt-2 border-b border-outline-variant/50 flex flex-wrap gap-4 sm:gap-6">
              <button
                type="button"
                onClick={() => setReportMode("chat")}
                className={`min-h-[44px] pb-2.5 pt-2 text-xs sm:text-sm font-bold uppercase tracking-wider border-b-2 transition-colors ${
                  reportMode === "chat"
                    ? "border-primary text-primary"
                    : "border-transparent text-on-surface-variant hover:text-on-surface"
                }`}
              >
                {t.home.tabChat}
              </button>
              <button
                type="button"
                onClick={() => setReportMode("direct")}
                className={`min-h-[44px] pb-2.5 pt-2 text-xs sm:text-sm font-bold uppercase tracking-wider border-b-2 transition-colors ${
                  reportMode === "direct"
                    ? "border-primary text-primary"
                    : "border-transparent text-on-surface-variant hover:text-on-surface"
                }`}
              >
                {t.home.tabDirect}
              </button>
            </div>

            {/* Interactive Workbench Body */}
            <div className="p-4 sm:p-6 space-y-5">
              {/* Contact & Language Metadata */}
              <div className="grid grid-cols-1 sm:grid-cols-12 gap-4">
                <div className="sm:col-span-7 space-y-1">
                  <label
                    htmlFor="ks-farmer-phone"
                    className="flex flex-wrap items-center justify-between gap-1 text-xs sm:text-sm font-bold text-on-surface"
                  >
                    <span>{t.common.phoneLabel}</span>
                    <span className="text-xs font-normal text-on-surface-variant">{t.common.phoneHint}</span>
                  </label>
                  <input
                    id="ks-farmer-phone"
                    ref={phoneInputRef}
                    type="tel"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder={t.common.phonePlaceholder}
                    className="ks-input w-full px-3.5 py-2.5 text-sm font-medium"
                  />
                </div>

                <div className="sm:col-span-5 space-y-1">
                  <label
                    htmlFor="ks-intake-lang"
                    className="block text-xs sm:text-sm font-bold text-on-surface"
                  >
                    {t.common.languageLabel}
                  </label>
                  <select
                    id="ks-intake-lang"
                    value={lang}
                    onChange={(e) => setLang(e.target.value)}
                    className="ks-input w-full px-3.5 py-2.5 text-sm font-medium cursor-pointer"
                  >
                    <option value="mr">{t.common.langMr}</option>
                    <option value="hi">{t.common.langHi}</option>
                    <option value="en">{t.common.langEn}</option>
                  </select>
                </div>
              </div>

              {reportMode === "chat" ? (
                <>
                  {/* Skeuomorphic Parchment Chat Transcript Stream */}
                  <div
                    ref={chatStreamRef}
                    aria-live="polite"
                    className="flex flex-col gap-3 bg-surface-container-low border border-paper-border rounded-xl p-4 min-h-[220px] max-h-80 overflow-y-auto"
                  >
                    {messages.map((m, idx) => (
                      <div
                        key={idx}
                        className={`flex items-start gap-2.5 max-w-[90%] sm:max-w-[85%] ${
                          m.role === "farmer" ? "self-end flex-row-reverse" : "self-start"
                        }`}
                      >
                        <div
                          className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 text-xs font-bold ${
                            m.role === "farmer"
                              ? "bg-secondary-fixed text-on-secondary-fixed border border-mustard-border/50"
                              : "bg-primary-container text-on-primary-container"
                          }`}
                          aria-hidden="true"
                        >
                          {m.role === "farmer" ? (
                            <UserIcon className="w-4 h-4" />
                          ) : (
                            <span className="font-display">KS</span>
                          )}
                        </div>
                        <div
                          className={`p-3 rounded-xl text-sm leading-relaxed border ${
                            m.role === "farmer"
                              ? "bg-secondary-fixed/35 border-mustard-border/40 text-on-surface"
                              : "bg-surface-container-lowest border-paper-border text-on-surface shadow-card"
                          }`}
                        >
                          <div
                            className={`text-[10px] font-bold uppercase tracking-wider mb-1 ${
                              m.role === "farmer" ? "text-secondary" : "text-primary"
                            }`}
                          >
                            {m.role === "farmer" ? t.home.chatSpeakerYou : t.home.chatSpeakerDesk}
                          </div>
                          <div>{m.content}</div>
                        </div>
                      </div>
                    ))}
                  </div>

                  <audio ref={audioRef} className="hidden" />

                  {/* Registered Complaint Receipt Card */}
                  {registeredInfo && (
                    <div className="rounded-xl bg-tertiary-fixed/30 border border-tertiary/40 p-4 space-y-2.5 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-display font-bold text-on-surface">
                            {t.home.complaintRegisteredPrefix}{" "}
                            <span className="font-mono text-primary">{registeredInfo.complaint_code}</span>
                          </span>
                          <StatusWithTier status="REGISTERED_INTERNAL" uiLang={uiLang} />
                        </div>
                        <button
                          type="button"
                          onClick={() => onTrackCode(registeredInfo.complaint_code, phone)}
                          className="ks-btn-forest px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                        >
                          {t.common.trackStatusBtn}
                        </button>
                      </div>

                      <p className="text-xs font-semibold text-on-secondary-fixed bg-secondary-fixed/50 border border-mustard-border/40 rounded-lg px-3 py-2">
                        {registeredInfo.routing?.status_meaning || t.home.registeredDisclaimerFallback}
                      </p>

                      {whatsappNotice && (
                        <p className="text-xs text-on-surface font-medium">{whatsappNotice}</p>
                      )}

                      {registeredInfo.routing && (
                        <div className="text-xs text-on-surface-variant space-y-1">
                          <div>
                            <strong className="text-on-surface">{t.home.officialDeptLabel}</strong>{" "}
                            {registeredInfo.routing.department} (
                            <a
                              href={registeredInfo.routing.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-primary font-semibold underline"
                            >
                              {registeredInfo.routing.url}
                            </a>
                            , {t.common.helpline}: {registeredInfo.routing.helpline})
                          </div>
                          <div>
                            <strong className="text-on-surface">{t.home.docsNeededLabel}</strong>{" "}
                            {(registeredInfo.routing.documents_needed || []).join(", ")}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  {chatError && (
                    <div
                      role="alert"
                      className="rounded-lg bg-error-container border border-error/40 px-3.5 py-2.5 text-xs font-medium text-on-error-container"
                    >
                      {chatError}
                    </div>
                  )}

                  <input
                    ref={chatFileRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp,application/pdf"
                    onChange={handleChatFileUpload}
                    className="hidden"
                  />

                  <form onSubmit={sendTextTurn} className="space-y-3">
                    <div>
                      <textarea
                        rows={2}
                        value={inputText}
                        onChange={(e) => setInputText(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && !e.shiftKey) {
                            e.preventDefault();
                            sendTextTurn(e);
                          }
                        }}
                        placeholder={t.home.chatPlaceholder}
                        aria-label={t.home.chatPlaceholder}
                        className="ks-input w-full px-3.5 py-2.5 text-sm resize-y"
                      />
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2.5">
                      <button
                        type="button"
                        disabled={sending}
                        aria-label={`${t.home.attachBtn} — ${t.home.attachAria}`}
                        onClick={() => chatFileRef.current?.click()}
                        className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-surface-container border border-paper-border text-xs sm:text-sm font-bold text-on-surface hover:bg-surface-container-high disabled:opacity-60 transition-colors"
                      >
                        <AttachIcon className="w-4 h-4 shrink-0" />
                        <span>{t.home.attachBtn}</span>
                      </button>

                      <div className="flex flex-wrap items-center gap-2.5">
                        <button
                          type="button"
                          onClick={toggleMic}
                          aria-label={`${recording ? t.home.stopMicBtn : t.home.speakBtn} — ${t.home.speakAria}`}
                          aria-pressed={recording}
                          className={`min-h-[44px] inline-flex items-center justify-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition-all ${
                            recording
                              ? "bg-error text-on-error border border-on-error-container motion-safe:animate-pulse"
                              : "ks-btn-secondary"
                          }`}
                        >
                          <MicIcon className="w-4 h-4 shrink-0" />
                          <span>{recording ? t.home.stopMicBtn : t.home.speakBtn}</span>
                        </button>

                        <button
                          type="submit"
                          disabled={sending}
                          aria-label={sending ? t.home.sendingBtn : t.home.sendBtn}
                          className="ks-btn-primary inline-flex items-center justify-center gap-2 px-5 py-2 rounded-lg text-xs sm:text-sm font-bold uppercase tracking-wider disabled:opacity-60"
                        >
                          <span>{sending ? t.home.sendingBtn : t.home.sendBtn}</span>
                          <SendIcon className="w-4 h-4 shrink-0" />
                        </button>
                      </div>
                    </div>
                  </form>

                  <p className="text-center text-xs text-on-surface-variant pt-1">
                    {t.home.chatComposerNote}
                  </p>
                </>
              ) : (
                <form onSubmit={handleDirectSubmit} className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                    <div>
                      <label htmlFor="ks-direct-name" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directNameLabel}
                      </label>
                      <input
                        id="ks-direct-name"
                        type="text"
                        required
                        value={directForm.farmer_name}
                        onChange={(e) => setDirectForm((p) => ({ ...p, farmer_name: e.target.value }))}
                        placeholder={t.home.directNamePlaceholder}
                        className="ks-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="ks-direct-village" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directVillageLabel}
                      </label>
                      <input
                        id="ks-direct-village"
                        type="text"
                        required
                        value={directForm.village}
                        onChange={(e) => setDirectForm((p) => ({ ...p, village: e.target.value }))}
                        placeholder={t.home.directVillagePlaceholder}
                        className="ks-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="ks-direct-taluka" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directTalukaLabel}
                      </label>
                      <input
                        id="ks-direct-taluka"
                        type="text"
                        required
                        value={directForm.taluka}
                        onChange={(e) => setDirectForm((p) => ({ ...p, taluka: e.target.value }))}
                        placeholder={t.home.directTalukaPlaceholder}
                        className="ks-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="ks-direct-district" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directDistrictLabel}
                      </label>
                      <input
                        id="ks-direct-district"
                        type="text"
                        required
                        value={directForm.district}
                        onChange={(e) => setDirectForm((p) => ({ ...p, district: e.target.value }))}
                        placeholder={t.home.directDistrictPlaceholder}
                        className="ks-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label htmlFor="ks-direct-category" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directCategoryLabel}
                      </label>
                      <select
                        id="ks-direct-category"
                        value={directForm.category}
                        onChange={(e) => setDirectForm((p) => ({ ...p, category: e.target.value }))}
                        className="ks-input w-full px-3 py-2 text-sm"
                      >
                        {CATEGORIES.map((c) => (
                          <option key={c} value={c}>
                            {translateCategory(c, uiLang)}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label htmlFor="ks-direct-urgency" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directUrgencyLabel}
                      </label>
                      <select
                        id="ks-direct-urgency"
                        value={directForm.urgency}
                        onChange={(e) => setDirectForm((p) => ({ ...p, urgency: e.target.value }))}
                        className="ks-input w-full px-3 py-2 text-sm"
                      >
                        <option value="MEDIUM">{t.urgencies.MEDIUM}</option>
                        <option value="HIGH">{t.urgencies.HIGH_DETAIL}</option>
                        <option value="LOW">{t.urgencies.LOW}</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <label htmlFor="ks-direct-details" className="block text-xs font-bold text-on-surface mb-1">
                      {t.home.directDetailsLabel}
                    </label>
                    <textarea
                      id="ks-direct-details"
                      rows={3}
                      required
                      value={directForm.description}
                      onChange={(e) => setDirectForm((p) => ({ ...p, description: e.target.value }))}
                      placeholder={t.home.directDetailsPlaceholder}
                      className="ks-input w-full px-3.5 py-2.5 text-sm"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                    <div>
                      <label htmlFor="ks-direct-extra" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directExtraLabel}
                      </label>
                      <input
                        id="ks-direct-extra"
                        type="text"
                        value={directForm.extra_detail}
                        onChange={(e) => setDirectForm((p) => ({ ...p, extra_detail: e.target.value }))}
                        placeholder={t.home.directExtraPlaceholder}
                        className="ks-input w-full px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="ks-direct-files" className="block text-xs font-bold text-on-surface mb-1">
                        {t.home.directFilesLabel}
                      </label>
                      <input
                        id="ks-direct-files"
                        ref={directFileRef}
                        type="file"
                        multiple
                        accept="image/jpeg,image/png,image/webp,application/pdf"
                        onChange={(e) => setDirectFiles(Array.from(e.target.files || []))}
                        className="ks-input w-full px-3 py-2 text-xs file:mr-3 file:py-1 file:px-2.5 file:rounded file:border-0 file:text-xs file:font-bold file:bg-surface-container file:text-on-surface"
                      />
                    </div>
                  </div>

                  {directFiles.length > 0 && (
                    <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-lg bg-surface-container-high border border-paper-border text-xs">
                      <span className="font-semibold text-on-surface">
                        {directFiles.length === 1
                          ? formatT(t.home.directFilesSelectedOne, { count: directFiles.length })
                          : formatT(t.home.directFilesSelectedMany, { count: directFiles.length })}{" "}
                        ({directFiles.map((f) => f.name).join(", ")})
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setDirectFiles([]);
                          if (directFileRef.current) directFileRef.current.value = "";
                        }}
                        className="inline-flex items-center gap-1 text-error font-bold hover:underline"
                      >
                        <CloseIcon className="w-3.5 h-3.5" />
                        <span>{t.home.directClearFiles}</span>
                      </button>
                    </div>
                  )}

                  <label className="min-h-[44px] flex items-center gap-2.5 text-xs sm:text-sm text-on-surface cursor-pointer">
                    <input
                      type="checkbox"
                      checked={directForm.send_whatsapp}
                      onChange={(e) => setDirectForm((p) => ({ ...p, send_whatsapp: e.target.checked }))}
                      className="w-5 h-5 rounded accent-tertiary border-2 border-on-surface shrink-0"
                    />
                    <span>{t.home.directWaCheckbox}</span>
                  </label>

                  {directError && (
                    <div
                      role="alert"
                      className="rounded-lg bg-error-container border border-error/40 px-3.5 py-2.5 text-xs font-medium text-on-error-container"
                    >
                      {directError}
                    </div>
                  )}

                  {directResult && (
                    <div className="rounded-xl bg-tertiary-fixed/30 border border-tertiary/40 p-4 space-y-2.5 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-display font-bold text-on-surface">
                            {t.home.directResultTitle}{" "}
                            <span className="font-mono text-primary">{directResult.complaint_code}</span>{" "}
                            {directResult.evidence_count === 1
                              ? formatT(t.home.directFilesCountOne, { count: directResult.evidence_count })
                              : formatT(t.home.directFilesCountMany, { count: directResult.evidence_count })}
                          </span>
                          <StatusWithTier status={directResult.status || "REGISTERED_INTERNAL"} uiLang={uiLang} />
                        </div>
                        <button
                          type="button"
                          onClick={() => onTrackCode(directResult.complaint_code, phone)}
                          className="ks-btn-forest px-4 py-2 rounded-lg text-xs font-bold uppercase tracking-wider"
                        >
                          {t.common.trackStatusBtn}
                        </button>
                      </div>
                      <p className="text-xs font-semibold text-on-secondary-fixed bg-secondary-fixed/50 border border-mustard-border/40 rounded-lg px-3 py-2">
                        {directResult.disclaimer}
                      </p>
                      <p className="text-xs text-on-surface">
                        <strong>{t.home.directWaConfirmLabel}</strong>{" "}
                        {directResult.whatsapp_notified
                          ? t.home.directWaNotified
                          : formatT(t.home.directWaNotSent, {
                              reason: directResult.whatsapp_error || t.home.directWaInactive,
                            })}
                      </p>
                      {directResult.routing && (
                        <div className="text-xs text-on-surface-variant">
                          <strong className="text-on-surface">{t.home.directOfficialChannelLabel}</strong>{" "}
                          {directResult.routing.department} (
                          <a
                            href={directResult.routing.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-primary font-semibold underline"
                          >
                            {directResult.routing.url}
                          </a>
                          , {t.common.helpline}: {directResult.routing.helpline})
                        </div>
                      )}
                    </div>
                  )}

                  <button
                    type="submit"
                    disabled={directSubmitting}
                    className="ks-btn-primary px-6 py-2.5 rounded-lg text-sm font-bold uppercase tracking-wider disabled:opacity-60"
                  >
                    {directSubmitting ? t.home.directSubmittingBtn : t.home.directSubmitBtn}
                  </button>
                </form>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* ===================================================================== */}
      {/* 7. 'WHY FARMERS CAN TRUST KISAN SAATHI' TRANSPARENT STATUS LADDER     */}
      {/* Clearly distinguishes Internal vs Verified Official stages (all 7)    */}
      {/* ===================================================================== */}
      <section className="w-full bg-charcoal text-wood-white py-12 sm:py-16 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-3xl mx-auto mb-8 sm:mb-10">
            <span className="font-display text-[11px] font-bold text-secondary-fixed uppercase tracking-widest block mb-1.5">
              {t.home.trustEyebrow}
            </span>
            <h2 className="font-display font-bold text-2xl sm:text-3xl text-wood-white tracking-tight mb-2">
              {t.home.trustTitle}
            </h2>
            <p className="text-sm sm:text-base text-surface-variant leading-relaxed">
              {t.home.trustSubtitle}
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-3">
            {trustCards.map((st) => (
              <div
                key={st.statusCode}
                className={`rounded-xl p-4 flex flex-col justify-between border ${
                  st.rejected
                    ? "bg-error-container/15 border-primary-fixed/30"
                    : st.official
                      ? "bg-tertiary-container/30 border-tertiary-fixed/25"
                      : "bg-white/[0.05] border-white/15"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-1 mb-2.5">
                    <span
                      className={`font-mono text-xs font-bold ${
                        st.official ? "text-tertiary-fixed" : "text-secondary-fixed"
                      }`}
                    >
                      {st.num}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                        st.official
                          ? "bg-tertiary text-on-tertiary"
                          : "bg-white/15 text-surface-container-high"
                      }`}
                    >
                      {st.official ? t.common.verifiedOfficialBadge : t.common.internalBadge}
                    </span>
                  </div>
                  <h3
                    className={`font-display font-bold text-sm mb-1 ${
                      st.official ? "text-tertiary-fixed" : "text-wood-white"
                    }`}
                  >
                    {st.title}
                  </h3>
                  <p className="text-xs text-surface-dim leading-snug">{st.desc}</p>
                </div>
                <div
                  className={`mt-3 pt-2 border-t border-white/10 text-[11px] font-semibold ${
                    st.official ? "text-tertiary-fixed" : "text-secondary-fixed"
                  }`}
                >
                  {st.foot}
                </div>
              </div>
            ))}
          </div>

          <div className="mt-8 p-4 sm:p-5 rounded-xl bg-white/[0.06] border border-white/10 flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="flex items-center gap-3 text-center sm:text-left">
              <ShieldIcon className="w-6 h-6 text-secondary-fixed shrink-0 hidden sm:block" />
              <span className="text-xs sm:text-sm text-surface-variant leading-relaxed">
                {t.home.trustFooterText}
              </span>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("track", "/track")}
              className="shrink-0 min-h-[44px] px-5 py-2 rounded-lg bg-white/10 hover:bg-white/20 text-wood-white text-xs font-bold uppercase tracking-wider transition-colors"
            >
              {t.home.trustFooterBtn}
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
