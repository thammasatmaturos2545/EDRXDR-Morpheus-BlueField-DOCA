
"use strict";

const path = require("node:path");
const { createRequire } = require("node:module");

const fromFrontend = createRequire(
  path.join(process.cwd(), "package.json")
);

const { FlatCompat } = fromFrontend("@eslint/eslintrc");
const eslintJS = fromFrontend("@eslint/js");

const compat = new FlatCompat({
  baseDirectory: process.cwd(),
  resolvePluginsRelativeTo: process.cwd(),
  recommendedConfig: eslintJS.configs.recommended,
  allConfig: eslintJS.configs.all,
});

module.exports = [
  ...compat.extends(
    "next/core-web-vitals",
    "next/typescript"
  ),
  {
    ignores: [
      ".next/**",
      "node_modules/**",
      "out/**",
    ],
  },
];
