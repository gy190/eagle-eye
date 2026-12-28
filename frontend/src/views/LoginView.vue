<script setup lang="ts">
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage } from "element-plus";

import { useAuthStore } from "@/stores/auth";

const auth = useAuthStore();
const router = useRouter();
const route = useRoute();
const username = ref("");
const password = ref("");
const submitting = ref(false);

async function submit(): Promise<void> {
  if (!username.value || !password.value) {
    ElMessage.warning("请输入用户名和密码");
    return;
  }
  submitting.value = true;
  try {
    await auth.login(username.value, password.value);
    const redirect = typeof route.query.redirect === "string" ? route.query.redirect : "/limit";
    await router.push(redirect);
  } catch (err) {
    const message = err instanceof Error ? err.message : "登录失败";
    ElMessage.error(message);
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <div class="login">
    <div class="login__panel">
      <div class="login__brand">鹰眼</div>
      <p class="login__sub">A 股量化 · 信息展示与回测</p>
      <el-form label-position="top" @submit.prevent="submit">
        <el-form-item label="用户名">
          <el-input v-model="username" autocomplete="username" placeholder="请输入用户名" size="large" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input
            v-model="password"
            type="password"
            autocomplete="current-password"
            placeholder="请输入密码"
            size="large"
            show-password
          />
        </el-form-item>
        <el-button type="primary" size="large" class="login__submit" :loading="submitting" native-type="submit">
          登录
        </el-button>
      </el-form>
    </div>
  </div>
</template>

<style scoped>
.login {
  min-height: 100dvh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--ee-space-5);
  background: var(--ee-plane);
}

.login__panel {
  width: 100%;
  max-width: 360px;
  padding: var(--ee-space-6);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.login__brand {
  font-size: 24px;
  font-weight: 600;
  letter-spacing: 0.12em;
}

.login__sub {
  margin: 4px 0 var(--ee-space-5);
  color: var(--ee-ink-2);
  font-size: 13px;
}

.login__submit {
  width: 100%;
}

:deep(.el-input__inner) {
  font-size: 16px;
}
</style>
