# Phase 1 信息展示模块 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 跑通鹰眼系统技术框架，完成近 2 年 + 当日全市场涨停/跌停/炸板/连板数据与信息要素的采集、入库、盘中实时展示，以及可筛选排序的 Web 页面。

**Architecture:** Python FastAPI 后端（SQLite WAL 存应用数据，Parquet + DuckDB 存行情宽表），Vue3 + Element Plus + ECharts 前端构建后由 FastAPI 托管静态文件；APScheduler 独立进程负责 15:10 日线更新、盘中 30 秒实时轮询、08:30 漏跑补偿；数据源经适配器封装（BaoStock 历史、AkShare/东财快照与涨停池）。

**Tech Stack:** Python 3.12、uv、FastAPI、SQLAlchemy 2.0、Pydantic v2、pandas、pyarrow、duckdb、APScheduler、akshare、baostock、httpx、bcrypt、PyJWT、pytest；Node 26（zip 便携版）、Vue 3、Vite、TypeScript、Element Plus、ECharts、axios、vue-router、pinia。

**Spec:** `docs/superpowers/specs/2026-12-26-ashare-backtest-monitor-design.md`（本计划实现第 5 章公共基础与第 6 章第一阶段；第二、三阶段另出计划）

## Global Constraints

- 时区统一 `Asia/Shanghai`；日期用 `YYYY-MM-DD` 字符串。
- 内部标的格式 `600000.SH` / `000001.SZ` / `830799.BJ`；适配器边界做格式转换。
- 复权：`adj_factor` 为后复权因子，`后复权价 = 未复权价 × adj_factor`；回补 `adj_factor = 后复权收盘 / 未复权收盘`（6 位小数）；增量正常日不变，除权日（快照昨收与本地上一交易日收盘差 > 0.005）`adj_factor_today = adj_factor_prev × 本地上一交易日收盘 / 快照昨收`。
- 涨跌停价 `round(pre_close × (1 ± limit_pct), 2)` 四舍五入到 0.01 元；涨停 `close ≥ limit_up_price − 0.005`；跌停 `close ≤ limit_down_price + 0.005`；炸板 `high ≥ limit_up_price − 0.005` 且 `close < limit_up_price − 0.005`。
- 涨跌幅比例：主板 10%（ST 5%）；创业板（300/301/302）与科创板（688/689）20%；北交所 30%；无涨跌幅限制期（主板/创业板/科创板 `list_days ≤ 5`，北交所 `list_days ≤ 1`，`list_days` 上市首日为 1）标记 `limit_status="无限制"`，不计入涨停/跌停/连板。
- 连板数：按市场交易日历连续交易日收盘涨停天数（首板=1）；非涨停或停牌日断板归零；连板股票 = 连板数 ≥ 2。
- 盘中实时口径：涨停=最新价 ≥ 涨停价−0.005；跌停=最新价 ≤ 跌停价+0.005；炸板=最高价 ≥ 涨停价−0.005 且最新价 < 涨停价−0.005；实时连板数 = 当前封板涨停 ? 上一交易日连板数 + 1 : 0。
- 盘中轮询窗口：交易日 09:25–11:35、12:55–15:05，每 30 秒一次；15:10 后以收盘最终数据为准。
- 数据文件：`DATA_DIR/market/daily/{YYYY}.parquet`、`limit_daily/{YYYY}.parquet`、`stock_meta.parquet`、`stock_concepts.parquet`、`share_capital.parquet`、`calendar.parquet`、`index/{symbol}.parquet`。
- 权限：`admin` 与 `user`；JWT HS256 7 天过期，请求头 `Authorization: Bearer`；写操作（用户管理、手动更新/回补）仅 admin。
- 无管理员权限的 Windows 开发机：uv 用 `winget install --id astral-sh.uv -e --scope user`；Node 已通过 fnm 安装（v26.13.0，npm 11.20.0），在 Git Bash 中执行 `export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"`（或 `eval "$(fnm env --shell bash)"`）；不依赖 Docker 完成本地验证（Docker 文件仍交付）。
- 后端测试命令：`cd backend && uv run pytest -q`；每个任务结束必须全绿并提交。
- 技术约束以设计文档 5.10 为准：后端 `uv run ruff check` 与 `uv run pytest -q` 全绿；前端 `npm run build`（`vue-tsc -b`）零错误；前端只用 TS（禁 `any`/`@ts-ignore`）、样式只用 5.9 令牌、组件与依赖边界见 5.10。
- 工程基础设施以设计文档 5.11 为准：统一错误信封（`api/errors.py`）、轻量迁移（`migrations/` + `schema_migrations`）、`core/timeutil.py`、`job_requests` + `market_writer` 单写锁（API 只入队）、OpenAPI 生成前端类型、`scripts/check.sh`、`eagle-eye doctor`、前端 `useRequest` 三态；C 组待办（5.12）本阶段不实现。

## Review Focus

1. **除权除息日的增量复权与涨跌停口径**：快照"昨收"与本地上一交易日收盘不一致时，`adj_factor_today` 必须按连续公式更新，且 `limit_up_price` 用交易所昨收（除权参考价）计算——测试在 Task 8。
2. **新股无涨跌幅期 / 北交所 / ST 判定**：`limit_pct` 返回 `None` 时不得计入涨停/跌停/连板；ST 仅主板 5%，创业板/科创板 ST 仍 20%——测试在 Task 3、Task 6。
3. **停牌日断板与连板延续**：个股某交易日无 K 线（停牌）时，下一交易日重新涨停的连板数从 1 开始，不延续——测试在 Task 6。
4. **涨停池/实时快照字段缺失时的降级**：涨停池 enrich 失败或快照缺字段时，核心日线派生数据仍应入库并记录告警；API 返回可空字段为 null 而非报错——测试在 Task 8、Task 11。
5. **空库 / 未回补状态**：数据库与 Parquet 尚无数据时，`/api/limit-stocks`、`/api/market/status` 与页面应返回空结果与明确状态（而非 500）——测试在 Task 5、Task 11。

## File Structure

```
eagle-eye/
├── .gitignore
├── .env.example
├── README.md
├── backend/
│   ├── pyproject.toml
│   ├── eagle_eye/
│   │   ├── __init__.py
│   │   ├── config.py               # Settings（pydantic-settings）
│   │   ├── db.py                   # SQLite 引擎、SessionLocal、init_db
│   │   ├── models.py               # ORM：User/DataUpdateLog/RealtimePool/JobProgress/AppSetting
│   │   ├── schemas.py              # Pydantic 请求/响应、LimitQuery
│   │   ├── security.py             # bcrypt 哈希、JWT
│   │   ├── app.py                  # create_app：路由、CORS、静态托管、启动种子
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── deps.py             # get_current_user / require_admin
│   │   │   ├── auth.py             # /api/auth/*
│   │   │   ├── users.py            # /api/users*
│   │   │   ├── limit_stocks.py     # /api/limit-stocks*
│   │   │   ├── stocks.py           # /api/stocks/*
│   │   │   └── market.py           # /api/market/*、/api/health
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── symbols.py          # 标的格式转换、板块判断
│   │   │   ├── calendar.py         # TradingCalendar
│   │   │   ├── limit_rules.py      # 涨跌停价/状态/连板纯函数
│   │   │   └── data/
│   │   │       ├── __init__.py
│   │   │       ├── store.py        # MarketStore：Parquet 读写 + DuckDB 查询
│   │   │       ├── derived.py      # 日线 → limit_daily 派生
│   │   │       ├── backfill.py     # 历史回补
│   │   │       ├── updater.py      # 每日 15:10 增量更新
│   │   │       ├── realtime.py     # 盘中实时池与轮询
│   │   │       └── sources/
│   │   │           ├── __init__.py
│   │   │           ├── base.py     # Protocol 与重试/节流
│   │   │           ├── baostock_source.py
│   │   │           ├── akshare_source.py
│   │   │           └── eastmoney_fast.py
│   │   ├── scheduler.py            # APScheduler 入口（固定任务）
│   │   └── cli.py                  # init-db/create-admin/serve/backfill/update-daily/poll-realtime
│   └── tests/
│       ├── conftest.py
│       ├── test_symbols.py
│       ├── test_calendar.py
│       ├── test_limit_rules.py
│       ├── test_derived.py
│       ├── test_store.py
│       ├── test_backfill.py
│       ├── test_updater.py
│       ├── test_realtime.py
│       ├── test_auth_api.py
│       └── test_limit_api.py
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   └── src/
│       ├── main.ts
│       ├── App.vue
│       ├── router.ts
│       ├── api/client.ts
│       ├── stores/auth.ts
│       └── views/
│           ├── LoginView.vue
│           ├── LimitView.vue
│           ├── StockView.vue
│           └── AdminView.vue
└── docker/
    ├── Dockerfile
    └── docker-compose.yml
```

> 5.11 工程基础设施新增的文件在对应任务中创建：`backend/eagle_eye/api/errors.py`、`backend/eagle_eye/migrations/`、`backend/eagle_eye/core/timeutil.py`、`backend/eagle_eye/core/jobs.py`、`backend/eagle_eye/core/data/doctor.py`、`scripts/check.sh`、`.github/workflows/ci.yml`、`frontend/src/vite-env.d.ts`、`frontend/src/api/errors.ts`、`frontend/src/composables/useRequest.ts`、`frontend/src/utils/format.ts`。

---

### Task 0: 工具链与仓库骨架

**Files:**
- Create: `.gitignore`, `.env.example`, `.python-version`, `.nvmrc`, `README.md`, `backend/pyproject.toml`, `backend/eagle_eye/__init__.py`, `backend/tests/conftest.py`

**Interfaces:**
- Consumes: 无
- Produces: 可运行的 `uv` 环境（Python 3.12）；`pytest` 可执行；git 仓库

- [ ] **Step 1: 安装工具链（无管理员权限）**

```bash
winget install --id astral-sh.uv -e --scope user --accept-package-agreements --accept-source-agreements
export PATH="$LOCALAPPDATA/Microsoft/WinGet/Links:$PATH"
uv --version
uv python install 3.12
export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"
node --version && npm --version
```

Expected: `uv --version` 输出 0.14.x；`uv python list` 可见 3.12；`node --version` 输出 v26.13.0；`npm --version` 输出 11.20.0。后续每个 shell 命令前都 `export PATH="$LOCALAPPDATA/Microsoft/WinGet/Links:/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"`。

- [ ] **Step 2: 初始化 git 与目录**

```bash
cd /d/code/eagle-eye && git init
mkdir -p backend/eagle_eye/api backend/eagle_eye/core/data/sources backend/tests
```

- [ ] **Step 3: 写 `.gitignore`、`.env.example`、`backend/pyproject.toml`、`backend/eagle_eye/__init__.py`**

`.gitignore` 至少包含：`.venv/`、`__pycache__/`、`*.pyc`、`.pytest_cache/`、`data/`、`frontend/node_modules/`、`frontend/dist/`、`.env`、`*.db`、`backend/openapi.json`。`.python-version` 写 `3.12`；`.nvmrc` 写 `26.13.0`（运行时版本固定，见设计 5.11.14）。

`.env.example`：

```
DATA_DIR=./data
DB_PATH=./data/eagle_eye.db
JWT_SECRET=change-me-to-a-long-random-string
ADMIN_USERNAME=admin
ADMIN_PASSWORD=admin123
TZ=Asia/Shanghai
SITE_ADDRESS=
```

`backend/pyproject.toml`：

```toml
[project]
name = "eagle-eye"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115", "uvicorn[standard]>=0.30", "sqlalchemy>=2.0",
  "pydantic>=2.7", "pydantic-settings>=2.3", "pandas>=2.2", "pyarrow>=16",
  "duckdb>=1.0", "apscheduler>=3.10,<4", "akshare>=1.14", "baostock>=0.8.9",
  "httpx>=0.27", "bcrypt>=4.1", "pyjwt>=2.8", "python-multipart>=0.0.9",
]

[dependency-groups]
dev = ["pytest>=8.2", "pytest-cov>=5", "ruff>=0.6"]

[tool.ruff]
line-length = 100

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
markers = ["integration: hits real network data sources (deselect with -m 'not integration')"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["eagle_eye"]
```

`backend/eagle_eye/__init__.py` 为空文件。`backend/tests/conftest.py` 先放占位 `import pytest`，后续任务补充 fixture。

- [ ] **Step 4: 安装依赖并验证**

Run: `cd backend && uv sync && uv run pytest -q`
Expected: 依赖安装成功，pytest 输出 `no tests ran`（exit code 5 可接受，或先写一个 `tests/test_smoke.py::test_import` 断言 `import eagle_eye`）。

- [ ] **Step 5: 写 README 初版并提交**

