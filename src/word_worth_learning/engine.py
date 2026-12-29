"""
5-stage offline, open-source "Is This Word Worth Learning?" scoring engine (v2).

Stages:
  0. Clean, validate, & detect numbers / proper nouns / acronyms / non-words
     (+ phonetic Double Metaphone + edit-distance suggestions)
  1. Root & derivational word-family frequency (exact, lemma, family Zipf)
  2. Living usage, dispersion, concreteness & ontology
     (SUBTLEX-US CD%, Brysbaert Native Prevalence & Concreteness 1–5, WordNet hypernym domains)
  3. Curated pedagogical & discourse anchors (NGSL, NGSL-Spoken, NAWL, Coxhead AWL, Open CEFR A1–C2)
  4. Deterministic irreplaceability / conceptual compression
     (WordNet synsets, all-POS sense dominance, naturalness-ranked everyday swaps, examples & antonyms)
  5. Learner-profile verdict ("c1_c2" | "everyday" | "research") + legacy before/after comparison
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import jellyfish
import lemminflect
import pronouncing
import pyphen
import simplemma
import syllables
from rapidfuzz import fuzz, process
from wordfreq import zipf_frequency

from .config import ScoringConfig, load_scoring_config
from .lexicons import OfflineLexicons, get_lexicons

ProfileName = Literal["c1_c2", "everyday", "research"]

EDGE_PUNCT_RE = re.compile(r'^[.,!?;:"\'()\[\]—–-]+|[.,!?;:"\'()\[\]—–-]+$')
NUMBER_RE = re.compile(r"^\d+(?:st|nd|rd|th|s|/\d+|(?:,\d{3})+)?$", re.IGNORECASE)
ACRONYM_RE = re.compile(r"^[A-Z]{2,6}s?$")
MIXED_TECH_RE = re.compile(r"^(?:[a-z][A-Z]+[A-Za-z0-9]*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*)$")
ALPHA_WORD_RE = re.compile(r"^[a-z][a-z'\-]*$")
PYPHEN_EN = pyphen.Pyphen(lang="en_US")

ARCHAIC_MARKERS = (
    "archaism",
    "obsolete",
    "archaic",
    "dated",
    "old-fashioned",
)

NARROW_DOMAIN_HINTS = {
    "medicine",
    "anatomy",
    "botany",
    "zoology",
    "biology",
    "chemistry",
    "biochemistry",
    "pathology",
    "pharmacology",
    "law",
    "heraldry",
    "nautical",
    "military",
    "architecture",
    "geology",
    "mineralogy",
    "astronomy",
    "linguistics",
    "grammar",
    "music",
    "religion",
    "theology",
    "sports",
    "fencing",
    "chess",
    "cooking",
}

CONCRETE_SPECIALIST_LEXNAMES = {
    "noun.body",
    "noun.animal",
    "noun.plant",
    "noun.substance",
    "noun.food",
}

# WordNet hypernym ontology roots that reliably identify specialist/physical domains
HYPERNYM_DOMAIN_ROOTS = {
    "organic_process.n.01": "biology",
    "cell_division.n.01": "biology",
    "body_part.n.01": "anatomy",
    "organic_compound.n.01": "chemistry",
    "chemical_compound.n.01": "chemistry",
    "protein.n.01": "biochemistry",
    "plant.n.02": "botany",
    "plant_part.n.01": "botany",
    "flower.n.02": "botany",
    "animal.n.01": "zoology",
    "disease.n.01": "medicine",
    "rock.n.02": "geology",
    "mineral.n.01": "geology",
    "garment.n.01": "clothing",
    "food.n.01": "food",
}

SCIENTIFIC_DOMAINS = {"biology", "biochemistry", "chemistry", "medicine", "anatomy", "geology", "astronomy", "physics", "mathematics", "computer_science"}

COMMON_SUFFIXES = ("ly", "ily", "ness", "ity", "ment", "ism", "ist")


@dataclass(frozen=True)
class FamilyMember:
    word: str
    zipf: float
    cd_count: int
    cd_pct: float


@dataclass(frozen=True)
class SynonymCandidate:
    word: str
    zipf: float
    in_ngsl: bool
    is_dominant_sense: bool
    relation: str  # "same_synset" | "similar_adj" | "hypernym"
    severity: str  # "high" | "medium" | "peer"
    cd_count: int = 0


@dataclass(frozen=True)
class SecondarySense:
    pos: str
    definition: str


@dataclass(frozen=True)
class WordAnalysis:
    # Core identity
    original: str
    lower: str
    lemma: str
    profile: str

    # Stage 0: Validity & Token Type
    token_type: str  # "word" | "number" | "proper_noun" | "acronym_or_tech" | "non_word"
    is_standard_word: bool
    suggestions: list[str] = field(default_factory=list)

    # Stage 1: Word-Family Frequency
    exact_zipf: float | None = None
    lemma_zipf: float | None = None
    family_zipf: float | None = None
    effective_zipf: float | None = None
    family_members: list[FamilyMember] = field(default_factory=list)

    # Stage 2: Dispersion, Living Usage, Concreteness & Register
    subtlex_cd_count: int = 0
    subtlex_cd_pct: float = 0.0
    subtlex_lg10_cd: float = 0.0
    family_best_cd_count: int = 0
    family_best_cd_pct: float = 0.0
    family_best_cd_word: str = ""
    concreteness: float | None = None          # 1.0 (abstract) -> 5.0 (concrete physical)
    concreteness_label: str = ""               # "Abstract / Portable" | "Balanced" | "Concrete / Physical"
    native_known_pct: float | None = None      # 0.0 -> 100.0 (% of native speakers who know word)
    register_status: str = "unknown"
    topic_domains: list[str] = field(default_factory=list)
    usage_domains: list[str] = field(default_factory=list)
    lexname: str = ""
    living_score: int = 0

    # Stage 3: Curated Discourse Anchors
    cefr_level: str | None = None              # "A1" | "A2" | "B1" | "B2" | "C1" | "C2"
    in_ngsl: bool = False
    ngsl_rank: int | None = None
    in_ngsl_spoken: bool = False
    in_nawl: bool = False
    in_awl: bool = False
    awl_sublist: int | None = None
    estimated_band: str = ""
    tags: list[str] = field(default_factory=list)

    # Stage 4: Irreplaceability / Conceptual Compression & Semantics
    irreplaceability_score: int = 0
    irreplaceability_label: str = ""
    irreplaceability_reason: str = ""
    primary_definition: str = ""
    primary_pos: str = ""
    examples: list[str] = field(default_factory=list)
    antonyms: list[str] = field(default_factory=list)
    secondary_senses: list[SecondarySense] = field(default_factory=list)
    is_singleton_synset: bool = False
    synset_peers: list[str] = field(default_factory=list)
    simpler_alternatives: list[SynonymCandidate] = field(default_factory=list)

    # Stage 5: Final Verdict + Legacy Comparison
    tier: str = "skip"
    tier_label: str = "Skip"
    worth_score: int = 0
    verdict_headline: str = ""
    rule_summary: str = ""
    reasons: list[str] = field(default_factory=list)
    legacy_zipf: float | None = None
    legacy_tier: str = "skip"
    legacy_tier_label: str = "Skip"

    # Pronunciation / Syllables
    syllables: int = 0
    split: str = ""
    stress: int = 0

    def to_dict(self) -> dict[str, Any]:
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
    if not lower_word or NUMBER_RE.match(lower_word):
        return 0, lower_word, 0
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


def _zipf(word: str) -> float:
    return round(float(zipf_frequency(word, "en")), 2)


def _legacy_baseline(lower: str) -> tuple[float | None, str, str]:
    """Reproduces the original wordfreq+simplemma baseline (Learn>=4.5, Recognise>=3.0, Skip<3.0)."""
    if not lower or NUMBER_RE.match(lower):
        return None, "number", "Number"
    lem = simplemma.lemmatize(lower, lang="en").lower()
    z = _zipf(lem)
    if z >= 4.5:
        return z, "learn", "Learn"
    if z >= 3.0:
        return z, "recognise", "Recognise"
    return z, "skip", "Skip"


def _combine_zipf(scores: list[float]) -> float:
    total_per_billion = sum(10.0 ** (z - 9.0) for z in scores if z > 0)
    if total_per_billion <= 0:
        return 0.0
    combined = math.log10(total_per_billion) + 9.0
    return round(min(7.5, combined), 2)


def _suggest_spellings(lower: str, lex: OfflineLexicons, limit: int = 5) -> list[str]:
    """
    Hybrid phonetic (Double Metaphone) + character (RapidFuzz + Jaro-Winkler) suggester.
    Catches both typos ('definitly') AND spoken mishearings ('embassiment' -> embezzlement/embodiment,
    'epifany' -> epiphany, 'nemonia' -> pneumonia, 'flem' -> phlegm).
    """
    if not lower or len(lower) < 2:
        return []

    q_meta = jellyfish.metaphone(lower)
    candidate_set: set[str] = set()

    # 1. Exact phonetic code matches (e.g. epifany -> epiphany, nemonia -> pneumonia)
    if q_meta and q_meta in lex.phonetic_by_code:
        candidate_set.update(lex.phonetic_by_code[q_meta])

    # 2. Close phonetic matches (handles embassiment -> embezzlement / embodiment / embarrassment)
    if q_meta:
        q_len = len(lower)
        for cand, c_meta in lex.phonetic_words:
            if abs(len(cand) - q_len) > max(4, q_len // 2):
                continue
            # Fast prefilter: same first phonetic char or close phonetic code length
            if abs(len(c_meta) - len(q_meta)) > 3:
                continue
            if c_meta[0] != q_meta[0] and len(q_meta) >= 4:
                continue
            sim = jellyfish.jaro_winkler_similarity(q_meta, c_meta)
            if sim >= 0.84:
                candidate_set.add(cand)

    # 3. Character edit-distance matches (handles classic typos)
    raw_matches = process.extract(
        lower,
        lex.suggestion_pool,
        scorer=fuzz.ratio,
        limit=45,
    )
    for cand, ratio, _ in raw_matches:
        if ratio >= 60:
            candidate_set.add(cand)

    scored: list[tuple[float, str]] = []
    for cand in candidate_set:
        if cand == lower:
            continue
        if abs(len(cand) - len(lower)) > max(4, len(lower) // 2):
            continue
        z = float(zipf_frequency(cand, "en"))
        st = lex.subtlex.get(cand)
        conc = lex.concreteness.get(cand)
        # Filter out ultra-obscure words (like 'embayment' z=1.67, 'embossment' z=1.6) unless reasonably living
        if z < 2.25 and (st is None or st.cd_count < 3):
            continue

        c_meta = jellyfish.metaphone(cand)
        phonetic_sim = jellyfish.jaro_winkler_similarity(q_meta, c_meta) * 100.0 if (q_meta and c_meta) else 0.0
        exact_meta_bonus = 18.0 if (q_meta and c_meta == q_meta and z >= 2.3) else 0.0
        char_sim = float(fuzz.ratio(lower, cand))
        jw_char = jellyfish.jaro_winkler_similarity(lower, cand) * 100.0

        # Blend phonetic (55%) + character (45%)
        base_sim = phonetic_sim * 0.55 + (char_sim * 0.65 + jw_char * 0.35) * 0.45

        prefix_bonus = 6.0 if cand[:2] == lower[:2] else (3.0 if cand[:1] == lower[:1] else 0.0)
        suffix_bonus = 7.0 if len(lower) >= 5 and cand[-4:] == lower[-4:] else (
            3.5 if len(lower) >= 4 and cand[-3:] == lower[-3:] else 0.0
        )
        # Living-word naturalness bonus (Zipf + Brysbaert native familiarity)
        freq_bonus = min(18.0, z * 4.2) + (4.0 if (conc and conc.percent_known >= 0.85) else 0.0)

        total = base_sim + exact_meta_bonus + prefix_bonus + suffix_bonus + freq_bonus
        scored.append((total, cand))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [w for _, w in scored[:limit]]


def _resolve_lemma(lower: str, lex: OfflineLexicons) -> tuple[str, set[str]]:
    candidates: set[str] = {lower}

    all_lemmas = lemminflect.getAllLemmas(lower)
    for pos_lemmas in all_lemmas.values():
        for lem in pos_lemmas:
            if lem.isalpha():
                candidates.add(lem.lower())

    for pos in ("n", "v", "a", "r"):
        m = lex.wn.morphy(lower, pos)
        if m and m.isalpha():
            candidates.add(m.lower())

    simp = simplemma.lemmatize(lower, lang="en").lower()
    if simp and ALPHA_WORD_RE.match(simp):
        candidates.add(simp)

    # Modern -ize/-ise and -istic de-derivation (e.g. incentivize -> incentive, solipsistic -> solipsism)
    for suf in ("izing", "ising", "ized", "ised", "izes", "ises", "ize", "ise"):
        if lower.endswith(suf) and len(lower) - len(suf) >= 4:
            stem = lower[: -len(suf)]
            for cand in (stem, stem + "e", stem + "y"):
                if cand in lex.wordnet_lemmas:
                    candidates.add(cand)
            break
    if lower.endswith("istic") and len(lower) >= 8:
        cand = lower[:-5] + "ism"
        if cand in lex.wordnet_lemmas:
            candidates.add(cand)

    if lower in lex.ngsl_headwords or lower in lex.nawl_headwords:
        return lower, candidates

    exact_z = _zipf(lower)
    inflection_bases: list[str] = []
    for pos in ("NOUN", "VERB", "ADJ", "ADV"):
        for lem in all_lemmas.get(pos, ()):
            ll = lem.lower()
            if ll != lower and ll.isalpha():
                inflection_bases.append(ll)

    if inflection_bases:
        best_base = max(inflection_bases, key=lambda w: (_zipf(w), w in lex.ngsl_headwords))
        base_z = _zipf(best_base)
        lower_is_wn_adj = any(
            s.pos() in ("a", "s") and any(l.name().lower() == lower for l in s.lemmas())
            for s in lex.wn.synsets(lower)
        )
        if lower_is_wn_adj and exact_z > base_z + 0.4:
            return lower, candidates
        if base_z >= exact_z - 0.5:
            return best_base, candidates

    if simp != lower and _zipf(simp) >= exact_z - 0.3:
        return simp, candidates

    return lower, candidates


def _shares_morphological_stem(a: str, b: str) -> bool:
    if a == b:
        return True
    min_prefix = 3 if min(len(a), len(b)) <= 4 else 4
    if a[:min_prefix] == b[:min_prefix]:
        return True
    if len(a) >= 5 and len(b) >= 5 and a[:4] == b[:4]:
        return True
    return False


def _build_word_family(
    lower: str,
    lemma: str,
    seed_lemmas: set[str],
    lex: OfflineLexicons,
) -> list[FamilyMember]:
    family_words: set[str] = {lower, lemma} | {
        w for w in seed_lemmas if _shares_morphological_stem(lower, w)
    }

    for seed in list(family_words):
        if seed in lex.awl_families:
            for member in lex.awl_families[seed]:
                if member.isalpha():
                    family_words.add(member)

    for seed in list(family_words):
        for syn in lex.wn.synsets(seed):
            for lem in syn.lemmas():
                if lem.name().lower() != seed:
                    continue
                for rel in lem.derivationally_related_forms():
                    rname = rel.name().lower()
                    if rname.isalpha() and _shares_morphological_stem(seed, rname):
                        family_words.add(rname)
                for pert in lem.pertainyms():
                    pname = pert.name().lower()
                    if pname.isalpha() and _shares_morphological_stem(seed, pname):
                        family_words.add(pname)

    for seed in list(family_words):
        if len(seed) < 3:
            continue
        inflections = lemminflect.getAllInflections(seed)
        for infl_tuple in inflections.values():
            for inf in infl_tuple:
                il = inf.lower()
                if il.isalpha() and _shares_morphological_stem(seed, il) and _zipf(il) > 0:
                    family_words.add(il)

    for seed in list(family_words):
        if len(seed) < 4:
            continue
        stems = [seed]
        if seed.endswith("e") and len(seed) >= 5:
            stems.append(seed[:-1])
        if seed.endswith("y") and len(seed) >= 5:
            stems.append(seed[:-1] + "i")
        if seed.endswith("ic") and len(seed) >= 5:
            stems.append(seed + "al")
        for st in stems:
            for suf in COMMON_SUFFIXES:
                cand = st + suf
                if cand in family_words or len(cand) < 4:
                    continue
                if cand in lex.wordnet_lemmas or cand in lex.subtlex:
                    if _shares_morphological_stem(seed, cand) and _zipf(cand) >= 1.5:
                        family_words.add(cand)

    members: list[FamilyMember] = []
    for w in family_words:
        z = _zipf(w)
        st = lex.subtlex.get(w)
        if z > 0 or w in (lower, lemma):
            members.append(
                FamilyMember(
                    word=w,
                    zipf=z,
                    cd_count=st.cd_count if st else 0,
                    cd_pct=st.cd_pct if st else 0.0,
                )
            )

    members.sort(key=lambda m: (m.zipf, m.cd_count), reverse=True)
    return members


def _rank_synsets(target_words: list[str], lex: OfflineLexicons) -> list[Any]:
    seen: dict[str, Any] = {}
    for w in target_words:
        for s in lex.wn.synsets(w):
            seen.setdefault(s.name(), s)

    target_set = set(target_words)
    exact_word = target_words[0]

    def score_syn(s: Any) -> tuple[int, int, int, int]:
        exact_cnt = sum(l.count() for l in s.lemmas() if l.name().lower() == exact_word)
        any_cnt = sum(l.count() for l in s.lemmas() if l.name().lower() in target_set)
        is_exact_lemma = 1 if any(l.name().lower() == exact_word for l in s.lemmas()) else 0
        is_instance = 1 if s.instance_hypernyms() else 0
        usage = [d.name().split(".")[0] for d in s.usage_domains()]
        is_archaic = 1 if any(u in ARCHAIC_MARKERS for u in usage) else 0
        return (
            -is_instance,
            exact_cnt * 2 + any_cnt,
            -is_archaic,
            is_exact_lemma,
        )

    return sorted(seen.values(), key=score_syn, reverse=True)


def _synonym_sense_dominance(syn_word: str, target_synset: Any, lex: OfflineLexicons) -> tuple[bool, int]:
    all_syns = lex.wn.synsets(syn_word)
    if not all_syns:
        return False, 99

    total_all_pos = 0
    target_cnt = 0
    same_pos_syns = []
    target_wn_pos = "a" if target_synset.pos() == "s" else target_synset.pos()

    for s in all_syns:
        c = sum(l.count() for l in s.lemmas() if l.name().lower() == syn_word)
        total_all_pos += c
        if s.name() == target_synset.name():
            target_cnt = c
        s_pos = "a" if s.pos() == "s" else s.pos()
        if s_pos == target_wn_pos:
            same_pos_syns.append((s, c))

    same_pos_rank = next(
        (i for i, (s, _) in enumerate(same_pos_syns) if s.name() == target_synset.name()),
        99,
    )
    if same_pos_rank == 99:
        return False, 99

    if total_all_pos == 0:
        return all_syns[0].name() == target_synset.name(), same_pos_rank + 1

    share_all_pos = target_cnt / total_all_pos
    is_dom = (share_all_pos >= 0.22) or (same_pos_rank == 0 and share_all_pos >= 0.12)
    return is_dom, same_pos_rank + 1


def _detect_hypernym_domains(synset: Any) -> list[str]:
    if not synset or synset.pos() != "n":
        return []
    ancestors = {a.name() for a in synset.closure(lambda s: s.hypernyms())}
    hits: list[str] = []
    for root_name, dom in HYPERNYM_DOMAIN_ROOTS.items():
        if root_name in ancestors and dom not in hits:
            hits.append(dom)
    return hits


def _alt_naturalness_key(c: SynonymCandidate, lex: OfflineLexicons) -> tuple[int, float]:
    """Ranks simpler everyday replacements so natural words ('talkative', 'improve', 'walk') beat slang/rare ones ('gabby')."""
    st = lex.subtlex.get(c.word)
    lg_cd = st.lg10_cd if st else 0.0
    conc = lex.concreteness.get(c.word)
    known_bonus = 0.6 if (conc and conc.percent_known >= 0.90) else 0.0
    wn_cnt = sum(l.count() for s in lex.wn.synsets(c.word) for l in s.lemmas() if l.name().lower() == c.word)
    wn_bonus = 0.35 if wn_cnt >= 1 else 0.0
    return (1 if c.in_ngsl else 0, c.zipf + lg_cd * 0.55 + known_bonus + wn_bonus)


def _analyze_irreplaceability(
    lower: str,
    lemma: str,
    exact_zipf: float,
    effective_zipf: float,
    family_set: set[str],
    in_ngsl: bool,
    ranked_synsets: list[Any],
    lex: OfflineLexicons,
) -> tuple[
    int,
    str,
    str,
    str,
    str,
    list[str],
    list[str],
    list[SecondarySense],
    bool,
    list[str],
    list[SynonymCandidate],
]:
    if not ranked_synsets:
        return 50, "Unindexed", "No WordNet semantic entry available", "", "", [], [], [], False, [], []

    pos_map = {"n": "noun", "v": "verb", "a": "adjective", "s": "adjective", "r": "adverb"}
    top_syn = ranked_synsets[0]
    primary_def = top_syn.definition()
    primary_pos = pos_map.get(top_syn.pos(), top_syn.pos())

    # Collect example sentences, antonyms, and secondary senses for learner context
    examples: list[str] = []
    for s in ranked_synsets[:2]:
        for ex in s.examples():
            if ex not in examples:
                examples.append(ex)
            if len(examples) >= 2:
                break
        if len(examples) >= 2:
            break

    antonyms: list[str] = []
    for s in ranked_synsets[:2]:
        for lem in s.lemmas():
            for ant in lem.antonyms():
                aname = ant.name().replace("_", " ").lower()
                if aname not in antonyms:
                    antonyms.append(aname)

    secondary_senses: list[SecondarySense] = []
    seen_defs = {primary_def}
    for s in ranked_synsets[1:4]:
        d = s.definition()
        if d and d not in seen_defs:
            seen_defs.add(d)
            secondary_senses.append(SecondarySense(pos=pos_map.get(s.pos(), s.pos()), definition=d))
        if len(secondary_senses) >= 2:
            break

    if in_ngsl and effective_zipf >= 4.7:
        peers = [
            l.name().replace("_", " ")
            for l in top_syn.lemmas()
            if l.name().lower() not in family_set
        ][:5]
        return (
            50,
            "Core Basic",
            "Already a core everyday English word (NGSL)",
            primary_def,
            primary_pos,
            examples,
            antonyms[:4],
            secondary_senses,
            len(peers) == 0,
            peers,
            [],
        )

    top_cnt = sum(l.count() for l in top_syn.lemmas() if l.name().lower() in (lower, lemma))
    synsets_to_check = [top_syn]
    if len(ranked_synsets) > 1:
        s2 = ranked_synsets[1]
        s2_cnt = sum(l.count() for l in s2.lemmas() if l.name().lower() in (lower, lemma))
        if top_cnt == 0 or s2_cnt >= max(1, top_cnt * 0.4):
            synsets_to_check.append(s2)

    all_peers: list[str] = []
    candidates: list[SynonymCandidate] = []
    seen_cands: set[str] = set()

    for syn_idx, syn in enumerate(synsets_to_check):
        for lem in syn.lemmas():
            sname = lem.name().lower()
            if sname in family_set or sname == lower or sname == lemma:
                continue
            display = sname.replace("_", " ")
            if syn_idx == 0 and display not in all_peers:
                all_peers.append(display)
            if "_" in sname or "-" in sname or not sname.isalpha():
                continue
            if sname in seen_cands:
                continue
            seen_cands.add(sname)

            sz = _zipf(sname)
            is_inflated_participle = False
            if syn.pos() in ("a", "s") and sname not in lex.ngsl_headwords:
                verb_bases = lemminflect.getAllLemmas(sname).get("VERB", ())
                if any(vb.lower() != sname and _zipf(vb.lower()) >= sz + 0.25 for vb in verb_bases):
                    is_inflated_participle = True

            s_ngsl = (sname in lex.ngsl_forms) and not is_inflated_participle
            dominant, _ = _synonym_sense_dominance(sname, syn, lex)
            if is_inflated_participle:
                dominant = False
            gap = sz - max(exact_zipf, 1.0)
            st = lex.subtlex.get(sname)

            if dominant and ((s_ngsl and sz >= 4.4) or sz >= 4.8) and gap >= 0.7:
                severity = "high"
            elif dominant and sz >= 2.9 and gap >= 0.8 and exact_zipf < 2.3:
                severity = "high"
            elif dominant and (s_ngsl or sz >= 3.9) and gap >= 0.6:
                severity = "medium"
            else:
                severity = "peer"

            candidates.append(
                SynonymCandidate(
                    word=sname,
                    zipf=sz,
                    in_ngsl=s_ngsl,
                    is_dominant_sense=dominant,
                    relation="same_synset",
                    severity=severity,
                    cd_count=st.cd_count if st else 0,
                )
            )

    if effective_zipf < 2.35:
        for syn in synsets_to_check:
            if syn.pos() in ("a", "s"):
                for sim in syn.similar_tos():
                    for lem in sim.lemmas()[:2]:
                        sname = lem.name().lower()
                        if sname.isalpha() and sname not in family_set and sname not in seen_cands:
                            sz = _zipf(sname)
                            if sz >= 4.7 or sname in lex.ngsl_forms:
                                seen_cands.add(sname)
                                st = lex.subtlex.get(sname)
                                candidates.append(
                                    SynonymCandidate(
                                        word=sname,
                                        zipf=sz,
                                        in_ngsl=sname in lex.ngsl_forms,
                                        is_dominant_sense=True,
                                        relation="similar_adj",
                                        severity="high" if sz >= 4.9 else "medium",
                                        cd_count=st.cd_count if st else 0,
                                    )
                                )
            elif syn.pos() == "v":
                for hyp in syn.hypernyms():
                    for lem in hyp.lemmas()[:2]:
                        sname = lem.name().lower()
                        if sname.isalpha() and sname not in family_set and sname not in seen_cands:
                            sz = _zipf(sname)
                            if (sz >= 4.7 or sname in lex.ngsl_forms) and sname not in {
                                "be", "do", "make", "act", "move", "change", "get", "go", "have", "cause", "take"
                            }:
                                seen_cands.add(sname)
                                st = lex.subtlex.get(sname)
                                candidates.append(
                                    SynonymCandidate(
                                        word=sname,
                                        zipf=sz,
                                        in_ngsl=sname in lex.ngsl_forms,
                                        is_dominant_sense=True,
                                        relation="hypernym",
                                        severity="high" if sz >= 5.0 else "medium",
                                        cd_count=st.cd_count if st else 0,
                                    )
                                )

    is_singleton = len(all_peers) == 0

    high_swaps = [c for c in candidates if c.severity == "high"]
    med_swaps = [c for c in candidates if c.severity == "medium"]
    high_swaps.sort(key=lambda c: _alt_naturalness_key(c, lex), reverse=True)
    med_swaps.sort(key=lambda c: _alt_naturalness_key(c, lex), reverse=True)

    def_words = re.findall(r"[a-z]+", primary_def.lower())
    compression_bonus = min(10, max(0, len(def_words) - 4))

    if high_swaps:
        best = high_swaps[0]
        gap = max(0.0, best.zipf - effective_zipf)
        base = 22 if best.relation == "same_synset" else 28
        score = max(5, int(round(base - min(15, gap * 4))))
        label = "Replaceable"
        rel_txt = (
            "direct everyday synonym"
            if best.relation == "same_synset"
            else ("simpler everyday adjective" if best.relation == "similar_adj" else "simpler everyday verb")
        )
        reason = f"Has {rel_txt} '{best.word}' (Zipf {best.zipf:.2f})"
    elif med_swaps:
        best = med_swaps[0]
        score = min(78, 60 + compression_bonus // 2)
        label = "Nuanced Upgrade"
        reason = f"More precise/elevated than common cousin '{best.word}' (Zipf {best.zipf:.2f})"
    elif is_singleton:
        score = min(100, 88 + compression_bonus)
        label = "Unique Concept"
        reason = "Singleton concept in WordNet — no other single-word synonym exists"
    else:
        peer_names = ", ".join(f"'{p}'" for p in all_peers[:3])
        score = min(94, 80 + compression_bonus)
        label = "Unique Concept"
        reason = f"No everyday 1-word swap (only peer/formal synonyms: {peer_names})"

    ordered_alts = high_swaps + med_swaps
    return (
        score,
        label,
        reason,
        primary_def,
        primary_pos,
        examples,
        antonyms[:4],
        secondary_senses,
        is_singleton,
        all_peers[:5],
        ordered_alts[:4],
    )


def evaluate_word_v2(
    raw_word: str,
    profile: ProfileName = "c1_c2",
    lexicons: OfflineLexicons | None = None,
    config: ScoringConfig | None = None,
) -> WordAnalysis:
    lex = lexicons or get_lexicons()
    cfg = config or load_scoring_config()
    original = clean_word(raw_word)
    lower = original.lower()
    leg_z, leg_tier, leg_label = _legacy_baseline(lower)

    # ── Stage 0: Numbers & Empty ──────────────────────────────────────────────
    if not lower or NUMBER_RE.match(lower):
        return WordAnalysis(
            original=original,
            lower=lower,
            lemma=lower,
            profile=profile,
            token_type="number",
            is_standard_word=True,
            tier="number",
            tier_label="Number",
            worth_score=0,
            verdict_headline="Numeric or ordinal token",
            rule_summary="Numbers and ordinals are excluded from vocabulary scoring.",
            reasons=["Detected numeric/ordinal token"],
            legacy_zipf=leg_z,
            legacy_tier=leg_tier,
            legacy_tier_label=leg_label,
        )

    syl_count, syl_split, stress_idx = analyze_syllables(lower)

    exact_z_initial = _zipf(lower)
    is_acronym_shape = bool(ACRONYM_RE.match(original)) and lower not in lex.ngsl_forms and exact_z_initial < 4.5
    is_mixed_tech = bool(MIXED_TECH_RE.match(original))

    if is_acronym_shape or is_mixed_tech:
        return WordAnalysis(
            original=original,
            lower=lower,
            lemma=lower,
            profile=profile,
            token_type="acronym_or_tech",
            is_standard_word=False,
            exact_zipf=exact_z_initial,
            effective_zipf=exact_z_initial,
            register_status="unindexed",
            estimated_band="Acronym / Modern Term",
            tags=["Acronym / Tech Term"],
            irreplaceability_label="N/A",
            irreplaceability_reason="Acronym or technical proper term rather than general lexicon vocabulary.",
            tier="domain_term",
            tier_label="Acronym / Term",
            worth_score=50,
            verdict_headline="Acronym or modern domain term",
            rule_summary="Flagged as an acronym or technical term (post-2021 terms may be absent from older corpora).",
            reasons=["Matches acronym or mixed-case tech identifier pattern"],
            legacy_zipf=leg_z,
            legacy_tier=leg_tier,
            legacy_tier_label=leg_label,
            syllables=syl_count,
            split=syl_split,
            stress=stress_idx,
        )

    raw_is_capitalized = bool(original) and original[0].isupper() and not original.isupper()
    wn_syns_lower = lex.wn.synsets(lower)
    all_wn_are_instances = bool(wn_syns_lower) and all(bool(s.instance_hypernyms()) for s in wn_syns_lower)

    if all_wn_are_instances:
        top_inst = wn_syns_lower[0]
        return WordAnalysis(
            original=original,
            lower=lower,
            lemma=lower,
            profile=profile,
            token_type="proper_noun",
            is_standard_word=True,
            exact_zipf=exact_z_initial,
            effective_zipf=exact_z_initial,
            register_status="domain_specific",
            estimated_band="Proper Noun",
            tags=["Proper Noun"],
            irreplaceability_label="N/A",
            irreplaceability_reason="Named entity / proper noun.",
            primary_definition=top_inst.definition(),
            primary_pos="proper noun",
            tier="proper_noun",
            tier_label="Proper Noun",
            worth_score=10,
            verdict_headline="Proper noun / named entity",
            rule_summary="Identified via WordNet instance hypernym as a proper noun rather than general vocabulary.",
            reasons=[f"WordNet proper noun: {top_inst.definition()}"],
            legacy_zipf=leg_z,
            legacy_tier=leg_tier,
            legacy_tier_label=leg_label,
            syllables=syl_count,
            split=syl_split,
            stress=stress_idx,
        )

    lemma, seed_lemmas = _resolve_lemma(lower, lex)

    is_valid_hyphen = False
    if "-" in lower:
        parts = [p for p in lower.split("-") if p and not p.isdigit()]
        if parts and all(lex.is_known_standard_word(p) or _zipf(p) >= 2.0 for p in parts):
            is_valid_hyphen = True

    is_known = (
        lex.is_known_standard_word(lower)
        or lex.is_known_standard_word(lemma)
        or is_valid_hyphen
        or exact_z_initial >= 2.2
    )

    if not is_known and raw_is_capitalized:
        suggestions = _suggest_spellings(lower, lex, limit=4)
        return WordAnalysis(
            original=original,
            lower=lower,
            lemma=lower,
            profile=profile,
            token_type="proper_noun",
            is_standard_word=False,
            suggestions=suggestions,
            exact_zipf=exact_z_initial,
            effective_zipf=exact_z_initial,
            register_status="unindexed",
            estimated_band="Proper Noun / Name",
            tags=["Proper Noun / Unindexed"],
            irreplaceability_label="N/A",
            irreplaceability_reason="Capitalized token not found in standard lowercase English dictionaries.",
            tier="proper_noun",
            tier_label="Proper Noun",
            worth_score=10,
            verdict_headline="Likely a proper noun or name",
            rule_summary="Capitalized word absent from standard lowercase English lexicons.",
            reasons=["Capitalized input with no standard lowercase dictionary match"],
            legacy_zipf=leg_z,
            legacy_tier=leg_tier,
            legacy_tier_label=leg_label,
            syllables=syl_count,
            split=syl_split,
            stress=stress_idx,
        )

    if not is_known:
        suggestions = _suggest_spellings(lower, lex, limit=5)
        sug_str = ", ".join(suggestions[:4]) if suggestions else "none found"
        return WordAnalysis(
            original=original,
            lower=lower,
            lemma=lower,
            profile=profile,
            token_type="non_word",
            is_standard_word=False,
            suggestions=suggestions,
            exact_zipf=exact_z_initial,
            effective_zipf=exact_z_initial,
            register_status="unindexed",
            estimated_band="Not Standard English",
            tags=["Not in Dictionary"],
            irreplaceability_label="N/A",
            irreplaceability_reason="Not recognized as a standard English word.",
            tier="not_a_word",
            tier_label="Not a Word",
            worth_score=0,
            verdict_headline="Not a standard English word",
            rule_summary=f"Not found in WordNet, SUBTLEX-US, Brysbaert 40k, or CMUdict. Closest phonetic/spelling matches: {sug_str}",
            reasons=[
                "Absent from WordNet, SUBTLEX-US, Brysbaert 40k, NGSL/NAWL/AWL, and CMUdict",
                f"Phonetic & spelling matches: {sug_str}",
            ],
            legacy_zipf=leg_z,
            legacy_tier=leg_tier,
            legacy_tier_label=leg_label,
            syllables=syl_count,
            split=syl_split,
            stress=stress_idx,
        )

    # ── Stage 1: Root & Word-Family Frequency ─────────────────────────────────
    exact_zipf = _zipf(lower)
    lemma_zipf = _zipf(lemma)

    if exact_zipf == 0.0 and "-" in lower:
        parts = [p for p in lower.split("-") if p and not p.isdigit()]
        part_scores = [_zipf(p) for p in parts if _zipf(p) > 0]
        if part_scores:
            exact_zipf = round(min(part_scores), 2)

    family_members = _build_word_family(lower, lemma, seed_lemmas, lex)
    family_set = {m.word for m in family_members} | {lower, lemma}
    family_zipf = _combine_zipf([m.zipf for m in family_members if m.zipf > 0])
    effective_zipf = round(max(exact_zipf, lemma_zipf, family_zipf), 2)

    # ── Stage 2 & 3: Dispersion, Concreteness, Prevalence, Domains & Anchors ──
    st_word = lex.subtlex.get(lower) or lex.subtlex.get(lemma)
    subtlex_cd_count = st_word.cd_count if st_word else 0
    subtlex_cd_pct = round(st_word.cd_pct, 2) if st_word else 0.0
    subtlex_lg10_cd = round(st_word.lg10_cd, 2) if st_word else 0.0

    best_cd_member = max(family_members, key=lambda m: m.cd_count) if family_members else None
    family_best_cd_count = best_cd_member.cd_count if best_cd_member else subtlex_cd_count
    family_best_cd_pct = round(best_cd_member.cd_pct, 2) if best_cd_member else subtlex_cd_pct
    family_best_cd_word = best_cd_member.word if (best_cd_member and best_cd_member.cd_count > 0) else ""
    family_best_lg10_cd = math.log10(family_best_cd_count + 1)

    # Brysbaert concreteness & native-speaker familiarity (check exact -> lemma -> family)
    conc_entry = lex.concreteness.get(lower) or lex.concreteness.get(lemma)
    if conc_entry is None:
        for m in family_members:
            if m.word in lex.concreteness:
                conc_entry = lex.concreteness[m.word]
                break

    concreteness = round(conc_entry.conc_mean, 2) if conc_entry else None
    native_known_pct = round(conc_entry.percent_known * 100.0, 1) if conc_entry else None
    if concreteness is None:
        concreteness_label = "Not rated"
    elif concreteness <= cfg.abstract_max_conc:
        concreteness_label = "Abstract / Portable"
    elif concreteness < cfg.concrete_specialist_min_conc:
        concreteness_label = "Balanced"
    else:
        concreteness_label = "Concrete / Physical"

    ranked_synsets = _rank_synsets([lower, lemma] if lemma != lower else [lower], lex)
    if not ranked_synsets:
        fallback_roots = [m.word for m in family_members if m.word not in (lower, lemma)]
        if fallback_roots:
            ranked_synsets = _rank_synsets(fallback_roots[:2], lex)
    top_syn = ranked_synsets[0] if ranked_synsets else None

    topic_domains: list[str] = []
    usage_domains: list[str] = []
    lexname = top_syn.lexname() if top_syn else ""

    if top_syn:
        topic_domains = sorted({d.name().split(".")[0] for d in top_syn.topic_domains()})
        for hdom in _detect_hypernym_domains(top_syn):
            if hdom not in topic_domains:
                topic_domains.append(hdom)
        usage_domains = sorted({d.name().split(".")[0] for d in top_syn.usage_domains()})
        gloss_lower = top_syn.definition().lower()
        for marker in ("(archaic)", "(obsolete)", "archaic ", "obsolete "):
            if marker in gloss_lower and "archaic" not in usage_domains:
                usage_domains.append("archaic")

    is_archaic = any(u in ARCHAIC_MARKERS for u in usage_domains) and (
        all(
            any(d.name().split(".")[0] in ARCHAIC_MARKERS for d in s.usage_domains())
            for s in ranked_synsets[:2]
        )
        or effective_zipf < 2.3
    )

    # Curated pedagogical & discourse anchors
    in_ngsl = lower in lex.ngsl_forms or lemma in lex.ngsl_forms
    ngsl_head = lex.ngsl_forms.get(lower) or lex.ngsl_forms.get(lemma)
    ngsl_rank = lex.ngsl_headwords.get(ngsl_head) if ngsl_head else None
    in_ngsl_spoken = lower in lex.ngsl_spoken or lemma in lex.ngsl_spoken

    in_nawl = any(w in lex.nawl_forms for w in (lower, lemma)) or any(
        m.word in lex.nawl_forms for m in family_members
    )
    awl_hits = [lex.awl_sublist[w] for w in family_set if w in lex.awl_sublist]
    in_awl = bool(awl_hits)
    awl_sublist = min(awl_hits) if awl_hits else None
    in_academic = in_nawl or in_awl

    cefr_level = lex.cefr.get(lower) or lex.cefr.get(lemma)
    if cefr_level is None:
        for m in family_members:
            if m.word in lex.cefr:
                cefr_level = lex.cefr[m.word]
                break

    # Concrete / specialist classification (combines Brysbaert concreteness + WordNet ontology)
    is_scientific_domain = any(d in SCIENTIFIC_DOMAINS for d in topic_domains)
    is_concrete_physical = (
        not in_ngsl
        and not in_academic
        and (
            (concreteness is not None and concreteness >= cfg.concrete_specialist_min_conc)
            or lexname in CONCRETE_SPECIALIST_LEXNAMES
        )
    )
    is_narrow_domain = (
        (bool(topic_domains) and any(d in NARROW_DOMAIN_HINTS for d in topic_domains))
        or is_concrete_physical
    )

    # Living usage / dispersion score (0-100): blends Family Zipf + SUBTLEX CD + Brysbaert native familiarity
    zipf_norm = max(0.0, min(1.0, (effective_zipf - 1.2) / 3.8))
    cd_norm = max(0.0, min(1.0, family_best_lg10_cd / 2.6))
    living_score = int(round(zipf_norm * 55 + cd_norm * 35))
    if native_known_pct is not None and native_known_pct >= cfg.native_boost_min_pct:
        living_score = min(100, living_score + int(round((native_known_pct - 75.0) * 0.6)))
    if in_academic:
        living_score = min(100, living_score + 15)
    if is_archaic:
        living_score = max(0, living_score - 35)

    if is_archaic:
        register_status = "archaic_or_dated"
    elif in_ngsl or (effective_zipf >= 4.5 and family_best_cd_count >= 150):
        register_status = "living_broad"
    elif is_narrow_domain and not in_academic:
        register_status = "domain_specific"
    elif effective_zipf >= 2.55 and (family_best_cd_count >= 5 or in_academic or (native_known_pct or 0) >= 85.0):
        register_status = "living_educated"
    elif effective_zipf >= 2.35:
        register_status = "living_educated"
    else:
        register_status = "rare_literary"

    tags: list[str] = []
    if cefr_level:
        tags.append(f"CEFR {cefr_level}")
    if in_ngsl:
        tags.append(f"NGSL Core (#{ngsl_rank})" if ngsl_rank else "NGSL Core")
    if in_ngsl_spoken:
        tags.append("Spoken Core")
    if in_awl:
        tags.append(f"Academic (AWL {awl_sublist})")
    if in_nawl:
        tags.append("Academic (NAWL)")
    if concreteness is not None and concreteness <= 2.4 and not in_ngsl:
        tags.append("Abstract / Portable")
    if is_concrete_physical:
        tags.append("Concrete / Physical")
    if is_archaic:
        tags.append("Archaic / Dated")
    for td in topic_domains[:2]:
        tags.append(f"Domain: {td}")

    if is_archaic:
        estimated_band = "Archaic / Dated"
    elif in_ngsl and effective_zipf >= 4.5:
        estimated_band = "Core Everyday (A1–B1)"
    elif in_ngsl or effective_zipf >= 4.2:
        estimated_band = "Upper Everyday (B2)"
    elif effective_zipf >= 2.55 or in_academic or (native_known_pct or 0) >= 85.0:
        estimated_band = "Educated / Advanced (C1–C2)"
    else:
        estimated_band = "Rare / Specialist"

    # ── Stage 4: Irreplaceability / Conceptual Compression ────────────────────
    (
        irrep_score,
        irrep_label,
        irrep_reason,
        primary_def,
        primary_pos,
        examples,
        antonyms,
        secondary_senses,
        is_singleton,
        synset_peers,
        simpler_alts,
    ) = _analyze_irreplaceability(
        lower=lower,
        lemma=lemma,
        exact_zipf=exact_zipf,
        effective_zipf=effective_zipf,
        family_set=family_set,
        in_ngsl=in_ngsl,
        ranked_synsets=ranked_synsets,
        lex=lex,
    )

    if irrep_label == "Unique Concept":
        tags.append("Irreplaceable Concept")
    elif irrep_label == "Replaceable" and simpler_alts:
        tags.append(f"Replaceable → {simpler_alts[0].word}")

    # ── Stage 5: Learner-Profile Verdict ──────────────────────────────────────
    reasons: list[str] = []

    if profile == "everyday":
        if in_ngsl or effective_zipf >= cfg.everyday_learn_min_zipf:
            tier, tier_label = "learn", "Learn"
            worth_score = min(100, int(round(65 + (effective_zipf - 3.5) * 14)))
            verdict_headline = "Core everyday vocabulary — worth mastering actively"
            reasons.append(f"High word-family frequency (Zipf {effective_zipf:.2f})")
            if in_ngsl:
                reasons.append("Included in NGSL core everyday vocabulary")
        elif effective_zipf >= cfg.everyday_recognise_min_zipf and not is_archaic and irrep_score >= 30:
            tier, tier_label = "recognise", "Recognise"
            worth_score = int(round(40 + (effective_zipf - 2.8) * 20))
            verdict_headline = "Useful to recognise in reading and listening"
            reasons.append(f"Moderate word-family frequency (Zipf {effective_zipf:.2f})")
            if irrep_label == "Unique Concept":
                reasons.append(irrep_reason)
        else:
            tier, tier_label = "skip", "Skip"
            worth_score = max(5, int(round(effective_zipf * 12)))
            verdict_headline = "Low priority for everyday fluency"
            reasons.append(f"Low frequency for everyday learners (Zipf {effective_zipf:.2f})")
            if simpler_alts:
                reasons.append(f"Use everyday alternative '{simpler_alts[0].word}' instead")
        rule_summary = f"[Everyday B1–B2] Family Zipf {effective_zipf:.2f}, living {living_score}/100 → {tier_label}"

    else:
        is_research = profile == "research"
        min_living_zipf = cfg.research_min_living_zipf if is_research else cfg.c1_c2_min_living_zipf
        is_core_already = (in_ngsl and not in_academic and effective_zipf >= cfg.already_core_ngsl_min_zipf) or (
            effective_zipf >= cfg.already_core_any_min_zipf and not in_academic
        )

        # Abstract, portable C1-C2 concepts get a small portability boost; concrete physical items don't
        abstract_bonus = 6 if (concreteness is not None and concreteness <= 2.3 and not in_ngsl) else 0
        living_boosted = min(100, int(round(living_score * 1.25)))
        adv_score = int(
            round(
                irrep_score * 0.56
                + living_boosted * 0.34
                + abstract_bonus
                + (10 if in_academic else 0)
                + (8 if is_research and (in_academic or is_scientific_domain) else 0)
            )
        )
        adv_score = max(0, min(100, adv_score))

        if is_core_already:
            tier, tier_label = "already_core", "Already Core"
            worth_score = 35
            verdict_headline = "Core everyday English (likely already in your vocabulary)"
            reasons.append(f"Very common everyday root (Family Zipf {effective_zipf:.2f})")
            if in_ngsl:
                reasons.append(f"NGSL core vocabulary (rank #{ngsl_rank})" if ngsl_rank else "NGSL core vocabulary")
            reasons.append("Switch to Everyday (B1–B2) lens if studying core basics")

        elif is_archaic and effective_zipf < 3.0:
            tier, tier_label = "skip", "Skip"
            worth_score = min(25, adv_score)
            verdict_headline = "Archaic or dated — low value for modern speech"
            reasons.append(f"Marked archaic/dated with low modern usage (Zipf {effective_zipf:.2f})")
            if simpler_alts:
                reasons.append(f"Simpler modern equivalent: '{simpler_alts[0].word}'")

        elif irrep_label == "Replaceable" and simpler_alts and simpler_alts[0].severity == "high":
            if effective_zipf >= 3.3 or in_academic or (effective_zipf >= 2.85 and family_best_cd_count >= 8):
                tier, tier_label = "recognise", "Recognise"
                worth_score = min(52, max(35, adv_score))
                verdict_headline = f"Recognise only — easily replaced by '{simpler_alts[0].word}'"
            else:
                tier, tier_label = "skip", "Skip"
                worth_score = min(28, adv_score)
                verdict_headline = f"Skip — rare & replaceable by '{simpler_alts[0].word}'"
            reasons.append(irrep_reason)
            reasons.append(f"Family Zipf {effective_zipf:.2f} · appeared in {family_best_cd_count} SUBTLEX films")

        elif effective_zipf < cfg.rare_skip_max_zipf and not in_academic and family_best_cd_count < 3 and (native_known_pct or 0) < cfg.native_living_min_pct:
            tier, tier_label = "skip", "Skip"
            worth_score = min(30, int(round(effective_zipf * 15)))
            verdict_headline = "Too rare in living English — trivia/literary curiosity"
            reasons.append(f"Very rare root (Family Zipf {effective_zipf:.2f}, {family_best_cd_count} SUBTLEX films)")
            if irrep_label == "Unique Concept":
                reasons.append("Conceptually unique, but almost never encountered in real discourse")
            elif simpler_alts:
                reasons.append(irrep_reason)

        elif (
            (effective_zipf >= min_living_zipf or in_academic or family_best_cd_count >= 5 or (native_known_pct or 0) >= cfg.native_living_min_pct)
            and (
                irrep_score >= cfg.irrep_learn_min
                or (in_academic and irrep_score >= cfg.irrep_academic_learn_min)
                or (is_research and (in_academic or is_scientific_domain))
            )
            and not (is_narrow_domain and not (is_research and is_scientific_domain) and not in_academic)
        ):
            tier, tier_label = "learn", "Learn"
            worth_score = max(70, adv_score)
            if irrep_label == "Unique Concept":
                verdict_headline = "High-value word — compresses a specific concept no simple word replaces"
            elif in_academic:
                verdict_headline = "High-value educated / academic vocabulary"
            else:
                verdict_headline = "High-value C1–C2 upgrade for articulate expression"
            reasons.append(irrep_reason)
            living_parts = [f"Family Zipf {effective_zipf:.2f}"]
            if native_known_pct is not None:
                living_parts.append(f"{native_known_pct:.0f}% native-speaker familiarity")
            if family_best_cd_count > 0:
                living_parts.append(f"{family_best_cd_count} SUBTLEX films")
            reasons.append("Living root: " + " · ".join(living_parts))
            if concreteness is not None and concreteness <= 2.4:
                reasons.append(f"Highly abstract & portable across topics (concreteness {concreteness:.2f}/5)")
            if in_academic:
                reasons.append("Appears in curated Academic Word Lists (AWL/NAWL)")

        else:
            tier, tier_label = "recognise", "Recognise"
            worth_score = max(40, min(68, adv_score))
            if is_narrow_domain:
                dom_label = ", ".join(topic_domains[:2]) if topic_domains else (
                    f"concrete {concreteness:.1f}/5" if concreteness else lexname.split(".")[-1]
                )
                verdict_headline = f"Concrete / domain-specific ({dom_label}) — useful to recognise"
                if concreteness is not None and concreteness >= 3.25:
                    reasons.append(f"Concrete physical/topic noun (concreteness {concreteness:.2f}/5) rather than abstract discourse vocabulary")
            elif effective_zipf < min_living_zipf:
                verdict_headline = "Low-frequency living word — useful passively"
            else:
                verdict_headline = "Useful to recognise passively in reading or listening"
            reasons.append(irrep_reason)
            reasons.append(f"Family Zipf {effective_zipf:.2f} · {family_best_cd_count} SUBTLEX films")

        mode_label = "Research / Tech" if is_research else "Articulate C1–C2"
        rule_summary = (
            f"[{mode_label}] Family Zipf {effective_zipf:.2f} · Irreplaceability {irrep_score}/100 ({irrep_label}) "
            f"· Living {living_score}/100 → {tier_label}"
        )

    return WordAnalysis(
        original=original,
        lower=lower,
        lemma=lemma,
        profile=profile,
        token_type="word",
        is_standard_word=True,
        exact_zipf=exact_zipf,
        lemma_zipf=lemma_zipf,
        family_zipf=family_zipf,
        effective_zipf=effective_zipf,
        family_members=family_members[:8],
        subtlex_cd_count=subtlex_cd_count,
        subtlex_cd_pct=subtlex_cd_pct,
        subtlex_lg10_cd=subtlex_lg10_cd,
        family_best_cd_count=family_best_cd_count,
        family_best_cd_pct=family_best_cd_pct,
        family_best_cd_word=family_best_cd_word,
        concreteness=concreteness,
        concreteness_label=concreteness_label,
        native_known_pct=native_known_pct,
        register_status=register_status,
        topic_domains=topic_domains,
        usage_domains=usage_domains,
        lexname=lexname,
        living_score=living_score,
        cefr_level=cefr_level,
        in_ngsl=in_ngsl,
        ngsl_rank=ngsl_rank,
        in_ngsl_spoken=in_ngsl_spoken,
        in_nawl=in_nawl,
        in_awl=in_awl,
        awl_sublist=awl_sublist,
        estimated_band=estimated_band,
        tags=tags,
        irreplaceability_score=irrep_score,
        irreplaceability_label=irrep_label,
        irreplaceability_reason=irrep_reason,
        primary_definition=primary_def,
        primary_pos=primary_pos,
        examples=examples,
        antonyms=antonyms,
        secondary_senses=secondary_senses,
        is_singleton_synset=is_singleton,
        synset_peers=synset_peers,
        simpler_alternatives=simpler_alts,
        tier=tier,
        tier_label=tier_label,
        worth_score=worth_score,
        verdict_headline=verdict_headline,
        rule_summary=rule_summary,
        reasons=reasons,
        legacy_zipf=leg_z,
        legacy_tier=leg_tier,
        legacy_tier_label=leg_label,
        syllables=syl_count,
        split=syl_split,
        stress=stress_idx,
    )


def batch_evaluate(
    words: list[str],
    profile: ProfileName = "c1_c2",
    config: ScoringConfig | None = None,
) -> list[WordAnalysis]:
    lex = get_lexicons()
    cfg = config or load_scoring_config()
    return [evaluate_word_v2(w, profile=profile, lexicons=lex, config=cfg) for w in words if w.strip()]
