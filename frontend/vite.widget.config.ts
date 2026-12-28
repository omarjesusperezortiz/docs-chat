import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The widget is one plain script with React inside, so any website can load it.
export default defineConfig({
  plugins: [react()],
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    emptyOutDir: false,
    lib: {
      entry: new URL("src/widget-entry.tsx", import.meta.url).pathname,
      name: "AskAI",
      formats: ["iife"],
      fileName: () => "ask-ai.js",
    },
  },
});
