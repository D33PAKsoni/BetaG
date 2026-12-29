const chatStream = document.getElementById("chat-stream");
const chatForm = document.getElementById("chat-form");
const messageInput = document.getElementById("message-input");
const imageInput = document.getElementById("image-input");
const micBtn = document.getElementById("mic-btn");
const sendBtn = document.getElementById("send-btn");
const menuBtn = document.getElementById("menu-btn");
const optionsDrawer = document.getElementById("options-drawer");
const runtimeDot = document.getElementById("runtime-dot");
const modeStatusText = document.getElementById("mode-status-text");
const newChatBtn = document.getElementById("new-chat-btn");
const lblNewChat = document.getElementById("lbl-new-chat");
const autoSpeakToggle = document.getElementById("auto-speak-toggle");
const inspectorToggle = document.getElementById("inspector-toggle");
const statusToast = document.getElementById("status-toast");
const toastText = document.getElementById("toast-text");
const toastRetryBtn = document.getElementById("toast-retry-btn");

const imagePreview = document.getElementById("image-preview");
const previewImg = document.getElementById("preview-img");
const previewLabel = document.getElementById("preview-label");
const removeImageBtn = document.getElementById("remove-image-btn");

const sharedDraftBar = document.getElementById("shared-draft-bar");
const lblSharedTitle = document.getElementById("lbl-shared-title");
const lblSharedSub = document.getElementById("lbl-shared-sub");
const sharedPiiNote = document.getElementById("shared-pii-note");
const sharedDiscardBtn = document.getElementById("shared-discard-btn");
const lblSharedDiscard = document.getElementById("lbl-shared-discard");
const sharedConfirmBtn = document.getElementById("shared-confirm-btn");
const lblSharedConfirm = document.getElementById("lbl-shared-confirm");

const voiceRecordingBar = document.getElementById("voice-recording");
const recTimer = document.getElementById("rec-timer");
const recLabel = document.getElementById("rec-label");
const recCancelBtn = document.getElementById("rec-cancel-btn");
const recStopBtn = document.getElementById("rec-stop-btn");
const lblStopRec = document.getElementById("lbl-stop-rec");

const voiceReviewBar = document.getElementById("voice-review");
const voiceReviewAudio = document.getElementById("voice-review-audio");
const voiceDiscardBtn = document.getElementById("voice-discard-btn");
const lblDiscard = document.getElementById("lbl-discard");
const lblAddPhoto = document.getElementById("lbl-add-photo");
const lblSendVoice = document.getElementById("lbl-send-voice");
const voiceSendBtn = document.getElementById("voice-send-btn");

const lblAutoSpeak = document.getElementById("lbl-auto-speak");
const lblInspectorToggle = document.getElementById("lbl-inspector-toggle");
const lblDemoTitle = document.getElementById("lbl-demo-title");
const lblDrawerPrivacy = document.getElementById("lbl-drawer-privacy");

const pwaInstallBar = document.getElementById("pwa-install-bar");
const lblPwaTitle = document.getElementById("lbl-pwa-title");
const lblPwaSub = document.getElementById("lbl-pwa-sub");
const pwaInstallBtn = document.getElementById("pwa-install-btn");
const pwaDismissBtn = document.getElementById("pwa-dismiss-btn");
const drawerInstallBtn = document.getElementById("drawer-install-btn");
const lblDrawerInstall = document.getElementById("lbl-drawer-install");
const pwaGuideModal = document.getElementById("pwa-guide-modal");
const pwaGuideTitle = document.getElementById("pwa-guide-title");
const pwaGuideSteps = document.getElementById("pwa-guide-steps");
const pwaGuideCloseBtn = document.getElementById("pwa-guide-close-btn");

let deferredInstallPrompt = null;
let pwaBannerDismissed = false;

let currentLang = "hinglish";
let sessionState = null;
let selectedFile = null;
let previewObjectUrl = null;
let selectedSampleId = null;
let selectedSampleUrl = null;
let selectedSampleLabel = null;
let chatEpoch = 0;
let activeFetchController = null;
let isSending = false;
let lastFailedPayload = null;

// Voice recording state
let mediaRecorder = null;
let mediaStream = null;
let recordedChunks = [];
let recordedBlob = null;
let recordedUrl = null;
let recordingStartMs = 0;
let timerInterval = null;
let recordingCancelled = false;

// Audio playback state
let activeAudioEl = null;
let activeSpeakBtn = null;

const STATUS_ICONS = {
  EVIDENCE_SHOWS_ACCEPTED: "check_circle",
  NOT_YET_CONFIRMED: "schedule",
  ACTION_NEEDED: "error_outline",
  NEED_MORE_INFO: "help_outline",
  SUSPICIOUS_UNVERIFIED: "warning",
};

