# Architecture Plan — Antigravity Experts and Cloud-Only Scaffold

## Mục tiêu

Dựa trên Prompt 1 đã có trong `Ddcc0022/fluent-ai-cloud`, chốt kiến trúc triển khai Cloud-Only `$0` trước khi tạo **ba custom subagent Antigravity** có tên `chuyen-gia-devops`, `chuyen-gia-backend` và `chuyen-gia-giao-dien`. Sau khi người dùng duyệt, tôi sẽ gọi đúng ba agent này song song trong phạm vi không chồng lấn, tích hợp kết quả vào một branch, rồi kiểm thử qua cloud CI. Không viết lại nền tảng hiện có và không tạo DB/MinIO/Docker hay dữ liệu người dùng trên máy.

### Hiện trạng đã kiểm tra

- Repo public `Ddcc0022/fluent-ai-cloud`, `main` đang ở `9027c50`; preview HTTPS `https://ddcc0022.github.io/fluent-ai-cloud/` đã trả `200`.
- `main` đã có workflow `cloud-checks.yml` và `deploy-static-preview.yml`, static export Next.js, API health/auth/placement cơ bản, migration `0001_cloud_core`, rules, skills, Codespace config.
- CI gần nhất trên `main` đã pass pytest/typecheck/Vitest/web build và migration thật trên PostgreSQL 16 + pgvector của runner tạm. Preview tĩnh deploy bằng GitHub Pages; login thật vẫn chưa live vì không có API/DB cloud được cấp.
- Nhánh làm việc `codex/prompt-1-cloud` có thêm artifact `pages-preview-*.png`, walkthrough/plan chưa merge hết; sẽ kiểm tra và tái sử dụng trước khi tạo branch mới.
- Chưa có `.agents/agents/*.md` cho ba chuyên gia và chưa có custom subagent tương ứng để giao? Sẽ tạo trước khi gọi; mỗi agent nhận phần việc nhỏ, đọc repo, **không** triển khai production.

## User Review Required

> [!IMPORTANT]
> **ĐÃ DUYỆT: tiếp tục hoàn tất Công việc 1 và dùng ba agent song song để thiết kế web đẹp hơn.** Người dùng trả lời yêu cầu duyệt kế hoạch là “tiếp tục làm công việc 1 cho hoàn tất và dùng các agent để thiết kế web cho đẹp”. Kế hoạch này khóa phạm vi scaffold; không tự mở thêm module voice/RAG/harvester và không cấp phát production/hosting tính phí. Nếu cần chọn Neon/Supabase hoặc GPU free sau khi hoàn tất scaffold, coordinator báo blocker, không tự nâng cấp.

> [!IMPORTANT]
> **Ba agent là Antigravity subagents trong `.agents/agents/`**, không phải agent ngoài repo. Tôi sẽ tạo định nghĩa `chuyen-gia-devops.md`, `chuyen-gia-backend.md`, `chuyen-gia-giao-dien.md` (YAML frontmatter + nhiệm vụ, quyền giới hạn) rồi dùng cơ chế subagent cloud/worktree để chạy song song. Mỗi agent sở hữu file riêng; coordinator chịu trách nhiệm merge, test và walkthrough. Nếu Antigravity không quản lý được custom subagent trong phiên hiện tại, tôi có thể tạo tiến trình agent song song trên cloud theo đúng tên nhưng phải báo rõ giới hạn đó.

> [!WARNING]
> **Không tự bật dịch vụ trả phí.** Chưa có credential Neon/Supabase, R2, Cloudflare Pages hoặc host FastAPI miễn phí được kết nối. Lần triển khai này chỉ xác minh khung/cấu hình và CI; không tạo tài khoản, nhập thẻ, nâng gói hoặc deploy API/DB ngoài free-tier đã xác nhận.

### Kiến trúc chốt trong khung

