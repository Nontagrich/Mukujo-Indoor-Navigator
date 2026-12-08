import { createMapRenderer } from "./map-renderer.js";

const API = {
  mapData: "/api/map-data",
  search: "/api/search",
  route: "/api/route",
  ask: "/api/ask",
  stt: "/api/stt",
  tts: "/api/tts",
  health: "/api/health",
  qrcode: "/api/qrcode",
  directory: "/api/directory"
};

const TEXT = {
  th: {
    venue: "Grand Quartier AI Kiosk",
    title: "AI Customer Service",
    subtitle: "ค้นหาร้าน ถามข้อมูล และนำทางในห้าง",
    searchLabel: "ค้นหาร้านหรือสถานที่",
    searchPlaceholder: "เช่น Sephora, sefora, ร้านอาหาร, ลิฟต์",
    searchButton: "ค้นหา",
    start: "จุดเริ่มต้น",
    destination: "ปลายทาง",
    routeButton: "แสดงเส้นทาง",
    results: "สถานที่",
    chatTitle: "ถาม Mukujo",
    chatPlaceholder: "เช่น พาไป Sephora หรือ sefora",
    askButton: "ถาม",
    readyTitle: "พร้อมให้บริการ",
    readyMeta: "ค้นหาร้านหรือถามทางได้เลย",
    noResults: "ยังไม่พบสถานที่ที่ตรงกัน",
    routeUnavailable: "ยังหาเส้นทางไม่ได้",
    showRoute: "นำทาง",
    info: "ข้อมูล",
    openHours: "เวลาเปิด:",
    floor: "ชั้น:",
    notConnected: "พบข้อมูลแล้ว แต่ยังไม่มีจุดเชื่อมกับเส้นทางเดิน",
    micRecording: "กำลังฟัง... กดอีกครั้งเพื่อหยุด",
    micTranscribing: "กำลังแปลงเสียงเป็นข้อความ...",
    micUnavailable: "ไมโครโฟนใช้งานไม่ได้ในเบราว์เซอร์นี้",
    micNoSpeech: "ไม่ได้ยินเสียงพูด ลองพูดใหม่อีกครั้ง",
    quick: [
      { label: "หาร้านอาหาร", query: "ร้านอาหาร" },
      { label: "พาไป Sephora", query: "พาไป Sephora" },
      { label: "ลองพูดผิด: sefora", query: "พาไป sefora" },
      { label: "ลิฟต์อยู่ไหน", query: "ลิฟต์" }
    ]
  },
  en: {
    venue: "Grand Quartier AI Kiosk",
    title: "AI Customer Service",
    subtitle: "Directory, mall info, and indoor routing",
    searchLabel: "Find a place",
    searchPlaceholder: "Try Sephora, sefora, food, elevator",
    searchButton: "Search",
    start: "Start",
    destination: "Destination",
    routeButton: "Show route",
    results: "Places",
    chatTitle: "Ask Mukujo",
    chatPlaceholder: "Try route to sefora",
    askButton: "Ask",
    readyTitle: "Ready",
    readyMeta: "Search a place or ask for directions.",
    noResults: "No matching places yet.",
    routeUnavailable: "Route is not available yet.",
    showRoute: "Route",
    info: "Info",
    openHours: "Open:",
    floor: "Floor:",
    notConnected: "I found it, but it is not connected to the walking route yet.",
    micRecording: "Listening... tap to stop",
    micTranscribing: "Transcribing...",
    micUnavailable: "Microphone is not available in this browser",
    micNoSpeech: "I did not hear anything. Please try again.",
    quick: [
      { label: "Find food", query: "food" },
      { label: "Route to Sephora", query: "route to Sephora" },
      { label: "Misspoken: sefora", query: "route to sefora" },
      { label: "Elevator", query: "elevator" }
    ]
  }
};

Object.assign(TEXT.th, {
  venue: "Grand Quartier AI Kiosk",
  title: "AI Customer Service",
  subtitle: "ผู้ช่วยนำทางและบริการในห้างสำหรับนักท่องเที่ยว",
  homeSubtitle: "AI Assistant for service",
  voiceHint: "พิมพ์หรือพูดคำถามเกี่ยวกับร้าน บริการ และเส้นทาง",
  askQuestionButton: "ถามคำถามได้เลย",
  askAnotherButton: "ถามคำถามอื่นได้เลย",
  searchPlaceholder: "เช่น ห้องน้ำ, ร้านกาแฟ, ของขวัญให้ลูกสาว",
  chatPlaceholder: "ลองถามว่า พาไปห้องน้ำ หรือ ซื้อของขวัญให้ลูกสาว",
  readyTitle: "พร้อมให้บริการ",
  readyMeta: "ถามข้อมูลร้าน ค้นหาบริการ หรือเปิดระบบนำทาง 3D ได้เลย",
  qrTitle: "สแกนเพื่อนำทางบนมือถือ",
  qrSubtitle: "พกเส้นทางติดตัวไปได้เลย",
  quick: [
    { label: "เส้นทางร้านต่าง ๆ", query: "แนะนำเส้นทางไปร้านต่าง ๆ หน่อย" },
    { label: "โปรโมชั่น", query: "มีโปรโมชั่นอะไรบ้าง" },
    { label: "กิจกรรมต่าง ๆ", query: "มีกิจกรรมอะไรบ้าง" },
    { label: "แจ้งปัญหา", query: "ต้องการแจ้งปัญหา" }
  ],
  tileWayfinding: "นำทาง 3D",
  tileWayfindingSub: "ดูเส้นทางบนแผนที่สามมิติ",
  tileGift: "แนะนำของขวัญ",
  tileGiftSub: "เลือกร้านให้เหมาะกับคนรับ",
  tileRestroom: "ห้องน้ำ",
  tileRestroomSub: "นำทางไปห้องน้ำที่ใกล้ที่สุด",
  tileFood: "อาหารและคาเฟ่",
  tileFoodSub: "ค้นหาร้านกินง่ายในห้าง",
  giftQuery: "ฉันอยากซื้อของขวัญให้ลูกสาว มีร้านไหนแนะนำไหม",
  restroomQuery: "พาไปห้องน้ำ",
  foodQuery: "ร้านอาหาร",
  modeLabel: "3D Wayfinding",
  fitMap: "Fit map",
  routeSteps: "ขั้นตอนการเดิน",
  unitsTitle: "หมวดหมู่ร้านค้า",
  unitsSubtitle: "เลือกหมวดหมู่ แล้วเลือกร้านเพื่อดูเส้นทาง",
  unitsBack: "ย้อนกลับ",
  unitsCount: "ร้าน",
  unitsSuggested: "ร้านที่แนะนำสำหรับคุณ",
  activitiesSuggested: "กิจกรรมวันนี้",
  promotionsSuggested: "โปรโมชั่นแนะนำ",
  schemeShops: "ร้านที่ร่วมโครงการไทยช่วยไทย",
  suggestionViewAll: "ดูร้านทั้งหมด",
  unitsFloor: "ชั้น",
  previewSteps: "ขั้นตอน",
  previewStart: "เริ่ม",
  previewClose: "ปิด",
  previewFrom: "จาก",
  previewTo: "ไป",
  previewYourLocation: "ตำแหน่งของคุณ",
  previewScanHere: "สแกนที่นี่",
  previewForMobile: "นำทางบนมือถือ",
  getDirection: "นำทาง",
  udLocation: "ตำแหน่ง",
  udCategory: "หมวดหมู่",
  udHours: "เวลาทำการ",
  attractTry: "ลองถามฉันดูสิ!",
  attractHintTouch: "แตะหน้าจอเพื่อเริ่มต้น",
  attractPromoTag: "โปรโมชั่นวันนี้",
  attractGreeting: "สวัสดีครับ ผม Mukujo ถามเส้นทาง ร้านค้า หรือโปรโมชั่นได้เลยครับ",
  detailFestivals: "เทศกาลในห้าง",
  detailPromotions: "โปรโมชั่นวันนี้",
  detailProducts: "สินค้าที่พบ",
  detailActivities: "กิจกรรมวันนี้",
  detailHappeningNow: "กำลังจัดอยู่ตอนนี้",
  detailThaiChuayThai: "ไทยช่วยไทย",
  detailShop: "ร้าน",
  detailWhen: "ช่วงเวลา",
  detailWhere: "สถานที่",
  chipFestival: "เทศกาล",
  chipPromotion: "โปรโมชั่น",
  chipProduct: "สินค้า",
  chipActivity: "กิจกรรม"
});

