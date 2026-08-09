/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Case JSON and atlas glbs are served from /public as static files. Nothing in the
  // app computes clinical values at request time; see docs/ARCHITECTURE.md.
  experimental: {
    optimizePackageImports: ["@react-three/drei"],
  },
};

export default nextConfig;
