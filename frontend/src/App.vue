<script setup lang="ts">
import { computed, onBeforeUnmount, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { LogOut, Moon, Sun } from "lucide-vue-next";

import { useBreakpoint } from "@/composables/useBreakpoint";
import { useTheme } from "@/composables/useTheme";
import { useAuthStore } from "@/stores/auth";
import { useMarketStore } from "@/stores/market";

const auth = useAuthStore();
const market = useMarketStore();
const route = useRoute();
const router = useRouter();
const { isMobile } = useBreakpoint();
const { theme, toggle } = useTheme();

const showShell = computed(() => auth.isAuthenticated && route.path !== "/login");
const mode = computed(() => market.realtimeStatus?.mode ?? "closed");
const modeLabel = computed(() => {
  if (mode.value === "realtime") return "盘中实时";
  if (mode.value === "final") return "收盘最终";
  return "非交易时段";
});
const dataTime = computed(() => {
  const raw = market.realtimeStatus?.data_time;
  if (!raw) return "";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw;
  return d.toLocaleTimeString("zh-CN", { hour12: false, timeZone: "Asia/Shanghai" });
});
const summary = computed(() => market.summary);
const topBoard = computed(() => {
  const ladder = market.summary?.ladder ?? [];
  const first = ladder[0];
  if (!first || !first.stocks || first.stocks.length === 0) return null;
  const stock = first.stocks[0];
  return stock ? { boards: first.boards, name: stock.name ?? stock.symbol } : null;
});

watch(
  () => auth.isAuthenticated,
  (authed) => {
    if (authed) {
      market.startPolling();
    } else {
      market.stopPolling();
    }
  },
  { immediate: true },
);
onBeforeUnmount(() => market.stopPolling());

function logout(): void {
  auth.logout();
  market.stopPolling();
  void router.push("/login");
}
</script>

<template>
  <div class="shell">
    <template v-if="showShell">
      <header class="nav">
        <div class="nav__left">
          <router-link to="/limit" class="brand">鹰眼</router-link>
          <nav v-if="!isMobile" class="nav__links">
            <router-link to="/limit" class="nav__link" active-class="nav__link--active">
              涨跌停行情
            </router-link>
            <router-link v-if="auth.isAdmin" to="/admin" class="nav__link" active-class="nav__link--active">
              管理
            </router-link>
          </nav>
        </div>
        <div class="nav__right">
          <button
            class="icon-btn"
            type="button"
            :aria-label="theme === 'dark' ? '切换浅色' : '切换深色'"
            @click="toggle"
          >
            <Moon v-if="theme === 'dark'" :size="18" :stroke-width="1.5" />
            <Sun v-else :size="18" :stroke-width="1.5" />
          </button>
          <span v-if="!isMobile && auth.user" class="nav__user">{{ auth.user.username }}</span>
          <button class="icon-btn" type="button" aria-label="退出登录" @click="logout">
            <LogOut :size="18" :stroke-width="1.5" />
          </button>
        </div>
      </header>
      <div class="tape" :class="`tape--${mode}`">
        <span class="tape__date ee-num">{{ market.realtimeStatus?.trade_date ?? "—" }}</span>
        <span class="tape__mode">
          <i class="tape__dot" />{{ modeLabel }}<template v-if="dataTime"> · {{ dataTime }}</template>
        </span>
        <span class="tape__count">涨停 <b class="ee-num ee-up">{{ summary?.limit_up_count ?? 0 }}</b></span>
        <span class="tape__count">跌停 <b class="ee-num ee-down">{{ summary?.limit_down_count ?? 0 }}</b></span>
        <span class="tape__count">连板 <b class="ee-num">{{ summary?.consecutive_count ?? 0 }}</b></span>
        <span v-if="topBoard" class="tape__count">
          最高 <b class="ee-num ee-up">{{ topBoard.boards }}板</b> {{ topBoard.name }}
        </span>
      </div>
      <main class="main">
        <router-view />
      </main>
      <nav v-if="isMobile" class="tabbar">
        <router-link to="/limit" class="tabbar__item" active-class="tabbar__item--active">行情</router-link>
        <router-link v-if="auth.isAdmin" to="/admin" class="tabbar__item" active-class="tabbar__item--active">
          管理
        </router-link>
      </nav>
    </template>
    <router-view v-else />
  </div>
</template>

<style scoped lang="scss">
.shell {
  min-height: 100dvh;
  display: flex;
  flex-direction: column;
}

.nav {
  height: var(--ee-nav-height);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 var(--ee-space-5);
  background: var(--ee-surface);
  border-bottom: 1px solid var(--ee-hairline);
}

.nav__left {
  display: flex;
  align-items: center;
  gap: var(--ee-space-6);
  min-width: 0;
}

.brand {
  color: var(--ee-ink);
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.nav__links {
  display: flex;
  gap: var(--ee-space-4);
}

.nav__link {
  color: var(--ee-ink-2);
  font-size: 14px;
  padding: 6px 2px;
  border-bottom: 2px solid transparent;
}

.nav__link--active {
  color: var(--ee-ink);
  border-bottom-color: var(--ee-primary);
}

.nav__right {
  display: flex;
  align-items: center;
  gap: var(--ee-space-3);
}

.nav__user {
  color: var(--ee-ink-2);
  font-size: 13px;
}

.icon-btn {
  width: 36px;
  height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid transparent;
  border-radius: var(--ee-radius-md);
  background: transparent;
  color: var(--ee-ink-2);
  cursor: pointer;
}

.icon-btn:hover {
  background: var(--ee-plane);
  color: var(--ee-ink);
}

.tape {
  height: var(--ee-tape-height);
  display: flex;
  align-items: center;
  gap: var(--ee-space-5);
  padding: 0 var(--ee-space-5);
  background: var(--ee-surface);
  border-bottom: 1px solid var(--ee-hairline);
  font-size: 12px;
  color: var(--ee-ink-2);
  white-space: nowrap;
  overflow-x: auto;
}

.tape__mode {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--ee-ink);
}

.tape__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ee-ink-2);
}

.tape--realtime .tape__dot {
  background: var(--ee-down);
}

.tape__count b {
  font-weight: 600;
}

.main {
  flex: 1;
  width: 100%;
  max-width: 1600px;
  margin: 0 auto;
  padding: var(--ee-space-5);
}

.tabbar {
  position: sticky;
  bottom: 0;
  display: flex;
  background: var(--ee-surface);
  border-top: 1px solid var(--ee-hairline);
  padding-bottom: env(safe-area-inset-bottom);
}

.tabbar__item {
  flex: 1;
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: var(--ee-ink-2);
  font-size: 13px;
}

.tabbar__item--active {
  color: var(--ee-primary);
  font-weight: 500;
}

@include mobile {
  .nav {
    height: 48px;
    padding: 0 var(--ee-space-4);
  }

  .icon-btn {
    width: 44px;
    height: 44px;
  }

  .tape {
    gap: var(--ee-space-4);
    padding: 0 var(--ee-space-4);
  }

  .main {
    padding: var(--ee-space-4);
    padding-bottom: var(--ee-space-6);
  }
}
</style>
