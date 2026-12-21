import { defineConfig } from "@playwright/test";

const url = "http://127.0.0.1:3173";

export default defineConfig({
  testDir: "./tests",
  webServer: {
    command: "python3 -m http.server 3173 --bind 127.0.0.1 --directory out",
    url,
    stderr: "ignore",
  },
  use: {
    baseURL: url,
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    permissions: ["clipboard-read", "clipboard-write"],
    reducedMotion: "reduce",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1366, height: 840 } } },
    { name: "mobile", use: { viewport: { width: 360, height: 740 }, isMobile: true, hasTouch: true } },
  ],
});
