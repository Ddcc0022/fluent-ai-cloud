/**
 * Deterministic, client-side writing quick-check (no network, no model).
 *
 * This is the browser fallback used when POST /api/v1/writing/quick-check
 * reports `grammar.available=false` (no LanguageTool / gateway). Rules mirror
 * the Python core (`ai_tutor.grammar_matches`) and add a small set of
 * high-precision tense checks and spelling hints. Everything returns exact
 * offsets into the original text so the Studio can highlight and apply fixes.
 */

export type LocalGrammarKind = "article" | "tense" | "spelling" | "style";

export type LocalGrammarMatch = {
  rule_id: string;
  kind: LocalGrammarKind;
  /** Offset of the issue in the original text (UTF-16 code units). */
  offset: number;
  length: number;
  /** Vietnamese explanation shown to the learner. */
  message: string;
  /** Suggested replacements; the first is the primary fix. */
  replacements: string[];
  /** The exact text at [offset, offset + length). */
  evidence: string;
};

export type LocalWritingStats = {
  word_count: number;
  sentence_count: number;
  average_sentence_length: number;
  type_token_ratio: number;
};

export type LocalWritingQuickCheck = {
  matches: LocalGrammarMatch[];
  stats: LocalWritingStats;
  engine: "local_rules";
  available: true;
  code: "local_rules";
  message: string;
};

const MAX_MATCHES = 200;

const FRONT_VOWELS = "aeiou";
// Pronunciation exceptions where "a" is correct before a vowel letter.
const CONSONANT_SOUND_PREFIXES = ["uni", "use", "usu", "one", "euro", "ew", "once"];
// Pronunciation exceptions where "an" is correct before a consonant letter (silent h).
const SILENT_H_PREFIXES = ["hour", "honest", "honor", "honour", "heir"];
const IRREGULAR_PAST: Record<string, string> = {
  go: "went", do: "did", have: "had", see: "saw", eat: "ate", take: "took",
  come: "came", make: "made", get: "got", give: "gave", know: "knew", think: "thought",
  buy: "bought", bring: "brought", find: "found", feel: "felt", leave: "left",
  write: "wrote", speak: "spoke", run: "ran", swim: "swam", begin: "began",
  drink: "drank", drive: "drove", choose: "chose", break: "broke", wear: "wore",
};
const MISSPELLINGS: Record<string, string> = {
  teh: "the", adn: "and", taht: "that", thier: "their", becuase: "because",
  wich: "which", recieve: "receive", beleive: "believe", seperate: "separate",
  definately: "definitely", occured: "occurred", enviroment: "environment",
  goverment: "government", tommorow: "tomorrow", tomorow: "tomorrow",
  wierd: "weird", freind: "friend", truely: "truly", untill: "until",
  allways: "always", begining: "beginning", calender: "calendar",
  accomodate: "accommodate", arguement: "argument", existance: "existence",
  independant: "independent", neccessary: "necessary", sucessful: "successful",
  writting: "writing", studing: "studying", libary: "library", alot: "a lot",
  "dont": "don't", "doesnt": "doesn't", "didnt": "didn't", "cant": "can't",
  "wont": "won't", "im": "I'm", "ive": "I've", "youre": "you're", "theyre": "they're",
};

function pushMatch(list: LocalGrammarMatch[], match: LocalGrammarMatch) {
  if (match.length <= 0 || match.offset < 0) return;
  list.push(match);
}

function scan(text: string, pattern: RegExp, fn: (match: RegExpExecArray) => void) {
  // Fresh instance per scan so lastIndex never leaks between calls.
  const re = new RegExp(pattern.source, pattern.flags.includes("g") ? pattern.flags : `${pattern.flags}g`);
  let found: RegExpExecArray | null;
  while ((found = re.exec(text)) !== null) {
    if (found[0].length === 0) { re.lastIndex += 1; continue; }
    fn(found);
  }
}

function articleFix(article: string, noun: string): string | null {
  const lower = noun.toLowerCase();
  const startsVowel = FRONT_VOWELS.includes(lower[0] ?? "");
  // Note: "a/an" is decided by the *sound* of the next word, not just its first letter.
  // A small closed exception list keeps the rule high-precision without a pronunciation dictionary.
  const consonantSound = CONSONANT_SOUND_PREFIXES.some((prefix) => lower.startsWith(prefix));
  const silentH = SILENT_H_PREFIXES.some((prefix) => lower.startsWith(prefix));
  const usesAn = startsVowel && !consonantSound || silentH;
  const wrong = article.toLowerCase() === "a" ? usesAn : !usesAn;
  if (!wrong) return null;
  const fixed = article.toLowerCase() === "a" ? "an" : "a";
  return `${article[0] === article[0]?.toUpperCase() ? fixed[0]!.toUpperCase() + fixed.slice(1) : fixed} ${noun}`;
}

