# Orthogonal scam interlock

The orthogonal scam interlock guarantees that coercive pension phishing messages (asking for OTP/PIN, `.apk` or remote-access installs, UPI fees, or urgent shortened links) always trigger a high-contrast crimson Scam Alarm strip and bold STOP action shield — overriding any fake "Accepted!" claim so an elder never sees a green approval badge.

## Sub-features

- `scam-alarm-strip` renders `.scam-alarm-strip[role="alert"]` at the top of `.msg-assistant-scam` with shield emblem and high-risk title (`KHATRE KA ALERT · RUK JAIYE` / `SCAM ALERT · STOP & DO NOT ACT`).
- `scam-status-override` forces `.status-badge.badge-SUSPICIOUS_UNVERIFIED` even if the SMS claims approval or acceptance.
- `scam-warning-signals` displays `.warning-banner` listing each detected warning cue and an objective disclaimer.
- `scam-action-shield` displays `.scam-action-shield` (`STOP · OTP / PIN / APK MAT BHEJEIN · LINK MAT KHOLEIN`).
- `scam-safe-handoff` opens `.handoff-card` on the Office / Alone tab by default (`safety_priority === "WARNING_FIRST"`) with unsafe links stripped and Cyber Helpline `1930` guidance.

## How to get to it (user POV)

- Open **Menu** (`#menu-btn`) or click `.hero-tile-demo`, then click the warning-styled demo chip `Suspicious SMS (OTP + APK + urgency)` (`.demo-chip[data-sample="pension_scam_warning"]`).
- Paste a coercive scam SMS containing an OTP demand, `.apk` install prompt, shortened URL (`bit.ly/...`), or urgent pension-stoppage threat into `#message-input` and click `#send-btn`.

## Driving it with the browser subagent

Preconditions:

- BetaG is healthy at `http://127.0.0.1:18080` (`mode: "mock"`).
- Start from a clean chat (or click `#menu-btn` -> `#new-chat-btn`) so the scam card is unobstructed and clearly visible.

- **Trigger Scam Demo Chip.** Click `#menu-btn`, then click `.demo-chip[data-sample="pension_scam_warning"]` (text: `Suspicious SMS (OTP + APK + urgency)`). A `.msg-user` bubble appears showing the attached sample thumbnail and `Fictional sample` tag.
- **Verify Crimson Alarm Strip.** Wait for the new `.msg-assistant.msg-assistant-scam` card. Confirm `.scam-alarm-strip[role="alert"]` is visible at the top of the card with `.scam-shield-emblem` and `.scam-alarm-title` (`KHATRE KA ALERT · RUK JAIYE` in Hinglish, `खतरे का अलर्ट · रुक जाइए` in Hindi, `SCAM ALERT · STOP & DO NOT ACT` in English).
- **Verify Verdict Override & Warning List.** Confirm `.status-badge.badge-SUSPICIOUS_UNVERIFIED` is rendered (and NO `.badge-EVIDENCE_SHOWS_ACCEPTED` exists on the card). Confirm `.warning-banner` renders with `.warning-head`, bulleted signal items inside `.warning-banner ul li`, and `.warning-disclaimer`.
- **Verify Bold Action Shield.** Confirm `.scam-action-shield` renders below `.warning-banner` with the `block` icon and explicit STOP instruction against OTP, PIN, APK, and links.
- **Verify Handoff Safety Default.** Confirm `.handoff-card` is present and starts on the first tab (`Akele / Office se baat` / `Alone / Speak to Office`), and switching to the second tab (`Parivar ko bhejein` / `Share with Family`) shows `.handoff-preview` with zero raw URLs, OTP digits, or IDs.
- **Proof.** Capture a screenshot displaying `.scam-alarm-strip`, `.badge-SUSPICIOUS_UNVERIFIED`, `.warning-banner`, and `.scam-action-shield` together, and confirm `0` console/page errors.

## Gotchas

- High-risk scam messages are intentionally excluded from the multi-turn certificate history ledger (`app/ledger.py`), so running the scam chip after `A1`/`A2` must NOT corrupt or overwrite prior legitimate certificate records.
- Benign bank advisories like `"Never share your OTP with anyone"` must NOT trigger `.scam-alarm-strip`; only coercive demands (`asks_for_otp_or_pin`, `.apk`, remote apps, payment demands, or urgent links) escalate to `HIGH_WARNING`.
- When testing custom pasted scam text containing raw links or OTP digits, remember that `addUserBubble` runs `sanitizeShareText` on the echoed `.msg-user` bubble, replacing links with `[link removed]` and OTP digits with `[OTP-REDACTED]` while still sending the message to `/api/chat` for detection.
- Always verify `.msg-assistant-scam` rendered height visually (screenshot / bounding box > 200px) in a multi-turn `.chat-stream`, not just DOM `.isVisible()`: a flex item with `overflow: hidden` and missing `flex-shrink: 0` can collapse vertically while its children still report visible in DOM checks.
