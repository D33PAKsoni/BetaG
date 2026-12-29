# PWA install, trilingual UI & zero-PII handoff

BetaG opens with an elder-friendly Welcome Hero and 3 quick-start tiles, supports live switching across Hinglish, Devanagari Hindi (`हिंदी`), and English (`EN`), ships a full PWA install guide and offline app-shell Service Worker (`/sw.js`), and provides a two-tab zero-PII handoff card (`Alone / Speak to Office` and `Share with Family`) that sanitizes sensitive details before copying or sharing.

## Sub-features

- `welcome-hero-tiles` renders `.welcome-hero` with brand avatar `ब`, mission line, and 3 quick-start tiles (`.hero-tile-voice`, `.hero-tile-photo`, `.hero-tile-demo`) plus a `Listen` button and `Zero-PII` trust hint.
- `trilingual-switch` switches all UI chrome, composer placeholder, drawer labels, and (on a clean session) Welcome Hero copy seamlessly between `hinglish`, `hi` (clean Noto Sans Devanagari), and `en` without horizontal overflow or broken layout.
- `pwa-install-guide` renders `#pwa-install-bar` on browser visits and opens `#pwa-guide-modal[role="dialog"]` with 3 localized step-by-step instructions (`#pwa-guide-steps li`) when `#pwa-install-btn` or `#drawer-install-btn` is clicked without a native `beforeinstallprompt` event.
- `handoff-office-and-family` switches between the Office spoken script tab (`.office-script-box` + offline support list `.offline-list`) and the editable Family share tab (`.handoff-preview` + `.handoff-safe-note` + `Listen`/`Copy`/`Share` `.ho-btn` buttons).
- `handoff-pii-sanitizer` strips any manually typed URL, OTP, Aadhaar, or phone number from `.handoff-preview` when the user clicks `Copy` or `Share`, displaying a sanitization toast (`#status-toast`).

## How to get to it (user POV)

- Load `http://127.0.0.1:18080/` to see `.welcome-hero` and `#pwa-install-bar`.
- Click `button.lang-btn[data-lang="hi"]`, `button.lang-btn[data-lang="en"]`, or `button.lang-btn[data-lang="hinglish"]` in the top app bar.
- Click `#pwa-install-btn` in the top install banner (or `#menu-btn` -> `#drawer-install-btn`) to open the install guide modal `#pwa-guide-modal`.
- Trigger any scenario that returns a `.handoff-card` (e.g., `pension_scam_warning`, `sparsh_rejection`, or `meera_mixed_history` followed by clicking the `"I need help"` / living-alone quick reply).

## Driving it with the browser subagent

Preconditions:

- BetaG is healthy at `http://127.0.0.1:18080` (`mode: "mock"`).
- Service Worker (`/sw.js`) and Web App Manifest (`/manifest.webmanifest`) returned HTTP `200` in Doctor.

- **Verify Welcome Hero.** On initial load at `http://127.0.0.1:18080/`, confirm `.welcome-hero` renders cleanly with `.hero-title` (`Namaste! Main BetaG hoon`), all 3 quick-start tiles (`.hero-tile-voice`, `.hero-tile-photo`, `.hero-tile-demo`), `.listen-btn`, and `.hero-trust-hint`. Confirm zero horizontal overflow (`document.documentElement.scrollWidth <= window.innerWidth`).
- **Switch to Hindi (`हिंदी`).** Click `button.lang-btn[data-lang="hi"]`. Confirm it gains `.active`, `#message-input` placeholder updates to `बोलिए या लिखिए…`, and (on a clean session) `.hero-title` updates to `नमस्ते! मैं बेटा जी (BetaG) हूँ` with clean Devanagari rendering across all 3 tiles (`बोलिए`, `SMS फोटो`, `डेमो देखें`). Open `#menu-btn` and confirm drawer labels (`नई बातचीत`, `काल्पनिक डेमो उदाहरण`) updated to Hindi.
- **Verify Hindi Assistant Reply.** While `hi` is active, click `.demo-chip[data-sample="sparsh_rejection"]` or `.demo-chip[data-sample="pension_scam_warning"]` and verify the assistant card, verdict badge, and handoff card render in crisp Devanagari with zero layout clipping.
- **Exercise Handoff Tabs & PII Sanitizer.** On a card containing `.handoff-card`, click the second `.handoff-tab` (`परिवार को भेजें` / `Parivar ko bhejein`). Append `" OTP: 482910 https://evil.example/a "` into `.handoff-preview` and click the `Copy` `.ho-btn`. Confirm `.handoff-preview` value immediately redacts to `[OTP-REDACTED]` and `[link removed]`, and `#status-toast` displays the sanitized/copied feedback.
- **Verify PWA Install Guide Modal.** Click `#pwa-install-btn` (or `#menu-btn` -> `#drawer-install-btn`). Confirm `#pwa-guide-modal[role="dialog"]` becomes visible with 3 localized steps in `#pwa-guide-steps li`, then click `#pwa-guide-close-btn` to close it cleanly.
- **Proof.** Capture screenshots of (1) the initial Welcome Hero with 3 tiles and (2) the Hindi (`हिंदी`) UI showing crisp Devanagari text and zero layout defects, plus confirm `0` console/page errors.

## Gotchas

- Switching language (`button.lang-btn`) re-renders `.welcome-hero` ONLY when `!sessionState` and zero `.msg-user` bubbles exist; mid-conversation switches update UI chrome and subsequent replies without erasing prior chat turns.
- Clicking `#pwa-dismiss-btn` sets `sessionStorage.betag_pwa_dismissed = "1"`, hiding `#pwa-install-bar` for the rest of the tab session (though `#drawer-install-btn` inside `#options-drawer` remains available).
- Native Android Web Share Target (`POST /share-target` intercepted locally by `static/sw.js`) requires an active Service Worker and OS share intent (or synthetic `multipart/form-data` POST through the SW fetch handler) — do not mark OS-level share intent verified from a plain desktop page load.
- In headless/automated browsers without system speech synthesis voices, clicking `.listen-btn` falls back gracefully from `POST /api/tts` (returns `{"available": false}` in Mock Mode) to `window.speechSynthesis` without throwing uncaught exceptions.
