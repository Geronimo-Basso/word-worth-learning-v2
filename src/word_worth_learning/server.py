"""
FastAPI backend server & interactive workbench UI for word-worth-learning.

Run locally:
    wwl serve --port 8000
"""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .engine import ProfileName, batch_evaluate, evaluate_word_v2
from .lexicons import get_lexicons

WEB_DIR = Path(__file__).resolve().parent / "web"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_lexicons()
    yield


app = FastAPI(
    title="Word Worth Learning — Offline Linguistic Scoring Engine",
    version="0.3.0",
    description="100% open-source, offline 5-stage English vocabulary evaluator with irreplaceability, concreteness, CEFR, and phonetic matching.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PRESET_SUITES: dict[str, dict[str, object]] = {
    "c1_c2_gems": {
        "label": "C1–C2 Irreplaceable Gems",
        "description": "High-leverage abstract words that compress a specific idea no simple everyday word replaces.",
        "words": [
            "conundrum",
            "serendipity",
            "ubiquitous",
            "inadvertent",
            "nuance",
            "complacent",
            "ephemeral",
            "tacit",
            "pragmatic",
            "salient",
            "apathy",
            "ambivalent",
            "vicarious",
            "idiosyncratic",
            "esoteric",
            "juxtapose",
            "sycophant",
            "caveat",
            "dichotomy",
            "altruism",
            "hubris",
            "ostracize",
            "flabbergasted",
        ],
    },
    "research_discourse": {
        "label": "PhD & Tech Discourse",
        "description": "Analytical vocabulary frequently spoken by researchers, essays, and tech podcasts.",
        "words": [
            "orthogonal",
            "epistemic",
            "heuristic",
            "paradigm",
            "proliferate",
            "bifurcate",
            "extrapolate",
            "incentivize",
            "tractable",
            "empirical",
            "coherent",
            "implicit",
            "arbitrary",
            "inherent",
            "mitosis",
            "hemoglobin",
        ],
    },
    "replaceable_traps": {
        "label": "Replaceable & Archaic Traps",
        "description": "Fancy synonyms, archaic words, and trivia terms that raw frequency or length misjudges.",
        "words": [
            "utilize",
            "ameliorate",
            "perambulate",
            "pulchritudinous",
            "loquacious",
            "cognizant",
            "corroborate",
            "superfluous",
            "envisage",
            "commence",
            "defenestrate",
            "heretofore",
            "pusillanimous",
            "sesquipedalian",
        ],
    },
    "concrete_and_edges": {
        "label": "Concrete, Spoken Slips & Edge Cases",
        "description": "Core basics, concrete/domain nouns, proper nouns, acronyms, and phonetic non-words.",
        "words": [
            "House",
            "shoes",
            "dowry",
            "femur",
            "burlap",
            "spatula",
            "chrysanthemum",
            "Kilimanjaro",
            "Karpathy",
            "LLM",
            "vLLM",
            "23rd",
            "embassiment",
            "epifany",
            "nemonia",
            "definitly",
        ],
    },
    "essay_excerpt": {
        "label": "Sample Podcast / Essay Paragraph",
        "description": "Paste-style paragraph extraction: automatically filters filler words and surfaces C1–C2 gems.",
        "text": (
            "In a recent interview, Dario Amodei and Sam Altman unpacked an epistemic conundrum: "
            "as ubiquitous LLM systems proliferate, tacit assumptions can inadvertently create brittle, "
            "myopic incentives. Rather than remaining complacent or obfuscating the caveats behind "
            "superfluous jargon, pragmatic researchers extrapolate empirical heuristics to separate "
            "salient bottlenecks from ephemeral hype—avoiding both hubris and arcane words like "
            "perambulate or ameliorate when simple English works better."
        ),
    },
}


class BatchRequest(BaseModel):
    words: list[str] | None = None
    text: str | None = None
    profile: ProfileName = "c1_c2"


class EvaluateBatchResponse(BaseModel):
    profile: ProfileName
    count: int
    summary: dict[str, int]
    results: list[dict]


@app.get("/", include_in_schema=False)
def serve_workbench() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, object]:
    lex = get_lexicons()
    return {
        "status": "ok",
        "offline": True,
        "lexicons": {
            "subtlex_words": len(lex.subtlex),
            "concreteness_words": len(lex.concreteness),
            "cefr_words": len(lex.cefr),
            "wordnet_lemmas": len(lex.wordnet_lemmas),
            "ngsl_headwords": len(lex.ngsl_headwords),
            "nawl_headwords": len(lex.nawl_headwords),
            "awl_members": len(lex.awl_sublist),
            "phonetic_indexed": len(lex.phonetic_words),
        },
    }


@app.get("/api/presets")
def get_presets() -> dict[str, object]:
    return PRESET_SUITES


@app.get("/api/evaluate")
def evaluate_single(
    word: str = Query(..., min_length=1, max_length=100),
    profile: ProfileName = Query("c1_c2"),
) -> dict[str, object]:
    res = evaluate_word_v2(word, profile=profile)
    return res.to_dict()


@app.post("/api/batch", response_model=EvaluateBatchResponse)
def evaluate_batch(req: BatchRequest) -> EvaluateBatchResponse:
    tokens: list[str] = []
    if req.words:
        tokens = [w.strip() for w in req.words if w and w.strip()]
    elif req.text:
        raw_tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-/]*", req.text)
        seen: set[str] = set()
        for tok in raw_tokens:
            key = tok.lower()
            if key not in seen:
                seen.add(key)
                tokens.append(tok)

    tokens = tokens[:150]
    results = [r.to_dict() for r in batch_evaluate(tokens, profile=req.profile)]
    summary: dict[str, int] = {}
    for item in results:
        t = str(item["tier"])
        summary[t] = summary.get(t, 0) + 1

    return EvaluateBatchResponse(
        profile=req.profile,
        count=len(results),
        summary=summary,
        results=results,
    )
