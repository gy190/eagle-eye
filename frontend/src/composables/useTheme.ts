import { ref } from "vue";

export type Theme = "light" | "dark";

const THEME_KEY = "ee_theme";
const theme = ref<Theme>("light");

function applyTheme(next: Theme): void {
  theme.value = next;
  const root = document.documentElement;
  root.dataset.theme = next;
  root.classList.toggle("dark", next === "dark");
  localStorage.setItem(THEME_KEY, next);
}

export function initTheme(): void {
  const saved = localStorage.getItem(THEME_KEY);
  let initial: Theme = "light";
  if (saved === "dark" || saved === "light") {
    initial = saved;
  } else if (window.matchMedia("(prefers-color-scheme: dark)").matches) {
    initial = "dark";
  }
  applyTheme(initial);
}

export function useTheme(): { theme: typeof theme; toggle: () => void } {
  const toggle = (): void => {
    applyTheme(theme.value === "dark" ? "light" : "dark");
  };
  return { theme, toggle };
}
