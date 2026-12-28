<script setup lang="ts">
import { computed } from "vue";

import { fmtTime } from "@/utils/format";

const props = defineProps<{ mode: string; dataTime?: string | null }>();
const label = computed(() => (props.mode === "realtime" ? "盘中实时" : "收盘最终"));
</script>

<template>
  <span class="badge" :class="`badge--${mode}`">
    <i class="badge__dot" />{{ label }}
    <template v-if="mode === 'realtime' && dataTime"> · {{ fmtTime(dataTime) }}</template>
  </span>
</template>

<style scoped>
.badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 2px 8px;
  border-radius: var(--ee-radius-sm);
  background: var(--ee-plane);
  color: var(--ee-ink-2);
  font-size: 12px;
}

.badge__dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ee-ink-2);
}

.badge--realtime {
  background: var(--ee-down-bg);
  color: var(--ee-ink);
}

.badge--realtime .badge__dot {
  background: var(--ee-down);
}
</style>
