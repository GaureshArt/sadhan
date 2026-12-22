"use client";

import { Moon, Sun } from "lucide-react";

function toggleTheme() {
  const root = document.documentElement;
  const dark = root.dataset.theme
    ? root.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  const theme = dark ? "light" : "dark";
  root.dataset.theme = theme;
  try {
    localStorage.setItem("sadhan-theme", theme);
  } catch {
    // Keep the in-page choice when browser storage is disabled.
  }
}

export function ThemeToggle() {
  return (
    <button className="theme-toggle" onClick={toggleTheme}>
      <span className="to-dark" title="Switch to dark mode"><Moon size={21} /><span>Switch to dark mode</span></span>
      <span className="to-light" title="Switch to light mode"><Sun size={22} /><span>Switch to light mode</span></span>
    </button>
  );
}