README 记录：项目定位、工具链安装命令、后端测试命令、`uv run eagle-eye --help` 用法占位。

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "chore: bootstrap repo, toolchain and backend package"
```

---

### Task 1: 配置、数据库、用户与认证

**Files:**
- Create: `backend/eagle_eye/config.py`, `backend/eagle_eye/db.py`, `backend/eagle_eye/models.py`, `backend/eagle_eye/security.py`, `backend/eagle_eye/logging_setup.py`, `backend/eagle_eye/api/__init__.py`, `backend/eagle_eye/api/deps.py`, `backend/eagle_eye/api/errors.py`, `backend/eagle_eye/api/auth.py`, `backend/eagle_eye/api/users.py`, `backend/eagle_eye/migrations/__init__.py`, `backend/eagle_eye/migrations/0001_initial.py`, `backend/eagle_eye/schemas.py`, `backend/tests/test_auth_api.py`, `backend/tests/test_db_errors.py`
- Modify: `backend/tests/conftest.py`

**Interfaces:**
- Consumes: Task 0 的包骨架
- Produces:
  - `config.Settings`、`config.get_settings() -> Settings`（字段：`data_dir: Path`、`db_path: Path`、`jwt_secret: str`、`admin_username: str`、`admin_password: str`、`frontend_dist: Path`、`tz: str = "Asia/Shanghai"`、`log_level: str = "INFO"`）
  - `logging_setup.setup_logging(level: str = "INFO") -> None`（统一格式：Asia/Shanghai 时间、级别、模块名、消息；CLI / `create_app` / scheduler 启动时调用）
  - `db.make_engine(db_path: Path) -> Engine`、`db.init_db(settings: Settings) -> None`、`db.run_migrations(engine) -> list[str]`（执行未应用迁移并记录到 `schema_migrations`，返回本次应用的版本号列表）、`db.get_session() -> Iterator[Session]`（FastAPI 依赖）、`db.SessionLocal`
  - `migrations.MIGRATIONS: list[tuple[str, Callable[[Connection], None]]]`（按版本号排序）；`migrations/0001_initial.py::upgrade(conn)` 调 `Base.metadata.create_all(conn)`
  - `models.User(id, username, password_hash, role, is_active, created_at)`；`models.DataUpdateLog`、`models.RealtimePool`、`models.JobProgress`、`models.AppSetting`、`models.JobLock(name PK, owner, acquired_at, expires_at)`、`models.JobRequest(id, job_type, params_json, status, requested_by, attempts, error, created_at, started_at, finished_at)`（本任务只建表）
  - `api.errors.AppError(code: str, message: str, status_code: int = 400, fields: list[dict] | None = None)`、`api.errors.ErrorResponse`、`api.errors.install_error_handlers(app: FastAPI) -> None`；所有非 2xx 响应体为 `{"code", "message", "fields"?}`（设计 5.11.2）
  - `security.hash_password(pw: str) -> str`、`verify_password(pw: str, hashed: str) -> bool`、`create_access_token(subject: str, role: str) -> str`、`decode_token(token: str) -> dict`
  - `api.deps.get_current_user`、`api.deps.require_admin`
  - API：`POST /api/auth/login` → `{"access_token": str, "token_type": "bearer", "user": {"id", "username", "role"}}`；`GET /api/auth/me`；`GET/POST /api/users`、`PATCH /api/users/{id}`（admin）；错误响应统一信封

- [ ] **Step 1: 写失败测试 `backend/tests/test_auth_api.py`**

```python
from datetime import date

