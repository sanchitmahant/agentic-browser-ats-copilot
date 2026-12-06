"""Context-engineered form control planner with fail-closed sensitive PII & CAPTCHA gates."""
from __future__ import annotations

import hashlib
import re

from .schemas import CandidateProfile, FormControl, FormPlanResult, HumanGateItem, MappedAnswer


class SensitiveGateError(RuntimeError):
    """Raised when automated filling encounters a human-only gate."""


SENSITIVE_HUMAN_PATTERNS = (
    re.compile(r"\bnational\s+insurance\b|\bni\s+number\b", re.IGNORECASE),
    re.compile(r"\bpassport\b|\bbrp\b|\bevisa\b|\bshare\s*code\b", re.IGNORECASE),
    re.compile(r"\bdate\s+of\s+birth\b|\bdob\b|\bbirthday\b", re.IGNORECASE),
    re.compile(r"\bsort\s*code\b|\bbank\s+account\b|\biban\b", re.IGNORECASE),
    re.compile(r"\bpassword\b|\botp\b|\bverification\s+code\b|\bcaptcha\b|\bturnstile\b", re.IGNORECASE),
)

BOT_GATE_HTML_PATTERNS = (
    ("CLOUDFLARE_TURNSTILE", re.compile(r"cf-turnstile|just\s+a\s+moment\.\.\.|verify\s+you\s+are\s+human", re.IGNORECASE)),
    ("RECAPTCHA_V2_V3", re.compile(r"g-recaptcha|h-captcha|arkoselabs|funcaptcha", re.IGNORECASE)),
    ("EMAIL_OTP_REQUIRED", re.compile(r"security_code|enter\s+verification\s+code|8-character\s+code", re.IGNORECASE)),
)


def detect_human_gate_html(html: str, url: str = "") -> str | None:
    """Detect anti-bot / OTP gates cleanly so automation halts fail-closed rather than bypassing."""
    blob = f"{url}\n{html}"
    for gate_name, rx in BOT_GATE_HTML_PATTERNS:
        if rx.search(blob):
            return gate_name
    return None


def compute_value_aware_fingerprint(url: str, visible_text: str, field_values: dict[str, str]) -> str:
    """Include live input values in wizard fingerprints so filled steps never false-trigger stagnation loops."""
    vals = "|".join(f"{k}={field_values[k][:24]}" for k in sorted(field_values))
    raw = f"{url.strip()}||{visible_text[:800].strip()}||{vals}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]


def _pick_option(options: list[str], preferred: list[str]) -> str | None:
    cleaned = [o.strip() for o in options if o and not re.match(r"^(select|choose|please|--)", o.strip(), re.IGNORECASE)]
    for pref in preferred:
        pl = pref.lower()
        for opt in cleaned:
            ol = opt.lower()
            if ol == pl or pl in ol:
                return opt
    return None


def map_form_controls(
    controls: list[FormControl],
    profile: CandidateProfile | None = None,
    *,
    cover_note: str = "",
) -> FormPlanResult:
    """Deterministically map standard, optional, select, and button-group ATS controls,
    halting fail-closed on sensitive PII or authentication tokens."""
    prof = profile or CandidateProfile()
    answers: list[MappedAnswer] = []
    human_gates: list[HumanGateItem] = []
    skipped_optional: list[str] = []

    for ctrl in controls:
        lbl = ctrl.label.strip()
        low = lbl.lower()

        # 1. Fail-closed gate for sensitive PII, credentials, OTP, and CAPTCHAs
        if any(rx.search(low) for rx in SENSITIVE_HUMAN_PATTERNS):
            human_gates.append(
                HumanGateItem(
                    control_id=ctrl.id,
                    label=lbl,
                    reason="SENSITIVE_PII_NEVER_GUESSED",
                )
            )
            continue

        val: str | None = None
        src: str = "profile_vault"

        # 2. Match structured profile keys & yes/no eligibility options uniformly
        if "first name" in low or low == "given name":
            val = prof.first_name
        elif "last name" in low or "surname" in low or "family name" in low:
            val = prof.last_name
        elif "full name" in low or low == "name":
            val = f"{prof.first_name} {prof.last_name}".strip()
        elif "email" in low:
            val = prof.email
        elif "phone" in low or "mobile" in low or "telephone" in low:
            val = prof.phone
        elif "postcode" in low or "postal code" in low or "zip" in low:
            val = prof.postcode
        elif "city" in low or "location" in low or "town" in low:
            val = prof.city
        elif "linkedin" in low:
            val = prof.linkedin_url
        elif "notice" in low or "start date" in low or "earliest" in low or "available" in low:
            val = prof.notice_period
            src = "deterministic_policy"
        elif "right to work" in low or "eligible to work" in low or "authorised to work" in low or "authorized to work" in low:
            src = "deterministic_policy"
            yn = "Yes" if prof.right_to_work_uk else "No"
            val = _pick_option(ctrl.options, [yn]) if ctrl.options else yn
        elif "require" in low and ("sponsorship" in low or "visa" in low):
            src = "deterministic_policy"
            yn = "Yes" if prof.requires_sponsorship_now else "No"
            val = _pick_option(ctrl.options, [yn]) if ctrl.options else yn
        elif "cover letter" in low or "additional information" in low or "why do you want" in low:
            if cover_note.strip():
                val = cover_note.strip()
                src = "deterministic_policy"
        elif ctrl.options and any(k in low for k in ("travel", "confirm", "accurate", "agree", "consent")):
            src = "deterministic_policy"
            val = _pick_option(ctrl.options, ["Yes", "Agree", "Confirm"])

        if val:
            answers.append(MappedAnswer(control_id=ctrl.id, label=lbl, value=val, source=src))  # type: ignore[arg-type]
        elif ctrl.required:
            human_gates.append(
                HumanGateItem(
                    control_id=ctrl.id,
                    label=lbl,
                    reason="UNMAPPED_REQUIRED",
                )
            )
        else:
            skipped_optional.append(ctrl.id)

    status = "PAUSED_HUMAN_GATE" if human_gates else "READY_TO_FILL"
    note = (
        f"Paused cleanly: {len(human_gates)} control(s) require manual human verification."
        if human_gates
        else f"Mapped {len(answers)} controls cleanly across inputs/selects/button-groups."
    )
    return FormPlanResult(
        ok=(len(human_gates) == 0),
        status=status,
        answers=answers,
        human_gates=human_gates,
        skipped_optional=skipped_optional,
        execution_note=note,
    )
