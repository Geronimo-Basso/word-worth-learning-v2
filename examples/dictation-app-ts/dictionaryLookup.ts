export interface DictionaryDefinition {
  word: string;
  phonetic?: string;
  partOfSpeech: string;
  definition: string;
  example?: string;
}

const CACHE_KEY = 'dictation_dictionary_cache_v1';
const memoryCache = new Map<string, DictionaryDefinition | null>();

function readCache(): Record<string, DictionaryDefinition | null> {
  try {
    const raw = localStorage.getItem(CACHE_KEY);
    return raw ? (JSON.parse(raw) as Record<string, DictionaryDefinition | null>) : {};
  } catch {
    return {};
  }
}

function writeCacheEntry(key: string, value: DictionaryDefinition | null) {
  memoryCache.set(key, value);
  try {
    const current = readCache();
    current[key] = value;
    // Keep localStorage cache bounded to ~200 recent lookups
    const keys = Object.keys(current);
    if (keys.length > 200) {
      delete current[keys[0]];
    }
    localStorage.setItem(CACHE_KEY, JSON.stringify(current));
  } catch {
    // Ignore storage quota errors
  }
}

interface FreeDictApiEntry {
  word?: string;
  phonetic?: string;
  phonetics?: Array<{ text?: string }>;
  meanings?: Array<{
    partOfSpeech?: string;
    definitions?: Array<{ definition?: string; example?: string }>;
  }>;
}

async function queryFreeDictionary(term: string): Promise<DictionaryDefinition | null> {
  try {
    const res = await fetch(
      `https://api.dictionaryapi.dev/api/v2/entries/en/${encodeURIComponent(term)}`
    );
    if (!res.ok) return null;
    const data = (await res.json()) as FreeDictApiEntry[];
    const first = data[0];
    const meaning = first?.meanings?.[0];
    const def = meaning?.definitions?.[0];
    if (!meaning || !def?.definition) return null;

    const phonetic =
      first.phonetic || first.phonetics?.find((p) => p.text)?.text || undefined;

    return {
      word: first.word || term,
      phonetic,
      partOfSpeech: meaning.partOfSpeech || '',
      definition: def.definition,
      example: def.example,
    };
  } catch {
    return null;
  }
}

/**
 * Fetches a concise English definition from dictionaryapi.dev with localStorage caching.
 * Automatically falls back to the base lemma if an inflected form (e.g. "nurturing")
 * isn't indexed directly.
 */
export async function fetchWordDefinition(
  exactWord: string,
  lemma?: string
): Promise<DictionaryDefinition | null> {
  const key = exactWord.trim().toLowerCase();
  if (!key) return null;

  if (memoryCache.has(key)) return memoryCache.get(key) ?? null;

  const stored = readCache();
  if (key in stored) {
    memoryCache.set(key, stored[key]);
    return stored[key];
  }

  let result = await queryFreeDictionary(key);
  if (!result && lemma && lemma.toLowerCase() !== key) {
    result = await queryFreeDictionary(lemma.toLowerCase());
  }

  writeCacheEntry(key, result);
  return result;
}
