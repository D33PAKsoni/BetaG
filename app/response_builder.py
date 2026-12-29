"""Deterministic, language-consistent response, QuickReply & Handoff builder for BetaG.

ZERO LLM calls here — every reply, spoken sentence, quick reply, and handoff message
is driven strictly by DecisionResult so:
1. Full Hindi (Devanagari), Hinglish, and English parity across ALL user-facing text.
2. Zero unsupported claims in handoff messages (never claims a Pramaan ID exists or a
   certificate was rejected unless established by verified evidence).
3. Suspicious messages with WARNING_FIRST never tell the user to trust an acceptance
   claim or resubmit based solely on the suspicious SMS.
4. Living-alone responses stay faithful to the actual underlying verdict
   (no evidence / accepted / rejected / unconfirmed).
"""

from __future__ import annotations

from typing import Optional

from app.pii_masker import assert_safe_for_sharing
from app.schemas import (
    DecisionResult,
    ExtractionResult,
    HandoffPack,
    LanguageCode,
    QuickReply,
    SessionState,
)


def _agency_guidance(known_agencies: list[str], language: LanguageCode) -> str:
    safe_agencies = [
        assert_safe_for_sharing(a, strip_urls=True)
        for a in known_agencies
        if a and assert_safe_for_sharing(a, strip_urls=True)
    ]
    known_text = ", ".join(safe_agencies) if safe_agencies else None
    if language == "hi":
        if known_text:
            return (
                f"पहले के मैसेज में '{known_text}' लिखा था। अगर यही आपकी पेंशन एजेंसी है तो उनसे पुष्टि करें — "
                "लेकिन जिस बैंक में पैसा आता है वह हमेशा अंतिम फैसला करने वाली संस्था नहीं होती "
                "(रक्षा के लिए SPARSH, दूरसंचार के लिए SAMPANN, राज्य कोषागार/Treasury, पोस्ट ऑफिस या EPFO)।"
            )
        return (
            "जिस बैंक में पेंशन आती है वह हमेशा अंतिम फैसला करने वाली संस्था नहीं होती। "
            "अपनी पेंशन एजेंसी (बैंक CPPC, रक्षा के लिए SPARSH, दूरसंचार के लिए SAMPANN, Treasury, पोस्ट ऑफिस या EPFO) से स्टेटस पूछें।"
        )
    if language == "en":
        if known_text:
            return (
                f"Your earlier message mentioned {known_text}. If that is still your Pension Disbursing Agency, you can check with them — "
                "note that the bank where pension arrives is not always the deciding authority "
                "(Defence uses SPARSH, Telecom uses SAMPANN, plus State Treasuries, Post Office, or EPFO)."
            )
        return (
            "The bank where your pension arrives is not always the deciding authority. "
            "Confirm which office handles your pension — Bank CPPC, SPARSH (Defence), SAMPANN (Telecom), State Treasury, Post Office, or EPFO."
        )
    if known_text:
        return (
            f"Pichle message mein '{known_text}' likha tha. Agar wahi office aapki pension sambhalta hai toh unse pooch sakti hain — "
            "lekin jis bank mein paisa aata hai woh hamesha final authority nahi hota "
            "(Defence ke liye SPARSH, Telecom ke liye SAMPANN, State Treasury, Post Office ya EPFO ho sakta hai)."
        )
    return (
        "Jis bank mein pension aati hai woh hamesha final authority nahi hota. "
        "Pehle confirm karein ki aapki agency kaun si hai — Bank CPPC, SPARSH (Defence), SAMPANN (Telecom), State Treasury, Post Office ya EPFO."
    )


def _offline_options(language: LanguageCode) -> list[str]:
    if language == "hi":
        return [
            "अपनी पेंशन एजेंसी / बैंक शाखा या नज़दीकी CSC जाकर स्टेटस पूछें।",
            "बाहर जाना मुश्किल हो तो IPPB पोस्टमैन या बैंक डोरस्टेप सेवा के बारे में पूछें।",
            "आधिकारिक Jeevan Pramaan हेल्पडेस्क: 0120-3076200।",
            "वरिष्ठ नागरिक हेल्पलाइन (Elderline): 14567 (टोल-फ्री)।",
        ]
    if language == "en":
        return [
            "Visit your Pension Disbursing Agency branch or a nearby Common Service Centre (CSC).",
            "Ask about IPPB postman or bank doorstep service if travelling is difficult.",
            "Official Jeevan Pramaan Helpdesk: 0120-3076200.",
            "Elderline (Senior Citizen Helpline): 14567 (toll-free).",
        ]
    return [
        "Apni Pension Disbursing Agency / bank branch ya nazdeeki CSC jaakar status check karwayein.",
        "Bahar jaana mushkil ho toh IPPB postman ya bank doorstep service ke baare mein poochein.",
        "Official Jeevan Pramaan Helpdesk: 0120-3076200.",
        "Elderline (Senior Citizen Helpline): 14567 (toll-free).",
    ]


