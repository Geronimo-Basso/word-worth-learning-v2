# Word Worth Learning

[![CI](https://github.com/Geronimo-Basso/word-worth-learning-v2/actions/workflows/ci.yml/badge.svg)](https://github.com/Geronimo-Basso/word-worth-learning-v2/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

A **100% offline, open-source 5-stage linguistic engine** (Python library, CLI, and FastAPI workbench UI) that answers a sharper question than raw word frequency:

> *"Is this English word actually worth spending time learning — or is it already basic, easily replaced by a simpler everyday word, hyper-niche, archaic, or not even a real word?"*

Zero paid LLM APIs. Every score is fast (<5 ms), deterministic, auditable, and grounded in open psycholinguistic and lexical datasets.

---

## Why Raw Frequency Isn't Enough

Checking how often a word appears on the internet (`wordfreq` alone) works poorly for advanced (C1–C2) learners:
- It tells you to **"Learn" `House` (Zipf 5.71)**, which you already know.
- It tells you to **"Skip" `serendipity` (2.74), `inadvertent` (2.79), `ephemeral` (2.99), `orthogonal` (2.98), and `epistemic` (2.56)** — even though **93–97% of native speakers know them** and they compress ideas no simple 1-word everyday replacement can express.
- It treats **`perambulate`** (archaic synonym for `walk`), **`Kilimanjaro`** (proper noun), **`LLM`** (modern acronym), and **`embassiment`** (spoken mishearing) identically as `Skip`.

### Real Results: Legacy `wordfreq`-only vs. 5-Stage Engine (`c1_c2` lens)

| Word | Old (`wordfreq`) | New (`c1_c2`) | Score | Family Zipf | Irreplaceability | Why |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| **`House`** | Learn (`5.71`) | **Already Core** | 35 | 5.80 | 50 | Core NGSL / CEFR A1 (becomes `Learn` in `everyday` mode) |
| **`serendipity`** | Skip (`2.74`) | **Learn** | 80 | 2.89 | 92 | Singleton concept · 93% native familiarity · Abstract (`1.62/5`) |
| **`inadvertent`** | Skip (`2.79`) | **Learn** | 82 | 3.53 | 83 | Family credit from `inadvertently` (`3.44`, 52 films, 97% known) |
| **`conundrum`** | Recognise (`3.00`) | **Learn** | 75 | 3.06 | 80 | No everyday 1-word swap · 93% known · Abstract (`1.93/5`) |
| **`ephemeral`** | Skip (`2.99`) | **Learn** | 70 | 3.13 | 81 | CEFR C2 · Unique concept (participle guard ignores verb `passing`) |
| **`dowry`** | Recognise (`3.13`) | **Recognise** | 68 | 3.16 | 88 | Concrete topic noun (`3.29/5`) · CEFR B2 |
| **`mitosis`** | Skip (`2.62`) | **Recognise** | 68 | 2.63 | 98 | Biology ontology (`Learn` when switched to `research` lens) |
| **`utilize`** | Recognise (`3.75`) | **Recognise** | 52 | 4.73 | 18 | Easily replaced by **`use`** (`5.81`) |
| **`ameliorate`** | Skip (`2.56`) | **Skip** | 21 | 2.88 | 14 | Rare & replaceable by **`improve`** (`4.79`) |
| **`perambulate`** | Skip (`1.33`) | **Skip** | 15 | 1.83 | 15 | Rare & replaceable by **`walk`** (`5.08`) |
| **`loquacious`** | Skip (`2.11`) | **Skip** | 22 | 2.15 | 19 | Rare & replaceable by **`talkative`** |
| **`Kilimanjaro`** | Skip (`2.72`) | **Proper Noun** | 10 | 2.72 | — | WordNet `instance_hypernym` proper noun |
| **`LLM`** | Skip (`2.29`) | **Acronym / Term** | 50 | 2.29 | — | Detected acronym / modern tech term |
| **`embassiment`** | Skip (`0.00`) | **Not a Word** | 0 | 0.00 | — | Phonetic matches: `embarrassment`, `embodiment`, `embankment`, `embezzlement` |

---

## 60-Second Quickstart

```bash
git clone https://github.com/Geronimo-Basso/word-worth-learning-v2.git
cd word-worth-learning-v2

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[all]"

# Download all open-source linguistic datasets locally into data/ (~3 seconds)
wwl fetch-data

# Check words from the CLI
wwl check serendipity inadvertent dowry perambulate embassiment

# Run the built-in Before vs. After benchmark
wwl benchmark

# Launch the local FastAPI workbench UI at http://127.0.0.1:8000
wwl serve --port 8000
```

---

## Python API

```python
from word_worth_learning import evaluate_word, batch_evaluate

result = evaluate_word("serendipity", profile="c1_c2")
print(result.tier_label)              # "Learn"
print(result.worth_score)             # 80
print(result.effective_zipf)          # 2.89 (serendipity + serendipitous)
print(result.native_known_pct)        # 93.0
print(result.concreteness)            # 1.62 (1 = abstract, 5 = physical)
print(result.irreplaceability_score)  # 92 ("Unique Concept")
print(result.verdict_headline)

# Switch learner lens ("c1_c2" | "research" | "everyday")
print(evaluate_word("mitosis", profile="c1_c2").tier_label)     # "Recognise"
print(evaluate_word("mitosis", profile="research").tier_label)  # "Learn"
print(evaluate_word("House", profile="everyday").tier_label)    # "Learn"
print(evaluate_word("House", profile="c1_c2").tier_label)       # "Already Core"
```

---

## HTTP API (`wwl serve`)

- `GET /` — Interactive single-word inspector & paragraph/batch goldmine extractor UI
- `GET /api/evaluate?word=serendipity&profile=c1_c2` — Full 5-stage JSON breakdown
- `POST /api/batch` — Evaluate a word list or raw essay/podcast paragraph (`{"text": "...", "profile": "c1_c2"}`)
- `GET /api/presets` — Built-in curated test suites & sample essay paragraph
- `GET /api/health` — Loaded offline lexicon counts

---

## How the 5-Stage Pipeline Works

Full technical breakdown and library/acronym glossary live in [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md).

0. **Stage 0 · Gatekeeper & Phonetics:** Strips punctuation, routes numbers, proper nouns, acronyms/tech terms, and catches non-words using **Double Metaphone (`jellyfish`)** + **RapidFuzz** edit distance.
1. **Stage 1 · Root & Word-Family Frequency:** Resolves roots via `lemminflect` + WordNet + AWL families and sums linear per-billion `wordfreq` probabilities across the family (`inadvertent` + `inadvertently`).
2. **Stage 2 · Living Usage, Familiarity & Abstractness:** Combines **SUBTLEX-US `CD%`** (film dispersion), **Brysbaert 40k** (`Percent_known` & `Conc.M` 1–5), and **WordNet hypernym ontology** (biology, anatomy, chemistry, botany, geology, archaic flags).
3. **Stage 3 · Curated Discourse & CEFR Anchors:** Cross-references **NGSL**, **NGSL-Spoken**, **NAWL**, **Coxhead AWL**, and open **CEFR (CEFR-J 1.5 + Octanove C1–C2)**.
4. **Stage 4 · Irreplaceability / Conceptual Compression:** Ranks WordNet synsets by SemCor sense counts, checks same-synset swaps with an **all-POS sense dominance & verb-participle guard**, and ranks simpler everyday swaps by naturalness.
5. **Stage 5 · Learner-Profile Verdict + Syllables:** Applies `c1_c2`, `research`, or `everyday` cutoffs from [`config/scoring.json`](./config/scoring.json) and attaches syllable splits & stress via **CMUdict** (`pronouncing` + `pyphen`).

---

## Project Layout

```text
word-worth-learning/
├── pyproject.toml                     # Installable package & `wwl` CLI config
├── LICENSE                            # MIT License
├── config/
│   ├── scoring.json                   # Editable cutoffs for the 5-stage engine
│   └── thresholds.json                # Legacy v1 Zipf cutoffs
├── data/
│   └── ATTRIBUTION.md                 # Citations & licenses for all external datasets
├── scripts/
│   └── fetch_data.py                  # Reproducible dataset downloader (`wwl fetch-data`)
├── src/word_worth_learning/
│   ├── engine.py                      # 5-stage offline scoring engine
│   ├── lexicons.py                    # Offline lexicon & phonetic index loader
│   ├── config.py                      # ScoringConfig loader
│   ├── datasets.py                    # Dataset downloader & cache resolver
│   ├── cli.py                         # `wwl` CLI entrypoint
│   ├── server.py                      # FastAPI server
│   ├── legacy.py                      # Preserved v1 scorer + static JSON exporter
│   └── web/index.html                 # Interactive workbench UI
├── tests/                             # 52 automated unit & API tests
├── docs/
│   ├── ARCHITECTURE.md                # Pipeline walkthrough & glossary of every library/acronym
│   └── DICTATION_APP_HANDOFF.md       # Downstream integration contract
└── examples/
    └── dictation-app-ts/              # Reference TypeScript frontend components
```

---

## Testing & Attribution

```bash
pytest -v
```

- Code is licensed under the **MIT License** ([`LICENSE`](./LICENSE)).
- External open/academic datasets (`SUBTLEX-US`, `Brysbaert 40k`, `CEFR-J`, `Octanove`, `NGSL`, `NAWL`, `AWL`, `WordNet`, `wordfreq`, `CMUdict`) are downloaded locally via `wwl fetch-data` and credited in [`data/ATTRIBUTION.md`](./data/ATTRIBUTION.md).
- Contributions welcome — see [`CONTRIBUTING.md`](./CONTRIBUTING.md).
