import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";

import { useAuthStore } from "@/stores/auth";

const routes: RouteRecordRaw[] = [
  {
    path: "/login",
    name: "login",
    component: () => import("@/views/LoginView.vue"),
    meta: { public: true },
  },
  {
    path: "/limit",
    name: "limit",
    component: () => import("@/views/LimitView.vue"),
    meta: { requiresAuth: true },
  },
  {
    path: "/stock/:symbol",
    name: "stock",
    component: () => import("@/views/StockView.vue"),
    meta: { requiresAuth: true },
  },
  {
    path: "/admin",
    name: "admin",
    component: () => import("@/views/AdminView.vue"),
    meta: { requiresAuth: true, admin: true },
  },
  { path: "/:pathMatch(.*)*", redirect: "/limit" },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach(async (to) => {
  const auth = useAuthStore();
  if (to.meta.public) return true;
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { path: "/login", query: { redirect: to.fullPath } };
  }
  if (auth.isAuthenticated && !auth.user) {
    try {
      await auth.fetchMe();
    } catch {
      auth.logout();
      return { path: "/login" };
    }
  }
  if (to.meta.admin && !auth.isAdmin) {
    return { path: "/limit" };
  }
  return true;
});
