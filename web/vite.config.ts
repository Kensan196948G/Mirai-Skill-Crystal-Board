import { defineConfig } from 'vite';

// 開発用: api（127.0.0.1:8770）へ中継する。Cloudflare Access の代わりに、dev 専用のトークンを付ける
// （MSCB_DEV_TOKEN。scripts/dev_token.py でつくる）。本番では Access が付けるため、この設定は使わない。
export default defineConfig({
  server: {
    port: 5178,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8770',
        configure: (proxy) => {
          proxy.on('proxyReq', (req) => {
            const t = process.env.MSCB_DEV_TOKEN;
            if (t) req.setHeader('Cf-Access-Jwt-Assertion', t);
            req.removeHeader('origin');
          });
        },
      },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false },
  test: { include: ['tests/**/*.test.ts'], environment: 'node' },
});
