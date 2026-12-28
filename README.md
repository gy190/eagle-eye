# 鹰眼（eagle-eye）

A 股量化 Web 系统，按三阶段实施：

1. **信息展示模块**：近 2 年 + 当日涨停/跌停/炸板/连板数据与信息要素，盘中实时展示，Web 筛选排序与个股 K 线。
2. **选股交易模块**：可扩展监控（监控方案、条件库、范围解析、企业微信通知）。
3. **回测验证模块**：可扩展回测（规则型策略 + A 股规则 + 买点胜率）。

文档：

- 设计文档：`docs/superpowers/specs/2026-12-26-ashare-backtest-monitor-design.md`
- 第一阶段计划：`docs/superpowers/plans/2026-12-27-phase1-info-display.md`
- 工程约定：`AGENTS.md`

## 工具链

- 后端：Python 3.12 + [uv](https://docs.astral.sh/uv/)（无管理员权限的 Windows：`winget install --id astral-sh.uv -e --scope user`）
- 前端：Node 26（本机由 fnm 管理：`export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"`）
- Git Bash 中 uv 路径：`export PATH="/c/Users/guo/AppData/Local/Microsoft/WinGet/Packages/astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe:$PATH"`

## 本地开发

```bash
# 后端
cd backend
cp ../.env.example ../.env          # 按需修改 JWT_SECRET / ADMIN_PASSWORD
uv sync
uv run eagle-eye init-db
uv run eagle-eye serve               # http://127.0.0.1:8000  （API 文档 /api/docs）

# 前端（开发模式，代理 /api 到 8000）
cd frontend
npm install
npm run dev

# 或构建后由 FastAPI 直接托管（http://127.0.0.1:8000）
npm run build
```

首次使用需先回补历史数据（默认近 2 年，耗时较长，可先用 `--symbols` 验证）：

```bash
uv run eagle-eye backfill --start 2024-12-27
# 或只回补少量标的：
uv run eagle-eye backfill --start 2026-12-01 --symbols 600519.SH,000001.SZ
```

## CLI 子命令

| 命令 | 作用 |
|---|---|
| `uv run eagle-eye init-db` | 初始化 SQLite 并执行迁移 |
| `uv run eagle-eye create-admin [--username --password]` | 创建管理员 |
| `uv run eagle-eye serve [--host --port]` | 启动 API（托管前端静态文件） |
| `uv run eagle-eye scheduler` | 启动定时任务进程（15:10 日线更新、盘中 30 秒轮询、17:30 元数据刷新、08:30 漏跑补偿、作业请求执行） |
| `uv run eagle-eye backfill --start YYYY-MM-DD [--end] [--symbols a,b]` | 历史日线回补 + 派生计算 |
| `uv run eagle-eye update-daily` | 手动执行当日增量更新（持 `market_writer` 锁） |
| `uv run eagle-eye poll-realtime --once` | 拉取一次实时快照写入实时池 |
| `uv run eagle-eye catch-up` | 补齐缺失交易日的日线与派生数据 |
| `uv run eagle-eye doctor` | 数据体检（日历、日线、宽表、重复行、缺失日、schema 版本、SQLite 完整性） |
| `uv run eagle-eye dump-openapi --out openapi.json` | 离线导出 OpenAPI schema（供前端生成类型） |

## 检查与测试

```bash
bash scripts/check.sh
```

依次执行：ruff check、ruff format 检查、pytest、导出 OpenAPI、生成前端类型、`schema.d.ts` 漂移检查、前端构建。

## 环境变量（`.env`）

| 变量 | 说明 |
|---|---|
| `DATA_DIR` | 数据目录（Parquet、结果），默认 `./data` |
| `DB_PATH` | SQLite 文件路径，默认 `./data/eagle_eye.db` |
| `JWT_SECRET` | JWT 签名密钥（生产环境务必替换为长随机串） |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | 首次启动创建的管理员账号 |
| `TZ` | 时区，固定 `Asia/Shanghai` |
| `LOG_LEVEL` | 日志级别，默认 `INFO` |
| `SITE_ADDRESS` | 可选，公网 HTTPS 域名（Caddy） |

## Docker 部署

```bash
cp .env.example .env
docker compose -f docker/docker-compose.yml up -d --build
```

- 服务：`api`（8000 端口，含健康检查）、`scheduler`（定时任务）；共享 `../data` 卷。
- 公网 HTTPS：设置 `SITE_ADDRESS` 后使用 `docker compose -f docker/docker-compose.yml --profile https up -d`（Caddy 自动申请证书）。
- 数据目录说明：`market/daily`、`market/limit_daily`、`market/stock_meta.parquet` 等由回补/定时任务生成；备份 SQLite（`data/eagle_eye.db`）即可保留用户、运行记录与信号。
