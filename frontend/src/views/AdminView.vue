<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import dayjs from "dayjs";
import { ElMessage, ElMessageBox } from "element-plus";

import {
  createUser,
  fetchMarketStatus,
  fetchRequest,
  fetchUsers,
  triggerBackfill,
  triggerUpdate,
  updateUser,
  type JobRequest,
  type UserOut,
} from "@/api/market";
import EmptyState from "@/components/base/EmptyState.vue";
import ErrorNotice from "@/components/base/ErrorNotice.vue";
import { useRequest } from "@/composables/useRequest";
import { fmtText, fmtTime } from "@/utils/format";

const statusReq = useRequest(fetchMarketStatus);
const usersReq = useRequest(fetchUsers);

const activeRequest = ref<JobRequest | null>(null);
const triggering = ref(false);
let pollTimer: ReturnType<typeof setInterval> | null = null;

const status = computed(() => statusReq.data.value);
const progress = computed(() => {
  const p = status.value?.backfill_progress;
  if (!p) return null;
  const done = typeof p.done === "number" ? p.done : 0;
  const total = typeof p.total === "number" ? p.total : 0;
  const failed = Array.isArray(p.failed) ? p.failed.map(String) : [];
  const percent = total > 0 ? Math.round((done / total) * 100) : 0;
  return { done, total, failed, percent, status: p.status ? String(p.status) : "" };
});

function logWarnings(log: Record<string, unknown>): string {
  const detail = log.detail as { warnings?: unknown } | null | undefined;
  const warnings = detail && Array.isArray(detail.warnings) ? detail.warnings.map(String) : [];
  return warnings.length ? warnings.join("；") : "—";
}

function jobStatusLabel(value: string): string {
  if (value === "queued") return "排队中";
  if (value === "running") return "运行中";
  if (value === "done") return "已完成";
  if (value === "failed") return "失败";
  return value;
}

function stopTracking(): void {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function trackRequest(id: number): Promise<void> {
  stopTracking();
  const poll = async (): Promise<void> => {
    try {
      const req = await fetchRequest(id);
      activeRequest.value = req;
      if (req.status === "done" || req.status === "failed") {
        stopTracking();
        void statusReq.run();
        if (req.status === "done") {
          ElMessage.success("任务已完成");
        } else {
          ElMessage.error(req.error ?? "任务失败");
        }
      }
    } catch {
      // keep polling; transient errors are retried
    }
  };
  await poll();
  if (
    activeRequest.value &&
    (activeRequest.value.status === "queued" || activeRequest.value.status === "running")
  ) {
    pollTimer = setInterval(() => void poll(), 2000);
  }
}

async function onUpdate(): Promise<void> {
  triggering.value = true;
  try {
    const res = await triggerUpdate();
    ElMessage.info(`已排队：请求 #${res.request_id}`);
    await trackRequest(res.request_id);
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : "触发失败");
  } finally {
    triggering.value = false;
  }
}

async function onBackfill(): Promise<void> {
  try {
    await ElMessageBox.confirm("将回补近 2 年历史日线数据，耗时较长，确认触发？", "触发历史回补", {
      type: "warning",
      confirmButtonText: "确认触发",
      cancelButtonText: "取消",
    });
  } catch {
    return;
  }
  triggering.value = true;
  try {
    const res = await triggerBackfill({ start: dayjs().subtract(2, "year").format("YYYY-MM-DD") });
    ElMessage.info(`已排队：请求 #${res.request_id}`);
    await trackRequest(res.request_id);
  } catch (err) {
    ElMessage.error(err instanceof Error ? err.message : "触发失败");
  } finally {
    triggering.value = false;
  }
}

const dialogOpen = ref(false);
const savingUser = ref(false);
const newUser = reactive({
  username: "",
  password: "",
  role: "user" as "user" | "admin",
});

async function submitNewUser(): Promise<void> {
  if (!newUser.username.trim() || newUser.password.length < 6) {
    ElMessage.warning("用户名必填，密码至少 6 位");
    return;
  }
  savingUser.value = true;
  try {
    await createUser({
      username: newUser.username.trim(),
      password: newUser.password,
      role: newUser.role,
    });
    ElMessage.success("用户已创建");
    dialogOpen.value = false;
    newUser.username = "";
    newUser.password = "";
    newUser.role = "user";
    await usersReq.run();
  } catch {
    // interceptor already shows the error message
  } finally {
    savingUser.value = false;
  }
}