Object.assign(TEXT.en, {
  venue: "Grand Quartier AI Kiosk",
  title: "AI Customer Service",
  subtitle: "Mall wayfinding and service assistant for visitors",
  homeSubtitle: "AI Assistant for service",
  voiceHint: "Type or ask about shops, services, and routes.",
  askQuestionButton: "Ask anything",
  askAnotherButton: "Ask another question",
  searchPlaceholder: "Try restroom, coffee, gift for my daughter",
  chatPlaceholder: "Try take me to the restroom, or gift for my daughter",
  readyTitle: "Ready",
  readyMeta: "Ask about shops, find services, or open 3D wayfinding.",
  qrTitle: "Scan to navigate on mobile",
  qrSubtitle: "Take these directions with you",
  quick: [
    { label: "Store directions", query: "Can you recommend directions to some shops?" },
    { label: "Promotions", query: "What promotions are available?" },
    { label: "Activities", query: "What activities are there today?" },
    { label: "Report an issue", query: "I want to report an issue" }
  ],
  tileWayfinding: "3D Wayfinding",
  tileWayfindingSub: "Open the indoor route map",
  tileGift: "Gift ideas",
  tileGiftSub: "Find a suitable shop",
  tileRestroom: "Restroom",
  tileRestroomSub: "Route to the nearest restroom",
  tileFood: "Food and cafe",
  tileFoodSub: "Find dining options",
  giftQuery: "I want to buy a gift for my daughter. Any shop recommendations?",
  restroomQuery: "take me to the restroom",
  foodQuery: "food",
  modeLabel: "3D Wayfinding",
  fitMap: "Fit map",
  routeSteps: "Walking steps",
  unitsTitle: "Shop Directory",
  unitsSubtitle: "Pick a category, then a shop, to see the route",
  unitsBack: "Back",
  unitsCount: "shops",
  unitsSuggested: "Suggested for you",
  activitiesSuggested: "Today's activities",
  promotionsSuggested: "Featured promotions",
  schemeShops: "Thai Chuay Thai shops",
  suggestionViewAll: "View all shops",
  unitsFloor: "Floor",
  previewSteps: "Step",
  previewStart: "Start",
  previewClose: "Close",
  previewFrom: "from",
  previewTo: "to",
  previewYourLocation: "Your Location",
  previewScanHere: "SCAN HERE",
  previewForMobile: "For Mobile",
  getDirection: "Get Direction",
  udLocation: "LOCATION",
  udCategory: "CATEGORY",
  udHours: "OPERATION TIME",
  attractTry: "Try asking me!",
  attractHintTouch: "Touch the screen to start",
  attractPromoTag: "Today's highlight",
  attractGreeting: "Hi! I'm Mukujo. Ask me about directions, shops, or today's promotions.",
  detailFestivals: "Mall festivals",
  detailPromotions: "Today's promotions",
  detailProducts: "Products found",
  detailActivities: "Today's activities",
  detailHappeningNow: "Happening now",
  detailThaiChuayThai: "Thai Chuay Thai",
  detailShop: "Shop",
  detailWhen: "When",
  detailWhere: "Where",
  chipFestival: "Festival",
  chipPromotion: "Promotion",
  chipProduct: "Product",
  chipActivity: "Activity"
});

const CATEGORY_IMAGE_COLORS = {
  beauty: ["#f8c7dd", "#e31262"],
  fashion: ["#d9ecff", "#2563eb"],
  restaurant: ["#ffe2b8", "#d97706"],
  fast_food: ["#ffe2b8", "#dc2626"],
  cafe: ["#d6f2e8", "#0f766e"],
  banking: ["#d8e8ff", "#1d4ed8"],
  service: ["#e6edf3", "#475569"],
  information: ["#d6f2e8", "#0f766e"],
  telecom: ["#e4dcff", "#6d28d9"],
  electronics: ["#d9f99d", "#4d7c0f"],
  health: ["#d1fae5", "#059669"],
  supermarket: ["#fee2e2", "#b91c1c"],
  home: ["#f5e8d0", "#a16207"],
  kids: ["#fde68a", "#d97706"],
  sports: ["#dbeafe", "#1d4ed8"],
  books: ["#ede9fe", "#7c3aed"],
  jewelry: ["#fff4bf", "#b45309"],
  optical: ["#cffafe", "#0891b2"],
  toilets: ["#ccfbf1", "#0f766e"],
  activity: ["#ecdcff", "#7c3aed"]
};

function escapeXml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function makeUnitImage(place) {
  const [soft, strong] = CATEGORY_IMAGE_COLORS[place?.category] || ["#e8eef2", "#475569"];
  const title = escapeXml(place?.name || "Mukujo");
  const category = escapeXml(place?.subcategory_en || place?.category || "Mall service");
  const initials = escapeXml(
    (place?.name || "MU")
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0])
      .join("")
      .toUpperCase()
  );
  const svg = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360">
      <defs>
        <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
          <stop stop-color="${soft}" offset="0"/>
          <stop stop-color="#ffffff" offset="0.48"/>
          <stop stop-color="${soft}" offset="1"/>
        </linearGradient>
      </defs>
      <rect width="640" height="360" fill="url(#bg)"/>
      <circle cx="530" cy="72" r="104" fill="${strong}" opacity="0.14"/>
      <circle cx="96" cy="314" r="128" fill="${strong}" opacity="0.12"/>
      <rect x="62" y="62" width="516" height="236" rx="18" fill="#ffffff" opacity="0.84"/>
      <rect x="86" y="88" width="120" height="120" rx="18" fill="${strong}" opacity="0.94"/>
      <text x="146" y="163" text-anchor="middle" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="42" font-weight="800" fill="#ffffff">${initials}</text>
      <text x="232" y="136" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="34" font-weight="800" fill="#18221f">${title}</text>
      <text x="232" y="182" font-family="Inter, Segoe UI, Arial, sans-serif" font-size="22" font-weight="700" fill="#65716d">${category}</text>
      <rect x="232" y="218" width="178" height="12" rx="6" fill="${strong}" opacity="0.28"/>
      <rect x="232" y="244" width="266" height="12" rx="6" fill="${strong}" opacity="0.18"/>
    </svg>
  `;
  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error(`Request failed: ${url}`);
  return response.json();
}

function makeSessionId() {
  return window.crypto?.randomUUID ? window.crypto.randomUUID() : `kiosk-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

