export interface FieldError {
  path: string;
  message: string;
}

export interface ApiErrorInit {
  code?: string;
  fields?: FieldError[];
  status?: number;
}

export class ApiError extends Error {
  code: string;
  fields: FieldError[];
  status: number;

  constructor(message: string, init: ApiErrorInit = {}) {
    super(message);
    this.name = "ApiError";
    this.code = init.code ?? "UNKNOWN";
    this.fields = init.fields ?? [];
    this.status = init.status ?? 0;
  }
}

interface ErrorEnvelope {
  code?: string;
  message?: string;
  fields?: FieldError[];
}

interface AxiosLikeError {
  response?: { status?: number; data?: ErrorEnvelope };
  code?: string;
  message?: string;
}

export function normalizeError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;
  const raw = (err ?? {}) as AxiosLikeError;
  if (raw.response) {
    const data = raw.response.data ?? {};
    const status = raw.response.status ?? 0;
    return new ApiError(data.message || `请求失败（${status || "?"}）`, {
      code: data.code || (status === 401 ? "UNAUTHORIZED" : "HTTP_ERROR"),
      fields: data.fields ?? [],
      status,
    });
  }
  const code = raw.code ?? "";
  if (code === "ECONNABORTED" || code === "ERR_NETWORK" || (raw.message ?? "").includes("timeout")) {
    return new ApiError("网络异常或请求超时，请稍后重试", { code: "NETWORK_ERROR" });
  }
  return new ApiError(raw.message || "未知错误", { code: "UNKNOWN" });
}
