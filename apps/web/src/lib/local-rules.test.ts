import { describe, expect, it } from "vitest";
import { checkWritingLocal, localWritingStats, localRuleCount } from "./local-rules";

const ids = (text: string) => checkWritingLocal(text).matches.map((match) => match.rule_id);

describe("local writing rules (deterministic, offline)", () => {
  it("flags a/an by the next word's leading sound with pronunciation exceptions", () => {
    const wrong = checkWritingLocal("I bought a apple and an banana.");
    const matches = wrong.matches.filter((match) => match.rule_id === "local.article.a_vs_an");
    expect(matches.map((match) => match.replacements[0])).toEqual(["an apple", "a banana"]);
    expect(matches[0]?.offset).toBe(9);
    expect("I bought a apple and an banana.".slice(9, 9 + matches[0]!.length)).toBe("a apple");
    // Pronunciation exceptions stay untouched.
    expect(ids("She has a university friend and an hour to talk.")).toEqual([]);
  });

  it("catches third-person singular and plural-subject agreement", () => {
    expect(ids("She go to school.")).toContain("local.tense.third_person_s");
    expect(checkWritingLocal("She go to school.").matches[0]?.replacements[0]).toBe("She goes");
    expect(checkWritingLocal("He have a book.").matches[0]?.replacements[0]).toBe("He has");
    expect(checkWritingLocal("They goes home.").matches[0]?.replacements[0]).toBe("They go");
  });

  it("catches past-time markers with a base verb and 'did + past' misuse", () => {
    const past = checkWritingLocal("Yesterday I go to the park.");
    expect(past.matches[0]?.rule_id).toBe("local.tense.past_simple");
    expect(past.matches[0]?.replacements[0]).toContain("went");
    const did = checkWritingLocal("I did not went home.");
    expect(did.matches[0]?.rule_id).toBe("local.tense.did_base_form");
    expect(did.matches[0]?.replacements[0]).toBe("did not go");
    // Already correct tense stays silent.
    expect(ids("Yesterday I went to the park.")).not.toContain("local.tense.past_simple");
  });

  it("flags common misspellings with exact offsets and keeps proper nouns alone", () => {
    const result = checkWritingLocal("I recieve teh letter tommorow.");
    const spelling = result.matches.filter((match) => match.rule_id === "local.spelling.common");
    expect(spelling.map((match) => match.replacements[0])).toEqual(["receive", "the", "tomorrow"]);
    expect(spelling.every((match) => result.matches.some((other) => other === match))).toBe(true);
    expect(result.matches.find((match) => match.evidence === "recieve")?.offset).toBe(2);
    expect(ids("I will study in London with my friends.")).toEqual([]);
  });

  it("reports mechanical style issues and merges overlapping spans once", () => {
    const text = "hello  world , i am here.";
    const result = checkWritingLocal(text);
    expect(result.matches.map((match) => match.rule_id)).toEqual([
      "local.style.double_space",
      "local.style.space_before_punctuation",
      "local.style.capital_i",
    ]);
    for (const match of result.matches) {
      expect(text.slice(match.offset, match.offset + match.length)).toBe(match.evidence);
    }
  });

  it("returns grounded stats and never claims LanguageTool", () => {
    const result = checkWritingLocal("The cat sat. The cat ran fast.");
    expect(result.stats).toEqual(localWritingStats("The cat sat. The cat ran fast."));
    expect(result.stats.word_count).toBe(7);
    expect(result.stats.sentence_count).toBe(2);
    expect(result.stats.type_token_ratio).toBeCloseTo(0.7143, 3);
    expect(result.engine).toBe("local_rules");
    expect(result.code).toBe("local_rules");
    expect(result.available).toBe(true);
    expect(result.message).toMatch(/local_rules/);
  });

  it("is deterministic and handles empty or punctuation-only text", () => {
    expect(checkWritingLocal("")).toMatchObject({ matches: [], stats: { word_count: 0, sentence_count: 0 } });
    expect(localRuleCount("...")).toBe(0);
    const first = checkWritingLocal("She go every day  to school.");
    const second = checkWritingLocal("She go every day  to school.");
    expect(second).toEqual(first);
    expect(second.matches.length).toBeLessThanOrEqual(200);
  });
});
