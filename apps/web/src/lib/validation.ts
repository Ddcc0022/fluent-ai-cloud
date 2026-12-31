import { z } from "zod";

export const passwordRule = z.string().min(12).regex(/[A-Z]/).regex(/[a-z]/).regex(/\d/);
export const emailRule = z.email();

export const registerSchema = z.object({
  email: emailRule,
  password: passwordRule,
  display_name: z.string().trim().min(1).max(120),
  locale: z.enum(["vi", "en"]),
  audio_sample_consent: z.boolean(),
});
export type RegisterValues = z.infer<typeof registerSchema>;

export const loginSchema = z.object({ email: emailRule, password: z.string().min(1) });
export type LoginValues = z.infer<typeof loginSchema>;
