# Fluent AI — Master Plan: Prompt 1 to Prompt 9 (Cloud-Only, $0 Guarded)

## Mục tiêu

Hoàn tất nền tảng học tiếng Anh bốn kỹ năng A1–C2 và gia sư AI, tận dụng nguồn mở/streaming, dựa trên **cả hai** bản đặc tả: `Web Học Tiếng Anh AI.docx` và bản chi tiết `9 prompt xây dựng web.docx`. Ưu tiên `AGENTS.md` hiện hành: không yêu cầu tài nguyên trả phí, không DB/Docker/dataset/model lưu trên máy. Kiến trúc production phải dùng tài nguyên cloud miễn phí thực sự khả dụng; kiểm thử dùng runner cloud tạm.

**Trạng thái thực tế (khi lập plan):** Có monorepo/UI tĩnh, API FastAPI/migration PostgreSQL tạm, khung nguồn và worker swarm đang triển khai Prompt 2–9. Chưa có bằng chứng đăng ký live, dữ liệu quy mô đầy đủ, mô hình/model runtime, Browser Subagent end-to-end hay triển khai production miễn phí. Không coi file scaffold là chức năng đã kết thúc.

### Nguyên tắc bắt buộc & giới hạn cần nêu rõ

| Chủ đề | Thiết kế |
|---|---|
| Ngân sách/Cloud-Only | Không mua gói, không bật Modal shared endpoint hay API thương mại. Không đặt Postgres, container, dataset hay weights trên máy người dùng. GitHub Actions/Colab/Kaggle có thể dùng runner tạm để test/chạy pipeline khi phù hợp; không ghi dữ liệu người dùng hay dữ liệu khổng lồ vào repo. |
| Quy mô nguồn | Nguồn nhỏ xác minh thực tế trước, rồi streaming/đếm theo checkpoint trên cloud. Đích `>=3.000` học phần, `>=1.000.000` bản ghi (báo cáo ước tính 360.900.648), Common Crawl và 12 kho âm thanh cần **phép đo thực tế**, không in lại con số như trạng thái đã đạt. |
| License | Mỗi bản ghi đủ `source_name`, `source_url`, `license`, `license_tier`, `usage_policy`, `commercial_safe`. Chỉ _commercial_safe_ ở public; `verify_commercial`/`research_non_commercial` tách schema/kho/tệp riêng; không tải trực tiếp hay dùng nguồn chặn ở public. |
| Web browser | Mặc định Cloud-Only Stateless. Không cache dữ liệu lớn/weights. Chỉ WebGPU opt-in tạm và purge rõ; COOP/COEP cô lập `/call-local`. Không render HTML LLM thô/eval, không đưa token/secret vào bundle hay Web Storage. |
| Dữ liệu người dùng | Consent thu âm tắt mặc định, rõ chủ đích; export/xoá chỉ dữ liệu chính chủ; xoá object/vector/document cùng chủ. Cô lập `user_id` + tier tại DB/API. |
| Hạ tầng free | Neon/Supabase, R2, Upstash/AQ, TURN, Modal/HF Spaces chỉ chạy khi free-tier/credential đã xác nhận. Không bật gì không rõ miễn phí; ghi blocker. Pháp lý/ToS cần đánh giá trước dùng commercial. |

### Ma trận chín prompt và trạng thái xác minh

| Prompt | Phạm vi chính | Kết quả cần có | Cổng thực tế |
|---|---|---|---|
| 1 | Rules/skills, monorepo, cloud configs, JWT/refresh, Placement A1–C2, UI sáng song ngữ | Auth/privacy/quota, Pages preview, schema & migration | Unit + PostgreSQL tạm; đăng ký thật chỉ pass khi API/DB miễn phí deploy. |
| 2 | Harvester học liệu: lexicon, nghe/đọc/viết, lọc CEFR/ngôn ngữ & license; proxy streaming | CLI Typer `--source --limit --commercial-only`, checkpoint, manifest/nguồn, đẩy metadata/objects cloud | Diễn tập streaming có giới hạn; đếm coverage thực; không gọi sample là 3.000. |
| 3 | AI corpus: Hugging Face `datasets >=4.0.0` Parquet, Common Crawl, 12 nguồn âm thanh | Manifest nguồn, dedup/PII/chất lượng, output ChatML/RAG tách license, gauge/đếm | Job cloud có hạn mức và báo số liệu actual; không tải hàng trăm triệu bản ghi về máy. |
| 4 | Listening/Dictation/Reading/Vocab Studio | Audio/timeline/loop/shortcut, Myers diff/âm cuối/đồng âm, CEFR highlight, vocab/SRS | Contract API-UI chung, static route hợp lệ, tests, preview. |
| 5 | Speaking/Shadowing & speech-eval | Upload/normalize audio, align/GOP/PLLR, F0/DTW, phản hồi tiếng Việt, biểu đồ pitch | Unit metric/validation trước; model test/đo độ chính xác chỉ trên runtime free xác nhận. |
| 6 | Writing hai tầng | LanguageTool 6.8 và OpenAI-compatible self-host; highlight chèn/sửa, thống kê CEFR, IELTS schema, ngân hàng đề | Mock/contract + test live nếu service free có; không gọi là live khi chưa có endpoint. |
| 7 | Upload và Hybrid RAG | Parse PDF/DOCX/PPTX/TXT/audio theo phạm vi, object storage, chunks, vector+BM25/RRF/rerank, owner isolation, worker/SSE & xóa | Test 2 user; test MIME/quota; real parse/upload cần cloud object store + free compute. |
| 8 | Call Mode hybrid | WebGPU Worker opt-in; WebRTC Pipecat/self-host; routing theo iOS/RAM; RAG/tool calling/barge-in; đo TTFB | Unit/router/state test; latency <600ms là mục tiêu cần đo thật, không cam kết khi chưa có GPU/webrtc. |
| 9 | QLoRA, deploy & audits | Unsloth core QLoRA/DPO cloud-only, eval/failure, manifest deploy free, security/license/e2e audit | Cloud GPU job cần quota miễn phí; không giả train/uptime; deploy chỉ nếu free/credentials rõ. |

