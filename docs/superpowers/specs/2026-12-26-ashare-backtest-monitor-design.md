# 鹰眼（eagle-eye）：A 股量化系统设计

- 日期：2026-12-27
- 状态：待评审（v3：按三阶段 / 三模块重构）
- 目录：`d:\code\eagle-eye`（当前为空目录，全新项目）

## 1. 意图与为什么

做一个**个人研究 + 对外分享**的 A 股量化 Web 系统，由三个模块组成，同时作为三个实施阶段：

1. **信息展示模块**：采集并结构化 A 股市场行情与特色数据，以要素化的方式展示，支持按要素筛选、排序与检索——例如涨停、跌停、连板股票池及其市值、成交额、换手率、行业、概念等要素。
2. **选股交易模块**：以可扩展的监控能力持续发现交易信号并通知用户——"连板龙头连续三日震荡并站上 5 日线视为买点、微信通知"只是其中一个具体监控方案。
3. **回测验证模块**：以可扩展的回测能力验证策略/信号在历史数据上的有效性——"选取一只股票，回测上述买点规则近两年的胜率"只是其中一个具体回测方案。

实施上按三个阶段推进，每个阶段跑通一个模块；后一阶段建立在前一阶段的数据与框架之上。扩展性（插件 + 方案 + 条件库 + 可视化维护）从初期就做进架构：支持多种回测策略、多种选股方案、多种监控方案，策略与方案都能在网页上可视化维护与调整。

## 2. 目标 / 非目标 / 反目标

### 目标（三个阶段全部完成后）

- **信息展示**：近 2 年 + 当日的涨停、跌停、炸板、连板股票及其信息要素入库；**交易时段盘中实时展示**当日涨停/跌停/炸板/连板（定时轮询快照、页面自动刷新），收盘后入库最终数据；Web 页面可按日期、类型、板块、行业、概念、市值、成交额、换手率、连板数等筛选与排序，可看个股详情与 K 线。
- **选股交易（监控）**：可扩展的监控框架（监控方案、选股方案、条件库、目标范围解析、触发器、通知渠道，全部可视化维护）；实现"连板龙头震荡回踩 5 日线买点"监控实例，支持**盘中定时 + 收盘后**两个检查时点并发送企业微信通知。
- **回测验证**：可扩展的回测框架（规则型策略 + 策略插件、策略方案可视化维护、A 股交易规则、异步任务、结果页）；实现"单只股票近两年买点胜率"回测实例（T 日收盘确认买点，T+1 开盘买入，持有 5 个交易日收盘卖出，扣除费用后净收益 > 0 为胜）。
- **对外分享**：简单账号登录；普通用户看信息展示、看信号、跑回测；管理员额外维护方案与渠道、管理用户、手动触发任务、看数据状态。
- **免费数据**：AkShare、BaoStock、东方财富/腾讯实时接口；不依赖付费或需 token 的数据源。

### 非目标（当前三个阶段不做）

- 实盘下单、模拟盘。
- 用户提交/编写策略代码（无代码沙箱）。
- 组合/多标的回测（当前回测为单只股票）。
- 盘中高频轮询监控（`interval` 触发器，如每 5 分钟）—— 模型预留，后续阶段实现。
- 5 分钟级别数据、回测与监控（用户确认：日线优先，5 分钟后续阶段再加；数据层与回测引擎预留接口，见 8.2）。
- 北交所、新股上市初期、退市整理期的精细化交易规则。
- 普通用户保存自己的方案（方案由管理员维护；普通用户可跑回测）。
- PostgreSQL / Redis / 消息队列（单机 SQLite 够用，预留升级路径）。

### 反目标（技术上做出来也算失败）

- 把策略、选股/监控规则写死在引擎或页面里：加一种策略/条件要改引擎、API、前端多处代码。
- 方案被修改或删除后，历史回测/监控记录无法复现或无法追溯。
- 涨跌停、连板判定错误（新股无涨跌幅期、ST、不同板块比例），导致信息展示与信号失真。
- 回测忽略 A 股规则（T+1、涨跌停、100 股整数倍、佣金/印花税、停牌、复权），胜率失真。
- 直接耦合某个爬虫接口，数据源一改就整体瘫痪；没有本地缓存与校验。
- 长回测阻塞 Web 请求；定时任务因进程重启或异常静默漏跑。
- 为当前阶段引入过重的基础设施（微服务、K8s、消息队列）。

## 3. 已确认的决定与设计取舍

### 3.1 已确认的决定（用户选择）

| 决定 | 选择 |
|---|---|
| 技术路线 | 整体思路认可：FastAPI + Vue3 直接上（不走 Streamlit）；Python 数据层 + Backtrader 回测 + 插件/方案/条件树扩展模型 |
| 通知渠道 | **企业微信群机器人** webhook（免费） |
| 扩展性 | 初期即支持多回测策略、多选股方案、多监控方案；策略与方案支持**可视化维护与可视化调整** |
| 实施节奏 | 三阶段 / 三模块：信息展示 → 选股交易（监控） → 回测验证；先最小化，每个阶段可独立验收 |
| 部署环境 | 还没定 → 按 Docker 单机设计，公网访问用可选 Caddy 做 HTTPS |
| 5 分钟支持 | 日线优先，5 分钟后续阶段再加（当前三阶段只做日线） |
| 第一阶段当日数据 | **盘中实时展示**（交易时段定时轮询快照，实时更新涨停/跌停/炸板/连板；收盘后入库最终数据） |

> 说明：具体策略/监控实例的可配置属性——例如通知时点（盘中定时 / 收盘后）、买点判定阈值、退出规则与胜率口径——**不属于框架层决定**，而是各方案 `definition_json` 中的参数（管理员在网页上按方案调整）。本节只列框架与范围层面的决定；内置监控实例（7.3）与内置回测实例（8.4）的默认配置分别写在对应实例章节。

### 3.2 考虑过的方案与取舍

- **整体架构（已选）**：自建数据层（AkShare + BaoStock → Parquet/DuckDB）+ Backtrader 回测（自研 A 股规则插件）+ FastAPI + Vue3/ECharts + APScheduler + SQLite；**策略/条件/范围解析/通知渠道用插件注册表 + 方案（Scheme）表 + 通用 JSON Schema 表单/条件构建器**。
  - 优点：数据源可自由替换；新增能力 = 加一个插件模块，方案日常维护全在网页。
  - 代价：A 股规则、调度、方案与条件求值框架需要自己实现一次。
- **否决**：rqalpha / Hikyuu 作为回测内核（rqalpha 数据包绑定米筐；Hikyuu 社区小）；Streamlit 快速版（多用户与长期体验受限）；允许用户在网页写策略代码（安全成本高）；写死内置策略（不满足扩展性）。
- **各层选型**：

| 层 | 选型 | 否决的备选及原因 |
|---|---|---|
| 数据源 | AkShare（全市场快照、涨停池、概念/行业、实时、分钟）+ BaoStock（历史日线、复权基准、历史 ST/换手率/估值）+ 东财/腾讯实时接口兜底 | Tushare Pro（积分制/付费）；单一爬虫（脆弱） |
| 存储 | Parquet + DuckDB（行情只读分析）；SQLite WAL（应用数据） | PostgreSQL（当前阶段过重，预留升级）；Redis（不需要） |
| 回测内核 | Backtrader + 自研 A 股规则模块 | vectorbt（T+1/涨跌停等路径规则难建模）；Qlib（重，偏 ML）；Zipline（美股导向）；vn.py（偏期货） |
| 扩展抽象 | 插件注册表（Python 模块自动发现）+ 方案表 + 条件树 + 范围解析器 + JSON Schema 驱动前端 | 写死内置策略；通用低代码表达式引擎（过重，条件库足够） |
| 任务调度 | APScheduler + 动态方案对账（每 30 秒）+ worker 进程轮询 SQLite 任务表 | Celery/RQ（需 Redis，不必要） |
| 前端 | Vue3 + Vite + TypeScript；**Element Plus**（UI 组件库）+ **Sass + CSS 自定义属性令牌**（样式库）+ ECharts（图表）+ lucide-vue-next（图标） | React（Vue3 中文生态与 ECharts 搭配成熟）；Tailwind/UnoCSS 与 Naive UI 等见 5.9「组件库与样式库选型」 |
| 通知 | 企业微信群机器人 webhook；`NotifierPlugin` 适配器接口预留 Bark/PushPlus/Server酱 | 其他渠道后续加插件即可 |

## 4. 系统模块与阶段划分

| 阶段 | 模块 | 目标 | 核心交付 | 依赖 |
|---|---|---|---|---|
| **第一阶段** | **信息展示模块** | 跑通技术框架；涨停/跌停/连板数据与要素入库；Web 筛选排序 + 盘中实时展示 | 项目骨架（FastAPI + Vue3 + 数据层 + SQLite + Docker + 登录）；近 2 年 + 当日全市场日线与涨停/跌停/炸板/连板派生数据；信息要素宽表；盘中实时轮询与实时池；涨跌停行情页（含盘中自动刷新）、个股详情页、数据状态页 | — |
| **第二阶段** | **选股交易模块** | 可扩展监控能力 + 买点监控实例 | 监控框架（方案/条件库/范围解析/触发器[盘中定时 + 收盘后]/渠道/调度对账/可视化编辑器）；监控实例"连板龙头震荡回踩 5 日线买点"；企业微信通知；信号看板 | 第一阶段的日线、连板数据与实时快照 |
| **第三阶段** | **回测验证模块** | 可扩展回测能力 + 买点胜率回测实例 | 回测框架（规则型策略 + 策略插件、A 股规则、异步任务、结果页、策略方案可视化维护）；回测实例"单只股票近两年买点胜率"（持有 5 日收盘卖出、净收益 > 0 为胜） | 第一、二阶段的数据、条件库、范围解析与实例规则 |

三阶段共用同一套代码仓库、数据目录与扩展模型；后一阶段只新增模块，不推翻前一阶段。

## 5. 公共基础架构

### 5.1 技术栈与总体架构

```
┌──────────────────────────────────────────────────────────────────┐
│ 浏览器：Vue3 + Element Plus + ECharts（构建后由 FastAPI 托管静态） │
│  涨跌停行情 │ 个股详情 │ 监控/选股方案 │ 策略方案 │ 回测 │ 信号 │ 管理 │
└───────────────┬──────────────────────────────────────────────────┘
                │ REST / JWT
┌───────────────▼───────────────┐      ┌──────────────────────────┐
│ api 进程：FastAPI              │─────►│ SQLite (WAL)              │
│  行情查询、方案/渠道 CRUD、     │◄─────│ schemes/channels/users/   │
│  回测、信号、权限校验           │      │ jobs/runs/watchlist/...   │
└───────────────┬───────────────┘      └────────────▲─────────────┘
                │ 写入 queued 任务                   │ 读写
┌───────────────▼───────────────┐      ┌────────────┴─────────────┐
│ worker 进程：回测任务执行       │      │ scheduler 进程            │
│  Backtrader + A股规则插件       │      │  固定任务：15:10 日线更新   │
└───────────────┬───────────────┘      │           08:30 漏跑补偿   │
                │ 读写                 │  动态任务：每 30s 对账启用的 │
┌───────────────▼──────────────────────┤  选股/监控方案 → 调度执行    │
│ 行情数据：Parquet 分区 + DuckDB 只读  │  选股 → 自选池               │
│  daily/ limit_daily/ meta/ concepts  │  监控 → 信号 → 通知          │
└───────────────▲──────────────────────┴────────────▲─────────────┘
                │ 采集/清洗/重试                     │
┌───────────────┴────────────────────────────────────┴─────────────┐
│ 插件层：ConditionPlugin │ ScopeResolverPlugin │ StrategyPlugin │   │
│         NotifierPlugin                                            │
│ 数据源适配器：AkShare / BaoStock / 东财·腾讯实时                   │
└──────────────────────────────────────────────────────────────────┘
```

- **单一 Docker 镜像**：构建前端静态资源 + 后端 Python 包；compose 起三个服务 `api`、`worker`、`scheduler`（同一镜像不同启动命令），共享 `data/` 卷和 SQLite 文件。开发时可用一条命令在同一进程内启动。
- **FastAPI 直接托管前端静态文件**（`frontend/dist`），不引入 nginx；非 `/api` 的 GET 路由回退到 `index.html`（SPA history 路由），`/api/*` 未知路径返回 JSON 错误信封（见 5.11.9）。若需**公网访问**，compose 提供可选的 `caddy` 服务（profile 开关，`SITE_ADDRESS` 环境变量，自动 HTTPS）；内网/VPN 访问时不启用，直接 HTTP。
- 时区统一 `Asia/Shanghai`。

### 5.2 扩展模型：插件、方案（Scheme）、条件库与范围解析

核心思想：**"能做什么"由代码插件定义，"怎么做、用哪套参数"由网页上维护的"方案"定义**。新增能力 = 加一个插件模块（后端自动发现注册，前端表单/条件构建器自动适配）；日常使用 = 在网页上增删改、启停、复制、调参数、试跑预览。

**三类方案**（统一存 `schemes` 表，`kind` 区分）：

| kind | 名称 | 定义内容（`definition_json`） | 所属阶段 | 谁维护 |
|---|---|---|---|---|
| `monitor` | 监控方案 | 触发器 `trigger` + 监控范围 `scope`（范围解析器）+ 条件树 `conditions` + 通知渠道 `channels` + 通知策略（如周期内只提醒一次） | 第二阶段 | 管理员 |
| `screener` | 选股方案 | 截面条件树 `conditions` + 执行时间 `schedule` + `watch_days`（入选后自选池跟踪天数） | 第二阶段 | 管理员 |
| `strategy` | 回测策略方案 | 规则型策略：范围解析器 `scope` + 入场条件树 `entry` + 退出规则 `exit` + 默认资金/费用；或代码策略插件 `plugin_id` + 参数 `params` | 第三阶段 | 管理员；普通用户跑回测时可临时调参 |

- 所有运行（选股、监控、回测）都记录**定义快照**（`definition_snapshot_json` / `params_json`），之后方案被修改或删除，历史结果仍可复现与追溯。
- 方案支持复制（clone）、启停（`enabled`）；删除为软删除（`deleted_at`），历史运行保留；名称同 kind 内唯一。
- 后端做完整校验（插件/条件/解析器存在、参数符合 Pydantic 模型、条件树结构合法、渠道/范围引用有效），错误按字段返回给前端表单。

**插件类型**（`eagle_eye/plugins/`，`pkgutil` 自动发现，启动时校验 id 唯一、schema 可序列化）：

1. **`ConditionPlugin`（条件插件，`plugins/conditions/`）**
   - 元数据：`id, name, description, category, scope("daily_series"|"cross_section"|"quote"), params_model`。
   - 求值接口：
     - `daily_series`（个股日线时序，用于监控与规则型策略）：输入某只股票截至检查日的日线序列（含派生特征），返回布尔结果 + 展示指标（写入信号/候选/交易记录）；
     - `cross_section`（全市场截面，用于选股方案与范围解析）：输入目标交易日全市场特征表，返回每只股票的布尔结果 + 展示指标；
     - `quote`（实时快照，盘中触发预留）：输入单只股票实时行情上下文，返回布尔结果 + 展示指标。
   - **条件树结构**（统一求值器，选股/监控/策略共用）：
     ```json
     {"logic": "AND", "children": [
       {"type": "consolidation_days", "params": {"days": 3, "max_amplitude_pct": 5.0, "max_change_pct": 3.0, "max_cum_change_pct": 5.0}},
       {"type": "ma_support", "params": {"ma_period": 5, "tolerance_pct": 0.5, "require_low_hold": true}},
       {"logic": "OR", "children": [ ... ]}
     ]}
     ```
     `logic` 为 `AND`/`OR`，`children` 可嵌套分组；求值器递归组合并收集各条件的展示值。
   - 条件目录（详见 7.2、8.3）。
