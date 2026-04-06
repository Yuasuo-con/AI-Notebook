import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  
  // 注意：Next.js 的跨域警告主要是关于 /_next/* 资源的访问
  // 这个警告不会影响功能，但如果需要消除警告，可以：
  // 1. 确保 NEXT_PUBLIC_API_URL 使用完整 URL（包括协议和端口）
  // 2. 确保 API 请求直接发送到后端，不经过 Next.js
  
  // 重写规则：确保 /api/* 请求不会被 Next.js 处理
  // 如果前端和后端在同一域名下（不同端口），Next.js 可能会拦截这些请求
  async rewrites() {
    // 不重写 /api/* 路径，让它们直接发送到后端
    // 如果 API_URL 配置正确，请求应该直接发送到后端，不会经过 Next.js
    return [];
  },
};

export default nextConfig;
