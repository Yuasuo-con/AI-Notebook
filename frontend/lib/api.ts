/**
 * API 客户端工具
 * 处理所有与后端的 API 通信，包括认证、工作区、Notebook 和代码执行
 */

import { JupyterOutput, JupyterResponse } from '@/types/jupyter';

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

// 类型定义
export interface User {
  id: number;
  username: string;
  email: string;
  is_active: boolean;
  created_at: string;
}


export interface CodeInput {
  code: string;
  cell_id?: string;
}

// 重新导出类型
export type { JupyterOutput, JupyterResponse };

export interface ExecutionResult extends JupyterResponse {}

export interface SessionStatus {
  session_id: number;
  user_id: number;
  container_id: string | null;
  container_url: string | null;
  status: string;
  created_at: string;
  last_active: string;
}

export interface SessionStartResponse {
  session_id: number;
  container_id: string;
  container_url: string;
  status: string;
  message: string;
  container_ready: boolean;
}

// API 客户端类
class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string = API_URL) {
    this.baseUrl = baseUrl;
  }

  /**
   * 获取请求头（包含认证 token）
   */
  private getHeaders(includeAuth: boolean = true): HeadersInit {
    const headers: HeadersInit = {
      'Content-Type': 'application/json',
    };

    if (includeAuth) {
      // 从 localStorage 获取 token（如果 cookie 不可用）
      const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null;
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
    }

    return headers;
  }

  /**
   * 发送请求
   */
  private async request<T>(
    endpoint: string,
    options: RequestInit & { skipAuth?: boolean } = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;
    const headers = this.getHeaders(!options.skipAuth);
    
    try {
      const response = await fetch(url, {
        ...options,
        headers: {
          ...headers,
          ...options.headers,
        },
        credentials: 'include', // 包含 cookies
      });

      if (!response.ok) {
        let errorMessage = `HTTP error! status: ${response.status}`;
        try {
          const errorData = await response.json();
          errorMessage = errorData.detail || errorData.message || errorMessage;
        } catch (e) {
          // 如果响应不是 JSON，尝试读取文本
          try {
            const text = await response.text();
            errorMessage = text || errorMessage;
          } catch (textError) {
            // 忽略文本读取错误
          }
        }
        throw new Error(errorMessage);
      }

      // 检查响应内容类型
      const contentType = response.headers.get('content-type');
      if (!contentType || !contentType.includes('application/json')) {
        console.warn(`[API] 响应不是 JSON 格式: ${contentType}, URL: ${url}`);
      }

      // 读取响应文本（只能读取一次）
      let responseText: string;
      try {
        responseText = await response.text();
      } catch (readError: any) {
        console.error(`[API] 读取响应失败, URL: ${url}`, readError);
        throw new Error(`无法读取响应数据: ${readError.message}`);
      }

      // 检查响应是否为空
      if (!responseText || responseText.trim() === '') {
        console.warn(`[API] 响应为空, URL: ${url}`);
        return {} as T;
      }

      // 尝试解析 JSON
      try {
        const json = JSON.parse(responseText);
        return json as T;
      } catch (parseError: any) {
        console.error(`[API] JSON 解析失败, URL: ${url}`, parseError);
        console.error(`[API] 响应内容 (前500字符):`, responseText.substring(0, 500));
        console.error(`[API] 响应内容长度:`, responseText.length);
        throw new Error(`响应数据格式错误: ${parseError.message}`);
      }
    } catch (error: any) {
      if (error instanceof Error && error.message.includes('响应数据格式错误')) {
        throw error;
      }
      console.error(`[API] 请求失败, URL: ${url}`, error);
      throw error;
    }
  }

  // ==================== 认证接口 ====================

  /**
   * 用户注册
   */
  async register(username: string, email: string, password: string): Promise<User> {
    const url = `${this.baseUrl}/api/auth/register`;
    
    // 注册接口不需要认证，直接发送请求
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ username, email, password }),
      credentials: 'include', // 包含 cookies
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(error.detail || `HTTP error! status: ${response.status}`);
    }

    return response.json();
  }

  /**
   * 用户登录
   */
  async login(username: string, password: string): Promise<{ access_token: string; token_type: string }> {
    const url = `${this.baseUrl}/api/auth/login`;
    
    // 登录接口不需要认证，直接发送请求
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ username, password }),
      credentials: 'include', // 包含 cookies
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(error.detail || `HTTP error! status: ${response.status}`);
    }

    const data = await response.json();

    // 同时保存到 localStorage（作为备用）
    if (typeof window !== 'undefined' && data.access_token) {
      localStorage.setItem('access_token', data.access_token);
    }

    return data;
  }

  /**
   * 获取当前用户信息
   */
  async getCurrentUser(): Promise<User> {
    const url = `${this.baseUrl}/api/auth/me`;
    
    // 优先从 localStorage 获取 token（登录时已保存）
    // 同时也会发送 cookie（如果可用）
    const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null;
    
    // 如果没有 token，直接抛出错误，避免不必要的请求
    if (!token) {
      throw new Error('未提供认证 token');
    }
    
    const headers: HeadersInit = {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    };
    
    const response = await fetch(url, {
      method: 'GET',
      headers,
      credentials: 'include', // 包含 cookies（作为备用）
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      const errorMessage = error.detail || `HTTP error! status: ${response.status}`;
      
      // 对于 401/403 错误，不输出详细日志（这是正常的认证检查流程）
      if (response.status === 401 || response.status === 403) {
        throw new Error(errorMessage);
      }
      
      console.error('获取用户信息失败:', {
        status: response.status,
        error: errorMessage,
        hasToken: !!token,
        url,
      });
      throw new Error(errorMessage);
    }

    return response.json();
  }

  /**
   * 登出（清除 token）
   */
  logout(): void {
    if (typeof window !== 'undefined') {
      localStorage.removeItem('access_token');
    }
  }

  // ==================== 代码执行接口 ====================

  /**
   * 执行代码
   */
  async executeCode(code: string, cellId?: string): Promise<ExecutionResult> {
    return this.request<ExecutionResult>('/api/execute', {
      method: 'POST',
      body: JSON.stringify({ code, cell_id: cellId }),
    });
  }

  /**
   * 重启内核
   */
  async restartKernel(): Promise<{ message: string; success: boolean }> {
    return this.request<{ message: string; success: boolean }>('/api/kernel/restart', {
      method: 'POST',
    });
  }

  // ==================== 会话管理接口 ====================

  /**
   * 获取会话状态
   */
  async getSessionStatus(): Promise<SessionStatus> {
    return this.request<SessionStatus>('/api/session/status');
  }

  /**
   * 创建会话
   */
  async createSession(workspaceId?: number): Promise<SessionStartResponse> {
    const params = workspaceId ? `?workspace_id=${workspaceId}` : '';
    return this.request<SessionStartResponse>(`/api/session/create${params}`, {
      method: 'POST',
    });
  }

  /**
   * 关闭会话
   */
  async shutdownSession(): Promise<{ message: string; user_id: number }> {
    return this.request('/api/session/shutdown', {
      method: 'POST',
    });
  }

  // ==================== 文件管理 API ====================

  /**
   * 列出文件
   */
  async listFiles(path: string = ''): Promise<{ files: FileItem[]; current_path: string }> {
    return this.request<{ files: FileItem[]; current_path: string }>(
      `/files/list?path=${encodeURIComponent(path)}`,
      { method: 'GET' }
    );
  }

  /**
   * 读取文件内容
   */
  async readFile(path: string): Promise<{ path: string; content: string; encoding: string }> {
    return this.request<{ path: string; content: string; encoding: string }>(
      `/files/read?path=${encodeURIComponent(path)}`,
      { method: 'GET' }
    );
  }

  /**
   * 创建文件或目录
   */
  async createFile(path: string, content: string = '', isDirectory: boolean = false): Promise<any> {
    return this.request('/files/create', {
      method: 'POST',
      body: JSON.stringify({ path, content, is_directory: isDirectory }),
    });
  }

  /**
   * 删除文件或目录
   */
  async deleteFile(path: string): Promise<{ message: string; path: string }> {
    return this.request<{ message: string; path: string }>(
      `/files/delete?path=${encodeURIComponent(path)}`,
      { method: 'DELETE' }
    );
  }

  /**
   * 重命名或移动文件/目录
   */
  async renameFile(oldPath: string, newPath: string): Promise<{ message: string; old_path: string; new_path: string }> {
    return this.request<{ message: string; old_path: string; new_path: string }>(
      `/files/rename?old_path=${encodeURIComponent(oldPath)}&new_path=${encodeURIComponent(newPath)}`,
      { method: 'POST' }
    );
  }

  /**
   * 下载文件
   */
  async downloadFile(path: string): Promise<Blob> {
    const url = `${this.baseUrl}/files/download?path=${encodeURIComponent(path)}`;
    const headers = this.getHeaders();
    
    const response = await fetch(url, {
      method: 'GET',
      headers,
      credentials: 'include',
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(error.detail || `HTTP error! status: ${response.status}`);
    }

    return response.blob();
  }

  /**
   * 上传文件
   */
  async uploadFile(path: string, file: File): Promise<{ message: string; path: string; size: number }> {
    const url = `${this.baseUrl}/files/upload?path=${encodeURIComponent(path)}`;
    const formData = new FormData();
    formData.append('file', file);
    
    const token = typeof window !== 'undefined' ? localStorage.getItem('access_token') : null;
    const headers: HeadersInit = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const response = await fetch(url, {
      method: 'POST',
      headers,
      body: formData,
      credentials: 'include',
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: response.statusText }));
      throw new Error(error.detail || `HTTP error! status: ${response.status}`);
    }

    return response.json();
  }

  // ==================== AI 助手 API ====================

  /**
   * 获取所有 AI 会话列表
   */
  async getAISessions(): Promise<{
    status: string;
    data: Array<{
      session_id: string;
      created_at: string;
      message_count: number;
      title: string;
    }>;
    message: string;
  }> {
    return this.request('/ai/session');
  }

  /**
   * 创建新的 AI 会话
   */
  async createAISession(): Promise<{
    status: string;
    data: {
      session_id: string;
      created_at: string;
      message_count: number;
      title: string;
    } | null;
    message: string;
  }> {
    return this.request('/ai/session', {
      method: 'POST',
    });
  }

  /**
   * 获取 AI 会话详情
   */
  async getAISessionDetail(sessionId: string): Promise<{
    status: string;
    data: {
      session_id: string;
      created_at: string;
      messages: Array<{
        role: string;
        content: string;
        timestamp?: string;
      }>;
    } | null;
    message: string;
  }> {
    return this.request(`/ai/session/${sessionId}`);
  }

  /**
   * 删除 AI 会话
   */
  async deleteAISession(sessionId: string): Promise<{
    status: string;
    message: string;
  }> {
    return this.request(`/ai/session/${sessionId}`, {
      method: 'DELETE',
    });
  }

  /**
   * 清空 AI 会话
   */
  async clearAISession(sessionId: string): Promise<{
    status: string;
    message: string;
  }> {
    return this.request(`/ai/session/${sessionId}/clear`, {
      method: 'DELETE',
    });
  }

  /**
   * 发送 AI 聊天消息
   */
  async sendAIMessage(
    sessionId: string,
    message: string,
    context?: string,
    useRag: boolean = true
  ): Promise<{
    status: string;
    answer: string | null;
    message: string;
  }> {
    return this.request('/ai/chat', {
      method: 'POST',
      body: JSON.stringify({
        session_id: sessionId,
        message,
        context: context || undefined,
        use_rag: useRag,
      }),
    });
  }

  /**
   * 发送 AI 聊天消息（流式）
   * @param sessionId 会话ID
   * @param message 消息内容
   * @param context 可选的上下文代码
   * @param onChunk 接收每个chunk的回调函数
   * @param onError 错误处理回调函数
   * @param onDone 完成回调函数
   */
  async sendAIMessageStream(
    sessionId: string,
    message: string,
    context: string | undefined,
    onChunk: (chunk: string) => void,
    onError?: (error: string) => void,
    onDone?: () => void,
    useRag: boolean = true
  ): Promise<void> {
    const url = `${this.baseUrl}/ai/chat/stream`;
    const headers = this.getHeaders();
    
    try {
      const response = await fetch(url, {
        method: 'POST',
        headers,
        body: JSON.stringify({
          session_id: sessionId,
          message,
          context: context || undefined,
          use_rag: useRag,
        }),
        credentials: 'include',
      });

      if (!response.ok) {
        const error = await response.json().catch(() => ({ detail: response.statusText }));
        const errorMessage = error.detail || error.message || `HTTP error! status: ${response.status}`;
        if (onError) {
          onError(errorMessage);
        }
        return;
      }

      // 读取流式响应
      const reader = response.body?.getReader();
      if (!reader) {
        if (onError) {
          onError('无法读取响应流');
        }
        return;
      }

      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        
        if (done) {
          break;
        }

        // 解码数据
        buffer += decoder.decode(value, { stream: true });
        
        // 处理SSE格式的数据（每行以 "data: " 开头，以 "\n\n" 结束）
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || ''; // 保留最后一个不完整的行

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.substring(6)); // 去掉 "data: " 前缀
              
              if (data.status === 'streaming' && data.chunk) {
                onChunk(data.chunk);
              } else if (data.status === 'done') {
                if (onDone) {
                  onDone();
                }
                return;
              } else if (data.status === 'error') {
                console.error('[API调试] 收到错误响应:', data);
                if (onError) {
                  onError(data.message || '未知错误');
                }
                return;
              } else {
                // 记录未知状态
                console.warn('[API调试] 收到未知状态:', data);
              }
            } catch (e) {
              console.error('解析SSE数据失败:', e, line);
            }
          }
        }
      }

      // 处理剩余的buffer
      if (buffer.trim()) {
        const lines = buffer.split('\n\n');
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.substring(6));
              if (data.status === 'done') {
                if (onDone) {
                  onDone();
                }
              } else if (data.status === 'error') {
                if (onError) {
                  onError(data.message || '未知错误');
                }
              }
            } catch (e) {
              console.error('解析SSE数据失败:', e, line);
            }
          }
        }
      }

      if (onDone) {
        onDone();
      }
    } catch (error: any) {
      console.error('流式请求失败:', error);
      if (onError) {
        onError(error.message || '请求失败');
      }
    }
  }
}

// 导出文件项类型
export interface FileItem {
  name: string;
  path: string;
  type: 'file' | 'directory';
  size?: number;
  modified?: string;
}

// 导出单例
export const apiClient = new ApiClient();