const UI_STRINGS = {
  hinglish: {
    welcomeNote: "Fictional demo · Server par kuch save nahi hota · OTP/PIN kabhi mat batayein",
    heroTitle: "Namaste! Main BetaG hoon",
    heroMission: "India ke bujurgon ka digital saathi · Pension SMS check, scam alert, aur aasaan madad",
    greeting: "Jeevan Pramaan ya pension SMS samajhne mein uljhan hai? Boliye ya screenshot bhejiye — main saaf-saaf samjha doonga.",
    greetingFollow: "Mic dabakar boliye, ya SMS ki photo bhejiye.",
    heroVoiceTitle: "Boliye",
    heroVoiceSub: "Aawaz se poochein",
    heroPhotoTitle: "SMS Photo",
    heroPhotoSub: "Screenshot bhejein",
    heroDemoTitle: "Demo",
    heroDemoSub: "3 live examples",
    heroTrustHint: "Zero-PII · Kuch save nahi hota",
    scamAlarmTitle: "KHATRE KA ALERT · RUK JAIYE",
    scamAlarmSub: "Is message mein dhokhadhadi ke gambhir sanket mile hain",
    scamActionShield: "STOP · OTP / PIN / APK MAT BHEJEIN · LINK MAT KHOLEIN",
    linkageDifferent: "2 alag submissions",
    linkageLinked: "Same submission",
    linkageUncertain: "Linkage pakka nahi",
    vsLabel: "vs",
    inspectorTitle: "Evidence Inspector · 2-Agent + Deterministic Trace",
    pipeHeader: "Neuro-Symbolic Verification Pipeline",
    pipeStage1Gemini: "Agent 1 · ExtractorAgent",
    pipeStage1Mock: "Stage 1 · Conservative Parser",
    pipeStage2Title: "Agent 2 · VerifierAgent (Critic)",
    pipeStage3Title: "Stage 3 · Deterministic Engine",
    pipeHmacBadge: "HMAC-Signed Zero-PII Ledger",
    pipeIssuesTitle: "Agent 2 ne yeh sudhara (Issues Caught)",
    placeholder: "Boliye ya likhiye…",
    listen: "Suniye",
    stopSpeak: "Rokein",
    sentenceListen: "Ye sentence sunein",
    tabOffice: "Akele / Office se baat",
    tabTrusted: "Parivar ko bhejein",
    copy: "Copy",
    share: "Share",
    copied: "Message copy ho gaya",
    safeShareNote: "Safe preview: Koi screenshot, ID, OTP ya link include nahi hai. Recipient aap chunte hain.",
    sanitizedToast: "Sensitive details share karne se pehle hata di gayi hain.",
    listening: "Sun raha hoon…",
    stopRec: "Stop",
    discard: "Discard",
    addPhoto: "Photo",
    send: "Send",
    remove: "Remove",
    checking: "Dekh raha hoon…",
    autoSpeak: "Auto-speak replies",
    inspector: "Show Evidence Inspector (Judges)",
    newChat: "New chat",
    demoTitle: "Fictional demo scenarios",
    privacyDrawer: "BetaG conversation server par save nahi karta, par AI service aapke bheje gaye input ko process karti hai. Demo mein fictional examples use karein.",
    slowConn: "Connection slow hai. Aapka draft safe hai.",
    netErr: "Server se sampark nahi hua. Aapka draft safe hai.",
    micDenied: "Mic permission nahi mili. Settings mein allow karein ya type karein.",
    micUnsupported: "Browser voice recording support nahi karta. Kripya type karein.",
    voiceTooShort: "Voice note bahut chhota tha. Dobara boliye.",
    noTts: "Browser speech available nahi hai.",
    retry: "Retry",
    pwaTitle: "Phone par App rakhein",
    pwaSub: "Website ki jagah seedhe icon se kholein",
    pwaBtn: "App Rakhein",
    pwaInstalledToast: "BetaG aapke phone par app ki tarah jud gaya!",
    pwaGuideTitle: "BetaG ko phone par App ki tarah rakhein",
    pwaGuideClose: "Samajh gaya",
    pwaStepsIos: [
      "Safari mein neeche ya upar Share (⬆) button dabayein.",
      "List mein 'Add to Home Screen' chunein.",
      "Upar 'Add' dabayein — ab BetaG (ब) aapke phone screen par app ki tarah dikhega.",
    ],
    pwaStepsAndroid: [
      "Browser ke upar kone mein ⋮ (Menu) button dabayein.",
      "'Install app' ya 'Add to Home screen' chunein.",
      "'Install' dabayein — ab BetaG (ब) bina website khole seedhe app ki tarah chalega.",
    ],
    sharedTitle: "Share kiya gaya message taiyaar hai",
    sharedSub: "Check karne se pehle dekh lein — koi OTP/PIN share na karein.",
    sharedConfirm: "Check Karein",
    sharedDiscard: "Hataein",
    sharedPiiWarn: "Is message mein OTP ya Aadhaar number dikh raha hai — BetaG ise auto-mask kar dega. OTP kisi ko kabhi na batayein.",
    sharedTruncatedToast: "Lamba message 4,000 characters tak trim kiya gaya hai.",
    sharedExtraImagesToast: "Ek samay par sirf pehli photo attach hui hai.",
    sharedImgTooLargeToast: "Share ki gayi photo 8 MB se badi hai — kripya chhoti screenshot bhejein.",
    sharedImgInvalidToast: "Sirf PNG, JPEG ya WebP screenshot share kar sakte hain.",
    sharedEmptyToast: "Share mein koi readable message ya photo nahi mila.",
    sharedMalformedToast: "Shared content padha nahi ja saka — kripya message paste karein ya photo chunein.",
    sharedFallbackToast: "App abhi share ke liye taiyaar ho raha hai — kripya message yahan paste karein ya photo icon dabayein.",
    badges: {
      EVIDENCE_SHOWS_ACCEPTED: "Evidence: Accepted",
      NOT_YET_CONFIRMED: "Abhi pakka nahi hua",
      ACTION_NEEDED: "Dhyan zaroori",
      NEED_MORE_INFO: "Aur jaankari chahiye",
      SUSPICIOUS_UNVERIFIED: "Savdhaan — Verify mat maanein",
    },
    warnTitles: {
      HIGH_WARNING: "Savdhaan: Khatre ke sanket mile hain",
      CAUTION: "Dhyan dein: Kripya verify karein",
    },
  },
  hi: {
    welcomeNote: "काल्पनिक डेमो · सर्वर पर कुछ सेव नहीं होता · OTP/PIN कभी न बताएँ",
    heroTitle: "नमस्ते! मैं बेटा जी (BetaG) हूँ",
    heroMission: "भारत के बुजुर्गों का डिजिटल साथी · पेंशन SMS जाँच, धोखाधड़ी अलर्ट और आसान मदद",
    greeting: "जीवन प्रमाण या पेंशन SMS समझने में उलझन है? बोलिए या स्क्रीनशॉट भेजिए — मैं साफ़ और सरल भाषा में समझा दूँगा।",
    greetingFollow: "माइक दबाकर बोलिए, या SMS की फोटो भेजिए।",
    heroVoiceTitle: "बोलिए",
    heroVoiceSub: "आवाज़ से पूछें",
    heroPhotoTitle: "SMS फोटो",
    heroPhotoSub: "स्क्रीनशॉट भेजें",
    heroDemoTitle: "डेमो देखें",
    heroDemoSub: "3 उदाहरण",
    heroTrustHint: "Zero-PII · सर्वर पर सेव नहीं",
    scamAlarmTitle: "खतरे का अलर्ट · रुक जाइए",
    scamAlarmSub: "इस संदेश में धोखाधड़ी के गंभीर संकेत मिले हैं",
    scamActionShield: "रुकिए · OTP / PIN / APK कभी न भेजें · लिंक न खोलें",
    linkageDifferent: "2 अलग सबमिशन",
    linkageLinked: "एक ही सबमिशन",
    linkageUncertain: "मिलान पक्का नहीं",
    vsLabel: "बनाम",
    inspectorTitle: "Evidence Inspector · 2-Agent + Deterministic Trace",
    pipeHeader: "Neuro-Symbolic Verification Pipeline",
    pipeStage1Gemini: "Agent 1 · ExtractorAgent",
    pipeStage1Mock: "Stage 1 · Conservative Parser",
    pipeStage2Title: "Agent 2 · VerifierAgent (Critic)",
    pipeStage3Title: "Stage 3 · Deterministic Engine",
    pipeHmacBadge: "HMAC-Signed Zero-PII Ledger",
    pipeIssuesTitle: "Agent 2 ने ये त्रुटियाँ सुधारीं",
    placeholder: "बोलिए या लिखिए…",
    listen: "सुनिए",
    stopSpeak: "रोकें",
    sentenceListen: "यह वाक्य सुनें",
    tabOffice: "अकेले / ऑफिस से बात",
    tabTrusted: "परिवार को भेजें",
    copy: "कॉपी",
    share: "शेयर",
    copied: "मैसेज कॉपी हो गया",
    safeShareNote: "सुरक्षित प्रीव्यू: इसमें कोई फोटो, ID, OTP या लिंक शामिल नहीं है। किसे भेजना है, आप चुनें।",
    sanitizedToast: "शेयर करने से पहले संवेदनशील जानकारी हटा दी गई है।",
    listening: "सुन रहा हूँ…",
    stopRec: "रोकें",
    discard: "हटाएँ",
    addPhoto: "फोटो",
    send: "भेजें",
    remove: "हटाएँ",
    checking: "देख रहा हूँ…",
    autoSpeak: "जवाब अपने आप सुनाएँ",
    inspector: "Evidence Inspector दिखाएँ (Judges)",
    newChat: "नई बातचीत",
    demoTitle: "काल्पनिक डेमो उदाहरण",
    privacyDrawer: "BetaG बातचीत सर्वर पर सेव नहीं करता, लेकिन कॉन्फ़िगर की गई AI सेवा आपके भेजे इनपुट को प्रोसेस करती है। कृपया OTP/PIN न दें।",
    slowConn: "इंटरनेट धीमा है। आपका संदेश सुरक्षित है।",
    netErr: "सर्वर से संपर्क नहीं हुआ। आपका संदेश सुरक्षित है।",
    micDenied: "माइक की अनुमति नहीं मिली। ब्राउज़र सेटिंग में अनुमति दें या लिखें।",
    micUnsupported: "यह ब्राउज़र वॉइस रिकॉर्डिंग सपोर्ट नहीं करता। कृपया लिखें।",
    voiceTooShort: "वॉइस नोट बहुत छोटा था। फिर से बोलें।",
    noTts: "ब्राउज़र आवाज़ उपलब्ध नहीं है।",
    retry: "फिर कोशिश",
    pwaTitle: "फ़ोन में ऐप की तरह रखें",
    pwaSub: "वेबसाइट की जगह सीधे आइकन दबाकर खोलें",
    pwaBtn: "ऐप रखें",
    pwaInstalledToast: "BetaG आपके फ़ोन में ऐप की तरह जुड़ गया!",
    pwaGuideTitle: "BetaG को फ़ोन पर ऐप की तरह रखें",
    pwaGuideClose: "समझ गया",
    pwaStepsIos: [
      "Safari में नीचे या ऊपर Share (⬆) बटन दबाएँ।",
      "सूची में 'Add to Home Screen' चुनें।",
      "ऊपर 'Add' दबाएँ — अब BetaG (ब) आपके फ़ोन स्क्रीन पर ऐप की तरह दिखेगा।",
    ],
    pwaStepsAndroid: [
      "ब्राउज़र के ऊपर कोने में ⋮ (मेनू) बटन दबाएँ।",
      "'Install app' या 'Add to Home screen' चुनें।",
      "'Install' दबाएँ — अब BetaG (ब) बिना वेबसाइट खोले सीधे ऐप की तरह खुलेगा।",
    ],
    sharedTitle: "शेयर किया गया संदेश तैयार है",
    sharedSub: "जाँच से पहले देख लें — कोई OTP या PIN कभी न बताएँ।",
    sharedConfirm: "जाँच करें",
    sharedDiscard: "हटाएँ",
    sharedPiiWarn: "इस संदेश में OTP या आधार नंबर दिख रहा है — BetaG इसे ऑटो-मास्क कर देगा। OTP किसी को न बताएँ।",
    sharedTruncatedToast: "लंबा संदेश 4,000 अक्षरों तक छोटा किया गया है।",
    sharedExtraImagesToast: "एक बार में केवल पहली फोटो जोड़ी गई है।",
    sharedImgTooLargeToast: "शेयर की गई फोटो 8 MB से बड़ी है — कृपया छोटा स्क्रीनशॉट भेजें।",
    sharedImgInvalidToast: "केवल PNG, JPEG या WebP स्क्रीनशॉट ही शेयर किए जा सकते हैं।",
    sharedEmptyToast: "शेयर में कोई पढ़ने योग्य संदेश या फोटो नहीं मिला।",
    sharedMalformedToast: "शेयर किया गया संदेश नहीं पढ़ा जा सका — कृपया यहाँ पेस्ट करें या फोटो चुनें।",
    sharedFallbackToast: "शेयर सुविधा अभी तैयार हो रही है — कृपया संदेश यहाँ पेस्ट करें या फोटो आइकन दबाएँ।",
    badges: {
      EVIDENCE_SHOWS_ACCEPTED: "मैसेज अनुसार: स्वीकार",
      NOT_YET_CONFIRMED: "अभी पक्का नहीं हुआ",
      ACTION_NEEDED: "ध्यान ज़रूरी",
      NEED_MORE_INFO: "और जानकारी चाहिए",
      SUSPICIOUS_UNVERIFIED: "सावधान — पक्का न मानें",
    },
    warnTitles: {
      HIGH_WARNING: "सावधान: खतरे के संकेत मिले हैं",
      CAUTION: "ध्यान दें: कृपया जाँच लें",
    },
  },
  en: {
    welcomeNote: "Fictional demo · Nothing saved on server · Never share OTP or PIN",
    heroTitle: "Namaste! I am BetaG",
    heroMission: "Digital companion for India's elders · Pension SMS clarity, scam protection & voice help",
    greeting: "Confused by a pension or Jeevan Pramaan SMS? Speak to me or share a screenshot — I will explain it clearly and safely.",
    greetingFollow: "Tap the mic to speak, or attach an SMS screenshot.",
    heroVoiceTitle: "Speak",
    heroVoiceSub: "Ask with voice",
    heroPhotoTitle: "SMS Photo",
    heroPhotoSub: "Attach screenshot",
    heroDemoTitle: "Try Demo",
    heroDemoSub: "3 live cases",
    heroTrustHint: "Zero-PII · Stateless",
    scamAlarmTitle: "SCAM ALERT · STOP & DO NOT ACT",
    scamAlarmSub: "High-risk fraud warning signs detected in this message",
    scamActionShield: "STOP · DO NOT SHARE OTP / PIN / APK · DO NOT TAP LINKS",
    linkageDifferent: "Different submissions",
    linkageLinked: "Same submission",
    linkageUncertain: "Linkage uncertain",
    vsLabel: "vs",
    inspectorTitle: "Evidence Inspector · 2-Agent + Deterministic Trace",
    pipeHeader: "Neuro-Symbolic Verification Pipeline",
    pipeStage1Gemini: "Agent 1 · ExtractorAgent",
    pipeStage1Mock: "Stage 1 · Conservative Parser",
    pipeStage2Title: "Agent 2 · VerifierAgent (Critic)",
    pipeStage3Title: "Stage 3 · Deterministic Engine",
    pipeHmacBadge: "HMAC-Signed Zero-PII Ledger",
    pipeIssuesTitle: "Issues Caught & Corrected by Agent 2",
    placeholder: "Speak or type…",
    listen: "Listen",
    stopSpeak: "Stop",
    sentenceListen: "Listen to this sentence",
    tabOffice: "Alone / Speak to Office",
    tabTrusted: "Share with Family",
    copy: "Copy",
    share: "Share",
    copied: "Message copied",
    safeShareNote: "Safe preview: No screenshot, ID, OTP, or link is included. You choose who receives it.",
    sanitizedToast: "Sensitive details were removed before sharing.",
    listening: "Listening…",
    stopRec: "Stop",
    discard: "Discard",
    addPhoto: "Photo",
    send: "Send",
    remove: "Remove",
    checking: "Checking…",
    autoSpeak: "Auto-speak replies",
    inspector: "Show Evidence Inspector (Judges)",
    newChat: "New chat",
    demoTitle: "Fictional demo scenarios",
    privacyDrawer: "BetaG does not store conversations on a server, though configured AI services process what you share. Please use fictional examples and never share OTPs or PINs.",
    slowConn: "Connection is slow. Your draft is preserved.",
    netErr: "Could not reach server. Your draft is preserved.",
    micDenied: "Microphone permission denied. Allow mic in browser settings or type.",
    micUnsupported: "Voice recording is not supported in this browser. Please type.",
    voiceTooShort: "Voice note was too short. Please speak again.",
    noTts: "Browser speech is unavailable.",
    retry: "Retry",
    pwaTitle: "Keep BetaG as a Phone App",
    pwaSub: "Open directly from your home screen with one tap",
    pwaBtn: "Install App",
    pwaInstalledToast: "BetaG is now installed as an app on your device!",
    pwaGuideTitle: "Add BetaG to Your Home Screen",
    pwaGuideClose: "Got it",
    pwaStepsIos: [
      "Tap the Share (⬆) button in Safari.",
      "Scroll down and tap 'Add to Home Screen'.",
      "Tap 'Add' — BetaG (ब) will appear on your home screen like a regular app.",
    ],
    pwaStepsAndroid: [
      "Tap the ⋮ menu button in the top-right corner of your browser.",
      "Tap 'Install app' or 'Add to Home screen'.",
      "Confirm 'Install' — BetaG (ब) will open full-screen like a regular app.",
    ],
    sharedTitle: "Shared message ready to check",
    sharedSub: "Review before checking — never share OTPs or PINs.",
    sharedConfirm: "Check Now",
    sharedDiscard: "Discard",
    sharedPiiWarn: "An OTP or Aadhaar number was spotted in this text — BetaG will auto-mask it before checking. Never share OTPs with anyone.",
    sharedTruncatedToast: "Long shared text was trimmed to 4,000 characters.",
    sharedExtraImagesToast: "Attached the first screenshot (one image at a time).",
    sharedImgTooLargeToast: "Shared screenshot exceeds 8 MB — please attach a smaller image.",
    sharedImgInvalidToast: "Only PNG, JPEG, or WebP screenshots can be shared here.",
    sharedEmptyToast: "No readable text or screenshot was found in that share.",
    sharedMalformedToast: "Could not read shared content — please paste the SMS or pick a photo.",
    sharedFallbackToast: "Share receiver is initializing — please paste your SMS here or tap the photo button.",
    badges: {
      EVIDENCE_SHOWS_ACCEPTED: "Evidence: Accepted",
      NOT_YET_CONFIRMED: "Not Yet Confirmed",
      ACTION_NEEDED: "Action Needed",
      NEED_MORE_INFO: "Need More Info",
      SUSPICIOUS_UNVERIFIED: "Caution — Unverified",
    },
    warnTitles: {
      HIGH_WARNING: "Warning: Suspicious signs detected",
      CAUTION: "Caution: Please verify carefully",
    },
  },
};

