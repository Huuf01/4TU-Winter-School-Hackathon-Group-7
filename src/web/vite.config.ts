import fs from 'node:fs';
import path from 'node:path';
import type { Plugin, ViteDevServer } from 'vite';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const DATA_DIR = path.resolve(__dirname, '../../data');
const API_PROXY_TARGET = process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000';

function serveStaticDir(
  server: { middlewares: ViteDevServer['middlewares'] },
  mountPath: string,
  rootDir: string,
) {
  server.middlewares.use(mountPath, (req, res, next) => {
    const reqPath = (req.url || '/').split('?')[0].replace(/^\/+/, '');
    const targetPath = path.resolve(rootDir, reqPath);
    if (!targetPath.startsWith(rootDir) || !fs.existsSync(targetPath)) {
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
}

function serveAreaDataPlugin(): Plugin {
  const mountDataMiddleware = (server: { middlewares: ViteDevServer['middlewares'] }) => {
    serveStaticDir(server, '/data', DATA_DIR);
  };

  return {
    name: 'serve-area-data',
    configureServer(server) {
      mountDataMiddleware(server);
    },
    configurePreviewServer(server) {
      mountDataMiddleware(server);
    },
    closeBundle() {
      const filesToCopy = [
        'manifest.json',
        'storms.json',
        'web/buildings_4326.geojson',
        'web/streets_4326.geojson',
        'web/parks_4326.geojson',
        'web/sewers_4326.geojson',
        'web/drainage_area_4326.geojson',
      ];
      for (const bundleName of ['da034', 'da208', 'da036', 'area1']) {
        const srcBundleDir = path.resolve(DATA_DIR, bundleName);
        if (!fs.existsSync(srcBundleDir)) continue;
        const distBundleDir = path.resolve(__dirname, 'dist/data', bundleName);
        for (const rel of filesToCopy) {
          const src = path.resolve(srcBundleDir, rel);
          const dest = path.resolve(distBundleDir, rel);
          if (fs.existsSync(src)) {
            fs.mkdirSync(path.dirname(dest), { recursive: true });
            fs.copyFileSync(src, dest);
          }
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
      '/simulate': API_PROXY_TARGET,
      '/areas': API_PROXY_TARGET,
      '/runs': API_PROXY_TARGET,
      '/health': API_PROXY_TARGET,
      '/drainage-areas': API_PROXY_TARGET,
      '/trace': API_PROXY_TARGET,
      '/data/citywide': API_PROXY_TARGET,
    },
  },
});