// Attract mode: after this much idle time the kiosk starts an ambient promo loop, like a
// real mall kiosk's screensaver. Overridable via ?attract_ms=5000 for demos and tests.
//
// Must not be shorter than the conversation reset in markConversationActive(): entering
// attract mode wipes the session outright, so a shorter value here silently overrides that
// timer and a visitor who pauses to read an answer loses the thread mid-conversation. The
// two are deliberately the same two minutes.
// How long the answer text waits for the voice before giving up and typing itself out. A
// cached line comes back in milliseconds and the synced reveal wins the race; a cold Thai
// synth takes seconds and an English one took 10.7s on this machine. Nothing on screen
// during that wait looks exactly like a kiosk that ignored the visitor, and the visitor's
// next move is to tap again - which cancels the answer that was on its way.
const SPEECH_REVEAL_GRACE_MS = 700;
const CONVERSATION_RESET_MS = 120000;
const IDLE_ATTRACT_MS =
  Number(new URLSearchParams(window.location.search).get("attract_ms")) || CONVERSATION_RESET_MS;
const ATTRACT_ROTATE_MS = 6000;

function shuffled(list) {
  const copy = [...list];
  for (let i = copy.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

const { createApp, nextTick } = window.Vue;

createApp({
  data() {
    return {
      screen: "home",
      language: "th",
      currentTime: "",
      mapData: null,
      mapRenderer: null,
      places: [],
      placeById: new Map(),
      fromId: "",
      toId: "",
      searchText: "",
      results: [],
      activeRoute: null,
      selectedPlace: null,
      unitDetailVisible: true,
      routeTitle: TEXT.th.readyTitle,
      routeMeta: TEXT.th.readyMeta,
      sessionId: makeSessionId(),
      conversationSessionActive: false,
      conversationResetTimer: null,
      thinking: false,
      clockTimer: null,
      scaleResizeHandler: null,
      sttEnabled: false,
      ttsEnabled: false,
      micState: "idle",
      micRecorder: null,
      micChunks: [],
      silenceWatchId: null,
      silenceWatchCtx: null,
      ttsAudioEl: null,
      speakGeneration: 0,
      questionDisplay: "",
      questionRevealing: false,
      answerDisplay: "",
      answerRevealing: false,
      answerVisible: false,
      answerHideTimer: null,
      suggestionPopup: null,
      detailPopup: null,
      followupChips: [],
      suggestionDrag: { active: false, startX: 0, startScroll: 0, moved: false },
      directoryCategories: [],
      unitsCategory: null,
      unitsCustom: null,
      routePreview: null,
      routePreviewMode: false,
      pageFading: false,
      mascotMood: null,
      mascotMoodTimer: null,
      attractMode: false,
      attractIndex: 0,
      attractItems: [],
      idleTimer: null,
      attractRotateTimer: null,
      idleActivityHandler: null
    };
  },
  computed: {
    copy() {
      return TEXT[this.language];
    },
    isTalking() {
      return (
        this.micState !== "idle" ||
        this.thinking ||
        this.answerVisible ||
        Boolean(this.suggestionPopup) ||
        Boolean(this.detailPopup)
      );
    },
    askButtonLabel() {
      if (this.micState === "recording") return this.copy.micRecording;
      if (this.micState === "transcribing") return this.copy.micTranscribing;
      return this.conversationSessionActive ? this.copy.askAnotherButton : this.copy.askQuestionButton;
    },
    mascotState() {
      // Priority: actively recording/waiting beats a lingering mood from the last answer.
      if (this.micState === "recording") return "listening";
      if (this.thinking || this.micState === "transcribing") return "thinking";
      return this.mascotMood || "idle";
    },
    routablePlaces() {
      return this.places.filter((place) => place.can_route);
    },
    selectedDescription() {
      if (!this.selectedPlace) return "";
      return this.language === "en"
        ? this.selectedPlace.description_en || this.selectedPlace.description_th || ""
        : this.selectedPlace.description_th || this.selectedPlace.description_en || "";
    },
    selectedPromotion() {
      if (!this.selectedPlace) return "";
      return this.language === "en"
        ? this.selectedPlace.promotion_en || this.selectedPlace.promotion_th || ""
        : this.selectedPlace.promotion_th || this.selectedPlace.promotion_en || "";
    },
    unitImageStyle() {
      if (!this.selectedPlace) return {};
      return { backgroundImage: `url("${this.selectedPlace.images?.[0] || makeUnitImage(this.selectedPlace)}")` };
    },
    mobileRouteQrUrl() {
      if (!this.selectedPlace?.can_route || !this.fromId) return "";
      const params = new URLSearchParams({
        from_id: this.fromId,
        to_id: this.selectedPlace.id,
        language: this.language
      });
      return `${API.qrcode}?${params.toString()}`;
    },
    routeDestinationName() {
      return this.selectedPlace?.name || this.copy.readyTitle;
    },
    routeDestinationMeta() {
      if (!this.selectedPlace) return this.copy.readyMeta;
      const floor = `${this.copy.floor} ${this.selectedPlace.level || "-"}`;
      return `${floor} · ${this.selectedPlace.category}`;
    },
    routeEta() {
      const minutes = this.activeRoute?.description?.estimated_minutes;
      if (!minutes) return this.language === "en" ? "Ready" : "พร้อม";
      return this.language === "en" ? `${minutes} min` : `${minutes} นาที`;
    },
    routeDistance() {
      const distance = this.activeRoute?.description?.distance_m ?? this.activeRoute?.distance_m;
      if (!distance) return this.copy.readyTitle;
      return this.language === "en" ? `${distance} m` : `ระยะ ${distance} เมตร`;
    },
    activeUnitList() {
      return this.unitsCustom?.units || this.unitsCategory?.units || null;
    },
    unitsTitle() {
      return this.unitsCustom?.label || this.unitsCategory?.label || this.copy.unitsTitle;
    },
    routePreviewSummary() {
      // Reference format: "3 min (200 m.)"
      const description = this.routePreview?.route?.description || {};
      const minutes = description.estimated_minutes;
      const distance = description.distance_m ?? this.routePreview?.route?.distance_m;
      const minuteText = this.language === "en" ? `${minutes || "-"} min` : `${minutes || "-"} นาที`;
      const distanceText = distance ? (this.language === "en" ? ` (${distance} m.)` : ` (${distance} เมตร)`) : "";
      return `${minuteText}${distanceText}`;
    },
    routePreviewFromName() {
      return this.placeById.get(this.fromId)?.name || "";
    },
    routePreviewQrUrl() {
      const place = this.routePreview?.place;
      if (!place?.can_route || !this.fromId) return "";
      const params = new URLSearchParams({
        from_id: this.fromId,
        to_id: place.id,
        language: this.language
      });
      return `${API.qrcode}?${params.toString()}`;
    },
    attractCurrent() {
      if (!this.attractItems.length) return null;
      return this.attractItems[this.attractIndex % this.attractItems.length];
    },
    attractPromoText() {
      const unit = this.attractCurrent;
      if (!unit) return "";
      return this.language === "en"
        ? unit.promotion_en || unit.promotion_th || ""
        : unit.promotion_th || unit.promotion_en || "";
    }
  },
  async mounted() {
    this.updateKioskScale();
    this.scaleResizeHandler = () => this.updateKioskScale();
    window.addEventListener("resize", this.scaleResizeHandler);
    window.addEventListener("orientationchange", this.scaleResizeHandler);
    this.updateClock();
    this.clockTimer = window.setInterval(() => this.updateClock(), 30000);
    this.mapData = await fetchJson(API.mapData);
    this.places = this.mapData.places || [];
    this.placeById = new Map(this.places.map((place) => [place.id, place]));
    this.results = this.places.filter((place) => place.can_route).slice(0, 8);
    this.fromId = this.mapData.default_start_id || this.routablePlaces[0]?.id || "";
    this.toId = this.routablePlaces.find((place) => place.id !== this.fromId && !place.name.startsWith("Unnamed"))?.id || this.routablePlaces[1]?.id || this.fromId;
    this.loadDirectory();
    try {
      const health = await fetchJson(API.health);
      this.sttEnabled = Boolean(health.stt_enabled);
      this.ttsEnabled = Boolean(health.tts_enabled);
    } catch (error) {
      this.sttEnabled = false;
      this.ttsEnabled = false;
    }
    // Attract mode: any touch/key anywhere counts as activity; capture phase so it fires
    // even when a child handler stops propagation.
    this.idleActivityHandler = () => this.noteActivity();
    window.addEventListener("pointerdown", this.idleActivityHandler, true);
    window.addEventListener("keydown", this.idleActivityHandler, true);
    this.resetIdleTimer();
  },
  beforeUnmount() {
    if (this.clockTimer) window.clearInterval(this.clockTimer);
    if (this.answerHideTimer) window.clearTimeout(this.answerHideTimer);
    if (this.conversationResetTimer) window.clearTimeout(this.conversationResetTimer);
    if (this.idleTimer) window.clearTimeout(this.idleTimer);
    if (this.attractRotateTimer) window.clearInterval(this.attractRotateTimer);
    this.stopSilenceWatch();
    if (this.idleActivityHandler) {
      window.removeEventListener("pointerdown", this.idleActivityHandler, true);
      window.removeEventListener("keydown", this.idleActivityHandler, true);
    }
    if (this.scaleResizeHandler) {
      window.removeEventListener("resize", this.scaleResizeHandler);
      window.removeEventListener("orientationchange", this.scaleResizeHandler);
    }
  },
  methods: {
    updateKioskScale() {
      const width = Math.max(320, window.innerWidth || 1000);
      const height = Math.max(480, window.innerHeight || 1780);
      const scale = Math.min(width / 1000, height / 1780);
      const root = document.documentElement;
      root.style.setProperty("--kiosk-scale", scale.toFixed(4));
      root.style.setProperty("--kiosk-frame-width", `${Math.round(1000 * scale)}px`);
      root.style.setProperty("--kiosk-frame-height", `${Math.round(1780 * scale)}px`);
    },
    updateClock() {
      const now = new Date();
      this.currentTime = now.toLocaleTimeString(this.language === "en" ? "en-US" : "th-TH", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false
      });
    },
    setLanguage(language) {
      this.language = language;
      this.updateClock();
      this.loadDirectory();
      if (!this.activeRoute) {
        this.routeTitle = this.copy.readyTitle;
        this.routeMeta = this.copy.readyMeta;
      }
    },
    goHome() {
      this.screen = "home";
    },
    goUnits() {
      this.screen = "units";
    },
    async loadDirectory() {
      try {
        const params = new URLSearchParams({ language: this.language });
        const data = await fetchJson(`${API.directory}?${params.toString()}`);
        this.directoryCategories = data.categories || [];
        // Category objects are replaced on reload; keep the open list in sync.
        if (this.unitsCategory) {
          this.unitsCategory = this.directoryCategories.find((entry) => entry.key === this.unitsCategory.key) || null;
        }
      } catch (error) {
        this.directoryCategories = [];
      }
    },
    openCategory(category) {
      this.unitsCustom = null;
      this.unitsCategory = category;
    },
    unitsBack() {
      this.unitsCustom = null;
      this.unitsCategory = null;
    },
    closeSuggestionPopup() {
      this.suggestionPopup = null;
    },
    closeDetailPopup() {
      this.detailPopup = null;
    },
    detailChipLabel(card) {
      return (
        {
          festival: this.copy.chipFestival,
          promotion: this.copy.chipPromotion,
          product: this.copy.chipProduct,
          activity: this.copy.chipActivity
        }[card.type] || ""
      );
    },
    detailPopupLabel(intent) {
      return (
        {
          festival: this.copy.detailFestivals,
          promotion: this.copy.detailPromotions,
          product: this.copy.detailProducts,
          activity: this.copy.detailActivities
        }[intent] || this.copy.unitsSuggested
      );
    },
    // "Take me there" from a card. The backend already computed the route for the top hit,
    // so tapping the first card is instant; any other card falls back to a fresh preview.
    async routeFromDetail(card) {
      const place = this.placeById.get(card.place_id);
      this.detailPopup = null;
      this.stopSpeaking();
      if (!place) return;
      await this.previewRouteTo(place);
    },
    suggestionCardImage(unit) {
      return unit.images?.[0] || makeUnitImage(unit);
    },
    async chooseSuggestion(unit) {
      this.suggestionPopup = null;
      this.detailPopup = null;
      await this.chooseUnit(unit);
    },
    // A drag that actually moved the row shouldn't also fire the card's click when released.
    chooseSuggestionMaybe(unit) {
      if (this.suggestionDrag.moved) {
        this.suggestionDrag.moved = false;
        return;
      }
      this.chooseSuggestion(unit);
    },
    scrollSuggestions(direction) {
      const el = this.$refs.suggestionCardsEl;
      if (!el) return;
      el.scrollBy({ left: direction * 300, behavior: "smooth" });
    },
    // Touch/pen already scroll natively via overflow-x; this only adds kiosk-style
    // press-and-drag scrolling for mouse input (no drag-to-scroll by default on desktop).
    startSuggestionDrag(event) {
      if (event.pointerType === "touch" || event.pointerType === "pen") return;
      const el = this.$refs.suggestionCardsEl;
      if (!el) return;
      this.suggestionDrag = { active: true, startX: event.clientX, startScroll: el.scrollLeft, moved: false };
    },
    onSuggestionDrag(event) {
      if (!this.suggestionDrag.active) return;
      const el = this.$refs.suggestionCardsEl;
      if (!el) return;
      const delta = event.clientX - this.suggestionDrag.startX;
      if (Math.abs(delta) > 6) this.suggestionDrag.moved = true;
      el.scrollLeft = this.suggestionDrag.startScroll - delta;
    },
    endSuggestionDrag() {
      this.suggestionDrag.active = false;
    },
    viewAllSuggestions() {
      if (!this.suggestionPopup) return;
      this.unitsCategory = null;
      this.unitsCustom = { label: this.suggestionPopup.label, units: this.suggestionPopup.units };
      this.suggestionPopup = null;
      this.screen = "units";
    },
    async chooseUnit(unit) {
      if (unit.kind === "activity") {
        await this.chooseActivity(unit);
        return;
      }
      const place = this.placeById.get(unit.id);
      if (!place) return;
      await this.previewRouteTo(place);
    },
    // Activity cards aren't routable places (see _answer_activities on the backend) — tapping
    // one surfaces its full detail in the answer bubble instead of trying to draw a route.
    async chooseActivity(unit) {
      this.suggestionPopup = null;
      this.detailPopup = null;
      this.stopSpeaking();
      const generation = this.speakGeneration;
      this.answerVisible = true;
      this.questionDisplay = unit.name;
      this.questionRevealing = false;
      this.answerDisplay = "";
      this.answerRevealing = false;
      this.followupChips = [];
      if (this.answerHideTimer) window.clearTimeout(this.answerHideTimer);
      if (this.ttsEnabled) this.speakAnswer(unit.detail, this.language);
      else this.revealAnswerPlain(unit.detail, generation);
    },
    async previewRouteTo(place) {
      // "Routing page 2" (One Bangkok reference): the 3D map takes the FULL page with the
      // route drawn top-down and a summary card (ETA, from/to, QR, STEP/START) at the bottom.
      if (!place.can_route || !this.fromId) {
        await this.chooseResult(place);
        return;
      }
      await this.goWayfind();
      this.selectDestination(place.id);
      await this.setPreviewMode(true);
      const route = await fetchJson(API.route, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ from_id: this.fromId, to_id: place.id, language: this.language })
      });
      if (route.status !== "ok") {
        await this.setPreviewMode(false);
        await this.chooseResult(place);
        return;
      }
      this.activeRoute = route;
      this.routeTitle = `${route.from.name} -> ${route.to.name}`;
      this.routeMeta = route.description.summary;
      this.mapRenderer?.highlightDestination(route.to);
      this.mapRenderer?.setRoute(route);
      this.mapRenderer?.focusRouteTopDown();
      this.routePreview = { place, route, stepsExpanded: false };
    },
    async setPreviewMode(next) {
      // Crossfades the routing page <-> full-page "routing page 2" layout switch instead
      // of an instant cut, then resizes the WebGL canvas for its new size.
      if (this.routePreviewMode === next) return;
      this.pageFading = true;
      await new Promise((resolve) => setTimeout(resolve, 220));
      this.routePreviewMode = next;
      await nextTick();
      this.mapRenderer?.resize();
      this.pageFading = false;
    },
    async dismissRoutePreview() {
      // Close on routing page 2: the route zooms back out (visible "unrouting" animation)
      // before the page crossfades back to the normal routing layout.
      this.routePreview = null;
      this.mapRenderer?.clearRoute();
      this.mapRenderer?.fitMap();
      await new Promise((resolve) => setTimeout(resolve, 550));
      await this.setPreviewMode(false);
      this.activeRoute = null;
      this.routeTitle = this.copy.readyTitle;
      this.routeMeta = this.copy.readyMeta;
    },
    toggleRoutePreviewSteps() {
      if (this.routePreview) this.routePreview.stepsExpanded = !this.routePreview.stepsExpanded;
    },
    async startRoutePreview() {
      // START on routing page 2: hide the summary card and ride the route — a glowing
      // walker travels the path on the full-page map with the camera chasing it — then
      // settle back on the routing page with the route shown top-down. Mukujo speaks the
      // guidance over the ride.
      if (!this.routePreview) return;
      this.routePreview = null;
      const finishToRoutingPage = async () => {
        await this.setPreviewMode(false);
        this.mapRenderer?.focusRouteTopDown();
      };
      const started = this.mapRenderer?.startWalkthrough({ onDone: finishToRoutingPage });
      if (!started) await finishToRoutingPage();
      this.speakRouteGuidance();
    },
    speakRouteGuidance() {
      // Conversational, not turn-by-turn: just the summary (already phrased to point at the
      // map/QR code instead of narrating each turn — see describe_route() on the backend).
      // The full step list is still available via the "Steps" button for visual reference.
      if (!this.ttsEnabled || !this.activeRoute) return;
      const guide = this.activeRoute.description?.summary;
      if (guide) {
        this.stopSpeaking();
        this.speakAnswer(guide, this.language);
      }
    },
    async goWayfind() {
      this.screen = "wayfind";
      await nextTick();
      this.ensureMapRenderer();
      if (this.selectedPlace) this.mapRenderer?.focusPlace(this.selectedPlace);
      else this.mapRenderer?.fitMap();
    },
    ensureMapRenderer() {
      if (this.mapRenderer || !this.mapData) return;
      const canvas = document.getElementById("sceneCanvas");
      if (!canvas) return;
      this.mapRenderer = createMapRenderer(canvas, this.mapData, {
        onUnitClick: (place) => this.handleMapUnitClick(place)
      });
    },
    async runSearch() {
      if (!this.searchText.trim()) return;
      const params = new URLSearchParams({ q: this.searchText, limit: "1" });
      const result = await fetchJson(`${API.search}?${params.toString()}`);
      const top = result.results?.[0];
      if (top) this.selectDestination(top.id);
    },
    async chooseResult(place) {
      await this.goWayfind();
      this.selectDestination(place.id);
      if (place.can_route) await this.runRoute();
      else {
        this.activeRoute = null;
        this.mapRenderer?.clearRoute();
        this.routeTitle = place.name;
        this.routeMeta = this.copy.notConnected;
      }
    },
    async handleMapUnitClick(place) {
      // Tapping a unit on the map shows ONLY its detail panel — any route being
      // displayed is cleared (with the same animated zoom-out/crossfade as closing
      // routing page 2) so the visitor isn't looking at someone else's path.
      this.routePreview = null;
      if (this.routePreviewMode) {
        this.mapRenderer?.clearRoute();
        this.mapRenderer?.fitMap();
        await new Promise((resolve) => setTimeout(resolve, 550));
        await this.setPreviewMode(false);
      } else {
        this.mapRenderer?.clearRoute();
      }
      this.activeRoute = null;
      this.routeTitle = this.copy.readyTitle;
      this.routeMeta = this.copy.readyMeta;
      this.selectDestination(place.id);
    },
    closeUnitDetail() {
      this.selectedPlace = null;
      this.mapRenderer?.highlightDestination(null);
      if (!this.activeRoute) this.mapRenderer?.fitMap();
    },
    async routeInPage(place) {
      // นำทาง on the detail panel: draw the route right here on the routing page
      // (no jump to the full-page preview), hide the detail panel so the map+card
      // stand alone, and speak the guidance.
      if (!place?.can_route || !this.fromId) return;
      this.toId = place.id;
      await this.runRoute();
      this.unitDetailVisible = false;
      this.speakRouteGuidance();
    },
    selectDestination(placeId) {
      const place = this.placeById.get(placeId);
      if (!place) return;
      this.selectedPlace = place;
      this.unitDetailVisible = true;
      if (place.can_route) this.toId = place.id;
      this.mapRenderer?.focusPlace(place);
    },
    formatService(service) {
      return String(service || "")
        .replaceAll("_", " ")
        .replace(/\b\w/g, (letter) => letter.toUpperCase());
    },
    clearRoute() {
      this.activeRoute = null;
      this.mapRenderer?.clearRoute();
      this.mapRenderer?.fitMap();
      this.routeTitle = this.copy.readyTitle;
      this.routeMeta = this.copy.readyMeta;
    },
    async runRoute() {
      await this.goWayfind();
      if (!this.fromId || !this.toId) return;
      const route = await fetchJson(API.route, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ from_id: this.fromId, to_id: this.toId, language: this.language })
      });
      if (route.status !== "ok") {
        this.activeRoute = null;
        this.mapRenderer?.clearRoute();
        this.routeTitle = this.copy.routeUnavailable;
        this.routeMeta = route.message || "";
        return;
      }
      this.activeRoute = route;
      this.selectedPlace = route.to;
      this.routeTitle = `${route.from.name} -> ${route.to.name}`;
      this.routeMeta = route.description.summary;
      this.mapRenderer?.highlightDestination(route.to);
      this.mapRenderer?.setRoute(route);
      this.mapRenderer?.focusRouteTopDown();
    },
    async handleAskButton() {
      if (this.sttEnabled) {
        await this.toggleMic();
        return;
      }
      const question = window.prompt(this.copy.chatPlaceholder);
      if (question?.trim()) await this.askText(question.trim());
    },
    async askQuick(query) {
      this.searchText = query;
      await this.askText(query);
    },
    handleQuickAction(item) {
      this.askQuick(item.query);
    },
    // --- Attract mode (idle screensaver loop) ---
    noteActivity() {
      if (this.attractMode) {
        this.wakeFromAttract();
        return;
      }
      this.resetIdleTimer();
    },
    resetIdleTimer() {
      if (this.idleTimer) window.clearTimeout(this.idleTimer);
      this.idleTimer = window.setTimeout(() => this.maybeEnterAttract(), IDLE_ATTRACT_MS);
    },
    maybeEnterAttract() {
      // Never interrupt someone mid-interaction — if the kiosk is listening, thinking, or
      // still speaking an answer, check back in a little while instead.
      if (this.micState !== "idle" || this.thinking || this.answerRevealing) {
        this.idleTimer = window.setTimeout(() => this.maybeEnterAttract(), 15000);
        return;
      }
      this.enterAttract();
    },
    enterAttract() {
      // Nobody is here: reset the kiosk to a clean state for the next visitor, then start
      // the ambient promo loop. Shops with real photos and a promotion make the best slides.
      this.stopSpeaking();
      this.answerVisible = false;
      this.questionDisplay = "";
      this.answerDisplay = "";
      this.suggestionPopup = null;
      this.detailPopup = null;
      this.followupChips = [];
      this.routePreview = null;
      this.routePreviewMode = false;
      this.activeRoute = null;
      this.mapRenderer?.clearRoute();
      this.selectedPlace = null;
      this.unitsCategory = null;
      this.unitsCustom = null;
      this.searchText = "";
      this.conversationSessionActive = false;
      if (this.conversationResetTimer) window.clearTimeout(this.conversationResetTimer);
      this.sessionId = makeSessionId();
      this.screen = "home";
      const candidates = this.places.filter(
        (place) => place.kind === "unit" && place.images?.length && (place.promotion_th || place.promotion_en)
      );
      this.attractItems = shuffled(candidates).slice(0, 8);
      this.attractIndex = 0;
      this.attractMode = true;
      if (this.attractRotateTimer) window.clearInterval(this.attractRotateTimer);
      this.attractRotateTimer = window.setInterval(() => {
        this.attractIndex += 1;
      }, ATTRACT_ROTATE_MS);
    },
    wakeFromAttract() {
      if (!this.attractMode) return;
      this.attractMode = false;
      if (this.attractRotateTimer) window.clearInterval(this.attractRotateTimer);
      this.attractRotateTimer = null;
      this.resetIdleTimer();
      // Greet the new visitor — spoken when voice is on, typed out either way.
      const greeting = this.copy.attractGreeting;
      this.stopSpeaking();
      this.questionDisplay = "";
      this.answerDisplay = "";
      this.answerVisible = true;
      if (this.ttsEnabled) this.speakAnswer(greeting, this.language);
      else this.revealAnswerPlain(greeting, this.speakGeneration);
      this.setMascotMood("happy");
    },
    setMascotMood(mood, duration = 2600) {
      if (this.mascotMoodTimer) window.clearTimeout(this.mascotMoodTimer);
      this.mascotMood = mood;
      this.mascotMoodTimer = window.setTimeout(() => {
        this.mascotMood = null;
      }, duration);
    },
    async askText(question) {
      this.markConversationActive();
      this.stopSpeaking(); // a new question interrupts any answer still being spoken/revealing
      const generation = this.speakGeneration;
      this.answerVisible = true;
      this.answerDisplay = "";
      this.answerRevealing = false;
      this.suggestionPopup = null;
      this.detailPopup = null;
      this.followupChips = [];
      if (this.answerHideTimer) window.clearTimeout(this.answerHideTimer);
      this.typeReveal(question, "questionDisplay", "questionRevealing", generation, 900);
      this.thinking = true;
      try {
        const response = await fetchJson(API.ask, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: question,
            language: this.language,
            current_place_id: this.fromId,
            session_id: this.sessionId
          })
        });
        const answerText = response.answer_text || this.copy.noResults;
        this.results = response.places || [];
        this.followupChips = response.followups || [];
        if (this.results[0]) this.selectDestination(this.results[0].id);
        let afterReveal = null;
        if (response.action === "show_detail" && (response.detail_cards || []).length) {
          // Festivals, promotions, and product answers carry facts the visitor has to read
          // (a date window, a discount, a price). Stay on the home page, let the spoken
          // intro finish, then show the cards — same rhythm as the suggestion tray.
          this.screen = "home";
          const detailData = {
            label: this.detailPopupLabel(response.intent),
            cards: response.detail_cards
          };
          afterReveal = () => {
            if (generation === this.speakGeneration) this.detailPopup = detailData;
          };
        } else if (response.action === "show_units" && this.results.length) {
          // Suggestion answers: stay on the home page, speak the intro line, then pop the
          // suggested shops/events up over the mascot (instead of jumping straight to the
          // full directory) once that intro has finished playing. Label follows intent so
          // an activity list doesn't read as "shops recommended for you".
          this.screen = "home";
          const popupLabel =
            response.intent === "activity"
              ? this.copy.activitiesSuggested
              : response.intent === "promotion"
              ? this.copy.promotionsSuggested
              // "Suggested for you" over a list of scheme members reads as a recommendation,
              // and the visitor's question was about eligibility, not about what to eat.
              : response.intent === "thai_chuay_thai"
              ? this.copy.schemeShops
              : this.copy.unitsSuggested;
          const popupData = { label: popupLabel, units: this.results };
          afterReveal = () => {
            if (generation === this.speakGeneration) this.suggestionPopup = popupData;
          };
        } else if (response.route?.status === "ok") {
          await this.goWayfind();
          this.activeRoute = response.route;
          this.routeTitle = `${response.route.from.name} -> ${response.route.to.name}`;
          this.routeMeta = response.route.description.summary;
          this.mapRenderer?.highlightDestination(response.route.to);
          this.mapRenderer?.setRoute(response.route);
          this.mapRenderer?.focusRouteTopDown();
        }
        const reveal = this.ttsEnabled
          ? this.speakAnswer(answerText, response.language)
          : this.revealAnswerPlain(answerText, generation);
        if (afterReveal) reveal.then(afterReveal);
        // The mascot reacts to whether the answer actually found something.
        const isConfused = response.intent === "empty" || (response.intent === "search" && this.results.length === 0);
        this.setMascotMood(isConfused ? "confused" : "happy");
      } catch (error) {
        this.revealAnswerPlain(this.copy.noResults, generation);
        this.setMascotMood("confused");
      } finally {
        this.thinking = false;
      }
    },
    scheduleAnswerHide() {
      if (this.answerHideTimer) window.clearTimeout(this.answerHideTimer);
      this.answerHideTimer = window.setTimeout(() => {
        this.answerVisible = false;
      }, 9000);
    },
    // The ask button reads "Ask another question" (and the backend keeps conversation
    // context via session_id) while a conversation is ongoing. 2 minutes of silence resets
    // it to a fresh conversation — new session_id, button back to "Ask a question" — so a
    // later visitor doesn't inherit a stranger's context.
    markConversationActive() {
      this.conversationSessionActive = true;
      if (this.conversationResetTimer) window.clearTimeout(this.conversationResetTimer);
      this.conversationResetTimer = window.setTimeout(() => {
        this.conversationSessionActive = false;
        this.sessionId = makeSessionId();
      }, CONVERSATION_RESET_MS);
    },
    // Reveals `text` into `this[target]` a character at a time (typewriter effect), capped to
    // roughly `maxTotalMs` overall so long strings don't take forever to finish typing.
    async typeReveal(text, target, revealingFlag, generation, maxTotalMs = 1400) {
      this[revealingFlag] = true;
      this[target] = "";
      const msPerChar = Math.max(8, Math.min(40, maxTotalMs / Math.max(1, text.length)));
      for (let i = 1; i <= text.length; i += 1) {
        if (generation !== this.speakGeneration) return;
        this[target] = text.slice(0, i);
        await new Promise((resolve) => window.setTimeout(resolve, msPerChar));
      }
      if (generation === this.speakGeneration) this[revealingFlag] = false;
    },
    // Fallback when TTS is off: type the answer out at a steady pace instead of syncing to audio.
    async revealAnswerPlain(text, generation) {
      await this.typeReveal(text, "answerDisplay", "answerRevealing", generation, Math.min(6000, text.length * 26));
      if (generation === this.speakGeneration) this.scheduleAnswerHide();
    },
    async fitMap() {
      await this.goWayfind();
      if (this.activeRoute) this.mapRenderer?.setRoute(this.activeRoute);
      else this.mapRenderer?.fitMap();
    },
    splitSpeakChunks(text) {
      // Answers end sentences with ครับ/ค่ะ or . ! ? — split there so the first chunk can
      // start playing while later chunks are still being synthesized.
      if (!text || text.length < 60) return [text];
      const chunks = text
        .split(/(?<=ครับ|ค่ะ|คะ|[.!?])\s+/u)
        .map((part) => part.trim())
        .filter(Boolean);
      return chunks.length ? chunks : [text];
    },
    stopSpeaking() {
      this.speakGeneration = (this.speakGeneration || 0) + 1;
      if (this.ttsAudioEl) {
        this.ttsAudioEl.pause();
        URL.revokeObjectURL(this.ttsAudioEl.src);
        this.ttsAudioEl = null;
      }
    },
    async fetchSpeech(text, language) {
      const response = await fetch(API.tts, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, language })
      });
      if (!response.ok) return null;
      return response.blob();
    },
    // Plays one TTS chunk while revealing its text into `answerDisplay` in step with
    // audio.currentTime, so the "Answer" panel types out in sync with what's being spoken
    // instead of just popping in whole once the audio finishes.
    playChunkWithReveal(blob, chunkText, alreadyShown, generation, detached = false) {
      return new Promise((resolve) => {
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        this.ttsAudioEl = audio;
        const prefix = alreadyShown ? `${alreadyShown} ` : "";
        let rafId = null;
        let settled = false;
        const stopTicking = () => {
          if (rafId) cancelAnimationFrame(rafId);
          rafId = null;
        };
        const finish = () => {
          if (settled) return;
          settled = true;
          stopTicking();
          window.clearTimeout(fallbackTimer);
          URL.revokeObjectURL(url);
          if (!detached && generation === this.speakGeneration) this.answerDisplay = prefix + chunkText;
          resolve();
        };
        // Safety net: some audio encodings never report a finite `duration`, and autoplay can
        // silently stall without rejecting `.play()` — never let the reveal hang on a blinking
        // cursor forever. Falls back to showing the chunk whole after a generous grace period.
        const fallbackTimer = window.setTimeout(finish, Math.max(2500, chunkText.length * 90));
        const tick = () => {
          if (settled) return;
          if (generation !== this.speakGeneration) {
            finish();
            return;
          }
          const duration = audio.duration;
          if (!detached && Number.isFinite(duration) && duration > 0) {
            const ratio = Math.min(1, audio.currentTime / duration);
            this.answerDisplay = prefix + chunkText.slice(0, Math.round(ratio * chunkText.length));
          }
          rafId = requestAnimationFrame(tick);
        };
        audio.onended = finish;
        audio.onerror = finish;
        rafId = requestAnimationFrame(tick);
        audio.play().catch(finish);
      });
    },
    async speakAnswer(text, answerLanguage) {
      const generation = this.speakGeneration;
      this.answerRevealing = true;
      let detached = false; // the text is typing itself out; audio must not rewrite it
      let graceTimer = null;
      try {
        const language = answerLanguage || this.language;
        const chunks = this.splitSpeakChunks(text);
        let shown = "";
        // Prefetch pipeline: kick off the next request while the current chunk plays.
        let pending = this.fetchSpeech(chunks[0], language);
        // The answer is not allowed to wait on the voice. If the first chunk has not arrived
        // by the grace window, the text starts typing on its own and the audio, whenever it
        // lands, plays underneath without touching it. Reading and hearing the same answer
        // stay in sync in the common case; only a slow synth trades the sync for being
        // readable at all, which is the better half of that trade on a kiosk.
        graceTimer = window.setTimeout(() => {
          if (generation !== this.speakGeneration) return;
          detached = true;
          this.revealAnswerPlain(text, generation);
        }, SPEECH_REVEAL_GRACE_MS);
        for (let i = 0; i < chunks.length; i += 1) {
          const blob = await pending;
          window.clearTimeout(graceTimer);
          if (generation !== this.speakGeneration) return; // a newer answer took over
          if (i + 1 < chunks.length) pending = this.fetchSpeech(chunks[i + 1], language);
          if (blob) {
            await this.playChunkWithReveal(blob, chunks[i], shown, generation, detached);
          } else if (!detached) {
            // No audio for this chunk (synth failure) — just reveal the text plainly.
            this.answerDisplay = shown ? `${shown} ${chunks[i]}` : chunks[i];
          }
          if (generation !== this.speakGeneration) return;
          shown = shown ? `${shown} ${chunks[i]}` : chunks[i];
        }
      } catch (error) {
        // Voice output is optional; a failed synth should not block the visible answer.
        if (generation === this.speakGeneration) this.answerDisplay = text;
      } finally {
        window.clearTimeout(graceTimer);
        if (generation === this.speakGeneration) {
          this.answerRevealing = false;
          this.scheduleAnswerHide();
        }
      }
    },
    // Short system notices (mic errors, no-speech) that aren't a real LLM answer: shown
    // instantly in the answer panel, no question echo, no TTS sync needed.
    showAnswerNotice(text) {
      this.stopSpeaking();
      this.questionDisplay = "";
      this.answerDisplay = text;
      this.answerRevealing = false;
      this.answerVisible = true;
      this.scheduleAnswerHide();
    },
    async toggleMic() {
      if (this.micState === "recording") {
        this.micRecorder?.stop();
        return;
      }
      if (this.micState !== "idle") return;
      if (!navigator.mediaDevices?.getUserMedia || typeof window.MediaRecorder === "undefined") {
        this.showAnswerNotice(this.copy.micUnavailable);
        this.setMascotMood("confused");
        return;
      }
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const recorder = new MediaRecorder(stream);
        this.micChunks = [];
        recorder.ondataavailable = (event) => {
          if (event.data && event.data.size > 0) this.micChunks.push(event.data);
        };
        recorder.onstop = () => {
          this.stopSilenceWatch();
          stream.getTracks().forEach((track) => track.stop());
          const blob = new Blob(this.micChunks, { type: recorder.mimeType || "audio/webm" });
          this.micChunks = [];
          this.sendRecording(blob);
        };
        this.micRecorder = recorder;
        this.micState = "recording";
        recorder.start();
        this.startSilenceWatch(stream);
      } catch (error) {
        this.micState = "idle";
        this.showAnswerNotice(this.copy.micUnavailable);
        this.setMascotMood("confused");
      }
    },
    // Auto-stop the mic so a kiosk visitor never needs a second tap to end a turn: an
    // amplitude-threshold VAD via the Web Audio API. Two phases — "waiting for speech to
    // start" (a longer grace window; if nothing ever gets loud, stop and let the empty-
    // transcript path in sendRecording() handle it, exactly like "didn't hear anything") then
    // "trailing silence" (a shorter window once speech has been heard, ending the turn the
    // moment the visitor stops talking) — plus a hard cap so a stuck mic can never hang open.
    startSilenceWatch(stream) {
      const AudioContextClass = window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) return; // no VAD available; falls back to manual tap-to-stop
      const NO_SPEECH_MS = 4000;
      const TRAILING_SILENCE_MS = 1400;
      const MAX_RECORDING_MS = 15000;
      const LOUD_THRESHOLD = 0.02; // RMS on a 0-1 scale; tuned for typical mic gain + room noise

      const audioCtx = new AudioContextClass();
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser); // analysis only — never connected to destination (no echo)
      const data = new Uint8Array(analyser.fftSize);

      const start = performance.now();
      let heardSpeech = false;
      let lastLoudAt = start;

      const tick = () => {
        if (this.micState !== "recording") return; // stopped elsewhere (manual tap, unmount)
        analyser.getByteTimeDomainData(data);
        let sumSquares = 0;
        for (let i = 0; i < data.length; i += 1) {
          const centered = (data[i] - 128) / 128;
          sumSquares += centered * centered;
        }
        const rms = Math.sqrt(sumSquares / data.length);
        const now = performance.now();
        if (rms > LOUD_THRESHOLD) {
          heardSpeech = true;
          lastLoudAt = now;
        }
        const elapsed = now - start;
        const silenceFor = now - lastLoudAt;
        const shouldStop =
          elapsed >= MAX_RECORDING_MS ||
          (!heardSpeech && elapsed >= NO_SPEECH_MS) ||
          (heardSpeech && silenceFor >= TRAILING_SILENCE_MS);
        if (shouldStop) {
          this.micRecorder?.stop();
          return;
        }
        this.silenceWatchId = requestAnimationFrame(tick);
      };
      this.silenceWatchId = requestAnimationFrame(tick);
      this.silenceWatchCtx = audioCtx;
    },
    stopSilenceWatch() {
      if (this.silenceWatchId) cancelAnimationFrame(this.silenceWatchId);
      this.silenceWatchId = null;
      if (this.silenceWatchCtx) {
        this.silenceWatchCtx.close().catch(() => {});
        this.silenceWatchCtx = null;
      }
    },
    async sendRecording(blob) {
      this.micState = "transcribing";
      try {
        const form = new FormData();
        form.append("audio", blob, "utterance.webm");
        const params = new URLSearchParams({ language: "auto" });
        const response = await fetch(`${API.stt}?${params.toString()}`, { method: "POST", body: form });
        const data = await response.json();
        const text = (data.text || "").trim();
        if (!text) {
          this.showAnswerNotice(this.copy.micNoSpeech);
          this.setMascotMood("confused");
          return;
        }
        await this.askText(text);
      } catch (error) {
        this.showAnswerNotice(this.copy.micUnavailable);
        this.setMascotMood("confused");
      } finally {
        this.micState = "idle";
        this.micRecorder = null;
      }
    }
  }
}).mount("#kioskApp");
