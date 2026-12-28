<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import dayjs from "dayjs";
import type { EChartsCoreOption } from "echarts/core";

import { fetchKline, fetchStockDetail } from "@/api/stock";
import EmptyState from "@/components/base/EmptyState.vue";
import ErrorNotice from "@/components/base/ErrorNotice.vue";
import EChartBase from "@/components/charts/EChartBase.vue";
import { useBreakpoint } from "@/composables/useBreakpoint";
import { useRequest } from "@/composables/useRequest";
import { useTheme } from "@/composables/useTheme";
import { cssVar, readEChartsTokens } from "@/styles/echarts-theme";
import { fmtAmount, fmtPct, fmtPrice, fmtText } from "@/utils/format";

interface FieldDef {
  label: string;
  value: string;
  group: "primary" | "limit";
}

const route = useRoute();
const { isMobile } = useBreakpoint();
const { theme } = useTheme();

const symbol = computed(() => {
  const raw = route.params.symbol;
  return Array.isArray(raw) ? (raw[0] ?? "") : (raw ?? "");
});
const adjust = ref<"qfq" | "none">("qfq");
const showMore = ref(false);
const startDate = dayjs().subtract(180, "day").format("YYYY-MM-DD");
const endDate = dayjs().format("YYYY-MM-DD");

const detailReq = useRequest(() => fetchStockDetail(symbol.value));
const klineReq = useRequest(() =>
  fetchKline(symbol.value, { adjust: adjust.value, start: startDate, end: endDate }),
);

onMounted(() => {
  void detailReq.run();
  void klineReq.run();
});
watch(symbol, () => {
  showMore.value = false;
  void detailReq.run();
  void klineReq.run();
});
watch(adjust, () => {
  void klineReq.run();
});

const info = computed<Record<string, unknown>>(() => detailReq.data.value?.info ?? {});
const recentLimits = computed(() => detailReq.data.value?.recent_limits ?? []);
const name = computed(() => String(info.value.name ?? symbol.value));
const board = computed(() => (info.value.board ? String(info.value.board) : ""));
const isSt = computed(() => Boolean(info.value.is_st));
const industry = computed(() => (info.value.industry ? String(info.value.industry) : ""));
const concepts = computed<string[]>(() =>
  Array.isArray(info.value.concepts) ? (info.value.concepts as unknown[]).map(String) : [],
);

function numText(key: string, fmt: (v: number | null | undefined) => string): string {
  const value = info.value[key];
  if (typeof value === "number") return fmt(value);
  if (typeof value === "string" && value !== "" && !Number.isNaN(Number(value))) {
    return fmt(Number(value));
  }
  return "—";
}

function pctText(key: string): string {
  const value = info.value[key];
  if (typeof value !== "number") return "—";
  return `${value.toFixed(2)}%`;
}

function textOf(key: string): string {
  const value = info.value[key];
  if (value === null || value === undefined || value === "") return "—";
  return String(value);
}

const fields = computed<FieldDef[]>(() => [
  { label: "收盘价", value: numText("close", fmtPrice), group: "primary" },
  { label: "涨跌幅", value: numText("pct_chg", fmtPct), group: "primary" },
  { label: "开盘", value: numText("open", fmtPrice), group: "primary" },
  { label: "最高", value: numText("high", fmtPrice), group: "primary" },
  { label: "最低", value: numText("low", fmtPrice), group: "primary" },
  { label: "昨收", value: numText("pre_close", fmtPrice), group: "primary" },
  { label: "振幅", value: pctText("amplitude"), group: "primary" },
  { label: "成交量", value: numText("volume", fmtAmount), group: "primary" },
  { label: "成交额", value: numText("amount", fmtAmount), group: "primary" },
  { label: "换手率", value: pctText("turnover_rate"), group: "primary" },
  { label: "量比", value: numText("volume_ratio", fmtPrice), group: "primary" },
  { label: "总市值", value: numText("total_mv", fmtAmount), group: "primary" },
  { label: "流通市值", value: numText("circ_mv", fmtAmount), group: "primary" },
  { label: "市盈率", value: numText("pe_ttm", fmtPrice), group: "primary" },
  { label: "市净率", value: numText("pb_mrq", fmtPrice), group: "primary" },
  { label: "上市天数", value: textOf("list_days"), group: "primary" },
  { label: "连板数", value: textOf("consecutive_boards"), group: "limit" },
  { label: "涨停价", value: numText("limit_up_price", fmtPrice), group: "limit" },
  { label: "跌停价", value: numText("limit_down_price", fmtPrice), group: "limit" },
  { label: "封板资金", value: numText("seal_amount", fmtAmount), group: "limit" },
  { label: "首次封板", value: textOf("first_seal_time"), group: "limit" },
  { label: "最后封板", value: textOf("last_seal_time"), group: "limit" },
  { label: "炸板次数", value: textOf("open_times"), group: "limit" },
  { label: "涨停统计", value: textOf("zt_stat"), group: "limit" },
  { label: "近10日涨停", value: textOf("zt_count_10d"), group: "limit" },
]);