2. **`ScopeResolverPlugin`（范围解析器，`plugins/scopes/`）**：根据交易日解析"要监控/回测哪些股票"。
   - 元数据：`id, name, description, params_model`；`resolve(as_of_date, params, ctx) -> list[Target{symbol, name, metrics}]`。
   - 内置（第二阶段）：`top_consecutive_boards`（连板数排名前 N）、`fixed_symbols`（固定标的）、`watchlist`（引用某个选股方案的自选池）、`all_a`（全市场，可选）。
   - 第三阶段回测时用**同一解析器的历史回放**（`resolve_history(symbol, start, end, params)` 或逐日调用 `resolve`），保证回测与实盘口径一致。
3. **`StrategyPlugin`（代码策略插件，`plugins/strategies/`）**
   - 元数据：`id, name, description, supported_frequencies(["1d"]/["1d","5m"])`；`params_model`；`build_strategy(params) -> bt.Strategy` 子类（只写信号逻辑，费用/T+1/涨跌停/100 股由规则模块统一处理）。
   - 第三阶段提供接口与一个简单示例插件（如 `sma_cross`）验证扩展机制；实例回测用规则型策略，不依赖插件。
4. **`NotifierPlugin`（通知插件，`plugins/notifiers/`）**
   - 元数据：`id, name, config_model`；`send(config, title, markdown) -> Result`。渠道是插件的**实例**（`channels` 表），监控方案引用渠道 id。当前实现 `wecom`。

**新增能力的步骤**（不需要改 API、调度器、前端代码）：

| 要新增 | 做法 |
|---|---|
| 选股/监控/策略条件 | `plugins/conditions/.../xxx.py` 写 `ConditionPlugin` 子类并注册；重启后条件构建器自动出现 |
| 监控/回测标的范围 | `plugins/scopes/xxx.py` 写 `ScopeResolverPlugin` 子类并注册 |
| 回测策略类型（代码） | `plugins/strategies/xxx.py` 写 `StrategyPlugin` 子类并注册；前端按 `params_model` 生成参数表单 |
| 通知渠道 | `plugins/notifiers/xxx.py` 写 `NotifierPlugin` 子类并注册；渠道类型可选 |

**可视化维护**：监控方案、选股方案、策略方案、通知渠道全部在网页上 CRUD、启停、复制、调参数、试跑/预览；条件树用可视化构建器（AND/OR 分组、从条件目录按类别添加条件、参数表单自动生成）。

### 5.3 数据层（`eagle_eye.core.data`）

**内部标的格式**：`600000.SH`、`000001.SZ`、`830799.BJ`；适配器边界做格式转换（BaoStock 用 `sh.600000`，东财用 `1.600000`/`0.000001`，腾讯用 `sh600000`）。

**数据文件布局**（`DATA_DIR` 下）：

| 路径 | 内容 |
|---|---|
| `market/daily/year=YYYY/part.parquet` | 全市场日线（未复权价格）：`symbol, trade_date, open, high, low, close, pre_close, volume, amount, adj_factor, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq, is_st, trade_status, name, list_days` |
| `market/limit_daily/year=YYYY/part.parquet` | 涨跌停/连板要素宽表（第一阶段核心展示表，含 6.2/6.3 的全部要素）：`symbol, trade_date, name, board, is_st, list_days, close, pct_chg, open, high, low, pre_close, amplitude, volume, amount, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq, industry, limit_status, consecutive_boards, limit_up_price, limit_down_price, zt_count_10d, seal_amount, first_seal_time, last_seal_time, open_times, zt_stat` |
| `market/stock_meta.parquet` | 最新元数据：`symbol, name, board, list_date, industry, is_st, updated_at` |
| `market/stock_concepts.parquet` | 股票-概念映射：`symbol, concept`（当前分类，非历史时点） |
| `market/share_capital.parquet` | 股本变动历史：`symbol, change_date, total_shares, float_shares`（用于推算历史市值，实现时验证数据源） |
| `market/index/{symbol}.parquet` | 基准指数日线（默认 `000300.SH` 沪深 300） |
| `market/min5/{symbol}.parquet` | 单股 5 分钟（预留，按需拉取并缓存） |
| `market/calendar.parquet` | 交易日历 `trade_date`（AkShare `tool_trade_date_hist_sina`，每年更新） |
| `results/{job_id}/` | 回测结果：`equity.parquet`、`trades.json` |
| `raw/` | 原始快照归档（可选，便于排查） |

**复权因子**（关键设计）：

- 约定 `adj_factor` 为**后复权因子**：`后复权价 = 未复权价 × adj_factor`。后复权历史值稳定，不会因未来分红而回溯变化，适合回测（避免前复权的前视偏差）。
- **历史回补**：BaoStock 同一区间分别取 `adjustflag="3"`（不复权）和 `adjustflag="1"`（后复权），`adj_factor = 后复权收盘 / 未复权收盘`（保留 6 位小数）。
- **每日增量**（东财全市场快照，一次请求拿到全部股票）：
  - 正常日：`adj_factor_today = adj_factor_prev`；
  - 除权除息日识别：若快照的"昨收"与本地上一交易日未复权收盘不一致（差值 > 0.005），按连续公式：
    `adj_factor_today = adj_factor_prev × 本地上一交易日收盘 / 快照昨收`；历史因子不变。
- 任何时点可按需换算：`前复权价 = 未复权价 × adj_factor / adj_factor_latest`。收益比率对复权归一化方式不敏感。
- `pre_close` 取交易所口径的昨收/除权参考价（BaoStock `preclose` 字段、东财快照"昨收"）：除权除息日它与上一交易日未复权收盘不同，同时用于除权识别、涨跌停价与涨跌幅计算。
- 实现时用 BaoStock 后复权数据抽样核对增量公式。

**采集流程**：

1. **首次回补（CLI，可断点续跑）**：`python -m eagle_eye.cli backfill --start <日期>`（默认今天往前 2 年）。遍历股票列表（BaoStock `query_all_stock` / `query_stock_basic`），逐只拉日线（不复权 + 后复权），写入 Parquet；同时写入 BaoStock 日线字段 `turn`（换手率）、`isST`（是否 ST）、`tradestatus`（交易状态）、`pctChg`、`peTTM`、`pbMRQ`；`volume_ratio` 按 `volume / 前 5 个交易日均量` 近似计算；`total_mv/circ_mv` 用 `close × 股本` 推算（股本来自股本变动历史，缺失则留空）；同时回补基准指数与交易日历。约 5000 只 × 2 请求，耗时较长（小时级），后台运行，进度记入 SQLite，网页"数据状态"可见。回补完成后批量计算涨停/跌停/连板派生数据（见 6.2、6.4）。
2. **每日增量（15:10）**：AkShare `stock_zh_a_spot_em()` 全市场快照 → 追加当日未复权日线（含 `pre_close`、成交量、成交额，以及快照字段 `name, is_st, turnover_rate, volume_ratio, total_mv, circ_mv, pe_ttm, pb_mrq`）→ 按复权公式更新 `adj_factor` → 派生当日涨停/跌停/炸板/连板数据 → 拉取东财涨停池/跌停池/炸板池 enrich（封板资金、封板时间、炸板次数、涨停统计等）并交叉校验连板数 → 更新 `stock_meta`（名称、ST、行业）。失败时 15:40、16:10、17:10 重试；每次运行记录状态。
3. **元数据/概念/行业/日历刷新（每日 17:30）**：股票基本信息（BaoStock `query_stock_basic` / AkShare 股票列表：新股、更名、退市、`list_date`、板块）合并进 `stock_meta.parquet`（新增股票必须写入 `list_date`，否则新股无涨跌幅期识别失效）；东财概念板块与成分股 → `stock_concepts.parquet`；行业板块/个股行业 → `stock_meta.parquet`；交易日历不足未来 30 天时自动拉取更新。各步骤独立容错，失败重试；失败不影响当日核心数据。
4. **股本变动（每周五 17:40）**：AkShare 股本变动历史 → `share_capital.parquet`（默认只为尚无股本数据的股票增量拉取，全量可用 CLI 手动触发）；失败不影响核心数据。
5. **5 分钟历史（后续阶段预留，按需）**：BaoStock `query_history_k_data_plus(frequency="5", adjustflag="3")` + AkShare `stock_zh_a_hist_min_em(period="5", adjust="")`，去重合并缓存。
6. **盘中实时快照（交易时段）**：交易日 09:25–11:35、12:55–15:05 每 30 秒拉一次全市场快照（东财），计算实时涨停/跌停/炸板/连板（实时口径见 6.2），连同数据时间写入 SQLite `realtime_pool`（只保留最新一条）；15:10 日线更新完成后以收盘最终数据为准。

**数据质量与容错**：

- 所有外部请求：超时 10s、指数退避重试 3 次、AkShare/BaoStock 调用加节流。
- 校验：行数完整性（快照股票数 ≥ 阈值）、OHLC 关系（low ≤ open/close ≤ high）、价格 > 0、当日日期等于交易日、涨跌停家数合理性（与涨停池交叉核对）。
- DuckDB 以只读方式查询 Parquet（`read_parquet` glob），不维护持久数据库文件。
- 每日更新日志写入 `data_update_logs`（日期、状态、各步骤结果、错误），数据状态页可见。

### 5.4 调度与任务（`eagle_eye.scheduler`）

**固定任务（scheduler 进程，Asia/Shanghai，交易日判断用交易日历）**：

| 任务 | 时间 | 动作 |
|---|---|---|
| 日线更新 | 15:10，失败重试 15:40 / 16:10 / 17:10 | 见 5.3 每日增量；记录状态 |
| 元数据/概念/行业/日历刷新 | 交易日 17:30（失败重试 18:00） | 见 5.3 第 3 条；执行前取 `market_writer` 锁 |
| 股本变动刷新 | 每周五 17:40（失败重试 18:10） | 见 5.3 第 4 条；执行前取 `market_writer` 锁 |
| 盘中实时轮询 | 交易日 09:25–11:35、12:55–15:05 每 30 秒 | 全市场快照 → 实时涨停/跌停/炸板/连板 → 写 `realtime_pool`；非交易时段不运行 |
| 漏跑补偿 | scheduler 启动时 + 交易日 08:30 | 找出"自上次成功更新以来"**所有缺失的交易日**，按时间顺序逐日处理（幂等，可续跑）：日线缺失 → 用历史接口（BaoStock/AkShare 逐只）补该交易日日线并重算派生数据；随后补跑漏掉的选股/监控方案（`run_date` 为历史日期，标 `late`）。9:25 前未完成则在网页"数据状态"展示缺口与进度 |

**动态任务（方案对账）**：

- scheduler 每 30 秒读取 `schemes` 表，把启用的 `screener` / `monitor` 方案与 APScheduler 中的 job 对账：新增、移除、时间变化则重排（job id：`screener:{id}`、`monitor:{id}`）；`coalesce=True`、`max_instances=1`、`misfire_grace_time` 按任务类型设置。网页上启停/改时间/改条件后最多 30 秒生效，不需要重启。
- 选股/监控的 eod 任务执行前检查当日日线是否就绪（最新交易日 = 今日）；未就绪则每 5 分钟重试直到 17:30，仍不就绪记失败（网页可见）。
- 监控 eod 任务的漏跑补偿：scheduler 启动时或补偿任务发现某启用监控方案在最近已完成交易日没有成功记录且当日数据已就绪 → 补跑一次，`run_type=late`，通知消息标注"补发（原定 YYYY-MM-DD HH:MM）"。

**作业请求与写锁**：

- scheduler 每 5 秒轮询 `job_requests`（`queued`）并串行执行（API 手动触发的日线更新/回补只入队）；所有写 Parquet 的任务（定时更新、补跑、刷新、回补、请求任务）执行前先获取 `market_writer` 锁，拿不到则定时任务跳过等下一轮、请求任务保持 `queued`（见 5.11.1）。

**回测 worker**：

- `worker` 进程每 1 秒轮询一条 `queued` 回测任务，置 `running` → 执行 → 写结果文件与 `done`；异常写 `failed` + 错误信息。一次跑一个任务。

### 5.5 通知渠道（`eagle_eye.core.notify`）

- `NotifierPlugin` 实例存 `channels` 表：`name, plugin_id, config_json, enabled`。
- 当前实现 `wecom`：企业微信群机器人 webhook，`POST {"msgtype":"markdown","markdown":{"content": ...}}`；超 4096 字节拆条；超时 10s；失败重试 3 次。
- 消息由监控方案名、时间、每只命中股票的展示字段通用渲染。
- 每次发送写入 `notifications`（signal_id、channel_id、内容、状态、错误）；一个监控方案可绑定多个渠道，各渠道独立重试与记录。
- 渠道配置在网页维护（admin）；接口返回时 webhook 等敏感字段脱敏；提供"测试发送"。
- 通知失败无法再推送，只能网页查看失败记录。

### 5.6 用户与权限（`eagle_eye.api.auth`）

- 角色：`admin`、`user`。
- 首次启动从环境变量 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 创建管理员（或 CLI `create-admin`）；管理员在网页创建/停用普通用户、重置密码。
- 登录：`POST /api/auth/login` → JWT（HS256，`JWT_SECRET` 环境变量，7 天过期），前端存 `localStorage`，请求头 `Authorization: Bearer`；密码用 bcrypt/argon2 哈希。
- 权限：
  - 普通用户：查看信息展示模块所有页面；查看监控/选股/策略方案；提交回测（可临时调参）；查看**自己的**回测记录；查看信号/自选池/运行状态。
  - 管理员：额外可看全部回测；维护所有方案与通知渠道；管理用户；手动触发数据更新/选股/监控/回测；查看数据状态。

### 5.7 部署与配置

- 单一 Docker 镜像 + docker-compose：`api`、`worker`、`scheduler` 三个服务共享 `data/` 卷与 SQLite；可选 `caddy` profile 做 HTTPS。
- 环境变量（`.env`）：`DATA_DIR`、`DB_PATH`、`JWT_SECRET`、`ADMIN_USERNAME`、`ADMIN_PASSWORD`、`TZ=Asia/Shanghai`、`SITE_ADDRESS`（可选 Caddy）。
- compose 中 `api`、`scheduler` 设 `restart: unless-stopped`；`api` 配 healthcheck（`GET /api/health`）；镜像构建阶段 `uv sync --no-dev`，运行命令用 `uv run --no-sync ...`，避免容器每次启动重新同步依赖。
- 提供 `.env.example` 与启动说明。

### 5.8 存储与数据库职责

系统使用三类存储，职责边界明确：**Parquet 行情仓库**（行情数据的唯一真相源）、**DuckDB 查询引擎**（只读分析，不落盘）、**SQLite 应用数据库**（可变业务状态与运行记录），外加回测结果文件目录。Redis / PostgreSQL 当前不使用，为后续扩展预留。