def test_login_and_me(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    assert r.json()["user"]["role"] == "admin"
    r2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200 and r2.json()["username"] == "admin"

def test_login_wrong_password(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401

def test_user_endpoints_require_admin(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    admin_h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.post("/api/users", json={"username": "u1", "password": "pw123456", "role": "user"}, headers=admin_h).status_code == 201
    u = client.post("/api/auth/login", json={"username": "u1", "password": "pw123456"}).json()
    user_h = {"Authorization": f"Bearer {u['access_token']}"}
    assert client.get("/api/users", headers=user_h).status_code == 403
    assert client.get("/api/auth/me", headers=user_h).json()["role"] == "user"

def test_inactive_user_cannot_login(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    uid = client.post("/api/users", json={"username": "u2", "password": "pw123456", "role": "user"}, headers=h).json()["id"]
    client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=h)
    assert client.post("/api/auth/login", json={"username": "u2", "password": "pw123456"}).status_code in (401, 403)

def test_error_envelope_on_auth_failure(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == "UNAUTHORIZED" and body["message"]

def test_validation_error_has_fields(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    resp = client.post("/api/users", json={"username": "u3", "password": "123", "role": "user"}, headers=h)
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR" and body["fields"]

def test_spa_fallback_and_unknown_api(client, admin_user):
    r = client.get("/limit")                      # 非 /api 的 GET 回退到 index.html
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    r2 = client.get("/api/does-not-exist")        # /api 未知路径始终 JSON 错误信封
    assert r2.status_code == 404 and r2.json()["code"] == "NOT_FOUND"
```

`test_db_errors.py`：

```python
import pytest
from eagle_eye import migrations
from eagle_eye.db import make_engine, run_migrations

def test_migrations_apply_once(tmp_path, monkeypatch):
    engine = make_engine(tmp_path / "t.db")
    applied = run_migrations(engine)
    assert applied == ["0001_initial"]
    assert run_migrations(engine) == []            # 幂等
    called = []
    monkeypatch.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS + [("0002_fake", lambda conn: called.append(1))])
    assert run_migrations(engine) == ["0002_fake"]
    assert called == [1] and run_migrations(engine) == []
```

`conftest.py` 增加：`settings(tmp_path, monkeypatch)` fixture（`DATA_DIR=tmp_path/"data"`、`DB_PATH=tmp_path/"test.db"`、`JWT_SECRET="test-secret"`、`FRONTEND_DIST=tmp_path/"frontend_dist"` 并创建该目录下的 `index.html`（内容 `<div id="app"></div>`），清掉 `get_settings` 缓存）；`app` fixture 用 `create_app(settings)`；`client` fixture 用 `TestClient(app)`；`admin_user` fixture 调 `init_db` + 种子管理员。

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_auth_api.py -q`
Expected: FAIL（`ImportError: cannot import name 'create_app'`）

- [ ] **Step 3: 实现 `config.py`、`db.py`、`models.py`、`security.py`、`schemas.py`、`api/deps.py`、`api/auth.py`、`api/users.py`、`app.py`**

要点：
- `Settings` 用 `pydantic-settings`，`model_config = SettingsConfigDict(env_file=".env", extra="ignore")`；`get_settings` 用 `lru_cache`。
- `db.py`：`make_engine(db_path)` 建 SQLite 引擎（`connect_args={"check_same_thread": False}`）并 `event.listens_for(engine, "connect")` 执行 `PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000`；`run_migrations(engine)` 建 `schema_migrations(version TEXT PRIMARY KEY, applied_at TEXT)`，按版本号顺序执行 `migrations.MIGRATIONS` 中未应用的 `upgrade(conn)`（事务内，失败回滚），返回本次应用列表；`init_db(settings)` 创建数据目录、`run_migrations`、若无用户则按 `admin_username/admin_password` 种子 admin（不再直接 `create_all`）。
- `migrations/__init__.py` 暴露 `MIGRATIONS`（导入 `0001_initial` 的 `upgrade`）；`0001_initial.py` 的 `upgrade(conn)` 调 `Base.metadata.create_all(conn)`。
- `api/errors.py`：`AppError`（含 `code/message/status_code/fields`）、`ErrorResponse`、`install_error_handlers(app)` 注册 `AppError`、`RequestValidationError`（→ 422 `VALIDATION_ERROR`，`fields` 由 `err.errors()` 的 `loc`/`msg` 生成）、`HTTPException`（→ `UNAUTHORIZED/FORBIDDEN/NOT_FOUND/CONFLICT` 等）与兜底 `Exception`（→ 500 `INTERNAL_ERROR`，记日志、不泄露堆栈）；`deps.py` 的 401/403、登录失败、用户接口错误全部抛 `AppError`。
- `security.py`：`bcrypt.hashpw` / `bcrypt.checkpw`；PyJWT `HS256`，payload `{"sub": str(user_id), "username": ..., "role": ..., "exp": now + 7d}`；`decode_token` 校验签名与过期，失败抛 `ValueError`。
- `api/deps.py`：`OAuth2PasswordBearer` 或 `HTTPBearer` 解析 Bearer token → 查库确认用户存在且 `is_active`；`require_admin` 依赖 `get_current_user` 且 `role == "admin"`，否则 403。
- `app.py`：`create_app(settings: Settings | None = None) -> FastAPI`；`FastAPI(title="eagle-eye", openapi_url="/api/openapi.json", docs_url="/api/docs", redoc_url=None)`；`setup_logging(settings.log_level)`；包含路由前缀 `/api`；`install_error_handlers(app)`；CORS 允许 `http://localhost:5173`；`init_db(settings)`；`GET /api/health` → `{"status": "ok"}`；若 `settings.frontend_dist` 存在则挂载 `/assets` 静态目录，并在所有 `/api` 路由之后注册 **SPA catch-all**（`GET /{full_path:path}`：路径以 `api/` 开头 → 抛 `AppError("NOT_FOUND", ..., 404)`；否则存在 `index.html` 时返回 `FileResponse(index.html)`，不存在则返回 404 错误信封）——保证刷新 `/limit`、`/stock/:symbol` 不 404，见设计 5.11.9。
- 用户接口：`POST /api/users` 校验用户名唯一（409），密码 ≥ 6 位（422），成功返回 201 + `{id, username, role, is_active}`；`PATCH /api/users/{id}` 可改 `is_active`、`password`；列表不返回 `password_hash`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_auth_api.py tests/test_db_errors.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: config, sqlite models, auth and user management"
```

---

### Task 2: 标的格式、板块判断与交易日历

**Files:**
- Create: `backend/eagle_eye/core/__init__.py`, `backend/eagle_eye/core/symbols.py`, `backend/eagle_eye/core/calendar.py`, `backend/eagle_eye/core/timeutil.py`, `backend/tests/test_symbols.py`, `backend/tests/test_calendar.py`, `backend/tests/test_timeutil.py`

**Interfaces:**
- Consumes: 无
- Produces:
  - `symbols.normalize_symbol(raw: str) -> str`（`"600000"`→`"600000.SH"`，`"sh.600000"`→`"600000.SH"`，`"000001.SZ"` 原样，非法抛 `ValueError`）
  - `symbols.to_baostock(symbol: str) -> str`（`"sh.600000"`）；`symbols.to_eastmoney_secid(symbol: str) -> str`（`"1.600000"` / `"0.000001"` / `"0.830799"`）；`symbols.to_tencent(symbol: str) -> str`（`"sh600000"`）
  - `symbols.exchange_of(symbol: str) -> str`（`"SH"|"SZ"|"BJ"`）
  - `symbols.board_of(symbol: str) -> str`（`"主板"|"创业板"|"科创板"|"北交所"`）
  - `calendar.TradingCalendar(dates: list[date])`：`is_trading_day(d) -> bool`、`prev_trading_day(d) -> date`（严格早于 d）、`next_trading_day(d) -> date`（严格晚于 d）、`shift(d, n: int) -> date`、`between(start, end) -> list[date]`、`count_trading_days(start, end) -> int`（含两端）
  - `timeutil.now_cn() -> datetime`（`Asia/Shanghai` 带时区）、`timeutil.today_cn() -> date`
  - `timeutil.market_phase(dt: datetime, calendar: TradingCalendar) -> str`：`non_trading_day` / `pre_open`（<09:15）/ `call_auction`（09:15–09:25）/ `pre_continuous`（09:25–09:30）/ `morning`（09:30–11:30）/ `lunch_break`（11:30–13:00）/ `afternoon`（13:00–15:00）/ `closed`（≥15:00）
  - `timeutil.is_poll_window(dt: datetime, calendar: TradingCalendar) -> bool`：交易日且 09:25–11:35 或 12:55–15:05

- [ ] **Step 1: 写失败测试 `test_symbols.py`**

```python
import pytest
from eagle_eye.core.symbols import normalize_symbol, to_baostock, to_eastmoney_secid, board_of, exchange_of

@pytest.mark.parametrize("raw,expected", [
    ("600000", "600000.SH"), ("sh.600000", "600000.SH"), ("600000.SH", "600000.SH"),
    ("000001", "000001.SZ"), ("sz.000001", "000001.SZ"), ("300750", "300750.SZ"),
    ("688981", "688981.SH"), ("830799", "830799.BJ"), ("920001", "920001.BJ"),
])
def test_normalize_symbol(raw, expected):
    assert normalize_symbol(raw) == expected

@pytest.mark.parametrize("raw", ["", "abc", "12345", "600000.XX"])
def test_normalize_symbol_invalid(raw):
    with pytest.raises(ValueError):
        normalize_symbol(raw)

def test_converters():
    assert to_baostock("600000.SH") == "sh.600000"
    assert to_baostock("000001.SZ") == "sz.000001"
    assert to_eastmoney_secid("600000.SH") == "1.600000"
    assert to_eastmoney_secid("000001.SZ") == "0.000001"
    assert exchange_of("830799.BJ") == "BJ"

@pytest.mark.parametrize("symbol,board", [
    ("600000.SH", "主板"), ("000001.SZ", "主板"), ("300750.SZ", "创业板"),
    ("301001.SZ", "创业板"), ("688981.SH", "科创板"), ("689009.SH", "科创板"),
    ("830799.BJ", "北交所"), ("920001.BJ", "北交所"),
])
def test_board_of(symbol, board):
    assert board_of(symbol) == board
```

`test_calendar.py`：用 2026-12-21~25（周一~周五）与 12-26/27 周末构造日历，断言 `is_trading_day`、`prev_trading_day(date(2026,12,28)) == date(2026,12,25)`、`next_trading_day(date(2026,12,25)) == date(2026,12,28)`、`shift(date(2026,12,25), 1) == date(2026,12,28)`、`between(date(2026,12,24), date(2026,12,28))` 返回 3 个交易日、`count_trading_days` 正确。

`test_timeutil.py`：

```python
from datetime import datetime
from eagle_eye.core.timeutil import market_phase, is_poll_window

def dt(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=TZ)

def test_market_phase_boundaries():
    assert market_phase(dt(2026,12,25,9,0), CAL) == "pre_open"
    assert market_phase(dt(2026,12,25,9,20), CAL) == "call_auction"
    assert market_phase(dt(2026,12,25,9,27), CAL) == "pre_continuous"
    assert market_phase(dt(2026,12,25,10,0), CAL) == "morning"
    assert market_phase(dt(2026,12,25,12,0), CAL) == "lunch_break"
    assert market_phase(dt(2026,12,25,14,0), CAL) == "afternoon"
    assert market_phase(dt(2026,12,25,15,0), CAL) == "closed"
    assert market_phase(dt(2026,12,26,10,0), CAL) == "non_trading_day"

def test_poll_window():
    assert is_poll_window(dt(2026,12,25,9,25), CAL) is True
    assert is_poll_window(dt(2026,12,25,9,24), CAL) is False
    assert is_poll_window(dt(2026,12,25,11,35), CAL) is True
    assert is_poll_window(dt(2026,12,25,11,36), CAL) is False
    assert is_poll_window(dt(2026,12,25,12,55), CAL) is True
    assert is_poll_window(dt(2026,12,25,15,5), CAL) is True
    assert is_poll_window(dt(2026,12,25,15,6), CAL) is False
    assert is_poll_window(dt(2026,12,26,10,0), CAL) is False
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_symbols.py tests/test_calendar.py tests/test_timeutil.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `symbols.py`、`calendar.py` 与 `timeutil.py`**

要点：`normalize_symbol` 支持 6 位数字（按首位 6→SH、0/3→SZ、4/8/9→BJ）与带前缀/后缀形式；`board_of` 用代码段判断（300/301/302 创业板；688/689 科创板；43/83/87/88/92 开头或 `.BJ` 北交所；其余主板）；`TradingCalendar` 内部用 `sorted(set(dates))` 与 `bisect`；`prev/next` 越界抛 `ValueError`。`timeutil` 用 `ZoneInfo("Asia/Shanghai")`；`now_cn()` 返回带时区当前时间，`today_cn()` 取其日期；`market_phase`/`is_poll_window` 接受带时区时间（naive 时间按 `Asia/Shanghai` 解释）并先判断是否交易日；边界按左闭右开（如 09:15 属于 `call_auction`，15:00 属于 `closed`；`is_poll_window` 两端闭区间）。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_symbols.py tests/test_calendar.py tests/test_timeutil.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: symbol normalization, board classification and trading calendar"
```

---

### Task 3: 涨跌停价、状态与连板规则（纯函数）

**Files:**
- Create: `backend/eagle_eye/core/limit_rules.py`, `backend/tests/test_limit_rules.py`

**Interfaces:**
- Consumes: `core.symbols.board_of`
- Produces:
  - `limit_pct(symbol: str, is_st: bool, list_days: int) -> float | None`（`None` = 无涨跌幅限制期）
  - `limit_prices(pre_close: float, pct: float) -> tuple[float, float]`（返回 `(limit_up_price, limit_down_price)`）
  - `classify_bar(high: float, close: float, pre_close: float, pct: float | None) -> str | None`（`"涨停"|"跌停"|"炸板"|None`；`pct is None` 返回 `None`）
  - `classify_quote(last: float, high: float, pre_close: float, pct: float | None) -> str | None`
  - `next_consecutive_boards(prev: int, status: str | None) -> int`

- [ ] **Step 1: 写失败测试 `test_limit_rules.py`**

```python
from eagle_eye.core.limit_rules import limit_pct, limit_prices, classify_bar, classify_quote, next_consecutive_boards

def test_limit_pct_by_board_and_st():
    assert limit_pct("600000.SH", False, 100) == 0.10
    assert limit_pct("600000.SH", True, 100) == 0.05
    assert limit_pct("300750.SZ", False, 100) == 0.20
    assert limit_pct("300750.SZ", True, 100) == 0.20   # 创业板 ST 仍 20%
    assert limit_pct("688981.SH", False, 100) == 0.20
    assert limit_pct("830799.BJ", False, 100) == 0.30

def test_new_stock_no_limit_period():
    assert limit_pct("600000.SH", False, 5) is None
    assert limit_pct("600000.SH", False, 6) == 0.10
    assert limit_pct("300750.SZ", False, 5) is None
    assert limit_pct("830799.BJ", False, 1) is None
    assert limit_pct("830799.BJ", False, 2) == 0.30

def test_limit_prices_rounding_half_up():
    assert limit_prices(10.05, 0.10) == (11.06, 9.05)   # 11.055 -> 11.06
    assert limit_prices(7.77, 0.10) == (8.55, 6.99)     # 8.547 -> 8.55, 6.993 -> 6.99

def test_classify_bar_boundaries():
    up, down = limit_prices(10.00, 0.10)  # 11.00, 9.00
    assert classify_bar(11.00, 11.00, 10.00, 0.10) == "涨停"
    assert classify_bar(10.50, 11.00, 10.00, 0.10) == "涨停"
    assert classify_bar(9.00, 9.00, 10.00, 0.10) == "跌停"
    assert classify_bar(11.00, 10.80, 10.00, 0.10) == "炸板"
    assert classify_bar(10.50, 10.20, 10.00, 0.10) is None
    assert classify_bar(15.00, 15.00, 10.00, None) is None  # 无限制期

def test_classify_quote():
    assert classify_quote(11.00, 11.00, 10.00, 0.10) == "涨停"
    assert classify_quote(10.80, 11.00, 10.00, 0.10) == "炸板"
    assert classify_quote(9.00, 9.50, 10.00, 0.10) == "跌停"
    assert classify_quote(10.20, 10.50, 10.00, 0.10) is None

def test_consecutive_boards():
    assert next_consecutive_boards(0, "涨停") == 1
    assert next_consecutive_boards(2, "涨停") == 3
    assert next_consecutive_boards(3, "炸板") == 0
    assert next_consecutive_boards(3, None) == 0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_limit_rules.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `limit_rules.py`**

要点：用 `decimal.Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` 做涨跌停价四舍五入并转回 `float`；比较用 `0.005` 容差；`classify_bar` 先判涨停/跌停再判炸板；`next_consecutive_boards` 非 `"涨停"` 一律归 0。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_limit_rules.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: A-share limit price and consecutive-board rules"
```

---

### Task 4: 数据源适配器（BaoStock / AkShare / 东财快照）

**Files:**
- Create: `backend/eagle_eye/core/data/__init__.py`, `backend/eagle_eye/core/data/sources/__init__.py`, `backend/eagle_eye/core/data/sources/base.py`, `backend/eagle_eye/core/data/sources/baostock_source.py`, `backend/eagle_eye/core/data/sources/akshare_source.py`, `backend/eagle_eye/core/data/sources/eastmoney_fast.py`, `backend/eagle_eye/core/data/sources/fallback.py`, `backend/eagle_eye/core/data/sources/tencent_realtime.py`, `backend/tests/test_sources.py`

**Interfaces:**
- Consumes: `core.symbols`、`core.calendar`
- Produces（归一化后的 DataFrame 列名固定，后续任务依赖）：
  - `DailySource`（`baostock_source.BaoStockDailySource`）：
    - `fetch_stock_basic() -> pd.DataFrame`：列 `symbol, name, board, list_date`（`list_date` 为 `date`）
    - `fetch_daily(symbol: str, start: date, end: date) -> pd.DataFrame`：列 `symbol, trade_date, open, high, low, close, pre_close, volume, amount, adj_factor, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq, is_st, trade_status, name`（`volume` 单位股、`amount` 单位元；`adj_factor` 由不复权与后复权收盘之比得到；`volume_ratio`、`total_mv`、`circ_mv` 可空）
  - `SnapshotSource`（`akshare_source.AkShareSnapshotSource`、`eastmoney_fast.EastmoneyFastSnapshot`）：
    - `fetch_spot() -> pd.DataFrame`：列 `symbol, name, close, pct_chg, open, high, low, pre_close, volume, amount, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq, is_st`
    - `fetch_zt_pool(trade_date: date) -> pd.DataFrame`：列 `symbol, seal_amount, first_seal_time, last_seal_time, open_times, zt_stat, consecutive_boards, industry`（失败/无数据返回空 DataFrame，列齐全）
    - `fetch_dt_pool(trade_date: date) -> pd.DataFrame`（列 `symbol, seal_amount, last_seal_time`）
    - `fetch_zb_pool(trade_date: date) -> pd.DataFrame`（列 `symbol, open_times`）
    - `fetch_index_daily(symbol: str, start: date, end: date) -> pd.DataFrame`（列 `trade_date, open, high, low, close, volume, amount`）
  - `akshare_source.fetch_trade_calendar() -> list[date]`、`fetch_industry_map() -> pd.DataFrame`（`symbol, industry`）、`fetch_concept_map() -> pd.DataFrame`（`symbol, concept`）、`fetch_share_capital(symbol: str) -> pd.DataFrame`（`symbol, change_date, total_shares, float_shares`）
  - `base.retry(times=3, backoff=0.5)` 装饰器；`base.normalize_columns(df, mapping)`
  - 归一化纯函数（可单测）：`normalize_spot_df(raw: pd.DataFrame) -> pd.DataFrame`、`normalize_zt_pool(raw: pd.DataFrame) -> pd.DataFrame`、`normalize_baostock_daily(raw: pd.DataFrame, hfq: pd.DataFrame, symbol: str) -> pd.DataFrame`
  - `fallback.FallbackSnapshotSource(primary: SnapshotSource, fallback: SnapshotSource)`：实现 `SnapshotSource` 全部方法；主源抛异常或返回空/校验失败时切备源；`status() -> dict` 返回 `{"source": "primary"|"fallback"|None, "ok": bool, "last_error": str|None, "last_success_at": str|None}`，并把最新状态写入 `app_settings["data_source_status"]`（设计 5.11.11）
  - `tencent_realtime.TencentRealtimeSource.fetch_quotes(symbols: list[str]) -> pd.DataFrame`：列 `symbol, name, open, prev_close, last, high, low`；批量请求 `qt.gtimg.cn`（每批 ≤ 60 只、节流），解析纯函数 `parse_tencent_quotes(text: str) -> pd.DataFrame` 可单测

- [ ] **Step 1: 写失败测试 `test_sources.py`（只测归一化与降级，不打网络）**

```python
from eagle_eye.core.data.sources.akshare_source import normalize_spot_df, normalize_zt_pool
from eagle_eye.core.data.sources.baostock_source import normalize_baostock_daily

def test_normalize_spot_columns_and_units():
    raw = ...  # 东财快照原始中文列名样例：代码/名称/最新价/涨跌幅/今开/最高/最低/昨收/成交量/成交额/换手率/量比/总市值/流通市值/市盈率-动态/市净率
    df = normalize_spot_df(raw)
    assert list(df.columns) == ["symbol","name","close","pct_chg","open","high","low","pre_close","volume","amount","turnover_rate","volume_ratio","total_mv","circ_mv","pe_ttm","pb_mrq","is_st"]
    row = df.iloc[0]
    assert row["symbol"] == "600000.SH"
    assert row["is_st"] == ("ST" in row["name"] or "退" in row["name"])
    assert row["volume"] == pytest.approx(raw.loc[0, "成交量"] * 100)   # 东财成交量单位为手

def test_normalize_zt_pool_missing_optional_fields():
    raw = pd.DataFrame({"代码": ["600000"], "名称": ["浦发银行"], "连板数": [2], "封板资金": [None], "首次封板时间": [None], "最后封板时间": [None], "炸板次数": [None], "涨停统计": [None], "所属行业": ["银行"]})
    df = normalize_zt_pool(raw)
    assert df.loc[0, "symbol"] == "600000.SH" and df.loc[0, "consecutive_boards"] == 2
    assert pd.isna(df.loc[0, "seal_amount"])

def test_normalize_baostock_daily_adj_factor():
    raw = pd.DataFrame({"date": ["2026-12-25"], "open": ["10"], "high": ["11"], "low": ["10"], "close": ["11"], "preclose": ["10"], "volume": ["100000"], "amount": ["1100000"], "turn": ["1.5"], "tradestatus": ["1"], "pctChg": ["10"], "peTTM": ["8"], "pbMRQ": ["1"], "isST": ["0"]})
    hfq = pd.DataFrame({"date": ["2026-12-25"], "close": ["22"]})
    df = normalize_baostock_daily(raw, hfq, "600000.SH")
    assert df.loc[0, "adj_factor"] == pytest.approx(2.0)
    assert bool(df.loc[0, "is_st"]) is False                                  # isST="0" → False
    assert df.loc[0, "trade_status"] == "交易"                                 # tradestatus="1" → 交易
```

```python
def test_fallback_snapshot_source_switches_on_error():
    # primary.fetch_spot 抛异常 → 返回 fallback 的结果；status()["source"] == "fallback" 且 last_error 非空
    ...

def test_tencent_quote_normalization():
    # 给一段腾讯 qt.gtimg.cn 原始文本（~ 分隔字段）→ parse_tencent_quotes 得到
    # symbol="600000.SH", name, open, prev_close, last, high, low 的 DataFrame
    ...
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_sources.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `base.py`、`baostock_source.py`、`akshare_source.py`、`eastmoney_fast.py`**

要点：
- `base.py`：`retry` 装饰器对异常重试（指数退避），最后一次抛出；`throttle(seconds)` 简单 sleep 节流。
- `BaoStockDailySource`：`bs.login()`/`bs.logout()` 用 contextmanager；`fetch_daily` 调 `bs.query_history_k_data_plus(code, "date,open,high,low,close,preclose,volume,amount,turn,tradestatus,pctChg,peTTM,pbMRQ,isST", start_date=..., end_date=..., frequency="d", adjustflag="3")` 与 `adjustflag="1"`（后复权）；`fetch_stock_basic` 用 `bs.query_all_stock` 或 `query_stock_basic`（拿 code、code_name、ipoDate；`board` 用 `board_of`）。
- `akshare_source`：`fetch_spot` 调 `ak.stock_zh_a_spot_em()`；`fetch_zt_pool` 调 `ak.stock_zt_pool_em(date=YYYYMMDD)`、`fetch_dt_pool` 调 `ak.stock_zt_pool_dtgc_em`、`fetch_zb_pool` 调 `ak.stock_zt_pool_zbgc_em`；`fetch_trade_calendar` 调 `ak.tool_trade_date_hist_sina()`；`fetch_index_daily` 调 `ak.index_zh_a_hist`；`fetch_industry_map` 用 `ak.stock_board_industry_name_em` + 成分股接口；`fetch_concept_map` 用 `ak.stock_board_concept_name_em` + `ak.stock_board_concept_cons_em`（逐板块循环，节流）；`fetch_share_capital` 用 `ak.stock_share_change_cninfo`（实现时核对函数名与字段，失败返回空 DataFrame）。所有函数统一 `try/except` 包装成空 DataFrame 或抛错由调用方重试。
- `eastmoney_fast.EastmoneyFastSnapshot`：用 `httpx.Client(timeout=10)` 直接请求东财 `push2.eastmoney.com/api/qt/clist/get`（`pn=1&pz=6000&po=1&np=1&fltt=2&invt=2&fid=f3&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23,m:0+t:81+s:2048&fields=f2,f3,f4,f5,f6,f8,f9,f10,f12,f14,f15,f16,f17,f18,f20,f21,f23,f115`），归一化成与 `normalize_spot_df` 相同的列；`fetch_spot()` 签名与 AkShare 版一致，便于替换与降级。
- 网络集成测试（`@pytest.mark.integration`）：每个真实源调一次断言非空，默认不跑。
- `fallback.py`：主源成功则记录 `source="primary"`；抛异常/空数据时 `logger.warning` 后调备源并记录 `source="fallback"`、`last_error`；每次成功后更新 `last_success_at`（`timeutil.now_cn()` ISO 字符串）并 upsert `app_settings["data_source_status"]`；两个源都失败则抛出最后一次异常。`tencent_realtime.py`：`parse_tencent_quotes` 按 `~` 切分字段（`v_sh600000="1~浦发银行~600000~最新价~昨收~今开~成交量~...~最高~最低~..."`，索引以实现时实测为准，写进纯函数注释），非交易/无效字符串跳过。

- [ ] **Step 4: 运行单元测试确认通过**

Run: `cd backend && uv run pytest tests/test_sources.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: data source adapters with normalized schemas"
```

---

### Task 5: Parquet 存储与 DuckDB 查询层

**Files:**
- Create: `backend/eagle_eye/core/data/store.py`, `backend/eagle_eye/schemas.py`（追加 `LimitQuery`）, `backend/tests/test_store.py`

**Interfaces:**
- Consumes: `core.symbols`、`core.calendar`
- Produces:
  - `schemas.LimitQuery(BaseModel)`：`trade_date: date | None = None`、`kind: Literal["up","down","consecutive","broken"] | None = None`、`board: str | None`、`industry: str | None`、`concept: str | None`、`is_st: bool | None`、`min_boards: int | None`、`min_mv/max_mv: float | None`、`min_amount/max_amount: float | None`、`min_turnover/max_turnover: float | None`、`min_volume_ratio/max_volume_ratio: float | None`、`min_price/max_price: float | None`、`min_list_days: int | None`、`keyword: str | None`、`sort_by: str = "consecutive_boards"`、`order: Literal["asc","desc"] = "desc"`、`page: int = 1`、`page_size: int = 50`
  - `store.MarketStore(data_dir: Path)` 方法：
    - `write_daily(df: pd.DataFrame) -> None`（按 `trade_date` 年份写 `market/daily/{YYYY}.parquet`，与已有数据按 `(symbol, trade_date)` 去重保留新值）
    - `read_daily(start: date | None = None, end: date | None = None, symbols: list[str] | None = None) -> pd.DataFrame`
    - `write_limit_daily(df: pd.DataFrame) -> None`、`read_limit_daily(trade_date: date | None = None) -> pd.DataFrame`
    - `write_stock_meta(df)`、`read_stock_meta() -> pd.DataFrame`
    - `write_stock_concepts(df)`、`read_stock_concepts() -> pd.DataFrame`
    - `write_share_capital(df)`、`read_share_capital() -> pd.DataFrame`
    - `write_calendar(dates: list[date])`、`read_calendar() -> TradingCalendar`
    - `write_index(symbol: str, df: pd.DataFrame)`、`read_index(symbol, start, end) -> pd.DataFrame`
    - `latest_daily_date() -> date | None`
    - `list_limit_dates() -> list[str]`
    - `last_boards_before(trade_date: date) -> dict[str, int]`（读上一交易日 `limit_daily` 的 `symbol → consecutive_boards`）
    - `query_limit_stocks(q: LimitQuery) -> tuple[list[dict], int]`
    - `query_limit_summary(trade_date: date) -> dict`（`limit_up_count, limit_down_count, broken_count, consecutive_count, max_boards, ladder: list[{boards, stocks: [{symbol, name, industry}]}]`）
    - `query_kline(symbol: str, start: date | None, end: date | None, adjust: Literal["qfq","hfq","none"] = "qfq") -> list[dict]`
  - 空库行为：所有查询在无数据时返回空列表/零值/`None`，不抛异常。

- [ ] **Step 1: 写失败测试 `test_store.py`**

```python
def make_limit_rows():
    return pd.DataFrame([
        dict(symbol="600001.SH", trade_date=date(2026,12,25), name="甲", board="主板", is_st=False, list_days=100, close=11.0, pct_chg=10.0, open=10.2, high=11.0, low=10.1, pre_close=10.0, amplitude=9.0, volume=1e6, amount=1e7, turnover_rate=5.0, volume_ratio=2.0, total_mv=1e10, circ_mv=8e9, pe_ttm=20.0, pb_mrq=2.0, industry="电子", limit_status="涨停", consecutive_boards=3, limit_up_price=11.0, limit_down_price=9.0, zt_count_10d=3, seal_amount=1e8, first_seal_time="09:35:00", last_seal_time="09:35:00", open_times=0, zt_stat="5/3"),
        dict(symbol="300001.SZ", trade_date=date(2026,12,25), name="乙", board="创业板", is_st=False, list_days=50, close=12.0, pct_chg=20.0, open=10.5, high=12.0, low=10.4, pre_close=10.0, amplitude=16.0, volume=2e6, amount=2e7, turnover_rate=8.0, volume_ratio=3.0, total_mv=5e9, circ_mv=5e9, pe_ttm=None, pb_mrq=None, industry="计算机", limit_status="涨停", consecutive_boards=2, limit_up_price=12.0, limit_down_price=8.0, zt_count_10d=2, seal_amount=5e7, first_seal_time=None, last_seal_time=None, open_times=1, zt_stat=None),
        dict(symbol="600002.SH", trade_date=date(2026,12,25), name="丙", board="主板", is_st=False, list_days=200, close=9.0, pct_chg=-10.0, open=10.0, high=10.1, low=9.0, pre_close=10.0, amplitude=11.0, volume=1e6, amount=9e6, turnover_rate=3.0, volume_ratio=1.0, total_mv=3e9, circ_mv=3e9, pe_ttm=None, pb_mrq=None, industry="电子", limit_status="跌停", consecutive_boards=0, limit_up_price=11.0, limit_down_price=9.0, zt_count_10d=0, seal_amount=None, first_seal_time=None, last_seal_time=None, open_times=None, zt_stat=None),
    ])

def test_empty_store_queries_do_not_raise(tmp_path):
    s = MarketStore(tmp_path / "data")
    rows, total = s.query_limit_stocks(LimitQuery())
    assert rows == [] and total == 0
    assert s.latest_daily_date() is None
    assert s.list_limit_dates() == []
    assert s.query_limit_summary(date(2026,12,25))["limit_up_count"] == 0

def test_write_and_query_filters_sort_pagination(tmp_path):
    s = MarketStore(tmp_path / "data")
    s.write_limit_daily(make_limit_rows())
    s.write_stock_concepts(pd.DataFrame({"symbol": ["600001.SH"], "concept": ["芯片"]}))
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026,12,25), kind="up"))
    assert total == 2 and [r["symbol"] for r in rows] == ["600001.SH", "300001.SZ"]
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026,12,25), kind="consecutive", min_boards=3))
    assert [r["symbol"] for r in rows] == ["600001.SH"]
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026,12,25), concept="芯片"))
    assert [r["symbol"] for r in rows] == ["600001.SH"]
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026,12,25), sort_by="amount", order="asc", page=1, page_size=1))
    assert total == 3 and rows[0]["symbol"] == "600002.SH"
    rows, total = s.query_limit_stocks(LimitQuery(trade_date=date(2026,12,25), keyword="乙"))
    assert [r["symbol"] for r in rows] == ["300001.SZ"]

def test_summary_ladder(tmp_path):
    s = MarketStore(tmp_path / "data")
    s.write_limit_daily(make_limit_rows())
    summary = s.query_limit_summary(date(2026,12,25))
    assert summary["limit_up_count"] == 2 and summary["limit_down_count"] == 1
    assert summary["max_boards"] == 3
    assert [x["boards"] for x in summary["ladder"]] == [3, 2]

def test_kline_adjust(tmp_path):
    s = MarketStore(tmp_path / "data")
    daily = pd.DataFrame({"symbol": ["600001.SH"]*2, "trade_date": [date(2026,12,24), date(2026,12,25)], "open": [10.0, 11.0], "high": [10.0, 11.0], "low": [10.0, 11.0], "close": [10.0, 11.0], "pre_close": [9.5, 10.0], "volume": [1e5, 1e5], "amount": [1e6, 1e6], "adj_factor": [1.0, 2.0]})
    s.write_daily(daily)
    qfq = s.query_kline("600001.SH", adjust="qfq")
    assert qfq[0]["close"] == pytest.approx(5.0) and qfq[1]["close"] == pytest.approx(11.0)
    none = s.query_kline("600001.SH", adjust="none")
    assert none[0]["close"] == pytest.approx(10.0)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_store.py -q`
Expected: FAIL（`MarketStore` 不存在）

- [ ] **Step 3: 实现 `store.py` 与 `LimitQuery`**

要点：写 Parquet 用临时文件 + `os.replace` 原子替换；DuckDB 用内存连接 + `read_parquet('{path}/*.parquet', union_by_name=true)`（目录不存在或为空时直接走空结果分支）；`query_limit_stocks` 用参数化 SQL，`sort_by` 走白名单映射（`consecutive_boards, close, pct_chg, amount, turnover_rate, volume_ratio, total_mv, circ_mv, list_days, first_seal_time`），`keyword` 用 `symbol LIKE ? OR name LIKE ?`；`kind=up`→`limit_status='涨停'`、`down`→`'跌停'`、`broken`→`'炸板'`、`consecutive`→`limit_status='涨停' AND consecutive_boards >= 2`；概念过滤用 `EXISTS (SELECT 1 FROM read_parquet(concepts) c WHERE c.symbol = l.symbol AND c.concept = ?)`；`query_kline` 计算 `qfq = close × adj_factor / latest_adj_factor`、`hfq = close × adj_factor`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_store.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: parquet market store and duckdb query layer"
```

---

### Task 6: 涨跌停/连板派生计算（日线 → limit_daily）

**Files:**
- Create: `backend/eagle_eye/core/data/derived.py`, `backend/tests/test_derived.py`

**Interfaces:**
- Consumes: `core.symbols.board_of`、`core.limit_rules.*`、`core.calendar.TradingCalendar`
- Produces:
  - `derived.compute_limit_daily(daily: pd.DataFrame, meta: pd.DataFrame, calendar: TradingCalendar, initial_boards: dict[str, int] | None = None) -> pd.DataFrame`
    - 输入 `daily` 列：`symbol, trade_date(date), open, high, low, close, pre_close, volume, amount, adj_factor, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq, is_st(bool), trade_status, name`
    - 输入 `meta` 列：`symbol, name, board, list_date, industry`
    - 输出 `limit_daily` 列（顺序固定）：`symbol, trade_date, name, board, is_st, list_days, close, pct_chg, open, high, low, pre_close, amplitude, volume, amount, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq, industry, limit_status, consecutive_boards, limit_up_price, limit_down_price, zt_count_10d, seal_amount, first_seal_time, last_seal_time, open_times, zt_stat`（enrich 列先置 `None`）
    - 只输出 `limit_status ∈ {"涨停","跌停","炸板"}` 的行；`无限制` 不入表
    - `initial_boards`：`daily` 首个交易日的前一交易日各股连板数（用于增量续接）

- [ ] **Step 1: 写失败测试 `test_derived.py`**

```python
CAL = TradingCalendar([date(2026,12,d) for d in (21,22,23,24,25,28,29,30)])

def test_consecutive_boards_and_break():
    # 600001.SH 主板：12-21 首板、12-22 二连板、12-23 炸板、12-24 断板(未涨停)、12-25 首板
    df = daily_rows([
        ("600001.SH", date(2026,12,21), 10.0, 11.0, 11.0, 10.0),   # close=limit_up(11.0)
        ("600001.SH", date(2026,12,22), 11.0, 12.1, 12.1, 11.0),
        ("600001.SH", date(2026,12,23), 12.1, 13.31, 12.8, 12.1),  # 炸板
        ("600001.SH", date(2026,12,24), 12.8, 12.9, 12.7, 12.8),   # 普通
        ("600001.SH", date(2026,12,25), 12.7, 13.97, 13.97, 12.7),
    ])
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020,1,1))]), CAL)
    by_date = {r.trade_date: r for r in out.itertuples()}
    assert by_date[date(2026,12,21)].consecutive_boards == 1
    assert by_date[date(2026,12,22)].consecutive_boards == 2
    assert by_date[date(2026,12,23)].limit_status == "炸板"
    assert date(2026,12,24) not in by_date
    assert by_date[date(2026,12,25)].consecutive_boards == 1

