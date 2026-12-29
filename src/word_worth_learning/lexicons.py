"""
Offline open-source lexicon loader for word_worth_learning.

Loads and caches:
  - SUBTLEX-US (contextual diversity CD%, CDcount, Lg10CD across 8,388 film/TV scripts)
  - Brysbaert et al. (2014) Concreteness (1–5 abstract-to-concrete) & Native Prevalence (Percent_known)
  - Open CEFR (CEFR-J 1.5 A1–B2 + Octanove C1–C2)
  - NGSL 1.01 + NGSL-Spoken (core everyday English)
  - NAWL 1.0 + Coxhead AWL (academic & intellectual discourse lists)
  - Princeton WordNet via NLTK (synsets, derivational families, hypernyms, definitions, domains)
  - Valid English vocabulary + Double Metaphone phonetic index for non-word / spoken-slip suggestions
"""

from __future__ import annotations

import csv
import json
import warnings
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import jellyfish
import nltk
import pronouncing
from wordfreq import top_n_list, zipf_frequency

from .datasets import resolve_data_dir

CEFR_ORDER = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6}


@dataclass(frozen=True)
class SubtlexEntry:
    freq_count: int
    cd_count: int      # number of distinct films (out of 8,388)
    cd_pct: float      # percentage of distinct films (0.0 - 100.0)
    lg10_wf: float
    lg10_cd: float


@dataclass(frozen=True)
class ConcretenessEntry:
    conc_mean: float       # 1.0 (very abstract) -> 5.0 (very concrete physical object)
    percent_known: float   # 0.0 -> 1.0 fraction of native English speakers who know the word


