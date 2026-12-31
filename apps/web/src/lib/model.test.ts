import { describe, expect, it } from "vitest";
import { dictionaryParity } from "./messages";
import { hasConfiguredApi } from "./api";
import { registerSchema } from "./validation";

describe("Cloud-only bilingual UI", () => {
  it("defaults to no API host when static preview has no cloud API configured", () => expect(hasConfiguredApi()).toBe(false));
  it("keeps dictionaries aligned", () => expect(dictionaryParity()).toBe(true));
  it("validates email and strong password at the UI boundary", () => {
    expect(registerSchema.safeParse({ email: "test@example.com", password: "StrongPassw0rd!", display_name: "Lan", locale: "vi", audio_sample_consent: false }).success).toBe(true);
    expect(registerSchema.safeParse({ email: "bad", password: "weak", display_name: "", locale: "vi", audio_sample_consent: false }).success).toBe(false);
  });
});
