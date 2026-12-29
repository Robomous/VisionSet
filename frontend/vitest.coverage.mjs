import { fileURLToPath } from "node:url";

/** Every package's `coverage` settings; off unless a run passes `--coverage`. */
export const coverage = {
  provider: "v8",
  include: ["src/**/*.{ts,tsx}"],
  exclude: [
    "src/**/*.test.{ts,tsx}",
    "src/**/*.d.ts",
    // Test-only modules: the annotator's `_*.ts` helpers, ui-core's harness, golden data.
    "src/**/_*.ts",
    "src/testing/**",
    "src/**/fixtures/**",
    "src/generated/**",
  ],
  // `SF:` paths are relative to the repository, because `src/index.ts` exists in every package.
  reporter: [["lcovonly", { projectRoot: fileURLToPath(new URL("..", import.meta.url)) }]],
  reportsDirectory: "coverage",
};
