#!/usr/bin/env python3
"""Download all open-source linguistic datasets locally into `data/`."""

from pathlib import Path
import sys

# Allow running directly even before `pip install -e .`
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from word_worth_learning.datasets import fetch_all_datasets  # noqa: E402


if __name__ == "__main__":
    force = "--force" in sys.argv[1:]
    print("Downloading open-source linguistic datasets...")
    dest = fetch_all_datasets(force=force, verbose=True)
    print(f"Done! Datasets ready in: {dest}")
