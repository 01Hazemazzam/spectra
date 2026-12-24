import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { markdown } from "./markdown.ts";

const engine = process.env.SPECTRA_ENGINE_URL;

export default defineConfig({
  plugins: [react(), tailwindcss(), markdown()],
  clearScreen: false,
  build: { target: "es2022", chunkSizeWarningLimit: 2000 },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    fs: { allow: [".", "../../documentation", "../../research/matlab"] },
    proxy: engine
      ? {
          "/engine": {
            target: engine,
            changeOrigin: true,
            rewrite: (path) => path.replace(/^\/engine/, ""),
            headers: { "x-spectra-token": process.env.SPECTRA_TOKEN ?? "" },
          },
        }
      : undefined,
  },
});
