import path from "node:path";
import type { NextConfig } from "next";

const config: NextConfig = {
  basePath: "/admin",
  reactStrictMode: true,
  poweredByHeader: false,
  transpilePackages: ["@pfe/shared"],
  output: process.env.NEXT_STANDALONE === "true" ? "standalone" : undefined,
  outputFileTracingRoot: path.join(__dirname, ".."),
};

export default config;
