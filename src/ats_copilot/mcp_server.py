"""FastMCP stdio server exposing ATS form planning, gate detection, and verified bullet ranking."""
from __future__ import annotations

import json

try:
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    from mcp.server.fastmcp import FastMCP

from .mapper import detect_human_gate_html, map_form_controls
from .resolver import DirectATSResolver, rank_verified_bullets
from .schemas import CandidateProfile, FormControl

mcp = FastMCP("agentic-browser-ats-copilot")


@mcp.tool()
def plan_ats_controls(controls_json: str, email: str = "candidate@example.com") -> str:
    """Validate and map ATS controls while halting fail-closed on National Insurance, Passport, or OTP fields."""
    raw = json.loads(controls_json)
    ctrls = [FormControl(**c) for c in raw]
    prof = CandidateProfile(email=email)
    return map_form_controls(ctrls, prof).model_dump_json(indent=2)


@mcp.tool()
def check_human_gate(html_snippet: str, page_url: str = "") -> str:
    """Inspect rendered HTML for Turnstile/reCAPTCHA/OTP human gates so automation halts cleanly."""
    gate = detect_human_gate_html(html_snippet, page_url)
    return json.dumps({"blocked": bool(gate), "gate_type": gate}, indent=2)


@mcp.tool()
def align_verified_bullets(bullets: list[str], jd_text: str) -> str:
    """Re-rank verified experience bullets toward JD terminology without inventing ungrounded claims."""
    return json.dumps(rank_verified_bullets(bullets, jd_text), indent=2)


@mcp.tool()
def resolve_employer_ats(company: str, title: str) -> str:
    """Check public Ashby/Greenhouse boards directly to avoid aggregator links."""
    res = DirectATSResolver.resolve_public_ats_board(company, title)
    return json.dumps(res or {"status": "NOT_FOUND"}, indent=2)


if __name__ == "__main__":
    mcp.run()
