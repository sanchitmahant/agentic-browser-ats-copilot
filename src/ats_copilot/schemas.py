"""Strict Pydantic v2 schemas for browser form controls, ATS resolution, and human gates."""
from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class FormControl(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    kind: Literal["input", "select", "combobox", "radio_group", "button_group"] = "input"
    label: str = Field(..., min_length=1, max_length=200)
    required: bool = False
    options: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    first_name: str = "Jordan"
    last_name: str = "Patel"
    email: str = "candidate@example.com"
    phone: str = "+44 7700 900123"
    city: str = "London"
    postcode: str = "E1 4NS"
    right_to_work_uk: bool = True
    requires_sponsorship_now: bool = False
    notice_period: str = "Immediately"
    linkedin_url: str = "https://linkedin.com/in/example"


class MappedAnswer(BaseModel):
    control_id: str
    label: str
    value: str
    source: Literal["profile_vault", "deterministic_policy"]


class HumanGateItem(BaseModel):
    control_id: str
    label: str
    reason: Literal["SENSITIVE_PII_NEVER_GUESSED", "CAPTCHA_OR_OTP_REQUIRED", "UNMAPPED_REQUIRED"]


class FormPlanResult(BaseModel):
    ok: bool
    status: Literal["READY_TO_FILL", "PAUSED_HUMAN_GATE"]
    answers: list[MappedAnswer] = Field(default_factory=list)
    human_gates: list[HumanGateItem] = Field(default_factory=list)
    skipped_optional: list[str] = Field(default_factory=list)
    execution_note: str = ""
