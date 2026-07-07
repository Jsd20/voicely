import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vite";

// Tauri expects a fixed dev port and ignores src-tauri changes.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    watch: { ignored: ["**/src-tauri/**"] },
  },
  build: {
    rollupOptions: {
      // Two windows, two entry pages: the main app and the HUD overlay.
      input: {
        main: fileURLToPath(new URL("index.html", import.meta.url)),
        hud: fileURLToPath(new URL("hud.html", import.meta.url)),
      },
    },
  },
});
