"""
Legacy v1 Zipf-only scorer and static JSON dictionary exporter (preserved for dictation-app compatibility).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pronouncing
import pyphen
import simplemma
import syllables
from wordfreq import top_n_list, zipf_frequency

ROOT = Path(__file__).resolve().parent.parent.parent
THRESHOLDS_PATH = ROOT / "config" / "thresholds.json"

EDGE_PUNCT_RE = re.compile(r'^[.,!?;:"\'()\[\]—–-]+|[.,!?;:"\'()\[\]—–-]+$')
WORD_ALLOWED_RE = re.compile(r"^[a-z][a-z'\-]*$")
NUMBER_RE = re.compile(r"^\d+(?:st|nd|rd|th|s|/\d+|(?:,\d{3})+)?$", re.IGNORECASE)
PYPHEN_EN = pyphen.Pyphen(lang="en_US")


@dataclass(frozen=True)
class Thresholds:
    learn_min_zipf: float = 4.5
    recognise_min_zipf: float = 3.0

    @classmethod
    def load(cls, path: Path = THRESHOLDS_PATH) -> "Thresholds":
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            learn_min_zipf=float(data.get("learnMinZipf", 4.5)),
            recognise_min_zipf=float(data.get("recogniseMinZipf", 3.0)),
        )


@dataclass(frozen=True)
class WordEvaluation:
    original: str
    lower: str
    lemma: str
    zipf: float | None
    tier: str
    tier_label: str
    syllables: int
    split: str
    stress: int
    rule_summary: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def normalize_quotes(text: str) -> str:
    return (
        text.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )


def clean_word(raw: str) -> str:
    return EDGE_PUNCT_RE.sub("", normalize_quotes(raw.strip()))


def analyze_syllables(lower_word: str) -> tuple[int, str, int]:
    phones = pronouncing.phones_for_word(lower_word)
    if phones:
        count = max(1, int(pronouncing.syllable_count(phones[0])))
        stresses = pronouncing.stresses(phones[0])
        stress_idx = stresses.find("1") + 1 if "1" in stresses else 0
    else:
        if "-" in lower_word:
            parts = [p for p in lower_word.split("-") if p and not p.isdigit()]
            count = (
                sum(
                    int(pronouncing.syllable_count(pronouncing.phones_for_word(p)[0]))
                    if pronouncing.phones_for_word(p)
                    else max(1, int(syllables.estimate(p)))
                    for p in parts
                )
                or 1
            )
        else:
            count = max(1, int(syllables.estimate(lower_word)))
        stress_idx = 0

    if count == 1:
        split = lower_word
    elif "-" in lower_word:
        split = "-".join(PYPHEN_EN.inserted(p) for p in lower_word.split("-") if p)
    else:
        split = PYPHEN_EN.inserted(lower_word)

    return count, split, stress_idx


def evaluate_word(raw_word: str, thresholds: Thresholds | None = None) -> WordEvaluation:
    cfg = thresholds or Thresholds.load()
    original = clean_word(raw_word)
    lower = original.lower()

    if not lower or NUMBER_RE.match(lower):
        return WordEvaluation(
            original=original,
            lower=lower,
            lemma=lower,
            zipf=None,
            tier="number",
            tier_label="Number",
            syllables=0,
            split=lower,
            stress=0,
            rule_summary="Number or ordinal token",
        )

    lemma = simplemma.lemmatize(lower, lang="en").lower()
    zipf = round(float(zipf_frequency(lemma, "en")), 2)

    if zipf == 0.0 and "-" in lower:
        parts = [p for p in lower.split("-") if p and not p.isdigit()]
        if parts:
            part_scores = [
                float(zipf_frequency(simplemma.lemmatize(p, lang="en").lower(), "en"))
                for p in parts
            ]
            nonzero = [s for s in part_scores if s > 0]
            if nonzero:
                zipf = round(min(nonzero), 2)

    syl_count, syl_split, stress_idx = analyze_syllables(lower)

    if zipf >= cfg.learn_min_zipf:
        tier, label = "learn", "Learn"
        summary = f"Score {zipf:.2f} >= {cfg.learn_min_zipf} -> Learn"
    elif zipf >= cfg.recognise_min_zipf:
        tier, label = "recognise", "Recognise"
        summary = f"Score {zipf:.2f} ({cfg.recognise_min_zipf}-{cfg.learn_min_zipf}) -> Recognise"
    else:
        tier, label = "skip", "Skip"
        summary = f"Score {zipf:.2f} < {cfg.recognise_min_zipf} -> Skip"

    return WordEvaluation(
        original=original,
        lower=lower,
        lemma=lemma,
        zipf=zipf,
        tier=tier,
        tier_label=label,
        syllables=syl_count,
        split=syl_split,
        stress=stress_idx,
        rule_summary=summary,
    )


def export_static_dictionary(
    out_path: Path,
    top_n: int = 60000,
    extra_words: list[str] | None = None,
) -> None:
    """Exports the compact static JSON dictionary consumed by dictation-app's frontend."""
    candidates = set(top_n_list("en", top_n))
    if extra_words:
        candidates.update(w.lower() for w in extra_words)

    z_map: dict[str, float] = {}
    l_map: dict[str, str] = {}
    s_map: dict[str, str] = {}

    for w in sorted(candidates):
        if not WORD_ALLOWED_RE.match(w):
            continue
        lem = simplemma.lemmatize(w, lang="en").lower()
        z = round(float(zipf_frequency(lem, "en")), 2)
        if z > 0:
            z_map[w] = z
            if lem != w:
                l_map[w] = lem
            cnt, split, stress = analyze_syllables(w)
            s_map[w] = "1" if cnt == 1 else f"{cnt}|{split}|{stress}"

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({"z": z_map, "l": l_map, "s": s_map}, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )
