import { defineStore } from "pinia";

import { api, TOKEN_KEY } from "@/api/client";
import type { components } from "@/api/schema";

type TokenResponse = components["schemas"]["TokenResponse"];
type UserOut = components["schemas"]["UserOut"];

export const useAuthStore = defineStore("auth", {
  state: () => ({
    token: localStorage.getItem(TOKEN_KEY),
    user: null as UserOut | null,
  }),
  getters: {
    isAuthenticated: (state): boolean => Boolean(state.token),
    isAdmin: (state): boolean => state.user?.role === "admin",
  },
  actions: {
    async login(username: string, password: string): Promise<void> {
      const { data } = await api.post<TokenResponse>(
        "/auth/login",
        { username, password },
        { silent: true },
      );
      this.token = data.access_token;
      this.user = data.user;
      localStorage.setItem(TOKEN_KEY, data.access_token);
    },
    async fetchMe(): Promise<void> {
      const { data } = await api.get<UserOut>("/auth/me");
      this.user = data;
    },
    logout(): void {
      this.token = null;
      this.user = null;
      localStorage.removeItem(TOKEN_KEY);
    },
  },
});
