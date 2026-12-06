"""FastAPI server & interactive Studio for agentic-browser-ats-copilot."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .mapper import detect_human_gate_html, map_form_controls
from .resolver import DirectATSResolver, rank_verified_bullets
from .schemas import CandidateProfile, FormControl

WEB_DIR = Path(__file__).resolve().parents[2] / "web"

app = FastAPI(title="Agentic Browser & Multi-ATS Copilot", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class PlanRequest(BaseModel):
    controls: list[FormControl]
    profile: CandidateProfile | None = None
    cover_note: str = Field(default="", max_length=1200)
    html_preview: str = Field(default="", max_length=8000)


class TailorRequest(BaseModel):
    bullets: list[str] = Field(..., min_length=1, max_length=12)
    jd_text: str = Field(..., min_length=10, max_length=6000)


class ResolveRequest(BaseModel):
    company: str = Field(..., min_length=2, max_length=120)
    title: str = Field(..., min_length=2, max_length=120)


@app.get("/")
def studio() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "status": "ONLINE", "mode": "ACTIVE_DEVELOPMENT_PROTOTYPE"}


@app.post("/v1/plan")
def plan_form(req: PlanRequest) -> dict:
    gate = detect_human_gate_html(req.html_preview)
    if gate:
        return {
            "ok": False,
            "status": "PAUSED_HUMAN_GATE",
            "gate": gate,
            "answers": [],
            "human_gates": [],
            "execution_note": f"Fail-closed halt: detected {gate}. Automation never bypasses CAPTCHAs or OTPs.",
        }
    return map_form_controls(req.controls, req.profile, cover_note=req.cover_note).model_dump()


@app.post("/v1/tailor-bullets")
def tailor_bullets(req: TailorRequest) -> dict:
    return {"ok": True, **rank_verified_bullets(req.bullets, req.jd_text)}


@app.post("/v1/resolve-ats")
def resolve_ats(req: ResolveRequest) -> dict:
    res = DirectATSResolver.resolve_public_ats_board(req.company, req.title)
    if not res:
        return {"ok": False, "status": "NO_DIRECT_PUBLIC_BOARD_MATCH", "company_slugs": DirectATSResolver.candidate_slugs(req.company)}
    return {"ok": True, "status": "DIRECT_ATS_RESOLVED", **res}
