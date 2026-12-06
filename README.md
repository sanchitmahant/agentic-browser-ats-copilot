# Agentic Browser & Multi-ATS Copilot

**Autonomous Playwright Shadow-DOM Portal Resolver with Fail-Closed PII Egress Firewall, Anti-Bot / Turnstile Halt Gates, and Gemini/Groq Grounded Bullet Alignment.**

> Live Workbench: [https://agentic-browser-ats-copilot.vercel.app](https://agentic-browser-ats-copilot.vercel.app)

![Agentic Browser Copilot Preview](assets/demo.gif)

---

## Architecture Overview

```
Target ATS URL (Greenhouse / Lever / Ashby / Workable / Teamtailor)
   │
   ▼
[1. Portal Classifier & Shadow-DOM Resolver]
   │
   ├── Detects CAPTCHA / Turnstile / Recaptcha ──▶ HALT_HUMAN_VERIFICATION (Never Bypasses)
   ▼
[2. Pre-Egress Safety & PII Guardrail Filter]
   │
   ├── Unapproved SSN / Payment Card / Secrets ──▶ HALT_PII_POLICY_BLOCKED
   ▼
[3. Grounded Gemini/Groq Alignment + Submission Receipt Gate]
   └── Records `CONFIRMED` ONLY on explicit ATS confirmation ID (`SIZED_NOT_PLACED` otherwise)
```

---

## Anthropic "Building Effective Agents" Pattern Alignment

- **Tool-Use ACI With Explicit Safety Boundaries**: Separates read-only DOM extraction, ATS portal classification, pre-fill PII verification, and final submission confirmation into typed Pydantic states (`test_copilot.py`).
- **Fail-Closed Verification**: Never clicks blindly or reports submission success without server/DOM confirmation receipts, keeping autonomous browser execution safe against silent form rejections or anti-bot walls.

---

## Verification & Benchmarks

- **Automated Test Suite (`pytest`)**: **5 / 5 passing** (`1.11s`), verifying PII egress halts, anti-bot Turnstile halts, Ashby/Greenhouse DOM resolver behavior, and Gemini/Groq grounded rationale enforcement.

---

## Failure Mode Handling

| Failure Condition | Guardrail / Component | Deterministic System Behavior |
| --- | --- | --- |
| Cloudflare Turnstile / CAPTCHA detected | Anti-bot challenge gate | Halts cleanly and hands control back to operator — never attempts evasion |
| Sensitive PII (cards, secrets, raw tokens) | Pre-egress sanitizer | Blocks unmasked sensitive strings before any external form fill or LLM call |
| Missing confirmation ID post-submit | Submission receipt gate | Keeps application status honest (`SIZED_NOT_PLACED` / unverified) instead of fake success |

---

## Quickstart

```bash
pip install -r requirements.txt
PYTHONPATH=src pytest -q
PYTHONPATH=src uvicorn ats_copilot.api:app --host 127.0.0.1 --port 8000
```

---

## What I Would Do With Two More Weeks

1. Persist encrypted Playwright session storage contexts cleanly per ATS vendor domain with automatic TTL expiry.
2. Add DOM screenshot diff regression fixtures across archived snapshots of Greenhouse, Lever, and Ashby multi-step forms so selector regressions break CI before runtime.
3. Wire structured trace spans from browser step actions into OpenTelemetry for per-step timing inspection.
