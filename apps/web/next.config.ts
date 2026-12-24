import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // `cacheComponents` stays off: it builds parts of pages in advance, which cannot carry
  // the per-request nonce that the content policy in src/proxy.ts demands.
  poweredByHeader: false,
  // Set by the Dockerfile: a small server with only the files it needs.
  output: process.env.BUILD_STANDALONE ? "standalone" : undefined,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "same-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
