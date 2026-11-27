import os from "node:os";

const backendBaseUrl = process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8098";

function normalizeDevOrigin(value) {
  const trimmed = value.trim();
  if (!trimmed) {
    return null;
  }
  const withoutScheme = trimmed.replace(/^[a-z][a-z0-9+.-]*:\/\//i, "");
  const hostOnly = withoutScheme.split("/")[0];
  const host = hostOnly.replace(/:\d+$/, "");
  return host || null;
}

function allowedDevOrigins() {
  const interfaceAddresses = Object.values(os.networkInterfaces())
    .flat()
    .filter((entry) => entry !== undefined && !entry.internal && (entry.family === "IPv4" || entry.family === 4))
    .map((entry) => entry.address);
  const configuredOrigins = (process.env.ALLOWED_DEV_ORIGINS ?? "").split(",").map(normalizeDevOrigin);
  return Array.from(new Set(["localhost", "127.0.0.1", ...interfaceAddresses, ...configuredOrigins].filter(Boolean)));
}

const nextConfig = {
  reactStrictMode: true,
  allowedDevOrigins: allowedDevOrigins(),
  async rewrites() {
    return [
      {
        source: "/backend-health",
        destination: `${backendBaseUrl}/health`,
      },
      {
        source: "/api/:path*",
        destination: `${backendBaseUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
