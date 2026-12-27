# 鹰眼（eagle-eye）

A 股量化 Web 系统，按三阶段实施：

1. **信息展示模块**：近 2 年 + 当日涨停/跌停/炸板/连板数据与信息要素，盘中实时展示，Web 筛选排序。
2. **选股交易模块**：可扩展监控（监控方案、条件库、范围解析、企业微信通知）。
3. **回测验证模块**：可扩展回测（规则型策略 + A 股规则 + 买点胜率）。

- 设计文档：`docs/superpowers/specs/2026-12-26-ashare-backtest-monitor-design.md`
- 第一阶段计划：`docs/superpowers/plans/2026-12-27-phase1-info-display.md`
- 工程约定：`AGENTS.md`

## 工具链

- 后端：Python 3.12 + [uv](https://docs.astral.sh/uv/)（本机无管理员权限时：`winget install --id astral-sh.uv -e --scope user`）
- 前端：Node 26（本机由 fnm 管理，`export PATH="/c/Users/guo/AppData/Roaming/fnm/node-versions/v26.13.0/installation:$PATH"`）
- Git Bash 中 uv 路径：`export PATH="/c/Users/guo/AppData/Local/Microsoft/WinGet/Packages/astral-sh.uv_Microsoft.Winget.Source_8wekyb3d8bbwe:$PATH"`

## 开发命令

```bash
cd backend && uv sync
uv run pytest -q
uv run ruff check eagle_eye tests
uv run eagle-eye --help      # 后续任务补齐 CLI 子命令
```

前端命令在第二阶段计划中补充（`cd frontend && npm install && npm run build`）。

## 配置

复制 `.env.example` 为 `.env` 并修改 `JWT_SECRET` 等配置。数据目录默认 `./data`。
