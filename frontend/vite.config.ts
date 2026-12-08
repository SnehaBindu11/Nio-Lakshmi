import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Phase 1: standard app build. Library/widget build mode is added in Phase 10.
export default defineConfig({
  plugins: [react()],
});
