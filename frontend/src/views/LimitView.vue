<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useRouter } from "vue-router";
import { Filter, RotateCcw } from "lucide-vue-next";

import {
  fetchDates,
  fetchLimitStocks,
  fetchSummary,
  type LimitFilterModel,
  type LimitQueryParams,
  type LimitStockItem,
  type LimitSummary,
} from "@/api/limit";
import EmptyState from "@/components/base/EmptyState.vue";
import ErrorNotice from "@/components/base/ErrorNotice.vue";
import ModeBadge from "@/components/base/ModeBadge.vue";
import LimitFilters from "@/components/market/LimitFilters.vue";
import LimitLadder from "@/components/market/LimitLadder.vue";
import { useBreakpoint } from "@/composables/useBreakpoint";
import { useRequest } from "@/composables/useRequest";
import { useAuthStore } from "@/stores/auth";
import { useMarketStore } from "@/stores/market";
import { fmtAmount, fmtPct, fmtPrice, fmtText } from "@/utils/format";

type Kind = "up" | "down" | "consecutive" | "broken";
type SortKey =
  | "consecutive_boards"
  | "close"
  | "pct_chg"
  | "amount"
  | "turnover_rate"
  | "volume_ratio"
  | "total_mv"
  | "circ_mv"
  | "list_days"
  | "first_seal_time";

const router = useRouter();
const store = useMarketStore();
const auth = useAuthStore();
const { isMobile } = useBreakpoint();

const tabs: { value: Kind; label: string }[] = [
  { value: "up", label: "涨停" },
  { value: "down", label: "跌停" },
  { value: "consecutive", label: "连板" },
  { value: "broken", label: "炸板" },
];

const sortOptions: { value: string; label: string }[] = [
  { value: "consecutive_boards:desc", label: "连板数从高到低" },
  { value: "amount:desc", label: "成交额从高到低" },
  { value: "pct_chg:desc", label: "涨跌幅从高到低" },
  { value: "turnover_rate:desc", label: "换手率从高到低" },
  { value: "circ_mv:desc", label: "流通市值从高到低" },
  { value: "circ_mv:asc", label: "流通市值从低到高" },
];

const emptySummary: LimitSummary = {
  limit_up_count: 0,
  limit_down_count: 0,
  broken_count: 0,
  consecutive_count: 0,
  max_boards: 0,
  ladder: [],
  mode: "final",
  data_time: null,
  trade_date: null,
};

function defaultFilters(): LimitFilterModel {
  return {
    board: "",
    industry: "",
    concept: "",
    is_st: "all",
    min_boards: null,
    min_mv: null,
    max_mv: null,
    min_amount: null,
    max_amount: null,
    min_turnover: null,
    max_turnover: null,
    min_volume_ratio: null,
    max_volume_ratio: null,
    keyword: "",
  };
}

const activeKind = ref<Kind>("up");
const selectedDate = ref("");
const availableDates = ref<string[]>([]);
const sortBy = ref<SortKey>("consecutive_boards");
const sortOrder = ref<"asc" | "desc">("desc");
const page = ref(1);
const pageSize = ref(50);
const autoRefresh = ref(true);
const filterDrawerOpen = ref(false);
const items = ref<LimitStockItem[]>([]);
const total = ref(0);
const appendNext = ref(false);
const initialized = ref(false);
const userPickedDate = ref(false);
const mobilePageSize = 20;
const filters = reactive<LimitFilterModel>(defaultFilters());

const datesReq = useRequest(fetchDates);
const summaryReq = useRequest(() => fetchSummary(selectedDate.value || undefined));

const listReq = useRequest(() => fetchLimitStocks(buildParams()));

watch(listReq.data, (data) => {
  if (!data) return;
  total.value = data.total;
  if (appendNext.value) {
    items.value = [...items.value, ...data.items];
    appendNext.value = false;
  } else {
    items.value = data.items;
  }
});