function pastForm(verb: string): string {
  const lower = verb.toLowerCase();
  const irregular = IRREGULAR_PAST[lower];
  if (irregular) return irregular;
  if (lower.endsWith("e")) return `${lower}d`;
  if (/[^aeiou]y$/.test(lower)) return `${lower.slice(0, -1)}ied`;
  return `${lower}ed`;
}

function threeForm(verb: string): string {
  const lower = verb.toLowerCase();
  if (lower === "have") return "has";
  if (lower === "do") return "does";
  if (lower === "go") return "goes";
  if (/(s|sh|ch|x|z|o)$/.test(lower)) return `${lower}es`;
  if (/[^aeiou]y$/.test(lower)) return `${lower.slice(0, -1)}ies`;
  return `${lower}s`;
}

function grammarMatches(text: string): LocalGrammarMatch[] {
  const found: LocalGrammarMatch[] = [];

  // 1. a / an — article + next word, with pronunciation exceptions.
  scan(text, /\b(a|an|A|An)\s+([A-Za-z]+)\b/g, (m) => {
    const article = m[1]!;
    const noun = m[2]!;
    const fixed = articleFix(article, noun);
    if (!fixed) return;
    pushMatch(found, {
      rule_id: "local.article.a_vs_an", kind: "article", offset: m.index, length: m[0].length,
      message: 'Dùng "an" trước âm nguyên âm và "a" trước âm phụ âm.', replacements: [fixed], evidence: m[0],
    });
  });

  // 2. Third-person singular -s/-es for a small, closed verb list.
  scan(text, /\b(he|she|it|He|She|It|This|this|That|that)\s+(do|have|go|like|want|need|know|say|make|take|know|love|live|work|study|watch|fix)\b/g, (m) => {
    const subject = m[1]!;
    const verb = m[2]!;
    pushMatch(found, {
      rule_id: "local.tense.third_person_s", kind: "tense", offset: m.index, length: m[0].length,
      message: "Ngôi thứ ba số ít (he/she/it) cần động từ thêm -s/-es (hiện tại đơn).",
      replacements: [`${subject} ${threeForm(verb.toLowerCase())}`], evidence: m[0],
    });
  });

  // 3. Past-time marker + base verb in the same clause: "yesterday I go".
  scan(text, /\b(yesterday|last (?:night|week|month|year)|ago)\b([^.!?]{0,48}?)\b(go|see|eat|take|come|make|do|have|get|give|know|write|speak|buy|bring|think|feel|find|leave|say|run|swim|begin|drink|drive|choose|break|wear)\b/gi, (m) => {
    const marker = m[1]!;
    const between = m[2] ?? "";
    const verb = m[3]!;
    // Only flag when the verb is not already inflected and reads as the main verb.
    const past = pastForm(verb.toLowerCase());
    const replacement = `${marker}${between}${verb[0] === verb[0]?.toUpperCase() ? past[0]!.toUpperCase() + past.slice(1) : past}`;
    pushMatch(found, {
      rule_id: "local.tense.past_simple", kind: "tense",
      offset: m.index, length: m[0].length,
      message: `Có mốc thời gian quá khứ ("${marker}") — dùng động từ quá khứ "${past}".`,
      replacements: [replacement], evidence: m[0],
    });
  });

  // 4. Irregular past form after "did" (negative / question): "did not went".
  scan(text, /\b(did(?: not|n't)?)\s+(went|saw|ate|took|came|made|did|had|got|gave|knew|wrote|spoke|bought|brought|thought|felt|found|left|said|ran|swam|began|drank|drove|chose|broke|wore)\b/gi, (m) => {
    const aux = m[1]!;
    const past = m[2]!;
    const base = Object.entries(IRREGULAR_PAST).find(([, form]) => form === past.toLowerCase())?.[0] ?? past;
    pushMatch(found, {
      rule_id: "local.tense.did_base_form", kind: "tense", offset: m.index, length: m[0].length,
      message: 'Sau "did/did not" dùng động từ nguyên thể, không dùng quá khứ.',
      replacements: [`${aux} ${base}`], evidence: m[0],
    });
  });

  // 5. Present-simple habit dropped by a full stop: a sentence-final "every day." followed by a new sentence.
  //    "He go to school. Every day..." is too ambiguous, so only flag an imperative-looking "Every day I go"
  //    when the subject is third-person singular and the verb lacked -s; that needs a syntactic parse.
  //    Instead: a third-person subject + time phrase + base verb within one short clause: "he every day go".
  scan(text, /\b(he|she|it|He|She|It)\b\s+(every (?:day|week|month|year|morning|evening|weekend))\b([^.!?]{0,24}?)\b(go|do|have|like|want|need|know|say|make|take)\b/g, (m) => {
    const subject = m[1]!;
    const time = m[2]!;
    const middle = m[3] ?? "";
    const verb = m[4]!;
    pushMatch(found, {
      rule_id: "local.tense.frequency_habit", kind: "tense", offset: m.index, length: m[0].length,
      message: `"${time}" là thói quen (hiện tại đơn) — chủ ngữ số ít cần động từ thêm -s/-es.`,
      replacements: [`${subject} ${time}${middle}${threeForm(verb.toLowerCase())}`], evidence: m[0],
    });
  });

  // 5b. A bare plural subject + third-person form: "They goes".
  scan(text, /\b(They|We|You|I|they|we|you)\s+(goes|does|has|likes|wants|needs|knows|says|makes|takes)\b/g, (m) => {
    const subject = m[1]!;
    const inflected = m[2]!.toLowerCase();
    const base = inflected === "goes" ? "go" : inflected === "does" ? "do" : inflected === "has" ? "have"
      : inflected === "says" ? "say" : inflected.replace(/s$/, "");
    pushMatch(found, {
      rule_id: "local.tense.plural_subject_base", kind: "tense", offset: m.index, length: m[0].length,
      message: `Chủ ngữ "${subject}" không thêm -s/-es cho động từ ở hiện tại đơn.`,
      replacements: [`${subject} ${base}`], evidence: m[0],
    });
  });

  // 6. Lowercase pronoun "i".
  scan(text, /(?<![A-Za-z])i(?![A-Za-z])/g, (m) => {
    pushMatch(found, {
      rule_id: "local.style.capital_i", kind: "style", offset: m.index, length: 1,
      message: 'Đại từ "I" luôn viết hoa.', replacements: ["I"], evidence: m[0],
    });
  });

  // 7. Common spelling and contraction hints.
  scan(text, /\b[a-zA-Z]+(?:'[a-z]+)?\b/g, (m) => {
    const word = m[0];
    const lower = word.toLowerCase();
    const fixed = MISSPELLINGS[lower];
    if (!fixed || fixed === lower) return;
    const replacement = word[0] === word[0]?.toUpperCase() && fixed !== "I'm" && fixed !== "I've"
      ? fixed[0]!.toUpperCase() + fixed.slice(1) : fixed;
    pushMatch(found, {
      rule_id: "local.spelling.common", kind: "spelling", offset: m.index, length: word.length,
      message: `Chính tả: "${word}" → "${replacement}".`, replacements: [replacement], evidence: word,
    });
  });

  // 8. Mechanical formatting (cheap, always high precision).
  scan(text, / {2,}/g, (m) => {
    pushMatch(found, {
      rule_id: "local.style.double_space", kind: "style", offset: m.index, length: m[0].length,
      message: "Chỉ dùng một dấu cách giữa các từ.", replacements: [" "], evidence: m[0],
    });
  });
  scan(text, /\s+([,.;:!?])/g, (m) => {
    pushMatch(found, {
      rule_id: "local.style.space_before_punctuation", kind: "style", offset: m.index, length: m[0].length,
      message: "Không đặt dấu cách trước dấu câu.", replacements: [m[1] ?? ""], evidence: m[0],
    });
  });

  found.sort((a, b) => a.offset - b.offset || a.length - b.length);
  return dedupeOverlaps(found).slice(0, MAX_MATCHES);
}

function dedupeOverlaps(matches: LocalGrammarMatch[]): LocalGrammarMatch[] {
  const kept: LocalGrammarMatch[] = [];
  let end = -1;
  for (const match of matches) {
    if (match.offset < end) continue; // an earlier rule already explains this span
    kept.push(match);
    end = match.offset + match.length;
  }
  return kept;
}

export function localWritingStats(text: string): LocalWritingStats {
  const tokens = text.match(/[A-Za-z]+(?:'[A-Za-z]+)?/g) ?? [];
  const sentences = text.split(/[.!?]+/).filter((part) => part.trim().length > 0);
  const lower = tokens.map((token) => token.toLowerCase());
  const unique = new Set(lower);
  const total = lower.length || 1;
  return {
    word_count: tokens.length,
    sentence_count: sentences.length,
    average_sentence_length: Math.round((tokens.length / Math.max(1, sentences.length)) * 1000) / 1000,
    type_token_ratio: Math.round((unique.size / total) * 10000) / 10000,
  };
}

/** Runs every deterministic rule locally; never throws on user text. */
export function checkWritingLocal(text: string): LocalWritingQuickCheck {
  const matches = grammarMatches(text);
  return {
    matches,
    stats: localWritingStats(text),
    engine: "local_rules",
    available: true,
    code: "local_rules",
    message: "Checked in the browser with deterministic rules (local_rules); no LanguageTool or LLM was used.",
  };
}

export function localRuleCount(text: string): number {
  return grammarMatches(text).length;
}
