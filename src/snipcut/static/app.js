(() => {
  "use strict";

  const FALLBACK_PRESETS = [
    {
      id: "youtube",
      label: "YouTube Tight",
      summary: "-30 dB | 0.38s | 16:9",
      noise_db: -30.0,
      min_silence: 0.38,
      pad_sec: 0.1,
      min_speech: 0.15,
      loudness_norm: true,
      aspect_ratio: "original",
      voice_polish: false,
      cut_mode: "remove",
    },
    {
      id: "podcast",
      label: "Podcast Natural",
      summary: "-34 dB | 0.65s | Voice Polish",
      noise_db: -34.0,
      min_silence: 0.65,
      pad_sec: 0.18,
      min_speech: 0.2,
      loudness_norm: true,
      aspect_ratio: "original",
      voice_polish: true,
      cut_mode: "remove",
    },
    {
      id: "shorts",
      label: "Shorts 9:16",
      summary: "-28 dB | 0.30s | 9:16 Blur",
      noise_db: -28.0,
      min_silence: 0.3,
      pad_sec: 0.08,
      min_speech: 0.15,
      loudness_norm: true,
      aspect_ratio: "9:16-blur",
      voice_polish: false,
      cut_mode: "remove",
    },
    {
      id: "lecture",
      label: "Lecture Clean",
      summary: "-32 dB | 0.55s | Natural",
      noise_db: -32.0,
      min_silence: 0.55,
      pad_sec: 0.14,
      min_speech: 0.18,
      loudness_norm: false,
      aspect_ratio: "original",
      voice_polish: false,
      cut_mode: "remove",
    },
    {
      id: "gaming",
      label: "Gaming Highlights",
      summary: "-26 dB | 0.28s | Punchy",
      noise_db: -26.0,
      min_silence: 0.28,
      pad_sec: 0.06,
      min_speech: 0.12,
      loudness_norm: true,
      aspect_ratio: "original",
      voice_polish: false,
      cut_mode: "remove",
    },
    {
      id: "asmr",
      label: "ASMR / Ambient",
      summary: "-42 dB | 0.90s | Gentle",
      noise_db: -42.0,
      min_silence: 0.9,
      pad_sec: 0.25,
      min_speech: 0.2,
      loudness_norm: false,
      aspect_ratio: "original",
      voice_polish: false,
      cut_mode: "remove",
    },
  ];

  const state = {
    jobId: null,
    media: null,
    analysis: null,
    waveform: [],
    presets: FALLBACK_PRESETS,
    activePresetId: null,
    cutMode: "remove",
    livePreview: true,
    voicePolish: false,
    loudnorm: false,
    burnSubtitles: false,
    hasSubtitles: false,
    subtitleFilename: "",
    subtitleCues: [],
    captionStyle: "classic",
    whisperAvailable: false,
    snapEnabled: true,
    timelineZoom: 1,
    activeInspectorTab: "segments",
    jobsQueue: [],
    isScrubbing: false,
    activeScrubSnap: null,
    activeExportId: null,
    analyzeTimer: null,
    pollTimer: null,
    undoStack: [],
    redoStack: [],
  };

  const el = {
    btnSfxToggle: document.getElementById("btn-sfx-toggle"),
    sfxToggleLabel: document.getElementById("sfx-toggle-label"),
    btnLangToggle: document.getElementById("btn-lang-toggle"),
    langToggleLabel: document.getElementById("lang-toggle-label"),
    btnThemeToggle: document.getElementById("btn-theme-toggle"),
    themeToggleLabel: document.getElementById("theme-toggle-label"),
    ffmpegBadge: document.getElementById("ffmpegBadge"),
    whisperBadge: document.getElementById("whisperBadge"),
    dropZone: document.getElementById("dropZone"),
    fileInput: document.getElementById("fileInput"),
    browseBtn: document.getElementById("browseBtn"),
    tryDemoBtn: document.getElementById("tryDemoBtn"),
    uploadStatus: document.getElementById("uploadStatus"),
    studioShell: document.getElementById("studioShell"),
    jobQueueList: document.getElementById("jobQueueList"),
    addQueueBtn: document.getElementById("addQueueBtn"),
    saveProjectBtn: document.getElementById("saveProjectBtn"),
    loadProjectBtn: document.getElementById("loadProjectBtn"),
    projectFileInput: document.getElementById("projectFileInput"),
    fileNameLabel: document.getElementById("fileNameLabel"),
    fileSpecLabel: document.getElementById("fileSpecLabel"),
    newFileBtn: document.getElementById("newFileBtn"),
    videoPreview: document.getElementById("videoPreview"),
    audioPreview: document.getElementById("audioPreview"),
    liveCaptionOverlay: document.getElementById("liveCaptionOverlay"),
    vuMeterBars: document.getElementById("vuMeterBars"),
    vuDbReadout: document.getElementById("vuDbReadout"),
    formatSelect: document.getElementById("formatSelect"),
    aspectSelect: document.getElementById("aspectSelect"),
    audioTrackSelect: document.getElementById("audioTrackSelect"),
    subFileInput: document.getElementById("subFileInput"),
    attachSubBtn: document.getElementById("attachSubBtn"),
    autoSubBtn: document.getElementById("autoSubBtn"),
    subFileStatus: document.getElementById("subFileStatus"),
    burnSubRow: document.getElementById("burnSubRow"),
    swBurnSub: document.getElementById("sw-burn-sub"),
    captionStyleRow: document.getElementById("captionStyleRow"),
    btnAnalyze: document.getElementById("btn-analyze"),
    analyzeLabel: document.getElementById("analyze-label"),
    btnExport: document.getElementById("btn-export"),
    btnCancelRender: document.getElementById("btn-cancel-render"),
    renderBox: document.getElementById("render-box"),
    renderStatusText: document.getElementById("render-status-text"),
    renderPctText: document.getElementById("render-pct-text"),
    renderProgressFill: document.getElementById("render-progress-fill"),
    downloadLink: document.getElementById("downloadLink"),
    presetGrid: document.getElementById("presetGrid"),
    activePresetLabel: document.getElementById("activePresetLabel"),
    pacingSwitch: document.getElementById("pacing-switch"),
    swLivePreview: document.getElementById("sw-live-preview"),
    swVoicePolish: document.getElementById("sw-voice-polish"),
    swLoudnorm: document.getElementById("sw-loudnorm"),
    resetParamsBtn: document.getElementById("resetParamsBtn"),
    noiseSlider: document.getElementById("noiseSlider"),
    noiseValue: document.getElementById("noiseValue"),
    minSilenceSlider: document.getElementById("minSilenceSlider"),
    minSilenceValue: document.getElementById("minSilenceValue"),
    padSlider: document.getElementById("padSlider"),
    padValue: document.getElementById("padValue"),
    analyzeNote: document.getElementById("analyzeNote"),
    statOrig: document.getElementById("stat-orig"),
    statOrigSub: document.getElementById("stat-orig-sub"),
    statTight: document.getElementById("stat-tight"),
    statModeSub: document.getElementById("stat-mode-sub"),
    statSaved: document.getElementById("stat-saved"),
    statKeptSub: document.getElementById("stat-kept-sub"),
    statCuts: document.getElementById("stat-cuts"),
    statThreshSub: document.getElementById("stat-thresh-sub"),
    btnPlayPreview: document.getElementById("btn-play-preview"),
    playLabel: document.getElementById("play-label"),
    tcDot: document.getElementById("tc-dot"),
    tcCurrent: document.getElementById("tc-current"),
    tcTotal: document.getElementById("tc-total"),
    tcActiveClip: document.getElementById("tc-active-clip"),
    btnSplitPlayhead: document.getElementById("btn-split-playhead"),
    btnZoomOut: document.getElementById("btn-zoom-out"),
    zoomLabel: document.getElementById("zoom-label"),
    btnZoomIn: document.getElementById("btn-zoom-in"),
    btnUndo: document.getElementById("btn-undo"),
    btnRedo: document.getElementById("btn-redo"),
    btnKeepAll: document.getElementById("btn-keep-all"),
    btnResetSegs: document.getElementById("btn-reset-segs"),
    btnSnapToggle: document.getElementById("btn-snap-toggle"),
    snapToggleLabel: document.getElementById("snap-toggle-label"),
    nleScrollViewport: document.getElementById("nle-scroll-viewport"),
    nleScrollTrack: document.getElementById("nle-scroll-track"),
    nleRuler: document.getElementById("nle-ruler"),
    waveformStage: document.getElementById("waveform-stage"),
    thresholdGuide: document.getElementById("threshold-guide"),
    thresholdBadge: document.getElementById("threshold-badge"),
    snapGuide: document.getElementById("snap-guide"),
    playhead: document.getElementById("playhead"),
    playheadHandle: document.getElementById("playhead-handle"),
    playheadScrubPill: document.getElementById("playhead-scrub-pill"),
    tabSegments: document.getElementById("tab-segments"),
    tabSubtitles: document.getElementById("tab-subtitles"),
    panelSegments: document.getElementById("panel-segments"),
    panelSubtitles: document.getElementById("panel-subtitles"),
    inspectorTitle: document.getElementById("inspector-title"),
    subtitleTabTitle: document.getElementById("subtitle-tab-title"),
    inspectorHint: document.getElementById("inspector-hint"),
    chipsWrap: document.getElementById("chips-wrap"),
    segmentNote: document.getElementById("segmentNote"),
    subEditorList: document.getElementById("subEditorList"),
    subEditorHint: document.getElementById("subEditorHint"),
    btnAddCue: document.getElementById("btn-add-cue"),
    btnSaveCues: document.getElementById("btn-save-cues"),
    pacingHelp: document.getElementById("pacing-help"),
    toonTooltip: document.getElementById("toon-tooltip"),
  };

  // =========================================================================
  // 0. 100% Offline Web Audio API Mechanical Switch SFX & Render Chime
  // =========================================================================
  let sfxEnabled = true;
  let audioCtx = null;
  let masterBus = null;
  let noiseBuffer = null;

  function syncSfxToggleUI() {
    if (!el.btnSfxToggle || !el.sfxToggleLabel) return;
    el.btnSfxToggle.setAttribute("aria-pressed", String(sfxEnabled));
    el.sfxToggleLabel.textContent = sfxEnabled ? "SFX: On" : "SFX: Off";
  }

  (function initSfxPref() {
    try {
      if (localStorage.getItem("snipcut_ui_sfx") === "off") {
        sfxEnabled = false;
      }
    } catch (_err) {
      // Ignore storage restrictions
    }
    syncSfxToggleUI();
  })();

  function ensureAudioBus() {
    if (!sfxEnabled) return null;
    try {
      if (!audioCtx) {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return null;
        audioCtx = new Ctx();

        const comp = audioCtx.createDynamicsCompressor();
        comp.threshold.value = -14;
        comp.knee.value = 18;
        comp.ratio.value = 4;
        comp.attack.value = 0.002;
        comp.release.value = 0.09;
        comp.connect(audioCtx.destination);
        masterBus = comp;

        const len = Math.floor(audioCtx.sampleRate * 0.05);
        noiseBuffer = audioCtx.createBuffer(1, len, audioCtx.sampleRate);
        const data = noiseBuffer.getChannelData(0);
        let last = 0;
        for (let i = 0; i < len; i++) {
          const white = Math.random() * 2 - 1;
          last = (last + 0.38 * white) / 1.38;
          data[i] = last;
        }
      }
      if (audioCtx.state === "suspended") {
        audioCtx.resume();
      }
      return audioCtx;
    } catch (_err) {
      return null;
    }
  }

  const SWITCH_PROFILES = {
    spacebar_thock: { fStart: 225, fEnd: 68, dur: 0.044, bodyGain: 0.25, clickFreq: 980, clickQ: 1.5, clickGain: 0.16, harmonic: 335 },
    spacebar_mini: { fStart: 255, fEnd: 82, dur: 0.036, bodyGain: 0.21, clickFreq: 1180, clickQ: 1.6, clickGain: 0.14, harmonic: 380 },
    creamy_sky: { fStart: 305, fEnd: 96, dur: 0.034, bodyGain: 0.2, clickFreq: 1380, clickQ: 1.8, clickGain: 0.15, harmonic: 460 },
    sage_tactile: { fStart: 335, fEnd: 112, dur: 0.033, bodyGain: 0.19, clickFreq: 1460, clickQ: 1.7, clickGain: 0.14, harmonic: 510 },
    muted_coral: { fStart: 190, fEnd: 58, dur: 0.04, bodyGain: 0.22, clickFreq: 820, clickQ: 1.4, clickGain: 0.13, harmonic: 0 },
    utility_key: { fStart: 280, fEnd: 90, dur: 0.03, bodyGain: 0.18, clickFreq: 1260, clickQ: 1.7, clickGain: 0.13, harmonic: 0 },
    undo_key: { fStart: 255, fEnd: 80, dur: 0.031, bodyGain: 0.18, clickFreq: 1120, clickQ: 1.6, clickGain: 0.13, harmonic: 0 },
    redo_key: { fStart: 315, fEnd: 102, dur: 0.031, bodyGain: 0.18, clickFreq: 1360, clickQ: 1.6, clickGain: 0.13, harmonic: 0 },
    preset_yt: { fStart: 270, fEnd: 88, dur: 0.032, bodyGain: 0.19, clickFreq: 1220, clickQ: 1.8, clickGain: 0.14, harmonic: 405 },
    preset_pod: { fStart: 242, fEnd: 78, dur: 0.034, bodyGain: 0.2, clickFreq: 1090, clickQ: 1.8, clickGain: 0.14, harmonic: 365 },
    preset_shorts: { fStart: 325, fEnd: 108, dur: 0.03, bodyGain: 0.19, clickFreq: 1480, clickQ: 1.9, clickGain: 0.14, harmonic: 485 },
    preset_lec: { fStart: 292, fEnd: 94, dur: 0.032, bodyGain: 0.19, clickFreq: 1320, clickQ: 1.8, clickGain: 0.14, harmonic: 438 },
    preset_gaming: { fStart: 350, fEnd: 118, dur: 0.028, bodyGain: 0.21, clickFreq: 1560, clickQ: 2.0, clickGain: 0.15, harmonic: 525 },
    preset_asmr: { fStart: 210, fEnd: 74, dur: 0.038, bodyGain: 0.14, clickFreq: 960, clickQ: 1.4, clickGain: 0.09, harmonic: 315 },
    rocker_on: { fStart: 250, fEnd: 345, dur: 0.034, bodyGain: 0.17, clickFreq: 1420, clickQ: 1.9, clickGain: 0.13, harmonic: 0 },
    rocker_off: { fStart: 330, fEnd: 225, dur: 0.034, bodyGain: 0.17, clickFreq: 1080, clickQ: 1.7, clickGain: 0.13, harmonic: 0 },
    chip_keep: { fStart: 340, fEnd: 125, dur: 0.032, bodyGain: 0.19, clickFreq: 1450, clickQ: 1.7, clickGain: 0.14, harmonic: 515 },
    chip_cut: { fStart: 228, fEnd: 76, dur: 0.034, bodyGain: 0.2, clickFreq: 960, clickQ: 1.5, clickGain: 0.13, harmonic: 0 },
    menu_open: { fStart: 245, fEnd: 350, dur: 0.026, bodyGain: 0.15, clickFreq: 1440, clickQ: 1.8, clickGain: 0.12, harmonic: 420 },
    menu_select: { fStart: 320, fEnd: 135, dur: 0.03, bodyGain: 0.2, clickFreq: 1520, clickQ: 1.8, clickGain: 0.14, harmonic: 520 },
    slider_tick: { fStart: 420, fEnd: 240, dur: 0.012, bodyGain: 0.09, clickFreq: 1620, clickQ: 2.0, clickGain: 0.08, harmonic: 0 },
    snap_lock: { fStart: 520, fEnd: 880, dur: 0.022, bodyGain: 0.14, clickFreq: 1900, clickQ: 2.2, clickGain: 0.11, harmonic: 660 },
  };

  function playKeySwitch(profileName, isKeyUp) {
    const ctx = ensureAudioBus();
    if (!ctx || !masterBus) return;
    const base = SWITCH_PROFILES[profileName] || SWITCH_PROFILES.utility_key;
    const now = ctx.currentTime;
    const scaleGain = isKeyUp ? 0.38 : 1.0;
    const pitchMul = isKeyUp ? 1.24 : 1.0;
    const dur = isKeyUp ? Math.max(0.018, base.dur * 0.62) : base.dur;

    const osc = ctx.createOscillator();
    const bodyGain = ctx.createGain();
    const bodyLp = ctx.createBiquadFilter();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(base.fStart * pitchMul, now);
    osc.frequency.exponentialRampToValueAtTime(Math.max(40, base.fEnd * pitchMul), now + dur);
    bodyLp.type = "lowpass";
    bodyLp.frequency.setValueAtTime(1650, now);
    bodyGain.gain.setValueAtTime(0.0001, now);
    bodyGain.gain.linearRampToValueAtTime(base.bodyGain * scaleGain, now + 0.002);
    bodyGain.gain.exponentialRampToValueAtTime(0.0008, now + dur);
    osc.connect(bodyLp);
    bodyLp.connect(bodyGain);
    bodyGain.connect(masterBus);
    osc.start(now);
    osc.stop(now + dur + 0.005);

    if (!isKeyUp && base.harmonic > 0) {
      const hOsc = ctx.createOscillator();
      const hGain = ctx.createGain();
      hOsc.type = "sine";
      hOsc.frequency.setValueAtTime(base.harmonic, now);
      hOsc.frequency.exponentialRampToValueAtTime(base.harmonic * 0.55, now + dur * 0.75);
      hGain.gain.setValueAtTime(0.0001, now);
      hGain.gain.linearRampToValueAtTime(base.bodyGain * 0.28, now + 0.0018);
      hGain.gain.exponentialRampToValueAtTime(0.0008, now + dur * 0.75);
      hOsc.connect(hGain);
      hGain.connect(masterBus);
      hOsc.start(now);
      hOsc.stop(now + dur * 0.75);
    }

    if (noiseBuffer) {
      const noise = ctx.createBufferSource();
      noise.buffer = noiseBuffer;
      const bp = ctx.createBiquadFilter();
      bp.type = "bandpass";
      bp.frequency.setValueAtTime(base.clickFreq * (isKeyUp ? 1.15 : 1.0), now);
      bp.Q.setValueAtTime(base.clickQ, now);
      const lp = ctx.createBiquadFilter();
      lp.type = "lowpass";
      lp.frequency.setValueAtTime(2350, now);
      const nGain = ctx.createGain();
      const clickDur = isKeyUp ? 0.011 : 0.016;
      nGain.gain.setValueAtTime(0.0001, now);
      nGain.gain.linearRampToValueAtTime(base.clickGain * scaleGain, now + 0.0012);
      nGain.gain.exponentialRampToValueAtTime(0.0008, now + clickDur);
      noise.connect(bp);
      bp.connect(lp);
      lp.connect(nGain);
      nGain.connect(masterBus);
      noise.start(now);
      noise.stop(now + clickDur + 0.004);
    }
  }

  function playRenderCompleteChime() {
    const ctx = ensureAudioBus();
    if (!ctx || !masterBus) return;
    const now = ctx.currentTime;
    const notes = [
      { freq: 523.25, delay: 0.0, dur: 0.34, gain: 0.13 },
      { freq: 659.25, delay: 0.065, dur: 0.36, gain: 0.13 },
      { freq: 783.99, delay: 0.13, dur: 0.4, gain: 0.14 },
      { freq: 1046.5, delay: 0.2, dur: 0.52, gain: 0.15 },
    ];
    const warmFilter = ctx.createBiquadFilter();
    warmFilter.type = "lowpass";
    warmFilter.frequency.setValueAtTime(2400, now);
    warmFilter.connect(masterBus);

    notes.forEach((n) => {
      const t0 = now + n.delay;
      const osc = ctx.createOscillator();
      const subOsc = ctx.createOscillator();
      const env = ctx.createGain();
      const subMix = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(n.freq, t0);
      subOsc.type = "triangle";
      subOsc.frequency.setValueAtTime(n.freq * 0.5, t0);
      subMix.gain.value = 0.22;
      env.gain.setValueAtTime(0.0001, t0);
      env.gain.linearRampToValueAtTime(n.gain, t0 + 0.012);
      env.gain.exponentialRampToValueAtTime(0.0008, t0 + n.dur);
      osc.connect(env);
      subOsc.connect(subMix);
      subMix.connect(env);
      env.connect(warmFilter);
      osc.start(t0);
      subOsc.start(t0);
      osc.stop(t0 + n.dur + 0.02);
      subOsc.stop(t0 + n.dur + 0.02);
    });
  }

  function resolveSwitchProfile(target) {
    if (!target) return null;
    if (target.id === "btn-sfx-toggle") return null;
    if (target.id === "btn-theme-toggle") {
      return target.getAttribute("aria-pressed") === "true" ? "rocker_off" : "rocker_on";
    }
    if (target.id === "btn-snap-toggle") {
      return state.snapEnabled ? "rocker_off" : "rocker_on";
    }
    if (target.id === "btn-analyze" || target.id === "browseBtn") return "spacebar_thock";
    if (target.id === "btn-play-preview") return "spacebar_mini";
    if (target.id === "btn-undo") return "undo_key";
    if (target.id === "btn-redo") return "redo_key";
    if (target.classList.contains("toon-btn--sky")) return "creamy_sky";
    if (target.classList.contains("toon-btn--mint")) return "sage_tactile";
    if (target.classList.contains("toon-btn--coral")) return "muted_coral";
    if (target.classList.contains("toon-btn")) return "utility_key";
    if (target.classList.contains("preset-btn")) {
      const p = target.dataset.presetId || "";
      if (p === "podcast") return "preset_pod";
      if (p === "shorts") return "preset_shorts";
      if (p === "lecture") return "preset_lec";
      return "preset_yt";
    }
    if (target.classList.contains("seg-option")) {
      return target.getAttribute("data-mode-val") === "fast_forward" ? "rocker_on" : "rocker_off";
    }
    if (target.classList.contains("toon-switch") || target.hasAttribute("data-toggle-row")) {
      const sw = target.classList.contains("toon-switch") ? target : target.querySelector(".toon-switch");
      const currentlyOn = sw && sw.getAttribute("aria-checked") === "true";
      return currentlyOn ? "rocker_off" : "rocker_on";
    }
    if (target.classList.contains("wave-seg") || target.classList.contains("seg-chip")) {
      return target.classList.contains("keep") ? "chip_cut" : "chip_keep";
    }
    return "utility_key";
  }

  // =========================================================================
  // 1. Comic Click Burst + Sparks + Confetti + Spring Rebound Physics
  // =========================================================================
  const reducedMotionQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  function prefersReducedMotion() {
    return Boolean(reducedMotionQuery && reducedMotionQuery.matches);
  }

  function spawnComicBurst(x, y) {
    if ((!x && !y) || prefersReducedMotion()) return;
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("viewBox", "0 0 48 48");
    svg.classList.add("comic-burst");
    svg.style.left = `${x}px`;
    svg.style.top = `${y}px`;
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const strokeColor = isDark ? "#E0B453" : "#1F2328";
    [0, 45, 90, 135, 180, 225, 270, 315].forEach((deg, idx) => {
      const rad = (deg * Math.PI) / 180;
      const rIn = idx % 2 === 0 ? 11 : 13;
      const rOut = idx % 2 === 0 ? 21 : 18;
      const line = document.createElementNS(svgNS, "line");
      line.setAttribute("x1", (24 + Math.cos(rad) * rIn).toFixed(1));
      line.setAttribute("y1", (24 + Math.sin(rad) * rIn).toFixed(1));
      line.setAttribute("x2", (24 + Math.cos(rad) * rOut).toFixed(1));
      line.setAttribute("y2", (24 + Math.sin(rad) * rOut).toFixed(1));
      line.setAttribute("stroke", strokeColor);
      line.setAttribute("stroke-width", idx % 2 === 0 ? "2.8" : "2.1");
      line.setAttribute("stroke-linecap", "round");
      svg.appendChild(line);
    });
    document.body.appendChild(svg);
    setTimeout(() => svg.remove(), 300);

    const sparkColors = isDark
      ? ["#E0B453", "#5EB69A", "#61A3CC"]
      : ["#DFB045", "#58B395", "#5B9EC9"];
    for (let i = 0; i < 3; i++) {
      const ang = (Math.random() * Math.PI * 2);
      const dist = 16 + Math.random() * 14;
      const spark = document.createElement("span");
      spark.className = "comic-spark";
      spark.style.left = `${x - 4}px`;
      spark.style.top = `${y - 4}px`;
      spark.style.background = sparkColors[i % sparkColors.length];
      spark.style.setProperty("--dx", `${(Math.cos(ang) * dist).toFixed(1)}px`);
      spark.style.setProperty("--dy", `${(Math.sin(ang) * dist).toFixed(1)}px`);
      document.body.appendChild(spark);
      setTimeout(() => spark.remove(), 360);
    }
  }

  function spawnRenderConfetti(anchorEl) {
    if (!anchorEl || prefersReducedMotion()) return;
    const rect = anchorEl.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const isDark = document.documentElement.getAttribute("data-theme") === "dark";
    const colors = isDark
      ? ["#D6A63E", "#4CA68A", "#4E93BE", "#D16B76"]
      : ["#DFB045", "#58B395", "#5B9EC9", "#DC7680"];
    for (let i = 0; i < 16; i++) {
      const p = document.createElement("span");
      p.className = "confetti-pixel";
      const ang = -Math.PI + (i / 15) * Math.PI + (Math.random() - 0.5) * 0.25;
      const dist = 48 + Math.random() * 68;
      p.style.left = `${cx + (Math.random() - 0.5) * 80}px`;
      p.style.top = `${cy}px`;
      p.style.background = colors[i % colors.length];
      p.style.setProperty("--cx", `${(Math.cos(ang) * dist).toFixed(1)}px`);
      p.style.setProperty("--cy", `${(Math.sin(ang) * dist - 20).toFixed(1)}px`);
      p.style.setProperty("--cr", `${Math.round((Math.random() - 0.5) * 280)}deg`);
      document.body.appendChild(p);
      setTimeout(() => p.remove(), 720);
    }
  }

  const INTERACTIVE_SFX_SEL = ".toon-btn, .preset-btn, .seg-option, .toon-switch, [data-toggle-row], .wave-seg, .seg-chip";
  let activePressedProfile = null;
  let pressedBtnEl = null;
  let pressedBtnTimer = null;

  document.addEventListener("pointerdown", (e) => {
    if (e.button !== undefined && e.button !== 0) return;
    const target = e.target.closest(INTERACTIVE_SFX_SEL);
    if (target && !target.disabled) {
      const prof = resolveSwitchProfile(target);
      if (prof) {
        activePressedProfile = prof;
        playKeySwitch(prof, false);
      }
    }
    const toon = e.target.closest(".toon-btn");
    if (toon && !toon.disabled) {
      if (pressedBtnEl && pressedBtnEl !== toon) {
        pressedBtnEl.classList.remove("is-pressed");
      }
      clearTimeout(pressedBtnTimer);
      toon.classList.remove("is-rebounding");
      toon.classList.add("is-pressed");
      pressedBtnEl = toon;
    }
  });

  function releasePointerAll() {
    if (activePressedProfile) {
      const prof = activePressedProfile;
      activePressedProfile = null;
      playKeySwitch(prof, true);
    }
    if (pressedBtnEl) {
      const btn = pressedBtnEl;
      pressedBtnEl = null;
      clearTimeout(pressedBtnTimer);
      pressedBtnTimer = setTimeout(() => {
        btn.classList.remove("is-pressed");
        btn.classList.remove("is-rebounding");
        void btn.offsetWidth;
        btn.classList.add("is-rebounding");
      }, 45);
    }
  }

  document.addEventListener("pointerup", releasePointerAll);
  document.addEventListener("pointercancel", () => {
    activePressedProfile = null;
    if (pressedBtnEl) {
      pressedBtnEl.classList.remove("is-pressed");
      pressedBtnEl = null;
    }
  });

  document.addEventListener("click", (e) => {
    const btn = e.target.closest(".toon-btn, .preset-btn, .seg-chip, .toon-switch, .seg-option");
    if (!btn || btn.disabled) return;
    if (e.detail === 0) {
      const prof = resolveSwitchProfile(btn);
      if (prof) {
        playKeySwitch(prof, false);
        setTimeout(() => playKeySwitch(prof, true), 55);
      }
      if (btn.classList.contains("toon-btn")) {
        btn.classList.remove("is-rebounding");
        void btn.offsetWidth;
        btn.classList.add("is-rebounding");
      }
    }
    let bx = e.clientX;
    let by = e.clientY;
    if (!bx && !by) {
      const rect = btn.getBoundingClientRect();
      bx = rect.left + rect.width / 2;
      by = rect.top + rect.height / 2;
    }
    spawnComicBurst(bx, by);
  });

  if (el.btnSfxToggle) {
    el.btnSfxToggle.addEventListener("click", () => {
      sfxEnabled = !sfxEnabled;
      syncSfxToggleUI();
      try {
        localStorage.setItem("snipcut_ui_sfx", sfxEnabled ? "on" : "off");
      } catch (_err) {
        // Ignore storage errors
      }
      if (sfxEnabled) {
        playKeySwitch("sage_tactile", false);
        setTimeout(() => playKeySwitch("sage_tactile", true), 60);
      }
    });
  }

  // =========================================================================
  // 2. Eye-Comfy Warm Oatmeal Light / Deep Slate Dark Theme Toggle
  // =========================================================================
  function applyTheme(mode) {
    const isDark = mode === "dark";
    if (isDark) {
      document.documentElement.setAttribute("data-theme", "dark");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    el.btnThemeToggle.setAttribute("aria-pressed", String(isDark));
    el.themeToggleLabel.textContent = isDark ? "Light Mode" : "Dark Mode";
  }

  (function initTheme() {
    let saved = null;
    try {
      saved = localStorage.getItem("snipcut_ui_theme");
    } catch (_err) {
      saved = null;
    }
    if (saved === "dark" || saved === "light") {
      applyTheme(saved);
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      applyTheme("dark");
    } else {
      applyTheme("light");
    }
  })();

  // =========================================================================
  // 2b. Offline EN / TH Localization Dictionary (Zero External CDNs)
  // =========================================================================
  const I18N = {
    en: {
      brand_sub: "100% Local-First NLE, Smart Cutter & Caption Studio",
      drop_title: "Drop one or more videos or audio recordings",
      btn_choose_files: "Choose Local File(s)",
      btn_try_demo: "Try Instant Demo Clip",
      panel_preview: "1. Preview & Export Desk",
      panel_presets: "2. Creator Presets & Polish",
      panel_timeline: "3. NLE Sound Timeline & Studio Inspector",
      btn_keep_all: "Keep All",
      btn_reset_auto: "Reset to Auto",
    },
    th: {
      brand_sub: "สตูดิโอตัดต่อ ตัดเสียงเงียบ และซับไตเติลบนเครื่อง 100%",
      drop_title: "ลากวางไฟล์วิดีโอหรือเสียงหนึ่งไฟล์ขึ้นไป",
      btn_choose_files: "เลือกไฟล์ในเครื่อง",
      btn_try_demo: "ลองคลิปตัวอย่างทันที",
      panel_preview: "1. จอพรีวิวและส่งออกไฟล์",
      panel_presets: "2. พรีเซ็ตและปรับแต่งเสียง",
      panel_timeline: "3. ไทม์ไลน์เสียงและตัวจัดการคลิป",
      btn_keep_all: "เก็บทั้งหมด",
      btn_reset_auto: "รีเซ็ตอัตโนมัติ",
    },
  };
  let uiLang = "en";

  function applyLang(lang) {
    uiLang = lang === "th" ? "th" : "en";
    const dict = I18N[uiLang] || I18N.en;
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      const key = node.getAttribute("data-i18n");
      if (key && dict[key]) node.textContent = dict[key];
    });
    document.documentElement.setAttribute("lang", uiLang);
    if (el.btnLangToggle) el.btnLangToggle.setAttribute("aria-pressed", String(uiLang === "th"));
    if (el.langToggleLabel) el.langToggleLabel.textContent = uiLang === "th" ? "TH / EN" : "EN / TH";
  }

  (function initLang() {
    let saved = null;
    try {
      saved = localStorage.getItem("snipcut_ui_lang");
    } catch (_err) {
      saved = null;
    }
    applyLang(saved === "th" ? "th" : "en");
  })();

  if (el.btnLangToggle) {
    el.btnLangToggle.addEventListener("click", () => {
      const next = uiLang === "th" ? "en" : "th";
      applyLang(next);
      try {
        localStorage.setItem("snipcut_ui_lang", next);
      } catch (_err) {
        // Ignore storage errors
      }
    });
  }

  el.btnThemeToggle.addEventListener("click", () => {
    const nextMode = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(nextMode);
    try {
      localStorage.setItem("snipcut_ui_theme", nextMode);
    } catch (_err) {
      // Ignore storage errors
    }
  });

  // =========================================================================
  // 3. Animated Moving Pixel Background Canvas
  // =========================================================================
  (function initPixelBackground() {
    const canvas = document.getElementById("pixel-bg-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const SPRITES = [
      [[0, -1], [-1, 0], [0, 0], [1, 0], [0, 1]],
      [[1, 0], [2, 0], [0, 1], [1, 1], [2, 1], [3, 1], [0, 2], [1, 2], [2, 2], [3, 2]],
      [[0, 1], [0, 2], [2, 0], [2, 1], [2, 2], [2, 3], [4, 1], [4, 2]],
      [[0, 0], [1, 0], [0, 1]],
      [[0, 0], [1, 0], [0, 1], [1, 1]],
      [[0, 0]],
    ];
    const LIGHT_PALETTE = ["#BFB29B", "#CFA23E", "#57AC90", "#5897BF", "#CE747E"];
    const DARK_PALETTE = ["#2F384A", "#D6A63E", "#4CA68A", "#4E93BE", "#D16B76"];

    let vw = window.innerWidth;
    let vh = window.innerHeight;
    let dpr = 1;
    let particles = [];

    function createParticles() {
      const count = Math.max(24, Math.min(48, Math.floor((vw * vh) / 26000)));
      particles = [];
      for (let i = 0; i < count; i++) {
        const spriteIdx = i % SPRITES.length;
        const px = spriteIdx === 1 ? 6 : spriteIdx === 5 ? 5 : 6;
        const dir = i % 2 === 0 ? 1 : -1;
        particles.push({
          x: Math.random() * vw,
          y: Math.random() * vh,
          vx: dir * (10 + Math.random() * 18),
          vy: (Math.random() - 0.5) * 10,
          swayAmp: 8 + Math.random() * 16,
          swayFreq: 0.4 + Math.random() * 0.8,
          phase: Math.random() * Math.PI * 2,
          sprite: SPRITES[spriteIdx],
          px,
          colorIdx: i % 5,
          baseAlpha: spriteIdx === 1 ? 0.22 : 0.24 + (i % 4) * 0.05,
        });
      }
    }

    function resizeCanvas() {
      vw = window.innerWidth;
      vh = window.innerHeight;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(vw * dpr);
      canvas.height = Math.floor(vh * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.imageSmoothingEnabled = false;
      if (!particles.length) createParticles();
    }

    resizeCanvas();
    window.addEventListener("resize", () => {
      resizeCanvas();
      createParticles();
    });

    const reducedMotionQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
    let lastTime = performance.now();

    function drawFrame(now) {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;
      const t = now * 0.001;
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      const palette = isDark ? DARK_PALETTE : LIGHT_PALETTE;
      const shadowFill = isDark ? "rgba(8, 10, 14, 0.45)" : "rgba(31, 35, 40, 0.14)";
      const reduceMotion = reducedMotionQuery && reducedMotionQuery.matches;

      ctx.clearRect(0, 0, vw, vh);
      const margin = 48;
      for (let i = 0; i < particles.length; i++) {
        const p = particles[i];
        if (!reduceMotion) {
          p.x += p.vx * dt;
          p.y += p.vy * dt;
          if (p.x > vw + margin) p.x = -margin;
          if (p.x < -margin) p.x = vw + margin;
          if (p.y > vh + margin) p.y = -margin;
          if (p.y < -margin) p.y = vh + margin;
        }
        const swayY = reduceMotion ? 0 : Math.sin(t * p.swayFreq + p.phase) * p.swayAmp;
        const pulse = reduceMotion ? 1 : 0.85 + 0.15 * Math.sin(t * 1.3 + p.phase);
        const baseX = Math.round(p.x / 2) * 2;
        const baseY = Math.round((p.y + swayY) / 2) * 2;
        const size = p.px;

        ctx.globalAlpha = p.baseAlpha * pulse;
        ctx.fillStyle = shadowFill;
        for (let b = 0; b < p.sprite.length; b++) {
          const cell = p.sprite[b];
          ctx.fillRect(baseX + cell[0] * size + 2, baseY + cell[1] * size + 2, size - 1, size - 1);
        }
        ctx.fillStyle = palette[p.colorIdx];
        for (let b = 0; b < p.sprite.length; b++) {
          const cell = p.sprite[b];
          ctx.fillRect(baseX + cell[0] * size, baseY + cell[1] * size, size - 1, size - 1);
        }
      }
      ctx.globalAlpha = 1;
      if (!reduceMotion) {
        requestAnimationFrame(drawFrame);
      }
    }
    requestAnimationFrame(drawFrame);
  })();

  // =========================================================================
  // 4. Studio Helpers, Health, Presets & Options
  // =========================================================================
  function fmtTime(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const whole = Math.floor(s + 1e-6);
    let tenths = Math.round((s - whole) * 10);
    let adjWhole = whole;
    if (tenths >= 10) {
      adjWhole += 1;
      tenths = 0;
    }
    const mm = String(Math.floor(adjWhole / 60)).padStart(2, "0");
    const ss = String(adjWhole % 60).padStart(2, "0");
    return `${mm}:${ss}.${tenths}`;
  }

  function activePlayer() {
    if (state.media && !state.media.has_video) {
      return el.audioPreview;
    }
    return el.videoPreview;
  }

  async function checkHealth() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      if (data.ok) {
        el.ffmpegBadge.textContent = "FFmpeg Ready";
        el.ffmpegBadge.className = "tag-pill mint";
      } else {
        el.ffmpegBadge.textContent = "FFmpeg Missing";
        el.ffmpegBadge.className = "tag-pill coral";
      }
      if (data.whisper && data.whisper.available) {
        state.whisperAvailable = true;
        el.whisperBadge.textContent = data.whisper.cli_path ? "Whisper CLI Ready" : "FFmpeg Whisper Ready";
        el.whisperBadge.className = "tag-pill mint";
        el.whisperBadge.classList.remove("hidden");
      }
    } catch (_err) {
      el.ffmpegBadge.textContent = "Server Offline";
      el.ffmpegBadge.className = "tag-pill coral";
    }
  }

  async function loadPresets() {
    try {
      const res = await fetch("/api/presets");
      const data = await res.json();
      if (res.ok && data.ok && Array.isArray(data.presets) && data.presets.length > 0) {
        state.presets = data.presets;
      }
    } catch (_err) {
      // Fallback presets stay active
    }
    renderPresets();
  }

  function renderPresets() {
    el.presetGrid.innerHTML = "";
    state.presets.forEach((preset) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "preset-btn";
      btn.setAttribute("role", "radio");
      btn.setAttribute("aria-checked", String(state.activePresetId === preset.id));
      btn.dataset.presetId = preset.id;

      const nameSpan = document.createElement("span");
      nameSpan.className = "preset-name";
      nameSpan.textContent = preset.label;
      const dot = document.createElement("span");
      dot.className = "preset-dot";
      nameSpan.appendChild(dot);

      const meta = document.createElement("span");
      meta.className = "preset-meta";
      meta.textContent = preset.summary;

      btn.appendChild(nameSpan);
      btn.appendChild(meta);
      btn.addEventListener("click", () => applyPreset(preset));
      el.presetGrid.appendChild(btn);
    });

    const active = state.presets.find((p) => p.id === state.activePresetId);
    el.activePresetLabel.textContent = active ? active.label : "Custom";
  }

  function syncSwitchState(btnEl, value) {
    if (!btnEl) return;
    btnEl.setAttribute("aria-checked", String(Boolean(value)));
  }

  function syncPacingUI() {
    el.pacingSwitch.setAttribute("data-mode", state.cutMode);
    el.pacingSwitch.querySelectorAll(".seg-option").forEach((opt) => {
      opt.setAttribute("aria-pressed", String(opt.getAttribute("data-mode-val") === state.cutMode));
    });
    if (el.pacingHelp) {
      el.pacingHelp.textContent =
        state.cutMode === "fast_forward"
          ? "Keeps pauses in the video but plays them 4x faster (great for tutorials & screen recordings)."
          : "Deletes silent gaps completely for snappy jump cuts (great for talking heads & podcasts).";
    }
  }

  function applyPreset(preset) {
    state.activePresetId = preset.id;
    el.noiseSlider.value = String(preset.noise_db);
    el.minSilenceSlider.value = String(preset.min_silence);
    el.padSlider.value = String(preset.pad_sec);

    if (!el.aspectSelect.disabled) {
      el.aspectSelect.value = preset.aspect_ratio;
    }
    state.loudnorm = Boolean(preset.loudness_norm);
    state.voicePolish = Boolean(preset.voice_polish);
    state.cutMode = preset.cut_mode || "remove";

    syncSwitchState(el.swLoudnorm, state.loudnorm);
    syncSwitchState(el.swVoicePolish, state.voicePolish);
    syncPacingUI();
    updateSliderLabels();
    refreshAllToonSelects();
    renderPresets();
    el.segmentNote.textContent = "";
    scheduleAnalyze();
  }

  function updateRangeFill(sliderEl) {
    if (!sliderEl) return;
    const min = Number(sliderEl.min) || 0;
    const max = Number(sliderEl.max) || 100;
    const val = Number(sliderEl.value) || 0;
    const pct = max > min ? ((val - min) / (max - min)) * 100 : 0;
    sliderEl.style.setProperty("--range-pct", `${Math.max(0, Math.min(100, pct)).toFixed(1)}%`);
  }

  function popBadge(badgeEl) {
    if (!badgeEl) return;
    badgeEl.classList.remove("is-popping");
    void badgeEl.offsetWidth;
    badgeEl.classList.add("is-popping");
    clearTimeout(badgeEl._popTimer);
    badgeEl._popTimer = setTimeout(() => badgeEl.classList.remove("is-popping"), 180);
  }

  function updateSliderLabels(activeBadge) {
    const db = Number(el.noiseSlider.value);
    const minSil = Number(el.minSilenceSlider.value);
    const pad = Number(el.padSlider.value);
    el.noiseValue.textContent = `${db} dB`;
    el.minSilenceValue.textContent = `${minSil.toFixed(2)} s`;
    el.padValue.textContent = `${pad.toFixed(2)} s`;

    updateRangeFill(el.noiseSlider);
    updateRangeFill(el.minSilenceSlider);
    updateRangeFill(el.padSlider);
    if (activeBadge) popBadge(activeBadge);

    // Sync dashed THR guide vertical position cleanly within [28%..82%]
    const clampedDb = Math.max(-50, Math.min(-15, db));
    const norm = (clampedDb - (-15)) / (-50 - (-15)); // 0 at -15dB, 1 at -50dB
    const topPct = 30 + norm * 52;
    el.thresholdGuide.style.top = `${topPct.toFixed(1)}%`;
    el.thresholdBadge.textContent = `THR ${db}dB`;
    el.statThreshSub.textContent = `Threshold: ${db}dB | ${minSil.toFixed(2)}s`;
  }

  function updateExportOptionAvailability() {
    const fmt = el.formatSelect.value;
    const hasVideo = Boolean(state.media && state.media.has_video);
    const hasAudio = Boolean(state.media && state.media.has_audio);
    const isMediaRender = fmt === "mp4" || fmt === "mp3" || fmt === "wav";
    const isVideoRender = fmt === "mp4" && hasVideo;

    el.aspectSelect.disabled = !isVideoRender;
    el.audioTrackSelect.disabled = !hasAudio || !isMediaRender;
    el.swLoudnorm.disabled = !isMediaRender;
    el.swLoudnorm.closest(".toggle-row").classList.toggle("is-disabled", !isMediaRender);
    el.swVoicePolish.disabled = !isMediaRender;
    el.swVoicePolish.closest(".toggle-row").classList.toggle("is-disabled", !isMediaRender);

    const canBurn = isVideoRender && state.hasSubtitles;
    el.swBurnSub.disabled = !canBurn;
    el.burnSubRow.classList.toggle("is-disabled", !canBurn);
    if (!canBurn) {
      state.burnSubtitles = false;
      syncSwitchState(el.swBurnSub, false);
    }
    refreshAllToonSelects();
  }

  // =========================================================================
  // 4b. Custom Chunky Cartoon Dropdowns (.toon-select)
  // =========================================================================
  const toonSelectRegistry = [];

  function resolveOptionBadge(selectEl, val) {
    if (selectEl.id === "formatSelect") {
      if (val === "mp4") return { text: "MP4", tone: "is-yellow" };
      if (val === "mp3" || val === "wav") return { text: val.toUpperCase(), tone: "is-mint" };
      if (val === "fcpxml" || val === "edl") return { text: val === "fcpxml" ? "XML" : "EDL", tone: "" };
      if (val === "srt") return { text: "SRT", tone: "is-mint" };
      if (val === "chapters") return { text: "YT", tone: "is-coral" };
      if (val === "manifest") return { text: "JSON", tone: "" };
    }
    if (selectEl.id === "aspectSelect") {
      if (val === "original") return { text: "ORIG", tone: "" };
      const ratio = val.split("-")[0];
      const tone = ratio === "16:9" ? "is-yellow" : ratio === "9:16" ? "is-coral" : "is-mint";
      return { text: ratio, tone };
    }
    if (selectEl.id === "audioTrackSelect") {
      if (val === "mix") return { text: "MIX", tone: "is-mint" };
      const idx = Number(val);
      return { text: Number.isFinite(idx) ? `TR ${idx + 1}` : "AUD", tone: "" };
    }
    return { text: "OPT", tone: "" };
  }

  function closeAllToonSelects(exceptSelect) {
    toonSelectRegistry.forEach((entry) => {
      if (entry.select !== exceptSelect) {
        entry.close();
      }
    });
  }

  function initToonSelect(selectEl) {
    if (!selectEl || selectEl.dataset.toonInit === "1") return;
    selectEl.dataset.toonInit = "1";
    selectEl.classList.add("sr-only-select");
    selectEl.tabIndex = -1;

    const wrap = document.createElement("div");
    wrap.className = "toon-select";

    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "toon-select-trigger";
    trigger.setAttribute("aria-haspopup", "listbox");
    trigger.setAttribute("aria-expanded", "false");

    const triggerMain = document.createElement("span");
    triggerMain.className = "toon-select-main";
    const triggerBadge = document.createElement("span");
    triggerBadge.className = "toon-select-badge";
    const triggerLabel = document.createElement("span");
    triggerLabel.className = "toon-select-label";
    triggerMain.appendChild(triggerBadge);
    triggerMain.appendChild(triggerLabel);

    const chevron = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    chevron.setAttribute("viewBox", "0 0 24 24");
    chevron.setAttribute("fill", "none");
    chevron.setAttribute("stroke", "currentColor");
    chevron.setAttribute("stroke-width", "2.75");
    chevron.setAttribute("stroke-linecap", "round");
    chevron.setAttribute("stroke-linejoin", "round");
    chevron.setAttribute("aria-hidden", "true");
    chevron.classList.add("toon-select-chevron");
    const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    poly.setAttribute("points", "6 9 12 15 18 9");
    chevron.appendChild(poly);

    trigger.appendChild(triggerMain);
    trigger.appendChild(chevron);

    const menu = document.createElement("div");
    menu.className = "toon-select-menu";
    menu.setAttribute("role", "listbox");

    wrap.appendChild(trigger);
    wrap.appendChild(menu);
    selectEl.insertAdjacentElement("afterend", wrap);

    let focusIdx = -1;

    function syncFromSelect() {
      const options = Array.from(selectEl.options);
      const selected = options[selectEl.selectedIndex] || options[0];
      trigger.disabled = Boolean(selectEl.disabled);
      if (selected) {
        const badge = resolveOptionBadge(selectEl, selected.value);
        triggerBadge.textContent = badge.text;
        triggerBadge.className = `toon-select-badge ${badge.tone}`.trim();
        triggerLabel.textContent = selected.textContent;
      }

      menu.innerHTML = "";
      options.forEach((opt, idx) => {
        const optBtn = document.createElement("button");
        optBtn.type = "button";
        optBtn.className = "toon-select-option";
        optBtn.setAttribute("role", "option");
        const isSel = opt.value === selectEl.value;
        optBtn.setAttribute("aria-selected", String(isSel));
        optBtn.dataset.value = opt.value;

        const left = document.createElement("span");
        left.className = "toon-select-opt-left";
        const bInfo = resolveOptionBadge(selectEl, opt.value);
        const optBadge = document.createElement("span");
        optBadge.className = `toon-select-badge ${bInfo.tone}`.trim();
        optBadge.textContent = bInfo.text;
        const optText = document.createElement("span");
        optText.className = "toon-select-opt-text";
        optText.textContent = opt.textContent;
        left.appendChild(optBadge);
        left.appendChild(optText);

        const chk = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        chk.setAttribute("viewBox", "0 0 24 24");
        chk.setAttribute("fill", "none");
        chk.setAttribute("stroke", "currentColor");
        chk.setAttribute("stroke-width", "3");
        chk.setAttribute("stroke-linecap", "round");
        chk.setAttribute("stroke-linejoin", "round");
        chk.setAttribute("aria-hidden", "true");
        chk.classList.add("toon-select-check");
        const cPoly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
        cPoly.setAttribute("points", "20 6 9 17 4 12");
        chk.appendChild(cPoly);

        optBtn.appendChild(left);
        optBtn.appendChild(chk);

        optBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          selectOption(opt.value, e);
        });
        optBtn.addEventListener("pointerenter", () => {
          focusIdx = idx;
          updateOptionFocus();
        });
        menu.appendChild(optBtn);
      });
    }

    function updateOptionFocus() {
      const items = menu.querySelectorAll(".toon-select-option");
      items.forEach((item, idx) => {
        item.classList.toggle("is-focused", idx === focusIdx);
      });
    }

    function open() {
      if (trigger.disabled) return;
      closeAllToonSelects(selectEl);
      syncFromSelect();
      wrap.classList.add("is-open");
      const panel = wrap.closest(".panel-card");
      if (panel) panel.classList.add("has-open-menu");
      trigger.setAttribute("aria-expanded", "true");
      focusIdx = Math.max(0, selectEl.selectedIndex);
      updateOptionFocus();
      const activeEl = menu.querySelector('[aria-selected="true"]');
      if (activeEl && activeEl.scrollIntoView) {
        activeEl.scrollIntoView({ block: "nearest" });
      }
      playKeySwitch("menu_open", false);
    }

    function close() {
      if (!wrap.classList.contains("is-open")) return;
      wrap.classList.remove("is-open");
      const panel = wrap.closest(".panel-card");
      if (panel && !panel.querySelector(".toon-select.is-open")) {
        panel.classList.remove("has-open-menu");
      }
      trigger.setAttribute("aria-expanded", "false");
    }

    function selectOption(value, ev) {
      const changed = selectEl.value !== value;
      selectEl.value = value;
      close();
      syncFromSelect();
      playKeySwitch("menu_select", false);
      setTimeout(() => playKeySwitch("menu_select", true), 50);
      if (ev && ev.clientX) {
        spawnComicBurst(ev.clientX, ev.clientY);
      } else {
        const rect = trigger.getBoundingClientRect();
        spawnComicBurst(rect.left + rect.width / 2, rect.top + rect.height / 2);
      }
      if (changed) {
        selectEl.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }

    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      if (wrap.classList.contains("is-open")) {
        close();
      } else {
        open();
      }
    });

    trigger.addEventListener("keydown", (e) => {
      const items = Array.from(menu.querySelectorAll(".toon-select-option"));
      if (e.key === "ArrowDown") {
        e.preventDefault();
        if (!wrap.classList.contains("is-open")) open();
        else {
          focusIdx = Math.min(items.length - 1, focusIdx + 1);
          updateOptionFocus();
          if (items[focusIdx]) items[focusIdx].scrollIntoView({ block: "nearest" });
        }
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        if (!wrap.classList.contains("is-open")) open();
        else {
          focusIdx = Math.max(0, focusIdx - 1);
          updateOptionFocus();
          if (items[focusIdx]) items[focusIdx].scrollIntoView({ block: "nearest" });
        }
      } else if (e.key === "Enter" || e.key === " ") {
        if (wrap.classList.contains("is-open") && items[focusIdx]) {
          e.preventDefault();
          selectOption(items[focusIdx].dataset.value, null);
        }
      } else if (e.key === "Escape") {
        close();
      }
    });

    syncFromSelect();
    toonSelectRegistry.push({ select: selectEl, wrap, close, syncFromSelect });
  }

  function refreshAllToonSelects() {
    toonSelectRegistry.forEach((entry) => entry.syncFromSelect());
  }

  document.addEventListener("pointerdown", (e) => {
    if (!e.target.closest(".toon-select")) {
      closeAllToonSelects(null);
    }
  });

  function getTimelineSegments() {
    const a = state.analysis;
    if (!a) return [];
    if (Array.isArray(a.segments) && a.segments.length > 0) {
      return a.segments;
    }
    return [...(a.keep_segments || []), ...(a.cut_segments || [])].sort((x, y) => x.start - y.start);
  }

  // =========================================================================
  // 5. Professional NLE Sound Timeline & 3-Column Segment Inspector
  // =========================================================================
  function pushHistory() {
    const cur = getTimelineSegments();
    if (!cur.length) return;
    state.undoStack.push(cur.map((s) => Object.assign({}, s)));
    if (state.undoStack.length > 25) state.undoStack.shift();
    state.redoStack = [];
    syncHistoryBtns();
  }

  function syncHistoryBtns() {
    el.btnUndo.disabled = state.undoStack.length === 0;
    el.btnRedo.disabled = state.redoStack.length === 0;
  }

  function renderRuler(duration) {
    el.nleRuler.innerHTML = "";
    const dur = Math.max(0.1, Number(duration) || 0);
    const ticks = Math.max(7, Math.min(25, Math.round(7 * state.timelineZoom)));
    const showTenths = dur < 15.0 || state.timelineZoom >= 2;
    for (let i = 0; i < ticks; i++) {
      const span = document.createElement("span");
      span.className = "ruler-mark" + (i % 2 === 1 ? " hide-xs" : "");
      const tVal = (i / (ticks - 1)) * dur;
      span.textContent = showTenths ? fmtTime(tVal) : fmtTime(tVal).replace(/\.\d$/, "");
      el.nleRuler.appendChild(span);
    }
  }

  function setTimelineZoom(nextZoom) {
    const clamped = Math.max(1, Math.min(6, Math.round(nextZoom * 2) / 2));
    state.timelineZoom = clamped;
    if (el.zoomLabel) el.zoomLabel.textContent = `${clamped}x`;
    if (el.nleScrollTrack) {
      el.nleScrollTrack.style.width = `${Math.round(clamped * 100)}%`;
    }
    if (state.analysis) {
      renderRuler(state.analysis.duration);
      updatePlayheadUI();
    }
  }

  function splitSegmentAtPlayhead() {
    const p = activePlayer();
    const a = state.analysis;
    if (!p || !a || !state.jobId) return;
    const now = Math.max(0, Math.min(a.duration, p.currentTime || 0));
    const segs = getTimelineSegments().map((s) => Object.assign({}, s));
    const idx = segs.findIndex((s) => now > s.start + 0.12 && now < s.end - 0.12);
    if (idx === -1) {
      el.segmentNote.textContent = "Move the yellow playhead inside a clip (at least 0.12s from its edges) to split.";
      return;
    }
    const target = segs[idx];
    const leftSeg = Object.assign({}, target, {
      end: Number(now.toFixed(3)),
      duration: Number((now - target.start).toFixed(3)),
    });
    const rightSeg = Object.assign({}, target, {
      start: Number(now.toFixed(3)),
      duration: Number((target.end - now).toFixed(3)),
    });
    segs.splice(idx, 1, leftSeg, rightSeg);
    playKeySwitch("chip_cut", false);
    applySegmentsList(segs, idx, false);
    el.segmentNote.textContent = `Split clip #${idx + 1} at ${fmtTime(now)} (Ctrl+Z to undo).`;
  }

  // Live 16-segment Audio VU Meter + Live Styled Caption Overlay
  function initVuMeter() {
    if (!el.vuMeterBars) return;
    el.vuMeterBars.innerHTML = "";
    for (let i = 0; i < 16; i++) {
      const seg = document.createElement("span");
      const zone = i < 10 ? "zone-ok" : i < 13 ? "zone-warn" : "zone-hot";
      seg.className = `vu-seg ${zone}`;
      el.vuMeterBars.appendChild(seg);
    }
  }

  function updateVuMeter(nowSec, isPlaying) {
    if (!el.vuMeterBars || !el.vuDbReadout) return;
    const segEls = el.vuMeterBars.children;
    const a = state.analysis;
    const bars = state.waveform || [];
    if (!a || !bars.length || (!isPlaying && !state.isScrubbing)) {
      for (let i = 0; i < segEls.length; i++) segEls[i].classList.remove("is-lit");
      el.vuDbReadout.textContent = isPlaying ? "-60 dB" : "IDLE";
      return;
    }
    const idx = Math.max(0, Math.min(bars.length - 1, Math.floor((nowSec / Math.max(0.01, a.duration)) * bars.length)));
    const amp = Math.max(0, Math.min(1, Number(bars[idx]) || 0));
    const litCount = Math.round(amp * segEls.length);
    for (let i = 0; i < segEls.length; i++) {
      segEls[i].classList.toggle("is-lit", i < litCount);
    }
    const db = amp > 0.001 ? Math.max(-60, Math.round(20 * Math.log10(amp))) : -60;
    el.vuDbReadout.textContent = `${db} dB`;
  }

  function setCaptionStyle(styleKey) {
    const allowed = ["classic", "pop", "box", "karaoke", "lower_third"];
    const valid = allowed.includes(styleKey) ? styleKey : "classic";
    state.captionStyle = valid;
    if (el.liveCaptionOverlay) {
      allowed.forEach((k) => el.liveCaptionOverlay.classList.remove(`style-${k}`));
      el.liveCaptionOverlay.classList.add(`style-${valid}`);
    }
    if (el.captionStyleRow) {
      el.captionStyleRow.querySelectorAll(".style-pill").forEach((btn) => {
        const active = btn.getAttribute("data-cap-style") === valid;
        btn.classList.toggle("is-active", active);
        btn.setAttribute("aria-pressed", String(active));
      });
    }
  }

  function updateLiveCaptionOverlay(nowSec) {
    if (!el.liveCaptionOverlay) return;
    if (!state.media || !state.media.has_video || !state.subtitleCues.length) {
      el.liveCaptionOverlay.classList.add("hidden");
      el.liveCaptionOverlay.textContent = "";
      return;
    }
    const activeIdx = state.subtitleCues.findIndex((c) => nowSec >= c.start && nowSec <= c.end);
    if (activeIdx !== -1) {
      el.liveCaptionOverlay.textContent = state.subtitleCues[activeIdx].text;
      el.liveCaptionOverlay.classList.remove("hidden");
    } else {
      el.liveCaptionOverlay.classList.add("hidden");
      el.liveCaptionOverlay.textContent = "";
    }
    if (el.subEditorList) {
      const rows = el.subEditorList.querySelectorAll(".sub-cue-row");
      rows.forEach((row, idx) => row.classList.toggle("is-active-cue", idx === activeIdx));
    }
  }

  function switchInspectorTab(tabKey) {
    state.activeInspectorTab = tabKey === "subtitles" ? "subtitles" : "segments";
    const isSubs = state.activeInspectorTab === "subtitles";
    if (el.tabSegments) {
      el.tabSegments.classList.toggle("is-active", !isSubs);
      el.tabSegments.setAttribute("aria-selected", String(!isSubs));
    }
    if (el.tabSubtitles) {
      el.tabSubtitles.classList.toggle("is-active", isSubs);
      el.tabSubtitles.setAttribute("aria-selected", String(isSubs));
    }
    if (el.panelSegments) el.panelSegments.classList.toggle("hidden", isSubs);
    if (el.panelSubtitles) el.panelSubtitles.classList.toggle("hidden", !isSubs);
    if (el.inspectorHint) {
      el.inspectorHint.textContent = isSubs
        ? "Click timestamp to jump playhead | Edit text inline | Changes sync to live overlay & export"
        : "Exact Timecode (In - Out), Peak dB & Clickable Keep / Cut";
    }
  }

  function renderSubtitleEditor() {
    if (el.subtitleTabTitle) {
      el.subtitleTabTitle.textContent = `Subtitle Editor (${state.subtitleCues.length} Cues)`;
    }
    if (!el.subEditorList) return;
    el.subEditorList.innerHTML = "";
    if (!state.subtitleCues.length) {
      const empty = document.createElement("div");
      empty.className = "sub-empty-msg";
      empty.textContent = "No captions loaded yet. Click Attach File, Auto-Subtitle, or '+ Add Cue at Playhead' to write captions directly.";
      el.subEditorList.appendChild(empty);
      return;
    }
    state.subtitleCues.forEach((cue, idx) => {
      const row = document.createElement("div");
      row.className = "sub-cue-row";

      const timeBtn = document.createElement("button");
      timeBtn.type = "button";
      timeBtn.className = "sub-cue-time";
      timeBtn.textContent = `${fmtTime(cue.start)} -> ${fmtTime(cue.end)}`;
      timeBtn.title = "Jump playhead to this caption";
      timeBtn.addEventListener("click", () => {
        const p = activePlayer();
        if (p) {
          p.currentTime = cue.start;
          updatePlayheadUI();
        }
      });

      const input = document.createElement("input");
      input.type = "text";
      input.className = "sub-cue-input";
      input.value = cue.text;
      input.setAttribute("aria-label", `Subtitle line ${idx + 1}`);
      input.addEventListener("input", () => {
        state.subtitleCues[idx].text = input.value;
        const p = activePlayer();
        updateLiveCaptionOverlay(p ? p.currentTime || 0 : 0);
      });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          saveSubtitleCues();
        }
      });

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "sub-cue-del";
      delBtn.textContent = "x";
      delBtn.title = "Delete caption";
      delBtn.setAttribute("aria-label", `Delete subtitle line ${idx + 1}`);
      delBtn.addEventListener("click", () => {
        state.subtitleCues.splice(idx, 1);
        renderSubtitleEditor();
        saveSubtitleCues();
      });

      row.appendChild(timeBtn);
      row.appendChild(input);
      row.appendChild(delBtn);
      el.subEditorList.appendChild(row);
    });
  }

  function addCueAtPlayhead() {
    if (!state.analysis) return;
    const p = activePlayer();
    const now = p ? Math.max(0, p.currentTime || 0) : 0;
    const end = Math.min(state.analysis.duration, now + 2.0);
    state.subtitleCues.push({
      start: Number(now.toFixed(3)),
      end: Number(Math.max(now + 0.4, end).toFixed(3)),
      text: "New caption line",
    });
    state.subtitleCues.sort((a, b) => a.start - b.start);
    state.hasSubtitles = true;
    renderSubtitleEditor();
    saveSubtitleCues();
  }

  async function saveSubtitleCues() {
    if (!state.jobId) return;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/subtitles`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cues: state.subtitleCues }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Failed to save captions.");
      }
      state.subtitleCues = Array.isArray(data.cues) ? data.cues : [];
      state.hasSubtitles = state.subtitleCues.length > 0;
      state.subtitleFilename = data.filename || "edited_captions.srt";
      el.subFileStatus.textContent = state.hasSubtitles
        ? `${state.subtitleFilename} (${state.subtitleCues.length} cues saved)`
        : "No subtitle file attached";
      if (el.subEditorHint) {
        el.subEditorHint.textContent = `Saved ${state.subtitleCues.length} caption cues.`;
      }
      updateExportOptionAvailability();
      if (state.hasSubtitles && !el.swBurnSub.disabled && !state.burnSubtitles) {
        state.burnSubtitles = true;
        syncSwitchState(el.swBurnSub, true);
      }
      renderSubtitleEditor();
      const p = activePlayer();
      updateLiveCaptionOverlay(p ? p.currentTime || 0 : 0);
    } catch (err) {
      if (el.subEditorHint) el.subEditorHint.textContent = `Error: ${err.message}`;
    }
  }

  function renderStats(bump) {
    const a = state.analysis;
    if (!a) return;
    const segs = getTimelineSegments();
    const total = a.duration;
    let effective = 0;
    let cutCount = 0;
    segs.forEach((s) => {
      if (s.kind === "keep") {
        effective += s.duration;
      } else {
        cutCount += 1;
        if (state.cutMode === "fast_forward") {
          effective += s.duration * 0.25;
        }
      }
    });
    const saved = Math.max(0, total - effective);
    const savedPct = total > 0 ? Math.round((saved / total) * 100) : 0;
    const keptPct = Math.max(0, 100 - savedPct);

    el.statOrig.textContent = fmtTime(total);
    const sr = state.media && state.media.sample_rate ? `${Math.round(state.media.sample_rate / 1000)} kHz` : "Audio";
    el.statOrigSub.textContent = `${segs.length} spans | ${sr}`;

    el.statTight.textContent = fmtTime(effective);
    el.statModeSub.textContent = state.cutMode === "fast_forward" ? "Mode: Speed-Up 4x" : "Mode: Remove Silence";

    el.statSaved.textContent = `${saved.toFixed(1)}s (${savedPct}%)`;
    el.statKeptSub.textContent = `${keptPct}% runtime kept`;

    el.statCuts.textContent = `${cutCount} ${cutCount === 1 ? "cut" : "cuts"}`;
    el.tcTotal.textContent = fmtTime(total);

    if (bump) {
      el.statTight.classList.add("bump");
      setTimeout(() => el.statTight.classList.remove("bump"), 200);
    }
  }

  function sliceWaveformBarsForSegment(seg, totalDur) {
    const bars = state.waveform || [];
    if (!bars.length || totalDur <= 0) return [24, 38, 28, 32, 22];
    const i0 = Math.max(0, Math.min(bars.length - 1, Math.floor((seg.start / totalDur) * bars.length)));
    const i1 = Math.max(i0 + 1, Math.min(bars.length, Math.ceil((seg.end / totalDur) * bars.length)));
    const slice = bars.slice(i0, i1);
    const targetCount = Math.max(4, Math.min(20, Math.round((seg.duration / totalDur) * 54)));
    const out = [];
    for (let k = 0; k < targetCount; k++) {
      const idx = Math.min(slice.length - 1, Math.floor((k / targetCount) * slice.length));
      out.push(Math.round(Math.max(12, Math.min(96, (slice[idx] || 0.08) * 96))));
    }
    return out;
  }

  function renderTimeline(poppedIdx) {
    const a = state.analysis;
    if (!a) return;
    const segs = getTimelineSegments();

    // Preserve guide, snap line, and playhead inside waveformStage
    el.waveformStage.innerHTML = "";
    el.waveformStage.appendChild(el.thresholdGuide);
    if (el.snapGuide) el.waveformStage.appendChild(el.snapGuide);
    el.waveformStage.appendChild(el.playhead);
    el.chipsWrap.innerHTML = "";

    renderRuler(a.duration);
    el.inspectorTitle.textContent = `Segment Inspector (${segs.length} Spans)`;

    const cutBadgeLabel = state.cutMode === "fast_forward" ? "4X" : "CUT";

    segs.forEach((seg, idx) => {
      const segNum = idx + 1;
      const isKeep = seg.kind === "keep";
      const srcKind = seg.source_kind || seg.kind;
      const isSilenceRescued = isKeep && srcKind === "cut";
      const stateText = isKeep ? "KEEP" : cutBadgeLabel;
      const tcRange = `${fmtTime(seg.start)} - ${fmtTime(seg.end)}`;
      const kindLabel = srcKind === "cut" ? "Silence" : "Speech";
      const peakStr = typeof seg.peak_db === "number" ? `${seg.peak_db.toFixed(0)} dB` : "-30 dB";
      const displayTitle = `#${segNum} ${kindLabel}`;

      // 1. NLE Waveform Clip Block
      const segDiv = document.createElement("button");
      segDiv.type = "button";
      segDiv.className = `wave-seg ${isKeep ? "keep" : "cut"}${isSilenceRescued ? " is-silence-src" : ""}`;
      segDiv.style.flex = String(Math.max(0.08, seg.duration));
      segDiv.title = `${displayTitle} (${tcRange} | ${peakStr}) - Click to toggle Keep/Cut`;
      segDiv.setAttribute("aria-label", `${displayTitle} (${tcRange}): ${stateText}`);

      const headSpan = document.createElement("span");
      headSpan.className = "seg-clip-head";
      headSpan.innerHTML = `<span class="seg-clip-title">${displayTitle}</span><span class="seg-clip-pill">${stateText}</span>`;

      const barsLane = document.createElement("span");
      barsLane.className = "seg-bars-lane";
      sliceWaveformBarsForSegment(seg, a.duration).forEach((pct) => {
        const bar = document.createElement("span");
        bar.className = "wave-bar";
        bar.style.height = `${pct}%`;
        barsLane.appendChild(bar);
      });

      const footSpan = document.createElement("span");
      footSpan.className = "seg-clip-foot";
      footSpan.innerHTML = `<span class="seg-clip-tc">${seg.duration.toFixed(1)}s</span><span class="seg-clip-db">${peakStr}</span>`;

      segDiv.appendChild(headSpan);
      segDiv.appendChild(barsLane);
      segDiv.appendChild(footSpan);

      segDiv.addEventListener("pointerenter", () => {
        const p = activePlayer();
        if (p && p.paused) {
          el.tcCurrent.textContent = fmtTime(seg.start);
          el.tcActiveClip.textContent = displayTitle;
        }
      });
      segDiv.addEventListener("click", () => {
        if (performance.now() < suppressWaveClickUntil) return;
        const p = activePlayer();
        if (p) {
          p.currentTime = seg.start;
        }
        toggleSegmentByIndex(idx);
      });
      el.waveformStage.appendChild(segDiv);

      // 2. Structured 3-Column Segment Inspector Card
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = `seg-chip ${isKeep ? "keep" : "cut"}${poppedIdx === idx ? " pop" : ""}`;
      chip.innerHTML =
        `<span class="chip-top-row">` +
        `  <span class="chip-title-group">` +
        `    <span class="chip-state">${stateText}</span>` +
        `    <span class="chip-name">${displayTitle}</span>` +
        `  </span>` +
        `  <span class="chip-kind-tag">${kindLabel} | ${peakStr}</span>` +
        `</span>` +
        `<span class="chip-meta-row">` +
        `  <span>${tcRange}</span>` +
        `  <span>${seg.duration.toFixed(1)}s</span>` +
        `</span>`;

      chip.addEventListener("pointerenter", () => {
        const p = activePlayer();
        if (p && p.paused) {
          el.tcCurrent.textContent = fmtTime(seg.start);
          el.tcActiveClip.textContent = displayTitle;
        }
      });
      chip.addEventListener("click", () => toggleSegmentByIndex(idx));
      el.chipsWrap.appendChild(chip);
    });

    renderStats(poppedIdx !== null && poppedIdx !== undefined);
    updatePlayheadUI();
  }

  async function applySegmentsList(nextSegments, poppedIdx, skipHistory) {
    if (!state.jobId) return;
    if (!skipHistory) pushHistory();
    el.segmentNote.textContent = "";

    try {
      const res = await fetch(`/api/jobs/${state.jobId}/segments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ segments: nextSegments }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Failed to update segments.");
      }
      state.analysis = data.analysis;
      el.analyzeNote.textContent = `${data.analysis.keep_count} keep / ${data.analysis.cut_count} cut spans active.`;
      renderTimeline(poppedIdx);
    } catch (err) {
      if (!skipHistory && state.undoStack.length) {
        state.undoStack.pop();
        syncHistoryBtns();
      }
      el.segmentNote.textContent = err.message;
    }
  }

  function toggleSegmentByIndex(idx) {
    const segs = getTimelineSegments().map((s) => Object.assign({}, s));
    if (!segs[idx]) return;
    segs[idx].kind = segs[idx].kind === "keep" ? "cut" : "keep";
    applySegmentsList(segs, idx, false);
  }

  let suppressWaveClickUntil = 0;

  function segmentTimeToPx(sec) {
    const a = state.analysis;
    const dur = a ? Math.max(0.01, a.duration) : 1;
    const segs = getTimelineSegments();
    const domSegs = el.waveformStage.querySelectorAll(".wave-seg");
    if (segs.length && domSegs.length === segs.length) {
      for (let i = 0; i < segs.length; i++) {
        const s = segs[i];
        const d = domSegs[i];
        const left = d.offsetLeft;
        const right = left + d.offsetWidth;
        if (sec <= s.start && i === 0) return left;
        if (sec <= s.end || i === segs.length - 1) {
          const frac = Math.max(0, Math.min(1, (sec - s.start) / Math.max(1e-4, s.duration)));
          return left + frac * (right - left);
        }
        const nextD = domSegs[i + 1];
        if (nextD && sec < segs[i + 1].start) {
          return (right + nextD.offsetLeft) / 2;
        }
      }
    }
    const stageW = Math.max(20, el.waveformStage.clientWidth - 20);
    return 10 + (Math.max(0, Math.min(dur, sec)) / dur) * stageW;
  }

  function pxToSegmentTime(relX) {
    const a = state.analysis;
    if (!a || a.duration <= 0) return 0;
    const segs = getTimelineSegments();
    const domSegs = el.waveformStage.querySelectorAll(".wave-seg");
    if (segs.length && domSegs.length === segs.length) {
      if (relX <= domSegs[0].offsetLeft) return segs[0].start;
      for (let i = 0; i < domSegs.length; i++) {
        const d = domSegs[i];
        const s = segs[i];
        const left = d.offsetLeft;
        const right = left + d.offsetWidth;
        if (relX <= right) {
          const frac = Math.max(0, Math.min(1, (relX - left) / Math.max(1, d.offsetWidth)));
          return s.start + frac * s.duration;
        }
        const nextD = domSegs[i + 1];
        if (nextD && relX < nextD.offsetLeft) {
          return s.end;
        }
      }
      return a.duration;
    }
    const stageW = Math.max(20, el.waveformStage.clientWidth - 20);
    const ratio = Math.max(0, Math.min(1, (relX - 10) / stageW));
    return ratio * a.duration;
  }

  function applyMagneticSnap(rawSec, relX, shiftHeld) {
    const a = state.analysis;
    if (!a || a.duration <= 0 || !state.snapEnabled || shiftHeld) {
      return { sec: rawSec, snapped: false, snapPx: null };
    }
    const segs = getTimelineSegments();
    const domSegs = el.waveformStage.querySelectorAll(".wave-seg");
    const candidates = [{ sec: 0, px: segmentTimeToPx(0) }];
    segs.forEach((s, idx) => {
      const dom = domSegs[idx];
      if (dom) {
        candidates.push({ sec: s.start, px: dom.offsetLeft });
        candidates.push({ sec: s.end, px: dom.offsetLeft + dom.offsetWidth });
      } else {
        candidates.push({ sec: s.start, px: segmentTimeToPx(s.start) });
        candidates.push({ sec: s.end, px: segmentTimeToPx(s.end) });
      }
    });
    candidates.push({ sec: a.duration, px: segmentTimeToPx(a.duration) });

    const SNAP_PX = 10;
    let best = null;
    let bestDist = SNAP_PX + 0.01;
    candidates.forEach((c) => {
      const dist = Math.abs(relX - c.px);
      if (dist < bestDist) {
        bestDist = dist;
        best = c;
      }
    });
    if (best) {
      return { sec: best.sec, snapped: true, snapPx: best.px };
    }
    return { sec: rawSec, snapped: false, snapPx: null };
  }

  function updatePlayheadUI(scrubInfo) {
    const player = activePlayer();
    const a = state.analysis;
    if (!player || !a || a.duration <= 0) return;
    if (scrubInfo === undefined) {
      scrubInfo = state.isScrubbing ? state.activeScrubSnap : null;
    }
    const now = Math.max(0, Math.min(a.duration, player.currentTime || 0));
    el.tcCurrent.textContent = fmtTime(now);

    const playing = !player.paused && !player.ended;
    el.tcDot.classList.toggle("is-live", playing || state.isScrubbing);
    el.playhead.classList.toggle("is-playing", playing || now > 0);
    el.playLabel.textContent = playing ? "Pause Preview" : "Play Jump-Cut Preview";

    const px = scrubInfo && scrubInfo.snapped && scrubInfo.snapPx !== null
      ? scrubInfo.snapPx
      : segmentTimeToPx(now);
    el.playhead.style.left = `${px.toFixed(1)}px`;

    const isSnapped = Boolean(scrubInfo && scrubInfo.snapped);
    el.playhead.classList.toggle("is-snapped", state.isScrubbing && isSnapped);
    if (el.snapGuide) {
      el.snapGuide.classList.toggle("is-active", state.isScrubbing && isSnapped);
      if (isSnapped) {
        el.snapGuide.style.left = `${px.toFixed(1)}px`;
      }
    }

    if (el.playheadScrubPill) {
      el.playheadScrubPill.textContent = isSnapped ? `${fmtTime(now)} SNAP` : fmtTime(now);
      const stageW = Math.max(60, el.waveformStage.clientWidth);
      const ratio = px / stageW;
      el.playheadScrubPill.classList.toggle("align-left", ratio < 0.14);
      el.playheadScrubPill.classList.toggle("align-right", ratio > 0.86);
    }

    const segs = getTimelineSegments();
    const curSeg = segs.find((s) => now >= s.start && now <= s.end + 0.02);
    if (curSeg) {
      const idx = segs.indexOf(curSeg) + 1;
      const modeTag = curSeg.kind === "cut" && state.cutMode === "fast_forward" && state.livePreview ? " (4x)" : "";
      el.tcActiveClip.textContent = `#${idx} ${curSeg.source_kind === "cut" ? "Silence" : "Speech"}${modeTag}`;
    }
    updateVuMeter(now, playing);
    updateLiveCaptionOverlay(now);
  }

  function syncSnapToggleUI() {
    if (!el.btnSnapToggle || !el.snapToggleLabel) return;
    el.btnSnapToggle.setAttribute("aria-pressed", String(state.snapEnabled));
    el.snapToggleLabel.textContent = state.snapEnabled ? "Snap: On" : "Snap: Off";
  }

  (function initSnapPref() {
    try {
      if (localStorage.getItem("snipcut_ui_snap") === "off") {
        state.snapEnabled = false;
      }
    } catch (_err) {
      // Ignore storage restrictions
    }
    syncSnapToggleUI();
  })();

  function initTimelineScrubber() {
    let dragging = false;
    let pendingOnStage = false;
    let downX = 0;
    let lastSnapKey = null;
    let wasPlayingBeforeScrub = false;

    function seekFromClientX(clientX, shiftHeld) {
      const p = activePlayer();
      const a = state.analysis;
      if (!p || !a || a.duration <= 0) return;
      const rect = el.waveformStage.getBoundingClientRect();
      const relX = Math.max(10, Math.min(rect.width - 10, clientX - rect.left));
      const rawSec = pxToSegmentTime(relX);
      const res = applyMagneticSnap(rawSec, relX, shiftHeld);
      state.activeScrubSnap = res;
      p.currentTime = res.sec;

      if (res.snapped) {
        const key = res.sec.toFixed(3);
        if (key !== lastSnapKey) {
          lastSnapKey = key;
          playKeySwitch("snap_lock", false);
        }
      } else {
        lastSnapKey = null;
      }
      updatePlayheadUI(res);
    }

    function beginScrub(clientX, shiftHeld, pointerTarget, pointerId) {
      dragging = true;
      pendingOnStage = false;
      state.isScrubbing = true;
      el.playhead.classList.add("is-dragging");
      const p = activePlayer();
      wasPlayingBeforeScrub = Boolean(p && !p.paused);
      if (p && !p.paused) p.pause();
      if (pointerTarget && pointerTarget.setPointerCapture && pointerId !== undefined) {
        try {
          pointerTarget.setPointerCapture(pointerId);
        } catch (_err) {
          // Ignore if unsupported
        }
      }
      seekFromClientX(clientX, shiftHeld);
    }

    function endScrub() {
      if (!dragging && !pendingOnStage) return;
      if (dragging) {
        suppressWaveClickUntil = performance.now() + 260;
      }
      dragging = false;
      pendingOnStage = false;
      lastSnapKey = null;
      state.isScrubbing = false;
      state.activeScrubSnap = null;
      el.playhead.classList.remove("is-dragging", "is-snapped");
      if (el.snapGuide) el.snapGuide.classList.remove("is-active");
      const p = activePlayer();
      if (wasPlayingBeforeScrub && p) {
        wasPlayingBeforeScrub = false;
        p.play().catch(() => {});
      }
      updatePlayheadUI(null);
    }

    el.playhead.addEventListener("pointerdown", (e) => {
      if (e.button !== undefined && e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      beginScrub(e.clientX, e.shiftKey, el.playhead, e.pointerId);
    });

    el.nleRuler.addEventListener("pointerdown", (e) => {
      if (e.button !== undefined && e.button !== 0) return;
      e.preventDefault();
      beginScrub(e.clientX, e.shiftKey, el.nleRuler, e.pointerId);
    });

    el.waveformStage.addEventListener("pointerdown", (e) => {
      if (e.button !== undefined && e.button !== 0) return;
      if (e.target.closest("#playhead")) return;
      downX = e.clientX;
      pendingOnStage = true;
    });

    document.addEventListener("pointermove", (e) => {
      if (pendingOnStage && !dragging) {
        if (Math.abs(e.clientX - downX) > 5) {
          beginScrub(e.clientX, e.shiftKey, null, undefined);
        }
      }
      if (!dragging) return;
      seekFromClientX(e.clientX, e.shiftKey);
    });

    document.addEventListener("pointerup", endScrub);
    document.addEventListener("pointercancel", endScrub);

    el.playhead.addEventListener("keydown", (e) => {
      const p = activePlayer();
      const a = state.analysis;
      if (!p || !a) return;
      const step = e.shiftKey ? 0.1 : 0.5;
      if (e.key === "ArrowLeft") {
        e.preventDefault();
        e.stopPropagation();
        p.currentTime = Math.max(0, (p.currentTime || 0) - step);
        updatePlayheadUI(null);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        e.stopPropagation();
        p.currentTime = Math.min(a.duration, (p.currentTime || 0) + step);
        updatePlayheadUI(null);
      }
    });
  }

  function handlePlaybackAutoSkip() {
    const player = activePlayer();
    const a = state.analysis;
    if (!player || !a || player.paused) return;

    if (!state.livePreview) {
      if (player.playbackRate !== 1) player.playbackRate = 1;
      return;
    }

    const now = player.currentTime;
    const inCut = a.cut_segments.find((seg) => now >= seg.start + 0.02 && now < seg.end - 0.03);
    if (inCut) {
      if (state.cutMode === "fast_forward") {
        if (player.playbackRate !== 4) player.playbackRate = 4;
      } else {
        if (player.playbackRate !== 1) player.playbackRate = 1;
        if (inCut.end >= a.duration - 0.05) {
          player.pause();
        } else {
          player.currentTime = inCut.end;
        }
      }
    } else if (player.playbackRate !== 1) {
      player.playbackRate = 1;
    }
  }

  function bindPlayerEvents(player) {
    ["timeupdate", "play", "pause", "ended", "seeked", "loadedmetadata"].forEach((ev) => {
      player.addEventListener(ev, () => {
        if (ev === "pause" || ev === "ended") {
          player.playbackRate = 1;
        }
        handlePlaybackAutoSkip();
        updatePlayheadUI();
      });
    });
  }

  // =========================================================================
  // 6. Backend API Operations (Upload, Analyze, Subtitles, Export, Cancel)
  // =========================================================================
  function populateAudioTracks(media) {
    el.audioTrackSelect.innerHTML = "";
    const streams = (media && media.audio_streams) || [];
    if (!streams.length) {
      const opt = document.createElement("option");
      opt.value = "0";
      opt.textContent = "No Audio Stream";
      el.audioTrackSelect.appendChild(opt);
      return;
    }
    streams.forEach((st) => {
      const opt = document.createElement("option");
      opt.value = String(st.audio_index);
      const parts = [`Track ${st.audio_index + 1}`];
      if (st.codec) parts.push(st.codec.toUpperCase());
      if (st.channels) parts.push(`${st.channels}ch`);
      if (st.language) parts.push(st.language);
      if (st.title) parts.push(st.title);
      opt.textContent = parts.join(" | ");
      el.audioTrackSelect.appendChild(opt);
    });
    if (streams.length > 1) {
      const mixOpt = document.createElement("option");
      mixOpt.value = "mix";
      mixOpt.textContent = `Mix All ${streams.length} Tracks`;
      el.audioTrackSelect.appendChild(mixOpt);
    }
  }

  function hydrateJobPayload(data) {
    state.jobId = data.job_id;
    state.media = data.media;
    state.analysis = data.analysis;
    state.waveform = data.waveform || [];
    state.subtitleCues = Array.isArray(data.cues) ? data.cues.map((c) => Object.assign({}, c)) : [];
    state.subtitleFilename = data.subtitle_filename || "";
    state.hasSubtitles = state.subtitleCues.length > 0;
    state.burnSubtitles = Boolean(state.hasSubtitles && data.media && data.media.has_video);
    state.activePresetId = null;
    state.undoStack = [];
    state.redoStack = [];
    setTimelineZoom(1);
    syncHistoryBtns();

    el.subFileStatus.textContent = state.hasSubtitles
      ? `${state.subtitleFilename || "captions.srt"} (${state.subtitleCues.length} cues loaded)`
      : "No subtitle file attached";
    el.renderBox.classList.add("hidden");
    el.downloadLink.classList.add("hidden");
    el.segmentNote.textContent = "";

    el.fileNameLabel.textContent = data.media.filename;
    const specParts = [];
    if (data.media.has_video) {
      specParts.push(`${data.media.width}x${data.media.height}`);
      specParts.push(`${Number(data.media.fps).toFixed(2)} fps`);
      if (data.media.video_codec) specParts.push(data.media.video_codec.toUpperCase());
    } else {
      specParts.push("Audio Only");
    }
    if (data.media.audio_codec) {
      specParts.push(data.media.audio_codec.toUpperCase());
    }
    el.fileSpecLabel.textContent = specParts.join(" | ");
    populateAudioTracks(data.media);
    if (data.audio_track) {
      el.audioTrackSelect.value = String(data.audio_track);
    }
    refreshAllToonSelects();

    if (data.media.has_video) {
      el.audioPreview.pause();
      el.audioPreview.removeAttribute("src");
      el.audioPreview.classList.add("hidden");
      el.videoPreview.classList.remove("hidden");
      el.videoPreview.src = data.media_url;
    } else {
      el.videoPreview.pause();
      el.videoPreview.removeAttribute("src");
      el.videoPreview.classList.add("hidden");
      el.audioPreview.classList.remove("hidden");
      el.audioPreview.src = data.media_url;
    }

    el.noiseSlider.value = String(data.analysis.noise_db);
    el.minSilenceSlider.value = String(data.analysis.min_silence);
    el.padSlider.value = String(data.analysis.pad_sec);
    updateSliderLabels();
    updateExportOptionAvailability();
    syncSwitchState(el.swBurnSub, state.burnSubtitles && !el.swBurnSub.disabled);
    setCaptionStyle(state.captionStyle);
    renderPresets();
    syncPacingUI();
    renderSubtitleEditor();

    el.dropZone.classList.add("hidden");
    el.studioShell.classList.remove("hidden");
    el.studioShell.classList.remove("is-entering");
    void el.studioShell.offsetWidth;
    el.studioShell.classList.add("is-entering");
    el.uploadStatus.textContent = "";

    renderTimeline(null);
    updateLiveCaptionOverlay(0);
    updateVuMeter(0, false);
    refreshJobQueue();
  }

  async function refreshJobQueue() {
    if (!el.jobQueueList) return;
    try {
      const res = await fetch("/api/jobs");
      const data = await res.json();
      if (!res.ok || !data.ok) return;
      state.jobsQueue = Array.isArray(data.jobs) ? data.jobs : [];
      el.jobQueueList.innerHTML = "";
      state.jobsQueue.forEach((item) => {
        const chip = document.createElement("div");
        chip.className = `queue-chip${item.job_id === state.jobId ? " is-active" : ""}`;
        chip.setAttribute("role", "tab");
        chip.setAttribute("aria-selected", String(item.job_id === state.jobId));

        const nameSpan = document.createElement("span");
        nameSpan.className = "queue-chip-name";
        nameSpan.textContent = `${item.filename} (-${item.saved_pct}%)`;
        nameSpan.title = `${item.filename} (${fmtTime(item.duration)})`;
        chip.appendChild(nameSpan);

        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "queue-chip-close";
        closeBtn.textContent = "x";
        closeBtn.title = `Remove ${item.filename} from queue`;
        closeBtn.setAttribute("aria-label", `Remove ${item.filename}`);
        closeBtn.addEventListener("click", (e) => {
          e.stopPropagation();
          removeJobFromQueue(item.job_id);
        });
        chip.appendChild(closeBtn);

        chip.addEventListener("click", () => {
          if (item.job_id !== state.jobId) {
            switchToJob(item.job_id);
          }
        });
        el.jobQueueList.appendChild(chip);
      });
    } catch (_err) {
      // Ignore transient queue fetch errors
    }
  }

  async function switchToJob(jobId) {
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || "Could not load clip.");
      hydrateJobPayload(data);
    } catch (err) {
      el.segmentNote.textContent = `Error: ${err.message}`;
    }
  }

  async function removeJobFromQueue(jobId) {
    try {
      await fetch(`/api/jobs/${jobId}`, { method: "DELETE" });
    } catch (_err) {
      // Ignore
    }
    if (jobId === state.jobId) {
      const remaining = state.jobsQueue.filter((j) => j.job_id !== jobId);
      if (remaining.length > 0) {
        switchToJob(remaining[0].job_id);
      } else {
        state.jobId = null;
        el.videoPreview.pause();
        el.audioPreview.pause();
        el.fileInput.value = "";
        el.studioShell.classList.add("hidden");
        el.dropZone.classList.remove("hidden");
      }
    } else {
      refreshJobQueue();
    }
  }

  async function loadDemoClip() {
    el.uploadStatus.textContent = "Generating 100% local demo clip with FFmpeg...";
    if (el.tryDemoBtn) el.tryDemoBtn.disabled = true;
    el.browseBtn.disabled = true;
    try {
      const res = await fetch("/api/demo", { method: "POST" });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Could not generate demo clip.");
      }
      hydrateJobPayload(data);
    } catch (err) {
      el.uploadStatus.textContent = `Error: ${err.message}`;
    } finally {
      if (el.tryDemoBtn) el.tryDemoBtn.disabled = false;
      el.browseBtn.disabled = false;
    }
  }

  async function uploadMediaFiles(fileList) {
    const files = Array.from(fileList || []).filter(Boolean);
    if (!files.length) return;
    el.browseBtn.disabled = true;
    if (el.tryDemoBtn) el.tryDemoBtn.disabled = true;
    let lastData = null;
    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        el.uploadStatus.textContent = files.length > 1
          ? `Analyzing clip ${i + 1}/${files.length}: ${file.name}...`
          : `Analyzing ${file.name}...`;
        const res = await fetch("/api/upload", {
          method: "POST",
          headers: {
            "X-Filename": encodeURIComponent(file.name),
            "Content-Type": "application/octet-stream",
          },
          body: file,
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          throw new Error(data.error || `Upload failed for ${file.name}.`);
        }
        lastData = data;
      }
      if (lastData) {
        hydrateJobPayload(lastData);
      }
    } catch (err) {
      el.uploadStatus.textContent = `Error: ${err.message}`;
    } finally {
      el.browseBtn.disabled = false;
      if (el.tryDemoBtn) el.tryDemoBtn.disabled = false;
      el.fileInput.value = "";
    }
  }

  function saveProjectFile() {
    if (!state.media || !state.analysis) return;
    const payload = {
      schema: "snipcut-project/v1",
      saved_at: new Date().toISOString(),
      filename: state.media.filename,
      settings: {
        preset_id: state.activePresetId,
        cut_mode: state.cutMode,
        voice_polish: state.voicePolish,
        loudnorm: state.loudnorm,
        burn_subtitles: state.burnSubtitles,
        caption_style: state.captionStyle,
        aspect_ratio: el.aspectSelect.value,
        noise_db: Number(el.noiseSlider.value),
        min_silence: Number(el.minSilenceSlider.value),
        pad_sec: Number(el.padSlider.value),
      },
      segments: getTimelineSegments(),
      subtitles: state.subtitleCues,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const stem = (state.media.filename || "project").replace(/\.[^.]+$/, "");
    a.href = url;
    a.download = `${stem}.snipcut.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    el.segmentNote.textContent = `Saved ${stem}.snipcut.json locally.`;
  }

  async function loadProjectFile(file) {
    if (!file || !state.jobId) return;
    try {
      const text = await file.text();
      const proj = JSON.parse(text);
      if (!proj || proj.schema !== "snipcut-project/v1") {
        throw new Error("Unsupported project file format.");
      }
      const s = proj.settings || {};
      if (s.cut_mode) state.cutMode = s.cut_mode;
      if (typeof s.voice_polish === "boolean") {
        state.voicePolish = s.voice_polish;
        syncSwitchState(el.swVoicePolish, state.voicePolish);
      }
      if (typeof s.loudnorm === "boolean") {
        state.loudnorm = s.loudnorm;
        syncSwitchState(el.swLoudnorm, state.loudnorm);
      }
      if (s.caption_style) setCaptionStyle(s.caption_style);
      if (s.aspect_ratio) {
        el.aspectSelect.value = s.aspect_ratio;
        refreshAllToonSelects();
      }
      if (s.noise_db !== undefined) el.noiseSlider.value = String(s.noise_db);
      if (s.min_silence !== undefined) el.minSilenceSlider.value = String(s.min_silence);
      if (s.pad_sec !== undefined) el.padSlider.value = String(s.pad_sec);
      updateSliderLabels();
      syncPacingUI();

      if (Array.isArray(proj.segments) && proj.segments.length) {
        await applySegmentsList(proj.segments, null, false);
      }
      if (Array.isArray(proj.subtitles)) {
        state.subtitleCues = proj.subtitles;
        await saveSubtitleCues();
      }
      el.segmentNote.textContent = `Loaded project settings from ${file.name}.`;
    } catch (err) {
      el.segmentNote.textContent = `Error loading project: ${err.message}`;
    } finally {
      if (el.projectFileInput) el.projectFileInput.value = "";
    }
  }

  function scheduleAnalyze() {
    if (!state.jobId) return;
    clearTimeout(state.analyzeTimer);
    el.analyzeLabel.textContent = "Analyzing...";
    el.analyzeNote.textContent = "Computing audio-only cut map...";
    state.analyzeTimer = setTimeout(runAnalyze, 180);
  }

  async function runAnalyze() {
    if (!state.jobId) return;
    const t0 = performance.now();
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          noise_db: Number(el.noiseSlider.value),
          min_silence: Number(el.minSilenceSlider.value),
          pad_sec: Number(el.padSlider.value),
          audio_track: el.audioTrackSelect.value || "0",
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Analysis failed.");
      }
      state.analysis = data.analysis;
      if (Array.isArray(data.waveform)) {
        state.waveform = data.waveform;
      }
      el.segmentNote.textContent = "";
      const elapsedSec = ((performance.now() - t0) / 1000).toFixed(2);
      el.analyzeLabel.textContent = `Analyzed (${elapsedSec}s)`;
      setTimeout(() => {
        if (el.analyzeLabel) el.analyzeLabel.textContent = "Analyze Silence";
      }, 1400);
      el.analyzeNote.textContent = `${data.analysis.cut_count} silence spans marked (${elapsedSec}s).`;
      renderTimeline(null);
    } catch (err) {
      el.analyzeLabel.textContent = "Analyze Silence";
      el.analyzeNote.textContent = `Error: ${err.message}`;
    }
  }

  async function uploadSubtitleFile(file) {
    if (!file || !state.jobId) return;
    el.subFileStatus.textContent = `Loading ${file.name}...`;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/subtitle`, {
        method: "POST",
        headers: {
          "X-Filename": encodeURIComponent(file.name),
          "Content-Type": "application/octet-stream",
        },
        body: file,
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Subtitle load failed.");
      }
      state.hasSubtitles = true;
      state.subtitleFilename = data.filename || file.name;
      state.subtitleCues = Array.isArray(data.cues) ? data.cues : [];
      el.subFileStatus.textContent = `${data.filename} (${data.cue_count} cues loaded)`;
      updateExportOptionAvailability();
      if (!el.swBurnSub.disabled) {
        state.burnSubtitles = true;
        syncSwitchState(el.swBurnSub, true);
      }
      renderSubtitleEditor();
      const p = activePlayer();
      updateLiveCaptionOverlay(p ? p.currentTime || 0 : 0);
    } catch (err) {
      state.hasSubtitles = false;
      state.subtitleCues = [];
      el.subFileStatus.textContent = `Error: ${err.message}`;
      updateExportOptionAvailability();
      renderSubtitleEditor();
    }
  }

  async function runAutoSubtitle() {
    if (!state.jobId) return;
    el.autoSubBtn.disabled = true;
    el.subFileStatus.textContent = "Running local transcription...";
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/transcribe`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: "auto" }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Auto-subtitle unavailable.");
      }
      state.hasSubtitles = true;
      state.subtitleFilename = data.filename || "auto_subtitles.srt";
      state.subtitleCues = Array.isArray(data.cues) ? data.cues : [];
      el.subFileStatus.textContent = `${data.filename} (${data.cue_count} cues generated)`;
      updateExportOptionAvailability();
      if (!el.swBurnSub.disabled) {
        state.burnSubtitles = true;
        syncSwitchState(el.swBurnSub, true);
      }
      renderSubtitleEditor();
      const p = activePlayer();
      updateLiveCaptionOverlay(p ? p.currentTime || 0 : 0);
    } catch (err) {
      el.subFileStatus.textContent = err.message;
    } finally {
      el.autoSubBtn.disabled = false;
    }
  }

  function setProgressUI(ratio, canceled) {
    const pct = Math.max(0, Math.min(100, Math.round((Number(ratio) || 0) * 100)));
    el.renderProgressFill.classList.toggle("is-canceled", Boolean(canceled));
    el.renderProgressFill.style.width = `${pct}%`;
    el.renderPctText.textContent = `${pct}%`;
  }

  async function startExport() {
    if (!state.jobId) return;
    clearTimeout(state.pollTimer);
    el.btnExport.disabled = true;
    el.btnCancelRender.disabled = false;
    el.renderBox.classList.remove("hidden");
    el.downloadLink.classList.add("hidden");
    setProgressUI(0, false);
    el.renderStatusText.textContent = `Rendering ${el.formatSelect.value.toUpperCase()}...`;

    try {
      const res = await fetch(`/api/jobs/${state.jobId}/export`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          format: el.formatSelect.value,
          aspect_ratio: el.aspectSelect.value,
          loudness_norm: state.loudnorm,
          voice_polish: state.voicePolish,
          cut_mode: state.cutMode,
          audio_track: el.audioTrackSelect.value || "0",
          burn_subtitles: state.burnSubtitles,
          caption_style: state.captionStyle,
        }),
      });
      const data = await res.json();
      if (!res.ok || !data.ok) {
        throw new Error(data.error || "Export failed to start.");
      }
      state.activeExportId = data.export_id;
      pollExportStatus(data.export_id);
    } catch (err) {
      el.renderStatusText.textContent = `Error: ${err.message}`;
      el.btnExport.disabled = false;
      el.btnCancelRender.disabled = true;
      state.activeExportId = null;
    }
  }

  async function pollExportStatus(exportId) {
    if (!state.jobId) return;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/exports/${exportId}`);
      const data = await res.json();

      if (data.status === "cancelled") {
        setProgressUI(data.progress || 0, true);
        el.renderStatusText.textContent = "Render cancelled by user.";
        el.btnExport.disabled = false;
        el.btnCancelRender.disabled = true;
        state.activeExportId = null;
        return;
      }

      if (data.status === "done") {
        setProgressUI(1, false);
        const kb = Math.max(1, Math.round((data.output_size || 0) / 1024));
        el.renderStatusText.textContent = `Ready: ${data.output_filename} (${kb} KB)`;
        el.downloadLink.href = data.download_url;
        el.downloadLink.download = data.output_filename;
        el.downloadLink.textContent = `Download ${data.output_filename}`;
        el.downloadLink.classList.remove("hidden");
        el.btnExport.disabled = false;
        el.btnCancelRender.disabled = true;
        state.activeExportId = null;
        playRenderCompleteChime();
        spawnRenderConfetti(el.downloadLink);
        return;
      }

      if (data.status === "error") {
        setProgressUI(0, true);
        el.renderStatusText.textContent = `Error: ${data.error || "Export failed."}`;
        el.btnExport.disabled = false;
        el.btnCancelRender.disabled = true;
        state.activeExportId = null;
        return;
      }

      setProgressUI(data.progress, false);
      state.pollTimer = setTimeout(() => pollExportStatus(exportId), 260);
    } catch (err) {
      setProgressUI(0, true);
      el.renderStatusText.textContent = `Error: ${err.message}`;
      el.btnExport.disabled = false;
      el.btnCancelRender.disabled = true;
      state.activeExportId = null;
    }
  }

  async function cancelActiveExport() {
    if (!state.jobId || !state.activeExportId) return;
    clearTimeout(state.pollTimer);
    el.btnCancelRender.disabled = true;
    try {
      await fetch(`/api/jobs/${state.jobId}/exports/${state.activeExportId}/cancel`, {
        method: "POST",
      });
      setProgressUI(0, true);
      el.renderStatusText.textContent = "Render cancelled by user.";
    } catch (_err) {
      // Handled gracefully
    } finally {
      el.btnExport.disabled = false;
      state.activeExportId = null;
    }
  }

  async function closeCurrentJobAndReset() {
    clearTimeout(state.pollTimer);
    el.videoPreview.pause();
    el.audioPreview.pause();
    if (state.jobId) {
      const deadId = state.jobId;
      state.jobId = null;
      fetch(`/api/jobs/${deadId}`, { method: "DELETE" }).catch(() => {});
    }
    el.fileInput.value = "";
    el.studioShell.classList.add("hidden");
    el.dropZone.classList.remove("hidden");
  }

  function undoSegments() {
    if (!state.undoStack.length) return;
    state.redoStack.push(getTimelineSegments().map((s) => Object.assign({}, s)));
    const prev = state.undoStack.pop();
    syncHistoryBtns();
    applySegmentsList(prev, null, true);
  }

  function redoSegments() {
    if (!state.redoStack.length) return;
    state.undoStack.push(getTimelineSegments().map((s) => Object.assign({}, s)));
    const next = state.redoStack.pop();
    syncHistoryBtns();
    applySegmentsList(next, null, true);
  }

  function handleKeyboardShortcut(e) {
    if (el.studioShell.classList.contains("hidden")) return;
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") {
      return;
    }

    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (e.shiftKey) redoSegments();
      else undoSegments();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
      e.preventDefault();
      redoSegments();
      return;
    }

    if (tag === "BUTTON") return;
    const p = activePlayer();
    if (!p) return;

    if (e.code === "Space") {
      e.preventDefault();
      if (p.paused) p.play();
      else p.pause();
    } else if (e.code === "ArrowLeft") {
      e.preventDefault();
      p.currentTime = Math.max(0, (p.currentTime || 0) - 2);
      updatePlayheadUI();
    } else if (e.code === "ArrowRight") {
      e.preventDefault();
      const maxDur = state.analysis ? state.analysis.duration : p.duration || 0;
      p.currentTime = Math.min(maxDur, (p.currentTime || 0) + 2);
      updatePlayheadUI();
    } else if (e.key === "c" || e.key === "C") {
      e.preventDefault();
      splitSegmentAtPlayhead();
    } else if (e.key === "s" || e.key === "S") {
      e.preventDefault();
      state.livePreview = !state.livePreview;
      syncSwitchState(el.swLivePreview, state.livePreview);
    } else if (e.key === "m" || e.key === "M") {
      e.preventDefault();
      state.snapEnabled = !state.snapEnabled;
      syncSnapToggleUI();
      try {
        localStorage.setItem("snipcut_ui_snap", state.snapEnabled ? "on" : "off");
      } catch (_err) {
        // Ignore storage errors
      }
    }
  }

  // =========================================================================
  // 7. Wire UI Events
  // =========================================================================
  function wireToggleRow(switchEl, getter, setter) {
    const row = switchEl.closest("[data-toggle-row]");
    const flip = () => {
      if (switchEl.disabled) return;
      const next = !getter();
      setter(next);
      syncSwitchState(switchEl, next);
    };
    if (row) {
      row.addEventListener("click", (e) => {
        if (e.target.closest(".tip-badge")) return;
        if (e.target.closest(".toon-switch") && e.target !== switchEl && !switchEl.contains(e.target)) return;
        flip();
      });
    } else {
      switchEl.addEventListener("click", flip);
    }
  }

  function initToonTooltip() {
    const tip = el.toonTooltip;
    if (!tip) return;
    let activeTarget = null;
    let pinnedTarget = null;

    function positionTooltip(target) {
      const rect = target.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const tipW = tip.offsetWidth || 260;
      const tipH = tip.offsetHeight || 60;

      let left = rect.left + rect.width / 2 - tipW / 2;
      left = Math.max(12, Math.min(vw - tipW - 12, left));

      let top = rect.top - tipH - 10;
      if (top < 12) {
        top = Math.min(vh - tipH - 12, rect.bottom + 10);
      }
      tip.style.left = `${Math.round(left)}px`;
      tip.style.top = `${Math.round(top)}px`;
    }

    function showTooltip(target) {
      const text = target && target.getAttribute("data-tip");
      if (!text) return;
      activeTarget = target;
      tip.textContent = text;
      tip.setAttribute("aria-hidden", "false");
      tip.classList.add("is-visible");
      positionTooltip(target);
    }

    function hideTooltip() {
      activeTarget = null;
      pinnedTarget = null;
      tip.classList.remove("is-visible");
      tip.setAttribute("aria-hidden", "true");
    }

    document.addEventListener("mouseover", (e) => {
      const target = e.target.closest("[data-tip]");
      if (target) {
        showTooltip(target);
      }
    });

    document.addEventListener("mouseout", (e) => {
      const target = e.target.closest("[data-tip]");
      if (target && target === activeTarget && target !== pinnedTarget) {
        const rel = e.relatedTarget && e.relatedTarget.closest ? e.relatedTarget.closest("[data-tip]") : null;
        if (rel !== target) hideTooltip();
      }
    });

    document.addEventListener("focusin", (e) => {
      const target = e.target.closest("[data-tip]");
      if (target) showTooltip(target);
    });

    document.addEventListener("focusout", (e) => {
      const target = e.target.closest("[data-tip]");
      if (target && target === activeTarget && target !== pinnedTarget) {
        hideTooltip();
      }
    });

    document.addEventListener("click", (e) => {
      const badge = e.target.closest(".tip-badge");
      if (badge) {
        e.preventDefault();
        e.stopPropagation();
        if (pinnedTarget === badge) {
          hideTooltip();
        } else {
          pinnedTarget = badge;
          showTooltip(badge);
          playKeySwitch("utility_key", false);
          setTimeout(() => playKeySwitch("utility_key", true), 45);
        }
        return;
      }
      if (pinnedTarget) {
        hideTooltip();
      }
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && activeTarget) {
        hideTooltip();
      }
    });

    window.addEventListener("scroll", () => {
      if (activeTarget) positionTooltip(activeTarget);
    }, { passive: true });

    window.addEventListener("resize", () => {
      if (activeTarget) positionTooltip(activeTarget);
    });
  }

  function wireEvents() {
    el.browseBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      el.fileInput.click();
    });
    if (el.tryDemoBtn) {
      el.tryDemoBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        loadDemoClip();
      });
    }
    if (el.addQueueBtn) {
      el.addQueueBtn.addEventListener("click", () => el.fileInput.click());
    }
    if (el.saveProjectBtn) {
      el.saveProjectBtn.addEventListener("click", saveProjectFile);
    }
    if (el.loadProjectBtn && el.projectFileInput) {
      el.loadProjectBtn.addEventListener("click", () => el.projectFileInput.click());
      el.projectFileInput.addEventListener("change", (e) => {
        if (e.target.files && e.target.files[0]) {
          loadProjectFile(e.target.files[0]);
        }
      });
    }
    el.dropZone.addEventListener("click", (e) => {
      if (e.target.closest("button")) return;
      el.fileInput.click();
    });
    el.dropZone.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        el.fileInput.click();
      }
    });
    el.fileInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files.length) {
        uploadMediaFiles(e.target.files);
      }
    });

    el.dropZone.addEventListener("dragover", (e) => {
      e.preventDefault();
      el.dropZone.classList.add("drag-over");
    });
    el.dropZone.addEventListener("dragleave", () => {
      el.dropZone.classList.remove("drag-over");
    });
    el.dropZone.addEventListener("drop", (e) => {
      e.preventDefault();
      el.dropZone.classList.remove("drag-over");
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        uploadMediaFiles(e.dataTransfer.files);
      }
    });

    if (el.btnSplitPlayhead) {
      el.btnSplitPlayhead.addEventListener("click", splitSegmentAtPlayhead);
    }
    if (el.btnZoomOut) {
      el.btnZoomOut.addEventListener("click", () => setTimelineZoom(state.timelineZoom - 0.5));
    }
    if (el.btnZoomIn) {
      el.btnZoomIn.addEventListener("click", () => setTimelineZoom(state.timelineZoom + 0.5));
    }
    if (el.tabSegments) {
      el.tabSegments.addEventListener("click", () => switchInspectorTab("segments"));
    }
    if (el.tabSubtitles) {
      el.tabSubtitles.addEventListener("click", () => switchInspectorTab("subtitles"));
    }
    if (el.btnAddCue) {
      el.btnAddCue.addEventListener("click", addCueAtPlayhead);
    }
    if (el.btnSaveCues) {
      el.btnSaveCues.addEventListener("click", saveSubtitleCues);
    }
    if (el.captionStyleRow) {
      el.captionStyleRow.querySelectorAll(".style-pill").forEach((btn) => {
        btn.addEventListener("click", () => {
          setCaptionStyle(btn.getAttribute("data-cap-style") || "classic");
        });
      });
    }

    el.newFileBtn.addEventListener("click", closeCurrentJobAndReset);
    el.btnAnalyze.addEventListener("click", runAnalyze);
    el.btnExport.addEventListener("click", startExport);
    el.btnCancelRender.addEventListener("click", cancelActiveExport);

    el.btnPlayPreview.addEventListener("click", () => {
      const p = activePlayer();
      if (!p) return;
      if (p.paused) p.play();
      else p.pause();
    });

    el.btnUndo.addEventListener("click", undoSegments);
    el.btnRedo.addEventListener("click", redoSegments);
    el.btnKeepAll.addEventListener("click", () => {
      const allKeep = getTimelineSegments().map((s) => Object.assign({}, s, { kind: "keep" }));
      applySegmentsList(allKeep, null, false);
    });
    el.btnResetSegs.addEventListener("click", () => {
      pushHistory();
      runAnalyze();
    });
    if (el.btnSnapToggle) {
      el.btnSnapToggle.addEventListener("click", () => {
        state.snapEnabled = !state.snapEnabled;
        syncSnapToggleUI();
        try {
          localStorage.setItem("snipcut_ui_snap", state.snapEnabled ? "on" : "off");
        } catch (_err) {
          // Ignore storage errors
        }
      });
    }

    el.pacingSwitch.querySelectorAll(".seg-option").forEach((opt) => {
      opt.addEventListener("click", () => {
        state.cutMode = opt.getAttribute("data-mode-val") || "remove";
        syncPacingUI();
        renderTimeline(null);
      });
    });

    wireToggleRow(el.swLivePreview, () => state.livePreview, (v) => { state.livePreview = v; });
    wireToggleRow(el.swVoicePolish, () => state.voicePolish, (v) => { state.voicePolish = v; });
    wireToggleRow(el.swLoudnorm, () => state.loudnorm, (v) => { state.loudnorm = v; });
    wireToggleRow(el.swBurnSub, () => state.burnSubtitles, (v) => { state.burnSubtitles = v; });

    const sliderBadges = new Map([
      [el.noiseSlider, el.noiseValue],
      [el.minSilenceSlider, el.minSilenceValue],
      [el.padSlider, el.padValue],
    ]);
    let lastSliderTickMs = 0;
    [el.noiseSlider, el.minSilenceSlider, el.padSlider].forEach((slider) => {
      slider.addEventListener("input", () => {
        if (state.activePresetId !== null) {
          state.activePresetId = null;
          renderPresets();
        }
        updateSliderLabels(sliderBadges.get(slider));
        const nowMs = performance.now();
        if (nowMs - lastSliderTickMs >= 45) {
          lastSliderTickMs = nowMs;
          playKeySwitch("slider_tick", false);
        }
        scheduleAnalyze();
      });
    });

    el.resetParamsBtn.addEventListener("click", () => {
      state.activePresetId = null;
      el.noiseSlider.value = "-30";
      el.minSilenceSlider.value = "0.45";
      el.padSlider.value = "0.12";
      updateSliderLabels();
      renderPresets();
      scheduleAnalyze();
    });

    el.audioTrackSelect.addEventListener("change", scheduleAnalyze);
    el.formatSelect.addEventListener("change", updateExportOptionAvailability);
    el.attachSubBtn.addEventListener("click", () => el.subFileInput.click());
    el.subFileInput.addEventListener("change", (e) => {
      if (e.target.files && e.target.files[0]) {
        uploadSubtitleFile(e.target.files[0]);
      }
    });
    el.autoSubBtn.addEventListener("click", runAutoSubtitle);

    bindPlayerEvents(el.videoPreview);
    bindPlayerEvents(el.audioPreview);
    document.addEventListener("keydown", handleKeyboardShortcut);
    window.addEventListener("resize", updatePlayheadUI);
  }

  checkHealth();
  loadPresets();
  initToonSelect(el.formatSelect);
  initToonSelect(el.aspectSelect);
  initToonSelect(el.audioTrackSelect);
  initToonTooltip();
  initVuMeter();
  initTimelineScrubber();
  updateSliderLabels();
  syncPacingUI();
  setCaptionStyle("classic");
  wireEvents();
})();
