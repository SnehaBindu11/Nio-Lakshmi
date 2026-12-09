import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// Phase 9: standard app build. Library/widget build mode is added in Phase 10.
export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
