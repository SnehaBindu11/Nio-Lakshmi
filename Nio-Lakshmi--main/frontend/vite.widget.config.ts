import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The embeddable widget: ONE self-contained file, dist-widget/widget.js (React, the UI and the CSS are all inside it).
// The stylesheet is imported with ?inline and injected into the widget's shadow root, so there is no separate .css file.
// Built as a plain script bundle with NO exported name: a library "name" would create a global variable on the host page.
process.env.NIO_WIDGET = "1"; // enables the rem -> px step in postcss.config.js

export default defineConfig({
  plugins: [react()],
  publicDir: false,
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    outDir: "dist-widget",
    emptyOutDir: true,
    target: "es2020",
    cssCodeSplit: false,
    sourcemap: false,
    rollupOptions: {
      input: "src/widget/main.ts",
      output: { format: "iife", entryFileNames: "widget.js", inlineDynamicImports: true },
    },
  },
});
