"""Centralized scoring configuration loader for word_worth_learning."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "scoring.json"


@dataclass(frozen=True)
class ScoringConfig:
    abstract_max_conc: float = 2.75
    concrete_specialist_min_conc: float = 3.25
    native_living_min_pct: float = 85.0
    native_boost_min_pct: float = 80.0
    irrep_learn_min: int = 60
    irrep_academic_learn_min: int = 45
    everyday_learn_min_zipf: float = 4.0
    everyday_recognise_min_zipf: float = 2.8
    already_core_ngsl_min_zipf: float = 4.4
    already_core_any_min_zipf: float = 4.85
    c1_c2_min_living_zipf: float = 2.55
    research_min_living_zipf: float = 2.35
    rare_skip_max_zipf: float = 2.25


@lru_cache(maxsize=4)
def load_scoring_config(path: Path | None = None) -> ScoringConfig:
    env_path = os.environ.get("WWL_CONFIG_PATH")
    target = path or (Path(env_path) if env_path else DEFAULT_CONFIG_PATH)
    if not target.exists():
        return ScoringConfig()

    raw = json.loads(target.read_text(encoding="utf-8"))
    conc = raw.get("concreteness", {})
    fam = raw.get("nativeFamiliarity", {})
    irrep = raw.get("irreplaceability", {})
    profs = raw.get("profiles", {})
    ev = profs.get("everyday", {})
    c1 = profs.get("c1_c2", {})
    res = profs.get("research", {})

    return ScoringConfig(
        abstract_max_conc=float(conc.get("abstractMax", 2.75)),
        concrete_specialist_min_conc=float(conc.get("concreteSpecialistMin", 3.25)),
        native_living_min_pct=float(fam.get("livingMinPct", 85.0)),
        native_boost_min_pct=float(fam.get("boostMinPct", 80.0)),
        irrep_learn_min=int(irrep.get("learnMinScore", 60)),
        irrep_academic_learn_min=int(irrep.get("academicLearnMinScore", 45)),
        everyday_learn_min_zipf=float(ev.get("learnMinZipf", 4.0)),
        everyday_recognise_min_zipf=float(ev.get("recogniseMinZipf", 2.8)),
        already_core_ngsl_min_zipf=float(c1.get("alreadyCoreNgslMinZipf", 4.4)),
        already_core_any_min_zipf=float(c1.get("alreadyCoreAnyMinZipf", 4.85)),
        c1_c2_min_living_zipf=float(c1.get("minLivingZipf", 2.55)),
        research_min_living_zipf=float(res.get("minLivingZipf", 2.35)),
        rare_skip_max_zipf=float(c1.get("rareSkipMaxZipf", 2.25)),
    )
