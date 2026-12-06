"""Direct public ATS endpoint resolver & zero-fabrication verified bullet re-ranker."""
from __future__ import annotations

import os
import re
from typing import Any

import httpx


AGGREGATOR_HOSTS = (
    "adzuna.co.uk",
    "uk.talent.com",
    "talent.com",
    "indeed.co.uk",
    "indeed.com",
    "simplyhired.co.uk",
    "jooble.org",
    "neuvoo.co.uk",
)

STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "is", "of", "on", "or", "the", "to", "with", "will", "you", "your",
})


class DirectATSResolver:
    """Resolve middleman aggregator listings onto public employer Ashby/Greenhouse/Lever boards."""

    @staticmethod
    def is_aggregator_url(url: str) -> bool:
        low = (url or "").lower()
        return any(h in low for h in AGGREGATOR_HOSTS)

    @staticmethod
    def candidate_slugs(company: str) -> list[str]:
        cleaned = re.sub(
            r"\b(?:ltd|limited|plc|llp|inc|corp|uk|group|holdings|restaurant|restaurants)\b",
            " ",
            (company or "").lower(),
        )
        words = re.findall(r"[a-z0-9]+", cleaned)
        if not words:
            return []
        slugs = ["".join(words), "-".join(words)]
        if len(words) > 1:
            slugs.append(words[0])
        seen: list[str] = []
        for s in slugs:
            if s and s not in seen:
                seen.append(s)
        return seen

    @classmethod
    def resolve_public_ats_board(
        cls,
        company: str,
        title: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> dict[str, Any] | None:
        """Query public Ashby and Greenhouse job-board APIs for a direct employer application URL."""
        slugs = cls.candidate_slugs(company)
        title_toks = {t for t in re.findall(r"[a-z0-9]{3,}", (title or "").lower()) if t not in STOPWORDS}
        if not slugs or not title_toks:
            return None

        best: dict[str, Any] | None = None
        best_score = 0.0

        with httpx.Client(timeout=4.5, transport=transport) as client:
            for slug in slugs[:2]:
                # 1. Ashby public job board API
                try:
                    resp = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
                    if resp.status_code == 200:
                        for job in (resp.json().get("jobs") or [])[:40]:
                            jtitle = str(job.get("title") or "")
                            jtoks = set(re.findall(r"[a-z0-9]{3,}", jtitle.lower()))
                            overlap = len(title_toks & jtoks) / max(len(title_toks), 1)
                            if overlap > best_score and overlap >= 0.45:
                                apply_u = str(job.get("applyUrl") or job.get("jobUrl") or "")
                                if apply_u and "jobs.ashbyhq.com" in apply_u and not apply_u.rstrip("/").endswith("/application"):
                                    apply_u = apply_u.rstrip("/") + "/application"
                                if apply_u:
                                    best_score = overlap
                                    best = {"ats": "ashby", "slug": slug, "title": jtitle, "apply_url": apply_u, "match_score": round(overlap, 2)}
                except Exception:
                    pass

                # 2. Greenhouse public job board API
                try:
                    resp = client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
                    if resp.status_code == 200:
                        for job in (resp.json().get("jobs") or [])[:40]:
                            jtitle = str(job.get("title") or "")
                            jtoks = set(re.findall(r"[a-z0-9]{3,}", jtitle.lower()))
                            overlap = len(title_toks & jtoks) / max(len(title_toks), 1)
                            if overlap > best_score and overlap >= 0.45:
                                apply_u = str(job.get("absolute_url") or "")
                                if apply_u:
                                    best_score = overlap
                                    best = {"ats": "greenhouse", "slug": slug, "title": jtitle, "apply_url": apply_u, "match_score": round(overlap, 2)}
                except Exception:
                    pass

        return best


def rank_verified_bullets(bullets: list[str], jd_text: str) -> dict[str, Any]:
    """Re-order ONLY existing verified role bullets toward JD keywords (never fabricates new claims)."""
    jd_tokens = {t for t in re.findall(r"[a-z0-9+#]{2,}", (jd_text or "").lower()) if t not in STOPWORDS}
    scored: list[tuple[float, int, str, list[str]]] = []
    matched_global: set[str] = set()

    for idx, b in enumerate(bullets):
        btoks = {t for t in re.findall(r"[a-z0-9+#]{2,}", b.lower()) if t not in STOPWORDS}
        hits = sorted(jd_tokens & btoks)
        matched_global.update(hits)
        scored.append((len(hits), -idx, b, hits))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    coverage = round((len(matched_global) / max(len(jd_tokens), 1)) * 100.0, 1) if jd_tokens else 0.0
    return {
        "ranked_bullets": [row[2] for row in scored],
        "matched_jd_terms": sorted(matched_global)[:20],
        "lexical_coverage_pct": coverage,
    }


def synthesize_bullet_fit(
    bullets: list[str],
    jd_text: str,
    ranked: dict[str, Any],
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Optionally synthesize a grounded 2-sentence fit summary via Gemini/Groq without fabricating numbers."""
    evidence_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", " ".join(bullets) + " " + jd_text))
    sys_msg = (
        "Write 2 concise factual sentences explaining why the candidate's verified bullets match this job description. "
        "ONLY cite skills, systems, and numbers explicitly present in the bullets or JD. Zero invention."
    )
    user_msg = f"Job Description:\n{jd_text[:1800]}\n\nVerified Ranked Bullets:\n" + "\n".join(f"- {b}" for b in ranked["ranked_bullets"])

    candidates: list[tuple[str, str, str]] = []
    gem_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gem_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={gem_key}"
            with httpx.Client(timeout=6.0, transport=transport) as client:
                r = client.post(
                    url,
                    json={
                        "systemInstruction": {"parts": [{"text": sys_msg}]},
                        "contents": [{"parts": [{"text": user_msg}]}],
                        "generationConfig": {"maxOutputTokens": 160, "temperature": 0.1},
                    },
                )
                if r.status_code == 200:
                    parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                    txt = "".join(p.get("text", "") for p in parts).strip()
                    if txt:
                        candidates.append((txt, "gemini", "gemini-flash-lite-latest"))
        except Exception:
            pass

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key and not candidates:
        try:
            with httpx.Client(timeout=6.0, transport=transport) as client:
                r = client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json", "User-Agent": "AtsCopilot/1.0"},
                    json={
                        "model": "openai/gpt-oss-20b",
                        "messages": [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
                        "max_tokens": 160,
                        "temperature": 0.1,
                    },
                )
                if r.status_code == 200:
                    txt = str(r.json()["choices"][0]["message"].get("content") or "").strip()
                    if txt:
                        candidates.append((txt, "groq", "openai/gpt-oss-20b"))
        except Exception:
            pass

    if not candidates:
        return {"tailor_mode": "DETERMINISTIC_LEXICAL_RANKING", "provider_used": None, "model_used": None, "fit_summary": None}

    txt, prov, model = candidates[0]
    out_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", txt))
    if not out_nums.issubset(evidence_nums):
        return {
            "tailor_mode": "REJECTED_UNGROUNDED_LLM_NUMBERS",
            "provider_used": None,
            "model_used": None,
            "fit_summary": None,
        }
    return {
        "tailor_mode": f"LIVE_{prov.upper()}_GROUNDED",
        "provider_used": prov,
        "model_used": model,
        "fit_summary": txt,
    }
