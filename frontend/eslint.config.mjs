import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

import { FlatCompat } from "@eslint/eslintrc";

// eslint-config-next is still eslintrc-shaped, so it is bridged rather than
// imported directly. This is the same shape create-next-app generates for 15.x.
const compat = new FlatCompat({
  baseDirectory: dirname(fileURLToPath(import.meta.url)),
});

export default [
  {
    ignores: [".next/**", "node_modules/**", "public/**", "next-env.d.ts"],
  },
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    rules: {
      // Golden rule 5 aside, this is a static-data app: console output in a
      // component or a route handler is a debugging leftover, and the identity
      // path in particular must never log what it resolved.
      "no-console": ["error", { allow: ["warn", "error"] }],
    },
  },
];
