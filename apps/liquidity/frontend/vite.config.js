import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En développement (npm run dev), les appels /api sont relayés vers l'API FastAPI sur le port 8010.
export default defineConfig({
  base: "./",   // chemins relatifs : l'application peut être servie sous /liquidity/ ou /fluxvision/
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8010" } },
});