function t() {
  return UI_STRINGS[currentLang];
}

function makeIcon(name, sizeClass = "ms-sm") {
  const sp = document.createElement("span");
  sp.className = `ms ${sizeClass}`;
  sp.setAttribute("aria-hidden", "true");
  sp.textContent = name;
  return sp;
}

function setIconButtonContent(btn, iconName, label, sizeClass = "ms-sm") {
  btn.textContent = "";
  btn.append(makeIcon(iconName, sizeClass), document.createTextNode(label));
}

function setPlayingButtonContent(btn, label) {
  btn.textContent = "";
  const eq = document.createElement("span");
  eq.className = "tts-eq";
  eq.setAttribute("aria-hidden", "true");
  eq.append(document.createElement("span"), document.createElement("span"), document.createElement("span"));
  btn.append(makeIcon("stop", "ms-sm"), document.createTextNode(label), eq);
}

function setCardSpeakingState(btn, speaking) {
  if (!btn) return;
  const parentCard = btn.closest(".msg-assistant");
  if (parentCard) parentCard.classList.toggle("is-speaking", speaking);
}

// Client-side privacy sanitizer protecting edited shares & user bubble echoes
function sanitizeShareText(raw) {
  let text = raw || "";
  const before = text;
  text = text.replace(/(https?:\/\/[^\s,;"'<>]+|\b(?:bit\.ly|tinyurl\.com|t\.co|rb\.gy)\/[^\s,;"'<>]+)/gi, "[link removed]");
  text = text.replace(/((?:OTP|MPIN|PIN|passcode|ओटीपी|पिन)(?:\s*(?:is|hai|no\.?|number|code))*\s*[:=\-\s]\s*)([0-9\u0966-\u096f]{4,8})/gi, "$1[OTP-REDACTED]");
  text = text.replace(/\b\d{4}[\s-]\d{4}[\s-]\d{4}\b|\b\d{12}\b/g, "XXXX-XXXX-XXXX");
  text = text.replace(/\b(?:JP|PRAMAAN|DLC)[A-Z0-9]*[-_/]?[A-Z0-9]{4,}\b/gi, "[ID-REDACTED]");
  text = text.replace(/(?:\+91[\s-]?)?\b[6-9]\d{9}\b/g, "[PHONE-REDACTED]");
  text = text.replace(/\b(PPO(?:\s*(?:No\.?|Number|#|:))*\s+)((?=[A-Z0-9/\-]*\d[A-Z0-9/\-]*\d)[A-Z0-9/\-]{6,})\b/gi, "$1[PPO-REDACTED]");
  text = text.replace(/\b\d{9,18}\b/g, "[ACCOUNT-REDACTED]");
  return { text: text.trim(), changed: text !== before };
}

function applyUILanguage() {
  const s = t();
  messageInput.placeholder = s.placeholder;
  recLabel.textContent = s.listening;
  lblStopRec.textContent = s.stopRec;
  lblDiscard.textContent = s.discard;
  lblAddPhoto.textContent = s.addPhoto;
  lblSendVoice.textContent = s.send;
  removeImageBtn.textContent = s.remove;
  lblAutoSpeak.textContent = s.autoSpeak;
  lblInspectorToggle.textContent = s.inspector;
  lblNewChat.textContent = s.newChat;
  lblDemoTitle.textContent = s.demoTitle;
  lblDrawerPrivacy.textContent = s.privacyDrawer;
  toastRetryBtn.textContent = s.retry;
  if (lblPwaTitle) lblPwaTitle.textContent = s.pwaTitle;
  if (lblPwaSub) lblPwaSub.textContent = s.pwaSub;
  if (pwaInstallBtn) pwaInstallBtn.textContent = s.pwaBtn;
  if (lblDrawerInstall) lblDrawerInstall.textContent = s.pwaBtn;
  if (pwaGuideTitle) pwaGuideTitle.textContent = s.pwaGuideTitle;
  if (pwaGuideCloseBtn) pwaGuideCloseBtn.textContent = s.pwaGuideClose;
  if (lblSharedTitle) lblSharedTitle.textContent = s.sharedTitle;
  if (lblSharedSub) lblSharedSub.textContent = s.sharedSub;
  if (lblSharedConfirm) lblSharedConfirm.textContent = s.sharedConfirm;
  if (lblSharedDiscard) lblSharedDiscard.textContent = s.sharedDiscard;
  if (sharedPiiNote && !sharedPiiNote.classList.contains("hidden")) {
    sharedPiiNote.textContent = s.sharedPiiWarn;
  }
  if (pwaGuideModal && !pwaGuideModal.classList.contains("hidden")) {
    renderPwaGuideSteps();
  }
}

function hasSensitiveOtpOrAadhaar(text) {
  if (!text) return false;
  const aadhaarRe = /\b\d{4}[\s-]\d{4}[\s-]\d{4}\b|\b\d{12}\b/;
  const otpRe = /((?:OTP|MPIN|PIN|passcode|ओटीपी|पिन)(?:\s*(?:is|hai|no\.?|number|code))*\s*[:=\-\s]\s*)([0-9\u0966-\u096f]{4,8})/i;
  return aadhaarRe.test(text) || otpRe.test(text);
}

function showSharedDraftBar(textForWarningCheck) {
  if (!sharedDraftBar) return;
  const s = t();
  if (lblSharedTitle) lblSharedTitle.textContent = s.sharedTitle;
  if (lblSharedSub) lblSharedSub.textContent = s.sharedSub;
  if (lblSharedConfirm) lblSharedConfirm.textContent = s.sharedConfirm;
  if (lblSharedDiscard) lblSharedDiscard.textContent = s.sharedDiscard;
  if (sharedPiiNote) {
    const hasSensitive = hasSensitiveOtpOrAadhaar(textForWarningCheck);
    sharedPiiNote.textContent = hasSensitive ? s.sharedPiiWarn : "";
    sharedPiiNote.classList.toggle("hidden", !hasSensitive);
  }
  sharedDraftBar.classList.remove("hidden");
}

function hideSharedDraftBar() {
  if (sharedDraftBar) sharedDraftBar.classList.add("hidden");
  if (sharedPiiNote) {
    sharedPiiNote.textContent = "";
    sharedPiiNote.classList.add("hidden");
  }
}

function setSelectedImageFile(file) {
  if (!file) return;
  if (previewObjectUrl) {
    URL.revokeObjectURL(previewObjectUrl);
    previewObjectUrl = null;
  }
  selectedFile = file;
  selectedSampleId = null;
  selectedSampleUrl = null;
  selectedSampleLabel = null;
  previewObjectUrl = URL.createObjectURL(file);
  previewImg.src = previewObjectUrl;
  previewLabel.textContent = file.name || "shared-screenshot.png";
  imagePreview.classList.remove("hidden");
  updateComposerButtons();
}

async function consumeIncomingShare() {
  let params;
  try {
    params = new URLSearchParams(window.location.search);
  } catch {
    return;
  }
  const sharedId = params.get("shared");
  const shareFallback = params.get("share_fallback");
  const shareError = params.get("share_error");
  if (!sharedId && !shareFallback && !shareError) return;

  // Clean URL immediately so browser reload never replays a stale share
  try {
    window.history.replaceState({}, "", window.location.pathname || "/");
  } catch {
    // ignore history API limitations
  }

  if (shareFallback) {
    showToast(t().sharedFallbackToast, { durationMs: 6500 });
    return;
  }
  if (shareError) {
    showToast(t().sharedMalformedToast, { durationMs: 6000 });
    return;
  }
  if (!sharedId || !/^[a-z0-9-]{8,64}$/i.test(sharedId)) return;

  try {
    const metaRes = await fetch(`/__betag_share_claim__?id=${encodeURIComponent(sharedId)}&part=meta`, {
      cache: "no-store",
    });
    if (!metaRes.ok) return;
    const meta = await metaRes.json();
    if (!meta || !meta.found) return;

    let loadedFile = null;
    if (meta.hasImage) {
      try {
        const fileRes = await fetch(`/__betag_share_claim__?id=${encodeURIComponent(sharedId)}&part=file`, {
          cache: "no-store",
        });
        if (fileRes.ok) {
          const blob = await fileRes.blob();
          const mime = meta.imageType || blob.type || "image/png";
          const fname = meta.imageName || "shared-screenshot.png";
          loadedFile = new File([blob], fname, { type: mime });
          setSelectedImageFile(loadedFile);
        }
      } catch {
        // Keep any shared text even if image claim fails
      }
    }

    const sharedText = typeof meta.text === "string" ? meta.text : "";
    if (sharedText) {
      messageInput.value = sharedText;
    }
    updateComposerButtons();

    if (sharedText || loadedFile) {
      showSharedDraftBar(sharedText);
      if (sharedConfirmBtn) sharedConfirmBtn.focus();
    }

    if (meta.error === "image_too_large") {
      showToast(t().sharedImgTooLargeToast, { durationMs: 6500 });
    } else if (meta.error === "invalid_image_type") {
      showToast(t().sharedImgInvalidToast, { durationMs: 6000 });
    } else if (meta.error === "share_empty" && !sharedText && !loadedFile) {
      showToast(t().sharedEmptyToast, { durationMs: 5500 });
    } else if (meta.truncated) {
      showToast(t().sharedTruncatedToast, { durationMs: 5500 });
    } else if (meta.skippedExtraImages > 0) {
      showToast(t().sharedExtraImagesToast, { durationMs: 5000 });
    }
  } catch {
    showToast(t().sharedMalformedToast, { durationMs: 5500 });
  }
}

function isStandaloneApp() {
  return (
    (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) ||
    (window.matchMedia && window.matchMedia("(display-mode: fullscreen)").matches) ||
    window.navigator.standalone === true
  );
}

function isIosDevice() {
  const ua = window.navigator.userAgent || "";
  return /iPad|iPhone|iPod/i.test(ua) || (window.navigator.platform === "MacIntel" && window.navigator.maxTouchPoints > 1);
}

function syncPwaInstallUI() {
  const standalone = isStandaloneApp();
  if (drawerInstallBtn) {
    drawerInstallBtn.classList.toggle("hidden", standalone);
  }
  if (pwaInstallBar) {
    pwaInstallBar.classList.toggle("hidden", standalone || pwaBannerDismissed);
  }
}

function renderPwaGuideSteps() {
  if (!pwaGuideSteps) return;
  const s = t();
  const steps = isIosDevice() ? s.pwaStepsIos : s.pwaStepsAndroid;
  pwaGuideSteps.innerHTML = "";
  steps.forEach((line) => {
    const li = document.createElement("li");
    li.textContent = line;
    pwaGuideSteps.appendChild(li);
  });
}

async function triggerPwaInstall() {
  optionsDrawer.classList.add("hidden");
  menuBtn.setAttribute("aria-expanded", "false");
  if (deferredInstallPrompt) {
    try {
      await deferredInstallPrompt.prompt();
      const choice = await deferredInstallPrompt.userChoice;
      deferredInstallPrompt = null;
      if (choice && choice.outcome === "accepted") {
        pwaBannerDismissed = true;
        syncPwaInstallUI();
      }
      return;
    } catch {
      deferredInstallPrompt = null;
    }
  }
  if (pwaGuideModal) {
    renderPwaGuideSteps();
    pwaGuideModal.classList.remove("hidden");
  }
}

function showToast(msg, { retry = false, durationMs = 4500 } = {}) {
  toastText.textContent = msg;
  toastRetryBtn.classList.toggle("hidden", !retry);
  statusToast.classList.remove("hidden");
  clearTimeout(showToast._t);
  if (!retry) {
    showToast._t = setTimeout(() => statusToast.classList.add("hidden"), durationMs);
  }
}

function hideToast() {
  statusToast.classList.add("hidden");
  toastRetryBtn.classList.add("hidden");
}

function autoResizeComposer() {
  messageInput.style.height = "auto";
  if (messageInput.value) {
    messageInput.style.height = `${Math.min(messageInput.scrollHeight, 112)}px`;
  }
}

function updateComposerButtons() {
  autoResizeComposer();
  const hasDraft = Boolean(messageInput.value.trim() || selectedFile || selectedSampleId);
  micBtn.classList.remove("hidden");
  sendBtn.classList.toggle("hidden", !hasDraft);
}

function clearImage() {
  if (previewObjectUrl) {
    URL.revokeObjectURL(previewObjectUrl);
    previewObjectUrl = null;
  }
  selectedFile = null;
  selectedSampleId = null;
  selectedSampleUrl = null;
  selectedSampleLabel = null;
  imageInput.value = "";
  imagePreview.classList.add("hidden");
  previewImg.removeAttribute("src");
  updateComposerButtons();
}

function clearVoiceNote() {
  if (recordedUrl) URL.revokeObjectURL(recordedUrl);
  recordedBlob = null;
  recordedUrl = null;
  recordedChunks = [];
  voiceReviewAudio.removeAttribute("src");
  voiceReviewBar.classList.add("hidden");
  chatForm.classList.remove("hidden");
  updateComposerButtons();
}

function stopActiveSpeech() {
  if (activeAudioEl) {
    activeAudioEl.pause();
    activeAudioEl.currentTime = 0;
    activeAudioEl = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  if (activeSpeakBtn) {
    activeSpeakBtn.classList.remove("playing");
    setCardSpeakingState(activeSpeakBtn, false);
    setIconButtonContent(activeSpeakBtn, "volume_up", activeSpeakBtn.dataset.idleLabel || t().listen);
    activeSpeakBtn = null;
  }
}

function speakWithBrowserFallback(text, btn, captionEl) {
  if (!("speechSynthesis" in window)) {
    showToast(t().noTts);
    return;
  }
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = currentLang === "en" ? "en-IN" : "hi-IN";
  utter.rate = 0.9;
  const voices = window.speechSynthesis.getVoices();
  const match =
    voices.find((v) => v.lang.toLowerCase().startsWith(currentLang === "en" ? "en-in" : "hi")) ||
    voices.find((v) => v.lang.toLowerCase().includes("in"));
  if (match) utter.voice = match;

  if (captionEl) captionEl.textContent = "Browser voice";
  btn.classList.add("playing");
  setCardSpeakingState(btn, true);
  setPlayingButtonContent(btn, t().stopSpeak);
  activeSpeakBtn = btn;

  utter.onend = stopActiveSpeech;
  utter.onerror = stopActiveSpeech;
  window.speechSynthesis.speak(utter);
}

async function playSpokenText(text, btn, captionEl) {
  if (activeSpeakBtn === btn) {
    stopActiveSpeech();
    return;
  }
  stopActiveSpeech();
  const safe = sanitizeShareText(text).text;
  if (!safe) return;

  btn.disabled = true;
  setIconButtonContent(btn, "hourglass_top", "…");
  const myEpoch = chatEpoch;

  try {
    const controller = new AbortController();
    const tid = setTimeout(() => controller.abort(), 8000);
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: safe, language: currentLang }),
      signal: controller.signal,
    });
    clearTimeout(tid);
    if (myEpoch !== chatEpoch) return;

    const ct = res.headers.get("content-type") || "";
    if (res.ok && ct.startsWith("audio/")) {
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      activeAudioEl = audio;
      activeSpeakBtn = btn;
      btn.disabled = false;
      btn.classList.add("playing");
      setCardSpeakingState(btn, true);
      setPlayingButtonContent(btn, t().stopSpeak);
      if (captionEl) captionEl.textContent = "Gemini voice";
      audio.onended = () => {
        URL.revokeObjectURL(url);
        stopActiveSpeech();
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        stopActiveSpeech();
        speakWithBrowserFallback(safe, btn, captionEl);
      };
      await audio.play();
      return;
    }
  } catch {
    // Graceful non-blocking fallback
  } finally {
    btn.disabled = false;
  }
  if (myEpoch === chatEpoch) {
    speakWithBrowserFallback(safe, btn, captionEl);
  }
}

function createListenButton(getText, label) {
  const wrap = document.createElement("span");
  wrap.style.display = "inline-flex";
  wrap.style.alignItems = "center";
  wrap.style.gap = "6px";

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "listen-btn";
  const idleLbl = label || t().listen;
  btn.dataset.idleLabel = idleLbl;
  setIconButtonContent(btn, "volume_up", idleLbl);

  const caption = document.createElement("span");
  caption.className = "tts-caption";

  btn.addEventListener("click", () => {
    const val = typeof getText === "function" ? getText() : getText;
    playSpokenText(val, btn, caption);
  });
  wrap.append(btn, caption);
  return { wrap, btn, caption };
}

function clearOldQuickReplies() {
  document.querySelectorAll(".quick-replies").forEach((el) => el.remove());
}

function openDemoDrawer() {
  optionsDrawer.classList.remove("hidden");
  menuBtn.setAttribute("aria-expanded", "true");
  const demoSec = optionsDrawer.querySelector(".demo-section");
  if (demoSec) demoSec.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function addWelcome() {
  const s = t();
  const note = document.createElement("div");
  note.className = "welcome-note";
  note.textContent = s.welcomeNote;
  chatStream.appendChild(note);

  const card = document.createElement("article");
  card.className = "msg msg-assistant welcome-hero";

  const top = document.createElement("div");
  top.className = "hero-top";
  const avatar = document.createElement("div");
  avatar.className = "hero-avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = "ब";
  const heading = document.createElement("div");
  heading.className = "hero-heading";
  const h2 = document.createElement("h2");
  h2.className = "hero-title";
  h2.textContent = s.heroTitle;
  const mission = document.createElement("span");
  mission.className = "hero-mission";
  mission.textContent = s.heroMission;
  heading.append(h2, mission);
  top.append(avatar, heading);

  const p = document.createElement("p");
  p.className = "hero-greeting";
  p.textContent = s.greeting;

  const actions = document.createElement("div");
  actions.className = "hero-actions";

  const makeHeroTile = (cls, iconName, title, sub, onClick) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `hero-tile ${cls}`;
    const iconBox = document.createElement("span");
    iconBox.className = "hero-tile-icon";
    iconBox.append(makeIcon(iconName, "ms-sm"));
    const ttl = document.createElement("span");
    ttl.className = "hero-tile-title";
    ttl.textContent = title;
    const sb = document.createElement("span");
    sb.className = "hero-tile-sub";
    sb.textContent = sub;
    btn.append(iconBox, ttl, sb);
    btn.addEventListener("click", onClick);
    return btn;
  };

  actions.append(
    makeHeroTile("hero-tile-voice", "mic", s.heroVoiceTitle, s.heroVoiceSub, startRecording),
    makeHeroTile("hero-tile-photo", "photo_camera", s.heroPhotoTitle, s.heroPhotoSub, () => imageInput.click()),
    makeHeroTile("hero-tile-demo", "play_circle", s.heroDemoTitle, s.heroDemoSub, openDemoDrawer)
  );

  const footer = document.createElement("div");
  footer.className = "hero-footer";
  const { wrap } = createListenButton(`${s.heroTitle}. ${s.greeting} ${s.greetingFollow}`);
  const trustHint = document.createElement("span");
  trustHint.className = "hero-trust-hint";
  trustHint.append(makeIcon("verified_user", "ms-xs"), document.createTextNode(s.heroTrustHint));
  footer.append(wrap, trustHint);

  card.append(top, p, actions, footer);
  chatStream.appendChild(card);
}

function resetChat() {
  chatEpoch += 1;
  if (activeFetchController) {
    activeFetchController.abort();
    activeFetchController = null;
  }
  isSending = false;
  lastFailedPayload = null;
  hideToast();
  stopActiveSpeech();
  sessionState = null;
  chatStream.innerHTML = "";
  hideSharedDraftBar();
  clearImage();
  clearVoiceNote();
  messageInput.value = "";
  updateComposerButtons();
  addWelcome();
  fetch("/api/reset", { method: "POST" }).catch(() => {});
}

function scrollToBottom() {
  chatStream.scrollTop = chatStream.scrollHeight;
}

function addUserBubble({ text, imageUrl, sampleLabel, audioUrl }) {
  const bubble = document.createElement("div");
  bubble.className = "msg msg-user";
  if (audioUrl) {
    const audio = document.createElement("audio");
    audio.controls = true;
    audio.src = audioUrl;
    audio.className = "user-voice-note";
    bubble.appendChild(audio);
  }
  if (text) {
    const p = document.createElement("p");
    p.textContent = sanitizeShareText(text).text;
    bubble.appendChild(p);
  }
  if (imageUrl) {
    const img = document.createElement("img");
    img.src = imageUrl;
    img.alt = sampleLabel || "Attached screenshot";
    img.className = "attached-thumb";
    bubble.appendChild(img);
  }
  if (sampleLabel) {
    const tag = document.createElement("span");
    tag.className = "sample-tag";
    tag.textContent = "Fictional sample";
    bubble.appendChild(tag);
  }
  chatStream.appendChild(bubble);
  scrollToBottom();
}

function extractYearChipLabel(dateLabel) {
  const m = String(dateLabel || "").match(/\b(20\d{2})\b/);
  return m ? m[1] : String(dateLabel || "").slice(0, 12);
}

function buildTimeline(entries, linkageStatus) {
  const s = t();
  const box = document.createElement("div");
  box.className = "evidence-timeline";

  // Year-by-Year Comparison Strip so 2024 vs 2025 vs 2026 jumps off the screen immediately
  if (entries.length >= 2) {
    const strip = document.createElement("div");
    strip.className = "tl-compare-strip";
    entries.forEach((e, idx) => {
      if (idx > 0) {
        const sep = document.createElement("span");
        sep.className = "tl-vs-sep";
        sep.textContent = s.vsLabel;
        strip.appendChild(sep);
      }
      const chip = document.createElement("span");
      chip.className = `tl-year-chip ${e.tone || "unclear"}`;
      const yr = extractYearChipLabel(e.date_label);
      const shortStatus = (e.status_label || "").split("·")[0].trim();
      chip.textContent = yr ? `${yr} · ${shortStatus}` : shortStatus;
      strip.appendChild(chip);
    });

    if (linkageStatus === "DIFFERENT_SUBMISSIONS") {
      const lp = document.createElement("span");
      lp.className = "tl-linkage-pill";
      lp.append(makeIcon("compare_arrows", "ms-xs"), document.createTextNode(s.linkageDifferent));
      strip.appendChild(lp);
    }
    box.appendChild(strip);
  }

  entries.forEach((e) => {
    const item = document.createElement("div");
    item.className = "tl-item";
    const dot = document.createElement("span");
    dot.className = `tl-dot ${e.tone}`;
    const dRow = document.createElement("div");
    dRow.className = "tl-date-row";
    const yr = extractYearChipLabel(e.date_label);
    if (/^20\d{2}$/.test(yr)) {
      const yp = document.createElement("span");
      yp.className = `tl-year-pill ${e.tone || "unclear"}`;
      yp.textContent = yr;
      dRow.appendChild(yp);
    }
    const d = document.createElement("div");
    d.className = "tl-date";
    d.textContent = e.date_label;
    dRow.appendChild(d);

    const m = document.createElement("div");
    m.className = "tl-meta";
    m.textContent = `${e.role_label} — ${e.status_label}`;
    item.append(dot, dRow, m);
    if (e.agency || e.pramaan_id_masked) {
      const a = document.createElement("div");
      a.className = "tl-agency";
      a.textContent = [e.agency, e.pramaan_id_masked].filter(Boolean).join(" · ");
      item.appendChild(a);
    }
    if (e.excerpt_snippet) {
      const ex = document.createElement("div");
      ex.className = "tl-excerpt";
      ex.textContent = `“${e.excerpt_snippet}”`;
      item.appendChild(ex);
    }
    box.appendChild(item);
  });
  return box;
}

function buildHandoffCard(handoff, startOnOfficeTab) {
  const s = t();
  const card = document.createElement("div");
  card.className = "handoff-card";

  const tabs = document.createElement("div");
  tabs.className = "handoff-tabs";
  const tabOffice = document.createElement("button");
  tabOffice.type = "button";
  tabOffice.className = `handoff-tab${startOnOfficeTab ? " active" : ""}`;
  tabOffice.textContent = s.tabOffice;

  const tabTrusted = document.createElement("button");
  tabTrusted.type = "button";
  tabTrusted.className = `handoff-tab${!startOnOfficeTab ? " active" : ""}`;
  tabTrusted.textContent = s.tabTrusted;
  tabs.append(tabOffice, tabTrusted);

  const paneOffice = document.createElement("div");
  paneOffice.className = `handoff-pane${startOnOfficeTab ? "" : " hidden"}`;
  const scriptBox = document.createElement("div");
  scriptBox.className = "office-script-box";
  scriptBox.textContent = `"${handoff.office_spoken_script}"`;
  const officeListen = createListenButton(handoff.office_spoken_script, s.sentenceListen);
  const guidance = document.createElement("div");
  guidance.className = "agency-guidance";
  guidance.textContent = handoff.agency_guidance;
  const ul = document.createElement("ul");
  ul.className = "offline-list";
  (handoff.offline_support_options || []).forEach((opt) => {
    const li = document.createElement("li");
    li.textContent = opt;
    ul.appendChild(li);
  });
  paneOffice.append(scriptBox, officeListen.wrap, guidance, ul);

  const paneTrusted = document.createElement("div");
  paneTrusted.className = `handoff-pane${!startOnOfficeTab ? "" : " hidden"}`;
  const preview = document.createElement("textarea");
  preview.className = "handoff-preview";
  preview.value = handoff.trusted_person_message;

  const safeNote = document.createElement("div");
  safeNote.className = "handoff-safe-note";
  safeNote.textContent = s.safeShareNote;

  const getCleanPreview = () => {
    const { text, changed } = sanitizeShareText(preview.value);
    if (changed) {
      preview.value = text;
      showToast(t().sanitizedToast);
    }
    return text;
  };

  const actions = document.createElement("div");
  actions.className = "handoff-actions";

  const listenShareBtn = document.createElement("button");
  listenShareBtn.type = "button";
  listenShareBtn.className = "ho-btn";
  listenShareBtn.dataset.idleLabel = s.listen;
  setIconButtonContent(listenShareBtn, "volume_up", s.listen);
  listenShareBtn.addEventListener("click", () => playSpokenText(getCleanPreview(), listenShareBtn, null));

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "ho-btn";
  setIconButtonContent(copyBtn, "content_copy", s.copy);
  copyBtn.addEventListener("click", async () => {
    const clean = getCleanPreview();
    if (!clean) return;
    try {
      await navigator.clipboard.writeText(clean);
      showToast(t().copied);
    } catch {
      preview.select();
      document.execCommand("copy");
      showToast(t().copied);
    }
  });

  const shareBtn = document.createElement("button");
  shareBtn.type = "button";
  shareBtn.className = "ho-btn ho-btn-primary";
  setIconButtonContent(shareBtn, "share", s.share);
  shareBtn.addEventListener("click", async () => {
    const clean = getCleanPreview();
    if (!clean) return;
    if (navigator.share) {
      try {
        await navigator.share({ text: clean });
        return;
      } catch (err) {
        if (err && err.name === "AbortError") return;
      }
    }
    window.open(`https://wa.me/?text=${encodeURIComponent(clean)}`, "_blank", "noopener,noreferrer");
  });

  actions.append(listenShareBtn, copyBtn, shareBtn);
  paneTrusted.append(preview, safeNote, actions);

  tabOffice.addEventListener("click", () => {
    tabOffice.classList.add("active");
    tabTrusted.classList.remove("active");
    paneOffice.classList.remove("hidden");
    paneTrusted.classList.add("hidden");
  });
  tabTrusted.addEventListener("click", () => {
    tabTrusted.classList.add("active");
    tabOffice.classList.remove("active");
    paneTrusted.classList.remove("hidden");
    paneOffice.classList.add("hidden");
  });

  card.append(tabs, paneOffice, paneTrusted);
  return card;
}

function stripLeadingEmoji(label) {
  return (label || "").replace(/^[\u{1F300}-\u{1FAFF}\u2600-\u27BF]+\s*/u, "");
}

function buildQuickReplies(items, handoffEl) {
  if (!items || !items.length) return null;
  const row = document.createElement("div");
  row.className = "quick-replies";
  items.forEach((qr) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "qr-btn";
    const iconName = qr.action === "open_photo" ? "photo_camera" : qr.action === "open_help" ? "support_agent" : "";
    const cleanLabel = stripLeadingEmoji(qr.label);
    if (iconName) {
      btn.append(makeIcon(iconName, "ms-xs"), document.createTextNode(cleanLabel));
    } else {
      btn.textContent = cleanLabel;
    }
    btn.addEventListener("click", () => {
      if (qr.action === "open_photo") {
        imageInput.click();
      } else if (qr.action === "send_text" && qr.payload_text) {
        sendTurn({ textOverride: qr.payload_text });
      } else if (qr.action === "open_help" && handoffEl) {
        handoffEl.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
    row.appendChild(btn);
  });
  return row;
}

function getVerifierBadgeMeta(agentic) {
  const status = (agentic && agentic.verification_status) || "mock_deterministic";
  const correctedCount = (agentic && agentic.issues_corrected && agentic.issues_corrected.length) || 0;
  switch (status) {
    case "verified_clean":
      return { label: "PASSED", pillCls: "pipe-pill-passed", trustCls: "trust-chip-passed", trustText: "2-Agent · PASSED", icon: "fact_check" };
    case "verified_corrected":
      return {
        label: correctedCount ? `CORRECTED (${correctedCount})` : "CORRECTED",
        pillCls: "pipe-pill-corrected",
        trustCls: "trust-chip-corrected",
        trustText: correctedCount ? `2-Agent · CORRECTED (${correctedCount})` : "2-Agent · CORRECTED",
        icon: "auto_fix_high",
      };
    case "skipped_low_risk":
      return { label: "SKIPPED_QUOTA_SMART", pillCls: "pipe-pill-skipped", trustCls: "trust-chip-skipped", trustText: "Quota-Smart · SKIPPED", icon: "bolt" };
    case "fallback_single_pass":
      return { label: "FALLBACK", pillCls: "pipe-pill-fallback", trustCls: "trust-chip-fallback", trustText: "Single-Pass · FALLBACK", icon: "shield" };
    case "disabled":
      return { label: "DISABLED", pillCls: "pipe-pill-skipped", trustCls: "trust-chip-skipped", trustText: "Verifier · OFF", icon: "shield" };
    default:
      return { label: "DETERMINISTIC", pillCls: "pipe-pill-deterministic", trustCls: "trust-chip-passed", trustText: "Deterministic · Mock", icon: "verified_user" };
  }
}

function buildJudgeTrustPill(data) {
  const bar = document.createElement("div");
  bar.className = "judge-trust-pill";
  if (!inspectorToggle.checked) bar.classList.add("hidden");

  const meta = getVerifierBadgeMeta(data.agentic_check);
  const vChip = document.createElement("span");
  vChip.className = `trust-chip ${meta.trustCls}`;
  vChip.append(makeIcon(meta.icon, "ms-xs"), document.createTextNode(meta.trustText));
  bar.appendChild(vChip);

  if (data.session_state && data.session_state.session_token) {
    const hChip = document.createElement("span");
    hChip.className = "trust-chip trust-chip-hmac";
    hChip.append(makeIcon("lock", "ms-xs"), document.createTextNode("HMAC · Zero-PII"));
    bar.appendChild(hChip);
  }

  const count = data.decision && data.decision.reconciled_item_count;
  if (count > 0) {
    const cChip = document.createElement("span");
    cChip.className = "trust-chip trust-chip-skipped";
    cChip.textContent = `${count} reconciled`;
    bar.appendChild(cChip);
  }
  return bar;
}

function buildPipelineTrace(data) {
  const s = t();
  const agentic = data.agentic_check || {};
  const meta = getVerifierBadgeMeta(agentic);
  const itemCount = (data.evidence_summary_masked || []).length;
  const reconciledCount = (data.decision && data.decision.reconciled_item_count) || 0;

  const trace = document.createElement("div");
  trace.className = "pipeline-trace";

  const hdr = document.createElement("div");
  hdr.className = "pipeline-header";
  const hdrTitle = document.createElement("span");
  hdrTitle.textContent = s.pipeHeader;
  const hdrMode = document.createElement("span");
  hdrMode.textContent = data.mode === "gemini" ? "LIVE GEMINI" : "MOCK MODE";
  hdr.append(hdrTitle, hdrMode);
  trace.appendChild(hdr);

  const addStep = (num, title, subText, pillText, pillCls, extraEl = null) => {
    const step = document.createElement("div");
    step.className = "pipe-step";
    const numEl = document.createElement("span");
    numEl.className = "pipe-num";
    numEl.textContent = String(num);
    const content = document.createElement("div");
    content.className = "pipe-content";
    const row = document.createElement("div");
    row.className = "pipe-row";
    const ttl = document.createElement("span");
    ttl.className = "pipe-title";
    ttl.textContent = title;
    const pill = document.createElement("span");
    pill.className = `pipe-pill ${pillCls}`;
    pill.textContent = pillText;
    row.append(ttl, pill);
    const sub = document.createElement("div");
    sub.className = "pipe-sub";
    sub.textContent = subText;
    content.append(row, sub);
    if (extraEl) content.appendChild(extraEl);
    step.append(numEl, content);
    trace.appendChild(step);
  };

  // Stage 1: ExtractorAgent
  const stage1Title = data.mode === "gemini" ? s.pipeStage1Gemini : s.pipeStage1Mock;
  const stage1Sub = data.mode === "gemini"
    ? `${data.model_used || "gemini"} · extracted ${itemCount} masked item(s)`
    : `Deterministic mock parser · ${itemCount} masked item(s)`;
  addStep(1, stage1Title, stage1Sub, `${itemCount} ITEMS`, "pipe-pill-corrected");

  // Stage 2: VerifierAgent (Critic)
  let trigWrap = null;
  if (agentic.trigger_reasons && agentic.trigger_reasons.length) {
    trigWrap = document.createElement("div");
    trigWrap.className = "pipe-triggers";
    agentic.trigger_reasons.forEach((tr) => {
      const ch = document.createElement("span");
      ch.className = "pipe-trigger-chip";
      ch.textContent = tr;
      trigWrap.appendChild(ch);
    });
  }
  const stage2Sub = agentic.verifier_invoked
    ? "Independent safety & date/status critic audit completed"
    : agentic.verification_status === "skipped_low_risk"
      ? "Low-risk turn — smart quota gate skipped extra LLM call"
      : "Deterministic guardrail check active";
  addStep(2, s.pipeStage2Title, stage2Sub, meta.label, meta.pillCls, trigWrap);

  // Stage 3: Deterministic Engine
  const displayStatus = (data.decision && (data.decision.display_status || data.decision.pension_status.verdict)) || "UNKNOWN";
  const linkage = (data.decision && data.decision.pension_status && data.decision.pension_status.linkage_status) || "SINGLE_OR_NONE";
  addStep(
    3,
    s.pipeStage3Title,
    `Verdict: ${displayStatus} · Linkage: ${linkage} · Ledger: ${reconciledCount}`,
    "RULE-LOCKED",
    "pipe-pill-deterministic"
  );

  // Issues caught by Agent 2 (if any)
  if (agentic.issues_corrected && agentic.issues_corrected.length) {
    const box = document.createElement("div");
    box.className = "pipe-issues-box";
    const strong = document.createElement("strong");
    strong.textContent = s.pipeIssuesTitle;
    const ul = document.createElement("ul");
    agentic.issues_corrected.forEach((iss) => {
      const li = document.createElement("li");
      li.textContent = iss;
      ul.appendChild(li);
    });
    box.append(strong, ul);
    trace.appendChild(box);
  }

  // HMAC-Signed Zero-PII Ledger verification badge
  const token = data.session_state && data.session_state.session_token;
  if (token) {
    const hmacBar = document.createElement("div");
    hmacBar.className = "pipe-hmac-bar";
    const left = document.createElement("span");
    left.style.display = "inline-flex";
    left.style.alignItems = "center";
    left.style.gap = "5px";
    left.append(makeIcon("lock", "ms-xs"), document.createTextNode(s.pipeHmacBadge));
    const sig = document.createElement("span");
    sig.className = "pipe-hmac-sig";
    sig.textContent = `sig:${String(token).slice(-10)}`;
    hmacBar.append(left, sig);
    trace.appendChild(hmacBar);
  }

  return trace;
}

function buildInspector(data) {
  const details = document.createElement("details");
  details.className = "inspector";
  if (!inspectorToggle.checked) details.classList.add("hidden");
  const summary = document.createElement("summary");
  summary.append(makeIcon("fact_check", "ms-xs"), document.createTextNode(t().inspectorTitle));
  details.appendChild(summary);
  const body = document.createElement("div");
  body.className = "inspector-body";

  body.appendChild(buildPipelineTrace(data));

  const addSec = (title, obj) => {
    const h = document.createElement("h4");
    h.textContent = title;
    const pre = document.createElement("pre");
    pre.textContent = JSON.stringify(obj, null, 2);
    body.append(h, pre);
  };

  if (data.agentic_check) {
    addSec("Agentic Multi-Layer Verification", data.agentic_check);
  }
  addSec("Reconciled Status Decision", {
    display_status: data.decision.display_status,
    internal_verdict: data.decision.pension_status.verdict,
    linkage_status: data.decision.pension_status.linkage_status,
    reconciled_item_count: data.decision.reconciled_item_count,
    safety_priority: data.decision.safety_priority,
    user_situation: data.decision.user_situation,
    known_agencies: data.decision.known_agencies,
    reason_codes: data.decision.pension_status.reason_codes,
    rule_trace: data.decision.pension_status.rule_trace,
  });
  addSec("Warning Signs Finding", data.decision.warning_signs);
  addSec(`Current Turn Masked Evidence (${data.mode})`, data.evidence_summary_masked);
  details.appendChild(body);
  return details;
}

function addAssistantBubble(data) {
  clearOldQuickReplies();
  const s = t();
  const card = document.createElement("article");
  card.className = "msg msg-assistant";

  const displayStatus = data.decision.display_status || data.decision.pension_status.verdict;
  const warn = data.decision.warning_signs;
  const isScamAlarm = displayStatus === "SUSPICIOUS_UNVERIFIED" || warn.level === "HIGH_WARNING";

  if (isScamAlarm) {
    card.classList.add("msg-assistant-scam");
    const strip = document.createElement("div");
    strip.className = "scam-alarm-strip";
    strip.setAttribute("role", "alert");
    const emblem = document.createElement("span");
    emblem.className = "scam-shield-emblem";
    emblem.append(makeIcon("gpp_maybe", "ms-sm"));
    const copy = document.createElement("div");
    copy.className = "scam-alarm-copy";
    const ttl = document.createElement("span");
    ttl.className = "scam-alarm-title";
    ttl.textContent = s.scamAlarmTitle;
    const sub = document.createElement("span");
    sub.className = "scam-alarm-sub";
    sub.textContent = s.scamAlarmSub;
    copy.append(ttl, sub);
    strip.append(emblem, copy);
    card.appendChild(strip);
  } else if (displayStatus === "EVIDENCE_SHOWS_ACCEPTED") {
    card.classList.add("msg-assistant-accepted");
  } else if (displayStatus === "NOT_YET_CONFIRMED") {
    card.classList.add("msg-assistant-unconfirmed");
  } else if (displayStatus === "ACTION_NEEDED") {
    card.classList.add("msg-assistant-action");
  }

  const topRow = document.createElement("div");
  topRow.className = "card-top-row";
  const badge = document.createElement("span");
  badge.className = `status-badge badge-${displayStatus}`;
  badge.append(
    makeIcon(STATUS_ICONS[displayStatus] || "info", "ms-xs"),
    document.createTextNode(s.badges[displayStatus] || displayStatus)
  );
  const { wrap: listenWrap, btn: listenBtn, caption: listenCap } = createListenButton(data.spoken_text || data.assistant_message);
  topRow.append(badge, listenWrap);
  card.appendChild(topRow);

  if (data.audio_notice) {
    const an = document.createElement("div");
    an.className = "audio-notice";
    an.textContent = data.audio_notice;
    card.appendChild(an);
  }

  if (warn.level !== "NONE") {
    const wb = document.createElement("div");
    wb.className = `warning-banner${warn.level === "CAUTION" ? " caution" : ""}`;
    const head = document.createElement("div");
    head.className = "warning-head";
    head.append(makeIcon("warning", "ms-sm"), document.createTextNode(s.warnTitles[warn.level]));
    wb.appendChild(head);
    const ul = document.createElement("ul");
    (warn.signals || []).forEach((sig) => {
      const li = document.createElement("li");
      li.append(makeIcon(warn.level === "HIGH_WARNING" ? "report" : "info", "ms-xs"), document.createTextNode(sig));
      ul.appendChild(li);
    });
    wb.appendChild(ul);
    const disc = document.createElement("span");
    disc.className = "warning-disclaimer";
    disc.textContent = warn.disclaimer;
    wb.appendChild(disc);
    card.appendChild(wb);
  }

  if (isScamAlarm) {
    const shield = document.createElement("div");
    shield.className = "scam-action-shield";
    shield.append(makeIcon("block", "ms-sm"), document.createTextNode(s.scamActionShield));
    card.appendChild(shield);
  }

  if (data.timeline && data.timeline.length >= 2) {
    card.appendChild(buildTimeline(data.timeline, data.decision.pension_status.linkage_status));
  }

  const msgP = document.createElement("p");
  msgP.textContent = data.assistant_message;
  card.appendChild(msgP);

  if (data.follow_up_question) {
    const fu = document.createElement("div");
    fu.className = "followup-box";
    fu.textContent = data.follow_up_question;
    card.appendChild(fu);
  }

  if (data.next_step) {
    const ns = document.createElement("div");
    ns.className = "next-step-line";
    ns.textContent = data.next_step;
    card.appendChild(ns);
  }

  let handoffEl = null;
  if (data.handoff) {
    const startOffice =
      data.decision.user_situation === "LIVES_ALONE_OR_NO_PDF" ||
      data.decision.safety_priority === "WARNING_FIRST";
    handoffEl = buildHandoffCard(data.handoff, startOffice);
    card.appendChild(handoffEl);
  }

  const qrEl = buildQuickReplies(data.quick_replies, handoffEl);
  if (qrEl) card.appendChild(qrEl);

  card.appendChild(buildJudgeTrustPill(data));
  card.appendChild(buildInspector(data));
  chatStream.appendChild(card);
  scrollToBottom();

  if (autoSpeakToggle.checked) {
    playSpokenText(data.spoken_text || data.assistant_message, listenBtn, listenCap);
  }
}

async function sendTurn(opts = {}) {
  if (isSending) return;
  const text = (opts.textOverride !== undefined ? opts.textOverride : messageInput.value).trim();
  const sampleId = opts.sampleIdOverride !== undefined ? opts.sampleIdOverride : selectedSampleId;
  const sampleUrl = opts.sampleUrlOverride !== undefined ? opts.sampleUrlOverride : selectedSampleUrl;
  const sampleLabel = opts.sampleLabelOverride !== undefined ? opts.sampleLabelOverride : selectedSampleLabel;
  const audioBlob = opts.audioBlobOverride !== undefined ? opts.audioBlobOverride : recordedBlob;
  const fileObj = opts.fileOverride !== undefined ? opts.fileOverride : selectedFile;

  if (!text && !fileObj && !sampleId && !audioBlob) return;

  hideSharedDraftBar();
  isSending = true;
  hideToast();
  stopActiveSpeech();
  const myEpoch = chatEpoch;

  const formData = new FormData();
  formData.append("message", text);
  formData.append("language", currentLang);
  if (sessionState) formData.append("session_state", JSON.stringify(sessionState));
  if (sampleId) {
    formData.append("sample_id", sampleId);
  } else if (fileObj) {
    formData.append("image", fileObj);
  }
  if (audioBlob) {
    const ext = (audioBlob.type || "audio/webm").includes("mp4") ? "m4a" : "webm";
    formData.append("audio", audioBlob, `voice_note.${ext}`);
  }

  const loading = document.createElement("div");
  loading.className = "msg msg-assistant loading-bubble";
  const dots = document.createElement("span");
  dots.className = "loading-dots";
  dots.setAttribute("aria-hidden", "true");
  dots.append(document.createElement("span"), document.createElement("span"), document.createElement("span"));
  loading.append(dots, document.createTextNode(t().checking));
  chatStream.appendChild(loading);
  scrollToBottom();

  activeFetchController = new AbortController();
  const tid = setTimeout(() => activeFetchController && activeFetchController.abort(), 20000);

  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      body: formData,
      signal: activeFetchController.signal,
    });
    clearTimeout(tid);
    if (myEpoch !== chatEpoch) return;

    const data = await res.json();
    loading.remove();

    if (!res.ok) {
      lastFailedPayload = { textOverride: text, sampleIdOverride: sampleId, sampleUrlOverride: sampleUrl, sampleLabelOverride: sampleLabel, audioBlobOverride: audioBlob, fileOverride: fileObj };
      showToast(data.detail || t().netErr, { retry: true });
      return;
    }

    lastFailedPayload = null;
    const imgThumb = fileObj ? URL.createObjectURL(fileObj) : sampleUrl;
    const userAudioUrl = audioBlob ? URL.createObjectURL(audioBlob) : null;
    addUserBubble({ text, imageUrl: imgThumb, sampleLabel, audioUrl: userAudioUrl });
    if (opts.textOverride === undefined) messageInput.value = "";
    clearImage();
    clearVoiceNote();
    updateComposerButtons();

    sessionState = data.session_state;
    addAssistantBubble(data);
  } catch (err) {
    loading.remove();
    if (myEpoch !== chatEpoch) return;
    lastFailedPayload = { textOverride: text, sampleIdOverride: sampleId, sampleUrlOverride: sampleUrl, sampleLabelOverride: sampleLabel, audioBlobOverride: audioBlob, fileOverride: fileObj };
    const msg = err && err.name === "AbortError" ? t().slowConn : t().netErr;
    showToast(msg, { retry: true });
  } finally {
    clearTimeout(tid);
    if (myEpoch === chatEpoch) {
      activeFetchController = null;
      isSending = false;
    }
  }
}

// Voice Recording
function pickSupportedAudioMime() {
  if (typeof MediaRecorder === "undefined") return null;
  for (const mime of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]) {
    if (MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return "";
}

function cleanupStream() {
  clearInterval(timerInterval);
  if (mediaStream) {
    mediaStream.getTracks().forEach((tr) => tr.stop());
    mediaStream = null;
  }
}

function formatTimer(sec) {
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
}

async function startRecording() {
  stopActiveSpeech();
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
    showToast(t().micUnsupported, { durationMs: 5500 });
    return;
  }
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    showToast(t().micDenied, { durationMs: 6000 });
    return;
  }
  const mime = pickSupportedAudioMime();
  recordedChunks = [];
  recordingCancelled = false;
  try {
    mediaRecorder = mime ? new MediaRecorder(mediaStream, { mimeType: mime }) : new MediaRecorder(mediaStream);
  } catch {
    cleanupStream();
    showToast(t().micUnsupported);
    return;
  }

  mediaRecorder.ondataavailable = (e) => {
    if (e.data && e.data.size > 0) recordedChunks.push(e.data);
  };
  mediaRecorder.onstop = () => {
    const durationMs = Date.now() - recordingStartMs;
    cleanupStream();
    voiceRecordingBar.classList.add("hidden");
    if (recordingCancelled) {
      chatForm.classList.remove("hidden");
      return;
    }
    if (durationMs < 400 || recordedChunks.length === 0) {
      chatForm.classList.remove("hidden");
      showToast(t().voiceTooShort);
      return;
    }
    recordedBlob = new Blob(recordedChunks, { type: mediaRecorder.mimeType || "audio/webm" });
    recordedUrl = URL.createObjectURL(recordedBlob);
    voiceReviewAudio.src = recordedUrl;
    voiceReviewBar.classList.remove("hidden");
  };

  chatForm.classList.add("hidden");
  voiceRecordingBar.classList.remove("hidden");
  recordingStartMs = Date.now();
  recTimer.textContent = "0:00";
  timerInterval = setInterval(() => {
    const elapsed = Math.floor((Date.now() - recordingStartMs) / 1000);
    recTimer.textContent = formatTimer(elapsed);
    if (elapsed >= 60 && mediaRecorder && mediaRecorder.state === "recording") {
      mediaRecorder.stop();
    }
  }, 250);
  mediaRecorder.start();
}

function stopRecording(cancel = false) {
  recordingCancelled = cancel;
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
  } else {
    cleanupStream();
    voiceRecordingBar.classList.add("hidden");
    chatForm.classList.remove("hidden");
  }
}

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    if (data.mode === "gemini") {
      runtimeDot.className = "runtime-dot live";
      const agentTag = data.agentic_verify_enabled ? "2-Agent Verified" : "Single-Pass";
      runtimeDot.title = `Gemini · ${data.model} (${agentTag})`;
      modeStatusText.textContent = `Live: ${data.model} (${agentTag}) · TTS: ${data.tts_mode}`;
    } else {
      runtimeDot.className = "runtime-dot";
      runtimeDot.title = "Mock Mode";
      modeStatusText.textContent = "Mock Mode · Browser voice fallback";
    }
  } catch {
    runtimeDot.className = "runtime-dot offline";
    runtimeDot.title = "Offline";
    modeStatusText.textContent = "Server offline";
  }
}

