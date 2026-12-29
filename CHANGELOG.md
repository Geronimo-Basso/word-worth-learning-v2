# Changelog

All notable changes to `word-worth-learning` are documented here.

## [0.3.0] — 2026-12-29

Initial public open-source release of the 5-stage offline linguistic engine.

### Added
- **5-stage offline scoring engine** (`word_worth_learning.engine`):
  - **Stage 0:** Input cleaning, numeric/ordinal guard, proper-noun & acronym detection, and hybrid **Double Metaphone + RapidFuzz** spoken/spelling suggestions (`embassiment → embarrassment, embodiment, embezzlement`).
  - **Stage 1:** Derivational & inflectional **word-family Zipf aggregation** (`lemminflect` + WordNet + AWL + `wordfreq`), fixing single-lemma traps (`inadvertent` + `inadvertently`, `flabbergasted` vs. `flabbergast`, `incentivize` → `incentive`).
  - **Stage 2:** **Living usage, familiarity & concreteness** via SUBTLEX-US Contextual Diversity (`CD%`), Brysbaert 40k (`Percent_known` & `Conc.M`), and WordNet hypernym domain ontology.
  - **Stage 3:** **Curated discourse & CEFR anchors** (`NGSL`, `NGSL-Spoken`, `NAWL`, `Coxhead AWL`, `CEFR-J 1.5`, `Octanove C1–C2`).
  - **Stage 4:** **Deterministic irreplaceability / conceptual compression** scoring using SemCor sense-ranked WordNet synsets, all-POS sense dominance, verb-participle guards, and naturalness-ranked everyday swaps (`perambulate → walk`, `ameliorate → improve`, `loquacious → talkative`).
  - **Stage 5:** Switchable **learner profiles** (`c1_c2`, `research`, `everyday`), syllable/stress analysis (`CMUdict` + `pyphen`), and built-in legacy `wordfreq`-only before/after comparisons.
- **Installable Python package & CLI (`wwl`):** `wwl fetch-data`, `wwl check`, `wwl benchmark`, `wwl serve`.
- **FastAPI server & interactive workbench UI:** Single-word inspector, batch/paragraph goldmine extractor, tier filters, and preset benchmarks.
- **Externalized configuration (`config/scoring.json`)** and reproducible dataset fetcher (`scripts/fetch_data.py`).
- **GitHub Actions CI** running across Python 3.11 and 3.12.
