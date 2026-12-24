import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  base: "./", // works from any folder, for example on a static host
  plugins: [react()],
  build: { chunkSizeWarningLimit: 700 },
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
    fs: { allow: [".", "../examples"] },
  },
});