// Event listeners
menuBtn.addEventListener("click", () => {
  const hidden = optionsDrawer.classList.toggle("hidden");
  menuBtn.setAttribute("aria-expanded", String(!hidden));
});

inspectorToggle.addEventListener("change", () => {
  const hide = !inspectorToggle.checked;
  document.querySelectorAll(".inspector, .judge-trust-pill").forEach((el) => {
    el.classList.toggle("hidden", hide);
  });
});

document.querySelectorAll(".lang-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".lang-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentLang = btn.dataset.lang;
    applyUILanguage();
    if (!sessionState && chatStream.querySelectorAll(".msg-user").length === 0) {
      chatStream.innerHTML = "";
      addWelcome();
    }
  });
});

newChatBtn.addEventListener("click", () => {
  optionsDrawer.classList.add("hidden");
  menuBtn.setAttribute("aria-expanded", "false");
  resetChat();
});

toastRetryBtn.addEventListener("click", () => {
  if (lastFailedPayload) sendTurn(lastFailedPayload);
});

imageInput.addEventListener("change", () => {
  const file = imageInput.files && imageInput.files[0];
  if (!file) return;
  setSelectedImageFile(file);
});

if (sharedConfirmBtn) {
  sharedConfirmBtn.addEventListener("click", () => {
    hideSharedDraftBar();
    sendTurn();
  });
}