const visibleFields = computed<FieldDef[]>(() => {
  if (isMobile.value && !showMore.value) {
    return fields.value.filter((f) => f.group === "primary");
  }
  return fields.value;
});

const limitThreshold = computed(() => {
  if (board.value === "创业板" || board.value === "科创板") return 19.5;
  if (board.value === "北交所") return 29.5;
  if (isSt.value) return 4.8;
  return 9.5;
});

const chartOption = computed<EChartsCoreOption>(() => {
  const currentTheme = theme.value;
  void currentTheme;
  const items = klineReq.data.value?.items ?? [];
  if (items.length === 0) return {};
  const t = readEChartsTokens();
  const onFill = cssVar("--ee-on-fill", "#ffffff");
  const dates = items.map((i) => i.trade_date ?? "");
  const candles = items.map((i) => [i.open ?? 0, i.close ?? 0, i.low ?? 0, i.high ?? 0]);
  const volumes = items.map((i) => ({
    value: i.volume ?? 0,
    itemStyle: { color: (i.close ?? 0) >= (i.open ?? 0) ? t.up : t.down },
  }));
  const limitPoints = items
    .filter((i) => (i.pct_chg ?? 0) >= limitThreshold.value)
    .map((i) => ({ coord: [i.trade_date ?? "", i.high ?? 0], value: "涨停" }));
  return {
    animation: false,
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "cross" },
      backgroundColor: t.surface,
      borderColor: t.hairline,
      textStyle: { color: t.ink, fontSize: 12 },
    },
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    grid: [
      { left: 56, right: 16, top: 24, height: "56%" },
      { left: 56, right: 16, top: "70%", height: "18%" },
    ],
    xAxis: [
      {
        type: "category",
        data: dates,
        boundaryGap: true,
        axisLine: { lineStyle: { color: t.hairline } },
        axisTick: { show: false },
        axisLabel: { color: t.ink2, fontSize: 11 },
      },
      {
        type: "category",
        gridIndex: 1,
        data: dates,
        axisLine: { lineStyle: { color: t.hairline } },
        axisTick: { show: false },
        axisLabel: { show: false },
      },
    ],
    yAxis: [
      {
        scale: true,
        splitLine: { lineStyle: { color: t.hairline } },
        axisLabel: { color: t.ink2, fontSize: 11 },
      },
      {
        gridIndex: 1,
        scale: true,
        splitNumber: 2,
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
      },
    ],
    dataZoom: [
      { type: "inside", xAxisIndex: [0, 1], start: 40, end: 100 },
      {
        type: "slider",
        xAxisIndex: [0, 1],
        bottom: 4,
        height: 18,
        start: 40,
        end: 100,
        borderColor: t.hairline,
        textStyle: { color: t.ink2 },
      },
    ],
    series: [
      {
        type: "candlestick",
        name: "K线",
        data: candles,
        itemStyle: { color: t.up, color0: t.down, borderColor: t.up, borderColor0: t.down },
        markPoint: {
          symbol: "pin",
          symbolSize: 34,
          label: { color: onFill, fontSize: 10 },
          itemStyle: { color: t.up },
          data: limitPoints,
        },
      },
      { type: "bar", name: "成交量", xAxisIndex: 1, yAxisIndex: 1, data: volumes },
    ],
  } as EChartsCoreOption;
});

