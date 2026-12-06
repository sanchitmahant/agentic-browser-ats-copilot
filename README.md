# Agentic Browser & Multi-ATS Copilot *(Active Development Prototype)*

Production-oriented open-source architecture demonstrating **context-engineered browser form planning**, **public ATS board API resolution**, **zero-fabrication verified bullet ranking**, **FastMCP tooling**, and **strict fail-closed security boundaries** (never guesses sensitive PII and never bypasses CAPTCHAs or OTP gates).

## Architecture

```mermaid
flowchart LR
    Agg[Job Board Listing] --> Res[DirectATSResolver<br/>Ashby &amp; Greenhouse APIs]
    Res --> DOM[Playwright / Control Scan<br/>Inputs, Selects &amp; Button Groups]
    DOM --> Gate{Human Gate or<br/>Sensitive PII?}
    Gate -- Turnstile / NI / OTP --> Halt[PAUSED_HUMAN_GATE<br/>Never Bypassed]
    Gate -- Safe Controls --> Map[Pydantic Mapper +<br/>Verified Bullet Re-Ranker]
    Map --> FP[Value-Aware DOM Fingerprint<br/>Prevents Stagnant Wizard Loops]
```

## Fail-Closed Security & Anti-Abuse Invariants
- **Zero CAPTCHA / WAF Bypass:** `detect_human_gate_html()` halts execution cleanly whenever Cloudflare Turnstile, reCAPTCHA, hCaptcha, or email OTP prompts appear.
- **Zero Sensitive PII Guessing:** Controls asking for National Insurance numbers, Passports, eVisa Share Codes, Dates of Birth, Sort Codes, or Passwords are routed strictly to `human_gates`.
- **Zero CV Fabrication:** `rank_verified_bullets()` re-orders only pre-verified experience bullets toward JD terminology without inventing roles, employers, or credentials.

## Quick Start

```bash
pip install -e ".[dev]"
pytest -v
uvicorn ats_copilot.api:app --reload --port 8000
python -m ats_copilot.mcp_server
```
