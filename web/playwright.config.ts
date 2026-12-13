import { defineConfig } from "@playwright/test"

/** Uses the Chrome that is installed, and the built app, so a running `npm run dev` is left alone. */
export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  use: {
    baseURL: "http://localhost:5198",
    channel: "chrome",
    viewport: { width: 1440, height: 900 },
    actionTimeout: 5000,
  },
  webServer: [
    {
      command: "npm run build && npx vite preview --port 5198 --strictPort",
      url: "http://localhost:5198",
    },
    {
      // The real bot with a simulated game; serves the same build.
      command: `${process.env.PYTHON ?? ".venv/bin/python"} -m tests.fake_bot 5197`,
      cwd: "..",
      url: "http://localhost:5197",
    },
  ],
})
