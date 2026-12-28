import { ref, type Ref } from "vue";

import type { ApiError } from "@/api/errors";

export interface UseRequestResult<T> {
  data: Ref<T | null>;
  loading: Ref<boolean>;
  error: Ref<ApiError | null>;
  run: () => Promise<void>;
}

export function useRequest<T>(fn: () => Promise<T>): UseRequestResult<T> {
  const data = ref<T | null>(null) as Ref<T | null>;
  const loading = ref(false);
  const error = ref<ApiError | null>(null);

  const run = async (): Promise<void> => {
    loading.value = true;
    error.value = null;
    try {
      data.value = await fn();
    } catch (err) {
      error.value = err as ApiError;
    } finally {
      loading.value = false;
    }
  };

  return { data, loading, error, run };
}
