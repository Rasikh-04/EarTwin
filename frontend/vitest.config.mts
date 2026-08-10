import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

/**
 * Node-environment tests for the server seam only — the session route, the identity
 * route and the crypto behind them. Component rendering is deliberately not covered
 * here; `npm run typecheck && npm run build` is the honest gate for that, and a
 * jsdom setup for R3F canvases would test the mock, not the app.
 */
export default defineConfig({
  resolve: {
    alias: {
      "@": fileURLToPath(new URL(".", import.meta.url)),
      // `server-only` is a bundler-time guard: outside Next's `react-server`
      // condition its entry point throws on import. Aliasing it to nothing keeps
      // the guard doing its real job in the app and out of the way here.
      "server-only": fileURLToPath(new URL("./tests/stubs/server-only.ts", import.meta.url)),
    },
  },
  test: {
    environment: "node",
    include: ["tests/**/*.test.ts"],
  },
});
