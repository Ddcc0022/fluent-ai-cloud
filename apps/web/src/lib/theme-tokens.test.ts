import { describe, expect, it } from "vitest";
import { BRIGHT_THEME, FOUR_SKILLS } from "./theme-tokens";

describe("Fluent AI bright design foundation", () => {
  it("pins the readable bright surface and four skill pillars", () => {
    expect(BRIGHT_THEME.surface).toBe("#f5faf9");
    expect(FOUR_SKILLS).toHaveLength(4);
  });
});
