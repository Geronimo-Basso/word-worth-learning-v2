# Architecture & Library Guide

`word-worth-learning` evaluates English vocabulary through a **100% offline, deterministic 5-stage pipeline** (`src/word_worth_learning/engine.py`).

## Pipeline Overview

```mermaid
flowchart TD
    IN["Raw Input Token"] --> S0["Stage 0: Clean, Validate & Classify"]
    S0 -->|"Number / Proper Noun / Acronym / Not a Word"| EXIT["Early Exit + Double Metaphone & RapidFuzz Suggestions"]
    S0 -->|"Standard English Word"| S1["Stage 1: Root & Word-Family Zipf"]
    S0 -->|"Standard English Word"| S2["Stage 2: Living Usage, Familiarity & Concreteness"]
    S0 -->|"Standard English Word"| S3["Stage 3: Curated Discourse & CEFR Anchors"]
    S0 -->|"Standard English Word"| S4["Stage 4: Irreplaceability / Conceptual Compression"]
    S1 --> S5["Stage 5: Learner-Profile Verdict + CMUdict Syllables"]
    S2 --> S5
    S3 --> S5
    S4 --> S5
```

## Stage-by-Stage Breakdown

### Stage 0 — Gatekeeper & Phonetic Guard
- Strips edge punctuation and normalizes smart quotes while keeping original capitalization for named-entity detection.
- Routes numbers/ordinals (`23rd`, `30,000`), acronyms/mixed-case tech terms (`LLM`, `vLLM`), and proper nouns (`Kilimanjaro` via WordNet `instance_hypernyms`, or capitalized unknown names like `Karpathy`).
- If absent from WordNet, SUBTLEX-US, Brysbaert 40k, NGSL/NAWL/AWL, and CMUdict, classifies as **Not a Word** and blends **Double Metaphone** phonetic similarity (55%) + **RapidFuzz** character similarity (45%) + living-word frequency to catch spoken slips (`embassiment → embarrassment, embodiment, embankment, embezzlement`) and typos (`epifany → epiphany`, `nemonia → pneumonia`).

### Stage 1 — Root & Derivational Word-Family Frequency
- Resolves the canonical root via `lemminflect` + WordNet `morphy` + `simplemma`, guarding lexicalized adjectives (`flabbergasted` is never dragged down to `flabbergast`) and modern `-ize`/`-istic` derivatives (`incentivize → incentive`, `solipsistic → solipsism`).
- Expands the derivational family via WordNet `derivationally_related_forms()`, `pertainyms()`, Coxhead AWL families, `lemminflect` inflections, and verified derivational suffixes.
- Sums linear per-billion probabilities across family members and converts back to **Family Zipf** (`inadvertent` 2.79 + `inadvertently` 3.44 → **3.53**).

### Stage 2 — Living Usage, Native Familiarity & Concreteness
- **SUBTLEX-US (`CD%`):** Counts how many distinct movies/TV scripts (out of 8,388) contain the word or its family.
- **Brysbaert 40k Norms:** Adds **Native-Speaker Familiarity** (`Percent_known`: e.g. `serendipity` = 93%, `inadvertent` = 97%) and **Concreteness** (`Conc.M` from `1.0` abstract to `5.0` physical object).
- **WordNet Hypernym Ontology:** Walks hypernym chains to detect specialist domains (`biology`, `anatomy`, `chemistry`, `botany`, `geology`) and archaic/obsolete tags.

### Stage 3 — Curated Discourse & CEFR Anchors
- Cross-references **NGSL 1.01** + **NGSL-Spoken** (core everyday basics), **NAWL** + **Coxhead AWL** (academic/research discourse), and open **CEFR (CEFR-J 1.5 + Octanove C1–C2)** difficulty tags.

### Stage 4 — Irreplaceability / Conceptual Compression
- Sorts WordNet synsets by **SemCor** sense frequency (`lemma.count()`) rather than noun-first POS ordering.
- Checks same-synset single-word synonyms (plus adjective `similar_tos` and concrete verb hypernyms for rare words `< 2.35` Zipf).
- Applies an **all-POS sense dominance & verb-participle guard** so POS-agnostic `wordfreq` scores from dominant verbs (`passing`, `understood`, `stomach`) never falsely flag adjectives (`ephemeral`, `tacit`) as replaceable.
- Ranks valid swaps by everyday naturalness (NGSL + Zipf + SUBTLEX `Lg10CD` + familiarity), producing an **Irreplaceability Score (0–100)** (`Unique Concept`, `Nuanced Upgrade`, or `Replaceable` with its best swap).