| 存储 | 形态与位置 | 存什么 | 谁写 | 谁读 | 可否重建 | 特点与边界 |
|---|---|---|---|---|---|---|
| **Parquet 行情仓库** | `DATA_DIR/market/**` 下按年分区的 `.parquet` 文件 | 外部采集与派生的行情数据：全市场日线 `daily`、涨跌停/连板要素宽表 `limit_daily`、元数据 `stock_meta`、概念映射 `stock_concepts`、股本历史 `share_capital`、基准指数 `index`、交易日历 `calendar`、预留 `min5` | 仅单写者：CLI（`backfill`）与 scheduler 进程（每日增量、概念/行业刷新、股本刷新、漏跑补偿）；API 进程**不写** | API（经 DuckDB）、派生计算、回补/更新流程、scheduler | 可以：从数据源重新回补 + 派生计算重建 | 事实表/宽表；追加为主、按 `(symbol, trade_date)` 幂等去重、临时文件原子替换写；无事务；文件即数据，便于备份、迁移与离线分析 |
| **DuckDB** | 进程内嵌入式查询引擎，不产生持久数据库文件（内存连接 + `read_parquet` glob） | 不存数据 | 不写 | API 查询层、`MarketStore` 的查询方法 | — | 只读分析：跨 Parquet 文件过滤、排序、分页、关联（`limit_daily` ⋈ `stock_concepts`/`stock_meta`）、K 线复权换算；不承担写入、事务与状态存储 |
| **SQLite 应用数据库** | `DB_PATH`（默认 `data/eagle_eye.db`），WAL 模式 | 可变业务状态与运行记录：用户、方案、渠道、自选/监控名单、选股/监控运行记录、信号、通知、回测任务、数据更新日志、盘中实时池、设置、任务进度 | api（用户/方案/渠道/回测任务提交）、scheduler（更新日志、实时池、方案运行、信号、通知）、worker（回测任务状态） | api、scheduler、worker | 不可重建：属于业务与运维记录，必须备份 | 事务型；WAL + `busy_timeout=5000` 支持多进程短事务并发；只存小体量状态与 JSON，不存行情明细；不做复杂分析查询 |
| **回测结果文件** | `DATA_DIR/results/{job_id}/` | 回测净值曲线 `equity.parquet`、成交明细 `trades.json`（第三阶段） | 仅 worker 进程 | API（读取并返回前端） | 可由回测任务重跑重建（依赖 `backtest_jobs` 中保存的参数快照） | 与 `backtest_jobs` 通过 `job_id` 关联；备份 SQLite 时一并备份 |

**数据流与写入边界**：

- 行情数据只走一条写路径：`数据源适配器 → backfill / updater / derived → Parquet`；API 永远只读 Parquet，避免多进程写同一 Parquet 文件的竞争。手动触发的更新/回补由 API 写入 `job_requests` 入队，由 scheduler 持 `market_writer` 锁执行（5.11.1），API 进程不直接跑写任务。所有查询（筛选、排序、分页、汇总、K 线）在 DuckDB 内完成。
- 盘中实时池走 SQLite：`scheduler 盘中轮询 → realtime_pool（单行覆盖）→ API 读取`；15:10 日线更新完成后以 Parquet 中的收盘派生结果为准。
- 应用状态全部走 SQLite：`api / scheduler / worker` 各自在短事务中写入；跨进程并发依赖 WAL + `busy_timeout`，不设长事务。
- 备份策略：备份 `DB_PATH`（SQLite）与 `DATA_DIR/results/`；Parquet 行情仓库可重建，按需备份。
- 后续扩展：多用户/高并发时把 SQLite 换 PostgreSQL、把回测/方案任务队列换 Redis + RQ/Celery；Parquet 与 DuckDB 的职责不变。

**SQLite 表清单**（按阶段启用；`users`、`data_update_logs`、`realtime_pool`、`app_settings`、`job_progress` 属第一阶段；`schemes`、`channels`、`watchlist`、`screening_runs`、`monitor_runs`、`signals`、`notifications` 属第二阶段；`backtest_jobs` 属第三阶段）：

- `users(id, username, password_hash, role, is_active, created_at)`
- `schemes(id, kind, name, description, plugin_id, definition_json, enabled, deleted_at, created_by, created_at, updated_at)`
- `channels(id, name, plugin_id, config_json, enabled, created_at, updated_at)`
- `watchlist(id, owner_kind[screener|monitor], owner_id, symbol, name, selected_date, expires_at, status, metrics_json, created_at, updated_at)` + 唯一索引 `(owner_kind, owner_id, symbol)`
- `screening_runs(id, scheme_id, definition_snapshot_json, run_date, candidates_json, status, error, created_at)`
- `monitor_runs(id, monitor_scheme_id, definition_snapshot_json, run_date, run_type[auto|manual|preview|late], status, checked_count, hit_count, error, started_at, finished_at)`
- `signals(id, monitor_scheme_id, scheme_name, symbol, name, signal_date, payload_json, message, created_at)` + 唯一索引 `(monitor_scheme_id, symbol, signal_date)`
- `notifications(id, signal_id, channel_id, message, status, error, created_at)`
- `backtest_jobs(id, user_id, scheme_id, strategy_id, symbol, frequency, start_date, end_date, params_json, initial_cash, fee_json, status, error, created_at, started_at, finished_at)`
- `data_update_logs(id, run_date, run_type, status, detail_json, error, started_at, finished_at)`
- `realtime_pool(id, trade_date, updated_at, rows_json)`（盘中最新实时池，单行覆盖）
- `job_locks(name, owner, acquired_at, expires_at)`（`market_writer` 单写锁）
- `job_requests(id, job_type, params_json, status, requested_by, attempts, error, created_at, started_at, finished_at)`（手动触发的作业请求）
- `schema_migrations(version, applied_at)`（迁移版本记录）
- `app_settings(key, value_json, updated_at)`
- `job_progress(key, value_json, updated_at)`（回补进度等）

SQLite 连接开启 `journal_mode=WAL`、`busy_timeout=5000`；迁移用 `eagle_eye/migrations/` 轻量版本化迁移（见 5.11.4），不做 Alembic。

### 5.9 UI 视觉与交互风格

**设计概念：「盘面档案」**——从 A 股交易现场的**行情纸带**、**涨停梯队板**与**交易台账**取材。信息优先、密度适中、克制安静；唯一的高识别度元素是「连板梯队」阶梯板，其余页面围绕数据本身组织，不做通用的"圆角卡片 + 柔和阴影"模板，也不做霓虹暗黑终端。默认浅色（纸），深色（夜盘）为独立选色而非反色。

**设计原则**：

- 数据是主角：图表与表格占满可用空间，装饰性图形、渐变、插画一律不用。
- 红涨绿跌是 A 股语汇，但**从不只靠颜色传意**：所有涨跌数值带符号与箭头（`+2.31% ▲`、`−1.05% ▼`），状态配图标 + 文字。
- 密度有层次：表格紧凑（36px 行高），页面区块之间留白充足；用细线与表面分区，不用"每块一张卡"。
- 记忆点只花在一处：连板梯队；其他组件保持安静、一致、可预期。
- 动效只回应操作或提示变化（数据刷新、抽屉展开），尊重 `prefers-reduced-motion`。

#### 组件库与样式库选型

| 职责 | 选型 | 版本下限 | 用法边界 |
|---|---|---|---|
| **UI 组件库** | **Element Plus** | ≥ 2.8 | 只用于**交互控件**：按钮、输入框、数字输入、选择器、日期选择、标签页、抽屉、弹窗、消息提示、分页、开关、骨架屏、表单校验；主题通过 CSS 变量覆盖映射到 5.9 令牌 |
| **样式库** | **Sass（SCSS）+ CSS 自定义属性（设计令牌）+ Vue SFC `scoped` 样式** | sass ≥ 1.77 | 令牌是颜色/字号/间距/圆角/断点的唯一来源；组件样式写在 SFC `scoped` 中；SCSS 只用于 mixin（断点、省略、焦点环）与嵌套，不用 Tailwind / UnoCSS |
| **图表** | **ECharts 5**（按需引入） | ≥ 5.5 | K 线、净值/回撤、成交量；主题从 CSS 变量读取；只用 `echarts/core` + 需要的图表与组件 |
| **图标** | **lucide-vue-next**（+ Element Plus 内置图标） | — | 统一 1.5px 线宽，16/20px；导航、状态、操作图标用 lucide，表单内部图标沿用 Element Plus |
| **日期** | dayjs | — | 日期格式化与区间计算（Element Plus 已依赖） |
| **状态 / 路由 / 请求** | Pinia / Vue Router / axios | — | 已有选型；路由懒加载各页面 |
| **字体** | 自托管 HarmonyOS Sans SC 子集 + JetBrains Mono 子集 | — | 手机端中文回退系统字体，只加载数字子集 |
| **构建** | Vite + TypeScript（strict）；`unplugin-vue-components` + `unplugin-auto-import` | — | Element Plus 与自定义组件按需自动导入 |

**自研组件边界**（不直接用 Element Plus 的对应组件）：

- 数据展示主体全部自研：`StockTable`（桌面表格）/`StockCard`（移动端卡片）、`LimitLadder`（连板梯队）、`KLineChart`/`EChartBase`（统一封装 ResizeObserver、主题、销毁）、`MetricStat`（指标大数）、`ModeBadge`、`FilterSheet`（移动端底部筛选）、`EmptyState`、`ErrorNotice`；第二阶段的**条件树构建器**也自研。
- 明确不用：`el-table`（密度、排序、卡片切换、阶梯徽标不匹配）、`el-card`（避免模板化卡片风）、`el-menu`（自研导航 + 行情纸带 + 移动端底部 Tab）、`el-alert`（用 `ErrorNotice`）。

**样式分层与文件结构**：

```
frontend/src/styles/
  tokens.css        # 设计令牌：浅/深色 CSS 变量（颜色、字号、间距、圆角、阴影、动效）
  base.css          # 最小 reset、字体、焦点环、滚动条、数字等宽
  element.scss      # Element Plus 变量映射（--el-color-primary 等 → 令牌）与必要覆盖
  mixins.scss       # 断点（SCSS 变量）、省略、数字列、焦点环 mixin
  echarts-theme.ts  # 从 CSS 变量生成 ECharts 主题（读取 getComputedStyle）
frontend/src/components/
  base/             # AppShell、MobileTabBar、ModeBadge、MetricStat、EmptyState、ErrorNotice
  market/           # StockTable、StockCard、LimitLadder、FilterSheet、KLineChart
  charts/           # EChartBase.vue
frontend/src/composables/  # useBreakpoint、useTheme
```

- 间距刻度令牌：`4 / 8 / 12 / 16 / 24 / 32 / 48`；圆角令牌：`2 / 4 / 8 / 0`；动效时长：`150ms`（控件反馈）/ `200ms`（抽屉、弹层），缓动 `ease-out`；阴影令牌只给浮层。
- 深浅主题：`<html>` 同时设置 `data-theme="dark"` 与 `class="dark"`（前者驱动自研令牌，后者驱动 Element Plus 暗色变量）；Element Plus 暗色变量文件作为兜底，颜色值以 5.9 令牌为准。
- 规则：组件库默认外观不作为视觉基线（只当交互控件用）；不引入第二套主题系统（不做 Tailwind 配置主题或 JS 主题对象）；新增组件先查令牌，令牌没有的再补令牌，不在组件里写散落色值。

**否决的备选及原因**：

| 备选 | 否决原因 |
|---|---|
| **Naive UI** | 主题是 JS 对象而非 CSS 变量，难与自研令牌、ECharts 主题共用一份来源；中文企业级控件生态比 Element Plus 小 |
| **Ant Design Vue** | 体量大、Ant 视觉烙印重，与「盘面档案」风格冲突；维护节奏慢于 Element Plus |
| **Vuetify 3** | Material Design 视觉与设计概念冲突 |
| **shadcn-vue / Reka UI（无样式）+ Tailwind** | 自由度最高，但日期选择、表单校验、分页、抽屉等都要自己造，MVP 成本过高；Tailwind preflight 与组件库样式冲突 |
| **Tailwind CSS / UnoCSS** | 与"令牌 + scoped 组件样式"两套语言并行，容易散落任意值；数据密集型页面大多为自研组件，原子类收益有限。后续若需要可单独引入 UnoCSS，不影响令牌体系 |

#### 色彩令牌

| 角色 | 浅色 | 深色 | 用途 |
|---|---|---|---|
| 页面底 `plane` | `#F4F6F9` | `#0E1116` | 页面背景 |
| 表面 `surface` | `#FFFFFF` | `#161B22` | 表格、面板、图表底 |
| 主文字 `ink` | `#14181F` | `#E8ECF2` | 正文、数值、标题 |
| 次要文字 `ink-2` | `#5B6472` | `#94A0B0` | 表头、轴刻度、说明、占位 |
| 细线 `hairline` | `#E3E7ED` | `#2A323D` | 分隔线、表格行线、网格线 |
| 主色 `primary`（靛） | `#1F4FD8` | `#6E93FF` | 链接、主按钮、选中态、焦点环 |
| 涨 `up` | `#D8342B` | `#F05A50` | 涨/涨停/阳线/买入标记 |
| 跌 `down` | `#0B7D55` | `#2FB88A` | 跌/跌停/阴线/卖出标记 |
| 炸板/提示 `amber` | `#9A6700` | `#E0A030` | 炸板、警示标签、待处理提示 |
| 涨柔和底 / 跌柔和底 | `rgba(216,52,43,.08)` / `rgba(11,125,85,.08)` | `rgba(240,90,80,.14)` / `rgba(47,184,138,.14)` | 标签底、行高亮、梯队色阶底 |

- 涨红 `#D8342B` 与跌绿 `#0B7D55`（浅色）/ `#F05A50` 与 `#2FB88A`（深色）已用配色校验脚本验证：对比度、色相与红绿色盲分离度均通过（浅色 CVD ΔE 8.3，深色 7.7 落在需辅助编码的区间，因此涨跌一律同时带符号/箭头/文字）；浅色跌绿由 `#0E8A5F` 调深到 `#0B7D55` 以满足正文 4.5:1。
- **图表系列色**（分类色，独立于涨跌语义色，按固定槽位顺序取用、不循环、不随筛选换色）：浅色 `#257de0` 蓝、`#f47230` 橙、`#00b894` 青、`#f2a600` 黄；深色 `#338ced`、`#e76624`、`#00a888`、`#d28e05`。四槽在浅/深表面均通过色盲与正常视觉分离度校验；浅色下橙/青/黄对比度低于 3:1，使用它们时必须配直接标注、图例或数据表视图。超过 4 个系列归入"其他"或分面，不生成新色。
- **状态色**（固定，不复用为系列色，始终图标 + 文字）：成功 `#0aac23`、警告 `#fbb315`、严重 `#f18a59`、失败 `#dc3c3d`。
- 图表禁用双 Y 轴；序数（如连板数）用单一色相由浅到深的色阶；发散用双色 + 中性灰中点；文字始终用文字令牌，不用系列色。

#### 字体与数字

- **中文/界面**：`HarmonyOS Sans SC`（自托管 woff2 子集），回退 `PingFang SC`、`Microsoft YaHei`、`Noto Sans SC`、`system-ui`、`sans-serif`。
- **数字/代码/价格**：`JetBrains Mono`（等宽，`font-variant-numeric: tabular-nums`）用于表格数字列、轴刻度、股票代码、K 线标注、时间戳；大号指标数字用界面字体比例数字。
- **字阶**（字号/行高）：12/16 表头与辅助信息；13/18 表格正文；14/22 正文；16/24 区块标题；20/28 页面标题；28/34 指标大数。中文字重只用 400 / 500 / 600。
- **数字格式**：价格 2 位小数；涨跌幅带符号 2 位小数（`+2.31%` / `−1.05%`）；大数用 亿/万 单位保留 2 位；成交额、市值、成交量列右对齐。

#### 布局与组件

