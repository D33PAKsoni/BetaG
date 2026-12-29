"""Pydantic schemas for BetaG's multi-turn ledger, decision engine, timeline, and API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

StatusType = Literal[
    "ACCEPTED",
    "PRAMAAN_ID_GENERATED",
    "REJECTED",
    "PENDING",
    "UNKNOWN",
]

SourceKind = Literal[
    "OFFICIAL_MESSAGE_OR_DOCUMENT",
    "QUOTED_MESSAGE",
    "USER_RECOLLECTION",
    "QUESTION_OR_CONVERSATION",
    "NON_PENSION_MESSAGE",
    "UNKNOWN",
]

TimestampPrecision = Literal["FULL_DATE", "YEAR_ONLY", "NONE"]

EvidenceQuality = Literal["CLEAR", "PARTIAL", "BLURRY", "NONE"]

VerdictType = Literal[
    "EVIDENCE_SHOWS_ACCEPTED",
    "NOT_YET_CONFIRMED",
    "ACTION_NEEDED",
    "NEED_MORE_INFO",
]

DisplayStatusType = Literal[
    "EVIDENCE_SHOWS_ACCEPTED",
    "NOT_YET_CONFIRMED",
    "ACTION_NEEDED",
    "NEED_MORE_INFO",
    "SUSPICIOUS_UNVERIFIED",
]

LinkageStatus = Literal[
    "LINKED",
    "DIFFERENT_SUBMISSIONS",
    "UNLINKED_UNCERTAIN",
    "SINGLE_OR_NONE",
]

WarningLevel = Literal["NONE", "CAUTION", "HIGH_WARNING"]

SafetyPriority = Literal["NORMAL", "WARNING_FIRST"]

UserSituation = Literal["STANDARD", "LIVES_ALONE_OR_NO_PDF", "NO_MORE_EVIDENCE"]

LanguageCode = Literal["hi", "hinglish", "en"]

VerificationStatus = Literal[
    "verified_clean",
    "verified_corrected",
    "skipped_low_risk",
    "fallback_single_pass",
    "disabled",
    "mock_deterministic",
]


class EvidenceItem(BaseModel):
    """A single item extracted from user-shared message, audio, or screenshot.

    Defaults are deliberately CONSERVATIVE so an incomplete extraction can never
    accidentally pass as official pension evidence.
    """

    date_str: Optional[str] = Field(
        default=None,
        description="Date string exactly as shown in the message (e.g., '08 Nov 2025').",
    )
    year: Optional[int] = Field(
        default=None,
        description="4-digit year if identifiable from date_str or message text.",
    )
    timestamp_precision: TimestampPrecision = Field(
        default="NONE",
        description="Precision of timestamp: FULL_DATE, YEAR_ONLY, or NONE.",
    )
    pramaan_id: Optional[str] = Field(
        default=None,
        description="Pramaan ID / DLC reference ID if shown (fingerprinted internally, masked before display).",
    )
    agency: Optional[str] = Field(
        default=None,
        description="Pension disbursing agency / bank / portal mentioned (e.g., Central Bank CPPC, SPARSH, SAMPANN, SBI, IPPB).",
    )
    raw_status_phrase: Optional[str] = Field(
        default=None,
        description="Short exact phrase reporting the status (e.g., 'Pramaan ID generated', 'ACCEPTED by CPPC').",
    )
    status_type: StatusType = Field(
        default="UNKNOWN",
        description="Normalized status type reported by this single message.",
    )
    source_kind: SourceKind = Field(
        default="UNKNOWN",
        description=(
            "Whether this item comes from an official SMS/document/screenshot, a quoted message, "
            "a user's own recollection, a conversational question/statement, or a non-pension message."
        ),
    )
    is_pension_related: bool = Field(
        default=False,
        description="True ONLY if this message relates to Jeevan Pramaan / Digital Life Certificate / pension.",
    )
    rejection_reason: Optional[str] = Field(
        default=None,
        description="Reported rejection reason if status_type is REJECTED.",
    )
    urls: list[str] = Field(
        default_factory=list,
        description="Any URLs or web links present in this message.",
    )
    asks_for_otp_or_pin: bool = Field(
        default=False,
        description="True ONLY if the message asks/demands the user to share or enter an OTP, PIN, MPIN, CVV, or password.",
    )
    asks_for_apk_or_remote_app: bool = Field(
        default=False,
        description="True if message tells user to download/install an APK or remote-access app (AnyDesk, TeamViewer, etc.).",
    )
    asks_for_payment: bool = Field(
        default=False,
        description="True if message demands an online fee/payment/UPI transfer to unlock, verify, or prevent stopping a pension.",
    )
    urgent_threat: bool = Field(
        default=False,
        description="True if message uses coercive urgency (e.g., 'pension will STOP in 2 hours', 'blocked immediately').",
    )
    source_excerpt: Optional[str] = Field(
        default=None,
        description="Brief excerpt of the message text supporting this extracted item.",
    )


class ExtractionPayload(BaseModel):
    """Subset schema sent to Gemini structured output (mode/model added server-side)."""

    user_intent: Literal[
        "CHECK_STATUS",
        "FOLLOW_UP_ANSWER",
        "GENERAL_HELP",
        "OTHER",
    ] = "CHECK_STATUS"
    user_language: LanguageCode = "hinglish"
    evidence_quality: EvidenceQuality = "NONE"
    same_submission_uncertain: bool = False
    follow_up_answer_has_more_evidence: Optional[bool] = None
    audio_transcript: Optional[str] = Field(
        default=None,
        description="Concise transcript of the user's spoken voice note, if audio was attached.",
    )
    user_cannot_open_portal_or_pdf: bool = Field(
        default=False,
        description="True if user says they cannot open a PDF, portal, link, or app.",
    )
    user_lives_alone_or_no_family_nearby: bool = Field(
        default=False,
        description="True if user says they live alone or do not have a family member available to help.",
    )
    non_pension_topic_detected: bool = Field(
        default=False,
        description="True if the message is clearly about a non-pension topic (e.g., loan, shopping, delivery).",
    )
    items: list[EvidenceItem] = Field(default_factory=list)


class VerificationAuditPayload(BaseModel):
    """Structured output returned by Agent 2 (Verifier / Safety Critic Agent)."""

    audit_passed: bool = Field(
        default=True,
        description="True ONLY if Agent 1's extraction is completely faithful to the raw input with zero false approvals, date errors, or missed scam signals.",
    )
    issues_found: list[str] = Field(
        default_factory=list,
        description="Short, PII-free descriptions of any inaccuracies corrected by the verifier (empty if audit_passed=True).",
    )
    corrected_payload: ExtractionPayload = Field(
        description="Final verified ExtractionPayload (identical to draft if audit_passed=True, or corrected if issues were found)."
    )


class AgenticCheckSummary(BaseModel):
    """Transparent summary of the multi-layer AI + deterministic check pipeline."""

    architecture: Literal["two_agent_plus_deterministic_engine", "mock_plus_deterministic_engine"] = (
        "mock_plus_deterministic_engine"
    )
    verifier_invoked: bool = False
    verification_status: VerificationStatus = "mock_deterministic"
    trigger_reasons: list[str] = Field(default_factory=list)
    issues_corrected: list[str] = Field(default_factory=list)
    layers_applied: list[str] = Field(default_factory=list)


class ExtractionResult(ExtractionPayload):
    """Full extraction result including runtime provenance and agentic audit metadata."""

    extraction_mode: Literal["gemini", "mock"] = "mock"
    model_used: Optional[str] = None
    audio_received: bool = False
    audio_understood: bool = False
    verifier_invoked: bool = False
    verification_status: VerificationStatus = "mock_deterministic"
    verifier_trigger_reasons: list[str] = Field(default_factory=list)
    verifier_issues_corrected: list[str] = Field(default_factory=list)


class LedgerRecord(BaseModel):
    """Bounded, PII-masked record kept inside an HMAC-signed ephemeral session token."""

    turn_added: int = 1
    date_str: Optional[str] = None
    year: Optional[int] = None
    timestamp_precision: TimestampPrecision = "NONE"
    id_fingerprint: Optional[str] = None
    pramaan_id_masked: Optional[str] = None
    agency: Optional[str] = None
    raw_status_phrase_masked: Optional[str] = None
    status_type: StatusType = "UNKNOWN"
    source_kind: SourceKind = "UNKNOWN"
    is_pension_related: bool = False
    evidence_quality: EvidenceQuality = "NONE"
    rejection_reason_masked: Optional[str] = None
    urls_sanitized: list[str] = Field(default_factory=list)
    asks_for_otp_or_pin: bool = False
    asks_for_apk_or_remote_app: bool = False
    asks_for_payment: bool = False
    urgent_threat: bool = False
    source_excerpt_masked: Optional[str] = None


class TimelineEntry(BaseModel):
    """Data-driven, elder-friendly timeline entry generated from reconciled evidence."""

    date_label: str
    role_label: str
    status_label: str
    tone: Literal["accepted", "unconfirmed", "rejected", "unclear"]
    agency: Optional[str] = None
    pramaan_id_masked: Optional[str] = None
    excerpt_snippet: Optional[str] = None


class QuickReply(BaseModel):
    """Contextual one-tap action chip appropriate for the current turn."""

    id: str
    label: str
    action: Literal["open_photo", "send_text", "open_help"]
    payload_text: Optional[str] = None


class PensionStatusFinding(BaseModel):
    """Independent deterministic finding about pension / Jeevan Pramaan status."""

    verdict: VerdictType
    confidence_note: str
    latest_item_summary: Optional[str] = None
    previous_item_summary: Optional[str] = None
    linkage_status: LinkageStatus = "SINGLE_OR_NONE"
    reason_codes: list[str] = Field(default_factory=list)
    rule_trace: list[str] = Field(default_factory=list)


class WarningSignsFinding(BaseModel):
    """Independent deterministic finding about suspicious message warning signs."""

    level: WarningLevel = "NONE"
    signals: list[str] = Field(default_factory=list)
    carried_forward: bool = False
    disclaimer: str = (
        "BetaG highlights common warning signs only. It cannot definitively "
        "authenticate a message or guarantee protection from fraud."
    )


class DecisionResult(BaseModel):
    """Combined deterministic evaluation with separate status and warning findings."""

    pension_status: PensionStatusFinding
    warning_signs: WarningSignsFinding
    display_status: DisplayStatusType = "NEED_MORE_INFO"
    safety_priority: SafetyPriority = "NORMAL"
    user_situation: UserSituation = "STANDARD"
    known_agencies: list[str] = Field(default_factory=list)
    reconciled_item_count: int = 0
    has_established_pramaan_id: bool = False
    has_established_rejection: bool = False
    timeline: list[TimelineEntry] = Field(default_factory=list)
    needs_clarification: bool = False
    follow_up_key: Optional[str] = None


class HandoffPack(BaseModel):
    """User-controlled, privacy-safe handoff & direct-help content (zero raw IDs/OTPs/URLs)."""

    trusted_person_message: str
    office_spoken_script: str
    agency_guidance: str
    offline_support_options: list[str] = Field(default_factory=list)


class MaskedEvidenceItem(BaseModel):
    """PII-masked, URL-sanitized evidence item safe for UI and Evidence Inspector."""

    date_str: Optional[str] = None
    year: Optional[int] = None
    timestamp_precision: TimestampPrecision = "NONE"
    pramaan_id_masked: Optional[str] = None
    agency: Optional[str] = None
    raw_status_phrase: Optional[str] = None
    status_type: StatusType = "UNKNOWN"
    source_kind: SourceKind = "UNKNOWN"
    is_pension_related: bool = False
    rejection_reason: Optional[str] = None
    urls: list[str] = Field(default_factory=list)
    warning_flags: list[str] = Field(default_factory=list)
    source_excerpt_masked: Optional[str] = None


class SessionState(BaseModel):
    """Bounded client-side session state (authoritative state lives inside signed session_token)."""

    session_token: Optional[str] = None
    turn_count: int = 0
    recent_turns: list[dict[str, str]] = Field(default_factory=list)
    last_verdict: Optional[VerdictType] = None
    last_warning_level: WarningLevel = "NONE"
    last_warning_signals: list[str] = Field(default_factory=list)
    last_linkage_status: Optional[LinkageStatus] = None
    last_pramaan_id_masked: Optional[str] = None
    last_agency: Optional[str] = None
    last_known_agencies: list[str] = Field(default_factory=list)
    last_rejection_reason: Optional[str] = None
    last_follow_up_key: Optional[str] = None
    last_user_lives_alone: bool = False
    reconciled_item_count: int = 0
    last_items_masked: list[MaskedEvidenceItem] = Field(default_factory=list)


class ChatResponse(BaseModel):
    """Response returned by POST /api/chat."""

    assistant_message: str
    spoken_text: str
    follow_up_question: Optional[str] = None
    next_step: Optional[str] = None
    timeline: list[TimelineEntry] = Field(default_factory=list)
    quick_replies: list[QuickReply] = Field(default_factory=list)
    handoff: Optional[HandoffPack] = None
    decision: DecisionResult
    evidence_summary_masked: list[MaskedEvidenceItem] = Field(default_factory=list)
    session_state: SessionState
    mode: Literal["gemini", "mock"]
    model_used: Optional[str] = None
    agentic_check: AgenticCheckSummary = Field(default_factory=AgenticCheckSummary)
    audio_transcript_masked: Optional[str] = None
    audio_notice: Optional[str] = None
    privacy_note: str = (
        "BetaG does not store your conversation on a server, though configured AI "
        "services process what you share. Please use fictional examples and never share OTPs or PINs."
    )
    sample_label: Optional[str] = None


class TTSRequest(BaseModel):
    """Payload for POST /api/tts."""

    text: str
    language: LanguageCode = "hinglish"
