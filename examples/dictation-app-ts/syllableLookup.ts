import { WORD_SCORES } from '../data/wordScores';
import type { FullEnglishDict } from './worthLearning';
import { extractExactWord, toVocabKey } from './wordValidator';

export interface SyllableAnalysis {
  word: string;
  lower: string;
  count: number;
  parts: string[];
  stressIndex: number; // 1-based primary stress index (0 if unknown)
  source: 'dictionary' | 'estimated';
}

/**
 * Lightweight English heuristic syllable estimator used only if a word is
 * outside the 58k CMUdict-backed dictionary (e.g. brand-new slang or rare names).
 */
export function estimateSyllablesFallback(word: string): number {
  const clean = word.toLowerCase().replace(/[^a-z]/g, '');
  if (!clean) return 0;
  if (clean.length <= 3) return 1;

  let trimmed = clean.replace(/(?:[^laeiouy]es|ed|[^laeiouy]e)$/, '');
  trimmed = trimmed.replace(/^y/, '');
  const vowelGroups = trimmed.match(/[aeiouy]{1,2}/g);
  return Math.max(1, vowelGroups ? vowelGroups.length : 1);
}

/**
 * Splits a word into syllable chunks, using precomputed CMUdict + pyphen data
 * when available and falling back gracefully for unseen words.
 */
export function analyzeWordSyllables(
  rawWord: string,
  fullDict?: FullEnglishDict | null
): SyllableAnalysis {
  const word = extractExactWord(rawWord);
  const lower = toVocabKey(rawWord);

  if (!lower || /^\d/.test(lower)) {
    return {
      word,
      lower,
      count: 0,
      parts: word ? [word] : [],
      stressIndex: 0,
      source: 'estimated',
    };
  }

  // 1. Check instant lesson word map
  const lessonInfo = WORD_SCORES[lower];
  if (lessonInfo && typeof lessonInfo.syllables === 'number') {
    const parts = lessonInfo.split ? lessonInfo.split.split('-').filter(Boolean) : [lower];
    return {
      word,
      lower,
      count: lessonInfo.syllables,
      parts,
      stressIndex: lessonInfo.stress ?? 0,
      source: 'dictionary',
    };
  }

  // 2. Check full 58k English dictionary
  const packed = fullDict?.s?.[lower];
  if (packed) {
    if (packed === '1') {
      return {
        word,
        lower,
        count: 1,
        parts: [lower],
        stressIndex: 1,
        source: 'dictionary',
      };
    }
    const [cntStr, splitStr, stressStr] = packed.split('|');
    const count = Math.max(1, Number(cntStr) || 1);
    const parts = splitStr ? splitStr.split('-').filter(Boolean) : [lower];
    const stressIndex = Number(stressStr) || 0;
    return {
      word,
      lower,
      count,
      parts,
      stressIndex,
      source: 'dictionary',
    };
  }

  // 3. Heuristic fallback for any word outside the 58k dictionary
  const estimated = estimateSyllablesFallback(lower);
  return {
    word,
    lower,
    count: estimated,
    parts: [lower],
    stressIndex: 0,
    source: 'estimated',
  };
}

export function formatOrdinal(n: number): string {
  if (n === 1) return '1st';
  if (n === 2) return '2nd';
  if (n === 3) return '3rd';
  return `${n}th`;
}