def _build_handoff(decision: DecisionResult, language: LanguageCode) -> Optional[HandoffPack]:
    verdict = decision.pension_status.verdict
    safety = decision.safety_priority
    has_id = decision.has_established_pramaan_id
    has_rej = decision.has_established_rejection
    has_evidence = decision.reconciled_item_count > 0

    # Suspicious message handoff — never claims accepted or rejected!
    if safety == "WARNING_FIRST":
        if language == "hi":
            trusted = "नमस्ते, मुझे पेंशन से जुड़ा एक संदिग्ध मैसेज आया है जिसमें लिंक या OTP माँगा जा रहा है। क्या आप आधिकारिक तरीके से सही स्टेटस देखने में मेरी मदद कर सकते हैं?"
            office = "नमस्ते, मुझे पेंशन से जुड़ा एक संदिग्ध SMS मिला है। कृपया मेरे असली जीवन प्रमाण स्टेटस की जाँच कर दीजिए।"
        elif language == "en":
            trusted = "Hello, I received a suspicious message about my pension asking for links or an OTP. Could you help me check my real status through an official channel?"
            office = "Hello, I received a suspicious SMS about my pension. Please help me verify my actual Life Certificate status."
        else:
            trusted = "Namaste, mujhe pension se juda ek suspicious message aaya hai jismein link ya OTP maanga ja raha hai. Kya aap official tarike se sahi status check karne mein madad kar sakte hain?"
            office = "Namaste, mujhe ek sandigdh SMS aaya hai. Kripya mere asli Life Certificate status ki jaanch kar dijiye."
        return HandoffPack(
            trusted_person_message=assert_safe_for_sharing(trusted, strip_urls=True),
            office_spoken_script=assert_safe_for_sharing(office, strip_urls=True),
            agency_guidance=_agency_guidance(decision.known_agencies, language),
            offline_support_options=_offline_options(language),
        )

    # Fresh chat / no evidence yet — NEVER claim Pramaan ID generated or rejected!
    if not has_evidence:
        if language == "hi":
            trusted = "नमस्ते, क्या आप मेरा Jeevan Pramaan (Life Certificate) स्टेटस देखने में मेरी मदद कर सकते हैं? मुझे पोर्टल या PDF खोलना नहीं आ रहा।"
            office = "नमस्ते, कृपया जाँच कर बता दीजिए कि मेरा इस साल का Jeevan Pramaan (Life Certificate) जमा और स्वीकार हुआ है या नहीं।"
        elif language == "en":
            trusted = "Hello, could you help me check my Jeevan Pramaan (Life Certificate) status? I'm not able to open the portal or PDF myself."
            office = "Hello, please check and tell me whether my Jeevan Pramaan (Life Certificate) for this year has been received and accepted."
        else:
            trusted = "Namaste, kya aap mera Jeevan Pramaan (Life Certificate) status check karne mein madad kar sakte hain? Mujhe portal ya PDF kholna nahi aa raha."
            office = "Namaste, kripya check karke bata dijiye ki mera is saal ka Jeevan Pramaan jama aur accept hua hai ya nahi."
        return HandoffPack(
            trusted_person_message=assert_safe_for_sharing(trusted, strip_urls=True),
            office_spoken_script=assert_safe_for_sharing(office, strip_urls=True),
            agency_guidance=_agency_guidance(decision.known_agencies, language),
            offline_support_options=_offline_options(language),
        )

    # Genuine rejection established
    if verdict == "ACTION_NEEDED" and has_rej:
        if language == "hi":
            trusted = "नमस्ते, मेरे Jeevan Pramaan मैसेज में रिजेक्शन दिख रहा है। क्या आप मेरी सही पेंशन एजेंसी जाँचकर नया सर्टिफिकेट बनवाने में मदद कर सकते हैं?"
            office = "नमस्ते, मेरे Life Certificate में रिजेक्शन दिख रहा है। कृपया मेरी सही एजेंसी और PPO विवरण बता दीजिए ताकि मैं नया सर्टिफिकेट जमा कर सकूँ।"
        elif language == "en":
            trusted = "Hello, my Jeevan Pramaan message shows a rejection. Could you help me confirm my correct pension agency and submit a fresh certificate?"
            office = "Hello, my Life Certificate shows rejected. Please confirm my correct disbursing agency and PPO details so I can submit a new certificate."
        else:
            trusted = "Namaste, mere Jeevan Pramaan message mein rejection dikh raha hai. Kya aap sahi agency check karke naya certificate banwane mein madad kar sakte hain?"
            office = "Namaste, mera Life Certificate reject dikh raha hai. Kripya sahi pension agency aur PPO details confirm kar dijiye taaki main naya certificate jama kar sakoon."
        return HandoffPack(
            trusted_person_message=assert_safe_for_sharing(trusted, strip_urls=True),
            office_spoken_script=assert_safe_for_sharing(office, strip_urls=True),
            agency_guidance=_agency_guidance(decision.known_agencies, language),
            offline_support_options=_offline_options(language),
        )

    # Accepted established — calm optional confirmation only
    if verdict == "EVIDENCE_SHOWS_ACCEPTED":
        if language == "hi":
            trusted = "नमस्ते, मेरे मैसेज में Life Certificate स्वीकार (Accepted) दिख रहा है। क्या आप एक बार इसे मेरे रिकॉर्ड के लिए देख सकते हैं?"
            office = "नमस्ते, मेरे SMS में Life Certificate स्वीकार दिख रहा है। बस तसल्ली के लिए पुष्टि कर दीजिए कि सब ठीक है।"
        elif language == "en":
            trusted = "Hello, my message says my Life Certificate was accepted. Could you double-check it once for my peace of mind?"
            office = "Hello, my SMS shows my Life Certificate as accepted. Could you quickly confirm everything is updated on your side?"
        else:
            trusted = "Namaste, mere message mein Life Certificate Accepted dikh raha hai. Kya aap tasalli ke liye ek baar dekh sakte hain?"
            office = "Namaste, mere SMS mein Life Certificate Accepted dikh raha hai. Bas tasalli ke liye confirm kar dijiye ki sab theek hai."
        return HandoffPack(
            trusted_person_message=assert_safe_for_sharing(trusted, strip_urls=True),
            office_spoken_script=assert_safe_for_sharing(office, strip_urls=True),
            agency_guidance=_agency_guidance(decision.known_agencies, language),
            offline_support_options=_offline_options(language),
        )

    # NOT_YET_CONFIRMED — mention Pramaan ID ONLY if actually established!
    if has_id:
        if language == "hi":
            trusted = "नमस्ते, मैंने अपना नया Jeevan Pramaan बनवाया है। Pramaan ID मिल गई है, लेकिन मंज़ूरी पक्की नहीं हुई है। क्या आप स्टेटस देखने में मदद कर सकते हैं?"
            office = "नमस्ते, मैंने अपना नया Jeevan Pramaan जमा किया है और Pramaan ID मिल गई है। कृपया जाँचकर बता दीजिए कि यह स्वीकार हुआ है या नहीं।"
        elif language == "en":
            trusted = "Hello, I submitted my Jeevan Pramaan and have a Pramaan ID, but acceptance is not yet confirmed. Could you help me check the status?"
            office = "Hello, I submitted my Jeevan Pramaan and received a Pramaan ID. Please check whether my Life Certificate has been accepted."
        else:
            trusted = "Namaste, maine apna naya Jeevan Pramaan banwaya hai. Pramaan ID mil gayi hai, lekin acceptance confirm nahi hui hai. Kya aap status check karne mein madad kar sakte hain?"
            office = "Namaste, maine apna naya Jeevan Pramaan jama kiya hai aur Pramaan ID mil gayi hai. Kripya check karke bata dijiye ki mera Life Certificate accept hua hai ya nahi."
    else:
        if language == "hi":
            trusted = "नमस्ते, मेरे Jeevan Pramaan मैसेज से मंज़ूरी अभी साफ़ नहीं है। क्या आप आधिकारिक पोर्टल या एजेंसी से स्टेटस देखने में मदद कर सकते हैं?"
            office = "नमस्ते, कृपया जाँचकर बता दीजिए कि मेरा नवीनतम Jeevan Pramaan स्वीकार हुआ है या नहीं।"
        elif language == "en":
            trusted = "Hello, my Jeevan Pramaan message does not clearly confirm acceptance yet. Could you help me check the status officially?"
            office = "Hello, please check and tell me whether my latest Jeevan Pramaan has been accepted."
        else:
            trusted = "Namaste, mere Jeevan Pramaan message se manzoori abhi saaf nahi hai. Kya aap official portal ya agency se status check karne mein madad kar sakte hain?"
            office = "Namaste, kripya check karke bata dijiye ki mera latest Jeevan Pramaan accept hua hai ya nahi."

    return HandoffPack(
        trusted_person_message=assert_safe_for_sharing(trusted, strip_urls=True),
        office_spoken_script=assert_safe_for_sharing(office, strip_urls=True),
        agency_guidance=_agency_guidance(decision.known_agencies, language),
        offline_support_options=_offline_options(language),
    )