class OfflineLexicons:
    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = resolve_data_dir(data_dir)
        self._ensure_wordnet()

        self.subtlex: dict[str, SubtlexEntry] = self._load_subtlex()
        self.concreteness: dict[str, ConcretenessEntry] = self._load_concreteness()
        self.cefr: dict[str, str] = self._load_cefr()

        self.ngsl_headwords: dict[str, int] = {}
        self.ngsl_forms: dict[str, str] = {}
        self._load_ngsl()

        self.ngsl_spoken: set[str] = self._load_word_lines(self.data_dir / "ngsl_spoken.txt")

        self.nawl_headwords: set[str] = set()
        self.nawl_forms: dict[str, str] = {}
        self._load_nawl()

        self.awl_sublist: dict[str, int] = {}
        self.awl_families: dict[str, set[str]] = {}
        self._load_awl()

        if not self.subtlex and not self.concreteness and not self.ngsl_headwords:
            warnings.warn(
                f"No downloaded open datasets found in '{self.data_dir}'. "
                "Run `wwl fetch-data` (or `python scripts/fetch_data.py`) to download SUBTLEX-US, "
                "Brysbaert 40k, CEFR, NGSL, NAWL, and AWL for full scoring accuracy.",
                UserWarning,
                stacklevel=2,
            )

        self.top_wordfreq: list[str] = [
            w for w in top_n_list("en", 80000) if w.isalpha() and len(w) >= 2
        ]
        self.top_wordfreq_set: set[str] = set(self.top_wordfreq)

        from nltk.corpus import wordnet as wn

        self.wn = wn
        self.wordnet_lemmas: set[str] = {
            lemma.lower()
            for lemma in wn.all_lemma_names()
            if "_" not in lemma and "-" not in lemma and lemma.isalpha()
        }

        raw_pool = (
            self.wordnet_lemmas
            | set(self.subtlex.keys())
            | set(self.concreteness.keys())
            | set(self.ngsl_forms.keys())
            | set(self.nawl_forms.keys())
            | set(self.awl_sublist.keys())
        )
        self.suggestion_pool: list[str] = sorted(
            w for w in raw_pool if len(w) >= 3 and w.isalpha()
        )

        self.phonetic_by_code: dict[str, list[str]] = {}
        self.phonetic_words: list[tuple[str, str]] = []
        for w in self.suggestion_pool:
            st = self.subtlex.get(w)
            in_living = (
                w in self.concreteness
                or w in self.ngsl_forms
                or w in self.nawl_forms
                or w in self.awl_sublist
                or (st is not None and st.cd_count >= 2)
                or float(zipf_frequency(w, "en")) >= 2.3
            )
            if not in_living:
                continue
            code = jellyfish.metaphone(w)
            if code:
                self.phonetic_by_code.setdefault(code, []).append(w)
                self.phonetic_words.append((w, code))

    def _ensure_wordnet(self) -> None:
        local_nltk = self.data_dir / "nltk_data"
        if local_nltk.exists() and str(local_nltk) not in nltk.data.path:
            nltk.data.path.insert(0, str(local_nltk))
        try:
            nltk.data.find("corpora/wordnet")
        except LookupError:
            local_nltk.mkdir(parents=True, exist_ok=True)
            nltk.download("wordnet", download_dir=str(local_nltk), quiet=True)
            if str(local_nltk) not in nltk.data.path:
                nltk.data.path.insert(0, str(local_nltk))

    def _load_subtlex(self) -> dict[str, SubtlexEntry]:
        path = self.data_dir / "subtlex.tsv"
        result: dict[str, SubtlexEntry] = {}
        if not path.exists():
            return result
        with path.open(encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                w = (row.get("Word") or "").strip().lower()
                if not w:
                    continue
                try:
                    entry = SubtlexEntry(
                        freq_count=int(row["FREQcount"]),
                        cd_count=int(row["CDcount"]),
                        cd_pct=float(row["SUBTLCD"]),
                        lg10_wf=float(row["Lg10WF"]),
                        lg10_cd=float(row["Lg10CD"]),
                    )
                except (KeyError, ValueError):
                    continue
                prev = result.get(w)
                if prev is None or entry.cd_count > prev.cd_count:
                    result[w] = entry
        return result

    def _load_concreteness(self) -> dict[str, ConcretenessEntry]:
        path = self.data_dir / "concreteness.tsv"
        result: dict[str, ConcretenessEntry] = {}
        if not path.exists():
            return result
        with path.open(encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                if row.get("Bigram") != "0":
                    continue
                w = (row.get("Word") or "").strip().lower()
                if not w or not w.isalpha():
                    continue
                try:
                    result[w] = ConcretenessEntry(
                        conc_mean=float(row["Conc.M"]),
                        percent_known=float(row["Percent_known"]),
                    )
                except (KeyError, ValueError):
                    continue
        return result

    def _load_cefr(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for filename in ("cefrj.csv", "cefr_c1c2.csv"):
            path = self.data_dir / filename
            if not path.exists():
                continue
            with path.open(encoding="utf-8", errors="ignore") as f:
                for row in csv.DictReader(f):
                    lvl = (row.get("CEFR") or "").strip().upper()
                    if lvl not in CEFR_ORDER:
                        continue
                    for hw in (row.get("headword") or "").split("/"):
                        w = hw.strip().lower()
                        if not w:
                            continue
                        prev = result.get(w)
                        if prev is None or CEFR_ORDER[lvl] < CEFR_ORDER[prev]:
                            result[w] = lvl
        return result

    def _load_ngsl(self) -> None:
        path = self.data_dir / "ngsl.csv"
        if not path.exists():
            return
        with path.open(encoding="utf-8", errors="ignore") as f:
            for rank, row in enumerate(csv.reader(f), start=1):
                tokens = [c.strip().lower() for c in row if c and c.strip()]
                if not tokens:
                    continue
                head = tokens[0]
                self.ngsl_headwords[head] = rank
                for tok in tokens:
                    self.ngsl_forms.setdefault(tok, head)

    def _load_nawl(self) -> None:
        path = self.data_dir / "nawl.csv"
        if not path.exists():
            return
        with path.open(encoding="utf-8", errors="ignore") as f:
            for row in csv.reader(f):
                tokens = [c.strip().lower() for c in row if c and c.strip()]
                if not tokens:
                    continue
                head = tokens[0]
                self.nawl_headwords.add(head)
                for tok in tokens:
                    self.nawl_forms.setdefault(tok, head)

    def _load_awl(self) -> None:
        path = self.data_dir / "awl.json"
        if not path.exists():
            return
        data: dict[str, dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
        for sublist_key, entries in data.items():
            try:
                sublist_num = int(sublist_key.split("_")[-1])
            except ValueError:
                sublist_num = 1
            for head, info in entries.items():
                head_l = head.lower().strip()
                family = {head_l}
                for sw in info.get("subwords") or []:
                    family.add(sw.lower().strip())
                for member in family:
                    self.awl_sublist[member] = min(
                        sublist_num, self.awl_sublist.get(member, sublist_num)
                    )
                    self.awl_families[member] = family

    @staticmethod
    def _load_word_lines(path: Path) -> set[str]:
        if not path.exists():
            return set()
        return {
            line.strip().lower()
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
            if line.strip()
        }

    def is_in_cmudict(self, word: str) -> bool:
        return bool(pronouncing.phones_for_word(word))

    def is_known_standard_word(self, lower: str) -> bool:
        if lower in self.wordnet_lemmas:
            return True
        if self.wn.synsets(lower):
            return True
        if lower in self.concreteness or lower in self.cefr:
            return True
        if lower in self.ngsl_forms or lower in self.nawl_forms or lower in self.awl_sublist:
            return True
        if lower in self.subtlex and self.subtlex[lower].cd_count >= 2:
            return True
        if self.is_in_cmudict(lower):
            return True
        return False


@lru_cache(maxsize=1)
def get_lexicons() -> OfflineLexicons:
    return OfflineLexicons()