```text
Cloudflare/GitHub Pages (static UI, no app data cache)
                  │ configured HTTPS API origin
                  ▼
FastAPI on confirmed free CPU host (no local Docker)
                  │ pooled TLS DB connection
                  ▼
Managed PostgreSQL 16 + pgvector + pg_trgm (public / research_only)
                  │
Cloud R2 object metadata + short-lived uploads / Upstash or Postgres queue
Telemetry reads → cloud_quota_guard (<450 MB DB, <9.5 GB R2, <$28 Modal)
```

- Production API routes default `commercial_safe=true`; `research_only` is a separate namespace with least-privilege roles and never read by the public API. A provider schema/role test is tracked as a deployment gate.
- API/frontend have one explicit API base variable at build/runtime; the preview must keep showing a truthful “API not deployed” state if unset.
- All development and validation happen in GitHub/Codespaces/Actions. The client daemon, browser preview and uploaded screenshots do not become DB, data or model storage.

## Open Questions

- Chốt 3 agent **chỉ dựng khung/sửa gap trong phạm vi Prompt 1** (tái dùng code hiện có), hay muốn mở thêm chức năng ngoài Prompt 1 như voice/RAG/upload trong cùng lượt? _(Đề xuất: chỉ khung Prompt 1; giữ lượt này nhỏ và có thể kiểm thử.)_
- Chọn API/DB free host để deploy thật sau scaffold: Neon Free hay Supabase Free, và host FastAPI nào miễn phí với tài khoản của bạn? _(Kế hoạch sẽ dừng ở scaffold chưa deploy nếu chưa chốt được free-tier/credential.)_
- Có đồng ý để repo tiếp tục **public** cho GitHub Pages Free không? Repo hiện public; nếu muốn private cần giả định free preview khác.

## Proposed Changes — sau khi duyệt

### 1. Ba custom subagent Antigravity

#### [NEW] `.agents/agents/chuyen-gia-devops.md`, `.agents/agents/chuyen-gia-backend.md`, `.agents/agents/chuyen-gia-giao-dien.md`

Mỗi file có frontmatter `name`, `description`, `mainAgent: false`, danh sách tool tối thiểu và policy 실행; body mô tả phạm vi viết, nguồn đọc, cấm dữ liệu cục bộ/secret và đầu ra báo cáo.

| Agent | Nhiệm vụ khung (file không chồng lấn) | Thuộc sở hữu chính |
|---|---|---|
| `chuyen-gia-devops` | Rà soát cloud bootstrap: cấu hình provider contract/free cap, CI migration workflow, R2 schema/prefix rule document; **không** tạo cloud resource hay secret. Đề xuất bổ sung job `config-check` test cấu hình `.env.cloud-free.example`, quy tắc quota và static deploy workflow nếu thiếu. | `.devcontainer/**`, `.github/workflows/**`, `.env.cloud-free.example`, hạ tầng/README cloud, script static docs |
| `chuyen-gia-backend` | Bổ sung schema/API **chỉ trong gap Prompt 1**: consent history/revocation endpoint, privacy export/delete, quota guard & `commercial_safe`/research boundary tests; đánh giá auth DB-session/refresh rotation trên cloud PostgreSQL. Giữ FastAPI/Pydantic v2/SQLAlchemy 2.0 async. | `apps/api/**`, migration nếu thực sự cần; không đụng web/µinfra |
| `chuyen-gia-giao-dien` | Rà soát và hoàn tất scaffold Next.js, đồng thời thiết kế lại UI sáng hiện đại có chiều sâu: typographic scale, nền/panel tinh tế, card 4 kỹ năng, CEFR roadmap, progress/feedback, auth/placement/settings rõ ràng; bảo toàn a11y, responsive, từ điển Việt–Anh và Cloud-Only banner. Không thêm model download, cache dữ liệu lớn hay chức năng ngoài scope. | `apps/web/**` và test UI; không đụng backend/workflows |

### 2. Điều phối và quyền ghi