def test_suspension_breaks_streak():
    # 12-22 涨停后 12-23 停牌（无行），12-24 再涨停 → 连板从 1 重新开始
    df = daily_rows([
        ("600001.SH", date(2026,12,22), 10.0, 11.0, 11.0, 10.0),
        ("600001.SH", date(2026,12,24), 11.0, 12.1, 12.1, 11.0),
    ])
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020,1,1))]), CAL)
    assert list(out.consecutive_boards) == [1, 1]

def test_initial_boards_continues_streak():
    df = daily_rows([("600001.SH", date(2026,12,25), 10.0, 11.0, 11.0, 10.0)])
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020,1,1))]), CAL, initial_boards={"600001.SH": 4})
    assert out.iloc[0].consecutive_boards == 5

def test_board_rules_st_and_new_stock():
    # 创业板 20%、主板 ST 5%、新股前 5 日无限制不入表、北交所 30%
    df = daily_rows([
        ("300001.SZ", date(2026,12,25), 10.0, 12.0, 12.0, 10.0),   # 创业板 涨停
        ("600002.SH", date(2026,12,25), 10.0, 10.5, 10.5, 10.0),   # ST 涨停 5%
        ("600003.SH", date(2026,12,25), 10.0, 20.0, 20.0, 10.0),   # 新股第 3 天 无限制
        ("830799.BJ", date(2026,12,25), 10.0, 13.0, 13.0, 10.0),   # 北交所 30%
    ])
    meta = meta_rows([
        ("300001.SZ", "创业板", date(2020,1,1)),
        ("600002.SH", "主板", date(2020,1,1)),   # is_st=True 由 daily 提供
        ("600003.SH", "主板", date(2026,12,23)), # list_days = 3
        ("830799.BJ", "北交所", date(2020,1,1)),
    ])
    out = compute_limit_daily(df, meta, CAL)
    got = {r.symbol: r for r in out.itertuples()}
    assert set(got) == {"300001.SZ", "600002.SH", "830799.BJ"}
    assert got["600002.SH"].limit_status == "涨停" and got["600002.SH"].limit_up_price == 10.5
    assert got["300001.SZ"].limit_up_price == 12.0

