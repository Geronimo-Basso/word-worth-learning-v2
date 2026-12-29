# Contributing to `word-worth-learning`

Contributions, linguistic edge-case reports, and benchmark suites are welcome!

## Local Setup

```bash
git clone https://github.com/Geronimo-Basso/word-worth-learning-v2.git
cd word-worth-learning-v2

python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[all]"
wwl fetch-data
```

## Running Tests & Benchmarks

```bash
pytest -v
wwl benchmark
wwl serve --reload --port 8000
```

## Tuning Thresholds Without Touching Code

All key cutoffs (concreteness threshold, native familiarity floor, irreplaceability cutoff, learner-profile Zipf floors) live in [`config/scoring.json`](./config/scoring.json). You can test custom configs by setting `WWL_CONFIG_PATH=/path/to/scoring.json`.

## Principles for Pull Requests

1. **100% Offline & Open-Source:** Never require paid or proprietary LLM APIs in the core engine. Any new dataset must have a clear open/research license documented in [`data/ATTRIBUTION.md`](./data/ATTRIBUTION.md) and fetched via `src/word_worth_learning/datasets.py`.
2. **General Linguistic Rules Over Hardcoded Word Lists:** When a benchmark word fails (e.g., `ephemeral` falsely matching verb participle `passing`), fix the underlying linguistic mechanism and add a regression test in `tests/test_engine.py`.
3. **Keep Tests Fast & Deterministic:** All `pytest` tests should pass offline once `wwl fetch-data` has run.