function statusClass(status: string | null | undefined): string {
  if (status === "涨停") return "tag--up";
  if (status === "跌停") return "tag--down";
  if (status === "炸板") return "tag--broken";
  return "";
}

function pctClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "";
  return value > 0 ? "ee-up" : "ee-down";
}
</script>

<template>
  <section class="stock">
    <header class="stock__head">
      <div class="stock__title">
        <h1 class="stock__name">{{ name }}</h1>
        <span class="stock__symbol ee-num">{{ symbol }}</span>
        <span v-if="board" class="mini-tag">{{ board }}</span>
        <span v-if="isSt" class="mini-tag mini-tag--st">ST</span>
      </div>
      <div class="stock__tags">
        <span v-if="industry" class="mini-tag">{{ industry }}</span>
        <span v-for="c in concepts" :key="c" class="mini-tag">{{ c }}</span>
      </div>
    </header>

    <div v-if="detailReq.loading.value && !detailReq.data.value" class="skeleton">
      <el-skeleton :rows="5" animated />
    </div>
    <ErrorNotice
      v-else-if="detailReq.error.value"
      :message="detailReq.error.value.message"
      @retry="detailReq.run()"
    />
    <template v-else-if="detailReq.data.value">
      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">信息要素</h2>
          <button v-if="isMobile" type="button" class="link-btn" @click="showMore = !showMore">
            {{ showMore ? "收起" : "展开更多" }}
          </button>
        </div>
        <dl class="fields">
          <div v-for="f in visibleFields" :key="f.label" class="field">
            <dt class="field__label">{{ f.label }}</dt>
            <dd class="field__value ee-num">{{ f.value }}</dd>
          </div>
        </dl>
      </section>

      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">K 线（近 120 交易日）</h2>
          <el-radio-group v-model="adjust" size="small">
            <el-radio-button value="qfq">前复权</el-radio-button>
            <el-radio-button value="none">不复权</el-radio-button>
          </el-radio-group>
        </div>
        <div v-if="klineReq.loading.value && !klineReq.data.value" class="skeleton">
          <el-skeleton :rows="6" animated />
        </div>
        <ErrorNotice
          v-else-if="klineReq.error.value"
          :message="klineReq.error.value.message"
          @retry="klineReq.run()"
        />
        <EmptyState
          v-else-if="(klineReq.data.value?.items.length ?? 0) === 0"
          title="暂无 K 线数据"
          description="该股票在所选区间内没有日线数据"
        />
        <EChartBase v-else :option="chartOption" :height="isMobile ? '320px' : '420px'" />
      </section>

      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">最近涨跌停 / 连板记录</h2>
        </div>
        <EmptyState v-if="recentLimits.length === 0" title="暂无涨跌停记录" />
        <div v-else-if="!isMobile" class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>交易日</th>
                <th>状态</th>
                <th class="is-num">连板数</th>
                <th class="is-num">收盘价</th>
                <th class="is-num">涨跌幅</th>
                <th class="is-num">成交额</th>
                <th class="is-num">换手率</th>
                <th class="is-num">封板资金</th>
                <th>首次封板</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in recentLimits" :key="row.trade_date ?? ''">
                <td class="ee-num">{{ fmtText(row.trade_date) }}</td>
                <td>
                  <span class="tag" :class="statusClass(row.limit_status)">
                    {{ fmtText(row.limit_status) }}
                  </span>
                </td>
                <td class="is-num ee-num">{{ row.consecutive_boards ?? 0 }}</td>
                <td class="is-num ee-num">{{ fmtPrice(row.close) }}</td>
                <td class="is-num ee-num" :class="pctClass(row.pct_chg)">{{ fmtPct(row.pct_chg) }}</td>
                <td class="is-num ee-num">{{ fmtAmount(row.amount) }}</td>
                <td class="is-num ee-num">{{ fmtText(row.turnover_rate) }}%</td>
                <td class="is-num ee-num">{{ fmtAmount(row.seal_amount) }}</td>
                <td class="ee-num">{{ fmtText(row.first_seal_time) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <ul v-else class="recent-list">
          <li v-for="row in recentLimits" :key="row.trade_date ?? ''" class="recent-item">
            <div class="recent-item__left">
              <span class="ee-num">{{ fmtText(row.trade_date) }}</span>
              <span class="tag" :class="statusClass(row.limit_status)">{{ fmtText(row.limit_status) }}</span>
            </div>
            <div class="recent-item__right">
              <span class="ee-num">{{ fmtPrice(row.close) }}</span>
              <span class="ee-num" :class="pctClass(row.pct_chg)">{{ fmtPct(row.pct_chg) }}</span>
              <span class="ee-num recent-item__boards">{{ row.consecutive_boards ?? 0 }}板</span>
            </div>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<style scoped>
.stock {
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-4);
}

.stock__head {
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-2);
}

