/** @type {import('next').NextConfig} */
const remoteApi = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "");

const nextConfig = {
  async rewrites() {
    if (!remoteApi) {
      return [];
    }
    return [
      {
        source: "/api-backend/:path*",
        destination: `${remoteApi}/:path*`,
      },
    ];
  },
};

export default nextConfig;