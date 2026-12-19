import path from "path"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// Dev proxy: `npm run dev` forwards /api to the FastAPI backend
// (Databricks App in production — same origin, no proxy needed).
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_API_URL || "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
})