- **响应式**：桌面设计基准 1440px；≥1280 完整桌面布局，1024–1279 紧凑桌面，<1024 进入平板/手机布局（详见下节「移动端适配」）。
- **全局导航 56px**：左侧"鹰眼"字标 + 模块入口（涨跌停行情、信号、回测、管理）；右侧当前用户、深浅色切换、退出。手机端改为顶部 48px 栏 + 底部 Tab 栏（见「移动端适配」）。
- **行情纸带 32px**（所有页面顶部，导航下方）：最新交易日、模式徽标（`盘中实时 · 14:45:12` 绿点 / `收盘最终` 灰点）、涨停/跌停/连板家数、最高连板（如 `5板 某某股份`）。它是整个系统的"市场脉搏"，也是盘中实时状态的全局提示。手机端压成单行可横滑。
- **内容区**：最大宽度 1600px，左右 24px 留白，12 列栅格、16px 间距；筛选栏在表格上方 sticky，可换行；页面标题 20px，右侧放主操作。
- **形状体系**：标签/徽标圆角 2px；按钮/输入框 4px；抽屉/弹窗/下拉 8px；表格、面板、图表 0 圆角。阴影只用于浮层（下拉、抽屉、弹窗），平面内容不用阴影。
- **表格**：行高 36px，表头 12px 次要文字 + 底部细线并 sticky；文本左对齐、数字右对齐；hover 浅底；1px 行线，不用斑马纹；连板数用"阶梯刻度"（2–7 格涨红小块）+ 数字；概念用 2px 圆角描边标签（最多显示 3 个 + `+N`）；涨跌幅带符号与箭头；状态列用图标 + 文字 + 色。手机端（<768px）切换为股票卡片列表。
- **标志性组件「连板梯队」**（`/limit` 连板 Tab 的主视觉）：按连板数分列（如 5板 → 2板），列高与左侧刻度条随连板数递增，底色取涨红 8%–24% 同色阶（序数编码）；每只股票是一个芯片：名称、代码、封板资金、首次封板时间、行业；点击芯片进入个股详情；空档显示"暂无"。其余页面不重复使用该组件，保持克制。手机端改为按连板数纵向分段，芯片自动换行。

#### 移动端适配

**场景判断**：手机端主要用于**看**——从企业微信通知点进来查信号、盘中快速看涨跌停与连板梯队、看个股 K 线与回测结果；方案编辑器（条件树、范围、渠道配置）是低频复杂操作，以桌面为主。因此移动端策略是：**核心查看页与回测提交页完整适配；管理类编辑器在手机端只读并提示到电脑端编辑**。

**断点**：

| 断点 | 宽度 | 布局 |
|---|---|---|
| `xl` | ≥1440 | 桌面完整布局（设计基准） |
| `lg` | 1280–1439 | 桌面紧凑：筛选栏可折叠、隐藏次要列 |
| `md` | 1024–1279 | 紧凑桌面：筛选进抽屉、次要列默认隐藏、表格可横向滚动 |
| `sm` | 768–1023 | 平板：顶部导航 + 抽屉菜单；表格切换为卡片列表 |
| `xs` | <768（设计基准 390×844） | 手机：底部 Tab 导航、卡片列表、底部抽屉筛选、单列布局 |

**导航与全局框架**：

- 手机端顶部 48px 栏（字标 + 当前页面标题 + 主题切换），底部固定 Tab 栏（行情 / 信号 / 回测 / 我的，图标 + 文字，44px 触控高度，适配 `env(safe-area-inset-bottom)`）；管理、用户、主题等收进"我的"。
- 行情纸带在手机端压成单行可横向滑动：模式徽标（盘中实时·时间 / 收盘最终）+ 涨停/跌停/连板家数 + 最高连板。
- 使用 `100dvh` 与安全区变量；不出现整页横向滚动（仅表格、梯队等指定容器可横滑）。

**页面适配要点**：

| 页面 | 手机端（<768px） |
|---|---|
| 涨跌停行情 `/limit` | 汇总卡片 3 列紧凑；Tab 与"筛选"按钮 sticky；筛选进入底部抽屉（`el-drawer direction="btt"`），已选条件以可关闭芯片显示在列表上方；排序改为排序选择器；表格切换为**股票卡片**（名称 + 代码 + 板块/ST 标签；收盘价与涨跌幅大号带符号；连板数阶梯徽标；成交额/换手率/流通市值/行业/概念两列网格；点击进详情）；分页改为"加载更多"（每页 20）；连板梯队改为按连板数纵向分段（5板→2板），芯片自动换行 |
| 个股详情 `/stock/:symbol` | 要素卡片改为 2 列键值网格（次要字段折叠）；K 线全宽、高 320px、触摸显示十字准线与 tooltip、双指缩放；复权切换为分段控件；最近涨跌停记录改为紧凑列表 |
| 信号看板 `/signals`（第二阶段） | 今日监控状态置顶；信号卡片（股票、触发时间、条件展示值、通知状态）；按方案/日期筛选进底部抽屉 |
| 回测 `/backtest`、`/backtest/:id`（第三阶段） | 提交表单单列可用（策略方案、股票搜索、日期、资金、费用折叠）；结果指标卡 2×2；图表全宽；成交明细表格切换为卡片列表；任务列表卡片 |
| 方案/渠道编辑器（`/monitors`、`/screeners`、`/strategies`、`/channels`、`/admin`） | 列表与详情可查看；条件树构建器、范围配置等复杂编辑在手机端只读，顶部提示"请在电脑端编辑方案"；启停开关可操作 |
| 登录 `/login` | 单列居中，输入框字号 ≥16px（避免 iOS 自动缩放） |

**图表与触控**：

- 手机端图表高度 280–340px，网格边距收紧，X 轴刻度按宽度自动抽稀；tooltip 改为点击/触摸触发并跟随手指；K 线启用 `dataZoom` 内置缩放（双指）。
- 所有可点击元素触控目标 ≥44×44px、间距 ≥8px；不依赖 hover（hover 态都有对应的点击替代）；按钮不贴屏幕边缘。
- ECharts 容器用 `ResizeObserver` 自适应，横竖屏切换自动重排。
- 路由懒加载 + ECharts 按需引入（K 线只引 candlestick/bar/line/tooltip/grid/dataZoom/markPoint）；手机端中文用系统字体（PingFang SC / HarmonyOS Sans / 微软雅黑），只加载 JetBrains Mono 数字子集（约 20–30KB），减少首屏体积。

**移动端验收**：

- 375×812 与 390×844 下核心页面无整页横向滚动、无文字溢出、无遮挡；触控目标 ≥44px。
- 从企业微信通知打开信号详情，手机端能一眼看清"哪只股票、什么信号、通知状态"。
- 桌面 1280/1440 布局不受移动端样式影响，断点切换无布局闪烁。

#### 图表规范（ECharts）

- **K 线**：阳线红（`up`）实心、阴线绿（`down`）实心；成交量柱与当日 K 线同色；MA5 用系列槽 1 蓝色 1.5px 线；涨停日用红底白字"涨停"标记；买卖点用形状 + 字母 + 颜色三重编码（`B` 上三角红、`S` 下三角绿）；底部 dataZoom；十字准线 tooltip 显示开/高/低/收、涨跌幅、成交额。
- **净值 vs 基准**：两条 2px 线（策略 = 系列槽 1 蓝，基准 = 系列槽 2 橙），图例 + 线末直接标注；回撤单独面积图，与净值共用 X 轴；网格线用 `hairline`，坐标轴刻度用次要文字色；禁止双 Y 轴。
- **指标卡**：大数字（28px）+ 小标签，纯色表面；涨跌色只用于带符号的变动值，大数字本身用主文字色。
- **交互与无障碍**：折线/面积图十字准线 + tooltip，柱/点逐项 hover；筛选器在图表上方一行；每张图都能切换"数据表"视图；颜色之外始终有文字/形状/位置线索。
- **主题**：浅色/深色两套令牌独立选取；默认跟随系统，可手动切换并持久化（`data-theme`）；ECharts 从 CSS 变量取色；图表加载动画一次 200ms，`prefers-reduced-motion` 下关闭，数据刷新只做局部更新。

#### 交互与文案

- 加载：表格与 K 线用骨架屏；空态给出下一步动作（如"尚无行情数据，先运行历史回补"并附 admin 可见按钮）；错误提示说清"发生了什么 + 现在显示的是什么"（如"行情源无响应，已重试 3 次；当前显示上一交易日数据"）。
- 盘中实时：纸带上的模式徽标与数据时间每 15 秒更新；用户暂停自动刷新时显示"已暂停刷新"；15:10 后自动切换为"收盘最终"。
- 按钮用"动词 + 对象"（"立即更新当日数据"、"保存方案"、"测试发送"），同一动作全流程同名；二次确认只用于耗时/危险操作（历史回补、删除方案）。
- 权限：普通用户不显示 admin 操作按钮（不置灰显示）；管理员可见全部操作。
- 焦点环 2px 主色可见；对比度满足 WCAG AA；键盘可完成登录、筛选、翻页、切换 Tab。

#### 实现落点

- `frontend/src/styles/tokens.css` 定义浅/深色 CSS 变量（`[data-theme]` + `prefers-color-scheme`）；`element.scss` 把 `--el-color-primary` 等 Element Plus 变量映射到令牌；`echarts-theme.ts` 从 CSS 变量读取主题。
- 字体自托管于 `frontend/src/assets/fonts/`（woff2 子集）；体积过大时中文回退系统字体，数字仍用 JetBrains Mono 子集。
- 基础组件：`AppShell`（导航 + 行情纸带 + 移动端底部 Tab 栏）、`LimitLadder`（桌面分列 / 手机纵向分段）、`StockTable`（桌面表格 / 手机卡片）、`FilterSheet`（移动端底部抽屉筛选）、`KLineChart`、`MetricStat`、`ModeBadge`、`EmptyState`、`ErrorNotice`；`useBreakpoint` 组合式函数管理断点。
- 视觉验收：1280px 宽度无横向滚动；浅/深色对比度达标；涨跌、状态不靠颜色单独区分；移动端按上文「移动端验收」执行；页面中不出现散落的硬编码色值（统一走令牌）。

### 5.10 技术约束与工程约定

以下约束对所有阶段生效，代码评审与提交前必须满足；与功能需求冲突时以本节为准，确需突破须在设计文档中记录理由。

#### 前端约束

- **语言**：`src/` 下只允许 `.ts` 与 `.vue`（`<script setup lang="ts">`），不允许 `.js`；`tsconfig` 开 `strict`、`noUncheckedIndexedAccess`；禁止 `any`（不确定用 `unknown` + 类型收窄）；禁止 `@ts-ignore`（确需时用 `@ts-expect-error` 并写原因）；`npm run build`（含 `vue-tsc -b`）零错误才能提交。
- **Vue 写法**：只用 Composition API + `<script setup>`；不用 Options API、mixin、全局事件总线；状态只用 Pinia，组件内状态用 `ref`/`computed`。
- **请求**：所有接口调用必须经 `src/api/client.ts` 的 axios 实例与 `src/api/*.ts` 的类型化函数；组件内禁止直接 `axios`/`fetch`；请求与响应必须有 TS 接口类型，与后端 Pydantic 模型字段一一对应（由 OpenAPI 生成，见 5.11.5）；统一错误/加载规范见 5.11.8。
- **样式**：颜色、字号、间距、圆角、断点、动效一律使用 5.9 令牌（CSS 变量或 SCSS 变量），组件内禁止硬编码色值/字号/断点数值；样式只写在 SFC `scoped` 或 `src/styles/` 下；禁止 Tailwind / UnoCSS / CSS-in-JS；禁止用内联 style 写颜色（仅允许动态尺寸/位置）。
- **组件**：Element Plus 只用于交互控件且按需自动导入，禁止全量引入；数据展示用自研组件；禁止使用 `el-table` / `el-card` / `el-menu` / `el-alert`；禁止引入第二套 UI 库或主题系统。
- **图标与字体**：图标只用 `lucide-vue-next`（及 Element Plus 内置图标），禁止图标字体、禁止用 emoji 充当图标；字体只用自托管子集 + 5.9 回退栈，不引用外部 CDN。
- **图表**：只用 `echarts/core` 按需引入，所有图表经 `EChartBase` 封装（ResizeObserver、销毁、主题、空态）；禁止双 Y 轴；系列色只能用令牌色板。
- **响应式**：断点判断只用 `useBreakpoint` 或 `mixins.scss` 断点 mixin，禁止散落媒体查询数值；触控目标 ≥44px；不依赖 hover。
- **安全**：禁止 `v-html` 渲染任何后端/用户内容（确需时先净化）；禁止 `eval` / `new Function`；token 只存 `localStorage`，不放进 URL。
- **数值与业务**：价格、涨跌幅、亿/万、时间格式化统一走 `src/utils/format.ts`；前端不计算指标、涨跌停、复权等业务结果，只展示后端返回值。
- **依赖**：已定依赖：vue、vue-router、pinia、element-plus、echarts、axios、dayjs、lucide-vue-next；开发依赖：vite、@vitejs/plugin-vue、typescript、vue-tsc、sass、unplugin-vue-components、unplugin-auto-import。新增依赖须说明用途；禁止引入 moment、jQuery 等。
- **路由**：页面级路由全部懒加载；权限只通过路由 `meta.requiresAuth` / `meta.admin` 与全局守卫控制，页面内不重复写跳转判断。

#### 后端约束

- **语言与工具**：Python 3.12；依赖只用 `uv` 管理（`pyproject.toml` + `uv.lock` 入库）；公共函数必须有类型标注；接口模型用 Pydantic v2（`schemas.py`），ORM 用 SQLAlchemy 2.0 typed 写法。
- **代码检查**：`ruff check` 与 `ruff format --check` 通过；禁止裸 `except:`；禁止 `print`（统一 `logging`）。
- **分层边界**：
  - 外部数据源只在 `core/data/sources/` 调用（超时 10s、重试 3 次、节流），路由与业务层禁止直接 `import akshare/baostock`；
  - 行情读写只经 `MarketStore`；API 进程只读 Parquet，不写；
  - 涨跌停/连板/复权计算只在 `core/limit_rules.py`、`core/data/derived.py`、`core/data/updater.py`，前端与路由不复算。
- **时间**：所有业务时间用 `Asia/Shanghai`；日期用 `date` / `YYYY-MM-DD`，时间戳用带时区 ISO 字符串；禁止 naive `datetime.now()`，统一 `core/timeutil.py` 的 `now_cn()`。
- **数值**：价格与涨跌停价用 `Decimal` + `ROUND_HALF_UP` 到 0.01；价格比较带 0.005 容差，禁止 float 直接 `==`；比例统一百分数口径（`20` 表示 20%）。
- **数据库**：SQLite 开 WAL + `busy_timeout=5000`，只做短事务，业务逻辑不写进触发器；数据库变更只通过 5.11.4 的版本化迁移；DuckDB 查询必须参数化，排序字段走白名单；Parquet 写入用临时文件 + `os.replace` 原子替换，按 `(symbol, trade_date)` 幂等去重。
- **接口**：全部挂 `/api` 前缀；除 `/api/health`、`/api/auth/login` 外全部要求 JWT；响应必须声明 Pydantic 模型；错误响应统一走 5.11.2 错误信封（状态码 + `code` + `message` + 可选 `fields`）；任何响应不得包含 `password_hash`、完整 webhook、JWT 密钥。
- **配置**：只经 `config.Settings`（环境变量 / `.env`）；代码中禁止硬编码路径、密钥、webhook；`.env` 不入库。
- **任务**：scheduler 任务、回补、补跑必须幂等（重复执行不产生重复数据）；每次运行写 `data_update_logs` 或对应 run 表；失败不得静默。

