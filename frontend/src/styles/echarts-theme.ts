export function cssVar(name: string, fallback = ""): string {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

export interface EChartsTokens {
  ink: string;
  ink2: string;
  hairline: string;
  surface: string;
  up: string;
  down: string;
  series: string[];
}

export function readEChartsTokens(): EChartsTokens {
  return {
    ink: cssVar("--ee-ink", "#14181F"),
    ink2: cssVar("--ee-ink-2", "#5B6472"),
    hairline: cssVar("--ee-hairline", "#E3E7ED"),
    surface: cssVar("--ee-surface", "#FFFFFF"),
    up: cssVar("--ee-up", "#D8342B"),
    down: cssVar("--ee-down", "#0B7D55"),
    series: [
      cssVar("--ee-series-1", "#257de0"),
      cssVar("--ee-series-2", "#f47230"),
      cssVar("--ee-series-3", "#00b894"),
      cssVar("--ee-series-4", "#f2a600"),
    ],
  };
}