- Agent devops tạo nhánh/worktree cloud riêng từ base đã chốt; các agent chỉ **đề xuất diff** hoặc commits trên branch riêng tương ứng. Không cùng sửa `AGENTS.md`, root package, `artifacts/prompt-1-implementation-plan.md`, `walkthrough.md`.
- Ba agent chạy song song với prompt giao ít nhất: base commit, file phạm vi, quy tắc lint/test cloud, mẫu báo cáo `files changed / tests run / blockers / follow-ups`. Không dùng agent này để sửa file của agent khác; không tạo DB/local volume.
- Coordinator xem diff, phát hiện overlap, tích hợp tuần tự vào một branch chung, chạy test CI cloud và cập nhật walkthrough. Nếu một agent bị block hoặc không tạo được subagent native, ghi rõ và chuyển sang fallback hai agent độc lập không giao lấn.

### 3. Scaffold/contract cần khóa

- Devops: đính kèm biến required/optional, `DATABASE_DIRECT_URL` cho migration; không chạy migration trên pooled runtime; R2 Livecycle 1 ngày ghi chú có độ trễ, prefix tách `prod/`/`research_only/`; setup Codespaces cloud-only; không chấp nhận quota vượt giới hạn.
- Backend: route health/readiness, auth cookies/JWT expiry/CSRF, consent mặc định tắt, owner+license filters, quota fail-closed, error envelope. Schema PostgreSQL thật không bị thay bằng SQLite; các ngoại lệ phải được test riêng trong cloud runner.
- Frontend: static Pages basePath/API base explicit, blank base -> nói API chưa deploy; no large local caches, per-path COOP/COEP; UI auth/error/placement/settings bilingual. Giữ route hiện có không phá preview.

### 4. Kiểm tra và bàn giao

- Không sửa production hoặc deploy provider mới. Chạy **cloud CI** với `pytest`, `tsc --noEmit`, `vitest`, Next static build, giữ job `postgres_migration` thật trên runner tạm. Chạy test contract cấu hình và scan secret/quy tắc `.agents/workflows/` không tồn tại.
- Ghi commit/target của từng agent, kết quả CI cuối, và bất kỳ giới hạn nào (native Antigravity subagent không khả dụng, trang preview, Browser Subagent) vào artifact `walkthrough.md`; không dùng screenshot fallback để thay chứng minh auth live.
- Nếu đủ thời gian và preview tĩnh thay đổi, xác nhận URL Pages bằng Browser Subagent nếu có; nếu không, ghi block rõ. Register/login live vẫn yêu cầu API+DB cloud miễn phí được cấp phép.

## Verification Plan

### Automated tests

Sau khi triển khai trên cloud branch/repo (thay các lệnh bằng workflow CI tương ứng khi không muốn chạy máy local):

```powershell
pnpm install --frozen-lockfile
pnpm --filter web exec tsc --noEmit
pnpm --filter web exec vitest run
pnpm --filter @fluent/web run build
uv run --project apps/api pytest apps/api/tests
uv run --project apps/api alembic -c apps/api/alembic.ini heads
```

GitHub Actions `cloud-checks.yml` là cửa chính; kiểm tra log job `api`, `web`, `postgres_migration` (PostgreSQL/pgvector tạm trên runner cloud). Không tạo local service hay chạy DDL DB cloud production nếu chưa có credential đã duyệt.

### Manual verification

- Xác nhận trong GitHub/CR: ba file agent có YAML frontmatter hợp lệ, chỉ ba chuyên gia được gọi đúng phạm vi và không sửa file overlap; nếu chạy native Antigravity subagent hay fallback thì ghi bằng chứng.
- Preview Pages vẫn HTTP 200 và route `/vi/register/` hiện thông báo API chưa deploy khi API base trống; nếu API live được cấp, chụp/lỗi browser cho đăng ký → đăng nhập → reload.
- Backup rollback: không sửa main không qua CI; không xoá cloud DB/bucket; PR/branch rollback bằng cách revert commit nếu test fail. Giữ repo public hay revert về private phải theo quyết định người dùng.