if (sharedDiscardBtn) {
  sharedDiscardBtn.addEventListener("click", () => {
    hideSharedDraftBar();
    messageInput.value = "";
    clearImage();
    updateComposerButtons();
  });
}

removeImageBtn.addEventListener("click", () => {
  clearImage();
  if (!messageInput.value.trim()) hideSharedDraftBar();
});
messageInput.addEventListener("input", () => {
  updateComposerButtons();
  if (sharedDraftBar && !sharedDraftBar.classList.contains("hidden")) {
    if (!messageInput.value.trim() && !selectedFile) {
      hideSharedDraftBar();
    } else if (sharedPiiNote) {
      const hasSensitive = hasSensitiveOtpOrAadhaar(messageInput.value);
      sharedPiiNote.textContent = hasSensitive ? t().sharedPiiWarn : "";
      sharedPiiNote.classList.toggle("hidden", !hasSensitive);
    }
  }
});

micBtn.addEventListener("click", startRecording);
recStopBtn.addEventListener("click", () => stopRecording(false));
recCancelBtn.addEventListener("click", () => stopRecording(true));
voiceDiscardBtn.addEventListener("click", clearVoiceNote);
voiceSendBtn.addEventListener("click", () => sendTurn({ audioBlobOverride: recordedBlob }));

