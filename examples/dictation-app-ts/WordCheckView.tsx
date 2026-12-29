import { useEffect, useMemo, useState } from 'react';
import { WORD_VALUE_CONFIG } from '../config';
import {
  evaluateWorthLearning,
  useFullEnglishDict,
  type WorthLearningTier,
} from '../engine/worthLearning';
import {
  fetchWordDefinition,
  type DictionaryDefinition,
} from '../engine/dictionaryLookup';

function tierPillClass(tier: WorthLearningTier): string {
  if (tier === 'learn') return 'bg-[#34c759]/12 text-[#248a3d] dark:text-[#34c759]';
  if (tier === 'recognise') return 'bg-[#0071e3]/12 text-[#0071e3]';
  return 'bg-black/[0.06] dark:bg-white/[0.1] text-[#86868b]';
}

const EXAMPLE_WORDS = ['experienced', 'shoes', 'abided', 'apathy', 'inadvertent', 'perambulate'];

export function WordCheckView() {
  const { dict, loading } = useFullEnglishDict();
  const [query, setQuery] = useState('');
  const [definition, setDefinition] = useState<DictionaryDefinition | null>(null);
  const [defLoading, setDefLoading] = useState(false);

  const trimmed = query.trim();

  const result = useMemo(() => {
    if (!trimmed) return null;
    return evaluateWorthLearning(trimmed, undefined, WORD_VALUE_CONFIG, dict);
  }, [trimmed, dict]);

  // Debounced live dictionary meaning lookup
  useEffect(() => {
    if (!result || result.tier === 'number') {
      setDefinition(null);
      setDefLoading(false);
      return;
    }
    let cancelled = false;
    setDefLoading(true);
    const timer = window.setTimeout(() => {
      fetchWordDefinition(result.lower, result.lemma).then((def) => {
        if (cancelled) return;
        setDefinition(def);
        setDefLoading(false);
      });
    }, 320);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [result]);

  const zipfPct =
    result && result.zipf !== null
      ? Math.min(100, Math.max(0, (result.zipf / 7) * 100))
      : 0;

  return (
    <section className="space-y-6">
      <div className="text-center space-y-1 pt-1">
        <h1 className="text-2xl font-semibold tracking-tight">Worth Learning?</h1>
        <p className="text-xs text-[#86868b]">
          Check any English word’s real-world frequency before spending time memorizing it.
        </p>
      </div>

      {/* Centered Apple Pill Input */}
      <div className="space-y-3">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Type any English word (e.g. experienced, abided, nurturing)…"
          autoFocus
          className="w-full px-5 py-3.5 rounded-full bg-white dark:bg-[#1c1c1e] border border-black/[0.08] dark:border-white/[0.1] text-sm placeholder:text-[#86868b] shadow-[0_2px_10px_rgba(0,0,0,0.04)] focus:outline-none focus:border-[#1d1d1f] dark:focus:border-[#f5f5f7]"
        />

        {!trimmed && (
          <div className="flex flex-wrap items-center justify-center gap-1.5 text-xs">
            <span className="text-[#86868b] mr-1">Try:</span>
            {EXAMPLE_WORDS.map((w) => (
              <button
                key={w}
                type="button"
                onClick={() => setQuery(w)}
                className="px-2.5 py-1 rounded-full bg-black/[0.05] dark:bg-white/[0.08] text-[#1d1d1f] dark:text-[#f5f5f7] hover:opacity-75 transition-opacity cursor-pointer"
              >
                {w}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Live Result Card */}
      {result && (
        <div className="rounded-2xl bg-white dark:bg-[#1c1c1e] border border-black/[0.06] dark:border-white/[0.08] p-5 space-y-5">
          {/* Headline + Tier Badge */}
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="text-2xl font-semibold tracking-tight">{result.original}</div>
              {result.lemma !== result.lower && (
                <div className="text-xs text-[#86868b] mt-0.5">
                  Scored using base form <span className="font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">{result.lemma}</span>
                </div>
              )}
            </div>
            <span
              className={`px-3 py-1 rounded-full text-xs font-semibold shrink-0 ${tierPillClass(
                result.tier
              )}`}
            >
              {result.tierLabel}
            </span>
          </div>

          {/* 4-Step Transparent Pipeline */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <div className="rounded-xl bg-black/[0.03] dark:bg-white/[0.05] px-3.5 py-2.5">
              <div className="text-[#86868b]">1. Lowercase</div>
              <div className="font-medium mt-0.5">{result.lower}</div>
            </div>
            <div className="rounded-xl bg-black/[0.03] dark:bg-white/[0.05] px-3.5 py-2.5">
              <div className="text-[#86868b]">2. Base form (simplemma)</div>
              <div className="font-medium mt-0.5">{result.lemma}</div>
            </div>
            <div className="rounded-xl bg-black/[0.03] dark:bg-white/[0.05] px-3.5 py-2.5">
              <div className="text-[#86868b]">3. Zipf score (wordfreq)</div>
              <div className="font-medium mt-0.5 tabular-nums">
                {loading && !result.foundInDict
                  ? 'Loading dictionary…'
                  : result.zipf !== null
                    ? `${result.zipf.toFixed(2)} / 7`
                    : 'N/A'}
              </div>
            </div>
          </div>

          {/* Visual 0-7 Scale with 3.0 and 4.5 Cutoffs */}
          {result.zipf !== null && (
            <div className="space-y-1.5">
              <div className="relative h-2 w-full rounded-full bg-black/[0.06] dark:bg-white/[0.08] overflow-hidden">
                {/* Threshold ticks at 3.0 (42.8%) and 4.5 (64.3%) */}
                <div
                  className="absolute top-0 bottom-0 w-px bg-black/20 dark:bg-white/25 z-10"
                  style={{ left: `${(WORD_VALUE_CONFIG.recogniseMinZipf / 7) * 100}%` }}
                />
                <div
                  className="absolute top-0 bottom-0 w-px bg-black/20 dark:bg-white/25 z-10"
                  style={{ left: `${(WORD_VALUE_CONFIG.learnMinZipf / 7) * 100}%` }}
                />
                <div
                  className="h-full rounded-full bg-[#1d1d1f] dark:bg-[#f5f5f7] transition-all duration-200"
                  style={{ width: `${zipfPct}%` }}
                />
              </div>
              <div className="flex items-center justify-between text-[11px] text-[#86868b] tabular-nums">
                <span>1 · Very rare</span>
                <span>{WORD_VALUE_CONFIG.recogniseMinZipf} · Recognise</span>
                <span>{WORD_VALUE_CONFIG.learnMinZipf} · Learn</span>
                <span>7 · Everyday</span>
              </div>
            </div>
          )}

          <div className="text-xs text-[#86868b] pt-1 border-t border-black/[0.06] dark:border-white/[0.08]">
            {result.ruleSummary}
          </div>

          {/* Optional Live Meaning */}
          {(defLoading || definition) && (
            <div className="pt-2 border-t border-black/[0.06] dark:border-white/[0.08] space-y-1 text-xs">
              <div className="text-[#86868b] font-medium">Meaning</div>
              {defLoading ? (
                <div className="text-[#86868b]">Looking up definition…</div>
              ) : definition ? (
                <div className="space-y-1">
                  <div className="text-[#1d1d1f] dark:text-[#f5f5f7] leading-relaxed">
                    {definition.partOfSpeech && (
                      <span className="italic text-[#86868b] mr-1.5">
                        {definition.partOfSpeech}
                      </span>
                    )}
                    {definition.definition}
                  </div>
                  {definition.example && (
                    <div className="text-[#86868b] italic">“{definition.example}”</div>
                  )}
                </div>
              ) : null}
            </div>
          )}
        </div>
      )}

      {/* Scale Explanation Card */}
      <div className="rounded-2xl bg-white dark:bg-[#1c1c1e] border border-black/[0.06] dark:border-white/[0.08] p-5 space-y-3 text-xs">
        <div className="font-semibold text-sm">How the Zipf scale (1–7) works</div>
        <p className="text-[#86868b] leading-relaxed">
          Scores come from <span className="font-mono">wordfreq</span> (blending subtitles,
          Wikipedia, books, news, and web text) after reducing the word to its base form with{' '}
          <span className="font-mono">simplemma</span>. Each +1 on the scale means roughly{' '}
          <strong className="text-[#1d1d1f] dark:text-[#f5f5f7]">10× more common</strong> in real
          English.
        </p>

        <div className="divide-y divide-black/[0.06] dark:divide-white/[0.08] pt-1">
          <div className="py-2.5 flex items-center justify-between gap-3">
            <div>
              <span className="font-medium text-[#248a3d] dark:text-[#34c759]">Learn</span>
              <span className="text-[#86868b] ml-2">Core everyday vocabulary worth actively using</span>
            </div>
            <span className="tabular-nums text-[#86868b] shrink-0">
              ≥ {WORD_VALUE_CONFIG.learnMinZipf} (house 5.71)
            </span>
          </div>
          <div className="py-2.5 flex items-center justify-between gap-3">
            <div>
              <span className="font-medium text-[#0071e3]">Recognise</span>
              <span className="text-[#86868b] ml-2">Useful to understand when reading or listening</span>
            </div>
            <span className="tabular-nums text-[#86868b] shrink-0">
              {WORD_VALUE_CONFIG.recogniseMinZipf}–{WORD_VALUE_CONFIG.learnMinZipf} (abide 3.59)
            </span>
          </div>
          <div className="py-2.5 flex items-center justify-between gap-3">
            <div>
              <span className="font-medium text-[#86868b]">Skip</span>
              <span className="text-[#86868b] ml-2">Rare or niche words — low priority for study</span>
            </div>
            <span className="tabular-nums text-[#86868b] shrink-0">
              &lt; {WORD_VALUE_CONFIG.recogniseMinZipf} (perambulate 1.33)
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
