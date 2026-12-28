<script setup lang="ts">
import type { LimitFilterModel } from "@/api/limit";

defineProps<{ model: LimitFilterModel }>();

const boardOptions = ["主板", "创业板", "科创板", "北交所"];
</script>

<template>
  <div class="filters">
    <label class="field">
      <span class="field__label">板块</span>
      <el-select v-model="model.board" clearable placeholder="全部" size="small" style="width: 110px">
        <el-option v-for="b in boardOptions" :key="b" :label="b" :value="b" />
      </el-select>
    </label>
    <label class="field">
      <span class="field__label">行业</span>
      <el-input v-model="model.industry" clearable placeholder="如 电子" size="small" style="width: 110px" />
    </label>
    <label class="field">
      <span class="field__label">概念</span>
      <el-input v-model="model.concept" clearable placeholder="如 芯片" size="small" style="width: 110px" />
    </label>
    <label class="field">
      <span class="field__label">是否 ST</span>
      <el-select v-model="model.is_st" size="small" style="width: 90px">
        <el-option label="全部" value="all" />
        <el-option label="否" value="no" />
        <el-option label="是" value="yes" />
      </el-select>
    </label>
    <label class="field">
      <span class="field__label">连板数 ≥</span>
      <el-input-number v-model="model.min_boards" :min="0" :controls="false" size="small" style="width: 72px" />
    </label>
    <label class="field">
      <span class="field__label">流通市值(亿)</span>
      <div class="range">
        <el-input-number v-model="model.min_mv" :min="0" :controls="false" size="small" placeholder="最小" style="width: 76px" />
        <span class="range__sep">-</span>
        <el-input-number v-model="model.max_mv" :min="0" :controls="false" size="small" placeholder="最大" style="width: 76px" />
      </div>
    </label>
    <label class="field">
      <span class="field__label">成交额(亿)</span>
      <div class="range">
        <el-input-number v-model="model.min_amount" :min="0" :controls="false" size="small" placeholder="最小" style="width: 76px" />
        <span class="range__sep">-</span>
        <el-input-number v-model="model.max_amount" :min="0" :controls="false" size="small" placeholder="最大" style="width: 76px" />
      </div>
    </label>
    <label class="field">
      <span class="field__label">换手率(%)</span>
      <div class="range">
        <el-input-number v-model="model.min_turnover" :min="0" :controls="false" size="small" placeholder="最小" style="width: 70px" />
        <span class="range__sep">-</span>
        <el-input-number v-model="model.max_turnover" :min="0" :controls="false" size="small" placeholder="最大" style="width: 70px" />
      </div>
    </label>
    <label class="field">
      <span class="field__label">量比</span>
      <div class="range">
        <el-input-number v-model="model.min_volume_ratio" :min="0" :controls="false" size="small" placeholder="最小" style="width: 70px" />
        <span class="range__sep">-</span>
        <el-input-number v-model="model.max_volume_ratio" :min="0" :controls="false" size="small" placeholder="最大" style="width: 70px" />
      </div>
    </label>
    <label class="field">
      <span class="field__label">关键词</span>
      <el-input v-model="model.keyword" clearable placeholder="代码/名称" size="small" style="width: 120px" />
    </label>
  </div>
</template>

<style scoped>
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: var(--ee-space-3) var(--ee-space-4);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.field__label {
  font-size: 12px;
  color: var(--ee-ink-2);
}

.range {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.range__sep {
  color: var(--ee-ink-2);
}
</style>
