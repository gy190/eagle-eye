# AGENTS.md — 鹰眼（eagle-eye）

A 股量化 Web 系统，按三阶段实施：信息展示（涨停/跌停/连板 + 盘中实时）→ 选股交易（监控 + 企业微信通知）→ 回测验证。当前状态：设计已批准，第一阶段计划已写好，尚未开始编码。

## 先读什么

- 设计文档（架构、口径、UI、技术约束的唯一来源）：`docs/superpowers/specs/2026-12-26-ashare-backtest-monitor-design.md`
- 当前阶段实施计划：`docs/superpowers/plans/2026-12-27-phase1-info-display.md`
- 本文件只是摘要；与设计文档冲突时，以设计文档为准（重点：5.9 UI/移动端/组件库、5.10 技术约束）。
- 改代码前先读对应章节；实现与设计不一致时先停下改文档，再改代码。

## 环境与命令

- 本机：无管理员权限的 Windows 11，Git Bash。每个 shell 先导出 PATH：
  `export PATH="$LOCALAPPDATA/Microsoft/WinGet/Links:/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"`
- 后端（Python 3.12，只用 uv；`uv.lock` 入库）：
  - `cd backend && uv sync`
  - `uv run pytest -q`、`uv run ruff check eagle_eye tests`、`uv run ruff format --check .`
  - CLI：`uv run eagle-eye init-db | create-admin | serve | scheduler | backfill --start YYYY-MM-DD | update-daily | poll-realtime --once | catch-up | doctor | dump-openapi --out openapi.json`
- 前端（Vue3 + Vite + TS）：`cd frontend && npm install`、`npm run gen:api`、`npm run build`、`npm run dev`
- 一键检查：`bash scripts/check.sh`（ruff + pytest + dump-openapi + gen:api + schema.d.ts 漂移检查 + build）
- 运行时版本：`.python-version` = 3.12，`.nvmrc` = 26.13.0；日志级别用 `LOG_LEVEL`（默认 INFO）。
- 本机没有 Docker：Dockerfile / compose 照常维护，本地验证用原生命令。

## 硬约束（详见设计 5.10）

- 前端严格 TS：`src/` 只有 `.ts` / `.vue`（`<script setup lang="ts">`）；禁止 `.js`、`any`、`@ts-ignore`；`npm run build` 零错误。
- 样式只用 5.9 令牌（CSS 变量）与 SFC `scoped`；禁止 Tailwind / UnoCSS / CSS-in-JS、禁止硬编码色值；Element Plus 只做交互控件，禁用 `el-table` / `el-card` / `el-menu` / `el-alert`；数据展示组件自研。
- 后端分层：外部数据源只在 `core/data/sources/`；行情读写只经 `MarketStore`；API 只读 Parquet；涨跌停 / 连板 / 复权只在 `core/limit_rules.py`、`core/data/derived.py`、`core/data/updater.py`。
- 时间一律 `Asia/Shanghai`（`core/timeutil.py` 的 `now_cn()`）；价格用 `Decimal` + `ROUND_HALF_UP`，比较带 0.005 容差。
- 除 `/api/health`、`/api/auth/login` 外所有 `/api` 接口要求 JWT；错误响应统一信封 `{"code","message","fields"?}`（设计 5.11.2）；响应不得泄露 `password_hash`、完整 webhook、密钥。
- 写 Parquet 的任务（定时更新、回补、补跑、刷新）必须先获取 `market_writer` 锁，由 scheduler 或 CLI 执行；API 手动触发只入队 `job_requests`（设计 5.11.1）。
- 时间判断统一用 `core/timeutil.py`；数据库变更走 `migrations/` 版本化迁移（不再直接 `create_all`）。
- **Parquet 破坏性变更规则**：Parquet 只允许**新增可空列**（读取用 `union_by_name=true` 兼容旧文件）；**破坏性变更**（删除/重命名列、改类型、改字段语义）必须 `DATA_SCHEMA_VERSION` +1、更新 `doctor` 检查并重新 `backfill` 重建，禁止原地改旧文件。数据库迁移只追加、不改已提交迁移；接口破坏性变更须重新 `npm run gen:api` 并提交 `frontend/src/api/schema.d.ts`。
- 任务 / 回补 / 补跑必须幂等；失败写日志表，不静默。
- 新模块必须带 pytest 测试；真实网络测试标 `@pytest.mark.integration` 且默认不跑。

## 提交与边界

- Conventional Commits（`feat:` / `fix:` / `chore:` / `docs:` / `test:`）；按计划任务小步提交。
- 不提交 `data/`、`.env`、`*.db`、`node_modules/`、`dist/`、`__pycache__/`。
- 当前阶段不引入 Redis / PostgreSQL / Celery / 第二套 UI 库；不实盘下单；不做 5 分钟数据 / 回测 / 监控。
- 修改设计文档或计划前先与用户确认。
