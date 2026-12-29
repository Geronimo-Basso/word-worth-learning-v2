# Agent Handoff — `word-worth-learning` Library

This document explains everything currently implemented in `dictation-app` for evaluating whether an English word is **worth learning**, why each design decision was made, known weaknesses, and the exact contract needed when integrating the finished library back into `dictation-app`.

---

## 1. Origin & Product Context

This module started inside `/Users/geronimobassososa/Documents/code/dictation-app` (a minimalist YouTube dictation learning web app).

In `dictation-app`, learners build a **Personal Vocabulary Pool** starting from `0` words. Every exact word form they type or misspell is tracked separately (no lemmatization in the *spelling* pool, because spelling `experience` does not prove you can spell `experienced`).

However, learners also need an **intelligence layer** answering:
> *"I just encountered this word (`abided`, `nurturing`, `perambulate`, `experienced`). Is it actually worth spending time learning, only worth passively recognising, or rare enough to skip?"*

The user wants to turn this intelligence layer into a **clean, well-researched reusable library** here, then integrate it back into `dictation-app` (and potentially ship it as its own standalone micro-app / browser extension).

---

## 2. How the Current Implementation Works

### Scoring Pipeline (`python/scorer.py`)
1. **Clean & Lowercase:** Strips edge punctuation (`.,!?;:"'()[]—–-`), normalizes smart quotes, and lowercases (`House` -> `house`).
2. **Numeric Guard:** Digits, ordinals (`23rd`, `19th`), fractions (`20/20`), and formatted numbers (`30,000`) are classified as `number` so they aren't mislabeled as obscure vocabulary.
3. **Lemmatization (`simplemma`):** Reduces inflected forms to their English base form (`shoes` -> `shoe`, `abided` -> `abide`, `experienced` -> `experience`, `nurturing` -> `nurture`).
4. **Frequency Lookup (`wordfreq`):** Calls `zipf_frequency(lemma, "en")`, returning a logarithmic Zipf score from ~`1` (very rare) to ~`7` (`the`, `and`), blended across subtitles, Wikipedia, books, news, and web text (corpus stops in 2021).
   - Hyphenated compound fallback (`desk-dwelling`, `30-day`): if the full compound returns `0.0`, scores the non-numeric components and takes the minimum positive score.
5. **Tier Classification (`config/thresholds.json`):**
   - **Learn**: `zipf >= 4.5`
   - **Recognise**: `3.0 <= zipf < 4.5`
   - **Skip**: `zipf < 3.0`
6. **Syllable & Stress Analysis (`pronouncing` + `pyphen` + `syllables`):**
   - Uses CMU Pronouncing Dictionary (`pronouncing`) for exact syllable count and primary stress index (`1`-based).
   - Uses `pyphen` (`en_US`) for readable syllable divisions (`flab-ber-gast-ed`).
   - Falls back to `syllables.estimate` when a word is absent from CMUdict.

### Real Benchmark Outputs (Current Version)
| Input | Lower | Lemma (`simplemma`) | Zipf (`wordfreq`) | Tier | Syllables | Split | Primary Stress |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `House` | `house` | `house` | `5.71` | Learn | 1 | `house` | 1st |
| `experienced` | `experienced` | `experience` | `5.27` | Learn | 4 | `ex-pe-ri-enced` | 2nd |
| `shoes` | `shoes` | `shoe` | `4.24` | Recognise | 1 | `shoes` | 1st |
| `phenomenal` | `phenomenal` | `phenomenal` | `3.76` | Recognise | 4 | `phe-nom-e-nal` | 2nd |
| `abided` | `abided` | `abide` | `3.59` | Recognise | 3 | `a-bid-ed` | 2nd |
| `nurturing` | `nurturing` | `nurture` | `3.31` | Recognise | 3 | `nur-tur-ing` | 1st |
| `apathy` | `apathy` | `apathy` | `3.26` | Recognise | 3 | `ap-a-thy` | 1st |
| `dowry` | `dowry` | `dowry` | `3.13` | Recognise | 2 | `dow-ry` | 1st |
| `inadvertent` | `inadvertent` | `inadvertent` | `2.79` | Skip | 4 | `in-ad-ver-tent` | 3rd |
| `perambulate` | `perambulate` | `perambulate` | `1.33` | Skip | 4 | `per-am-bu-late` | 2nd |
| `flabbergasted` | `flabbergasted` | `flabbergast` | `1.06` | Skip | 4 | `flab-ber-gast-ed` | 1st |

