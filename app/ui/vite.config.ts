import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Das Backend liefert den Build unter diesem Pfad aus (siehe app/main.py).
  base: "/ui/",
  build: { chunkSizeWarningLimit: 800 },
  // `npm run dev` nutzt die API des laufenden Backend-Containers.
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/ready": "http://127.0.0.1:8000",
    },
  },
});