async function toggleActive(user: UserOut, value: boolean): Promise<void> {
  try {
    await updateUser(user.id, { is_active: value });
    await usersReq.run();
  } catch {
    await usersReq.run();
  }
}

async function resetPassword(user: UserOut): Promise<void> {
  try {
    const result = await ElMessageBox.prompt(`为 ${user.username} 设置新密码（至少 6 位）`, "重置密码", {
      inputType: "password",
      inputPattern: /^.{6,}$/,
      inputErrorMessage: "密码至少 6 位",
      confirmButtonText: "保存",
      cancelButtonText: "取消",
    });
    const value = result.value ?? "";
    await updateUser(user.id, { password: value });
    ElMessage.success("密码已重置");
  } catch {
    // cancelled or failed
  }
}

onMounted(() => {
  void statusReq.run();
  void usersReq.run();
});
onBeforeUnmount(() => stopTracking());
</script>

<template>
  <section class="admin">
    <header class="admin__head">
      <h1 class="admin__title">数据管理</h1>
      <div class="admin__actions">
        <el-button :loading="triggering" @click="onUpdate">手动更新当日数据</el-button>
        <el-button :loading="triggering" type="primary" @click="onBackfill">触发历史回补</el-button>
      </div>
    </header>

    <div v-if="statusReq.loading.value && !status" class="skeleton">
      <el-skeleton :rows="4" animated />
    </div>
    <ErrorNotice
      v-else-if="statusReq.error.value"
      :message="statusReq.error.value.message"
      @retry="statusReq.run()"
    />
    <template v-else-if="status">
      <div class="cards">
        <div class="card">
          <span class="card__label">最新交易日</span>
          <b class="card__value ee-num">{{ status.latest_daily_date ?? "—" }}</b>
        </div>
        <div class="card">
          <span class="card__label">股票数</span>
          <b class="card__value ee-num">{{ status.stock_count }}</b>
        </div>
        <div class="card">
          <span class="card__label">数据源状态</span>
          <b class="card__value card__value--small">
            {{ status.data_source ? String(status.data_source.source ?? "—") : "未采集" }}
          </b>
        </div>
        <div class="card">
          <span class="card__label">实时模式</span>
          <b class="card__value card__value--small">{{ status.realtime.mode }}</b>
        </div>
      </div>

      <section v-if="progress" class="panel">
        <div class="panel__head">
          <h2 class="panel__title">回补进度</h2>
          <span class="panel__meta ee-num">{{ progress.done }} / {{ progress.total }}</span>
        </div>
        <el-progress :percentage="progress.percent" :stroke-width="10" />
        <p v-if="progress.failed.length" class="progress-failed">
          失败 {{ progress.failed.length }} 只：{{ progress.failed.slice(0, 10).join("、") }}
        </p>
      </section>

      <section v-if="activeRequest" class="panel">
        <div class="panel__head">
          <h2 class="panel__title">当前作业请求</h2>
          <el-tag :type="activeRequest.status === 'failed' ? 'danger' : activeRequest.status === 'done' ? 'success' : 'info'" size="small">
            {{ jobStatusLabel(activeRequest.status) }}
          </el-tag>
        </div>
        <p class="request-line">
          <span class="ee-num">#{{ activeRequest.id }}</span>
          <span>{{ activeRequest.job_type }}</span>
          <span class="request-line__muted">{{ fmtTime(activeRequest.created_at) }}</span>
          <span v-if="activeRequest.error" class="request-line__error">{{ activeRequest.error }}</span>
        </p>
      </section>

      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">最近作业请求</h2>
        </div>
        <EmptyState v-if="status.recent_requests.length === 0" title="暂无作业请求" />
        <div v-else class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>类型</th>
                <th>状态</th>
                <th>请求人</th>
                <th>创建时间</th>
                <th>开始时间</th>
                <th>结束时间</th>
                <th>错误</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="req in status.recent_requests" :key="req.id">
                <td class="ee-num">{{ req.id }}</td>
                <td>{{ req.job_type }}</td>
                <td>{{ jobStatusLabel(req.status) }}</td>
                <td>{{ fmtText(req.requested_by) }}</td>
                <td class="ee-num">{{ fmtTime(req.created_at) }}</td>
                <td class="ee-num">{{ fmtTime(req.started_at) }}</td>
                <td class="ee-num">{{ fmtTime(req.finished_at) }}</td>
                <td class="cell-error">{{ fmtText(req.error) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="panel">
        <div class="panel__head">
          <h2 class="panel__title">最近更新日志</h2>
        </div>
        <EmptyState v-if="status.recent_logs.length === 0" title="暂无更新日志" />
        <div v-else class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>日期</th>
                <th>类型</th>
                <th>状态</th>
                <th>开始时间</th>
                <th>结束时间</th>
                <th>详情/告警</th>
                <th>错误</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="log in status.recent_logs" :key="String(log.id ?? '')">
                <td class="ee-num">{{ fmtText(log.run_date as string | undefined) }}</td>
                <td>{{ fmtText(log.run_type as string | undefined) }}</td>
                <td>{{ fmtText(log.status as string | undefined) }}</td>
                <td class="ee-num">{{ fmtTime(log.started_at as string | undefined) }}</td>
                <td class="ee-num">{{ fmtTime(log.finished_at as string | undefined) }}</td>
                <td class="cell-error">{{ logWarnings(log) }}</td>
                <td class="cell-error">{{ fmtText(log.error as string | undefined) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <section class="panel">
      <div class="panel__head">
        <h2 class="panel__title">用户管理</h2>
        <el-button type="primary" size="small" @click="dialogOpen = true">新建用户</el-button>
      </div>
      <div v-if="usersReq.loading.value && !usersReq.data.value" class="skeleton">
        <el-skeleton :rows="3" animated />
      </div>
      <ErrorNotice
        v-else-if="usersReq.error.value"
        :message="usersReq.error.value.message"
        @retry="usersReq.run()"
      />
      <div v-else class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>用户名</th>
              <th>角色</th>
              <th>启用</th>
              <th>创建时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="user in usersReq.data.value ?? []" :key="user.id">
              <td>{{ user.username }}</td>
              <td>{{ user.role === "admin" ? "管理员" : "普通用户" }}</td>
              <td>
                <el-switch
                  :model-value="user.is_active"
                  @change="(val) => toggleActive(user, val === true)"
                />
              </td>
              <td class="ee-num">{{ fmtTime(user.created_at ?? null) }}</td>
              <td>
                <el-button size="small" text @click="resetPassword(user)">重置密码</el-button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <el-dialog v-model="dialogOpen" title="新建用户" width="360px">
      <el-form label-position="top">
        <el-form-item label="用户名">
          <el-input v-model="newUser.username" placeholder="用户名" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="newUser.password" type="password" placeholder="至少 6 位" show-password />
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="newUser.role" style="width: 100%">
            <el-option label="普通用户" value="user" />
            <el-option label="管理员" value="admin" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">取消</el-button>
        <el-button type="primary" :loading="savingUser" @click="submitNewUser">创建</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<style scoped lang="scss">
.admin {
  display: flex;
  flex-direction: column;
  gap: var(--ee-space-4);
}

.admin__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--ee-space-4);
  flex-wrap: wrap;
}

.admin__title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
}

.admin__actions {
  display: flex;
  gap: var(--ee-space-2);
  flex-wrap: wrap;
}

.cards {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--ee-space-3);
}

.card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--ee-space-3) var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

.card__label {
  font-size: 12px;
  color: var(--ee-ink-2);
}

.card__value {
  font-size: 22px;
  font-weight: 600;
}

.card__value--small {
  font-size: 16px;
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

.panel__meta {
  color: var(--ee-ink-2);
  font-size: 12px;
}

.progress-failed {
  margin: var(--ee-space-2) 0 0;
  color: var(--ee-amber);
  font-size: 12px;
}

.request-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--ee-space-3);
  margin: 0;
  font-size: 13px;
}

.request-line__muted {
  color: var(--ee-ink-2);
}

.request-line__error {
  color: var(--ee-amber);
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

.cell-error {
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--ee-amber);
}

.skeleton {
  padding: var(--ee-space-4);
  background: var(--ee-surface);
  border: 1px solid var(--ee-hairline);
  border-radius: var(--ee-radius-md);
}

@include mobile {
  .cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@include phone {
  .panel {
    padding: var(--ee-space-3);
  }
}
</style>
