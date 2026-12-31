import { describe, expect, it } from "vitest";
import { dictionaryParity } from "./messages";
import { registerSchema } from "./validation";

describe("Cloud-only bilingual UI", () => {
  it("keeps dictionaries aligned", () => expect(dictionaryParity()).toBe(true));
  it("validates email and strong password at the UI boundary", () => {
    expect(registerSchema.safeParse({ email: "test@example.com", password: "StrongPassw0rd!", display_name: "Lan", locale: "vi", audio_sample_consent: false }).success).toBe(true);
    expect(registerSchema.safeParse({ email: "bad", password: "weak", display_name: "", locale: "vi", audio_sample_consent: false }).success).toBe(false);
  });
});
