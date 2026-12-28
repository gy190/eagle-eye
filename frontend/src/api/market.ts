import { api } from "@/api/client";
import type { components } from "@/api/schema";

export type MarketStatus = components["schemas"]["MarketStatusResponse"];
export type JobRequest = components["schemas"]["JobRequestOut"];
export type JobQueued = components["schemas"]["JobRequestQueuedResponse"];
export type BackfillRequest = components["schemas"]["BackfillRequest"];
export type UserOut = components["schemas"]["UserOut"];
export type UserCreate = components["schemas"]["UserCreate"];
export type UserUpdate = components["schemas"]["UserUpdate"];

export async function fetchMarketStatus(): Promise<MarketStatus> {
  const { data } = await api.get<MarketStatus>("/market/status");
  return data;
}

export async function triggerUpdate(): Promise<JobQueued> {
  const { data } = await api.post<JobQueued>("/market/update", undefined, { silent: true });
  return data;
}

export async function triggerBackfill(body: BackfillRequest): Promise<JobQueued> {
  const { data } = await api.post<JobQueued>("/market/backfill", body, { silent: true });
  return data;
}

export async function fetchRequest(id: number): Promise<JobRequest> {
  const { data } = await api.get<JobRequest>(`/market/requests/${id}`, { silent: true });
  return data;
}

export async function fetchUsers(): Promise<UserOut[]> {
  const { data } = await api.get<UserOut[]>("/users");
  return data;
}

export async function createUser(body: UserCreate): Promise<UserOut> {
  const { data } = await api.post<UserOut>("/users", body);
  return data;
}

export async function updateUser(id: number, body: UserUpdate): Promise<UserOut> {
  const { data } = await api.patch<UserOut>(`/users/${id}`, body);
  return data;
}
