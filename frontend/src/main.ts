import { createPinia } from "pinia";
import { createApp } from "vue";
import { ElMessage } from "element-plus";

import "element-plus/theme-chalk/base.css";
import "element-plus/theme-chalk/el-message.css";
import "element-plus/theme-chalk/el-message-box.css";
import "element-plus/theme-chalk/el-overlay.css";
import "element-plus/theme-chalk/dark/css-vars.css";
import "@/styles/tokens.css";
import "@/styles/base.css";
import "@/styles/element.scss";

import App from "@/App.vue";
import { initTheme } from "@/composables/useTheme";
import { router } from "@/router";

initTheme();

const app = createApp(App);
app.use(createPinia());
app.use(router);
app.config.errorHandler = (err) => {
  console.error(err);
  ElMessage.error("页面出现异常，请刷新重试");
};
router.onError(() => {
  ElMessage.error("页面加载失败，请刷新重试");
});
app.mount("#app");
