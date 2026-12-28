<script setup lang="ts">
import type { LadderGroup } from "@/api/limit";

defineProps<{ ladder: LadderGroup[] }>();
const emit = defineEmits<{ select: [symbol: string] }>();

function tierClass(boards: number): string {
  const tier = Math.min(Math.max(boards, 2), 6);
  return `ladder__col--tier-${tier}`;
}
</script>

<template>
  <section class="ladder" aria-label="连板梯队">
    <div v-for="group in ladder" :key="group.boards" class="ladder__col" :class="tierClass(group.boards)">
      <div class="ladder__head">
        <span class="ladder__boards ee-num">{{ group.boards }}板</span>
        <span class="ladder__count ee-num">{{ group.stocks.length }} 只</span>
      </div>
      <div class="ladder__chips">
        <button
          v-for="stock in group.stocks"
          :key="stock.symbol"
          type="button"
          class="chip"
          @click="emit('select', stock.symbol)"
        >
          <span class="chip__name">{{ stock.name ?? stock.symbol }}</span>
          <span class="chip__meta ee-num">{{ stock.symbol }}</span>
          <span v-if="stock.industry" class="chip__industry">{{ stock.industry }}</span>
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped lang="scss">
.ladder {
  display: flex;
  gap: var(--ee-space-3);
  overflow-x: auto;
  padding-bottom: var(--ee-space-2);
}

.ladder__col {
  flex: 1 0 180px;
  min-width: 180px;
  padding: var(--ee-space-3);
  border-radius: var(--ee-radius-md);
  border: 1px solid var(--ee-hairline);
  background: var(--ee-up-bg);
}

.ladder__col--tier-2 {
  background: color-mix(in srgb, var(--ee-up) 8%, var(--ee-surface));
}

.ladder__col--tier-3 {
  background: color-mix(in srgb, var(--ee-up) 14%, var(--ee-surface));
}

.ladder__col--tier-4 {
  background: color-mix(in srgb, var(--ee-up) 20%, var(--ee-surface));
}

.ladder__col--tier-5 {
  background: color-mix(in srgb, var(--ee-up) 26%, var(--ee-surface));
}

.ladder__col--tier-6 {
  background: color-mix(in srgb, var(--ee-up) 32%, var(--ee-surface));
}

.ladder__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: var(--ee-space-2);
}

.ladder__boards {
  font-size: 16px;
  font-weight: 600;
  color: var(--ee-up);
}

.ladder__count {
  font-size: 12px;
  color: var(--ee-ink-2);
}

.ladder__chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--ee-space-2);
}

.chip {
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
  padding: 6px 10px;
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-sm);
  background: var(--ee-surface);
  color: var(--ee-ink);
  cursor: pointer;
  text-align: left;
}

.chip:hover {
  border-color: var(--ee-up);
}

.chip__name {
  font-size: 13px;
  font-weight: 500;
}

.chip__meta {
  font-size: 11px;
  color: var(--ee-ink-2);
}

.chip__industry {
  font-size: 11px;
  color: var(--ee-ink-2);
}

@include phone {
  .ladder {
    flex-direction: column;
    overflow-x: visible;
  }

  .ladder__col {
    flex: none;
    min-width: 0;
  }
}
</style>
