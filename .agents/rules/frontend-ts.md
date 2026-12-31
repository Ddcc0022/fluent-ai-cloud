---
trigger: glob
globs: "apps/web/**/*.{ts,tsx}"
description: Frontend TypeScript, stateless cloud mode, and browser safety rules.
---

# Frontend TypeScript

- Enable `strict`; avoid `any` at application boundaries. Validate every external payload, form, and untrusted storage value with Zod before use.
- **Cloud-Only Stateless is the default.** Do not download model weights, bulk datasets, audio libraries, or large data into browser storage. Do not persist caches in IndexedDB, OPFS, Cache API, or service workers. A feature may opt in only when the user explicitly chooses an ephemeral session; offer one-click purge and clear temporary state on expiry/sign-out.
- Keep access tokens in memory. Refresh sessions use the API's HttpOnly cookie and a single in-flight refresh. Do not put tokens or API secrets in Web Storage or the bundle.
- Co-Op/Co-EP may be enabled **only** for the isolated `/call-local` route after an opt-in. Do not send those headers app-wide. Do not enable WebGPU or local AI downloads without the opt-in above.
- Never render raw LLM output as HTML, pass it to `dangerouslySetInnerHTML`, execute it with `eval`, or construct code with `new Function`. Render bounded plain text or validated fields.
- Use bilingual copy through the locale dictionaries and enforce `vi`/`en` key parity. Keep forms keyboard accessible and send user data only to configured cloud endpoints.
- Before completion run `tsc --noEmit`, Vitest, and Browser Subagent verification with screenshots; if the browser tool is unavailable, report the verification gap explicitly.
