"""Offline unit and FastAPI route verification for agentic-browser-ats-copilot."""
from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from ats_copilot import api as api_mod
from ats_copilot.mapper import (
    compute_value_aware_fingerprint,
    detect_human_gate_html,
    map_form_controls,
)
from ats_copilot.resolver import DirectATSResolver, rank_verified_bullets
from ats_copilot.schemas import CandidateProfile, FormControl


def test_maps_optional_and_button_groups_while_halting_on_sensitive_pii() -> None:
    controls = [
        FormControl(id="f1", kind="input", label="Full Name", required=True),
        FormControl(id="f2", kind="input", label="Notice period", required=False),
        FormControl(id="f3", kind="button_group", label="Do you have the right to work in the UK?", required=True, options=["Yes", "No"]),
        FormControl(id="f4", kind="select", label="Do you require visa sponsorship?", required=True, options=["Please select", "Yes", "No"]),
        FormControl(id="f5", kind="input", label="National Insurance Number", required=True),
    ]
    res = map_form_controls(controls, CandidateProfile())
    assert res.ok is False
    assert res.status == "PAUSED_HUMAN_GATE"
    mapped = {a.control_id: a.value for a in res.answers}
    assert mapped == {"f1": "Jordan Patel", "f2": "Immediately", "f3": "Yes", "f4": "No"}
    assert len(res.human_gates) == 1
    assert res.human_gates[0].control_id == "f5"
    assert res.human_gates[0].reason == "SENSITIVE_PII_NEVER_GUESSED"


def test_detects_human_gates_and_value_aware_fingerprint_changes_after_fill() -> None:
    assert detect_human_gate_html("<div class='cf-turnstile'>Verify you are human</div>") == "CLOUDFLARE_TURNSTILE"
    assert detect_human_gate_html("<form><input name='email'></form>") is None

    fp_empty = compute_value_aware_fingerprint("https://jobs.example/apply", "Step 1", {"name": ""})
    fp_filled = compute_value_aware_fingerprint("https://jobs.example/apply", "Step 1", {"name": "Jordan"})
    assert fp_empty != fp_filled


def test_direct_ats_resolver_and_verified_bullet_ranking() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "api.ashbyhq.com" in req.url.host:
            return httpx.Response(200, json={"jobs": [{"title": "Applied AI Engineer - Python", "applyUrl": "https://jobs.ashbyhq.com/acme/123"}]})
        return httpx.Response(404)

    hit = DirectATSResolver.resolve_public_ats_board(
        "Acme Robotics Ltd",
        "Applied AI Engineer",
        transport=httpx.MockTransport(handler),
    )
    assert hit is not None
    assert hit["ats"] == "ashby"
    assert hit["apply_url"] == "https://jobs.ashbyhq.com/acme/123/application"

    ranked = rank_verified_bullets(
        [
            "Supported Windows imaging and desk ticket handovers.",
            "Built Python FastAPI microservices with Pydantic validation and pytest CI suites.",
        ],
        "Looking for Python FastAPI engineer experienced with Pydantic and pytest.",
    )
    assert ranked["ranked_bullets"][0].startswith("Built Python FastAPI")
    assert "pydantic" in ranked["matched_jd_terms"]


def test_fastapi_routes_fail_closed_on_turnstile_and_score_bullets() -> None:
    client = TestClient(api_mod.app)
    assert client.get("/").status_code == 200
    assert client.get("/health").json()["mode"] == "ACTIVE_DEVELOPMENT_PROTOTYPE"

    blocked = client.post(
        "/v1/plan",
        json={
            "controls": [{"id": "n1", "kind": "input", "label": "Full Name", "required": True}],
            "html_preview": "<html><title>Just a moment...</title><div class='cf-turnstile'></div></html>",
        },
    ).json()
    assert blocked["status"] == "PAUSED_HUMAN_GATE"
    assert blocked["gate"] == "CLOUDFLARE_TURNSTILE"

    tailored = client.post(
        "/v1/tailor-bullets",
        json={"bullets": ["Helped IT team", "Built SQLite RAG pipeline"], "jd_text": "Hiring engineer for SQLite RAG pipeline"},
    ).json()
    assert tailored["ok"] is True
    assert tailored["ranked_bullets"][0] == "Built SQLite RAG pipeline"


def test_synthesize_bullet_fit_accepts_grounded_and_rejects_fabricated_numbers(monkeypatch) -> None:
    from ats_copilot.resolver import synthesize_bullet_fit

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    bullets = ["Built Python FastAPI RAG pipeline with k=60 fusion."]
    jd = "Need Python FastAPI RAG engineer."
    ranked = rank_verified_bullets(bullets, jd)

    def ok_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Matches Python FastAPI and k=60 RAG experience."}]}}]})

    good = synthesize_bullet_fit(bullets, jd, ranked, transport=httpx.MockTransport(ok_handler))
    assert good["tailor_mode"] == "LIVE_GEMINI_GROUNDED"
    assert "FastAPI" in good["fit_summary"]

    def hallu_handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Boosted enterprise throughput by 99.8% over 5 years."}]}}]})

    bad = synthesize_bullet_fit(bullets, jd, ranked, transport=httpx.MockTransport(hallu_handler))
    assert bad["tailor_mode"] == "REJECTED_UNGROUNDED_LLM_NUMBERS"
    assert bad["fit_summary"] is None