function hasNum(value: number | null | undefined): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function buildParams(): LimitQueryParams {
  const params: LimitQueryParams = {
    kind: activeKind.value,
    sort_by: sortBy.value,
    order: sortOrder.value,
    page: page.value,
    page_size: isMobile.value ? mobilePageSize : pageSize.value,
  };
  if (selectedDate.value) params.trade_date = selectedDate.value;
  if (filters.board) params.board = filters.board;
  if (filters.industry.trim()) params.industry = filters.industry.trim();
  if (filters.concept.trim()) params.concept = filters.concept.trim();
  if (filters.is_st !== "all") params.is_st = filters.is_st === "yes";
  if (hasNum(filters.min_boards)) params.min_boards = filters.min_boards;
  if (hasNum(filters.min_mv)) params.min_mv = filters.min_mv * 1e8;
  if (hasNum(filters.max_mv)) params.max_mv = filters.max_mv * 1e8;
  if (hasNum(filters.min_amount)) params.min_amount = filters.min_amount * 1e8;
  if (hasNum(filters.max_amount)) params.max_amount = filters.max_amount * 1e8;
  if (hasNum(filters.min_turnover)) params.min_turnover = filters.min_turnover;
  if (hasNum(filters.max_turnover)) params.max_turnover = filters.max_turnover;
  if (hasNum(filters.min_volume_ratio)) params.min_volume_ratio = filters.min_volume_ratio;
  if (hasNum(filters.max_volume_ratio)) params.max_volume_ratio = filters.max_volume_ratio;
  if (filters.keyword.trim()) params.keyword = filters.keyword.trim();
  return params;
}

let reloadTimer: ReturnType<typeof setTimeout> | null = null;
let refreshTimer: ReturnType<typeof setInterval> | null = null;

function reload(reset = true): void {
  if (reset) {
    page.value = 1;
    appendNext.value = false;
  }
  void listReq.run();
}

function scheduleReload(): void {
  if (reloadTimer) clearTimeout(reloadTimer);
  reloadTimer = setTimeout(() => {
    reload(true);
    if (selectedDate.value) void summaryReq.run();
  }, 250);
}

function onDateChange(): void {
  userPickedDate.value = true;
}

watch([activeKind, sortBy, sortOrder, selectedDate, isMobile], () => {
  if (initialized.value) scheduleReload();
});
watch(
  () => store.realtimeStatus?.trade_date,
  (newDate) => {
    if (!initialized.value || !newDate || userPickedDate.value) return;
    if (selectedDate.value !== newDate) selectedDate.value = newDate;
  },
);
watch(filters, () => {
  if (initialized.value) scheduleReload();
}, { deep: true });

const availableSet = computed(() => {
  const set = new Set<string>(availableDates.value);
  if (store.realtimeStatus?.trade_date) set.add(store.realtimeStatus.trade_date);
  return set;
});

