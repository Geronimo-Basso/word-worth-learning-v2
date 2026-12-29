"""
word_worth_learning — 100% offline, open-source 5-stage English vocabulary evaluator.
"""

from .config import ScoringConfig, load_scoring_config
from .engine import (
    FamilyMember,
    ProfileName,
    SecondarySense,
    SynonymCandidate,
    WordAnalysis,
    batch_evaluate,
    evaluate_word_v2 as evaluate_word,
)
from .lexicons import OfflineLexicons, get_lexicons

__version__ = "0.3.0"

__all__ = [
    "__version__",
    "FamilyMember",
    "OfflineLexicons",
    "ProfileName",
    "ScoringConfig",
    "SecondarySense",
    "SynonymCandidate",
    "WordAnalysis",
    "batch_evaluate",
    "evaluate_word",
    "get_lexicons",
    "load_scoring_config",
]
