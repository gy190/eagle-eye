import { defineStore } from "pinia";

import { api } from "@/api/client";
import type { ApiError } from "@/api/errors";
import type { components } from "@/api/schema";

type RealtimeStatus = components["schemas"]["RealtimeStatusResponse"];
type Summary = components["schemas"]["LimitSummaryResponse"];

const POLL_INTERVAL_MS = 15000;

export const useMarketStore = defineStore("market", {
  state: () => ({
    realtimeStatus: null as RealtimeStatus | null,
    summary: null as Summary | null,
    lastUpdated: null as number | null,
    loading: false,
    error: null as ApiError | null,
    timer: null as ReturnType<typeof setInterval> | null,
    visibilityHandler: null as (() => void) | null,
  }),
  actions: {
    async refresh(): Promise<void> {
      this.loading = true;
      this.error = null;
      try {
        const [statusResp, summaryResp] = await Promise.all([
          api.get<RealtimeStatus>("/limit-stocks/realtime-status", { silent: true }),
          api.get<Summary>("/limit-stocks/summary", { silent: true }),
        ]);
        this.realtimeStatus = statusResp.data;
        this.summary = summaryResp.data;
        this.lastUpdated = Date.now();
      } catch (err) {
        this.error = err as ApiError;
      } finally {
        this.loading = false;
      }
    },
    startPolling(): void {
      if (this.timer !== null) return;
      this.visibilityHandler = (): void => {
        if (document.visibilityState === "visible") void this.refresh();
      };
      document.addEventListener("visibilitychange", this.visibilityHandler);
      void this.refresh();
      this.timer = setInterval(() => {
        if (document.visibilityState === "visible") void this.refresh();
      }, POLL_INTERVAL_MS);
    },
    stopPolling(): void {
      if (this.timer !== null) {
        clearInterval(this.timer);
        this.timer = null;
      }
      if (this.visibilityHandler) {
        document.removeEventListener("visibilitychange", this.visibilityHandler);
        this.visibilityHandler = null;
      }
    },
  },
});