#### 测试与提交约束

- **后端**：`pytest`；新增/修改模块必须带测试；涨跌停规则、连板、复权、更新、实时、认证、查询必须单测；真实网络测试标 `@pytest.mark.integration` 且默认不跑；提交前 `uv run pytest -q` 与 `uv run ruff check` 全绿。
- **前端**：`npm run build` 零错误；纯函数（`format.ts` 等）在引入 Vitest 后补单测（当前阶段以 `vue-tsc` + 构建 + 5.9 验收为准）。
- **提交**：Conventional Commits 前缀（`feat:` / `fix:` / `chore:` / `docs:` / `test:`）；按任务小步提交；禁止提交 `data/`、`.env`、`*.db`、`node_modules/`、`dist/`、`__pycache__/`。
- **兼容性**：代码跨平台（Windows/Linux），路径用 `pathlib`；应用代码不写平台专用 shell。
- **工程基础设施**：作业队列与单写锁、错误信封、时间工具、数据库迁移、OpenAPI 类型、检查脚本、数据体检、前端三态规范见 5.11；C 组后续待办见 5.12。

### 5.11 工程基础设施

#### 5.11.1 作业队列与单写锁

- **问题**：API 进程不得写 Parquet（5.8/5.10）；手动触发的更新/回补与 scheduler 定时任务、补跑任务可能并发写同一 Parquet 文件。
- **表**：
  - `job_locks(name TEXT PRIMARY KEY, owner TEXT, acquired_at TEXT, expires_at TEXT)`：全局市场写锁 `name='market_writer'`，TTL 默认 2 小时，执行中每 30 秒续期；进程崩溃后过期可被抢占。
  - `job_requests(id, job_type[daily_update|backfill], params_json, status[queued|running|done|failed|rejected], requested_by, error, created_at, started_at, finished_at)`。
- **API 只入队**：`POST /api/market/update`、`POST /api/market/backfill` 写入 `job_requests`（`queued`），返回 `202 {"request_id", "status": "queued"}`；同类型已有 `queued/running` 请求时返回 `409`（带现有 `request_id`）。
- **唯一执行者**：scheduler 进程每 5 秒轮询 `job_requests`（先到先执行，一次一个）；所有写 Parquet 的任务（定时日线更新、补跑、概念/行业/股本刷新、回补、`job_requests`）执行前必须先获取 `market_writer` 锁，拿不到则定时任务跳过等下一轮、请求任务保持 `queued`；完成后释放锁并写 `data_update_logs` / 更新 `job_requests` 状态。
- **CLI 同样守锁**：`eagle-eye update-daily / backfill / catch-up` 也先获取同一把锁，避免手工命令与 scheduler 并发。第三阶段 `worker` 复用锁机制（回测只读 Parquet，不需要 `market_writer` 锁）。

#### 5.11.2 统一错误信封

所有非 2xx 响应统一 JSON：

```json
{"code": "VALIDATION_ERROR", "message": "参数校验失败", "fields": [{"path": "page_size", "message": "必须大于 0"}]}
```

- `code` 为稳定的大写错误码（`UNAUTHORIZED`、`FORBIDDEN`、`NOT_FOUND`、`CONFLICT`、`VALIDATION_ERROR`、`DATA_NOT_READY`、`DATA_SOURCE_ERROR`、`INTERNAL_ERROR` 等）；`message` 为可直接展示的中文说明；`fields` 仅校验类错误携带（路径 + 说明），第二阶段方案校验的字段级错误复用同一结构。
- 后端：`api/errors.py` 定义 `AppError(code, message, status_code, fields)` 与全局处理器（`AppError`、`RequestValidationError` → 422、`HTTPException`、兜底 `Exception` → 500 并记日志、不泄露堆栈）；错误响应声明 `ErrorResponse` 模型。
- 前端：`api/client.ts` 响应拦截器把错误规范化为 `ApiError { code, message, fields, status }`；默认弹一次 `ElMessage.error(message)`（请求配置 `silent: true` 时不弹），401 清 token 并跳转 `/login`；网络/超时错误归一为 `NETWORK_ERROR`。

#### 5.11.3 时间工具与市场阶段

- `backend/eagle_eye/core/timeutil.py`：
  - `now_cn() -> datetime`（`Asia/Shanghai` 带时区）、`today_cn() -> date`；
  - `market_phase(dt: datetime, calendar: TradingCalendar) -> str`：`non_trading_day` / `pre_open`（<09:15）/ `call_auction`（09:15–09:25）/ `pre_continuous`（09:25–09:30）/ `morning`（09:30–11:30）/ `lunch_break`（11:30–13:00）/ `afternoon`（13:00–15:00）/ `closed`（≥15:00）；
  - `is_poll_window(dt, calendar) -> bool`：交易日且 09:25–11:35 或 12:55–15:05（实时轮询用）。
- 所有业务代码、调度、实时、API 的时间判断统一调用这里，不在各处散写 `datetime.now()` 与时间段比较。

#### 5.11.4 轻量版本化数据库迁移

- 不用 Alembic；`backend/eagle_eye/migrations/` 下按序号存放 Python 迁移模块（`0001_initial.py` 起），每个模块实现 `upgrade(conn)`；`db.run_migrations(engine)` 在应用启动、`init-db`、CLI 命令与 scheduler 启动时自动执行未应用的迁移，记录到 `schema_migrations(version TEXT PRIMARY KEY, applied_at TEXT)`。
- 规则：迁移一旦提交不再修改，新变更追加新序号文件；`0001_initial` 负责建初始表（可复用 `Base.metadata.create_all`），之后阶段用显式 `CREATE/ALTER` 语句；迁移在事务中执行，失败回滚。
- `init_db` 改为调用 `run_migrations`（不再直接 `create_all`）。

#### 5.11.5 API 契约单一来源

- 后端为 OpenAPI 唯一来源：FastAPI 暴露 `/api/openapi.json`，并提供 `eagle-eye dump-openapi --out openapi.json` 离线导出（无需启动服务，供前端生成类型与检查脚本使用）。
- 前端 devDependency 增加 `openapi-typescript`，`npm run gen:api` 从 `../backend/openapi.json` 生成 `src/api/schema.d.ts`；`src/api/*.ts` 的请求/响应类型从 `schema.d.ts` 取（`components["schemas"][...]`），不手写重复类型；接口变更后重新生成。

#### 5.11.6 一键检查脚本与 CI

- `scripts/check.sh`（Git Bash / Linux / CI 通用）：导出本机 PATH → 后端 `uv run ruff check eagle_eye tests`、`uv run ruff format --check .`、`uv run pytest -q` → `uv run eagle-eye dump-openapi --out openapi.json` → 前端 `npm run gen:api`、`npm run build`；任一步失败即退出非 0。
- 可选 `.github/workflows/ci.yml`：ubuntu-latest 上执行同样步骤（不跑网络集成测试）。
- 前端补 `src/vite-env.d.ts`（`vite/client` 类型）与 `@` 路径别名（`vite.config.ts` `resolve.alias` + `tsconfig.json` `paths`）。

#### 5.11.7 数据体检命令 `eagle-eye doctor`

- 只读检查并输出 PASS / WARN / FAIL 表，存在 FAIL 时退出码非 0：
  - 数据目录与 `calendar.parquet` 存在、覆盖最近交易日；
  - `daily` / `limit_daily` 可被 DuckDB 读取、必要列齐全、无 `(symbol, trade_date)` 重复；
  - 最新日线日期与最近已完成交易日的差距（列出缺失交易日）；
  - `stock_meta` 股票数、`realtime_pool` 新鲜度；
  - `app_settings` 中 `data_schema_version` 与代码常量 `DATA_SCHEMA_VERSION` 一致（不一致提示需升级/重建）；
  - SQLite `PRAGMA integrity_check`。
- 只读不写库；用于本地排障与部署后验证。

#### 5.11.8 前端全局错误与加载规范

- `composables/useRequest.ts`：`useRequest(fn)` 返回 `{ data, loading, error, run }`；页面统一三态：`loading` → 骨架屏（`el-skeleton`），`error` → `ErrorNotice`（message + 重试按钮），空数据 → `EmptyState`（下一步动作）。
- `app.config.errorHandler` 与 `router.onError` 兜底：组件异常与懒加载失败弹提示并记录 console。
- 所有页面请求经 `api/*.ts` + `useRequest`，不各自写 try/catch 与 loading 标志。

#### 5.11.9 SPA 路由回退与 API 文档路径

- FastAPI 统一 `/api` 前缀：`openapi_url="/api/openapi.json"`、`docs_url="/api/docs"`、`redoc_url=None`；`dump-openapi` 使用同一份 schema。
- 路由注册顺序：所有 `/api` 路由 → 静态资源（`/assets`）→ **SPA catch-all**：非 `/api` 的 GET 请求若 `frontend/dist/index.html` 存在则返回 `index.html`（保证直接访问/刷新 `/limit`、`/stock/600519.SH` 不 404），否则返回 JSON 错误信封 404；`/api/*` 的未知路径始终返回 JSON 错误信封 404（`NOT_FOUND`），绝不回退到 HTML。
- 前端 Vue Router 注册 catch-all 路由 `/:pathMatch(.*)*`，未匹配路径重定向到 `/limit`（避免手输错误地址出现空白页）。
- 开发环境用 Vite dev server 的 `/api` 代理，不受影响。

#### 5.11.10 作业与锁的崩溃恢复

- `job_requests` 增加 `attempts` 列（默认 0）。
- `jobs.recover_stale_jobs(session, now=None, running_timeout_minutes=120) -> int`：scheduler 启动时与每次轮询前执行——把 `status='running'` 且对应锁已过期/缺失（或 `started_at` 超过超时）的请求：`attempts + 1`，未达 3 次则重置为 `queued`，达到 3 次置为 `failed`（`error="scheduler 中断，重试次数耗尽"`）；同时清理已过期的 `job_locks` 行；记录日志。
- 这样 scheduler 被杀/崩溃后不会出现请求永远卡在 `running`、锁占满 2 小时阻塞所有更新的情况。

#### 5.11.11 数据源兜底编排

- `sources/fallback.py`：`FallbackSnapshotSource(primary, fallback)` 实现 `SnapshotSource` 全部方法（`fetch_spot`、`fetch_zt_pool`、`fetch_dt_pool`、`fetch_zb_pool`、`fetch_index_daily`）：先调主源；抛异常或返回空/校验失败时切备源；记录 `last_source`、`last_error`、`last_success_at` 到 `app_settings["data_source_status"]`（JSON）。
- 默认组合：主源 `EastmoneyFastSnapshot`（直连东财快照，全市场一次请求），备源 `AkShareSnapshotSource`；`/market/status` 返回 `data_source` 状态供数据状态页展示。
- 新增 `sources/tencent_realtime.py`：`TencentRealtimeSource.fetch_quotes(symbols: list[str]) -> pd.DataFrame`（列 `symbol, name, open, prev_close, last, high, low`，批量请求 `qt.gtimg.cn`），供第二阶段盘中监控的实时行情兜底（本阶段实现适配器与归一化，不接入调度）。

#### 5.11.12 API 契约补充：响应模型与字段约定

- **所有接口声明 Pydantic `response_model`**（定义在 `schemas.py`），保证 OpenAPI 有 `components["schemas"]` 可生成 `schema.d.ts`：如 `TokenResponse`、`UserOut`、`LimitStockItem`、`LimitStocksResponse`、`LimitSummaryResponse`、`LimitDatesResponse`、`RealtimeStatusResponse`、`StockDetailResponse`、`KlineResponse`、`MarketStatusResponse`、`JobRequestOut`、`HealthResponse`、`ErrorResponse`。
- **字段约定**（前后端共同遵守）：
  - 价格、涨跌幅、金额、市值、成交量等一律为 JSON number：价格 2 位小数；涨跌幅与换手率等比例统一用百分数 number（`20.0` 表示 20%）；金额单位元、成交量单位股、市值单位元；
  - 缺失值为 `null`（不用 `""` 或 `0` 代替）；日期为 `YYYY-MM-DD` 字符串；时间戳为带 `+08:00` 的 ISO-8601 字符串；标的格式 `600000.SH`。
- `scripts/check.sh` 增加契约漂移检查：`npm run gen:api` 后执行 `git diff --exit-code -- frontend/src/api/schema.d.ts`，生成结果与已提交不一致即失败。

#### 5.11.13 前端全局状态与轮询

- Pinia `useMarketStore`：持有 `realtimeStatus`、`summary`、`lastUpdated`、`loading`、`error`；`startPolling()` / `stopPolling()`；每 15 秒轮询 `/limit-stocks/realtime-status` 与 `/limit-stocks/summary`，**仅当 `document.visibilityState === 'visible'`** 时轮询，页面隐藏时暂停、恢复可见时立即刷新一次；登录后启动、退出时停止。
- 行情纸带（`AppShell`）与 `/limit` 汇总卡片统一读该 store（全站只有一个轮询源，避免多处重复请求）；列表数据仍按页面筛选/分页单独请求。
- axios 实例设 `timeout: 15000`，超时归一为 `NETWORK_ERROR`。

#### 5.11.14 Parquet schema 演进、运行时版本与基础日志

- **Parquet schema 演进**：只允许**新增可空列**（追加式）；所有读取用 `union_by_name=true` 兼容旧文件缺列；**破坏性变更**（删除/重命名列、改类型、改字段语义）必须：`DATA_SCHEMA_VERSION` +1、更新 `doctor` 检查（版本不一致 FAIL 并提示重新回补）、用 `eagle-eye backfill` 重建 Parquet；禁止原地改旧文件。数据库迁移同理只追加、不改已提交迁移。
- **运行时版本固定**：`.python-version` = `3.12`；`.nvmrc` = `26.13.0`；`frontend/package.json` 写 `engines.node >= 26`。
- **基础日志**：`LOG_LEVEL` 环境变量（默认 `INFO`）；`logging_setup.setup_logging(level)` 统一格式（时间用 `Asia/Shanghai`、级别、模块名、消息），在 CLI、`create_app`、scheduler 启动时调用；`request_id`、日志轮转、耗时统计等高级可观测性仍在 5.12。

### 5.12 后续待办（C 组，记录不实现）

- **可观测性**：日志带 `request_id / job_id / user`、日志轮转、任务耗时记录与慢查询日志。
- **安全加固**：登录限流/失败锁定、默认管理员密码强制修改提示、CORS 来源配置化、生产环境禁止默认 `JWT_SECRET` 启动。
- **备份与清理**：`eagle-eye backup`（SQLite 在线备份 + results 目录打包）、`results/` 与日志保留策略。
- **前端测试**：Vitest + Vue Test Utils（format、useBreakpoint、关键组件），Playwright 关键路径 E2E（登录 → 行情筛选 → 个股详情）。
- **合规与数据源升级**：对外公开/商用前评估数据源条款与授权，必要时替换为持牌数据源（适配器层已解耦）。

## 6. 第一阶段：信息展示模块

### 6.1 目标与交付

