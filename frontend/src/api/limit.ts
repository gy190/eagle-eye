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
  min_boards?: number;
  min_mv?: number;
  max_mv?: number;
  min_amount?: number;
  max_amount?: number;
  min_turnover?: number;
  max_turnover?: number;
  min_volume_ratio?: number;
  max_volume_ratio?: number;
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
