import { z } from "zod";

export const registerSchema = z.object({
  email: z.email(),
  password: z.string().min(12).regex(/[A-Z]/).regex(/[a-z]/).regex(/\d/),
  display_name: z.string().trim().min(1).max(120),
  locale: z.enum(["vi", "en"]),
  audio_sample_consent: z.boolean(),
});
export type RegisterValues = z.infer<typeof registerSchema>;

export const loginSchema = z.object({ email: z.email(), password: z.string().min(1) });