- 跑通技术框架：FastAPI + Vue3 + Parquet/DuckDB + SQLite + APScheduler + Docker + 登录 + 数据状态页。
- 获取**近 2 年历史 + 当日**的涨停、跌停、连板股票及其信息要素，入库；交易时段**盘中实时展示**当日涨停/跌停/炸板/连板。
- Web 页面展示，支持按要素筛选、排序、分页；个股详情页含 K 线。
- 验收：
  1. `backfill --start <2年前日期>` 跑完 2 年全市场日线与涨跌停/连板派生数据；每日 15:10 增量更新成功；数据状态页可见进度与日志。
  2. 抽查已知连板股/涨停股与东财涨停池核对（连板数、涨停/跌停判定、家数）一致；异常记录告警。
  3. 交易时段打开页面：自动刷新（默认 15–30 秒轮询），显示"盘中实时"标记与数据时间，涨停/炸板/连板随行情变化；15:10 后切换为收盘最终数据。
  4. 网页可按日期/类型/板块/行业/概念/市值/成交额/换手率/连板数/是否ST 筛选，任意列排序，分页正常；点击行看个股详情与 K 线。
  5. 移动端（375/390 宽）查看行情列表、个股详情与 K 线正常：卡片列表、底部抽屉筛选、无整页横向滚动、触控目标 ≥44px。
  6. `docker compose up` 一键启动；登录/权限正常。

### 6.2 涨停 / 跌停 / 连板判定

以全市场日线（未复权价格 + `pre_close` + `is_st` + `board` + `list_days`）为数据源推算，东财涨停池/跌停池/炸板池用于当日 enrich 与交叉校验：