def test_zt_count_10d_and_amplitude():
    df = daily_rows([
        ("600001.SH", date(2026,12,22), 10.0, 11.0, 11.0, 10.0),
        ("600001.SH", date(2026,12,25), 10.0, 11.0, 11.0, 10.0),
    ])
    out = compute_limit_daily(df, meta_rows([("600001.SH", "主板", date(2020,1,1))]), CAL)
    assert list(out.zt_count_10d) == [1, 2]
    assert out.iloc[0].amplitude == pytest.approx((11.0 - 10.0) / 10.0 * 100)
```

（测试辅助函数 `daily_rows` / `meta_rows` 在测试文件内定义；`is_st` 默认 False，`600002.SH` 行传 `is_st=True`。）

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_derived.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `derived.py`**

要点：按 `symbol` 分组、`trade_date` 升序；`list_days = calendar.count_trading_days(list_date, trade_date)`（`list_date` 缺失用 `9999`）；每行先算 `pct = limit_pct(symbol, is_st, list_days)` → `status`；连板：若本行 `trade_date != calendar.next_trading_day(上一行 trade_date)` 则 `prev=0`，首行用 `initial_boards`（仅当首行是 `initial_boards` 所对应交易日的下一交易日，即 `first_date == calendar.next_trading_day(calendar.prev_trading_day(first_date))` 恒真，直接对首行生效；停牌导致首行不是紧接上一交易日的情况由 `initial_boards` 的提供方保证只传相邻日）；`zt_count_10d` 统计 `[calendar.shift(trade_date, -9), trade_date]` 内该股 `涨停` 次数；`pct_chg = (close/pre_close - 1) * 100`；`amplitude = (high - low) / pre_close * 100`；过滤后合并 `meta` 的 `industry/board/name` 输出。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_derived.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: derive limit-up/down and consecutive-board table from daily bars"
```

---

### Task 7: 历史回补管线与 CLI

**Files:**
- Create: `backend/eagle_eye/core/data/backfill.py`, `backend/eagle_eye/cli.py`, `backend/tests/test_backfill.py`
- Modify: `backend/pyproject.toml`（`[project.scripts] eagle-eye = "eagle_eye.cli:main"`）

**Interfaces:**
- Consumes: `MarketStore`、`BaoStockDailySource`、`AkShareSnapshotSource`、`compute_limit_daily`
- Produces:
  - `backfill.backfill(store: MarketStore, daily_source, snapshot_source, calendar_source, start: date, end: date, symbols: list[str] | None = None, batch_size: int = 50, progress: Callable[[str, dict], None] | None = None) -> dict`
    - 返回 `{"symbols": int, "rows": int, "failed": list[str]}`
    - 步骤：`fetch_stock_basic` → 写 `stock_meta`（合并行业映射）→ 交易日历（`calendar_source.fetch_calendar()`）→ 逐股 `fetch_daily` → 每 `batch_size` 只 `write_daily` 一次 → 失败的股票记入 `failed` 并继续 → 写概念/股本/指数（失败降级为空，不阻塞）→ 读取全部 daily 计算 `limit_daily` 并写入 → 写 `data_update_logs`（`run_type="backfill"`）→ 写 `job_progress`
  - `cli.main(argv: list[str] | None = None) -> int`，子命令：`init-db`、`create-admin`、`serve`（uvicorn）、`scheduler`、`backfill --start YYYY-MM-DD [--end] [--symbols a,b]`、`update-daily`、`poll-realtime [--once]`、`catch-up`、`dump-openapi --out <path>`（把 `create_app(get_settings()).openapi()` 写成 JSON，无需启动服务）

- [ ] **Step 1: 写失败测试 `test_backfill.py`**

```python
class FakeDailySource:
    def fetch_stock_basic(self): return pd.DataFrame([{"symbol":"600001.SH","name":"甲","board":"主板","list_date":date(2020,1,1)},{"symbol":"600002.SH","name":"乙","board":"主板","list_date":date(2020,1,1)}])
    def fetch_daily(self, symbol, start, end):
        if symbol == "600002.SH": raise RuntimeError("boom")
        return pd.DataFrame([...3 个交易日，其中第 2、3 天涨停...])

class FakeSnapshotSource:
    def fetch_spot(self): return pd.DataFrame(columns=SPOT_COLUMNS)
    def fetch_zt_pool(self, d): return pd.DataFrame()
    ...

def test_backfill_writes_store_and_continues_on_failure(tmp_path):
    store = MarketStore(tmp_path / "data")
    res = backfill(store, FakeDailySource(), FakeSnapshotSource(), FakeCalendarSource(), date(2026,12,21), date(2026,12,25))
    assert res["failed"] == ["600002.SH"]
    assert len(store.read_daily()) == 3
    ld = store.read_limit_daily()
    assert set(ld["symbol"]) == {"600001.SH"} and list(ld["consecutive_boards"]) == [1, 2]
    assert store.read_stock_meta().shape[0] == 2
    logs = ...  # 查询 data_update_logs 有 backfill 成功记录

def test_backfill_is_idempotent(tmp_path):
    # 连续跑两次，daily/limit_daily 行数不变（按 (symbol, trade_date) 去重）

def test_cli_dump_openapi(tmp_path):
    out = tmp_path / "openapi.json"
    assert cli.main(["dump-openapi", "--out", str(out)]) == 0
    spec = json.loads(out.read_text(encoding="utf-8"))
    assert "/api/health" in spec["paths"] and "/api/auth/login" in spec["paths"]
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_backfill.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `backfill.py` 与 `cli.py`**

要点：`backfill` 通过参数注入源对象（`daily_source`、`snapshot_source`、`calendar_source`），便于测试；`job_progress` 每次更新 `{"done": i, "total": n, "failed": [...]}`；`data_update_logs` 写 `run_date=end`、`run_type="backfill"`、`status="ok"|"partial"`；`cli.py` 用 `argparse`，`serve` 调 `uvicorn.run("eagle_eye.app:app", ...)`，`app = create_app()` 模块级变量供 uvicorn 使用；`dump-openapi` 调 `create_app(get_settings()).openapi()` 写 JSON（`create_app` 需容忍空数据目录，不写 Parquet）。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_backfill.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: historical backfill pipeline and CLI entrypoints"
```

---

### Task 8: 每日增量更新（15:10）

**Files:**
- Create: `backend/eagle_eye/core/data/updater.py`, `backend/tests/test_updater.py`

**Interfaces:**
- Consumes: `MarketStore`、`compute_limit_daily`、`TradingCalendar`、快照源
- Produces:
  - `class UpdateError(Exception)`
  - `update_daily(store: MarketStore, snapshot_source, trade_date: date | None = None, now: datetime | None = None, min_rows: int = 3000) -> dict`
    - 返回 `{"trade_date": str, "skipped": bool, "rows": int, "limit_rows": int, "warnings": list[str]}`
    - 非交易日返回 `skipped=True`；快照校验失败抛 `UpdateError` 并写 `data_update_logs(status="failed")`

- [ ] **Step 1: 写失败测试 `test_updater.py`**

```python
def test_normal_day_adj_factor_unchanged_and_limits_written(tmp_path):
    store = seed_store_with_prev_day(tmp_path)   # 上一交易日 600001.SH 收盘 10.0, adj_factor 1.5
    snap = spot_df([("600001.SH", 10.0, 11.0, 11.0, 10.0, "甲")])  # pre_close=10.0, close=11.0 涨停
    res = update_daily(store, FakeSnap(snap), trade_date=date(2026,12,25), now=dt(2026,12,25,15,10))
    row = store.read_daily(start=date(2026,12,25)).iloc[0]
    assert row.adj_factor == pytest.approx(1.5)
    ld = store.read_limit_daily(date(2026,12,25))
    assert ld.iloc[0].limit_status == "涨停" and ld.iloc[0].consecutive_boards == 2  # 前一日 1 板

def test_ex_rights_day_updates_adj_factor(tmp_path):
    # 上一交易日收盘 10.0, adj_factor 1.5；今日快照 pre_close=5.0（10送10），close=5.5 → factor = 1.5 * 10 / 5 = 3.0
    ...
    assert row.adj_factor == pytest.approx(3.0)
    assert ld.iloc[0].limit_up_price == 5.5   # 用交易所昨收 5.0 × 1.1

def test_pool_failure_keeps_core_limit_rows_and_warns(tmp_path):
    # fetch_zt_pool 抛异常 → limit_daily 仍写入，res["warnings"] 非空

def test_validation_failure_raises_and_logs(tmp_path):
    # 快照只有 10 行 → UpdateError；data_update_logs 有 failed 记录

def test_non_trading_day_skips(tmp_path):
    res = update_daily(store, FakeSnap(...), trade_date=date(2026,12,26))
    assert res["skipped"] is True
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_updater.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `updater.py`**

步骤：
1. 解析 `trade_date`（`now` 的 `Asia/Shanghai` 日期）；`calendar.is_trading_day` 为假 → 返回 `skipped`。
2. `snap = snapshot_source.fetch_spot()`；校验：行数 ≥ `min_rows`、`close/pre_close > 0` 非空、`low ≤ open/close ≤ high`（容差 0.01），不通过抛 `UpdateError` 并写失败日志。
3. 读上一交易日 daily（`calendar.prev_trading_day(trade_date)`）；对每只股票：无前值（新股）`adj_factor=1.0`；`abs(prev_close - snap.pre_close) > 0.005` → `prev_factor * prev_close / snap.pre_close`；否则 `prev_factor`。
4. 组装今日 daily 行（`trade_status="交易"`，`list_days` 不进 daily），`write_daily`。
5. 读 `[calendar.shift(trade_date, -14), trade_date]` 的 daily，`initial_boards = store.last_boards_before(window_start)`，`compute_limit_daily(...)`，只保留 `trade_date == today` 的行。
6. enrich：`fetch_zt_pool/fetch_dt_pool/fetch_zb_pool(trade_date)` 逐只 `try/except`，按 `symbol` 左连接 `seal_amount/first_seal_time/last_seal_time/open_times/zt_stat`；涨停池 `consecutive_boards` 与派生不一致 → 追加 warning；行业用 `fetch_zt_pool` 的 `industry` 补 `stock_meta`（可选）。
7. `write_limit_daily(today_rows)`；更新 `stock_meta`（`name/is_st`）；写 `data_update_logs(run_type="daily_update", status="ok", detail_json=res)`；返回。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_updater.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: daily incremental update with ex-rights adj factor and pool enrichment"
```

---

### Task 9: 盘中实时池与轮询

**Files:**
- Create: `backend/eagle_eye/core/data/realtime.py`, `backend/tests/test_realtime.py`

**Interfaces:**
- Consumes: `MarketStore`、`models.RealtimePool`、`core.limit_rules.*`、`core.timeutil.is_poll_window`、`TradingCalendar`、快照源
- Produces:
  - 轮询窗口复用 `core.timeutil.is_poll_window`（Task 2），`realtime.py` 不重复实现
  - `build_realtime_pool(snapshot: pd.DataFrame, prev_boards: dict[str, int], meta: pd.DataFrame, calendar: TradingCalendar, trade_date: date) -> pd.DataFrame`（列同 `limit_daily` 中除 enrich 外字段 + `limit_up_price/limit_down_price/zt_count_10d=None`；只保留 `涨停/跌停/炸板`）
  - `poll_once(store: MarketStore, snapshot_source, now: datetime | None = None) -> int`（写 `realtime_pool` 单行 `id=1`：`trade_date, updated_at, rows_json`；返回行数）
  - `load_realtime_pool(store, now: datetime | None = None) -> pd.DataFrame | None`
  - `get_realtime_status(store, now: datetime | None = None) -> dict`：`{"mode": "realtime"|"final"|"closed", "data_time": str|None, "trade_date": str|None, "latest_daily_date": str|None}`

- [ ] **Step 1: 写失败测试 `test_realtime.py`**

```python
def test_build_realtime_pool_sealed_broken_and_new_stock():
    snap = spot_df([
        ("600001.SH", last=11.0, high=11.0, pre_close=10.0, name="甲"),   # 封板 涨停，prev=2 → 3 板
        ("600002.SH", last=10.8, high=11.0, pre_close=10.0, name="乙"),   # 炸板 → 连板 0
        ("600003.SH", last=9.0, high=9.5, pre_close=10.0, name="丙"),     # 跌停
        ("600004.SH", last=20.0, high=20.0, pre_close=10.0, name="丁"),   # 新股第 2 天 无限制
    ])
    meta = meta_rows([("600001.SH","主板",date(2020,1,1)),("600002.SH","主板",date(2020,1,1)),("600003.SH","主板",date(2020,1,1)),("600004.SH","主板",date(2026,12,24))])
    pool = build_realtime_pool(snap, {"600001.SH": 2}, meta, CAL, date(2026,12,25))
    got = {r.symbol: r for r in pool.itertuples()}
    assert set(got) == {"600001.SH", "600002.SH", "600003.SH"}
    assert got["600001.SH"].limit_status == "涨停" and got["600001.SH"].consecutive_boards == 3
    assert got["600002.SH"].limit_status == "炸板" and got["600002.SH"].consecutive_boards == 0

def test_poll_once_upserts_and_status_modes(tmp_path):
    store = ...
    n = poll_once(store, FakeSnap(snap), now=dt(2026,12,25,10,0))
    assert n == 3
    pool = load_realtime_pool(store, now=dt(2026,12,25,10,0,20))
    assert len(pool) == 3
    assert get_realtime_status(store, now=dt(2026,12,25,10,0,20))["mode"] == "realtime"
    assert get_realtime_status(store, now=dt(2026,12,25,15,30))["mode"] == "final"  # 无当日日线时按 latest_daily_date 判断
    assert get_realtime_status(store, now=dt(2026,12,26,10,0))["mode"] == "closed"   # 周末

# is_poll_window 从 eagle_eye.core.timeutil 导入（Task 2 已实现，此处验证实时模块复用同一窗口）
def test_poll_window_boundaries():
    assert is_poll_window(dt(2026,12,25,9,25), CAL) is True
    assert is_poll_window(dt(2026,12,25,9,24), CAL) is False
    assert is_poll_window(dt(2026,12,25,11,35), CAL) is True
    assert is_poll_window(dt(2026,12,25,12,30), CAL) is False
    assert is_poll_window(dt(2026,12,26,10,0), CAL) is False
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_realtime.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `realtime.py`**

要点：`poll_once` 用 `calendar.is_trading_day(now.date())` 判断；`prev_boards = store.last_boards_before(today)`；`rows_json = pool.to_json(orient="records", date_format="iso", force_ascii=False)`；SQLite 单行 upsert（`session.merge` 或 `INSERT ... ON CONFLICT`）；`get_realtime_status`：交易时段内且 `realtime_pool.trade_date == today` 且 `now - updated_at ≤ 120s` → `realtime`；否则若 `latest_daily_date == today` 或 `now.time() >= 15:10`（交易日）→ `final`；否则 `closed`；`data_time` 取池的 `updated_at` 或 `None`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_realtime.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: intraday realtime limit pool and polling"
```

