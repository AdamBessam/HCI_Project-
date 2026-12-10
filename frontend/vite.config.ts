import { execFileSync } from "node:child_process";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` serves the app on :5173 and forwards /api to the FastAPI backend on :8000.
export default defineConfig({
  plugins: [
    react(),
    {
      name: "study-build-info",
      apply: "build",
      generateBundle() {
        let commit = process.env.APP_BUILD_COMMIT ?? null;
        let checkoutDirty: boolean | null = null;
        try {
          const git = (...args: string[]) => execFileSync("git", args, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
          commit = git("rev-parse", "--verify", "HEAD");
          checkoutDirty = git("status", "--porcelain", "--untracked-files=no") !== "";
        } catch {
          // A packaged source tree may provide APP_BUILD_COMMIT.
        }
        this.emitFile({
          type: "asset",
          fileName: "build-info.json",
          source: JSON.stringify({ commit, checkout_dirty: checkoutDirty }),
        });
      },
    },
  ],
  server: {
    port: 5173,
    proxy: { "/api": "http://127.0.0.1:8000" }, // 127.0.0.1, not localhost: Node may resolve localhost to ::1 (IPv6), where uvicorn does not listen
  },
});
