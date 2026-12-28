<script setup lang="ts">
defineProps<{ message: string }>();
const emit = defineEmits<{ retry: [] }>();
</script>

<template>
  <div class="notice" role="alert">
    <p class="notice__msg">{{ message }}</p>
    <el-button size="small" @click="emit('retry')">重试</el-button>
  </div>
</template>

<style scoped>
.notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ee-space-4);
  padding: var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-left: 3px solid var(--ee-amber);
  border-radius: var(--ee-radius-md);
}

.notice__msg {
  margin: 0;
  color: var(--ee-ink);
}
</style>
