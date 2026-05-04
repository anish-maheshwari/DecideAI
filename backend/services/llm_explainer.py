"""
LLM Explainer
=============
Uses Qwen 1.7B (via Ollama) to EXPLAIN the decision made by the rule engine.
The LLM does NOT make decisions — it only writes the explanation.

Engineering techniques used:
  1. Structured prompts   — tight JSON-only output format
  2. Validation + retry   — 3 attempts with JSON repair
  3. Fallback layer       — template-based explanation if LLM fails
  4. Minimal context      — send only pre-structured data, never raw search text
"""

import json
import logging
import re
import time
import httpx
from typing import List

from ..config import OLLAMA_BASE_URL, OLLAMA_MODEL, LLM_TIMEOUT, LLM_MAX_RETRIES
from ..models import Constraint, Explanation, ScoredProduct
from ..utils.helpers import format_currency

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Prompt builder — kept deliberately short for Qwen 1.7B
# ---------------------------------------------------------------------------

def _build_prompt(ranked: List[ScoredProduct], constraint: Constraint) -> str:
    best = ranked[0]
    alts = ranked[1:4]

    budget_str = (
        format_currency(constraint.budget, constraint.budget_currency)
        if constraint.budget else "not specified"
    )

    price_str = (
        format_currency(best.product.estimated_price, constraint.budget_currency)
        if best.product.estimated_price else "unknown"
    )

    features_str = ", ".join(best.product.features[:5]) or "N/A"

    alt_names = ", ".join(p.product.name for p in alts) if alts else "none"

    # Very short prompt — Qwen 1.7B handles short prompts reliably
    prompt = f"""You are a product analyst. Output ONLY valid JSON, no other text.

TOP PICK: {best.product.name}
SCORE: {best.total_score:.0f}/100
PRICE: {price_str}
BUDGET: {budget_str}
FEATURES: {features_str}
ALTERNATIVES CONSIDERED: {alt_names}

Write a JSON object with exactly these keys:
{{
  "why_best": "<one sentence: why this product fits the user's needs>",
  "summary": "<one sentence: overall recommendation>",
  "why_not_others": ["<reason alt 1 is second choice>", "<reason alt 2 is third choice>"]
}}

JSON:"""
    return prompt


# ---------------------------------------------------------------------------
# JSON extraction and repair
# ---------------------------------------------------------------------------

def _extract_json(text: str) -> dict | None:
    """Try to extract a JSON object from messy LLM output."""
    # Direct parse
    try:
        return json.loads(text.strip())
    except json.JSONDecodeError:
        pass

    # Find first {...} block
    m = re.search(r"\{.*?\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            pass

    return None


def _validate_explanation(data: dict) -> bool:
    return (
        isinstance(data, dict)
        and isinstance(data.get("why_best"), str)
        and len(data.get("why_best", "")) > 5
        and isinstance(data.get("summary"), str)
    )


# ---------------------------------------------------------------------------
# Fallback: template-based explanation (zero LLM dependency)
# ---------------------------------------------------------------------------

def _template_explanation(ranked: List[ScoredProduct], constraint: Constraint) -> Explanation:
    best = ranked[0]
    alts = ranked[1:4]

    budget_str = (
        f"under {format_currency(constraint.budget, constraint.budget_currency)}"
        if constraint.budget else "your budget"
    )
    price_str = (
        format_currency(best.product.estimated_price, constraint.budget_currency)
        if best.product.estimated_price else "competitive price"
    )
    features_str = ", ".join(best.product.features[:3]) if best.product.features else "strong specifications"

    why_best = (
        f"{best.product.name} scores {best.total_score:.0f}/100 — it fits {budget_str} "
        f"at {price_str} and offers {features_str}."
    )
    summary = (
        f"Based on {best.product.mention_count} web sources and rule-based scoring, "
        f"{best.product.name} is the top pick with the best balance of price and specifications."
    )
    why_not_others = [
        f"{p.product.name} scored {p.total_score:.0f}/100 — "
        + (
            "slightly over budget." if not p.within_budget
            else f"fewer features mentioned across sources."
        )
        for p in alts
    ]

    return Explanation(
        why_best=why_best,
        summary=summary,
        why_not_others=why_not_others,
        model_used=OLLAMA_MODEL,
        generated_by="fallback",
    )


# ---------------------------------------------------------------------------
# Ollama client
# ---------------------------------------------------------------------------

class LLMExplainer:
    """
    Calls Qwen 1.7B via Ollama for explanation generation only.
    Has a 3-attempt retry with JSON validation, and a template fallback.
    """

    async def explain(
        self, ranked: List[ScoredProduct], constraint: Constraint
    ) -> Explanation:
        if not ranked:
            return Explanation(
                why_best="No products found.", summary="Try a different query.",
                model_used=OLLAMA_MODEL, generated_by="fallback"
            )

        prompt = _build_prompt(ranked, constraint)

        for attempt in range(1, LLM_MAX_RETRIES + 1):
            try:
                raw = await self._call_ollama(prompt)
                parsed = _extract_json(raw)

                if parsed and _validate_explanation(parsed):
                    logger.info("LLM explanation succeeded on attempt %d", attempt)
                    return Explanation(
                        why_best=parsed["why_best"],
                        summary=parsed.get("summary", ""),
                        why_not_others=parsed.get("why_not_others", []),
                        model_used=OLLAMA_MODEL,
                        generated_by="llm",
                    )
                else:
                    logger.warning("Attempt %d: LLM produced invalid JSON, retrying", attempt)

            except Exception as e:
                logger.warning("LLM attempt %d failed: %s", attempt, e)
                if attempt < LLM_MAX_RETRIES:
                    await _async_sleep(1.0)

        logger.warning("All LLM attempts failed — using template fallback")
        return _template_explanation(ranked, constraint)

    async def _call_ollama(self, prompt: str) -> str:
        url = f"{OLLAMA_BASE_URL}/api/generate"
        payload = {
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.1,       # low temp = more predictable JSON
                "num_predict": 300,       # short output cap
                "stop": ["\n\n\n"],
            },
        }
        async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            return resp.json().get("response", "")


async def _async_sleep(seconds: float):
    import asyncio
    await asyncio.sleep(seconds)