- **涨跌幅限制比例** `limit_pct`：
  - 主板（沪市 60xxxx、深市 00xxxx）：10%；主板 ST/*ST：5%；
  - 创业板（300/301/302）与科创板（688）：20%（含 ST，仍为 20%）；
  - 北交所（43/83/87/88/92 开头，实现时核对）：30%；
  - **无涨跌幅限制期**（主板注册制新股上市前 5 个交易日、创业板/科创板上市前 5 个交易日、北交所上市首日）：标记 `limit_status="无限制"`，不计入涨停/跌停/连板。判定按 `list_days` 计算，规则实现时核对。
- **涨跌停价**：`limit_up_price = round(pre_close × (1 + limit_pct), 2)`，`limit_down_price = round(pre_close × (1 - limit_pct), 2)`（四舍五入到 0.01 元）。
- **状态判定**：
  - `涨停`：`close ≥ limit_up_price − 0.005`；
  - `跌停`：`close ≤ limit_down_price + 0.005`；
  - `炸板`：`high ≥ limit_up_price − 0.005` 且 `close < limit_up_price − 0.005`；
  - 其他不进入 `limit_daily` 宽表。
- **连板数 `consecutive_boards`**：按市场交易日历，连续交易日"收盘涨停"的天数（首板 = 1）；中间任一交易日非涨停或停牌 → 断板归零。只有当日涨停的股票连板数 ≥ 1；**连板股票 = 连板数 ≥ 2**。
- **近 10 日涨停次数 `zt_count_10d`**：近 10 个交易日收盘涨停的次数（辅助参考）。
- **涨停池 enrich 字段**（东财涨停池/跌停池/炸板池，当日必取；历史日期若接口支持则回补，否则留空）：`seal_amount`（封板资金）、`first_seal_time`（首次封板时间）、`last_seal_time`（最后封板时间）、`open_times`（炸板次数）、`zt_stat`（涨停统计，如"3/2"）。**以日线推算的涨停/跌停/连板为准**；涨停池连板数不一致时记录告警日志。
- **盘中实时口径**（交易时段基于最新快照计算，只保留最新状态，不落历史）：
  - 涨停（封板中）：最新价 ≥ 涨停价 − 0.005；跌停：最新价 ≤ 跌停价 + 0.005；
  - 炸板：当日最高价 ≥ 涨停价 − 0.005 且最新价 < 涨停价 − 0.005（曾跌停开板同理可选）；
  - 实时连板数：当前封板涨停 → 上一交易日连板数 + 1；否则 0（炸板不计连板）；
  - 实时涨停/跌停/炸板池以快照计算为准；东财盘中涨停池（若可用）作 enrich 与校验；15:10 收盘数据入库后以日线派生结果为准。

### 6.3 股票信息要素清单

| 类别 | 字段 | 说明 |
|---|---|---|
| 基础 | `symbol, name, trade_date, board, is_st, list_date, list_days` | 代码、名称、交易日、板块（主板/创业板/科创板/北交所）、是否 ST、上市日期、上市天数 |
| 行情 | `close, pct_chg, open, high, low, pre_close, amplitude, volume, amount, turnover_rate, volume_ratio` | 收盘价、涨跌幅、开高低收、昨收、振幅、成交量、成交额、换手率、量比 |
| 规模估值 | `total_mv, circ_mv, pe_ttm, pb_mrq` | 总市值、流通市值、市盈率 TTM、市净率（历史来自 BaoStock/股本推算，当日来自快照；可能为空） |
| 分类 | `industry, concepts` | 所属行业、所属概念列表（当前分类，非历史时点；概念在查询时关联） |
| 涨跌停特征 | `limit_status, consecutive_boards, limit_up_price, limit_down_price, zt_count_10d, seal_amount, first_seal_time, last_seal_time, open_times, zt_stat` | 涨停/跌停/炸板/无限制、连板数、涨跌停价、近 10 日涨停次数、封板资金、首次/最后封板时间、炸板次数、涨停统计 |

口径说明：

- 振幅 `amplitude = (high − low) / pre_close × 100`；涨跌幅 `pct_chg = (close / pre_close − 1) × 100`（未复权、交易所昨收口径）。
- 换手率历史来自 BaoStock `turn`，当日来自快照；量比历史按 `volume / 前 5 个交易日均量` 近似，当日来自快照。
- 历史市值：`close × 当日总股本/流通股本`，股本来自股本变动历史（`share_capital.parquet`，实现时验证 AkShare 数据源）；拿不到则留空，页面显示"—"。

### 6.4 数据采集与入库流程

1. **回补**：BaoStock 拉近 2 年日线（不复权 + 后复权）与字段 → 写 `daily/`；股票基本信息（名称、上市日期、板块）→ `stock_meta`；交易日历、基准指数；股本变动历史 → `share_capital`。
2. **派生计算**（回补完成后全量、每日增量按当日）：按 6.2 规则计算每只股票的 `limit_status`、`consecutive_boards`（依赖前一交易日连板数，按 symbol + trade_date 顺序滚动）、涨跌停价、振幅、`zt_count_10d`、`list_days`、历史市值；写入 `limit_daily/`（仅涨停/跌停/炸板行）。回补按年分区写入，可断点续跑。
3. **每日增量**：见 5.3；当日 `limit_daily` 行写入前先取涨停池/跌停池 enrich 字段。
4. **元数据/概念/行业/日历**：股票基本信息（新股/更名/退市/`list_date`）合并进 `stock_meta`；`stock_board_concept_name_em` + `stock_board_concept_cons_em` → `stock_concepts`；行业板块/个股行业 → `stock_meta.industry`；日历不足未来 30 天时更新。
5. **盘中实时**：交易时段每 30 秒快照 → 实时池（见 6.2）→ 写 `realtime_pool`；15:10 收盘入库后以日线派生结果为准。
6. **数据状态**：`data_update_logs` + `job_progress` 记录回补进度、每日更新各步骤结果与错误。

### 6.5 查询 API（前缀 `/api`）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST/GET | `/auth/login`，`/auth/me` | 登录 / 当前用户 |
| POST/GET/PATCH | `/users`，`/users/{id}` | 用户管理（admin） |
| GET | `/limit-stocks` | 涨跌停/连板宽表查询：`trade_date`（默认最新）、`kind=up\|down\|consecutive\|broken`、`board`、`industry`、`concept`、`is_st`、`min_boards`、`min_mv/max_mv`、`min_amount/max_amount`、`min_turnover/max_turnover`、`min_volume_ratio/max_volume_ratio`、`min_price/max_price`、`min_list_days`、`keyword`（代码/名称）、`sort_by`、`order`、`page`、`page_size`。交易时段且 `trade_date` 为当日时自动读取 `realtime_pool` 实时数据，响应带 `mode`（realtime/final）与 `data_time` |
| GET | `/limit-stocks/realtime-status` | 当前数据模式（盘中实时/收盘最终/非交易日）、数据时间、最新交易日 |
| GET | `/limit-stocks/summary?trade_date=` | 当日汇总：涨停家数、跌停家数、连板家数、最高连板数、炸板家数、连板梯队（连板数 → 股票列表） |
| GET | `/limit-stocks/dates` | 有数据的交易日列表 |
| GET | `/stocks/{symbol}` | 个股详情：最新要素 + 最近涨跌停/连板记录 |
| GET | `/stocks/{symbol}/kline?start&end&adjust=qfq` | K 线（展示用前复权） |
| GET | `/market/status` | 最新交易日、股票数、回补进度、最近更新日志、最近作业请求 |
| POST | `/market/update` | 手动触发日线更新：入队 `job_requests`，返回 202 `{request_id, status}`；同类型已有排队/运行中请求返回 409（admin） |
| POST | `/market/backfill` | 手动触发回补：入队 `job_requests`，返回 202 `{request_id, status}`；同类型已有排队/运行中请求返回 409（admin） |
| GET | `/market/requests/{id}` | 查询作业请求状态（admin） |
| GET | `/health` | 健康检查 |

筛选/排序在 DuckDB 上服务端完成（`limit_daily` 与 `stock_concepts`/`stock_meta` 关联），分页返回。所有接口使用 Pydantic `response_model`，错误统一走错误信封，字段约定见 5.11.12。

### 6.6 Web 页面（第一阶段）

| 路由 | 权限 | 内容 |
|---|---|---|
| `/login` | 公开 | 登录 |
| `/limit` | 所有用户 | **涨跌停行情**：日期选择（默认最新交易日/当日）；**交易时段自动刷新**（默认开启，15–30 秒轮询，显示"盘中实时"标记与数据时间；非交易时段显示"收盘最终"）；汇总卡片（涨停家数、跌停家数、连板家数、最高连板数、炸板家数）；Tab：**涨停 / 跌停 / 连板**（连板 Tab 展示连板梯队分组 + 列表，可按连板数排序；炸板作为状态列与筛选项）；筛选栏（板块、行业、概念、连板数 ≥、市值区间、成交额区间、换手率区间、量比区间、是否 ST、关键词）；表格列可排序（点击表头升/降序）；分页；点击行进入个股详情 |
| `/stock/:symbol` | 所有用户 | **个股详情**：信息要素卡片；K 线图（ECharts，前复权/不复权切换，近 120 交易日，标注涨停日）；最近涨停/跌停/连板记录表 |
| `/admin` | admin | 数据状态（最新交易日、回补进度、更新日志、最近作业请求状态、手动触发更新/回补并显示请求状态）；用户管理 |

## 7. 第二阶段：选股交易模块

### 7.1 目标与交付

- 实现可扩展的**监控能力**（监控方案 + 选股方案 + 条件库 + 范围解析器 + 触发器 + 通知渠道 + 调度对账 + 可视化编辑器 + 信号看板）。
- 在此基础上实现监控实例：**"连板龙头震荡回踩 5 日线买点"**。
- 验收：
  1. 管理员可在网页创建/编辑/复制/启停监控方案与选股方案：可视化配置触发器（可配置盘中定时与收盘后多个时点）、监控范围、条件树、通知渠道；试跑预览显示解析出的标的与各条件结果；保存后 30 秒内调度生效。
  2. 内置监控实例每个交易日运行两个时点：盘中 14:45（实时快照拼临时日线，标注"盘中估算"）与收盘后 15:20（完整日线）：解析最近一个交易日前连板最高的前 2 只股票（含保留期），判断"连续三日震荡 + 在 5 日线上"，命中写信号并发送企业微信消息（同一标的同一交易日只通知一次）；信号看板可查历史信号与通知状态。
  3. 失败（数据未就绪、行情/通知失败、缺字段）在网页可见，不静默。
  4. 单元测试覆盖：范围解析（排名、并列规则、保留期）、条件求值（震荡、5 日线）、去重/抑制重复通知、企业微信消息渲染。

### 7.2 监控扩展模型

**监控方案 `definition_json`**：

```json
{
  "triggers": [
    {"type": "intraday_at", "time": "14:45"},
    {"type": "eod", "time": "15:20"}
  ],
  "scope": {"type": "top_consecutive_boards", "params": {"top_n": 2, "min_boards": 2, "retention_days": 5}},
  "conditions": {"logic": "AND", "children": [
    {"type": "consolidation_days", "params": {"days": 3, "max_amplitude_pct": 5.0, "max_change_pct": 3.0, "max_cum_change_pct": 5.0, "exclude_limit_days": true}},
    {"type": "ma_support", "params": {"ma_period": 5, "tolerance_pct": 0.5, "require_low_hold": true}}
  ]},
  "channels": [1],
  "notify": {"suppress_repeat_in_cycle": true}
}
```

**触发器 `triggers`**（数组，一个监控方案可配置多个时点；第二阶段实现 `eod` 与 `intraday_at`；`interval` 预留、校验拒绝并提示）：

- `eod`：交易日收盘后定时（默认 15:20），用当日完整日线求值；要求当日日线已更新成功，否则每 5 分钟重试直到 17:30。
- `intraday_at`：交易日盘中定时（默认 14:45，可配，建议 09:35–14:55），用实时快照拼出**当日临时日线**（`open, high, low` 取当日已有值，`close` 取最新价，`volume/amount` 为当日累计）与历史日线一起求值；范围解析以**上一交易日**为最近已完成交易日（保留期照常生效）；信号消息标注"盘中估算（HH:MM）"。
- `interval`（预留）：盘中每 N 分钟轮询。
- **同标的同交易日只通知一次**：盘中先触发则收盘后不再重复通知（`eod` 只做收盘确认并记录）；盘中未触发而收盘满足则收盘后通知。

**范围解析器 `scope`**（插件，第二阶段内置）：

| id | 名称 | 参数 | 行为 |
|---|---|---|---|
| `top_consecutive_boards` | 连板排名前 N | `top_n=2`、`min_boards=2`、`retention_days=5` | 每个交易日检查时，取**最近一个已完成交易日**连板数排名前 `top_n` 且连板数 ≥ `min_boards` 的股票（并列规则：连板数降序 → 封板资金降序[当日涨停池有数据时] → 成交额升序 → 代码升序）。入选后进入该监控方案的自选名单，持续保留 `retention_days` 个交易日（含入选日），期间每日检查条件；再次入选刷新保留期。eod 检查时"最近一个已完成交易日"= 当日；盘中检查时为上一交易日 |
| `fixed_symbols` | 固定标的 | `symbols=[]` | 始终监控指定股票 |
| `watchlist` | 选股方案自选池 | `screener_scheme_ids=[]` | 监控指定选股方案当前 `active` 的自选池 |
| `all_a` | 全市场（可选） | `{}` | 全市场股票（性能需注意，默认不启用） |

**条件库**（第二阶段内置，按 scope 分类）：

- `daily_series`（个股日线时序，监控与规则策略共用）：
  - `consolidation_days` **连续 N 日震荡**：最近 `days`（默认 3）个交易日（含检查日）每日满足 振幅 ≤ `max_amplitude_pct`（默认 5%）且 |涨跌幅| ≤ `max_change_pct`（默认 3%）；区间累计涨跌幅 |close_t / close_{t−days} − 1| ≤ `max_cum_change_pct`（默认 5%）；若 `exclude_limit_days` 为真，期间不得有涨停/跌停。振幅与涨跌幅用未复权价格与交易所昨收；累计涨跌幅用后复权收盘。展示值：每日振幅、涨跌幅、区间涨跌幅。
  - `ma_support` **均线支撑（在 5 日线上）**：检查日 `close ≥ MA(ma_period)`（默认 5，后复权收盘均线）；若 `require_low_hold` 为真，则 `low ≥ MA × (1 − tolerance_pct/100)`（默认容差 0.5%，回踩不破）。展示值：MA5、收盘价、最低价、偏离度。
  - 通用条件：`return_over_days` 近 N 日涨幅、`volume_surge` 放量（成交量 ≥ N 日均量 × X）、`consecutive_boards_ge` 连板数 ≥ N、`price_range` 股价区间、`market_cap_range` 市值区间、`turnover_range` 换手率区间、`volume_ratio_range` 量比区间、`not_st` 非 ST、`not_suspended` 未停牌、`min_list_days` 上市满 N 天。
- `cross_section`（全市场截面，选股方案与范围解析共用）：`consecutive_boards_ge`、`limit_status_is`（涨停/跌停/炸板）、`board_is`、`industry_in`、`concept_in`、`market_cap_range`、`amount_range`、`turnover_range`、`volume_ratio_range`、`return_over_days`、`price_range`、`not_st`、`min_list_days`。
- `quote`（实时快照，盘中触发可用；实例使用 `daily_series` 条件 + 临时日线）：`gap_up`、`exclude_limit_up_open`。

**缺失字段规则**：条件求值所需字段在目标交易日为空 → 本次运行**失败**并在错误信息中列出缺失字段，**不静默当作不满足**。

**选股方案（`screener`）**：截面条件树 + 执行时间（默认 15:20）+ `watch_days`（入选后自选池跟踪天数，默认 5）；每个交易日定时运行，写 `screening_runs` 与 `watchlist`（`owner_kind=screener`）；支持试跑预览与立即运行。

### 7.3 监控实例：连板龙头震荡回踩 5 日线买点

内置监控方案（首次启动初始化，管理员可改可删）：

- 名称：`连板龙头震荡回踩5日线买点`
- 触发器：`intraday_at` 14:45 + `eod` 15:20（实例默认配置：盘中定时与收盘后都要，盘中可当日买入、收盘后做最终确认；属于方案 `triggers` 配置，可在监控方案编辑器中增删改时点）
- 范围：`top_consecutive_boards(top_n=2, min_boards=2, retention_days=5)`
- 条件树：`AND[consolidation_days(days=3, max_amplitude_pct=5, max_change_pct=3, max_cum_change_pct=5, exclude_limit_days=true), ma_support(ma_period=5, tolerance_pct=0.5, require_low_hold=true)]`
- 渠道：默认企业微信渠道（管理员填 webhook 后启用）
- 通知策略：同一监控标的在同一入选周期内只通知一次（`suppress_repeat_in_cycle=true`）

运行流程（交易日两个时点）：

**盘中 14:45（`intraday_at`）**

1. 交易日检查；拉取全市场实时快照（与第一阶段盘中轮询同一适配器）。
2. 解析范围：以**上一交易日**连板数前 2 且连板数 ≥ 2 的股票更新监控名单；名单内未过期的历史入选股票继续保留（保留期 5 个交易日，含入选日）。
3. 对名单内每只股票用"截至上一交易日的完整日线 + 当日临时日线（最新价作为收盘价，当日已有高低点）"求值条件树："连续三日震荡"（第 3 日为临时数据）且"站上 5 日线、回踩不破"（MA5 含当日临时收盘价）。停牌股跳过并记录。
4. 命中 → 写 `signals`（唯一键 `(monitor_scheme_id, symbol, signal_date)`，开启周期内抑制）→ 企业微信通知，消息标注"盘中估算（14:45）"→ 写 `notifications`。
5. 写 `monitor_runs`（`run_type=auto`，检查数、命中数、状态、错误）。

**收盘后 15:20（`eod`）**

1. 交易日检查；确认当日日线已更新（未就绪则每 5 分钟重试直到 17:30，仍失败记 `monitor_runs.status=failed`）。
2. 解析范围：取当日连板数前 2 且连板数 ≥ 2 的股票加入监控名单；名单内未过期的历史入选股票继续保留。
3. 对名单内每只股票用截至当日的完整日线求值条件树；停牌股跳过并记录。
4. 命中且当日未通知过 → 写 `signals` + 企业微信通知（消息标注"收盘确认"）；盘中已通知过则只记录、不重复通知。
5. 写 `monitor_runs`。

管理员可"试跑"（只计算并展示名单与条件结果，不写信号、不发通知）或"立即运行"。

通知消息示例：

```
【连板龙头震荡回踩5日线买点】2026-12-27 14:45（盘中估算）
- 某某股份(600xxx.SH)：买点触发（3日震荡，最新价 12.50 ≥ MA5 12.10，当日最低 12.05 未破 MA5；连板数 5，入选 2026-12-23）
```

（收盘后 15:20 触发的消息标注"收盘确认"，展示值为收盘价与完整日线条件结果。）

（消息字段由条件展示值通用渲染：代码/名称、连板数、入选日、各条件展示值、收盘价、MA5。）

**默认交易口径**（全部参数化，可在网页调整；详见第 11 节）：

- "最近一个交易日前连板最高的前两支"：实现为"每个交易日取最近一个已完成交易日连板数排名前 2（连板数 ≥ 2），入选后保留 5 个交易日"。
- "连续三日震荡"：连续 3 个交易日每日振幅 ≤ 5%、|涨跌幅| ≤ 3%、3 日累计 |涨跌幅| ≤ 5%、期间无涨跌停。
- "在 5 日支持线上"：收盘价 ≥ MA5 且当日最低价 ≥ MA5 × (1 − 0.5%)（回踩不破 5 日线）。

### 7.4 API 与页面（第二阶段）

API（新增）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/catalog/conditions?scope=daily_series\|cross_section\|quote` | 条件目录（含参数 schema，供条件构建器） |
| GET | `/catalog/scopes` | 范围解析器目录（含参数 schema） |
| GET/POST | `/schemes?kind=monitor\|screener` | 方案列表/新建（写操作 admin） |
| GET/PUT/DELETE | `/schemes/{id}` | 方案详情/修改/软删除（写操作 admin） |
| POST | `/schemes/{id}/clone`、`/enable`、`/disable` | 复制、启停（admin） |
| POST | `/schemes/{id}/preview` | 试跑：用当前/最近交易日数据求值，不写信号不发通知（admin） |
| POST | `/schemes/{id}/run` | 立即运行（admin） |
| GET | `/schemes/{id}/runs` | 该方案的历史运行记录 |
| GET | `/screening-runs?scheme_id&limit`，`/screening-runs/{id}` | 选股运行记录与候选 |
| GET | `/watchlist?owner_kind&owner_id&status=active\|all` | 自选/监控名单 |
| GET | `/signals?monitor_scheme_id&date&symbol&limit` | 信号历史 |
| GET | `/monitor-runs?scheme_id&limit`，`/monitor/status` | 监控运行记录/当日状态 |
| GET/POST | `/channels`，PUT/DELETE `/channels/{id}` | 通知渠道（写操作 admin，配置脱敏） |
| POST | `/channels/{id}/test` | 测试发送（admin） |

页面（新增）：

| 路由 | 权限 | 内容 |
|---|---|---|
| `/monitors` | admin 维护，所有用户可看 | **监控方案**：列表（名称、触发器、启用、最近运行状态）+ 编辑器（名称、说明、触发器列表[可添加多个：盘中定时 `intraday_at` / 收盘后 `eod`]、范围解析器及参数、条件树可视化构建器[AND/OR 分组、从条件目录添加条件、参数表单自动生成]、通知渠道多选、周期内抑制开关、试跑预览、保存、立即运行、最近运行与信号） |
| `/screeners` | admin | **选股方案**：列表 + 编辑器（名称、执行时间、`watch_days`、截面条件树构建器、试跑预览候选、保存、立即运行、最近运行结果） |
| `/signals` | 所有用户 | **信号看板**：监控状态（最近运行时间/结果）、监控名单、信号历史表（监控方案、日期、股票、触发条件展示值、通知状态）；按方案/日期筛选 |
| `/channels` | admin | **通知渠道**：列表（类型、启用、配置脱敏）、新建/编辑/测试发送/启停/删除 |

## 8. 第三阶段：回测验证模块

### 8.1 目标与交付

- 实现可扩展的**回测能力**：策略方案（规则型策略 + 代码策略插件）、策略方案可视化维护、Backtrader 回测引擎 + A 股规则、异步任务与结果页。
- 在此基础上实现回测实例：**"单只股票近两年买点胜率"**——复用第二阶段实例的规则（范围 + 入场条件），选取一只股票，回测近两年的买点胜率。
- 验收：
  1. 管理员可在网页创建/编辑规则型策略方案：选范围解析器、用同一套条件构建器配置入场条件、配置退出规则与默认费用；支持"从监控方案复制规则"。
  2. 用户在回测页选策略方案 + 一只股票 + 日期区间（默认近 2 年）→ 提交 → 异步执行 → 结果页展示买点次数、胜率、平均净收益、盈亏比、净值曲线、K 线买卖点、交易明细；胜率按"T+1 开盘买入、持有 5 个交易日收盘卖出、扣除费用后净收益 > 0 为胜"计算；选定股票 0 个买点时明确提示原因（未进入范围或未触发形态）。
  3. 回测遵守 A 股规则（T+1、开盘涨停买不进、停牌不成交、100 股整数倍、费用），范围解析无前视偏差；同一参数重复运行结果一致。
  4. 单元测试覆盖：A 股规则（费用、涨跌停、T+1、100 股）、范围历史回放、条件求值、退出规则、胜率指标。

### 8.2 回测引擎（`eagle_eye.core.backtest`）

- 输入：`scheme_id`（策略方案）或临时 `strategy_id + params`（普通用户调参）、`symbol`（单只）、`frequency`（`1d`，默认；`5m` 预留）、`start_date`、`end_date`（默认近 2 年）、`initial_cash`（默认 100,000）、费用配置（默认：佣金 0.025% 最低 5 元；印花税 0.05% 仅卖出；过户费 0.001% 双向；均可调）、基准 `000300.SH`。
- 任务保存完整参数快照（策略方案定义快照、标的、日期、费用等），结果与方案后续修改无关。
- **数据喂给 Backtrader**：
  - 使用后复权 OHLCV；自定义 DataLine 额外携带 `open_raw, pre_close_raw, limit_up_raw, limit_down_raw, limit_up_adj, limit_down_adj, is_st`（用于撮合与涨跌停判断）。
  - 涨跌停价在**未复权价格空间**计算（`round(pre_close_raw × (1 ± limit_pct), 2)`）再乘以当日 `adj_factor` 转成后复权价供撮合比较。
  - 入场条件求值需要的预热数据（如 MA5、连续 3 日）从 `start_date` 前额外加载（默认 30 个交易日预热），但只在区间内产生交易。
- **A 股规则插件**（自研，单独模块 + 单元测试）：
  - **T+1**：自定义 Broker 记录每笔买入的成交日期；卖出数量只能来自"买入日期 < 今日"的持仓。日线下天然满足；5 分钟下显式校验。被 T+1 拒绝的卖单直接丢弃，由策略在后续 K 线重新评估。
  - **100 股整数倍**：自定义 Sizer，按可用资金向下取整到 100 股；资金不足买 1 手则不下单。
  - **涨跌停**：开盘即涨停（`open_adj ≥ limit_up_adj`）时买单不成交；开盘即跌停（`open_adj ≤ limit_down_adj`）时卖单不成交（保守规则）。涨跌幅比例同 6.2；`is_st` 用当日字段。
  - **停牌**：当日无 K 线则无法成交，持仓按最近收盘价估值；信号日次一交易日停牌 → 无法成交。
  - **执行时点**：K 线收盘产生信号，下一根 K 线开盘价成交（Backtrader 默认下一根开盘执行，禁用 cheat-on-open）。
  - **费用**：自定义 CommissionInfo 按成交额计算佣金（含最低 5 元）、卖出印花税、双向过户费，均从现金扣除。
  - **现金**：不足则拒绝/裁剪订单。
- **5 分钟支持（后续阶段）**：用户确认日线优先，当前三阶段只做日线；数据层保留 `min5/{symbol}.parquet` 布局与按需拉取接口，策略插件声明 `supported_frequencies`，后续阶段再实现 5 分钟回测/监控（届时 `pre_close_raw` 取上一交易日日线的 `pre_close`，T+1 在 5 分钟粒度显式校验）。

### 8.3 规则型策略（策略方案）与策略插件

**规则型策略 `definition_json`**：

```json
{
  "kind": "rule_based",
  "scope": {"type": "top_consecutive_boards", "params": {"top_n": 2, "min_boards": 2, "retention_days": 5}},
  "entry": {"logic": "AND", "children": [
    {"type": "consolidation_days", "params": {"days": 3, "max_amplitude_pct": 5.0, "max_change_pct": 3.0, "max_cum_change_pct": 5.0, "exclude_limit_days": true}},
    {"type": "ma_support", "params": {"ma_period": 5, "tolerance_pct": 0.5, "require_low_hold": true}}
  ]},
  "exit": {"type": "hold_days", "params": {"hold_days": 5}},
  "defaults": {"initial_cash": 100000, "fees": {"commission_rate": 0.00025, "min_commission": 5, "stamp_duty": 0.0005, "transfer_fee": 0.00001}}
}
```

- 入场条件树复用第二阶段的条件库（`daily_series` 条件）与同一可视化构建器；范围解析器复用第二阶段的 `ScopeResolverPlugin`。
- **历史回放（无前视偏差）**：回测时对区间内每个交易日 t，用截至 t 收盘可得的全市场数据计算 `in_scope(t)`——例如 `top_consecutive_boards`：该股票在 `[t − retention_days + 1, t]` 内任意一天进入过"当日连板数前 N（连板数 ≥ min_boards）"即 `in_scope(t)=true`。不依赖 t 之后的数据。
- **入场约定**：
  - 信号在 T 日收盘评估：`in_scope(T)` 且 `entry` 条件树成立。
  - T+1 开盘市价买入（100 股整数倍、资金约束）；T+1 停牌或开盘涨停 → 不成交，该信号**作废**，不追单。
  - 持仓期间忽略新的入场信号（不加仓）；卖出后可再次触发入场。
- **范围可配置**：规则型策略的 `scope` 可选任意范围解析器（`top_consecutive_boards`、`fixed_symbols`、`watchlist`、`all_a`）；内置回测实例沿用阶段二的范围（连板前 2 + 保留 5 日）；若想对任意股票只按买点形态回测，可新建 `scope=all_a`（或 `fixed_symbols`）的策略方案。
- **退出规则 `exit`**：
  - `hold_days`（默认）：买入日计为持有第 1 天，在第 N 个交易日**收盘**卖出（T+1 制度天然满足）。
  - 可选 `take_profit_stop_loss`：`take_profit_pct` / `stop_loss_pct` 从买入次日起每个交易日收盘评估（收盘收益 ≥ TP 或 ≤ −SL）→ 次日开盘市价卖出；开盘跌停卖不出则此后每个交易日开盘重试直至成交；未触发则到期日收盘卖出。
- **代码策略插件（`StrategyPlugin`）**：接口同 5.2；仅写信号逻辑，规则模块统一处理费用/涨跌停/T+1/100 股。提供示例插件 `sma_cross`（1d：快线上穿慢线下一根开盘买，fast < slow 下一根开盘卖）验证扩展机制。

### 8.4 回测实例：单只股票近两年买点胜率

内置策略方案（首次启动初始化，管理员可改可删；可由"从监控方案复制规则"生成）：

- 名称：`连板龙头震荡回踩5日线买点（回测）`
- 范围：`top_consecutive_boards(top_n=2, min_boards=2, retention_days=5)`（与监控实例一致）
- 入场：`AND[consolidation_days(3, 5%, 3%, 5%), ma_support(5, 0.5%, require_low_hold=true)]`（与监控实例一致）
- 退出：`hold_days=5`（买入后第 5 个交易日收盘卖出；实例默认配置，属于方案 `exit`，可改为其他持有天数或止盈止损）
- 费用：默认佣金 0.025% 最低 5 元、印花税 0.05%（卖出）、过户费 0.001%（双向）
- 用法：用户在回测页选择该策略方案 → 输入/搜索一只股票 → 日期区间默认近 2 年 → 提交 → 结果页。若选定股票在区间内没有进入过范围（0 个买点），页面明确提示"该股票未进入过连板前 2 范围"并列出区间内进入过范围的股票；也可改用 `scope=all_a` 的策略方案只按形态回测。

**胜率口径**（实例默认；退出规则由策略方案 `exit` 配置决定，胜率按所选退出规则产生的每笔交易统计）：

- 每笔交易净收益 = 卖出净收入 / 买入总成本 − 1（计入全部费用）；净收益 > 0 记为胜（内置实例默认：T+1 开盘买入，持有 5 个交易日，第 5 日收盘卖出）。
- 买点次数 = 成交的入场次数（未成交信号不计入）；胜率 = 胜的笔数 / 买点次数；同时展示平均净收益、盈亏比（平均盈利 / 平均亏损绝对值）、最大单笔盈利/亏损、累计收益、最大回撤。
- 指标按单只股票单利累加（每次满仓 100 股整数倍），净值曲线由逐笔收益累乘/累加得出（与交易明细一致）。

### 8.5 输出与结果页（第三阶段）

- 指标卡：买点次数、胜率、平均净收益、盈亏比、累计净收益、最大回撤、基准收益（可选）。
- 图表：净值曲线 vs 基准；K 线（前复权展示）+ 买卖点 `markPoint`（B/S）+ 成交量 + dataZoom。
- 交易明细表：信号日、买入日/买入价、卖出日/卖出价、持有交易日数、股数、费用、净收益、胜负、触发条件展示值。
- 回测历史列表（本人；admin 可看全部）：方案、标的、区间、状态、创建时间；失败显示错误信息。

### 8.6 API 与页面（第三阶段）

API（新增）：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/catalog/strategies` | 策略插件目录（含参数 schema） |
| GET/POST | `/schemes?kind=strategy` | 策略方案列表/新建（写操作 admin） |
| GET/PUT/DELETE | `/schemes/{id}`，POST `/clone`、`/enable`、`/disable` | 策略方案维护（admin） |
| POST | `/schemes/{id}/copy-from-monitor` | 从监控方案复制范围 + 条件树，生成规则型策略方案（admin） |
| POST | `/backtests` | 提交回测（`scheme_id` 或 `strategy_id + params`，加标的/频率/日期/资金/费用） |
| GET | `/backtests`，`/backtests/{id}`，`/backtests/{id}/result` | 任务列表/详情/结果 |
| DELETE | `/backtests/{id}` | 删除（本人或 admin） |
| GET | `/market/kline?symbol&frequency&start&end&adjust=qfq` | K 线（展示用前复权） |

页面（新增）：

| 路由 | 权限 | 内容 |
|---|---|---|
| `/strategies` | admin 维护，所有用户可看 | **策略方案**：列表 + 编辑器（规则型：范围解析器、入场条件树构建器、退出规则、默认资金/费用；插件型：参数表单自动生成）；新建/编辑/复制/启停/删除；"从监控方案复制规则"；"跑回测"入口 |
| `/backtest` | 所有用户 | 选择策略方案（默认参数，可临时改）→ 标的搜索、日期区间（默认近 2 年）、初始资金、费用设置折叠 → 提交；任务列表（状态轮询）→ 点击看结果；若 0 个买点，结果页提示原因与区间内符合范围的股票列表 |
| `/backtest/:id` | 所有用户 | 指标卡；净值 vs 基准曲线；K 线 + 买卖点 + 成交量；交易明细表 |

## 9. 非功能设计

- **时区与日期**：服务端统一 `Asia/Shanghai`；日期用 `YYYY-MM-DD` 字符串，时间戳存 ISO 字符串（本地时区）。
- **日志与可观测**：结构化日志（标准 logging）；数据更新、方案运行、回测任务每次都有状态记录并在网页可见；错误信息截断后展示。
- **安全**：JWT 密钥与 webhook 地址只放服务端；渠道配置仅 admin 可改且接口脱敏；CORS 仅允许前端来源；无用户代码执行面。
- **性能**：全市场查询走 DuckDB；宽表查询在 DuckDB 内过滤排序分页；单只股票回测数据量小；回测在 worker 进程执行不阻塞 API；条件树全市场求值一次扫描完成；盘中实时轮询每 30 秒一次全市场快照（单请求），轻量；页面轮询只读 SQLite 单行。
- **可扩展性**：插件注册表 + 方案表 + 条件树 + 范围解析器 + JSON Schema 驱动前端；新增插件不改 API/调度器/前端；方案运行时快照保证可复现。
- **配置**：`.env` / 环境变量：`DATA_DIR`、`DB_PATH`、`JWT_SECRET`、`ADMIN_USERNAME`、`ADMIN_PASSWORD`、`TZ=Asia/Shanghai`、`SITE_ADDRESS`（可选 Caddy）。

## 10. 已知限制与近似

1. 免费数据接口非官方，可能改版/限频；靠适配器 + 重试 + 校验 + 网页状态兜底，必要时升级 AkShare 版本或换源。
2. 涨跌停/连板按日线与规则推算；新股无涨跌幅期、北交所、退市整理期规则简化（实现时核对）；ST 状态历史来自 BaoStock `isST`、当日来自快照名称；停牌日打断连板。
3. 历史市值依赖股本变动历史推算（实现时验证数据源），缺失时为空；量比历史为 `volume / 前 5 日均量` 近似；概念/行业为当前分类，非历史时点。
4. 涨跌停成交按"开盘价触及涨/跌停价则拒绝成交"的保守近似，未模拟排队成交。
5. 前复权 K 线仅用于展示；回测引擎使用后复权价格，成交价展示时换算为前复权。
6. 监控实例配置盘中 14:45（实时快照拼临时日线，标注"盘中估算"，收盘前可能变化）与收盘后 15:20（完整日线确认）两个时点，同标的同日只通知一次；回测实例对应收盘确认信号（T+1 开盘买入），盘中估算信号不进入回测口径。`interval` 轮询为后续阶段。
7. 通知时点、震荡阈值、5 日线容差、保留期、退出规则与胜率口径等均属于方案 `definition_json` 的可配置属性，框架不写死；内置监控/回测实例的默认值见 7.3、8.4 与第 11 节。
8. 通知发送失败时无法再推送（只能网页查看失败记录）。
9. 漏跑补偿：scheduler 启动 + 交易日 08:30 遍历所有缺失交易日逐日补日线与补跑；eod 监控漏跑在数据就绪后补发并标注"补发"；若全程离线到收盘后则当日无法再补。
10. 回测仅单只股票；组合回测不在当前范围。
11. 5 分钟数据/回测/监控为后续阶段，当前三阶段只做日线（用户确认）。
12. 普通用户不能保存自己的方案，只能在跑回测时临时调参。
13. 选股/监控条件与范围解析受内置插件库限制；新增需要写插件（重启后自动出现在构建器）。
14. 盘中实时展示基于 30 秒轮询快照（非逐笔），东财快照有延迟；15:10 后以日线最终数据为准。
15. **数据来源与使用范围**：AkShare、BaoStock、东财/腾讯等免费接口为非官方公开数据，仅用于个人研究与熟人小范围分享；对外公开或商用前须自行确认各数据源条款与授权，必要时更换持牌数据源。

## 11. 我做的取舍（可推翻）

| 取舍 | 理由 |
|---|---|
| **信息要素清单**（6.3）：基础 + 行情 + 规模估值 + 分类 + 涨跌停特征 | 用户授权由我定；覆盖筛选排序常用维度，字段均可空（数据源缺失时显示"—"） |
| 涨跌停/连板以日线推算为准，涨停池仅作 enrich 与校验 | 历史 2 年可完整覆盖；东财涨停池历史接口可用性待验证 |
| 连板判定：按市场交易日历连续收盘涨停，停牌日断板；首板不计入连板 | 常见口径；新股无涨跌幅期按上市天数排除，不计入涨停/连板 |
| 历史市值用 `close × 股本（股本变动历史）` 推算，缺失留空 | 免费源没有直接历史市值；比用当前股本近似更准确 |
| 选股与监控共用一套条件树与求值器；监控范围用可插拔范围解析器 | 满足扩展性；回测直接复用同一条件库与范围解析 |
| 监控目标口径：每日取最近已完成交易日连板数前 2（连板数 ≥ 2），入选后保留 5 个交易日；并列按封板资金→成交额→代码 | 我对"最近一个交易日前连板最高的前两支"的解读，使断板后的震荡期仍可被持续监控；参数化可改 |
| "连续三日震荡"默认：3 日每日振幅 ≤ 5%、涨跌幅绝对值 ≤ 3%、3 日累计涨跌幅绝对值 ≤ 5%、期间无涨跌停 | 对"震荡"的可计算化默认口径；阈值均可在条件编辑器中调整 |
| "在 5 日支持线上"默认：收盘 ≥ MA5 且最低 ≥ MA5 × (1 − 0.5%) | 按"5 日均线作支撑、回踩不破"理解；容差可调；如你指"近 5 日最低价支撑"可改条件插件 |
| 监控实例默认触发器：盘中 `intraday_at` 14:45 + 收盘后 `eod` 15:20（用户确认两者都要；属方案配置，可改）；数据更新 15:10（重试 15:40/16:10/17:10） | 盘中可当日买入（临时日线估算并标注）；收盘后用完整日线确认；同标的同日只通知一次 |
| 盘中实时展示：交易日 09:25–11:35、12:55–15:05 每 30 秒全市场快照 → `realtime_pool`；页面轮询刷新 | 一次请求拿全市场，轻量；15:10 后以日线最终数据为准 |
| 同一入选周期内只通知一次（`suppress_repeat_in_cycle=true`） | 避免震荡期间连续多日重复提醒；可关 |
| 回测实例默认退出：T+1 开盘买入、持有 5 个交易日收盘卖出；净收益 > 0 为胜；计入费用（用户已确认；属方案 `exit` 配置，可改） | 与监控"收盘确认信号"对齐；持有天数可调 |
| 回测范围可配置：内置实例沿用阶段二范围；可新建 `scope=all_a` 只按形态回测；0 买点时页面提示并列出区间内符合范围的股票 | 避免用户选任意股票得到 0 个买点误以为程序故障；"根据阶段二实例"仍为默认 |
| 5 分钟数据/回测/监控延后（用户确认日线优先） | 控制当前三阶段范围；数据层与引擎保留接口 |
| 规则型策略（可视化）为主，代码策略插件为扩展 | 回测实例要"根据阶段二实例"，复用范围 + 条件树即可，无需写代码 |
| 方案由管理员维护，普通用户仅临时调参跑回测 | 小范围分享场景，避免权限与方案混乱 |
| 通知渠道做成插件实例（`channels` 表），监控方案绑定渠道 id | 支持多渠道、多方案复用；加渠道只写插件 |
| 调度器每 30 秒对账启停方案（APScheduler 内存 jobstore） | 无需重启即生效，规模足够 |
| SQLite + 进程轮询任务表，不用 Redis/Celery | 单机小规模足够；表结构不阻碍后续迁移 PostgreSQL/RQ |
| 登录用 JWT + 管理员建号，不做开放注册 | 给熟人/小范围使用，最小化且避免陌生人占资源 |
| 回测用后复权、展示用前复权 | 避免前复权的前视偏差；展示符合国内习惯 |
| 公网访问用可选 Caddy profile 做 HTTPS，默认内网 HTTP | 同时覆盖公网/内网两种部署 |
| UI 风格「盘面档案」：浅色为底 + 深色独立选色；红涨绿跌并强制符号/箭头辅助；「连板梯队」为唯一记忆点；图表系列色用已校验色板，涨跌语义色与系列色分离 | 符合 A 股用户语汇与红绿色盲可读性；避免模板化卡片风；配色经校验脚本验证 |
| 移动端适配策略：核心查看页（行情、个股、信号、回测结果）与回测提交页完整适配；方案/渠道复杂编辑器手机端只读并提示到电脑端 | 手机主要用来从微信通知点进来"看"；条件树等复杂编辑在手机上体验差、投入产出低 |
| UI 组件库与样式库：Element Plus（仅交互控件）+ Sass + CSS 变量令牌 + SFC scoped 样式；不用 Tailwind/UnoCSS/Naive UI；数据展示组件自研 | 令牌与 ECharts 主题共用一份 CSS 变量来源；避免默认皮肤绑定与 preflight 冲突；数据密集型展示需要自研组件 |
| 轻量版本化迁移（`migrations/` + `schema_migrations`）而非 Alembic | 依赖更少、够用；每阶段追加迁移文件，旧迁移不改 |
| 写 Parquet 统一由 scheduler 持 `market_writer` 锁执行，API 只入队 `job_requests` | 遵守单写者约束，避免并发写坏 Parquet；第三阶段 worker 复用锁机制 |
| API 契约用 OpenAPI 生成前端 TS 类型（`openapi-typescript`） | 避免手写类型与 Pydantic 模型漂移 |

## 12. 待实现时确认 / 留给构建者

- 验证 AkShare/BaoStock 当前函数名、字段与限额：`stock_zh_a_spot_em` 字段（今开、昨收、换手率、量比、总市值、流通市值、市盈率）；东财涨停池/跌停池/炸板池（`stock_zt_pool_em`、`stock_zt_pool_dtgc_em`、`stock_zt_pool_zbgc_em`）历史日期可用范围与字段；概念板块与成分股接口（`stock_board_concept_name_em`、`stock_board_concept_cons_em`）；行业板块/个股行业接口；股本变动历史接口（如 `stock_share_change_cninfo`）；BaoStock 日线 `turn`/`isST`/`tradestatus`/`preclose`/`pctChg`/`peTTM`/`pbMRQ` 字段的准确性与覆盖范围；`stock_zh_a_hist_min_em` 与 BaoStock 5 分钟覆盖范围。
- 涨跌停价四舍五入细节、各板块代码段判断、北交所代码段与涨跌幅、新股无涨跌幅期的交易日计算规则。
- 涨停池 enrich 字段的格式（封板时间 HH:MM:SS、涨停统计格式）与缺失处理。
- 验证东财全市场快照在盘中的更新频率与延迟、盘中涨停池接口可用性；30 秒轮询的限频与失败处理；实时涨停/炸板/连板判定与收盘数据的一致性核对。
- 条件树 JSON 结构细节、求值器短路/展示值收集方式、全市场截面求值性能。
- 插件自动发现与注册表实现细节；默认内置方案/渠道的初始化与幂等处理。
- 方案定义校验的字段级错误格式；前端条件构建器交互细节。
- 历史市值推算的股本时间线（除权日与股本变动日对齐）与缺失展示。
- 回补范围起始日期默认值（今天往前 2 年）与进度展示细节。
- 前端视觉细节按 5.9 执行，组件级微调（间距、动效时长）留给构建者；新增图表系列色须重新跑配色校验脚本。
- 部署机器（用户未定）：任何能跑 Docker 且交易日 15:20 / 9:25 在线的单机；需提供 `.env.example` 与启动说明。
- 5 分钟回测的绩效指标年化方式（默认 252×48）与展示口径。
- 单元测试框架用 pytest；测试数据用小规模合成数据 + 真实数据冒烟验证。
