/**
 * Central configuration for "Worth Learning" vocabulary tiers.
 * Zipf scores come from wordfreq (0 = unseen, ~1 = very rare, ~7 = "the"/"and").
 * Change these cutoffs anytime (e.g. lowering learnMinZipf to 4.0) without re-scoring.
 */
export const WORD_VALUE_CONFIG = {
  learnMinZipf: 4.5,
  recogniseMinZipf: 3.0,
} as const;