## User Review Required

> [!IMPORTANT]
> Người dùng đã cấp toàn quyền, yêu cầu `/plan`, `/swarm`, `/goal` và “chạy tới khi xong”. Những quyết định kiến trúc dưới đây được ủy quyền: triển khai theo thứ tự; cloud-only $0; ưu tiên `AGENTS.md` khi mâu thuẫn với Word; không mở rộng trả phí. Các quyết định về nội dung pháp lý/model/hạ tầng phải dựa trên bằng chứng, không chỉ lời hứa báo cáo.
>
> **Không có cách ‘chốt 0đ’ bằng cách tự ý tạo account hoặc giả lập dịch vụ ngoài.** Các nguồn external như data đầy đủ, model weights và API production sẽ thành blocker cụ thể nếu thiếu hạn mức/credential đã kiểm tra.

> [!WARNING]
> Dữ liệu có bản quyền/nguồn không rõ hoặc cấm thương mại không được gán commercial safe theo phỏng đoán. Oxford 3000/5000, OpenSubtitles và tải audio/phụ đề YouTube bị chặn. YouTube chỉ embed official IFrame; dữ liệu cá nhân chỉ thu khi có consent rõ và thu hồi/xoá được.

> [!CAUTION]
> Mô hình miễn phí trên GitHub/Modal/Colab có hạn mức và thay đổi. Không bật shared endpoint, không nâng plan hoặc thêm billing. Báo cáo sẽ tách **đã pass cloud CI**, **đã deploy thật**, **chưa thể kiểm thử**.

## Open Questions

Tạm chốt theo yêu cầu tự quyết, không dừng chờ: (1) dùng Neon/Supabase Free chỉ khi có credential/provider xác nhận, nếu không dùng runner CI PostgreSQL tạm; (2) GitHub Pages public cho preview tĩnh, API/DB live chỉ deploy ở free host đã xác nhận; (3) Cloudflare R2 chỉ bật khi bucket free có được, nếu chưa dùng adapter contract + Cloudflare/CI mock; (4) model chạy qua adapter self-host/WebGPU opt-in, không tải weights xuống máy. Nếu người dùng muốn một nhà cung cấp/khác plan cụ thể thì chỉ cần cấu hình secret/account trong cloud, không cần sửa code.

## Proposed Changes — component order

### 1. Contract & governance

#### [MODIFY] `AGENTS.md`, `.agents/rules/**`, `.agents/agents/**`, `.agents/skills/**`
Giữ quy tắc glob/frontmatter, quyền cloud-only, license 6 trường; agent definitions cho devops/backend/frontend và các chuyên gia dữ liệu/âm thanh/voice/RAG/training. Không tạo `.agents/workflows/`, không trộn mật khẩu.

#### [NEW] `artifacts/end-to-end-nine-prompt-plan.md` và plan này
Kế hoạch chín prompt, ma trận cổng kiểm thử, trạng thái thực đo, nguồn license, kiểm toán. `artifacts/walkthrough.md` là biên bản hiện hành; mọi thống kê dữ liệu phải ghi thời điểm và command/nguồn.

### 2. Prompt 1 — foundation/auth/privacy/API