### How `dictation-app` Runs This Without a Backend Today (`ts/`)
Because `dictation-app` is a pure static frontend (Vite + React + TypeScript), `scripts/score_vocab.py` precomputes a compact static dictionary (`public/wordfreq-en.json`) containing the top ~59,000 English words (~686 KB gzipped):

```json
{
  "z": { "experienced": 5.27, "shoes": 4.24 },
  "l": { "experienced": "experience", "shoes": "shoe" },
  "s": { "experienced": "4|ex-pe-ri-enced|2", "shoes": "1" }
}
```

At runtime, `ts/worthLearning.ts` lazy-loads `/wordfreq-en.json` once, caches it in memory, and applies thresholds from `ts/config.ts` dynamically so changing `4.5 -> 4.0` updates all labels immediately without regenerating data.

---

## 3. Known Limitations & Research Areas to Improve

These are the exact areas the user wants to refine while turning this into a standalone library:

1. **Threshold Calibration (`4.5` vs `4.0`):**
   - Words like `shoes` (`4.24`), `phenomenal` (`3.76`), and `extraordinary` (`4.36`) currently land in `Recognise` instead of `Learn`. Evaluate whether `4.0` (or frequency rank buckets like Top 3k / Top 10k / Beyond 10k) feels more accurate to learners.
2. **Word-Family Aggregation vs. Single Lemma:**
   - Currently `simplemma` only scores the single base lemma (`inadvertent` -> `2.79`). Summing/combining probabilities across a whole word family (`inadvertent` + `inadvertently`) or checking both exact form and lemma may yield fairer scores.
   - Note also: `simplemma` occasionally over-lemmatizes or under-lemmatizes (`flabbergasted` -> `flabbergast` which is much rarer at `1.06` than `flabbergasted` itself!). Checking `max(zipf(exact), zipf(lemma))` or comparing exact vs lemma frequency is a great improvement to investigate!
3. **Proper Nouns & Tech/Modern Words:**
   - Proper nouns (`Kilimanjaro`, `Spurlock`, `Karpathy`) and post-2021 tech terms (`vLLM`, `LLM`, `AutoResearch`, `slop`) score low or `0.0` in `wordfreq` (whose data stops in 2021) and currently get labeled `Skip` without explanation. Distinguishing **Proper Noun / Acronym / Domain Term** from genuinely rare English vocabulary would make results much smarter.
4. **Richer Signals & Explanations:**
   - Adding CEFR vocabulary profile tags (e.g., Oxford 3000 / Oxford 5000 / NGSL / AWL), Collins-style frequency bands, or spoken vs. written register hints.
   - Suggesting a simpler everyday synonym for `Skip` words (e.g., `perambulate` -> `walk`, `stroll`).
5. **Library Packaging & Distribution:**
   - Decide clean public API + package layout (e.g. installable Python package `word_worth_learning` + optional TypeScript/npm package or JSON artifact builder + optional FastAPI service).
   - Maintain a strong automated test suite covering edge cases.

---

## 4. Integration Contract Back to `dictation-app`

When this library is ready to plug back into `/Users/geronimobassososa/Documents/code/dictation-app`, keeping a clean output shape like this makes drop-in integration effortless:

```ts
export type WorthLearningTier = 'learn' | 'recognise' | 'skip' | 'number' | 'proper_noun';

export interface WordWorthResult {
  original: string;
  lower: string;
  lemma: string;
  zipf: number | null;
  tier: WorthLearningTier;
  tierLabel: string;
  ruleSummary: string;
  // Optional enrichments
  steps?: Array<{ label: string; value: string }>;
  syllables?: {
    count: number;
    parts: string[];
    stressIndex: number;
  };
  tags?: string[]; // e.g. ["Oxford 3000", "Academic", "Proper noun"]
}
```

And if `dictation-app` continues deploying as a static frontend, the library should retain a **static dictionary/bundle export step** (like `export_static_dictionary` in `python/scorer.py`) alongside any Python/API interface.