document.querySelectorAll(".demo-chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    optionsDrawer.classList.add("hidden");
    menuBtn.setAttribute("aria-expanded", "false");
    const sampleId = chip.dataset.sample || undefined;
    sendTurn({
      textOverride: chip.dataset.text || "",
      sampleIdOverride: sampleId,
      sampleUrlOverride: sampleId ? `/static/demo_samples/${sampleId}.png` : undefined,
      sampleLabelOverride: sampleId ? chip.textContent.trim() : undefined,
    });
  });
});

chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendTurn();
});

messageInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    sendTurn();
  }
});

// PWA installation & Service Worker registration
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstallPrompt = e;
  syncPwaInstallUI();
});

window.addEventListener("appinstalled", () => {
  deferredInstallPrompt = null;
  pwaBannerDismissed = true;
  if (pwaGuideModal) pwaGuideModal.classList.add("hidden");
  syncPwaInstallUI();
  showToast(t().pwaInstalledToast, { durationMs: 5500 });
});

if (pwaInstallBtn) {
  pwaInstallBtn.addEventListener("click", triggerPwaInstall);
}
if (drawerInstallBtn) {
  drawerInstallBtn.addEventListener("click", triggerPwaInstall);
}
if (pwaDismissBtn) {
  pwaDismissBtn.addEventListener("click", () => {
    pwaBannerDismissed = true;
    try {
      sessionStorage.setItem("betag_pwa_dismissed", "1");
    } catch {
      // ignore storage restrictions
    }
    syncPwaInstallUI();
  });
}
if (pwaGuideCloseBtn && pwaGuideModal) {
  pwaGuideCloseBtn.addEventListener("click", () => pwaGuideModal.classList.add("hidden"));
  pwaGuideModal.addEventListener("click", (e) => {
    if (e.target === pwaGuideModal) pwaGuideModal.classList.add("hidden");
  });
}

try {
  pwaBannerDismissed = sessionStorage.getItem("betag_pwa_dismissed") === "1";
} catch {
  pwaBannerDismissed = false;
}

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});
  });
}

window.addEventListener("online", loadHealth);
window.addEventListener("offline", () => {
  runtimeDot.className = "runtime-dot offline";
  runtimeDot.title = "Offline";
  modeStatusText.textContent = "Offline";
});

// Init
applyUILanguage();
syncPwaInstallUI();
loadHealth();
addWelcome();
updateComposerButtons();
consumeIncomingShare();