def _quick_replies(decision: DecisionResult, language: LanguageCode, has_handoff: bool) -> list[QuickReply]:
    fu = decision.follow_up_key
    no_more_text = {
        "hi": "नहीं, बस यही है",
        "hinglish": "Nahi, bas yahi hai",
        "en": "No, this is all I have",
    }[language]
    photo_lbl = {
        "hi": "📷 हाँ, फोटो भेजती हूँ",
        "hinglish": "📷 Haan, photo bhejta hoon",
        "en": "📷 Yes, attach a photo",
    }[language]
    help_lbl = {
        "hi": "मुझे मदद चाहिए",
        "hinglish": "Mujhe madad chahiye",
        "en": "I need help",
    }[language]
    help_text = {
        "hi": "नहीं, मैं अकेली रहती हूँ और मुझे PDF खोलना नहीं आता।",
        "hinglish": "Nahi beta, main akeli rehti hoon. Mujhe PDF kholna nahi aata.",
        "en": "I live alone and cannot open the PDF.",
    }[language]
    open_card_lbl = {
        "hi": "📞 मदद के विकल्प देखें",
        "hinglish": "📞 Madad ke options dekhein",
        "en": "📞 See help options",
    }[language]

    if decision.safety_priority == "WARNING_FIRST":
        return [
            QuickReply(id="open_help", label=open_card_lbl, action="open_help"),
            QuickReply(id="photo_real", label=photo_lbl, action="open_photo"),
        ]

    if fu in {"ask_for_evidence", "ask_for_official_message", "ask_for_clearer_photo", "explain_pension_scope"}:
        return [
            QuickReply(id="photo", label=photo_lbl, action="open_photo"),
            QuickReply(id="need_help", label=help_lbl, action="send_text", payload_text=help_text),
        ]

    if fu in {"ask_for_new_certificate_or_bank_sms", "clarify_which_submission", "clarify_conflicting_messages"}:
        return [
            QuickReply(id="photo", label=photo_lbl, action="open_photo"),
            QuickReply(id="no_more", label=no_more_text, action="send_text", payload_text=no_more_text),
            QuickReply(id="need_help", label=help_lbl, action="send_text", payload_text=help_text),
        ]

    if has_handoff:
        return [QuickReply(id="open_help", label=open_card_lbl, action="open_help")]
    return []


