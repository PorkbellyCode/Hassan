import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 빌드 결과는 app/web 으로 나가고 FastAPI가 그대로 서빙합니다.
// 개발할 때는 `npm run dev` 화면이 API 요청을 FastAPI(8080)로 넘깁니다.
const api = "http://localhost:8080";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "../app/web", emptyOutDir: true },
  server: {
    proxy: { "/api": api, "/static": api, "/manifest.webmanifest": api },
  },
});