#### [MODIFY] `apps/api/src/fluent_api/**`, `apps/api/alembic/**`, `apps/api/tests/**`
JWT + rotation/revocation/CSRF, DB session/quota guard <450MB, export/delete chính chủ, consent mặc định off, placement idempotent, public `commercial_safe=true`/research isolation; PostgreSQL 16+pgvector `vector(1024)` HNSW + `tsvector` GIN. Không thay bằng SQLite làm bằng chứng PostgreSQL. Các endpoint thiếu được trả 503 rõ nếu dependency cloud chưa cấu hình.

#### [MODIFY] `apps/web/**`
UI sáng hiện đại/song ngữ `vi`/`en`, landing/auth/placement/settings a11y responsive; API base runtime/build-time explicit, static Pages basePath, missing-API state; mặc định stateless; không raw HTML/eval/model cache.

### 3. Prompts 2–3 — dữ liệu và nguồn

#### [NEW] `pipelines/data-harvester/curriculum/**`: CLI Typer, license gate, checkpoint/resume cloud, lexicon builder, audio/reading/writing harvesters, CEFR/dedup/chunker, proxy contract. Chỉ đẩy metadata/R2/HF/Postgres cloud.

#### [NEW] `pipelines/data-harvester/ai_corpus/**`: `sources_manifest.yaml`, streaming Parquet/JSONL, Common Crawl WARC, speech Appendix 12 nguồn; license partitions, checksum/dedup/metrics; báo cáo coverage.

### 4. Prompts 4–5 — studio & speech

#### [NEW/MODIFY] `apps/web/.../learn/{listening,dictation,reading,shadowing}`, `apps/web/.../vocab/**`, `apps/api/.../studios.py`, `services/speech-eval/**`
Player/WaveSurfer region/loop/shortcut, streaming lesson API, dictation diff/phonetic feedback, vocab card/SRS, reading highlight. Server speech API contract align/GOP/F0/DTW; browser consent recorder/overlay only with real service; explicit fallback.

### 5. Prompts 6–7 — viết & RAG

#### [NEW/MODIFY] `apps/web/.../learn/writing/**`, `services/writing-eval/**`, `services/rag-ingest/**`, `apps/api/.../rag.py`
LanguageTool/self-host OpenAI-compatible adapter; JSON IELTS Pydantic/no raw HTML; MIME/size/owner checks, object staging R2, Docling/pdfplumber, chunk headings, vector1024+BM25+RRF, strict tier/user isolation, jobs/SSE, delete propagation.

### 6. Prompts 8–9 — voice, training, deploy, audit

#### [NEW/MODIFY] `services/voice/**`, `apps/web/.../call`, `pipelines/qlora-trainer/**`, `deploy/**`
Opt-in WebGPU workers + Hybrid router; WebRTC/Pipecat self-host adapter, RAG/call tools, barge-in/telemetry; clearly unavailable if no free GPU. Unsloth core QLoRA only in cloud notebooks; Unsloth Studio/restricted models not bundled; free cap, AWQ/GGUF config, eval. Deployment manifests placeholders, not live claims. Security, license, end-to-end audits.

## Verification Plan

### Automated Tests

Chạy thực tế trên GitHub Actions và cloud workspace, ưu tiên test nhỏ/không data download:

```powershell
gh workflow run cloud-checks.yml -R Ddcc0022/fluent-ai-cloud --ref codex/prompt-1-cloud
pnpm install --frozen-lockfile
pnpm --filter @fluent/web exec tsc --noEmit
pnpm --filter web exec vitest run
pnpm --filter @fluent/web run build
uv run --project apps/api pytest apps/api/tests
uv run --project apps/api alembic -c apps/api/alembic.ini heads
```

Khi workflow có job mở rộng: các suite `pipelines/data-harvester`, `services/*`, `pipelines/qlora-trainer`, a11y/contract tests; PostgreSQL 16/pgvector runner tạm có migration và integration owner/isolation/vector. Tuyệt đối không tạo DB/container local hay chạy tải dữ liệu lớn vào máy. Không merge branch có test đỏ; ghi log actual.

### Manual Verification

- Swarm: worker báo `[done]` kèm files/test/blocker; verifier đọc diff/log độc lập; coordinator kiểm scope, license, không secret; merge trên nhánh cloud. Khi cần nguồn cloud có xác thực mới chạy Browser Subagent/E2E; Playwright không thay Browser Subagent.
- Demo luồng người dùng đủ: register/login/refresh → placement → 4 studio → upload/RAG citation/delete → call/barge-in → kiểm toán. Ghi blocker nếu API/DB/GPU/R2 miễn phí chưa có.
- Coverage: `>=3.000` học phần hợp lệ, `>=1M` corpus, 12 nguồn âm thanh và Crawl chỉ đánh dấu khi stream thật/tổng hợp báo cáo cloud đã kiểm tra; không dùng dữ liệu mẫu để tuyên bố số lượng. Cửa gate cuối: walkthrough có evidence, license/security audit sạch, CI xanh, secrets không lộ.
