"""
Reproducible downloader for all open-source linguistic datasets used by word_worth_learning.

Run via CLI:
    wwl fetch-data
or directly:
    python scripts/fetch_data.py
"""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import nltk

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

DATASET_SOURCES: dict[str, list[str]] = {
    "subtlex.tsv": [
        "https://raw.githubusercontent.com/sakan811/Stress-Pattern-Occurrence-in-English-Words/master/SUBTLEXus74286wordstextversion.tsv",
    ],
    "concreteness.tsv": [
        "https://raw.githubusercontent.com/ArtsEngine/concreteness/master/Concreteness_ratings_Brysbaert_et_al_BRM.txt",
    ],
    "cefrj.csv": [
        "https://raw.githubusercontent.com/openlanguageprofiles/olp-en-cefrj/master/cefrj-vocabulary-profile-1.5.csv",
    ],
    "cefr_c1c2.csv": [
        "https://raw.githubusercontent.com/openlanguageprofiles/olp-en-cefrj/master/octanove-vocabulary-profile-c1c2-1.0.csv",
    ],
    "ngsl.csv": [
        "https://raw.githubusercontent.com/koba-ninkigumi/ngsl/master/NGSL-1.01.csv",
    ],
    "ngsl_spoken.txt": [
        "https://raw.githubusercontent.com/koba-ninkigumi/ngsl/master/NGSL-Spoken_1.2.txt",
    ],
    "nawl.csv": [
        "https://raw.githubusercontent.com/koba-ninkigumi/ngsl/master/NAWL-1.0.csv",
    ],
    "awl.json": [
        "https://raw.githubusercontent.com/lpmi-13/machine_readable_wordlists/master/Academic/AWL/AWL.json",
    ],
}


def resolve_data_dir(explicit: Path | None = None) -> Path:
    """Resolve data directory: explicit arg > WWL_DATA_DIR env > repo data/ > ~/.cache/word-worth-learning/data."""
    if explicit is not None:
        return explicit
    env = os.environ.get("WWL_DATA_DIR")
    if env:
        return Path(env).expanduser()
    repo_data = REPO_ROOT / "data"
    if repo_data.exists():
        return repo_data
    return Path.home() / ".cache" / "word-worth-learning" / "data"


def fetch_all_datasets(
    data_dir: Path | None = None,
    force: bool = False,
    verbose: bool = True,
) -> Path:
    target_dir = resolve_data_dir(data_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    for filename, urls in DATASET_SOURCES.items():
        dest = target_dir / filename
        if dest.exists() and not force:
            if verbose:
                print(f"  [ok]   {filename:20s} (already present)")
            continue
        downloaded = False
        last_err: Exception | None = None
        for url in urls:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "word-worth-learning/0.3.0"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = resp.read()
                dest.write_bytes(payload)
                downloaded = True
                if verbose:
                    print(f"  [done] {filename:20s} ({len(payload):,} bytes)")
                break
            except Exception as exc:  # pragma: no cover - network fallback
                last_err = exc
        if not downloaded:
            raise RuntimeError(f"Failed to download {filename}: {last_err}")

    nltk_dir = target_dir / "nltk_data"
    nltk_dir.mkdir(parents=True, exist_ok=True)
    if str(nltk_dir) not in nltk.data.path:
        nltk.data.path.insert(0, str(nltk_dir))
    try:
        if force:
            raise LookupError("force redownload")
        nltk.data.find("corpora/wordnet")
        if verbose:
            print(f"  [ok]   {'wordnet (NLTK)':20s} (already present)")
    except LookupError:
        nltk.download("wordnet", download_dir=str(nltk_dir), quiet=True)
        if verbose:
            print(f"  [done] {'wordnet (NLTK)':20s} (downloaded)")

    return target_dir