---

### Task 10: 调度器与漏跑补偿

**Files:**
- Create: `backend/eagle_eye/scheduler.py`, `backend/eagle_eye/core/jobs.py`, `backend/eagle_eye/core/data/meta_refresh.py`, `backend/tests/test_scheduler.py`, `backend/tests/test_jobs.py`
- Modify: `backend/eagle_eye/cli.py`（`update-daily`、`backfill`、`catch-up` 先获取 `market_writer` 锁，拿不到则退出码 1 并提示）

**Interfaces:**
- Consumes: `updater.update_daily`、`realtime.poll_once`、`store`、`backfill` 中的源对象、`daily_source.fetch_stock_basic`、`akshare_source` 的 `fetch_trade_calendar`/`fetch_industry_map`/`fetch_concept_map`/`fetch_share_capital`、`models.JobLock`、`models.JobRequest`
- Produces:
  - `find_missing_days(store, calendar, now: datetime) -> list[date]`：最近 30 个交易日内、不晚于"最近已完成交易日"（交易日 15:10 后为今日，否则为上一交易日）、且 `data_update_logs` 无 `run_type="daily_update"` 且 `status="ok"` 的交易日
  - `catch_up(store, daily_source, snapshot_source, now: datetime | None = None) -> dict`：对每个缺失日逐日：用 `daily_source.fetch_daily(sym, day, day)` 逐只补日线（失败记录继续）→ `write_daily` → 计算该日 `limit_daily` → enrich（降级）→ 写成功日志；返回 `{"missing": [str], "filled": [str], "failed": [str]}`
  - `jobs.JobConflictError(existing_id: int)`
  - `jobs.acquire_market_lock(session, owner: str, ttl_seconds: int = 7200, now: datetime | None = None) -> bool`、`jobs.renew_market_lock(session, owner, ttl_seconds=7200, now=None) -> bool`、`jobs.release_market_lock(session, owner) -> None`（`job_locks` 表 `name="market_writer"`，过期锁可被抢占）
  - `jobs.enqueue_job_request(session, job_type: Literal["daily_update", "backfill"], params: dict, requested_by: str) -> JobRequest`（同类型已有 `queued/running` 时抛 `JobConflictError(existing_id)`）
  - `jobs.process_job_requests(store, daily_source, snapshot_source, now: datetime | None = None) -> int`（先调用 `recover_stale_jobs`；取最早一条 `queued`，尝试拿锁，执行并更新状态为 `done/failed`，释放锁；返回处理条数）
  - `jobs.recover_stale_jobs(session, now: datetime | None = None, running_timeout_minutes: int = 120) -> int`：scheduler 启动时与每次轮询前调用——`status='running'` 且对应锁已过期/缺失（或 `started_at` 超时）的请求：`attempts + 1`，未达 3 次置回 `queued`，达到 3 次置 `failed`（`error="scheduler 中断，重试次数耗尽"`）；同时删除过期 `job_locks` 行；返回恢复条数（设计 5.11.10）
  - `meta_refresh.refresh_meta(store: MarketStore, daily_source, akshare_source, now: datetime | None = None) -> dict`：拉取股票基本信息并与 `stock_meta` 合并（新增股票写入 `name/board/list_date`，更名/ST 更新，已退市股票保留历史不删）；合并行业；写 `stock_concepts`；日历为空或最大日期 < 今天 + 30 天时用 `fetch_trade_calendar` 更新。各步骤独立 `try/except` 记 `warnings`；返回 `{"stocks": int, "new_symbols": list[str], "concepts": int, "calendar_updated": bool, "warnings": list[str]}`
  - `meta_refresh.refresh_share_capital(store: MarketStore, akshare_source, symbols: list[str] | None = None) -> dict`：`symbols` 缺省为 `stock_meta` 中尚无股本数据的股票；逐只 `fetch_share_capital`（失败记 `failed` 继续）；写 `share_capital`；返回 `{"updated": int, "failed": list[str]}`
  - `create_scheduler(settings) -> BackgroundScheduler`：时区 `Asia/Shanghai`；job id 与 cron：
    - `daily_update`：Mon–Fri 15:10、`daily_update_retry_1` 15:40、`daily_update_retry_2` 16:10、`daily_update_retry_3` 17:10（`run_daily_update_if_needed`：今日已有成功日志则跳过；执行前取 `market_writer` 锁，拿不到跳过）
    - `realtime_poll`：interval 30s（仅 `is_poll_window` 时执行 `poll_once`）
    - `job_requests`：interval 5s（执行 `process_job_requests`，API 入队的更新/回补请求）
    - `meta_refresh`：Mon–Fri 17:30（元数据/概念/行业/日历刷新，持 `market_writer` 锁）
    - `share_capital_refresh`：Fri 17:40（股本变动增量刷新，持 `market_writer` 锁）
    - `catch_up`：Mon–Fri 08:30 + scheduler 启动时立即执行一次
  - `run_daily_update_if_needed(...)`、`run_realtime_poll(...)`、`run_catch_up(...)`、`run_job_requests(...)`、`run_meta_refresh(...)`、`run_share_capital_refresh(...)` 模块级函数（便于测试直接调用）

- [ ] **Step 1: 写失败测试 `test_scheduler.py`**

```python
def test_find_missing_days(tmp_path):
    store = seed_calendar(store, CAL)
    write_update_log(store, date(2026,12,22), "daily_update", "ok")
    write_update_log(store, date(2026,12,25), "daily_update", "ok")
    missing = find_missing_days(store, CAL, now=dt(2026,12,28,8,30))   # 周一 08:30，最近已完成交易日=12-25
    assert missing == [date(2026,12,23), date(2026,12,24)]

def test_catch_up_fills_each_missing_day(tmp_path):
    res = catch_up(store, FakeDailySource(), FakeSnap(), now=dt(2026,12,28,8,30))
    assert res["filled"] == ["2026-12-23", "2026-12-24"]
    assert store.latest_daily_date() == date(2026,12,24)

def test_scheduler_job_ids_and_times():
    sched = create_scheduler(test_settings)
    jobs = {j.id: j for j in sched.get_jobs()}
    assert {"daily_update", "daily_update_retry_1", "daily_update_retry_2", "daily_update_retry_3", "realtime_poll", "job_requests", "meta_refresh", "share_capital_refresh", "catch_up"} <= set(jobs)
    assert str(jobs["daily_update"].trigger.fields[5]) == "15"   # hour
    assert str(jobs["daily_update"].trigger.fields[6]) == "10"   # minute

def test_refresh_meta_adds_new_stock_and_extends_calendar(tmp_path):
    # 已有 stock_meta 不含 600999.SH；FakeDailySource.fetch_stock_basic 返回 600999.SH（list_date=2026-12-20）
    # FakeAkshare 返回行业、概念与覆盖到 2027-03-31 的日历
    # refresh_meta(...) 后：stock_meta 含 600999.SH 且 list_date 正确；calendar 最大日期已延伸；stock_concepts 已写入
    # 再跑一次：new_symbols == []（幂等）
```

`test_jobs.py`：

```python
def test_market_lock_acquire_release_and_expiry(session_factory):
    s = session_factory()
    t0 = dt(2026,12,25,15,0)
    assert acquire_market_lock(s, "a", ttl_seconds=60, now=t0) is True
    assert acquire_market_lock(s, "b", ttl_seconds=60, now=t0) is False
    assert acquire_market_lock(s, "b", ttl_seconds=60, now=t0 + timedelta(seconds=61)) is True  # 过期可抢占
    release_market_lock(s, "b")
    assert acquire_market_lock(s, "a", ttl_seconds=60, now=t0 + timedelta(seconds=62)) is True

def test_enqueue_rejects_duplicate_active_request(session_factory):
    s = session_factory()
    r1 = enqueue_job_request(s, "daily_update", {}, "admin")
    with pytest.raises(JobConflictError) as ei:
        enqueue_job_request(s, "daily_update", {}, "admin")
    assert ei.value.existing_id == r1.id

def test_process_job_requests_runs_update_and_marks_done(tmp_path):
    # 入队 daily_update → process_job_requests → status == "done"、data_update_logs 有记录、market_writer 锁已释放

def test_recover_stale_running_jobs(session_factory):
    # 构造一条 running 请求且锁已过期 → recover_stale_jobs 返回 1，状态回到 queued、attempts == 1
    # attempts 已为 2 的再恢复一次 → 状态 failed、error 非空
    ...
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_scheduler.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `jobs.py` 与 `scheduler.py`**

要点：`BackgroundScheduler(timezone="Asia/Shanghai")`；每个 job 的包装函数自行创建 `MarketStore(settings.data_dir)` 与 `SessionLocal` 并捕获异常写日志；`catch_up` 内部对缺失日逐日处理并保持幂等（已成功日跳过）；CLI `scheduler` 子命令调 `create_scheduler(...).start()` 并 `Event().wait()`。
`jobs.py`：`acquire_market_lock` 用 `INSERT OR IGNORE` 插入 `market_writer` 行，已存在且 `expires_at < now` 则按 owner 抢占更新，否则返回 False；`renew`/`release` 仅对 owner 匹配的行生效；`enqueue_job_request` 先查同 `job_type` 的 `queued/running` 行，有则抛 `JobConflictError`；`recover_stale_jobs` 按设计 5.11.10 恢复卡死的 `running` 请求并清理过期锁；`process_job_requests` 先调用 `recover_stale_jobs`，再取最早一条 `queued`，`acquire_market_lock(owner=f"job-{id}")` 失败则保持 `queued` 返回 0，成功则置 `running`、按 `job_type` 调 `update_daily`/`backfill`、置 `done` 或 `failed`（写 `error`），最后释放锁。`run_daily_update_if_needed`、`catch_up`、`run_meta_refresh`、`run_share_capital_refresh` 同样先拿锁，拿不到直接跳过；CLI 的 `update-daily`/`backfill`/`catch-up` 子命令也先取锁（owner 用 `cli-<pid>`）；scheduler 启动时先调用一次 `recover_stale_jobs`。`meta_refresh.refresh_meta` 合并 `stock_meta` 时保留已有 `industry`（除非本次拿到新值），新增股票必须带 `list_date`；日历更新只在不足 30 天时触发。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_scheduler.py tests/test_jobs.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: APScheduler fixed jobs and multi-day catch-up"
```

---

### Task 11: 信息展示 API（limit-stocks / stocks / market）

**Files:**
- Create: `backend/eagle_eye/api/limit_stocks.py`, `backend/eagle_eye/api/stocks.py`, `backend/eagle_eye/api/market.py`, `backend/tests/test_limit_api.py`
- Modify: `backend/eagle_eye/app.py`（注册路由）、`backend/eagle_eye/schemas.py`（响应模型：`TokenResponse`、`UserOut`、`LimitStockItem`、`LimitStocksResponse`、`LimitSummaryResponse`、`LimitDatesResponse`、`RealtimeStatusResponse`、`StockDetailResponse`、`KlineResponse`、`MarketStatusResponse`、`JobRequestOut`、`HealthResponse`；所有路由声明 `response_model`，字段约定见设计 5.11.12）

**Interfaces:**
- Consumes: `MarketStore`、`realtime.load_realtime_pool/get_realtime_status`、`schemas.LimitQuery`、`api.deps`、`jobs.enqueue_job_request`、`app_settings["data_source_status"]`
- Produces（全部前缀 `/api`，除 `/health` 外均需登录；全部声明 Pydantic `response_model`）：
  - `GET /limit-stocks`：query 参数同 `LimitQuery`（`trade_date` 缺省取 `get_realtime_status` 的 `trade_date` 或 `latest_daily_date`）；响应 `{"items": [...], "total": int, "page": int, "page_size": int, "mode": "realtime"|"final", "data_time": str|None, "trade_date": str|None}`
    - 交易时段内且请求日期为当日且实时池有效 → 读实时池（内存过滤/排序/分页，DuckDB 不需要）；否则读 `limit_daily` Parquet
  - `GET /limit-stocks/summary?trade_date=` → 同 `query_limit_summary` 结构 + `mode/data_time/trade_date`
  - `GET /limit-stocks/dates` → `{"dates": ["2026-12-25", ...]}`（倒序）
  - `GET /limit-stocks/realtime-status` → `get_realtime_status` 结果
  - `GET /stocks/{symbol}` → `{"info": {...最新要素..., "concepts": [...]}, "recent_limits": [...]}`（symbol 不存在返回 404）
  - `GET /stocks/{symbol}/kline?start&end&adjust=qfq` → `{"symbol": ..., "adjust": ..., "items": [{trade_date, open, high, low, close, volume, amount, pct_chg}]}`
  - `GET /market/status` → `{"latest_daily_date": str|None, "stock_count": int, "backfill_progress": {...}, "recent_logs": [...], "recent_requests": [...], "data_source": {...}, "realtime": {...}}`（`data_source` 读 `app_settings["data_source_status"]`，缺失为 `null`）
  - `POST /market/update`（admin）→ 入队 `job_requests`（`job_type="daily_update"`），返回 `202 {"request_id": int, "status": "queued"}`；同类型已有 `queued/running` 请求 → `409`（错误信封 `code="CONFLICT"`，message 含现有 request_id）；API 进程**不执行**写任务
  - `POST /market/backfill`（admin）→ 入队 `job_requests`（`job_type="backfill"`，params `{start, end?}`，默认 `start = 今天往前 2 年`），返回 202；冲突 409
  - `GET /market/requests/{id}`（admin）→ `{"id", "job_type", "status", "error", "created_at", "started_at", "finished_at"}`；不存在 404
  - `GET /health`（无需登录）→ `{"status": "ok"}`