def build_response(
    decision: DecisionResult,
    extraction: ExtractionResult,
    language: LanguageCode,
    prior_state: Optional[SessionState] = None,
    has_custom_image_in_mock: bool = False,
) -> tuple[str, str, Optional[str], Optional[str], Optional[HandoffPack], list[QuickReply]]:
    """Return (assistant_message, spoken_text, follow_up_question, next_step, handoff, quick_replies)."""
    lang = language
    status = decision.pension_status
    verdict = status.verdict
    key = decision.follow_up_key
    reasons = set(status.reason_codes)

    if has_custom_image_in_mock:
        if lang == "hi":
            msg = "अभी मैं डेमो (Mock) मोड में हूँ, इसलिए यह नई फोटो सीधे नहीं पढ़ पा रहा हूँ। कृपया मैसेज की लाइन नीचे लिखकर भेजें।"
            fu = "क्या आप मैसेज की मुख्य लाइन टाइप कर सकती हैं?"
            ns = "Live Gemini API key जुड़ने पर मैं फोटो और आवाज़ सीधे समझ सकूँगा।"
        elif lang == "en":
            msg = "I'm currently in Demo (Mock) Mode, so I cannot read a custom uploaded image directly. Please type or paste the SMS text below."
            fu = "Could you paste the main line from the message?"
            ns = "With a live Gemini API key, BetaG will read photos and voice notes directly."
        else:
            msg = "Abhi main Demo (Mock) Mode mein hoon, isliye yeh nayi photo seedhe nahi padh pa raha hoon. Kripya SMS ki line neeche likh dein."
            fu = "Kya aap message ki main line type kar sakti hain?"
            ns = "Live Gemini API key connect hone par main photo aur voice note seedhe samajh sakunga."
        qr = [QuickReply(id="need_help", label={"hi": "मुझे मदद चाहिए", "hinglish": "Mujhe madad chahiye", "en": "I need help"}[lang], action="send_text", payload_text={"hi": "नहीं, मैं अकेली रहती हूँ और मुझे PDF खोलना नहीं आता।", "hinglish": "Nahi beta, main akeli rehti hoon. Mujhe PDF kholna nahi aata.", "en": "I live alone and cannot open the PDF."}[lang])]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, ns, None, qr

    # 1. WARNING_FIRST — overrides trusting an acceptance OR acting on a rejection!
    if decision.safety_priority == "WARNING_FIRST":
        handoff = _build_handoff(decision, lang)
        if lang == "hi":
            msg = "सावधान जी — इस मैसेज में खतरे के संकेत हैं। इसमें लिखी स्वीकृति या रिजेक्शन पर भरोसा न करें, कोई लिंक न खोलें और OTP या पैसे बिल्कुल न दें।"
            fu = "कृपया किसी भरोसेमंद व्यक्ति या आधिकारिक नंबर से अपना असली स्टेटस जाँचें।"
            ns = "संदेह होने पर साइबर हेल्पलाइन 1930 पर कॉल करें।"
        elif lang == "en":
            msg = "Please be careful — this message shows strong warning signs. Do not trust its claim (accepted or rejected), do not open links, and never share an OTP or pay fees."
            fu = "Check your real status independently through an official channel or someone you trust."
            ns = "For suspected fraud, call Cyber Helpline 1930."
        else:
            msg = "Savdhaan ji — is message mein khatre ke sanket hain. Ismein likhe status (accept ya reject) par bharosa mat karein, koi link mat kholein aur OTP ya paise bilkul mat dein."
            fu = "Kripya official channel ya kisi bharosemand insaan se apna asli status check karwayein."
            ns = "Fraud ka shaq ho toh 1930 (Cyber Helpline) par call karein."
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, ns, handoff, _quick_replies(decision, lang, True)

    # 2. Living-alone / cannot-open-PDF responses (faithfully matched to ACTUAL verdict!)
    if key == "guide_living_alone_fresh":
        handoff = _build_handoff(decision, lang)
        if lang == "hi":
            msg = "कोई बात नहीं जी, अकेले रहने पर PDF या पोर्टल खोलना आसान नहीं होता। अभी आपने कोई मैसेज शेयर नहीं किया है, इसलिए मैं अभी स्टेटस नहीं बता सकता।"
            fu = "आप SMS का स्क्रीनशॉट भेज सकती हैं, या नीचे दिया छोटा वाक्य पढ़कर अपनी पेंशन एजेंसी में पूछ सकती हैं।"
        elif lang == "en":
            msg = "That's completely okay — opening PDFs or portals alone isn't easy. You haven't shared a message yet, so I cannot tell your certificate status."
            fu = "You can attach an SMS screenshot if you have one, or use the simple script below to ask your pension office directly."
        else:
            msg = "Koi baat nahi ji, akele rehne par PDF ya portal kholna aasaan nahi hota. Abhi aapne koi message share nahi kiya hai, isliye main abhi status nahi bata sakta."
            fu = "Aap SMS ka screenshot bhej sakti hain, ya neeche diya chhota sentence apne office mein pooch sakti hain."
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    if key == "guide_living_alone_accepted":
        handoff = _build_handoff(decision, lang)
        if lang == "hi":
            msg = "घबराने की ज़रूरत नहीं है जी — आपने जो मैसेज भेजा था, उसमें आपका Life Certificate स्वीकार (Accepted) दिख रहा है।"
            fu = "आपको भागदौड़ करने की ज़रूरत नहीं है। बस तसल्ली चाहिए तो नीचे दिया छोटा वाक्य पूछने के लिए रख सकती हैं।"
        elif lang == "en":
            msg = "Please don't worry — the message you shared shows your Life Certificate as accepted."
            fu = "You don't need to rush anywhere. If you'd like extra peace of mind, I've kept a short confirmation script below."
        else:
            msg = "Ghabrane ki zaroorat nahi hai ji — aapne jo message bheja tha, usmein aapka Life Certificate Accepted dikh raha hai."
            fu = "Aapko bhagdaud ki zaroorat nahi hai. Sirf tasalli chahiye toh neeche chhota sentence rakha hai."
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    if key == "guide_living_alone_rejected":
        handoff = _build_handoff(decision, lang)
        if lang == "hi":
            msg = "मैं समझ सकता हूँ जी, अकेले रहने पर यह परेशानी भरा लगता है। आपके भेजे मैसेज में Life Certificate रिजेक्ट दिख रहा है — रिजेक्ट सर्टिफिकेट एडिट नहीं होता, नया जमा करना होगा।"
            fu = "नीचे मैंने एक छोटा वाक्य और ऑफलाइन मदद (बैंक/CSC/IPPB पोस्टमैन) के विकल्प दिए हैं।"
        elif lang == "en":
            msg = "I understand how stressful that feels when living alone. Your shared message shows a rejection — a rejected certificate cannot be edited, so a new one will need to be submitted."
            fu = "Below is a short sentence you can read aloud to your pension office, plus doorstep and offline help options."
        else:
            msg = "Main samajh sakta hoon ji, akele rehne par yeh mushkil lagta hai. Aapke bheje message mein Life Certificate reject dikh raha hai — reject certificate edit nahi hota, naya jama karna hoga."
            fu = "Neeche ek chhota sentence aur offline madad (bank/CSC/IPPB postman) ke options diye hain."
        return msg, assert_safe_for_sharing(f"{msg} {handoff.office_spoken_script if handoff else ''}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    if key == "guide_living_alone_unconfirmed":
        handoff = _build_handoff(decision, lang)
        if lang == "hi":
            msg = "कोई बात नहीं जी, अकेले रहने पर PDF या पोर्टल खोलना आसान नहीं होता। आपका पहले वाला मैसेज मुझे याद है — नए वाले की मंज़ूरी अभी पक्की नहीं हुई है।"
            fu = "नीचे दिया छोटा वाक्य सुनकर अपनी पेंशन एजेंसी या बैंक में पूछ सकती हैं।"
        elif lang == "en":
            msg = "That's completely okay — opening PDFs or portals alone isn't easy. I remember the message you shared earlier, and your newer certificate is still not confirmed."
            fu = "Below is a short sentence you can read aloud to your pension office, plus an optional message for someone you trust."
        else:
            msg = "Koi baat nahi ji, akele rehne par PDF ya portal kholna aasaan nahi hota. Aapka pehla message mujhe yaad hai — naye wale ki manzoori abhi pakki nahi hui hai."
            fu = "Neeche diya chhota sentence sun kar office ya bank mein bol sakti hain."
        return msg, assert_safe_for_sharing(f"{msg} {handoff.office_spoken_script if handoff else ''}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    # 3. Follow-up when user says no more evidence
    if key == "give_concrete_next_step":
        handoff = _build_handoff(decision, lang)
        if verdict == "ACTION_NEEDED":
            msg = {
                "hi": "कोई बात नहीं जी। रिजेक्ट हुआ Life Certificate एडिट नहीं होता — सही एजेंसी और PPO विवरण के साथ नया जमा करना होगा।",
                "hinglish": "Koi baat nahi ji. Reject hua Life Certificate edit nahi hota — sahi details ke saath naya jama karna hoga.",
                "en": "That's okay. A rejected Life Certificate cannot be edited — you'll need to submit a fresh one with corrected details.",
            }[lang]
        elif verdict == "EVIDENCE_SHOWS_ACCEPTED":
            msg = {
                "hi": "ठीक है जी। आपके भेजे मैसेज के अनुसार आपका Life Certificate स्वीकार दिख रहा है। इसे सुरक्षित रखें।",
                "hinglish": "Theek hai ji. Aapke bheje message ke hisaab se aapka Life Certificate Accepted dikh raha hai. Ise sambhaal kar rakhein.",
                "en": "Alright — based on the message you shared, your Life Certificate appears accepted. Please keep it safe.",
            }[lang]
        else:
            msg = {
                "hi": "कोई बात नहीं जी। अभी तक के मैसेज से मंज़ूरी पक्की नहीं है — नीचे दिए विकल्पों से अपनी एजेंसी में जाँच करवा लें।",
                "hinglish": "Koi baat nahi ji. Abhi ke message se manzoori pakki nahi hai — neeche diye options se apni agency mein check karwa lein.",
                "en": "That's fine. Acceptance is still unconfirmed based on what you shared — please use the options below to check with your agency.",
            }[lang]
        fu = {
            "hi": "नीचे दिए कार्ड में ऑफिस में बोलने का छोटा वाक्य भी है।",
            "hinglish": "Neeche diye card mein office mein bolne ka chhota sentence bhi hai.",
            "en": "The card below includes a short sentence you can use when speaking to your office.",
        }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    # 4. Non-pension topic
    if key == "explain_pension_scope":
        msg = {
            "hi": "यह मैसेज पेंशन या जीवन प्रमाण से जुड़ा नहीं लग रहा। अभी BetaG मुख्य रूप से पेंशन और Jeevan Pramaan मैसेज में मदद करता है।",
            "hinglish": "Yeh message pension ya Jeevan Pramaan se juda nahi lag raha. Abhi BetaG khas kar pension aur Life Certificate messages mein madad karta hai.",
            "en": "This doesn't look like a pension or Jeevan Pramaan message. Right now, BetaG focuses on pension life certificate messages.",
        }[lang]
        fu = {
            "hi": "क्या आपके पास कोई पेंशन या Jeevan Pramaan वाला SMS है?",
            "hinglish": "Kya aapke paas koi Jeevan Pramaan ya pension wala SMS hai?",
            "en": "Do you have a pension or Jeevan Pramaan SMS you'd like me to check?",
        }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, None, _quick_replies(decision, lang, False)

    # 5. User statement / question / recollection (NOT official evidence)
    if key == "ask_for_official_message":
        msg = {
            "hi": "मैं आपकी बात समझ गया जी, लेकिन सिर्फ बातचीत या सवाल से मैं सर्टिफिकेट की मंज़ूरी पक्की नहीं बता सकता।",
            "hinglish": "Main aapki baat samajh gaya ji, lekin sirf sawaal ya baat ke aadhar par main certificate ka status pakka nahi bata sakta.",
            "en": "I understand, and I'm here to help — but I can't treat a spoken statement or question as verified certificate evidence.",
        }[lang]
        fu = {
            "hi": "क्या आपके फ़ोन पर जो असली SMS या स्क्रीनशॉट आया है, वह यहाँ दिखा सकती हैं?",
            "hinglish": "Kya aap woh asli SMS ya screenshot attach kar sakti hain jo aapko mila hai?",
            "en": "Could you attach the actual SMS screenshot or paste the official message you received?",
        }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, None, _quick_replies(decision, lang, False)

    # 6. No evidence yet / incomplete image
    if verdict == "NEED_MORE_INFO":
        if key == "ask_for_clearer_photo":
            msg = {
                "hi": "यह फोटो थोड़ी धुंधली या अधूरी लग रही है, इसलिए मैं इस पर भरोसा करके मंज़ूर नहीं मान सकता।",
                "hinglish": "Yeh photo thodi adhoori ya dhundhli lag rahi hai, isliye main isse approve nahi maan sakta.",
                "en": "This screenshot looks incomplete or blurry, so I cannot safely confirm approval from it.",
            }[lang]
            fu = {
                "hi": "क्या आप साफ़ और पूरी फोटो भेज सकती हैं, या मैसेज की लाइन लिख सकती हैं?",
                "hinglish": "Kya aap ek saaf aur poori photo bhej sakti hain, ya main line type kar sakti hain?",
                "en": "Could you share a clearer full screenshot, or type the status line?",
            }[lang]
        else:
            msg = {
                "hi": "जी, मैं ज़रूर देख देता हूँ। बस एक बार वह SMS या फोटो दिखा दीजिए जो आपको मिली है।",
                "hinglish": "Ji, main zaroor dekh deta hoon. Bas ek baar woh SMS ya screenshot dikha dijiye jo aapko mila hai.",
                "en": "Of course, I'm happy to look at it with you. I just need to see the SMS or screenshot you received.",
            }[lang]
            fu = {
                "hi": "नीचे फोटो बटन दबाएँ या मैसेज लिख दें।",
                "hinglish": "Neeche photo button dabayein ya message likh dein.",
                "en": "Tap the photo button below or paste the message text.",
            }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, None, _quick_replies(decision, lang, False)

    # 7. Conflicting final decisions on same Pramaan ID
    if "CONFLICTING_FINAL_DECISIONS" in reasons:
        handoff = _build_handoff(decision, lang)
        msg = {
            "hi": "एक ही Pramaan ID के लिए Accept और Reject दोनों मैसेज दिख रहे हैं। सही समय साफ़ न होने से मैं इसे मंज़ूर नहीं मान रहा।",
            "hinglish": "Ek hi Pramaan ID ke liye Accepted aur Rejected dono message dikh rahe hain. Time saaf na hone se main ise approved nahi maan raha.",
            "en": "I see both Accepted and Rejected for the same Pramaan ID without reliable timestamps. I won't assume it is approved.",
        }[lang]
        fu = {
            "hi": "क्या आप देख सकती हैं कि इन दोनों में से कौन-सा मैसेज बाद में आया था?",
            "hinglish": "Kya aap check kar sakti hain ki kaun-sa message baad mein aaya tha?",
            "en": "Can you check which message arrived later, or confirm directly with your pension office?",
        }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    # 8. Evidence reports acceptance
    if verdict == "EVIDENCE_SHOWS_ACCEPTED":
        msg = {
            "hi": "आपके भेजे हुए मैसेज के अनुसार आपका Life Certificate स्वीकार (Accepted) दिख रहा है। इसे अपने रिकॉर्ड में सुरक्षित रखें।",
            "hinglish": "Aapke share kiye hue message ke hisaab se aapka Life Certificate Accepted dikh raha hai. Ise sambhaal kar rakhein.",
            "en": "Based on the message you shared, your Life Certificate appears to be accepted. Please keep this message safe.",
        }[lang]
        fu = {
            "hi": "क्या आपके पास इस साल के बाद कोई नया मैसेज या Pramaan ID तो नहीं आया?",
            "hinglish": "Kya iske baad koi naya message ya nayi Pramaan ID toh nahi aayi?",
            "en": "Have you received any newer message or Pramaan ID after this one?",
        }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, None, _quick_replies(decision, lang, False)

    # 9. Genuine rejection
    if verdict == "ACTION_NEEDED":
        handoff = _build_handoff(decision, lang)
        reason_hint = ""
        if extraction.items:
            latest_reason = next((it.rejection_reason for it in reversed(extraction.items) if it.rejection_reason), None)
            if latest_reason:
                safe_reason = assert_safe_for_sharing(latest_reason, strip_urls=True)
                if safe_reason:
                    reason_hint = f" ({safe_reason})"
        msg = {
            "hi": f"आपके मैसेज में Life Certificate रिजेक्ट दिख रहा है{reason_hint}। घबराएँ नहीं — रिजेक्ट सर्टिफिकेट एडिट नहीं होता, सही जानकारी से नया जमा करना होगा।",
            "hinglish": f"Aapke message mein Life Certificate reject dikh raha hai{reason_hint}. Ghabrane ki baat nahi hai — reject certificate edit nahi hota, sahi details ke saath naya banana hoga.",
            "en": f"Your message reports a rejection{reason_hint}. Don't worry — a rejected certificate cannot be edited, so a new one needs to be submitted after confirming your details.",
        }[lang]
        fu = {
            "hi": "क्या नीचे दिए गए ऑफिस वाक्य और एजेंसी जानकारी से मदद मिलेगी?",
            "hinglish": "Kya neeche diye office sentence aur agency guidance se madad milegi?",
            "en": "Would the short office script and agency guidance below help?",
        }[lang]
        return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)

    # 10. NOT_YET_CONFIRMED (multi-turn mixed history, ambiguity, or Pramaan ID only)
    handoff = _build_handoff(decision, lang)
    if "PREVIOUS_ACCEPTED_NOT_CURRENT" in reasons:
        msg = {
            "hi": "जी, पिछले साल का certificate स्वीकार हुआ था। इस बार अभी सिर्फ Pramaan ID बनी है — नए certificate की मंज़ूरी confirm नहीं हुई है।",
            "hinglish": "Ji, pichhle saal ka certificate accept hua tha. Is baar abhi sirf ID bani hai. Naye certificate ki manzoori confirm nahi hui hai.",
            "en": "Your earlier certificate was accepted, but for the newer one only a Pramaan ID has been generated. Its approval is still unconfirmed.",
        }[lang]
        fu = {
            "hi": "क्या आपके पास नए certificate का PDF या बैंक से आया कोई और SMS है?",
            "hinglish": "Kya aapke paas naye certificate ka PDF ya bank se aaya koi aur SMS hai?",
            "en": "Do you have the new certificate PDF or any later SMS from your bank or agency?",
        }[lang]
    elif "CHRONOLOGY_AMBIGUOUS" in reasons or "CONFLICTING_UNLINKED_MESSAGES" in reasons or "UNLINKED_ACCEPTED_UNCERTAIN" in reasons:
        msg = {
            "hi": "मैसेज की तारीख या समय पूरी तरह साफ़ न होने से यह पक्का नहीं हो पा रहा कि कौन-सा स्टेटस सबसे नया है।",
            "hinglish": "Date ya time poora saaf na hone se yeh pakka nahi ho pa raha ki kaun-sa status sabse naya hai.",
            "en": "Because the date or timing isn't clear enough, I can't tell which status came last — so I won't assume approval.",
        }[lang]
        fu = {
            "hi": "क्या आपके पास कोई और SMS या साफ़ तारीख वाला मैसेज है?",
            "hinglish": "Kya aapke paas koi aur SMS ya saaf date wala message hai?",
            "en": "Do you have another SMS with a clear date or timestamp?",
        }[lang]
    else:
        msg = {
            "hi": "इस मैसेज से सिर्फ यह दिखता है कि Pramaan ID बन गई है (या प्रक्रिया में है) — एजेंसी की मंज़ूरी अभी पक्की नहीं है।",
            "hinglish": "Is message se sirf itna pata chalta hai ki Pramaan ID ban gayi hai (ya pending hai) — agency ki manzoori abhi pakki nahi hui hai.",
            "en": "This message shows your Pramaan ID was generated (or is pending), which does not confirm acceptance by your pension agency yet.",
        }[lang]
        fu = {
            "hi": "क्या इसके बाद कोई मंज़ूरी का SMS या पुराना/नया स्क्रीनशॉट है?",
            "hinglish": "Kya iske baad koi approval SMS ya koi aur screenshot hai?",
            "en": "Have you received any later approval SMS or another screenshot?",
        }[lang]
    return msg, assert_safe_for_sharing(f"{msg} {fu}", strip_urls=True), fu, None, handoff, _quick_replies(decision, lang, True)
