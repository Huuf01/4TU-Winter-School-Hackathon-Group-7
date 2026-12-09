import fs from 'node:fs';
import path from 'node:path';
import type { Plugin, ViteDevServer } from 'vite';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const AREA1_DIR = path.resolve(__dirname, '../../data/area1');

function serveAreaDataPlugin(): Plugin {
  const mountDataMiddleware = (server: { middlewares: ViteDevServer['middlewares'] }) => {
    server.middlewares.use('/data/area1', (req, res, next) => {
      const reqPath = (req.url || '/').split('?')[0].replace(/^\/+/, '');
      const targetPath = path.resolve(AREA1_DIR, reqPath);
      if (!targetPath.startsWith(AREA1_DIR) || !fs.existsSync(targetPath)) {
        next();
        return;
      }
      const stat = fs.statSync(targetPath);
      if (!stat.isFile()) {
        next();
        return;
      }
      if (targetPath.endsWith('.json') || targetPath.endsWith('.geojson')) {
        res.setHeader('Content-Type', 'application/json; charset=utf-8');
      }
      fs.createReadStream(targetPath).pipe(res);
    });
  };

  return {
    name: 'serve-area1-data',
    configureServer(server) {
      mountDataMiddleware(server);
    },
    configurePreviewServer(server) {
      mountDataMiddleware(server);
    },
    closeBundle() {
      const distDataDir = path.resolve(__dirname, 'dist/data/area1');
      const filesToCopy = [
        'manifest.json',
        'storms.json',
        'web/buildings_4326.geojson',
        // GRO-8 offline basemap
        'web/streets_4326.geojson',
        'web/parks_4326.geojson',
        'web/sewers_4326.geojson',
      ];
      for (const rel of filesToCopy) {
        const src = path.resolve(AREA1_DIR, rel);
        const dest = path.resolve(distDataDir, rel);
        if (fs.existsSync(src)) {
          fs.mkdirSync(path.dirname(dest), { recursive: true });
          fs.copyFileSync(src, dest);
        }
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), serveAreaDataPlugin()],
  server: {
    port: 5173,
    host: '127.0.0.1',
    proxy: {
      '/simulate': 'http://127.0.0.1:8000',
      '/areas': 'http://127.0.0.1:8000',
      '/runs': 'http://127.0.0.1:8000',
      '/health': 'http://127.0.0.1:8000',
    },
  },
});
