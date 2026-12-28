import { computed, onBeforeUnmount, onMounted, ref, type ComputedRef, type Ref } from "vue";

export type Breakpoint = "xs" | "sm" | "md" | "lg" | "xl";

function computeBreakpoint(width: number): Breakpoint {
  if (width < 768) return "xs";
  if (width < 1024) return "sm";
  if (width < 1280) return "md";
  if (width < 1440) return "lg";
  return "xl";
}

export interface UseBreakpointResult {
  width: Ref<number>;
  breakpoint: ComputedRef<Breakpoint>;
  isMobile: ComputedRef<boolean>;
}

export function useBreakpoint(): UseBreakpointResult {
  const width = ref(typeof window === "undefined" ? 1440 : window.innerWidth);
  const update = (): void => {
    width.value = window.innerWidth;
  };
  onMounted(() => window.addEventListener("resize", update));
  onBeforeUnmount(() => window.removeEventListener("resize", update));
  const breakpoint = computed(() => computeBreakpoint(width.value));
  const isMobile = computed(() => breakpoint.value === "xs" || breakpoint.value === "sm");
  return { width, breakpoint, isMobile };
}