.stock__title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--ee-space-2);
}

.stock__name {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  line-height: 1.4;
}

.stock__symbol {
  color: var(--ee-ink-2);
  font-size: 14px;
}

.stock__tags {
  display: flex;
  flex-wrap: wrap;
  gap: var(--ee-space-2);
}

.mini-tag {
  padding: 1px 6px;
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-sm);
  font-size: 11px;
  color: var(--ee-ink-2);
}

.mini-tag--st {
  border-color: var(--ee-amber);
  color: var(--ee-amber);
}

.panel {
  padding: var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.panel__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ee-space-3);
  margin-bottom: var(--ee-space-3);
}

.panel__title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}

.link-btn {
  border: none;
  background: transparent;
  color: var(--ee-primary);
  font-size: 13px;
  cursor: pointer;
}

.fields {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--ee-space-3) var(--ee-space-4);
  margin: 0;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.field__label {
  font-size: 12px;
  color: var(--ee-ink-2);
}

.field__value {
  margin: 0;
  font-size: 14px;
  font-weight: 500;
}

.skeleton {
  padding: var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.table-wrap {
  overflow-x: auto;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.data-table th {
  padding: 8px 10px;
  color: var(--ee-ink-2);
  font-size: 12px;
  font-weight: 500;
  text-align: left;
  white-space: nowrap;
  border-bottom: 1px solid var(--ee-hairline);
}

.data-table td {
  padding: 8px 10px;
  white-space: nowrap;
  border-bottom: 1px solid var(--ee-hairline);
}

.data-table tbody tr:last-child td {
  border-bottom: none;
}

.data-table .is-num {
  text-align: right;
}

.tag {
  display: inline-flex;
  padding: 1px 6px;
  border-radius: var(--ee-radius-sm);
  font-size: 12px;
  background: var(--ee-plane);
  color: var(--ee-ink-2);
}

.tag--up {
  background: var(--ee-up-bg);
  color: var(--ee-up);
}

.tag--down {
  background: var(--ee-down-bg);
  color: var(--ee-down);
}

.tag--broken {
  background: color-mix(in srgb, var(--ee-amber) 14%, transparent);
  color: var(--ee-amber);
}

.recent-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-2);
}

.recent-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ee-space-2);
  padding: var(--ee-space-2) 0;
  border-bottom: 1px solid var(--ee-hairline);
  font-size: 13px;
}

.recent-item:last-child {
  border-bottom: none;
}

.recent-item__left,
.recent-item__right {
  display: inline-flex;
  align-items: center;
  gap: var(--ee-space-2);
}

.recent-item__boards {
  color: var(--ee-up);
  font-weight: 600;
}

@media (max-width: 1279px) {
  .fields {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }
}

@media (max-width: 767px) {
  .fields {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .panel {
    padding: var(--ee-space-3);
  }
}
</style>