- [ ] **Step 1: 写失败测试 `test_limit_api.py`**

```python
def test_limit_stocks_empty_store_returns_empty(client, admin_user, auth_headers):
    r = client.get("/api/limit-stocks", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == {"items": [], "total": 0, "page": 1, "page_size": 50, "mode": "final", "data_time": None, "trade_date": None}

def test_limit_stocks_requires_login(client):
    r = client.get("/api/limit-stocks")
    assert r.status_code == 401 and r.json()["code"] == "UNAUTHORIZED"

def test_limit_stocks_filters_and_summary(client, seeded_store, auth_headers):
    r = client.get("/api/limit-stocks", params={"trade_date": "2026-12-25", "kind": "up"}, headers=auth_headers)
    body = r.json()
    assert body["total"] == 2 and body["mode"] == "final"
    s = client.get("/api/limit-stocks/summary", params={"trade_date": "2026-12-25"}, headers=auth_headers).json()
    assert s["limit_up_count"] == 2 and s["max_boards"] == 3
    assert client.get("/api/limit-stocks/dates", headers=auth_headers).json()["dates"] == ["2026-12-25"]

def test_stock_detail_and_kline(client, seeded_store, auth_headers):
    r = client.get("/api/stocks/600001.SH", headers=auth_headers)
    assert r.status_code == 200 and r.json()["info"]["name"] == "甲"
    assert client.get("/api/stocks/999999.SH", headers=auth_headers).status_code == 404
    k = client.get("/api/stocks/600001.SH/kline", headers=auth_headers).json()
    assert len(k["items"]) >= 1 and "close" in k["items"][0]

def test_market_update_enqueues_and_requires_admin(client, seeded_store, user_headers, admin_headers):
    assert client.post("/api/market/update", headers=user_headers).status_code == 403
    r = client.post("/api/market/update", headers=admin_headers)
    assert r.status_code == 202 and r.json()["status"] == "queued"
    rid = r.json()["request_id"]
    r2 = client.post("/api/market/update", headers=admin_headers)
    assert r2.status_code == 409 and r2.json()["code"] == "CONFLICT"
    st = client.get(f"/api/market/requests/{rid}", headers=admin_headers)
    assert st.status_code == 200 and st.json()["status"] == "queued"
    assert client.get("/api/market/requests/99999", headers=admin_headers).status_code == 404
    assert client.post("/api/market/backfill", json={"start": "2024-12-27"}, headers=admin_headers).status_code == 202

def test_realtime_mode_served_when_session_active(client, seeded_store, auth_headers, monkeypatch):
    # 写入实时池（trade_date=今日、updated_at=now），mock get_realtime_status 为 realtime
    # GET /api/limit-stocks 返回实时池内容且 mode == "realtime"

def test_market_status_includes_requests_and_data_source(client, seeded_store, auth_headers):
    s = client.get("/api/market/status", headers=auth_headers).json()
    assert "recent_requests" in s and "data_source" in s
```

`conftest.py` 增加 `seeded_store`（用 Task 5 的 `make_limit_rows` 与 daily 写入 `tmp_path/data`，并把 `app.state.store` 指向它）、`auth_headers`（admin token）、`user_headers`（普通用户 token）fixture。

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_limit_api.py -q`
Expected: FAIL（路由不存在）

- [ ] **Step 3: 实现三个路由模块并在 `app.py` 注册**

要点：`app.state.store = MarketStore(settings.data_dir)` 在 `create_app` 中初始化；路由通过 `request.app.state.store` 取 store；`GET /limit-stocks` 的实时分支：`status = get_realtime_status(store)`，若 `mode == "realtime"` 且（未传 `trade_date` 或等于 `status["trade_date"]`）则 `load_realtime_pool` 后用 pandas 应用与 DuckDB 相同的过滤/排序/分页逻辑（可复用 `store.py` 里的 `_apply_filters(df, q)` 辅助函数）；否则走 `store.query_limit_stocks`；`mode` 取 `status["mode"]`。`POST /market/update`、`POST /market/backfill` 只调用 `jobs.enqueue_job_request(...)` 入队并返回 202，`JobConflictError` 转 `AppError("CONFLICT", ..., 409)`；不在 API 进程执行任何写 Parquet 的任务；`GET /market/requests/{id}` 查 `JobRequest`；其它错误统一抛 `AppError`（走 Task 1 的错误信封），`stocks` 的 404 用 `AppError("NOT_FOUND", ..., 404)`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_limit_api.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: limit-stocks, stock detail and market status APIs"
```

---

### Task 12: 前端骨架与登录

**Files:**
- Create: `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/index.html`, `frontend/src/vite-env.d.ts`, `frontend/src/main.ts`, `frontend/src/App.vue`, `frontend/src/router.ts`, `frontend/src/api/client.ts`, `frontend/src/api/errors.ts`, `frontend/src/composables/useRequest.ts`, `frontend/src/stores/auth.ts`, `frontend/src/stores/market.ts`, `frontend/src/styles/tokens.css`, `frontend/src/views/LoginView.vue`
- Modify: `backend/eagle_eye/config.py`（`frontend_dist` 默认解析为仓库根下 `frontend/dist`）、`.gitignore`（加 `backend/openapi.json`）

**Interfaces:**
- Consumes: `/api/auth/login`、`/api/auth/me`、`backend/openapi.json`（`eagle-eye dump-openapi` 生成）
- Produces:
  - `client.ts` 的 `api`（axios 实例，`baseURL: "/api"`，`timeout: 15000`，请求拦截加 `Authorization: Bearer <token>`；响应错误经 `errors.ts` 归一为 `ApiError`；默认弹一次 `ElMessage.error(message)`，请求配置 `silent: true` 时不弹；401 清除 token 并跳 `/login`）
  - `stores/market.ts` 的 `useMarketStore()`：`realtimeStatus`、`summary`、`lastUpdated`、`loading`、`error`；`startPolling()` / `stopPolling()`；每 15 秒轮询 `/limit-stocks/realtime-status` 与 `/limit-stocks/summary`，仅在 `document.visibilityState === 'visible'` 时轮询、恢复可见立即刷新一次；全站唯一轮询源，行情纸带与 `/limit` 汇总卡片共用（设计 5.11.13）
  - `api/errors.ts`：`class ApiError extends Error { code: string; message: string; fields: FieldError[]; status: number }`、`normalizeError(err: unknown): ApiError`
  - `composables/useRequest.ts`：`useRequest<T>(fn: () => Promise<T>): { data: Ref<T | null>; loading: Ref<boolean>; error: Ref<ApiError | null>; run: () => Promise<void> }`
  - `api/schema.d.ts`（`npm run gen:api` 生成并提交）：OpenAPI 类型，`api/*.ts` 的请求/响应类型从这里取
  - `useAuthStore()`（`token`, `user`, `login(username, password)`, `logout()`, `fetchMe()`）；路由 `/login`、`/limit`、`/stock/:symbol`、`/admin`（后三者 `meta.requiresAuth`，`/admin` 另需 `meta.admin`）；`App.vue` 顶部导航（涨跌停行情、管理，仅 admin 显示管理；用户名与退出）

- [ ] **Step 1: 写 `package.json` 并安装依赖**

```json
{
  "name": "eagle-eye-web",
  "private": true,
  "type": "module",
  "engines": { "node": ">=26" },
  "scripts": { "dev": "vite", "build": "vue-tsc -b && vite build", "preview": "vite preview", "gen:api": "openapi-typescript ../backend/openapi.json -o src/api/schema.d.ts" },
  "dependencies": {
    "vue": "^3.5", "vue-router": "^4.4", "pinia": "^2.2",
    "element-plus": ">=2.8", "echarts": ">=5.5", "axios": "^1.7", "dayjs": "^1.11",
    "lucide-vue-next": ">=0.460"
  },
  "devDependencies": {
    "vite": ">=6", "@vitejs/plugin-vue": ">=5", "typescript": ">=5.6", "vue-tsc": ">=2.1",
    "sass": ">=1.77", "unplugin-vue-components": ">=0.27", "unplugin-auto-import": ">=0.18",
    "openapi-typescript": ">=7"
  }
}
```

Run: `export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH" && cd frontend && npm install`
Expected: 安装成功，生成 `package-lock.json`。

- [ ] **Step 2: 写 Vite/TS 配置与骨架文件**

`vite.config.ts`：`plugins: [vue(), AutoImport({ imports: ["vue", "vue-router", "pinia"], resolvers: [ElementPlusResolver()] }), Components({ resolvers: [ElementPlusResolver()] })]`，`resolve.alias = { "@": fileURLToPath(new URL("./src", import.meta.url)) }`，`server.proxy = { "/api": "http://127.0.0.1:8000" }`，`build.outDir = "dist"`。`tsconfig.json` 开 `strict`、`noUncheckedIndexedAccess`、`moduleResolution: "bundler"`、`types: ["vite/client"]`，并配 `paths: { "@/*": ["src/*"] }`；`src/vite-env.d.ts` 写 `/// <reference types="vite/client" />`。`main.ts`：`createApp(App).use(createPinia()).use(router).mount("#app")`（Element Plus 组件由自动导入按需加载，样式在 `main.ts` 引 `element-plus/theme-chalk/dark/css-vars.css` 与 `src/styles/element.scss`），并注册 `app.config.errorHandler`（弹提示 + console.error）与 `router.onError`（懒加载失败提示）。`router.ts` 含全局前置守卫（未登录跳 `/login`，非 admin 访问 `/admin` 跳 `/limit`），页面组件全部动态 `import()`；注册 catch-all 路由 `/:pathMatch(.*)*` 重定向到 `/limit`（设计 5.11.9）。`LoginView.vue`：表单调用 `auth.login`，成功后跳 `/limit`。
`api/errors.ts` + `api/client.ts`：axios `timeout: 15000`；响应拦截器把后端错误信封（`code/message/fields`）、网络错误、超时统一转成 `ApiError`（网络/超时 `code="NETWORK_ERROR"`）；非 `silent` 请求统一 `ElMessage.error(err.message)`；401 清 token 并跳 `/login`。`composables/useRequest.ts` 实现 `{ data, loading, error, run }` 三态封装。`stores/market.ts` 实现 `useMarketStore`：15 秒轮询、`document.visibilityState === 'visible'` 才轮询、恢复可见立即刷新、登录后 `startPolling()`、退出时 `stopPolling()`；`AppShell` 纸带与 `/limit` 汇总卡片读该 store（不要另起轮询）。接口类型全部从 `src/api/schema.d.ts`（`components["schemas"][...]`）取，不手写重复类型；`backend/openapi.json` 加入 `.gitignore`，`schema.d.ts` 提交入库。

样式与组件按设计文档 5.9（UI 风格 + 组件库与样式库选型）实现：创建 `src/styles/tokens.css`（浅/深色 CSS 变量：`plane/surface/ink/ink-2/hairline/primary/up/down/amber` 及图表系列色）、`base.css`（最小 reset、字体、焦点环、数字等宽）、`element.scss`（`--el-color-primary` 等映射到令牌）、`mixins.scss`（断点、省略、焦点环）、`echarts-theme.ts`；组件样式一律 SFC `scoped`，不写散落色值，不用 Tailwind/UnoCSS；数据展示不用 `el-table`/`el-card`/`el-menu`/`el-alert`（自研 `StockTable`/`StockCard`/`LimitLadder`/`KLineChart`/`MetricStat`/`ModeBadge`/`EmptyState`/`ErrorNotice`），Element Plus 只用于按钮、输入、选择器、日期、抽屉、弹窗、分页、标签、开关、骨架屏、表单校验；图标用 `lucide-vue-next`（1.5px 线宽，16/20px）。`App.vue` 实现 `AppShell`：56px 导航 + 32px 行情纸带（最新交易日、模式徽标、涨停/跌停/连板家数、最高连板）；主题切换写入 `data-theme="dark"` 与 `class="dark"` 并持久化；字体回退顺序按 5.9，数字列用 `tabular-nums`。移动端按 5.9「移动端适配」：`useBreakpoint` 组合式函数（<768 / 768–1023 / 1024–1279 / ≥1280），手机端顶部 48px 栏 + 底部 Tab 栏（行情 / 信号 / 回测 / 我的，44px 触控高度，适配 `env(safe-area-inset-bottom)`），行情纸带单行可横滑，`index.html` 设 `meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"`。

- [ ] **Step 3: 构建验证**

Run: `export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH" && cd backend && uv run eagle-eye dump-openapi --out openapi.json && cd ../frontend && npm run gen:api && npm run build`
Expected: 生成 `frontend/src/api/schema.d.ts`；构建成功，生成 `frontend/dist/index.html` 与静态资源；`vue-tsc` 无类型错误。

