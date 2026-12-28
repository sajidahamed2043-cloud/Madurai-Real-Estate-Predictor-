import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import cityPackPlugin from "./cityPackPlugin.js";

export default defineConfig({
  plugins: [react(), cityPackPlugin()],
  optimizeDeps: {
    include: ["three/addons/controls/OrbitControls.js"],
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8001",
        changeOrigin: true,
      },
    },
  },
});
