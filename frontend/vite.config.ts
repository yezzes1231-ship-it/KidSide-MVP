import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 后端已迁移到 Python（backend/*.py），前端开发/预览时通过代理把 /api 转发到本机 Python 服务。
// 先启动：python3 -m backend.web_server（或 uvicorn backend.web_server:app --port 8787）
const proxy = { '/api': 'http://127.0.0.1:8787' };

export default defineConfig(() => ({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy,
    fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/backend/**', '**/vite.config.*'] },
  },
  preview: { port: 4173, strictPort: true, proxy },
}));
