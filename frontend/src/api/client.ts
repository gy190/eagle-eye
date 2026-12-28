import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";
import { ElMessage } from "element-plus";

import { normalizeError } from "@/api/errors";

export const TOKEN_KEY = "ee_token";

export const api = axios.create({
  baseURL: "/api",
  timeout: 15000,
});

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) {
    config.headers.set("Authorization", `Bearer ${token}`);
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const apiErr = normalizeError(error);
    const silent = Boolean(error.config?.silent);
    if (apiErr.status === 401) {
      localStorage.removeItem(TOKEN_KEY);
      if (window.location.pathname !== "/login") {
        window.location.assign("/login");
      }
    }
    if (!silent) {
      ElMessage.error(apiErr.message);
    }
    return Promise.reject(apiErr);
  },
);
