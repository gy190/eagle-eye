import { api } from "@/api/client";
import type { components } from "@/api/schema";

export type StockDetail = components["schemas"]["StockDetailResponse"];
export type KlineResponse = components["schemas"]["KlineResponse"];
export type KlineItem = components["schemas"]["KlineItem"];
export type LimitStockItem = components["schemas"]["LimitStockItem"];

export interface KlineParams {
  start?: string;
  end?: string;
  adjust?: "qfq" | "hfq" | "none";
}

export async function fetchStockDetail(symbol: string): Promise<StockDetail> {
  const { data } = await api.get<StockDetail>(`/stocks/${encodeURIComponent(symbol)}`);
  return data;
}

export async function fetchKline(symbol: string, params: KlineParams = {}): Promise<KlineResponse> {
  const { data } = await api.get<KlineResponse>(`/stocks/${encodeURIComponent(symbol)}/kline`, {
    params,
  });
  return data;
}
