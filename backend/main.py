"""
DecideAI — FastAPI Backend
==========================
Model: Qwen 1.7B (Ollama, local) — Tier 1 / Absolute Garage MAX
Hackathon: GARAGE_INFERENCE 2026

Pipeline (all streamed via SSE):
  1. Constraint Extraction  (rule-based regex)
  2. Query Expansion        (deterministic templates)
  3. Web Search             (SERPER API)
  4. Data Structuring       (brand DB + regex)
  5. Validation             (hard constraint filter)
  6. Decision Engine        (weighted scoring math)
  7. LLM Explanation        (Qwen 1.7B — format only)
  8. Final Output
"""

import json
import logging
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from .config import OLLAMA_MODEL, SERPER_API_KEY
from .models import Constraint, DecisionResult, QueryRequest
from .services.constraint_extractor import ConstraintExtractor, expand_queries
from .services.data_structurer import DataStructurer
from .services.decision_engine import DecisionEngine
from .services.llm_explainer import LLMExplainer
from .services.serper_client import SerperClient
from .services.validation_layer import ValidationLayer
from .utils.helpers import format_currency, timer_ms

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = FastAPI(
    title="DecideAI",
    description="Constraint-aware decision engine powered by Qwen 1.7B (Tier 1 Garage MAX)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# ---------------------------------------------------------------------------
# Service singletons
# ---------------------------------------------------------------------------

constraint_extractor = ConstraintExtractor()
serper_client = SerperClient()
data_structurer = DataStructurer()
decision_engine = DecisionEngine()
validation_layer = ValidationLayer()
llm_explainer = LLMExplainer()


# ---------------------------------------------------------------------------
# SSE helper
# ---------------------------------------------------------------------------

def _sse(step: str, status: str, data: dict) -> str:
    return f"data: {json.dumps({'step': step, 'status': status, 'data': data})}\n\n"


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def root():
    index = FRONTEND_DIR / "index.html"
    if index.exists():
        return HTMLResponse(content=index.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>DecideAI</h1><p>Frontend not found.</p>")


@app.get("/deck", response_class=HTMLResponse)
async def deck():
    """Serve the standalone hackathon presentation for judges."""
    deck_file = FRONTEND_DIR / "deck.html"
    if deck_file.exists():
        return HTMLResponse(content=deck_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Presentation not found.</h1>")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "model": OLLAMA_MODEL,
        "serper_configured": bool(SERPER_API_KEY),
    }


@app.post("/decide")
async def decide(request: QueryRequest):
    """
    Main SSE endpoint. Streams pipeline events then the final result.
    Client reads via fetch() + ReadableStream.
    """
    query = request.query.strip()
    if not query:
        async def empty():
            yield _sse("error", "failed", {"message": "Query cannot be empty"})
        return StreamingResponse(empty(), media_type="text/event-stream")

    async def pipeline():
        t0 = time.perf_counter()
        meta: dict = {"timings_ms": {}}

        # ── Step 1: Constraint Extraction ──────────────────────────────────
        yield _sse("constraint_extraction", "running", {})
        t = time.perf_counter()
        constraints: Constraint = constraint_extractor.extract(query)
        meta["timings_ms"]["constraint_extraction"] = timer_ms(t)
        yield _sse("constraint_extraction", "done", {
            "budget": format_currency(constraints.budget, constraints.budget_currency) if constraints.budget else None,
            "category": constraints.category,
            "user_type": constraints.user_type,
            "intent": constraints.intent,
            "keywords": constraints.keywords,
        })

        # ── Step 2: Query Expansion ────────────────────────────────────────
        yield _sse("query_expansion", "running", {})
        t = time.perf_counter()
        queries = expand_queries(constraints)
        meta["timings_ms"]["query_expansion"] = timer_ms(t)
        yield _sse("query_expansion", "done", {"queries": queries, "count": len(queries)})

        # ── Step 3: Web Search (SERPER) ────────────────────────────────────
        yield _sse("web_search", "running", {"queries": queries})
        t = time.perf_counter()
        try:
            search_results = await serper_client.search_multiple(queries)
        except Exception as e:
            yield _sse("error", "failed", {"message": f"Search failed: {e}"})
            return
        meta["timings_ms"]["web_search"] = timer_ms(t)
        yield _sse("web_search", "done", {"results_count": len(search_results)})

        if not search_results:
            yield _sse("error", "failed", {"message": "No search results returned. Check SERPER_API_KEY."})
            return

        # ── Step 4: Data Structuring ───────────────────────────────────────
        yield _sse("data_structuring", "running", {})
        t = time.perf_counter()
        products = data_structurer.structure(search_results, constraints)
        meta["timings_ms"]["data_structuring"] = timer_ms(t)
        yield _sse("data_structuring", "done", {
            "products_found": len(products),
            "sample": [p.name for p in products[:3]],
        })

        if not products:
            yield _sse("error", "failed", {"message": "Could not extract any products from results."})
            return

        # ── Step 5: Validation ─────────────────────────────────────────────
        yield _sse("validation", "running", {})
        t = time.perf_counter()
        valid_products = validation_layer.validate(products, constraints)
        meta["timings_ms"]["validation"] = timer_ms(t)
        yield _sse("validation", "done", {
            "before": len(products),
            "after": len(valid_products),
        })

        # ── Step 6: Decision Engine ────────────────────────────────────────
        yield _sse("decision_engine", "running", {})
        t = time.perf_counter()
        ranked = decision_engine.rank(valid_products, constraints)
        meta["timings_ms"]["decision_engine"] = timer_ms(t)

        if not ranked:
            yield _sse("error", "failed", {"message": "Decision engine returned no results."})
            return

        yield _sse("decision_engine", "done", {
            "top_pick": ranked[0].product.name,
            "score": ranked[0].total_score,
            "within_budget": ranked[0].within_budget,
        })

        # ── Step 7: LLM Explanation (Qwen 1.7B) ───────────────────────────
        yield _sse("llm_explanation", "running", {"model": OLLAMA_MODEL})
        t = time.perf_counter()
        explanation = await llm_explainer.explain(ranked, constraints)
        meta["timings_ms"]["llm_explanation"] = timer_ms(t)
        yield _sse("llm_explanation", "done", {"generated_by": explanation.generated_by})

        # ── Step 8: Complete ───────────────────────────────────────────────
        meta["timings_ms"]["total"] = timer_ms(t0)
        meta["model"] = OLLAMA_MODEL
        meta["tier"] = "Tier 1 — Absolute Garage MAX"
        meta["queries_used"] = len(queries)
        meta["search_results_processed"] = len(search_results)

        # Confidence = average of top 3 scores, scaled
        confidence = ranked[0].total_score

        result = DecisionResult(
            best_pick=ranked[0],
            alternatives=ranked[1:],
            explanation=explanation,
            confidence_score=round(confidence, 1),
            sources=list(set(
                link
                for sp in ranked[:3]
                for link in sp.product.sources[:2]
                if link
            ))[:6],
            constraints=constraints,
            pipeline_metadata=meta,
        )

        yield _sse("complete", "done", result.model_dump())

    return StreamingResponse(
        pipeline(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
