<script setup lang="ts">
defineProps<{ title?: string; description?: string }>();
</script>

<template>
  <div class="empty">
    <p class="empty__title">{{ title ?? "暂无数据" }}</p>
    <p v-if="description" class="empty__desc">{{ description }}</p>
    <slot />
  </div>
</template>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--ee-space-2);
  padding: var(--ee-space-7) var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
  text-align: center;
}

.empty__title {
  margin: 0;
  font-size: 16px;
  font-weight: 500;
}

.empty__desc {
  margin: 0;
  color: var(--ee-ink-2);
  font-size: 13px;
}
</style>
