'use client';

import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { apiClient, User } from '@/lib/api';

interface AuthContextType {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  isAuthenticated: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  // 检查用户是否已登录
  useEffect(() => {
    checkAuth();
  }, []);

  const checkAuth = async () => {
    // 先检查是否有 token，如果没有则直接跳过
    const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null;
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    
    try {
      const currentUser = await apiClient.getCurrentUser();
      setUser(currentUser);
    } catch (error: any) {
      // 未登录或 token 无效
      // 静默处理，不输出错误日志（这是正常的检查流程）
      if (error.message && !error.message.includes('401') && !error.message.includes('403')) {
        console.warn('检查认证状态失败:', error.message);
      }
      setUser(null);
      apiClient.logout();
    } finally {
      setLoading(false);
    }
  };

  const login = async (username: string, password: string) => {
    const loginResponse = await apiClient.login(username, password);
    
    // 登录成功后，token 已经保存到 localStorage 和 cookie
    // 立即使用 token 获取用户信息（优先使用 Bearer token，因为 cookie 可能有延迟）
    try {
      const currentUser = await apiClient.getCurrentUser();
      setUser(currentUser);
    } catch (error) {
      // 如果第一次失败，等待一下再试（给 cookie 一些时间）
      console.warn('第一次获取用户信息失败，等待后重试...', error);
      await new Promise(resolve => setTimeout(resolve, 300));
      try {
        const currentUser = await apiClient.getCurrentUser();
        setUser(currentUser);
      } catch (err) {
        console.error('登录后获取用户信息失败:', err);
        // 如果还是失败，尝试从登录响应中获取用户信息（如果后端返回了的话）
        // 或者抛出错误
        throw new Error('登录成功，但获取用户信息失败。请刷新页面重试。');
      }
    }
  };

  const register = async (username: string, email: string, password: string) => {
    try {
      await apiClient.register(username, email, password);
      // 注册后自动登录
      await login(username, password);
    } catch (error: any) {
      // 如果注册失败，直接抛出错误
      if (error.message && error.message.includes('已存在')) {
        throw error;
      }
      // 如果是其他错误，可能是注册成功但登录失败
      console.error('注册或登录失败:', error);
      throw error;
    }
  };

  const logout = () => {
    apiClient.logout();
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        register,
        logout,
        isAuthenticated: !!user,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}

