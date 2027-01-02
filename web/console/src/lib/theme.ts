export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

export const THEME_STORAGE_KEY = "quetzal_theme";

export const THEME_INIT_SCRIPT = `(function(){try{var preference=localStorage.getItem(${JSON.stringify(
  THEME_STORAGE_KEY,
)});var dark=preference==="dark"||(preference!=="light"&&window.matchMedia("(prefers-color-scheme: dark)").matches);var root=document.documentElement;root.classList.toggle("dark",dark);root.style.colorScheme=dark?"dark":"light";}catch(error){}})();`;

export function parseThemePreference(value: string | null): ThemePreference {
  if (value === "light" || value === "dark" || value === "system") {
    return value;
  }
  return "system";
}

export function resolveTheme(
  preference: ThemePreference,
  systemPrefersDark: boolean,
): ResolvedTheme {
  if (preference === "system") {
    return systemPrefersDark ? "dark" : "light";
  }
  return preference;
}

export function applyThemeToDocument(
  theme: ResolvedTheme,
  documentElement: HTMLElement = document.documentElement,
): void {
  documentElement.classList.toggle("dark", theme === "dark");
  documentElement.style.colorScheme = theme;
}
