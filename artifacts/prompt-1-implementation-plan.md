# Prompt 1 Implementation Plan — Cloud-Only Monorepo, Guardrails, Cloud Data & Accounts

## Mục tiêu

Khởi tạo nền móng cho **Fluent AI** (tên làm việc): nền tảng học tiếng Anh 4 kỹ năng và trợ lý AI thoại không dùng API trả phí. Milestone này chỉ gồm **Prompt 1**: quy tắc Antigravity, skill tái sử dụng, monorepo Next.js/FastAPI, cấu hình cloud miễn phí, lược đồ và migration, JWT/refresh token, Placement Test A1–C2 song ngữ và trạng thái Cloud-Only.

**Thay đổi so với kế hoạch cũ:** không tạo `docker-compose.yml`, Docker/MinIO/Postgres/LanguageTool cục bộ, volume hay dữ liệu lớn trên máy. Không triển khai harvester, studio 4 kỹ năng, chấm phát âm, RAG ingest hay voice service trong milestone này. Các cấu hình deploy cloud và schema được tạo ở Prompt 1; không tuyên bố app/nhà cung cấp cloud đã live khi thiếu credential hoặc xác minh thực tế.

### Hiện trạng đã kiểm tra

- `D:\Web English AI\AGENTS.md` đã có bản “$0 Zero-Cost, Zero-Local-Storage…” và đang là ràng buộc ưu tiên. Repo cloud là [`Ddcc0022/fluent-ai-cloud`](https://github.com/Ddcc0022/fluent-ai-cloud), riêng tư, nhánh `main`; AGENTS.md và artifact kế hoạch không chứa mã nguồn đã được đưa lên trước khi triển khai.
- Antigravity Desktop đang mở workspace. Có Node/pnpm/Python/uv, nhưng không có `wrangler`, `modal`, `neonctl`, cloud env fields **được phát hiện** hoặc database đám mây nào được cấp phát. Bản kế hoạch này không đọc/ghi credential nào.
- Không tìm thấy Docker trên máy, phù hợp với chính sách không dùng Docker cục bộ. Tôi dự định làm việc mã nguồn/CI trên cloud nếu được duyệt và có kết nối repo; không chạy app, database hay test cục bộ thay thế.

## User Review Required

> [!IMPORTANT]
> **Duyệt kế hoạch trước khi triển khai.** Tôi sẽ không tạo mã nguồn, gọi dịch vụ cloud, đăng ký nhà cung cấp, sửa tài khoản hay đăng credential cho đến khi người dùng duyệt. Chế độ hiện tại là `/plan`.

> [!WARNING]
> **$0 là giới hạn bắt buộc, không phải cam kết mọi dịch vụ tự bật miễn phí.** Tài liệu và thông tin nhà cung cấp có thể thay đổi; tôi đã thấy cảnh báo rằng một số tài khoản miễn phí hiện không thể chạy Docker Spaces tương đương FastAPI + LanguageTool trên CPU. Khi triển khai, tôi sẽ xác nhận trạng thái của đúng tài khoản và cấp credit trước khi cấp phát. Nếu dịch vụ chạy CPU yêu cầu plan trả phí, tôi sẽ **không** nâng cấp hoặc bật một service tính tiền; cần thương lượng host miễn phí thay thế. Kế hoạch vẫn giữ mô tả triển khai Cloudflare Pages/Cloudflare free/repo hosting là các lựa chọn trong yêu cầu, không phải bằng chứng đủ $0.

> [!CAUTION]
> **Không có “0 byte mã nguồn trên máy” trong lúc viết code.** Lần này không chứa app/data/model/AI weights/DB/bucket/container; file source/config artifact của Prompt 1 vẫn sẽ được lưu trong workspace/editor hoặc ở cloud development workspace (Codespaces) nếu cần. Không cache datasets, model weights hay dữ liệu người dùng dưới máy. Giới hạn này cũng ghi rõ trong UI/README.

> [!NOTE]
> **0 đồng không biến Free-tier thành cam kết uỷ nhiệm.** Supabase có thể pause project sau nhiều ngày inactivity; Neon suspend compute, thường tự wake; Modal có quota/month và credit $30/tháng; R2 có giới hạn dung lượng/operations. Quota guard giúp ngăn vượt mức và fail-closed, **không** thay thế việc kiểm tra hóa đơn và hạn mức ở dashboard nhà cung cấp.

### Lựa chọn cần xác nhận

| Vấn đề | Phương án được đề xuất trong kế hoạch |
|---|---|
| Cloud PostgreSQL | Dùng một project **Neon Free/Frankfurt hoặc region gần**, `direct` URL cho migration và pooled URL cho API; `pgvector`/`pg_trgm` thử nghiệm bằng khả năng extension thực tế. Supabase Free là đích thứ hai nếu phù hợp điều kiện đăng nhập/extension. Với pgvectorscale không khả dụng trên platform free, giữ pgvector HNSW cho vector(1024) và không tuyên bố đã dùng pgvectorscale. |
| Cloud runtime | Giữ FastAPI + LanguageTool 6.8 + Docling trong cấu hình Spaces/Modal. Chỉ provision one free runtime nếu tài khoản thực sự cho phép CPU không tính phí; không dùng Modal Shared Endpoints. Hợp đồng deploy và image tách riêng để đổi host mà không đổi API. |
| Queue | Upstash Free nếu link/Redis credentials được tạo, mặc định **PostgreSQL-backed lightweight queue** để không thêm một provider bắt buộc. ARQ worker không bắt buộc chạy trong mốc này. |
| Test DB | CI cloud test dùng PostgreSQL/pgvector/extension protocol nếu chạy được (service container tạm trên runner cloud); các unit auth/health dùng in-memory/in-process fake test DB. SQLite không tương thích `vector(1024)`/`tsvector`; chỉ có thể test một phần SQLAlchemy logic, không dùng nó để tuyên bố PostgreSQL schema pass. |

## Open Questions

- **Tài khoản/host:** người dùng muốn chủ chốt dùng Cloudflare R2/Pages, GitHub Codespaces/Actions, Neon và Modal/Spaces nào? Tôi cần xác nhận quyền sở hữu project, plan/free-tier và ai tạo credential. Không chia sẻ secret trong chat/repo; tôi sẽ chỉ vận hành với cơ chế secret của CI/tài khoản đã xác thực.
- **“0 byte”:** có chấp nhận mã nguồn chỉ nằm trên cloud IDE/GitHub repo, còn workspace máy cục bộ được dùng để mở Antigravity không chứa app/secrets/data? Nếu muốn không có bản checkout nào trên máy, tôi cần một môi trường cloud IDE/editor thực sự kết nối repository, không thể gọi một workspace local là cloud.
- **Tên sản phẩm:** dùng tên làm việc **Fluent AI**, hay tên khác? Tên này chỉ là copy UI, không mua domain.
- **Placement:** dùng bộ câu demo tự soạn cố định cho A1–C2, chưa phải chuẩn đo đánh giá adaptive; nếu cần đề thật phải cung cấp nguồn/license đã duyệt.

## Proposed Changes

### 1. Cấu hình dự án và rule Antigravity 2.0

#### [NEW] `AGENTS.md` giữ nguyên, root monorepo config

Không sửa bất biến đã lưu. Bổ sung root `package.json`, `pnpm-workspace.yaml`, khoá package, `.gitignore`, `.editorconfig`, README và `services/`/`pipelines/` README phạm vi. Không tạo Docker Compose, local database, storage volume hay bootstrap chạy DB trên máy.

#### [NEW] `.agents/rules/frontend-ts.md`, `backend-py.md`, `data-licensing.md`

Ba file phẳng, YAML frontmatter **bắt buộc** và globs được dùng đúng literal từ yêu cầu: `apps/web/**/*.{ts,tsx}`, `apps/api/**/*.py, services/**/*.py`, `pipelines/**/*.py`; không tạo `.agents/workflows/`.

```yaml
---
trigger: glob
globs: "apps/web/**/*.{ts,tsx}"
---
```

- `frontend-ts.md`: TS strict, validate boundary bằng Zod; default cloud-only stateless; không tải/lưu trữ dữ liệu lớn, model hay cache IndexedDB/OPFS/Cache API trừ khi người dùng opt-in ephemeral và có purge tự động/thủ công; COOP/COEP cô lập ở `/call-local`, không lan sang app; cấm raw LLM HTML, `dangerouslySetInnerHTML` với output LLM và `eval()`/`new Function`.
- `backend-py.md`: async FastAPI, Pydantic v2, SQLAlchemy 2.0 async; DB cloud direct/pooled theo endpoint; bounded retry/backoff cho transient DB sleep/cold start (không retry lỗi vĩnh viễn hoặc non-idempotent write); giám sát storage ngưỡng <450 MB và fail-closed khi vượt guard; structured error/log; public data default `commercial_safe=true`, schema `research_only` không đọc qua web service.
- `data-licensing.md`: cloud-to-cloud; `datasets >= 4.0.0`, streaming Parquet; không ghi data large xuống local; không dataset script `.py`, không `trust_remote_code=True`; đủ sáu trường `source_name`, `source_url`, `license`, `license_tier`, `usage_policy`, `commercial_safe`. Không seed/import corpus nào trong Prompt 1.

Kiểm tra tĩnh sau khi viết: YAML parse được, trường `trigger: glob`, globs khớp đúng yêu cầu, directory không có `.agents/workflows/`.

### 2. Agent Skills tái sử dụng

#### [NEW] `.agents/skills/db-migration/SKILL.md` và `.agents/skills/verify-feature/SKILL.md`

Mỗi file dưới 800 dòng, frontmatter `name`/`description`.

- `db-migration`: chọn đúng database cloud free chưa used cho test; lấy revision head/backup; expand-only trước (nullable/additive, backfill theo batch), contract sau; migration DDL thường chạy trên direct endpoint, không pooled transaction; **`CREATE INDEX CONCURRENTLY`** ở Alembic autocommit block/nội dung không chạy trong enclosing transaction; downgrade/rollback trên DB test; kiểm tra extension, privilege, `research_only`, schema/SQLAlchemy parity và quota DB.
- `verify-feature`: chạy `pytest`, `tsc --noEmit`, `vitest`, build và CI cloud; Browser Subagent đăng ký/đăng nhập, chuyển ngôn ngữ, chụp ảnh + đối chiếu console/network; ghi block nếu Browser Subagent hoặc cloud env chưa khả dụng, không gọi Playwright fallback là Browser Subagent.

### 3. Hợp đồng Cloud-Only và triển khai cloud

#### [NEW] `.env.cloud-free.example`

Ví dụ tên biến, **không có giá trị secret thật**. Nhóm rõ: `DATABASE_URL` (runtime pooled, TLS), `DATABASE_DIRECT_URL` (migration), `UPSTASH_REDIS_REST_URL`/token hoặc `QUEUE_BACKEND=postgres`, R2 endpoint/bucket/access key, TURN URL/credential, HF API base và Modal endpoint/credentials, budget cap và timeout. Validation Pydantic báo biến thiếu mà không in giá trị. Không viết credential vào log/frontend/env mặc định.

#### [NEW] Quy tắc cloud bucket/schema/zero-retention

- Neon/Supabase: `public` cho catalogue/app dữ liệu đã duyệt thương mại và `research_only` cho tier cần kiểm tra/nghiên cứu; migration thử tạo cả hai, không đặt dữ liệu nghiên cứu trong public. Cung cấp policy/role/quyền least privilege; viết query/repository filter owner/tier, không trả research-only qua public API; test negative khi PostgreSQL integration sẵn có.
- R2: 3 prefix logic nếu cần nghiệp vụ không để nghiên cứu public; tuyệt đối tách **`research_only/`** khỏi gói asset production, không nạp research asset qua CDN/public link. Prefix production đúng yêu cầu `prod/`. Lifecycle rule trên `prod/tmp/` và `research_only/tmp/`, **expires after 1 day**. R2 áp dụng expiration có trễ/late bằng giờ tới khoảng 24h; không hứa xoá đúng giờ bằng không. Upload API đặt tag/prefix temp và ghi TTL; service cleanup + guard bổ sung. Rule cần được xác nhận thực tế trên R2 bucket; không gọi là đã bật khi chưa chạy cloud config.
- Quota guard: periodic/at-mutation check DB size, R2 bytes, Modal accrued credits; mục tiêu kill-switch trước $28/mo và chặn writes ở ngưỡng nguy hiểm dưới cap của AGENTS.md (DB <450 MB, R2 <9.5 GB). Client `PUT`/`DELETE` cho cloud storage không nhận secret trong bundle; cấp presigned upload/download ngắn hạn theo identity. Track ephemeral tạm và cleanup khi fail.
- `Cloudflare Calls TURN` credential được cấp server-side/ngắn hạn; không leak credential static vào browser. Modal `scaledown_window=60`; không dùng shared endpoints. Cloudflare Pages deploy không cần paid domain; dùng `*.pages.dev`.

#### [NEW] Deployment/build manifests

- `apps/web`: static-compatible Next.js App Router on Cloudflare Pages free; route API cloud uses env-injected configured base, no hardcode Vercel/paid host. Build config và headers riêng cho `/call-local` là bất biến thiết kế khi route đó được thêm, không thêm COOP/COEP toàn app.
- `apps/api` + service manifests: FastAPI cloud-ready, container/config cho Hugging Face Spaces Free CPU / Modal credit là **deployment artifacts trên host miễn phí**, không dùng Docker trên máy. LanguageTool 6.8 và IBM Docling nằm ở cấu hình riêng/combined service nếu plan/account free cho phép. Kế hoạch không mặc định LanguageTool/Docling đang live trong Prompt 1; có health contract và defer rõ endpoint nếu không được host miễn phí.
- Redis Upstash hoặc bulk operations/queue table Postgres; không kết nối/nuốt một queue provider khi không cần.

### 4. Devcontainer cloud

#### [NEW] `.devcontainer/devcontainer.json`

Cấu hình Codespaces/remote dev trên cloud với toolchain Next/Python, port/variables tham chiếu **secret store**, không bind secret, không chạy database/MinIO/server/Prompt 1 service, không volume `docker-in-docker`. `postCreate` chỉ cài dependencies/build isolated; test chạy ở Codespaces job ephemeral hoặc hosted CI. `docker-compose` không phát sinh. Banner/README nói đúng: source workspace qua Codespaces đám mây; Antigravity local chỉ là client, không nhận cache dataset/model.

### 5. API, auth và quyền dữ liệu cá nhân

#### [NEW] `apps/api` (Python 3.12, FastAPI async, Pydantic v2, SQLAlchemy 2.0, Alembic)

Routes/schema module, settings validate môi trường, request ID + structured logging/exceptions, DB session/health readiness, CORS/Origin/cookie tập trung. `healthz` không cần hạ tầng; `readyz` kiểm tra DB/required dependencies và báo component không lộ secret. **Không tự migrate khi khởi động API.** Bounded retry đánh thức Neon/DB free khi connection lỗi tạm thời; dùng direct URL cho migration, transaction-safe pool cho traffic. Không giữ kết nối DB mở lâu không cần.

- Register/login: email normalized, Argon2 hash password khi dùng auth riêng; consent tài khoản/PDP explicit version/time; JWT access ngắn hạn, refresh opaque đủ entropy lưu hash trong DB, rotation và reuse-family revocation; CSRF=Origin+SameSite on refresh cookie; không token trong localStorage; auth login/rate limiting miễn phí thông qua Upstash hoặc DB throttle. Supabase Auth có thể được đặt lớp trước/tương thích thông qua adapter, nhưng không bắt buộc hai nguồn credential song song trong Prompt 1.
- Privacy: `GET /me/export` JSON chỉ dữ liệu của user khi xác thực; `DELETE /me` yêu cầu re-auth/xác nhận, thu hồi session, xoá/anonymize dữ liệu cá nhân và object được user sở hữu, trả failure rõ nếu external deletion chưa hoàn tất. Consent thu âm là hiện thị/opt-in **không mặc định bật**; không ghi hay gửi audio thật trong slice này. Đây là hỗ trợ kỹ thuật, không thay tư vấn việc tuân thủ Nghị định 13/2023/NĐ-CP.
- Placement demo A1–C2: ẩn đáp án trước nộp, lưu answer/score/timing trên cloud (idempotent submit), xác nhận CEFR vào profile; không nhận `license_tier/commercial_safe` từ client. Đánh dấu UI là demo.

### 6. Lược đồ lõi cloud (tối ưu <450 MB)

#### [NEW] SQLAlchemy models và Alembic revision/head

PK UUID, timestamp, enums/constraints/index đặt rõ; không nhúng binary lớn. Dùng bảng riêng/namespace cho `research_only`, SQLAlchemy + migration cho public, tạo schema research và privileges trong migration; `cloud_quota_guard` giám sát mức cloud cloud billing/usage, không phải một dòng lịch sử usage vô hạn.

| Bảng | Phạm vi/cột chính |
|---|---|
| `users` | Email normalized unique, profile, `cefr_level` A1–C2 nullable, learning goal, locale, timestamps. Consent PDP: version/time/revoked history hoặc bảng consent tách; audio opt-in có thể bật rồi rút. |
| `lessons` | Metadata, thời lượng/URL stream gốc, skill/CEFR, tối thiểu `title`; **sáu trường bản quyền** `source_name`, `source_url`, `license`, `license_tier`, `usage_policy`, `commercial_safe`; không lưu audio. |
| `lesson_segments` | FK lesson, sequence, `start_ms`/`end_ms` + check, transcript, IPA, nullable `reference_pitch_f0` (đơn vị/format rõ); chỉ văn bản/numeric nhỏ. |
| `vocab_entries` | Tối giản headword/lemma, part of speech, IPA, definition/short ref, frequency/CEFR, nguồn/URL audio gốc và license metadata; không copy corpus lớn. |
| `user_srs_cards` | owner + vocab, due/interval/ease/reps/state; unique/index; chỉ schema, chưa có SRS scheduling. |
| `user_documents` | owner, safe filename/object key/MIME/size/hash/status/tier; metadata only, object ở R2. `prod/` hay `research_only/` enforced server-side. |
| `document_chunks` | user/document FK, text, `embedding vector(1024)` BGE-M3, generated/updatable `search_vector tsvector`, `license_tier`; filter bắt buộc user+tier. HNSW cosine + GIN lexical/topology; không mặc định đọc research. Research-version dùng schema riêng. BGE-M3 inference chưa triển khai ở Prompt 1. |
| `learning_attempts` | User, lesson nullable, placement/other, score/timing/idempotency; không dữ liệu raw ngoài schema. |
| `vietnamese_pronunciation_samples` | Opt-in consent/version/time, owner, phoneme labels `/s/, /t/, /d/, /θ/, /ð/`, private R2 `research_only/` key, metadata score nullable/status revoked; schema/vùng nghiên cứu không publish. Không seed hoặc thu âm tự động. |
| `cloud_quota_guard` | Provider (`db`, `r2`, `modal`), metric, threshold/current usage (nhỏ), checked/updated timestamp, status; ghi tối thiểu/aggregate, không raw provider secrets. DB guard enforced in transaction; external services periodic verified usage. |

**Giới hạn:** `pgvector` vector(1024)+HNSW và `tsvector` GIN là baseline; `pgvectorscale` optional, không thêm nếu không available trên free host. Lexical rank trên PostgreSQL dựa `tsvector` có thể khác BM25 chính xác; không mô tả sai. `cloud_quota_guard` không bảo đảm ngay tức thì kill external compute/API; cần threshold + client guard + dashboard alert, không tuyên bố bảo vệ bill tuyệt đối.

### 7. Giao diện Next.js song ngữ trên Cloudflare Pages Free

#### [NEW] `apps/web` (TypeScript strict, Zod, Next App Router, Tailwind, next-intl)

UI sáng/accessible, responsive, không tải fonts đến từ provider cần trả phí; locale URL `/vi`, `/en` với dùng từ điển parity. Routes landing, register, login, placement, dashboard. Client gọi API cloud same-origin proxy; Zod body/error; JWT in-memory, HttpOnly refresh, single-flight refresh; redirect protected page. Không giả vờ stateless đúng nghĩa nếu refresh cookie ở browser: cookie để đăng nhập là auth state tối thiểu; không lưu cache/mô hình/dataset/audio large.

- Trang landing: bốn kỹ năng + lộ trình CEFR, nút ngôn ngữ Việt/Anh, banner trạng thái **“Cloud-Only 0đ — 0 MB lưu trên máy”**; nếu telemetry hoặc quota chưa xác nhận thì banner đây là tuyên bố mode, không phải số đo thực tế đã chứng minh.
- Auth/placement: form friendly, clear field errors, progress/back-safe draft server-side, kết quả CEFR xác nhận. Có thông báo lỗi thân thiện nếu API/DB cloud asleep/rate-limited, không block vô hạn.
- Không tạo IndexedDB/OPFS/Cache API storage, service-worker cache lớn hay WebGPU downloader trong mốc này. Rule + contract opt-in tạm thời được chuẩn bị cho feature sau; chưa triển khai tải model. `/call-local` COOP/COEP là policy cô lập route khi có (không thêm header global).
- Không có raw LLM HTML, không `eval`.

### 8. Kiểm thử và tài liệu vận hành

- **API pytest:** health/ready fake dependency và cloud adapter unit; lỗi structured/request ID; register/login/me/logout/refresh rotation/reuse; CSRF/origin; password/token không log/response; export owner-only/không secret; delete/re-auth; consent opt-in; placement answers ẩn/idempotent/score/CEFR; quotas fail-closed; production query default commercial-safe/owner-only/tier isolation. Test SQLite/in-memory chỉ được gọi là unit fake và không chứa logic PostgreSQL-specific được chứng nhận.
- **PostgreSQL integration CI trên cloud runner:** schema upgrade/head; kiểm tra `vector`, `pg_trgm`, `research_only`/role/privilege; `vector(1024)` HNSW, `tsvector` GIN, `CONCURRENTLY` migration; downgrade test; storage guard logic. Không build/chạy Docker container local; CI hosted runner artifact tạm không phải kho dữ liệu cá nhân trên máy.
- **Frontend:** Vitest/RTL validation, auth/session refresh, placement/locales, consent, settings/export/delete, navigation/accessibility cơ bản; `tsc --noEmit`, production static build/Pages output. Test không dùng browser storage cho model/dataset.
- **CI/config:** workflow cloud test với secret references; `cloud config` validation không chỉ query provider; YAML/Alembic heads; không file credentials/env local. Không deploy/bật resource tính phí.
- **README:** hướng dẫn tạo project/secret, API/worker/Pages/Space deploy và free-tier check, migration direct URL, database/bucket 24h lifecycle (nêu độ trễ), quota guard, nơi dữ liệu thực sự lưu và limitation của cloud-only. Ghi chung “bảo đảm 0đ” không đúng; hạn mức phải được người vận hành giám sát.

## Verification Plan

### Automated tests

Trên cloud IDE/CI sau khi duyệt và repo/kết nối được thiết lập; không khởi tạo hay dựa vào database/local server:

```powershell
pnpm install --frozen-lockfile
uv sync --project apps/api --group dev
pnpm --filter web exec tsc --noEmit
pnpm --filter web exec vitest run
pnpm --filter web run build
uv run --project apps/api pytest apps/api/tests
uv run --project apps/api alembic -c apps/api/alembic.ini heads
```

Với cloud credentials đã được người dùng/secret store cấp và xác nhận free-tier, chạy cloud job (ví dụ `gh workflow run …` từ môi trường cloud không chứa secret):

```powershell
gh workflow run cloud-checks.yml
gh run list --workflow cloud-checks.yml --limit 3
```

Workflow cấu hình PostgreSQL/pgvector/extension ephemeral trên runner cloud (nếu plan runner/extension cho phép) và migration reach-test trên **một Neon/Supabase project test đã duyệt**, không production. Ghi revision, schema/extension/quyền đã thực sự pass. Nếu cloud runner không có secret/không đủ dung lượng build hoặc thiếu free-tier, báo rõ block; không khai báo đã migrate cloud.

### Browser verification

1. Sau deploy preview/cloud hoặc CI đúng cách, mở bằng **Browser Subagent** (nếu Antigravity điều khiển được) route `/vi` và `/en`, chụp landing + banner Cloud-Only desktop/mobile; kiểm tra console/network, không tải model/dataset/cache lớn trong application storage.
2. Đăng ký user thử nghiệm duy nhất → thấy consent audio không chọn sẵn → login/logout → refresh/reload → me. Chụp screenshots các bước; access token không ở `localStorage`; không xác nhận UI như đã chạy khi backend còn block.
3. Placement A1–C2 → kết quả lưu cloud → chuyển ngôn ngữ; xác nhận CEFR hiển thị. Kiểm tra lỗi API/DB sleep có thông báo.
4. Nếu Browser Subagent chưa available, ghi đúng limitation; Playwright fallback chỉ ghi fallback bot, không dùng nó để tuyên bố Browser Subagent đã pass.

### Manual cloud checks

- Xác nhận trong trạng thái/vận hành: hai schema `public`/`research_only`, hai vùng bảo vệ prefix R2 và lifecycle `1 day`, guard thresholds DB <450 MB/R2 <9.5 GB, Modal cap <$28 và `scaledown_window=60`. Kiểm tra object tạm thực sự cleanup khi đủ thời gian/trigger.
- Xác nhận free-tier thực tế của tài khoản trước khi host app CPU và không bật dịch vụ/quota tính tiền khi bản plan yêu cầu không xác nhận. Ghi kết quả actual provider/deploy trong Walkthrough sau khi duyệt/thực thi; không tạo tài khoản mới hay nhập thẻ thanh toán.

## Rollback / Guardrails

- Không tạo/xoá bucket/hosting/DB thật khi chưa có lệnh cụ thể và giới hạn free-tier được xác minh; không nâng cấp gói. Chạy migration test trước, backup/restore cloud theo khả năng Free (một số tier không có backups).
- Nếu trôi chi phí/free quota bị warn: dừng worker/endpoint cloud, giữ dữ liệu (không xoá ngẫu nhiên), thông báo người vận hành. Không dùng API paid để workaround.
- Không commit `.env`, tokens, password hash, audio hay PII vào repo. Mọi tài khoản test và object test nên ở vùng test rõ ràng, xoá sau khi kiểm thử theo chính sách user.
- Chỉ chuyển từ kế hoạch sang mã khi người dùng duyệt, có đúng host/account phù hợp `$0`; nếu không, giữ code/config/test artifacts chưa deploy và báo block thực tế.
