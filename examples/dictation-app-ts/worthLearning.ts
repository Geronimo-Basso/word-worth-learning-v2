import { useEffect, useState } from 'react';
import { WORD_VALUE_CONFIG } from '../config';
import { WORD_SCORES, type WordFrequencyInfo } from '../data/wordScores';
import { extractExactWord, isNumberOrOrdinal, toVocabKey } from './wordValidator';

export type WorthLearningTier = 'learn' | 'recognise' | 'skip' | 'number';

export interface WorthLearningBreakdown {
  original: string;
  lower: string;
  lemma: string;
  zipf: number | null;
  tier: WorthLearningTier;
  tierLabel: 'Learn' | 'Recognise' | 'Skip' | 'Number';
  ruleSummary: string;
  foundInDict: boolean;
}

export interface WorthLearningThresholds {
  learnMinZipf: number;
  recogniseMinZipf: number;
}

export interface FullEnglishDict {
  z: Record<string, number>;  // lower_word -> lemmatized Zipf score
  l: Record<string, string>;  // lower_word -> simplemma base form (only stored when lemma !== lower)
  s?: Record<string, string>; // lower_word -> "1" or "count|split|stress"
}

const SLASH_NUMBER_RE = /^\d+\/\d+$/;
const COMMA_NUMBER_RE = /^\d{1,3}(,\d{3})+$/;

let fullDictCache: FullEnglishDict | null = null;
let fullDictPromise: Promise<FullEnglishDict | null> | null = null;

export function loadFullEnglishDict(): Promise<FullEnglishDict | null> {
  if (fullDictCache) return Promise.resolve(fullDictCache);
  if (fullDictPromise) return fullDictPromise;

  fullDictPromise = fetch('/wordfreq-en.json')
    .then((res) => (res.ok ? (res.json() as Promise<FullEnglishDict>) : null))
    .then((data) => {
      if (data) fullDictCache = data;
      return data;
    })
    .catch(() => null);

  return fullDictPromise;
}

export function useFullEnglishDict(): { dict: FullEnglishDict | null; loading: boolean } {
  const [dict, setDict] = useState<FullEnglishDict | null>(fullDictCache);
  const [loading, setLoading] = useState(!fullDictCache);

  useEffect(() => {
    if (fullDictCache) {
      setDict(fullDictCache);
      setLoading(false);
      return;
    }
    let cancelled = false;
    loadFullEnglishDict().then((loaded) => {
      if (cancelled) return;
      setDict(loaded);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return { dict, loading };
}

function isNumericToken(clean: string): boolean {
  return (
    isNumberOrOrdinal(clean) ||
    SLASH_NUMBER_RE.test(clean) ||
    COMMA_NUMBER_RE.test(clean)
  );
}

/**
 * Classifies any English word using simplemma lemmatization + wordfreq Zipf
 * frequency (checking lesson scores first, then the full 58k English dictionary).
 */
export function evaluateWorthLearning(
  rawWord: string,
  scoreMap: Record<string, WordFrequencyInfo> = WORD_SCORES,
  thresholds: WorthLearningThresholds = WORD_VALUE_CONFIG,
  fullDict: FullEnglishDict | null = fullDictCache
): WorthLearningBreakdown {
  const original = extractExactWord(rawWord);
  const lower = toVocabKey(rawWord);

  if (isNumericToken(original)) {
    return {
      original,
      lower,
      lemma: lower,
      zipf: null,
      tier: 'number',
      tierLabel: 'Number',
      ruleSummary: 'Number or ordinal token',
      foundInDict: true,
    };
  }

  let lemma = lower;
  let zipf = 0;
  let foundInDict = false;

  const lessonInfo = scoreMap[lower];
  if (lessonInfo) {
    lemma = lessonInfo.lemma;
    zipf = lessonInfo.zipf;
    foundInDict = zipf > 0;
  } else if (fullDict && lower in fullDict.z) {
    lemma = fullDict.l[lower] ?? lower;
    zipf = fullDict.z[lower];
    foundInDict = true;
  } else if (fullDict && lower.includes('-')) {
    // Hyphenated compound fallback
    const parts = lower.split('-').filter((p) => p && !/^\d+$/.test(p));
    const scores = parts.map((p) => fullDict.z[p] ?? 0).filter((s) => s > 0);
    if (scores.length > 0) {
      zipf = Math.min(...scores);
      foundInDict = true;
    }
  }

  if (zipf >= thresholds.learnMinZipf) {
    return {
      original,
      lower,
      lemma,
      zipf,
      tier: 'learn',
      tierLabel: 'Learn',
      ruleSummary: `Score ${zipf.toFixed(2)} ≥ ${thresholds.learnMinZipf} → Learn`,
      foundInDict,
    };
  }

  if (zipf >= thresholds.recogniseMinZipf) {
    return {
      original,
      lower,
      lemma,
      zipf,
      tier: 'recognise',
      tierLabel: 'Recognise',
      ruleSummary: `Score ${zipf.toFixed(2)} (${thresholds.recogniseMinZipf}–${thresholds.learnMinZipf}) → Recognise`,
      foundInDict,
    };
  }

  return {
    original,
    lower,
    lemma,
    zipf,
    tier: 'skip',
    tierLabel: 'Skip',
    ruleSummary: foundInDict
      ? `Score ${zipf.toFixed(2)} < ${thresholds.recogniseMinZipf} → Skip`
      : `Not in top 60,000 English words (< ${thresholds.recogniseMinZipf}) → Skip`,
    foundInDict,
  };
}
