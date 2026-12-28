import type { NextConfig } from "next";

// The dashboard only talks to the API through this rewrite (no CORS, one origin). API_URL is required in production.
const RAW_API_URL = process.env.API_URL ?? "http://localhost:8000";
// Render hands over "host:port" for private-network links, so add the scheme when it is missing.
const API_URL = /^https?:\/\//.test(RAW_API_URL) ? RAW_API_URL : `http://${RAW_API_URL}`;

const nextConfig: NextConfig = {
  output: "standalone",
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