- [ ] **Step 4: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: vue3 frontend scaffold with login and auth guard"
```

---

### Task 13: 涨跌停行情页（LimitView）

**Files:**
- Create: `frontend/src/views/LimitView.vue`, `frontend/src/api/limit.ts`, `frontend/src/utils/format.ts`

**Interfaces:**
- Consumes: `GET /api/limit-stocks`、`/limit-stocks/summary`、`/limit-stocks/dates`、`/limit-stocks/realtime-status`；`api` 实例、`useRequest`、`schema.d.ts` 类型
- Produces: `limit.ts` 导出 `fetchLimitStocks(params)`, `fetchSummary(tradeDate?)`, `fetchDates()`, `fetchRealtimeStatus()`（请求/响应类型取自 `schema.d.ts`）；`utils/format.ts` 导出 `fmtPrice(n)`, `fmtPct(n)`（带符号 `+2.31%` / `−1.05%`）, `fmtAmount(n)`（亿/万）, `fmtTime(s)`

- [ ] **Step 1: 实现 `limit.ts` 与 `LimitView.vue`**

页面要素（对应设计 6.6）：
- 顶部：日期选择（`el-date-picker`，可选日期来自 `/limit-stocks/dates` 加上当日；默认最新）；模式标签 `盘中实时`（`el-tag type="success"`，显示 `数据时间 HH:mm:ss`）或 `收盘最终`；自动刷新开关（默认开，15 秒轮询，仅 `mode === "realtime"` 或交易时段内启用）
- 汇总卡片：涨停家数、跌停家数、连板家数、最高连板数、炸板家数
- Tabs：`涨停` / `跌停` / `连板`（`kind=up|down|consecutive`）；连板 Tab 顶部展示「连板梯队」阶梯板（按 5.9 实现：按连板数分列、涨红同色阶、股票芯片含名称/代码/封板资金/首次封板时间/行业，点击进个股详情）
- 筛选栏：板块（主板/创业板/科创板/北交所）、行业输入、概念输入、连板数 ≥、流通市值 min/max（万元/亿元单位提示）、成交额 min/max、换手率 min/max、量比 min/max、是否 ST（全部/否/是）、关键词（代码/名称）；"重置"按钮
- 表格列：代码、名称、收盘价、涨跌幅、连板数、涨停统计/封板资金/首次封板时间（空显示 `—`）、成交额（格式化 亿/万）、换手率、量比、流通市值、总市值、行业、板块、状态（涨停/跌停/炸板 tag）；点击表头切换排序（`sort_by` + `order`）；分页（`el-pagination`，50/100/200 可选）
- 行点击 → `router.push('/stock/' + row.symbol)`
- 移动端（<768px）：按 5.9「移动端适配」——筛选进底部抽屉（`el-drawer direction="btt"`）、已选条件以可关闭芯片显示、排序改为排序选择器、表格切换为股票卡片列表（名称/代码/标签、收盘价与涨跌幅大号带符号、连板数阶梯徽标、成交额/换手率/流通市值/行业/概念两列网格）、"加载更多"每页 20、连板梯队纵向分段
- 数据请求走 `useRequest` 三态：`loading` 用 `el-skeleton` 骨架屏，`error` 用 `ErrorNotice`（显示 message + 重试按钮），空数据用 `EmptyState`（下一步动作）；错误 toast 由 `api/client.ts` 拦截器统一弹出，页面不再各自写 try/catch；数字格式统一走 `utils/format.ts`

- [ ] **Step 2: 构建验证**

Run: `export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH" && cd frontend && npm run build`
Expected: 构建成功，无 TS 错误。

- [ ] **Step 3: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: limit-up/down/consecutive stock dashboard page"
```

---

### Task 14: 个股详情页与数据管理页

**Files:**
- Create: `frontend/src/views/StockView.vue`, `frontend/src/views/AdminView.vue`, `frontend/src/api/stock.ts`, `frontend/src/api/market.ts`

**Interfaces:**
- Consumes: `GET /api/stocks/{symbol}`、`/api/stocks/{symbol}/kline`、`/api/market/status`、`POST /api/market/update`、`POST /api/market/backfill`、`GET /api/market/requests/{id}`、`GET/POST/PATCH /api/users`
- Produces: `stock.ts` 导出 `fetchStockDetail(symbol)`, `fetchKline(symbol, params)`；`market.ts` 导出 `fetchMarketStatus()`, `triggerUpdate()`, `triggerBackfill()`, `fetchRequest(id)`，用户接口；页面用 `useRequest` 三态

- [ ] **Step 1: 实现 `StockView.vue`**

- 顶部：名称、代码、板块、是否 ST、行业、概念标签
- 信息要素卡片（`el-descriptions`）：收盘价、涨跌幅、开高低、昨收、振幅、成交量、成交额、换手率、量比、总市值、流通市值、市盈率、市净率、上市天数、连板数、涨跌停价、封板资金、首次/最后封板时间、炸板次数、涨停统计、近 10 日涨停次数
- K 线图（ECharts）：`candlestick` + `volume` 柱状（双 grid）+ `dataZoom`；复权切换（前复权 `qfq` / 不复权 `none`）；涨停日 `markPoint` 标记；近 120 交易日
- 最近涨跌停/连板记录表（`recent_limits`）
- 移动端（<768px）：要素卡片改 2 列键值网格（次要字段折叠）、K 线全宽高 320px 触摸 tooltip 与双指缩放、复权切换为分段控件、最近记录改紧凑列表

- [ ] **Step 2: 实现 `AdminView.vue`**

- 数据状态卡片：最新交易日、股票数、回补进度（`job_progress` 的 done/total/failed）、最近更新日志表（`recent_logs`：日期、类型、状态、开始/结束、错误）、最近作业请求表（`recent_requests`：id、类型、状态、请求人、创建/开始/结束时间、错误）
- 按钮："手动更新当日数据"（调 `POST /api/market/update`，返回 202 后轮询 `GET /api/market/requests/{id}` 显示排队/运行中/完成/失败；409 时提示已有排队请求）、"触发历史回补"（`POST /api/market/backfill`，二次确认，同样跟踪请求状态）
- 用户管理：列表（用户名、角色、启用状态、创建时间）、新建用户对话框（用户名、密码、角色）、启用/停用开关、重置密码

- [ ] **Step 3: 构建验证**

Run: `export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH" && cd frontend && npm run build`
Expected: 构建成功，无 TS 错误。

- [ ] **Step 4: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: stock detail page with kline chart and admin data page"
```

---

### Task 15: Docker 交付与端到端验证

**Files:**
- Create: `docker/Dockerfile`, `docker/docker-compose.yml`, `scripts/check.sh`, `.github/workflows/ci.yml`
- Modify: `README.md`, `.env.example`（补 `SITE_ADDRESS` 注释）

**Interfaces:**
- Consumes: 全部后端与前端产物
- Produces: `docker compose -f docker/docker-compose.yml up --build` 可启动 `api` 与 `scheduler`（`worker` 服务第三阶段加入）；`README.md` 含本地开发与部署说明；`scripts/check.sh` 一键检查（设计 5.11.6）；可选 GitHub Actions CI

- [ ] **Step 1: 写 `docker/Dockerfile`（多阶段）**

```dockerfile
FROM node:26-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
COPY backend/pyproject.toml backend/uv.lock* ./
COPY backend/eagle_eye ./eagle_eye
RUN uv sync --no-dev --frozen || uv sync --no-dev
COPY --from=web /web/dist ./frontend/dist
ENV PYTHONPATH=/app FRONTEND_DIST=/app/frontend/dist
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "eagle_eye.app:app", "--host", "0.0.0.0", "--port", "8000"]
```

`docker/docker-compose.yml`：`api`（端口 8000、挂载 `../data:/app/data`、env 文件 `../.env`、`restart: unless-stopped`、healthcheck `curl -fsS http://127.0.0.1:8000/api/health`）、`scheduler`（同镜像，`command: ["uv","run","--no-sync","eagle-eye","scheduler"]`，`restart: unless-stopped`，共享卷）；可选 `caddy` 服务置于 `profiles: ["https"]`，`SITE_ADDRESS` 环境变量，反代到 `api:8000`。`config.py` 中 `frontend_dist` 默认读取 `FRONTEND_DIST` 环境变量，回退到 `../frontend/dist`。运行命令统一 `uv run --no-sync`（构建阶段已 `uv sync --no-dev`），避免容器每次启动重新同步依赖（设计 5.7）。

- [ ] **Step 2: 更新 README 与检查脚本**

README 包含：项目简介与三阶段路线；本地开发步骤（uv sync、`uv run eagle-eye init-db`、`uv run eagle-eye serve`、前端 `npm run dev` 或 `npm run build`）；`eagle-eye backfill --start 2024-12-27`、`eagle-eye update-daily`、`eagle-eye poll-realtime --once`、`eagle-eye scheduler`、`eagle-eye doctor`、`eagle-eye dump-openapi` 用法；环境变量表；Docker 部署与可选 HTTPS；`bash scripts/check.sh` 检查命令。

`scripts/check.sh`（设计 5.11.6，`set -euo pipefail`）：

```bash
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$LOCALAPPDATA/Microsoft/WinGet/Links:/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"
cd "$ROOT/backend"
uv run ruff check eagle_eye tests
uv run ruff format --check .
uv run pytest -q
uv run eagle-eye dump-openapi --out openapi.json
cd "$ROOT/frontend"
npm run gen:api
git diff --exit-code -- src/api/schema.d.ts
npm run build
```

`.github/workflows/ci.yml`：ubuntu-latest，checkout → setup-uv → setup-node → `bash scripts/check.sh`（不跑网络集成测试；在 CI 里 PATH 导出不存在的目录会被忽略）。

- [ ] **Step 3: 全量测试与端到端冒烟**

```bash
bash /d/code/eagle-eye/scripts/check.sh
cd /d/code/eagle-eye/backend && (uv run eagle-eye serve &) && sleep 3 && curl -s http://127.0.0.1:8000/api/health
```

Expected: `scripts/check.sh` 全绿（ruff、pytest、OpenAPI 导出、前端类型生成、前端构建）；`/api/health` 返回 `{"status":"ok"}`。再用 `TestClient` 或 curl 登录并请求 `/api/limit-stocks` 返回 200 空结果。用浏览器 DevTools 在 375×812、390×844、1280、1440 四个宽度检查 `/limit`、`/stock/:symbol`：无整页横向滚动、无文字溢出、触控目标 ≥44px（对照设计 5.9「移动端验收」）。

- [ ] **Step 4: 真实数据冒烟（可选，需联网；失败不阻塞，但记录原因）**

```bash
cd /d/code/eagle-eye/backend
uv run eagle-eye backfill --start 2026-12-01 --symbols 600519.SH,000001.SZ
uv run eagle-eye update-daily
```

Expected: `data/market/daily/2026.parquet`、`limit_daily/2026.parquet` 生成；页面或 API 能查到数据。若东财/AkShare 接口变更，按第 12 节「待实现时确认」核对函数名与字段后调整适配器。

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "chore: docker delivery, README and end-to-end verification"
```

---

### Task 16: 数据体检命令 doctor

**Files:**
- Create: `backend/eagle_eye/core/data/doctor.py`, `backend/tests/test_doctor.py`
- Modify: `backend/eagle_eye/core/data/store.py`（`DATA_SCHEMA_VERSION = 1`）、`backend/eagle_eye/core/data/backfill.py`、`backend/eagle_eye/core/data/updater.py`（成功后写 `app_settings["data_schema_version"] = DATA_SCHEMA_VERSION`）、`backend/eagle_eye/cli.py`（`doctor` 子命令）

**Interfaces:**
- Consumes: `MarketStore`、`config.Settings`、`db.make_engine`
- Produces:
  - `store.DATA_SCHEMA_VERSION: int = 1`
  - `doctor.CheckResult(name: str, status: Literal["PASS", "WARN", "FAIL"], detail: str)`
  - `doctor.run_doctor(store: MarketStore, settings: Settings) -> list[CheckResult]`（只读检查，见设计 5.11.7：`calendar`、`daily`、`limit_daily`、`duplicates`、`missing_days`、`stock_meta`、`realtime_pool`、`schema_version`、`sqlite_integrity`）
  - CLI `eagle-eye doctor`：打印 `name status detail` 表；存在 FAIL 时退出码 1

- [ ] **Step 1: 写失败测试 `backend/tests/test_doctor.py`**

```python
def test_doctor_empty_store_reports_failures(tmp_path):
    res = {r.name: r for r in run_doctor(MarketStore(tmp_path / "data"), test_settings)}
    assert res["calendar"].status == "FAIL"
    assert res["daily"].status == "FAIL"

def test_doctor_healthy_store_passes(tmp_path):
    store = seed_complete_store(tmp_path)   # 日历 + daily + limit_daily + stock_meta + app_settings["data_schema_version"]=1
    res = run_doctor(store, test_settings)
    assert all(r.status == "PASS" for r in res)

def test_doctor_detects_duplicate_rows(tmp_path):
    store = seed_complete_store(tmp_path, duplicate=True)
    res = {r.name: r for r in run_doctor(store, test_settings)}
    assert res["duplicates"].status == "FAIL"

def test_doctor_cli_exit_code(tmp_path):
    assert cli.main(["doctor"]) == 1   # 空库存在 FAIL
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd backend && uv run pytest tests/test_doctor.py -q`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `doctor.py`、`DATA_SCHEMA_VERSION` 与 CLI `doctor` 子命令**

每项检查独立 `try/except` 转成 FAIL 结果，只读不修改任何数据；`missing_days` 比较 `latest_daily_date` 与日历中最近已完成交易日，缺口记 WARN 并列出日期；`schema_version` 对比 `app_settings["data_schema_version"]` 与 `DATA_SCHEMA_VERSION`（缺失 WARN、不一致 FAIL）；`sqlite_integrity` 执行 `PRAGMA integrity_check`。`backfill`/`updater` 成功后写 `app_settings["data_schema_version"]`。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd backend && uv run pytest tests/test_doctor.py -q`
Expected: PASS

- [ ] **Step 5: 提交**

```bash
cd /d/code/eagle-eye && git add -A && git commit -m "feat: data health check command (doctor)"
```

---

## 自检记录

- **Spec 覆盖**：第一阶段目标与验收（6.1–6.6）、公共基础（5.1–5.8）、工程基础设施（5.11.1–5.11.14）均已映射到任务：配置/认证/错误信封/迁移/SPA 回退/日志（Task 1）、标的与日历/时间工具（Task 2）、涨跌停规则（Task 3）、数据源与兜底编排（Task 4）、存储查询（Task 5）、派生（Task 6）、回补与 CLI/OpenAPI 导出（Task 7）、增量更新（Task 8）、实时（Task 9）、调度与补偿/作业锁与请求/崩溃恢复（Task 10）、API 响应模型与请求入队（Task 11）、前端骨架/轮询 store（Task 12）、页面（Task 13–14）、交付/检查脚本与漂移检查（Task 15）、数据体检 doctor（Task 16）。C 组待办（5.12）不在本计划；第二阶段（监控/选股）与第三阶段（回测）另出计划。
- **Review Focus 对应测试**：除权日 → Task 8 `test_ex_rights_day_updates_adj_factor`；新股/北交所/ST → Task 3、Task 6；停牌断板 → Task 6 `test_suspension_breaks_streak`；涨停池降级 → Task 8 `test_pool_failure_keeps_core_limit_rows_and_warns`；空库 → Task 5 `test_empty_store_queries_do_not_raise`、Task 11 `test_limit_stocks_empty_store_returns_empty`。
- **类型/命名一致性**：`MarketStore`、`LimitQuery`、`TradingCalendar`、`compute_limit_daily`、`update_daily`、`poll_once`、`get_realtime_status`、`enqueue_job_request`、`acquire_market_lock`、`run_migrations` 在后续任务中的签名与前述 Interfaces 一致。

