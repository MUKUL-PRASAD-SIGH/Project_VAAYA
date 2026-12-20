import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/api": mode === "rehearsal" ? "http://127.0.0.1:8019" : "http://127.0.0.1:8000",
    },
  },
}));