### Stage 5 — Learner-Profile Verdict & Syllables
- Applies configurable rules from [`config/scoring.json`](../config/scoring.json) for three lenses:
  - **`c1_c2` (Articulate C1–C2):** Core NGSL → `Already Core`; living abstract irreplaceable words → `Learn`; concrete/specialist nouns or common replaceable words → `Recognise`; rare/archaic or rare replaceable words → `Skip`.
  - **`research` (Research & Tech):** Promotes scientific ontology & AWL/NAWL terms (`mitosis`, `hemoglobin`, `heuristic`, `orthogonal`).
  - **`everyday` (Everyday B1–B2):** Prioritizes NGSL & Zipf ≥ 4.0 words as `Learn`.
- Attaches syllable counts, readable splits, and primary stress via CMUdict + `pyphen` + `syllables`.

---

## Glossary of Every Library, Dataset & Acronym

| Name | Type | Why We Use It |
| :--- | :--- | :--- |
| **`wordfreq`** | Python library | Measures how often any English word appears across billions of real words from books, news, Wikipedia, subtitles, and web text. |
| **Zipf (`0–7`)** | Frequency scale | Base-10 logarithmic frequency scale where each `+1` means 10× more common (`the` ≈ 7, `house` ≈ 5.7, `conundrum` ≈ 3.0). |
| **WordNet** | Open lexical database | Princeton's offline map of English meanings, synonyms, opposites, and parent categories used to test whether a simpler 1-word swap exists. |
| **NLTK** | Python library | Natural Language Toolkit—used solely to download and query Princeton's offline WordNet database. |
| **`lemminflect`** | Python library | Accurately converts inflected English words to base lemmas (`shoes → shoe`) and generates valid inflections without breaking lexicalized adjectives. |
| **`simplemma`** | Python library | Lightweight fallback lemmatizer also used to compute the legacy `wordfreq`-only before/after baseline. |
| **SUBTLEX-US** | Open dataset | Word counts from 8,388 American film/TV scripts showing whether living speakers actually use a word in spoken English. |
| **`CD%`** | Metric in SUBTLEX-US | Contextual Diversity—percentage of distinct films containing a word, separating general-purpose words from narrow jargon. |
| **Brysbaert 40k** | Open dataset | Human ratings for ~37,000 English words giving Native-Speaker Familiarity (`Percent_known`) and Concreteness (`1` abstract → `5` physical). |
| **NGSL** | Open word list | New General Service List (~2,801 core everyday words)—identifies foundational basics an advanced speaker already knows. |
| **NAWL** | Open word list | New Academic Word List (~963 words)—flags high-value vocabulary common in essays and academic writing. |
| **AWL** | Open word list | Coxhead Academic Word List (570 word families)—boosts analytical vocabulary spoken by researchers and PhDs. |
| **CEFR** | Level scale (`A1`–`C2`) | International proficiency bands loaded from open CEFR-J 1.5 (A1–B2) and Octanove (C1–C2) CSVs. |
| **POS** | Grammar tag | Part of Speech (noun, verb, adjective, adverb)—checked across all senses to prevent cross-POS frequency inflation. |
| **SemCor** | WordNet metadata | Human-annotated sense frequency counts inside WordNet so we inspect a word's primary living meaning first. |
| **Double Metaphone** | Algorithm (`jellyfish`) | Converts English spellings into how they sound aloud so spoken slips (`embassiment`, `epifany`, `nemonia`) match real words. |
| **RapidFuzz** | Python library | Fast fuzzy edit-distance matching paired with Double Metaphone to catch typos (`definitly → definitely`). |
| **CMUdict / `pyphen`** | Pronunciation libs | Carnegie Mellon Pronouncing Dictionary + hyphenation rules for exact syllable counts, splits, and primary stress. |
