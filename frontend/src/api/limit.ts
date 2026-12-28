import { api } from "@/api/client";
import type { components, operations } from "@/api/schema";

export type LimitQueryParams = NonNullable<
  operations["list_limit_stocks_api_limit_stocks_get"]["parameters"]["query"]
>;
export type LimitStocksResponse = components["schemas"]["LimitStocksResponse"];
export type LimitStockItem = components["schemas"]["LimitStockItem"];
export type LimitSummary = components["schemas"]["LimitSummaryResponse"];
export type LadderGroup = components["schemas"]["LadderGroup"];
export type RealtimeStatus = components["schemas"]["RealtimeStatusResponse"];

export interface LimitFilterModel {
  board: string;
  industry: string;
  concept: string;
  is_st: "all" | "no" | "yes";
  min_boards?: number | null;
  min_mv?: number | null;
  max_mv?: number | null;
  min_amount?: number | null;
  max_amount?: number | null;
  min_turnover?: number | null;
  max_turnover?: number | null;
  min_volume_ratio?: number | null;
  max_volume_ratio?: number | null;
  keyword: string;
}

export async function fetchLimitStocks(params: LimitQueryParams): Promise<LimitStocksResponse> {
  const { data } = await api.get<LimitStocksResponse>("/limit-stocks", { params });
  return data;
}

export async function fetchSummary(tradeDate?: string): Promise<LimitSummary> {
  const { data } = await api.get<LimitSummary>("/limit-stocks/summary", {
    params: tradeDate ? { trade_date: tradeDate } : {},
  });
  return data;
}

export async function fetchDates(): Promise<string[]> {
  const { data } = await api.get<components["schemas"]["LimitDatesResponse"]>("/limit-stocks/dates");
  return data.dates;
}

export async function fetchRealtimeStatus(): Promise<RealtimeStatus> {
  const { data } = await api.get<RealtimeStatus>("/limit-stocks/realtime-status");
  return data;
}