function formatDate(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function disabledDate(d: Date): boolean {
  return !availableSet.value.has(formatDate(d));
}

const displaySummary = computed<LimitSummary>(() => {
  if (
    selectedDate.value &&
    selectedDate.value === store.realtimeStatus?.trade_date &&
    store.summary
  ) {
    return store.summary;
  }
  return summaryReq.data.value ?? store.summary ?? emptySummary;
});

const currentMode = computed<"realtime" | "final">(() => {
  if (listReq.data.value) return listReq.data.value.mode;
  if (selectedDate.value === store.realtimeStatus?.trade_date && store.realtimeStatus?.mode === "realtime") {
    return "realtime";
  }
  return "final";
});

const currentDataTime = computed<string | null>(() => {
  if (listReq.data.value?.data_time) return listReq.data.value.data_time;
  if (selectedDate.value === store.realtimeStatus?.trade_date) {
    return store.realtimeStatus?.data_time ?? null;
  }
  return null;
});

function goStock(symbol: string): void {
  void router.push(`/stock/${symbol}`);
}

function toggleSort(key: SortKey): void {
  if (sortBy.value === key) {
    sortOrder.value = sortOrder.value === "desc" ? "asc" : "desc";
  } else {
    sortBy.value = key;
    sortOrder.value = "desc";
  }
}

function sortIndicator(key: SortKey): string {
  if (sortBy.value !== key) return "";
  return sortOrder.value === "desc" ? "↓" : "↑";
}

const mobileSort = computed<string>({
  get: () => `${sortBy.value}:${sortOrder.value}`,
  set: (value: string) => {
    const [key, order] = value.split(":");
    if (key) sortBy.value = key as SortKey;
    sortOrder.value = order === "asc" ? "asc" : "desc";
  },
});

function resetFilters(): void {
  Object.assign(filters, defaultFilters());
}

interface Chip {
  key: string;
  label: string;
  clear: () => void;
}

const activeChips = computed<Chip[]>(() => {
  const chips: Chip[] = [];
  if (filters.board) {
    chips.push({ key: "board", label: `板块 ${filters.board}`, clear: () => (filters.board = "") });
  }
  if (filters.industry.trim()) {
    chips.push({
      key: "industry",
      label: `行业 ${filters.industry.trim()}`,
      clear: () => (filters.industry = ""),
    });
  }
  if (filters.concept.trim()) {
    chips.push({
      key: "concept",
      label: `概念 ${filters.concept.trim()}`,
      clear: () => (filters.concept = ""),
    });
  }
  if (filters.is_st !== "all") {
    chips.push({
      key: "is_st",
      label: filters.is_st === "yes" ? "仅 ST" : "非 ST",
      clear: () => (filters.is_st = "all"),
    });
  }
  if (hasNum(filters.min_boards)) {
    chips.push({
      key: "min_boards",
      label: `连板数 ≥ ${filters.min_boards}`,
      clear: () => (filters.min_boards = null),
    });
  }
  if (hasNum(filters.min_mv)) {
    chips.push({
      key: "min_mv",
      label: `流通市值 ≥ ${filters.min_mv} 亿`,
      clear: () => (filters.min_mv = null),
    });
  }
  if (hasNum(filters.max_mv)) {
    chips.push({
      key: "max_mv",
      label: `流通市值 ≤ ${filters.max_mv} 亿`,
      clear: () => (filters.max_mv = null),
    });
  }
  if (hasNum(filters.min_amount)) {
    chips.push({
      key: "min_amount",
      label: `成交额 ≥ ${filters.min_amount} 亿`,
      clear: () => (filters.min_amount = null),
    });
  }
  if (hasNum(filters.max_amount)) {
    chips.push({
      key: "max_amount",
      label: `成交额 ≤ ${filters.max_amount} 亿`,
      clear: () => (filters.max_amount = null),
    });
  }
  if (hasNum(filters.min_turnover)) {
    chips.push({
      key: "min_turnover",
      label: `换手率 ≥ ${filters.min_turnover}%`,
      clear: () => (filters.min_turnover = null),
    });
  }
  if (hasNum(filters.max_turnover)) {
    chips.push({
      key: "max_turnover",
      label: `换手率 ≤ ${filters.max_turnover}%`,
      clear: () => (filters.max_turnover = null),
    });
  }
  if (hasNum(filters.min_volume_ratio)) {
    chips.push({
      key: "min_volume_ratio",
      label: `量比 ≥ ${filters.min_volume_ratio}`,
      clear: () => (filters.min_volume_ratio = null),
    });
  }
  if (hasNum(filters.max_volume_ratio)) {
    chips.push({
      key: "max_volume_ratio",
      label: `量比 ≤ ${filters.max_volume_ratio}`,
      clear: () => (filters.max_volume_ratio = null),
    });
  }
  if (filters.keyword.trim()) {
    chips.push({
      key: "keyword",
      label: `关键词 ${filters.keyword.trim()}`,
      clear: () => (filters.keyword = ""),
    });
  }
  return chips;
});

function onPageChange(): void {
  appendNext.value = false;
  void listReq.run();
}

function onSizeChange(): void {
  page.value = 1;
  appendNext.value = false;
  void listReq.run();
}

function loadMore(): void {
  if (listReq.loading.value) return;
  appendNext.value = true;
  page.value += 1;
  void listReq.run();
}

function pctClass(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "";
  return value > 0 ? "ee-up" : "ee-down";
}

function pctArrow(value: number | null | undefined): string {
  if (value === null || value === undefined || value === 0) return "";
  return value > 0 ? "▲" : "▼";
}

function statusClass(status: string | null | undefined): string {
  if (status === "涨停") return "tag--up";
  if (status === "跌停") return "tag--down";
  if (status === "炸板") return "tag--broken";
  return "";
}

function boardTicks(boards: number | null | undefined): number[] {
  const n = Math.min(Math.max(boards ?? 0, 0), 7);
  return Array.from({ length: n }, (_, i) => i);
}

function startTimer(): void {
  if (refreshTimer) clearInterval(refreshTimer);
  refreshTimer = setInterval(() => {
    if (!autoRefresh.value) return;
    if (store.realtimeStatus?.mode === "realtime") {
      reload(true);
      if (selectedDate.value && selectedDate.value !== store.realtimeStatus?.trade_date) {
        void summaryReq.run();
      }
    }
  }, 15000);
}

onMounted(async () => {
  await datesReq.run();
  availableDates.value = datesReq.data.value ?? [];
  const latest = store.realtimeStatus?.trade_date ?? availableDates.value[0] ?? "";
  selectedDate.value = latest;
  initialized.value = true;
  reload(true);
  void summaryReq.run();
  startTimer();
});

onBeforeUnmount(() => {
  if (reloadTimer) clearTimeout(reloadTimer);
  if (refreshTimer) clearInterval(refreshTimer);
});
</script>

<template>
  <section class="limit">
    <header class="limit__head">
      <div class="limit__title-row">
        <h1 class="limit__title">涨跌停行情</h1>
        <ModeBadge :mode="currentMode" :data-time="currentDataTime" />
      </div>
      <div class="limit__controls">
        <el-date-picker
          v-model="selectedDate"
          type="date"
          value-format="YYYY-MM-DD"
          format="YYYY-MM-DD"
          :disabled-date="disabledDate"
          :clearable="false"
          placeholder="选择交易日"
          @change="onDateChange"
          size="small"
          style="width: 150px"
        />
        <label class="refresh">
          <el-switch v-model="autoRefresh" size="small" />
          <span>自动刷新</span>
        </label>
      </div>
    </header>

    <div class="stats">
      <div class="stat">
        <span class="stat__label">涨停家数</span>
        <b class="stat__value ee-num ee-up">{{ displaySummary.limit_up_count }}</b>
      </div>
      <div class="stat">
        <span class="stat__label">跌停家数</span>
        <b class="stat__value ee-num ee-down">{{ displaySummary.limit_down_count }}</b>
      </div>
      <div class="stat">
        <span class="stat__label">连板家数</span>
        <b class="stat__value ee-num">{{ displaySummary.consecutive_count }}</b>
      </div>
      <div class="stat">
        <span class="stat__label">最高连板</span>
        <b class="stat__value ee-num ee-up">{{ displaySummary.max_boards }}</b>
      </div>
      <div class="stat">
        <span class="stat__label">炸板家数</span>
        <b class="stat__value ee-num stat__value--amber">{{ displaySummary.broken_count }}</b>
      </div>
    </div>

    <div class="tabs" role="tablist">
      <button
        v-for="tab in tabs"
        :key="tab.value"
        type="button"
        role="tab"
        class="tabs__btn"
        :class="{ 'tabs__btn--active': activeKind === tab.value }"
        :aria-selected="activeKind === tab.value"
        @click="activeKind = tab.value"
      >
        {{ tab.label }}
      </button>
      <el-button v-if="isMobile" class="tabs__filter" size="small" @click="filterDrawerOpen = true">
        <Filter :size="14" :stroke-width="1.5" />
        <span>筛选</span>
      </el-button>
    </div>

    <LimitLadder
      v-if="activeKind === 'consecutive' && displaySummary.ladder.length"
      :ladder="displaySummary.ladder"
      @select="goStock"
    />

    <div v-if="isMobile && activeChips.length" class="chips">
      <button
        v-for="chip in activeChips"
        :key="chip.key"
        type="button"
        class="chip"
        @click="chip.clear()"
      >
        {{ chip.label }} ×
      </button>
    </div>

    <div v-if="!isMobile" class="filters-bar">
      <LimitFilters :model="filters" />
      <el-button size="small" @click="resetFilters">
        <RotateCcw :size="14" :stroke-width="1.5" />
        <span>重置</span>
      </el-button>
    </div>

    <div v-if="isMobile" class="mobile-sort">
      <el-select v-model="mobileSort" size="small" style="width: 180px">
        <el-option v-for="opt in sortOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
      </el-select>
    </div>

    <div v-if="listReq.loading.value && items.length === 0" class="skeleton">
      <el-skeleton :rows="8" animated />
    </div>
    <ErrorNotice
      v-else-if="listReq.error.value"
      :message="listReq.error.value.message"
      @retry="reload(true)"
    />
    <EmptyState
      v-else-if="items.length === 0"
      :title="availableDates.length === 0 ? '尚无行情数据' : '暂无数据'"
      :description="
        availableDates.length === 0
          ? '先运行历史回补（管理员在「管理」页触发，或命令行 eagle-eye backfill）'
          : '该交易日没有符合条件的股票，调整筛选条件或选择其他日期'
      "
    >
      <el-button
        v-if="auth.isAdmin && availableDates.length === 0"
        size="small"
        type="primary"
        @click="router.push('/admin')"
      >
        前往数据管理
      </el-button>
    </EmptyState>
    <template v-else>
      <div v-if="!isMobile" class="table-wrap">
        <table class="stock-table">
          <thead>
            <tr>
              <th>代码</th>
              <th>名称</th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('close')">
                  收盘价 {{ sortIndicator("close") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('pct_chg')">
                  涨跌幅 {{ sortIndicator("pct_chg") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('consecutive_boards')">
                  连板数 {{ sortIndicator("consecutive_boards") }}
                </button>
              </th>
              <th>涨停统计</th>
              <th class="is-num">封板资金</th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('first_seal_time')">
                  首次封板 {{ sortIndicator("first_seal_time") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('amount')">
                  成交额 {{ sortIndicator("amount") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('turnover_rate')">
                  换手率 {{ sortIndicator("turnover_rate") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('volume_ratio')">
                  量比 {{ sortIndicator("volume_ratio") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('circ_mv')">
                  流通市值 {{ sortIndicator("circ_mv") }}
                </button>
              </th>
              <th class="is-num">
                <button type="button" class="th-btn" @click="toggleSort('total_mv')">
                  总市值 {{ sortIndicator("total_mv") }}
                </button>
              </th>
              <th>行业</th>
              <th>板块</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in items" :key="row.symbol" class="row" @click="goStock(row.symbol)">
              <td class="ee-num">{{ row.symbol }}</td>
              <td>{{ row.name ?? "—" }}</td>
              <td class="is-num ee-num">{{ fmtPrice(row.close) }}</td>
              <td class="is-num ee-num" :class="pctClass(row.pct_chg)">
                {{ pctArrow(row.pct_chg) }} {{ fmtPct(row.pct_chg) }}
              </td>
              <td class="is-num">
                <span class="boards">
                  <i v-for="n in boardTicks(row.consecutive_boards)" :key="n" class="boards__tick" />
                  <span class="ee-num">{{ row.consecutive_boards ?? 0 }}</span>
                </span>
              </td>
              <td>{{ fmtText(row.zt_stat) }}</td>
              <td class="is-num ee-num">{{ fmtAmount(row.seal_amount) }}</td>
              <td class="is-num ee-num">{{ fmtText(row.first_seal_time) }}</td>
              <td class="is-num ee-num">{{ fmtAmount(row.amount) }}</td>
              <td class="is-num ee-num">{{ fmtText(row.turnover_rate) }}%</td>
              <td class="is-num ee-num">{{ fmtPrice(row.volume_ratio) }}</td>
              <td class="is-num ee-num">{{ fmtAmount(row.circ_mv) }}</td>
              <td class="is-num ee-num">{{ fmtAmount(row.total_mv) }}</td>
              <td>{{ fmtText(row.industry) }}</td>
              <td>{{ fmtText(row.board) }}</td>
              <td>
                <span class="tag" :class="statusClass(row.limit_status)">
                  {{ fmtText(row.limit_status) }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-else class="cards">
        <button
          v-for="row in items"
          :key="row.symbol"
          type="button"
          class="card"
          @click="goStock(row.symbol)"
        >
          <div class="card__top">
            <div class="card__title">
              <span class="card__name">{{ row.name ?? "—" }}</span>
              <span class="card__symbol ee-num">{{ row.symbol }}</span>
            </div>
            <div class="card__tags">
              <span v-if="row.board" class="mini-tag">{{ row.board }}</span>
              <span v-if="row.is_st" class="mini-tag mini-tag--st">ST</span>
            </div>
          </div>
          <div class="card__price">
            <span class="card__close ee-num">{{ fmtPrice(row.close) }}</span>
            <span class="card__pct ee-num" :class="pctClass(row.pct_chg)">
              {{ pctArrow(row.pct_chg) }} {{ fmtPct(row.pct_chg) }}
            </span>
            <span class="boards boards--card">
              <i v-for="n in boardTicks(row.consecutive_boards)" :key="n" class="boards__tick" />
              <span class="ee-num">{{ row.consecutive_boards ?? 0 }}板</span>
            </span>
          </div>
          <div class="card__grid">
            <span class="card__k">成交额</span>
            <span class="card__v ee-num">{{ fmtAmount(row.amount) }}</span>
            <span class="card__k">换手率</span>
            <span class="card__v ee-num">{{ fmtText(row.turnover_rate) }}%</span>
            <span class="card__k">流通市值</span>
            <span class="card__v ee-num">{{ fmtAmount(row.circ_mv) }}</span>
            <span class="card__k">行业</span>
            <span class="card__v">{{ fmtText(row.industry) }}</span>
          </div>
        </button>
      </div>

      <div class="pager">
        <el-pagination
          v-if="!isMobile"
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[50, 100, 200]"
          layout="total, sizes, prev, pager, next"
          @current-change="onPageChange"
          @size-change="onSizeChange"
        />
        <div v-else class="load-more">
          <span class="load-more__info ee-num">已显示 {{ items.length }} / {{ total }}</span>
          <el-button
            v-if="items.length < total"
            :loading="listReq.loading.value"
            size="small"
            @click="loadMore"
          >
            加载更多
          </el-button>
        </div>
      </div>
    </template>

    <el-drawer v-model="filterDrawerOpen" direction="btt" size="82%" title="筛选条件">
      <LimitFilters :model="filters" />
      <template #footer>
        <el-button @click="resetFilters">重置</el-button>
        <el-button type="primary" @click="filterDrawerOpen = false">完成</el-button>
      </template>
    </el-drawer>
  </section>
</template>

<style scoped lang="scss">
.limit {
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-4);
}

.limit__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ee-space-4);
  flex-wrap: wrap;
}

.limit__title-row {
  display: flex;
  align-items: center;
  gap: var(--ee-space-3);
}

.limit__title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  line-height: 1.4;
}

.limit__controls {
  display: flex;
  align-items: center;
  gap: var(--ee-space-4);
}

.refresh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--ee-ink-2);
  font-size: 12px;
}

.stats {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--ee-space-3);
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--ee-space-3) var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.stat__label {
  font-size: 12px;
  color: var(--ee-ink-2);
}

.stat__value {
  font-size: 28px;
  font-weight: 600;
  line-height: 1.2;
}

.stat__value--amber {
  color: var(--ee-amber);
}

.tabs {
  display: flex;
  align-items: center;
  gap: var(--ee-space-2);
  border-bottom: 1px solid var(--ee-hairline);
}

.tabs__btn {
  padding: 8px 14px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--ee-ink-2);
  font-size: 14px;
  cursor: pointer;
}

.tabs__btn--active {
  color: var(--ee-ink);
  font-weight: 600;
  border-bottom-color: var(--ee-primary);
}

.tabs__filter {
  margin-left: auto;
}

.filters-bar {
  display: flex;
  align-items: flex-end;
  gap: var(--ee-space-3);
  padding: var(--ee-space-3) var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
  overflow-x: auto;
}

.mobile-sort {
  display: flex;
  justify-content: flex-end;
}

.skeleton {
  padding: var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.table-wrap {
  overflow-x: auto;
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.stock-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.stock-table th {
  position: sticky;
  top: 0;
  padding: 8px 10px;
  background: var(--ee-surface);
  color: var(--ee-ink-2);
  font-size: 12px;
  font-weight: 500;
  text-align: left;
  white-space: nowrap;
  border-bottom: 1px solid var(--ee-hairline);
}

.stock-table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--ee-hairline);
  white-space: nowrap;
}

.stock-table tbody tr:last-child td {
  border-bottom: none;
}

.stock-table .is-num {
  text-align: right;
}

.th-btn {
  border: none;
  background: transparent;
  padding: 0;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.th-btn:hover {
  color: var(--ee-ink);
}

.row {
  cursor: pointer;
}

.row:hover {
  background: var(--ee-plane);
}

.boards {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.boards__tick {
  width: 4px;
  height: 12px;
  border-radius: 1px;
  background: var(--ee-up);
}

.boards--card {
  margin-left: auto;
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

.cards {
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-3);
}

.card {
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-2);
  width: 100%;
  padding: var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
  color: var(--ee-ink);
  text-align: left;
  cursor: pointer;
}

.card__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--ee-space-2);
}

.card__title {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.card__name {
  font-size: 15px;
  font-weight: 600;
}

.card__symbol {
  font-size: 12px;
  color: var(--ee-ink-2);
}

.card__tags {
  display: flex;
  gap: 4px;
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

.card__price {
  display: flex;
  align-items: baseline;
  gap: var(--ee-space-3);
}

.card__close {
  font-size: 22px;
  font-weight: 600;
}

.card__pct {
  font-size: 15px;
  font-weight: 500;
}

.card__grid {
  display: grid;
  grid-template-columns: auto 1fr auto 1fr;
  gap: 4px var(--ee-space-3);
  font-size: 12px;
}

.card__k {
  color: var(--ee-ink-2);
}

.card__v {
  text-align: right;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--ee-space-2);
}

.chip {
  padding: 4px 10px;
  min-height: 32px;
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-sm);
  background: var(--ee-surface);
  color: var(--ee-ink);
  font-size: 12px;
  cursor: pointer;
}

.pager {
  display: flex;
  justify-content: flex-end;
}

.load-more {
  display: flex;
  align-items: center;
  gap: var(--ee-space-3);
}

.load-more__info {
  color: var(--ee-ink-2);
  font-size: 12px;
}

@include mobile {
  .stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@include phone {
  .limit__head {
    align-items: flex-start;
  }

  .tabs__btn {
    min-height: 44px;
  }

  .chip {
    min-height: 44px;
  }

  .stat {
    padding: var(--ee-space-2) var(--ee-space-3);
  }

  .stat__value {
    font-size: 22px;
  }

  .pager {
    justify-content: center;
  }
}
</style>
