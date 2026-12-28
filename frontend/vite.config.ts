import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const html = (name: string) => new URL(name, import.meta.url).pathname;

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: {
    rollupOptions: {
      input: [html("index.html"), html("insights.html"), html("widget-demo.html")],
    },
  },
  test: { environment: "jsdom", globals: true },
});
