import { useMemo, useState } from 'react';
import { Volume2 } from 'lucide-react';
import { useFullEnglishDict } from '../engine/worthLearning';
import { analyzeWordSyllables, formatOrdinal } from '../engine/syllableLookup';

const SAMPLE_WORDS = [
  'flabbergasted',
  'extraordinary',
  'comfortable',
  'experienced',
  'entrepreneur',
  'pronunciation',
];

export function SyllablesView() {
  const { dict, loading } = useFullEnglishDict();
  const [query, setQuery] = useState('');

  const trimmed = query.trim();

  const analysis = useMemo(() => {
    if (!trimmed) return null;
    return analyzeWordSyllables(trimmed, dict);
  }, [trimmed, dict]);

  const speakWord = (text: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'en-US';
    utterance.rate = 0.88;
    window.speechSynthesis.speak(utterance);
  };

  // Only highlight primary stress chip when pyphen parts match CMUdict syllable count
  const canHighlightStress =
    analysis !== null &&
    analysis.stressIndex > 0 &&
    analysis.parts.length === analysis.count;

  return (
    <section className="space-y-6">
      <div className="text-center space-y-1 pt-1">
        <h1 className="text-2xl font-semibold tracking-tight">How Many Syllables?</h1>
        <p className="text-xs text-[#86868b]">
          Break down any English word into syllables and see where the primary stress falls.
        </p>
      </div>

      {/* Centered Apple Pill Input */}
      <div className="space-y-3">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Type any English word (e.g. flabbergasted)…"
          autoFocus
          className="w-full px-5 py-3.5 rounded-full bg-white dark:bg-[#1c1c1e] border border-black/[0.08] dark:border-white/[0.1] text-sm placeholder:text-[#86868b] shadow-[0_2px_10px_rgba(0,0,0,0.04)] focus:outline-none focus:border-[#1d1d1f] dark:focus:border-[#f5f5f7]"
        />

        {!trimmed && (
          <div className="flex flex-wrap items-center justify-center gap-1.5 text-xs">
            <span className="text-[#86868b] mr-1">Try:</span>
            {SAMPLE_WORDS.map((w) => (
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

      {/* Syllable Result Card */}
      {analysis && analysis.count > 0 && (
        <div className="rounded-2xl bg-white dark:bg-[#1c1c1e] border border-black/[0.06] dark:border-white/[0.08] p-6 space-y-6">
          {/* Top Row: Big Count + Pronounce Button */}
          <div className="flex items-start justify-between gap-4">
            <div>
              <div className="flex items-baseline gap-2.5">
                <span className="text-4xl font-semibold tracking-tight tabular-nums">
                  {analysis.count}
                </span>
                <span className="text-sm text-[#86868b]">
                  {analysis.count === 1 ? 'syllable' : 'syllables'}
                </span>
              </div>
              <div className="text-xs text-[#86868b] mt-1">
                {loading && analysis.source === 'estimated'
                  ? 'Loading dictionary…'
                  : analysis.source === 'dictionary'
                    ? 'CMU Pronouncing Dictionary'
                    : 'Estimated from vowel pattern'}
              </div>
            </div>

            <button
              type="button"
              onClick={() => speakWord(analysis.word)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full bg-black/[0.06] dark:bg-white/[0.1] text-xs font-medium hover:opacity-80 transition-opacity cursor-pointer shrink-0"
              title="Hear pronunciation"
            >
              <Volume2 className="w-3.5 h-3.5" />
              <span>Listen</span>
            </button>
          </div>

          {/* Visual Syllable Chips */}
          <div className="py-4 border-y border-black/[0.06] dark:border-white/[0.08] flex flex-wrap items-center justify-center gap-2">
            {analysis.parts.map((part, idx) => {
              const isStressed = canHighlightStress && idx + 1 === analysis.stressIndex;
              return (
                <div key={`${part}-${idx}`} className="inline-flex items-center gap-2">
                  <span
                    className={`px-3.5 py-2 rounded-xl text-lg sm:text-xl tracking-tight transition-colors ${
                      isStressed
                        ? 'bg-[#1d1d1f] dark:bg-[#f5f5f7] text-white dark:text-black font-semibold'
                        : 'bg-black/[0.04] dark:bg-white/[0.07] text-[#1d1d1f] dark:text-[#f5f5f7]'
                    }`}
                  >
                    {part}
                  </span>
                  {idx < analysis.parts.length - 1 && (
                    <span className="text-[#86868b] select-none">·</span>
                  )}
                </div>
              );
            })}
          </div>

          {/* Breakdown Metadata */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-xl bg-black/[0.03] dark:bg-white/[0.05] px-3.5 py-2.5">
              <div className="text-[#86868b]">Divided as</div>
              <div className="font-medium mt-0.5 tracking-wide">
                {analysis.parts.join(' · ')}
              </div>
            </div>
            <div className="rounded-xl bg-black/[0.03] dark:bg-white/[0.05] px-3.5 py-2.5">
              <div className="text-[#86868b]">Primary stress</div>
              <div className="font-medium mt-0.5">
                {analysis.stressIndex > 0
                  ? `${formatOrdinal(analysis.stressIndex)} syllable`
                  : analysis.count === 1
                    ? 'Single syllable'
                    : 'Not marked'}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Subtle Helper Card */}
      <div className="rounded-2xl bg-white dark:bg-[#1c1c1e] border border-black/[0.06] dark:border-white/[0.08] p-5 space-y-2 text-xs text-[#86868b] leading-relaxed">
        <div className="font-semibold text-sm text-[#1d1d1f] dark:text-[#f5f5f7]">
          Why syllables matter for spelling &amp; listening
        </div>
        <p>
          Breaking long words into syllables (<span className="font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">flab · ber · gast · ed</span>) turns one hard spelling into short phonetic chunks, while noticing the{' '}
          <span className="font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">highlighted stressed syllable</span> helps your ear catch fast native speech (where unstressed syllables often shrink).
        </p>
      </div>
    </section>
  );
}
