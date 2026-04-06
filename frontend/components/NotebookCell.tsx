'use client';

import { useState, useEffect, useMemo, useRef } from 'react';
import Editor, { Monaco } from '@monaco-editor/react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { JupyterOutput, JupyterResponse, WebSocketMessage } from '@/types/jupyter';
import { apiClient } from '@/lib/api';

export type CellType = 'markdown' | 'code';

interface NotebookCellProps {
  id: string;
  type: CellType;
  initialContent?: string;
  onRun?: (cellId: string, code: string) => Promise<JupyterResponse>;
  onMessage?: (cellId: string, message: WebSocketMessage) => void;
  onDelete?: (id: string) => void;
  onTypeChange?: (id: string, newType: CellType) => void;
  onContentChange?: (id: string, content: string) => void;
  onMoveUp?: (id: string) => void;
  onMoveDown?: (id: string) => void;
  canMoveUp?: boolean;
  canMoveDown?: boolean;
  aiSessionId?: string; // AI会话ID，用于调用AI助手
}

export default function NotebookCell({ 
  id, 
  type,
  initialContent = '', 
  onRun,
  onMessage,
  onDelete,
  onTypeChange,
  onContentChange,
  onMoveUp,
  onMoveDown,
  canMoveUp = false,
  canMoveDown = false,
  aiSessionId
}: NotebookCellProps) {
  const [content, setContent] = useState(initialContent);
  const [outputs, setOutputs] = useState<JupyterOutput[]>([]);
  const [isRunning, setIsRunning] = useState(false);
  const [runStatus, setRunStatus] = useState<'idle' | 'running' | 'success' | 'error'>('idle');
  const [isEditing, setIsEditing] = useState(type === 'markdown' ? false : true);
  const [executionCount, setExecutionCount] = useState<number | null>(null);
  const [editorMounted, setEditorMounted] = useState(false);
  const editorRef = useRef<any>(null);
  const [showAIDialog, setShowAIDialog] = useState(false);
  const [aiResponse, setAiResponse] = useState<string>('');
  const [aiLoading, setAiLoading] = useState(false);
  const [aiAction, setAiAction] = useState<'explain' | 'optimize' | null>(null);
  const selectedCodeRef = useRef<string>('');
  const aiResponseRef = useRef<string>(''); // 用于跟踪实际接收到的内容
  const [localAISessionId, setLocalAISessionId] = useState<string | null>(aiSessionId || null);

  // 同步 aiSessionId prop 的变化
  useEffect(() => {
    if (aiSessionId) {
      setLocalAISessionId(aiSessionId);
    }
  }, [aiSessionId]);

  // 确保 AI 会话存在的辅助函数
  const ensureAISession = async (): Promise<string | null> => {
    // 如果已有会话ID，直接返回
    if (localAISessionId) {
      return localAISessionId;
    }

    try {
      // 尝试获取现有会话
      const sessionsResponse = await apiClient.getAISessions();
      if (sessionsResponse.status === 'ok' && sessionsResponse.data && sessionsResponse.data.length > 0) {
        const sessionId = sessionsResponse.data[0].session_id;
        setLocalAISessionId(sessionId);
        return sessionId;
      }

      // 如果没有会话，创建新会话
      const createResponse = await apiClient.createAISession();
      if (createResponse.status === 'ok' && createResponse.data) {
        const sessionId = createResponse.data.session_id;
        setLocalAISessionId(sessionId);
        return sessionId;
      }

      return null;
    } catch (error) {
      console.error('获取或创建AI会话失败:', error);
      return null;
    }
  };

  // 同步 initialContent 的变化（当从后端加载数据时）
  useEffect(() => {
    // 只有当内容真正变化时才更新，避免保存后光标位置丢失
    if (initialContent !== content) {
      setContent(initialContent);
    }
  }, [initialContent]);

  // 根据代码行数计算编辑器高度（使用 useMemo 优化性能）
  const editorHeight = useMemo(() => {
    if (type !== 'code') return 200;
    
    const codeToMeasure = content || '';
    
    if (!codeToMeasure.trim()) {
      return 120; // 空代码时最小高度
    }
    
    // 处理各种换行符：\r\n (Windows), \r (Mac), \n (Unix)
    // 先统一替换为 \n，然后计算行数
    const normalizedContent = codeToMeasure.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    const lines = normalizedContent.split('\n').length;
    
    const lineHeight = 22; // 每行高度（包括行间距）
    const minHeight = 120; // 最小高度
    const maxHeight = 600; // 最大高度
    const padding = 40; // 上下内边距
    
    const calculatedHeight = lines * lineHeight + padding;
    return Math.max(minHeight, Math.min(maxHeight, calculatedHeight));
  }, [content, type]);

  // 检查编辑器实例是否有效
  const isEditorValid = (editor: any): boolean => {
    try {
      if (!editor || !editor.getContainerDomNode) return false;
      const container = editor.getContainerDomNode();
      return container && container.parentElement !== null;
    } catch {
      return false;
    }
  };

  // 处理AI助手操作（解释或优化）
  const handleAIAction = async (action: 'explain' | 'optimize', code: string) => {
    if (!code.trim()) {
      return;
    }

    setAiAction(action);
    setAiLoading(true);
    setAiResponse('');
    aiResponseRef.current = ''; // 重置 ref
    setShowAIDialog(true);
    selectedCodeRef.current = code;

    try {
      // 确保 AI 会话存在
      const sessionId = await ensureAISession();
      if (!sessionId) {
        setAiResponse('错误: 无法创建或获取AI会话，请稍后重试');
        setAiLoading(false);
        return;
      }

      // 对于解释和优化代码，代码通过 context 传递，prompt 只包含问题
      const prompt = action === 'explain' 
        ? '请解释以下代码的功能和逻辑'
        : '请优化以下代码，提供优化后的代码和说明';

      // 使用流式传输，优化和解释代码时不使用RAG检索
      // 代码通过 context 参数传递，避免在 prompt 中重复
      console.log(`[AI调试] 开始${action === 'explain' ? '解释' : '优化'}代码，prompt: ${prompt}, 代码长度: ${code.length}`);
      await apiClient.sendAIMessageStream(
        sessionId,
        prompt,
        code,  // 代码作为 context 传递
        (chunk: string) => {
          // 接收到每个chunk时，追加到响应中
          console.log(`[AI调试] 收到chunk (${action}):`, chunk.substring(0, 50));
          aiResponseRef.current += chunk; // 更新 ref
          setAiResponse((prev) => prev + chunk);
        },
        async (error: string) => {
          // 错误处理：如果是会话不存在，尝试重新创建会话并重试
          console.error(`[AI调试] ${action === 'explain' ? '解释' : '优化'}代码错误:`, error);
          if (error.includes('会话不存在') || error.includes('session not found') || error.includes('404')) {
            try {
              // 清除当前会话ID，强制重新创建
              setLocalAISessionId(null);
              const newSessionId = await ensureAISession();
              if (newSessionId) {
                // 重试请求（使用相同的 prompt 和 code）
                await apiClient.sendAIMessageStream(
                  newSessionId,
                  prompt,
                  code,  // 代码作为 context 传递
                  (chunk: string) => {
                    setAiResponse((prev) => prev + chunk);
                  },
                  (retryError: string) => {
                    setAiResponse(`错误: ${retryError}`);
                    setAiLoading(false);
                  },
                  () => {
                    setAiLoading(false);
                  },
                  false
                );
                return;
              }
            } catch (retryError) {
              console.error('重试AI请求失败:', retryError);
            }
          }
          // 其他错误或重试失败
          setAiResponse(`错误: ${error}`);
          setAiLoading(false);
        },
        () => {
          // 完成回调
          console.log(`[AI调试] ${action === 'explain' ? '解释' : '优化'}代码完成，响应长度: ${aiResponseRef.current.length}`);
          if (!aiResponseRef.current.trim()) {
            console.warn(`[AI调试] 警告：${action === 'explain' ? '解释' : '优化'}代码完成但响应为空`);
            setAiResponse('AI 未返回任何内容，请稍后重试或检查代码');
          }
          setAiLoading(false);
        },
        false  // useRag=false，优化和解释代码时不需要RAG检索
      );
    } catch (error: any) {
      console.error('AI助手调用失败:', error);
      setAiResponse(`错误: ${error.message || '调用AI助手失败'}`);
      setAiLoading(false);
    }
  };

  // 处理选中的代码（用于右键菜单）
  const handleSelectedCodeAction = async (action: 'explain' | 'optimize') => {
    if (!editorRef.current) {
      return;
    }

    try {
      const selection = editorRef.current.getSelection();
      if (!selection || selection.isEmpty()) {
        // 如果没有选中文本，使用全部代码
        handleAIAction(action, content);
        return;
      }

      const selectedText = editorRef.current.getModel()?.getValueInRange(selection) || '';
      if (!selectedText.trim()) {
        handleAIAction(action, content);
        return;
      }

      handleAIAction(action, selectedText);
    } catch (error: any) {
      console.error('获取选中代码失败:', error);
      // 如果获取选中代码失败，使用全部代码
      handleAIAction(action, content);
    }
  };

  // 当编辑器高度或内容变化时，更新编辑器布局
  useEffect(() => {
    if (editorRef.current && type === 'code' && isEditorValid(editorRef.current)) {
      // 保存当前光标位置
      const editor = editorRef.current;
      let position = null;
      try {
        position = editor.getPosition();
      } catch (e) {
        // 编辑器可能已销毁，忽略
        return;
      }
      
      // 延迟执行以确保 DOM 已更新
      const timer = setTimeout(() => {
        if (editorRef.current && isEditorValid(editorRef.current)) {
          try {
            editorRef.current.layout();
            // 恢复光标位置
            if (position) {
              editorRef.current.setPosition(position);
            }
          } catch (e) {
            // 编辑器已销毁，忽略错误
            console.warn('编辑器布局更新失败（可能已销毁）:', e);
          }
        }
      }, 0);
      return () => clearTimeout(timer);
    }
  }, [editorHeight, type]);

  // 当编辑器挂载后，如果内容已加载，确保布局正确
  useEffect(() => {
    if (editorRef.current && !editorMounted && isEditorValid(editorRef.current)) {
      setEditorMounted(true);
    }
  }, [editorRef.current, editorMounted]);
  
  useEffect(() => {
    if (editorMounted && editorRef.current && type === 'code' && content && content.trim()) {
      if (!isEditorValid(editorRef.current)) {
        return;
      }
      // 延迟执行，确保编辑器完全初始化
      const timer = setTimeout(() => {
        if (editorRef.current && isEditorValid(editorRef.current)) {
          try {
            editorRef.current.layout();
          } catch (e) {
            // 编辑器已销毁，忽略错误
            console.warn('编辑器布局更新失败（可能已销毁）:', e);
          }
        }
      }, 150);
      return () => clearTimeout(timer);
    }
  }, [editorMounted, type, content, editorHeight]);

  // 清理函数：组件卸载时清理编辑器引用
  useEffect(() => {
    return () => {
      // 组件卸载时清理编辑器引用
      if (editorRef.current) {
        try {
          // 不调用 dispose，让 Monaco Editor 自己管理生命周期
          // 只清理引用，避免访问已销毁的实例
          editorRef.current = null;
        } catch (e) {
          // 忽略清理错误
        }
      }
      setEditorMounted(false);
    };
  }, []);

  // 当类型变化时，重置编辑状态和输出
  useEffect(() => {
    if (type === 'code') {
      setIsEditing(true);
      setOutputs([]); // 切换为代码时清空输出
    } else {
      setIsEditing(false); // Markdown 默认预览模式
    }
  }, [type]);

  // 处理 WebSocket 消息回调（供外部调用）
  const handleWebSocketMessage = (message: WebSocketMessage) => {
    if (message.type === 'output' && message.data) {
      // 检查是否是完整的响应格式
      if (typeof message.data === 'object' && 'outputs' in message.data) {
        const response = message.data as JupyterResponse;
        const newOutputs = response.outputs || [];
        setOutputs(newOutputs);
        if (response.execution_count !== undefined) {
          setExecutionCount(response.execution_count);
        }
        // 检查是否有错误，设置运行状态
        if (hasError(newOutputs)) {
          setRunStatus('error');
        } else if (newOutputs.length > 0) {
          setRunStatus('success');
        }
      } else if (!Array.isArray(message.data)) {
        // 如果是单个输出，追加到现有输出
        setOutputs(prev => {
          const newOutputs = [...prev, message.data as JupyterOutput];
          // 检查是否有错误，设置运行状态
          if (hasError(newOutputs)) {
            setRunStatus('error');
          } else if (newOutputs.length > 0 && runStatus === 'running') {
            setRunStatus('success');
          }
          return newOutputs;
        });
      }
    } else if (message.type === 'status') {
      // 处理状态更新
      if (message.data === 'idle') {
        setIsRunning(false);
        // 如果之前是运行状态，检查输出是否有错误来设置最终状态
        setOutputs(prev => {
          if (runStatus === 'running') {
            if (hasError(prev)) {
              setRunStatus('error');
            } else if (prev.length > 0) {
              setRunStatus('success');
            }
          }
          return prev;
        });
      } else if (message.data === 'busy') {
        setIsRunning(true);
        setRunStatus('running');
      }
    } else if (message.type === 'error') {
      setIsRunning(false);
      const errorOutput: JupyterOutput = {
        type: 'error',
        ename: 'Error',
        evalue: (message.data as any)?.message || '执行出错',
        traceback: []
      };
      setOutputs([errorOutput]);
      setRunStatus('error');
    }
  };

  // 处理 WebSocket 消息（预留接口）
  // 如果 onMessage 回调被调用，说明外部有 WebSocket 消息需要处理
  useEffect(() => {
    // 注意：这里 onMessage 是一个回调函数，用于通知外部组件
    // 实际的消息处理应该在 page.tsx 中，通过调用 handleWebSocketMessage
    // 或者可以通过 ref 暴露 handleWebSocketMessage 方法
  }, [id, onMessage]);

  // 检查输出中是否有错误
  const hasError = (outputs: JupyterOutput[]): boolean => {
    return outputs.some(output => output.type === 'error');
  };

  const handleRun = async () => {
    if (!content.trim()) {
      setOutputs([{
        type: 'stream',
        name: 'stdout',
        text: '// 代码为空'
      }]);
      setRunStatus('idle');
      return;
    }

    setIsRunning(true);
    setRunStatus('running');
    setOutputs([]); // 清空之前的输出

    try {
      if (onRun) {
        console.log('[NotebookCell] 开始执行代码:', { cellId: id, contentLength: content.length });
        const result = await onRun(id, content);
        console.log('[NotebookCell] 收到执行结果:', result);
        
        // 处理 API 响应
        if (result && 'outputs' in result) {
          const response = result as JupyterResponse;
          console.log('[NotebookCell] 设置输出:', response.outputs);
          // 调试：检查图片输出
          response.outputs.forEach((out, idx) => {
            if (out.type === 'display_data' && out.data?.['image/png']) {
              const imgData = out.data['image/png'];
              console.log(`[NotebookCell] 输出 ${idx} 包含图片:`, {
                type: typeof imgData,
                length: String(imgData).length,
                preview: String(imgData).substring(0, 50),
                startsWithData: String(imgData).startsWith('data:'),
                isValidBase64: /^[A-Za-z0-9+/=]+$/.test(String(imgData).replace(/^data:image\/png;base64,/, ''))
              });
            }
          });
          const newOutputs = response.outputs || [];
          setOutputs(newOutputs);
          if (response.execution_count !== undefined) {
            setExecutionCount(response.execution_count);
          }
          
          // 检查是否有错误，设置运行状态
          if (hasError(newOutputs)) {
            setRunStatus('error');
          } else {
            setRunStatus('success');
          }
        } else {
          console.warn('[NotebookCell] 响应格式不正确:', result);
          setRunStatus('error');
        }
      } else {
        console.warn('[NotebookCell] onRun 回调未定义');
        setRunStatus('error');
      }
    } catch (error: any) {
      console.error('[NotebookCell] 执行出错:', error);
      // 处理错误
      const errorOutput: JupyterOutput = {
        type: 'error',
        ename: error.name || 'Error',
        evalue: error.message || '执行出错',
        traceback: error.stack ? error.stack.split('\n') : []
      };
      setOutputs([errorOutput]);
      setRunStatus('error');
    } finally {
      setIsRunning(false);
    }
  };

  const handleTypeChange = (newType: CellType) => {
    if (onTypeChange) {
      onTypeChange(id, newType);
    }
  };

  // 渲染单个输出
  const renderOutput = (output: JupyterOutput, index: number) => {
    switch (output.type) {
      case 'stream':
        const streamText = Array.isArray(output.text) 
          ? output.text.join('') 
          : (output.text || '');
        const isStderr = output.name === 'stderr';
        return (
          <div 
            key={index}
            className={`font-mono text-sm p-4 rounded-lg border-2 shadow-sm ${
              isStderr 
                ? 'bg-gradient-to-br from-red-50 to-red-100/50 text-red-900 border-red-300' 
                : 'bg-gradient-to-br from-gray-50 to-gray-100/50 text-gray-900 border-gray-300'
            }`}
          >
            <pre className="whitespace-pre-wrap leading-relaxed">{streamText}</pre>
          </div>
        );

      case 'execute_result':
      case 'display_data':
        // 优先显示图片
        if (output.data?.['image/png']) {
          const imageData = output.data['image/png'];
          // 确保是字符串类型
          let imageDataStr = typeof imageData === 'string' ? imageData : String(imageData);
          
          // 构建 data URI
          let imageSrc: string;
          
          // 检查是否已经是完整的 data URI
          if (imageDataStr.startsWith('data:image/png;base64,')) {
            // 已经是完整的 data URI，清理 base64 部分中的空白字符
            const base64Part = imageDataStr.substring(22); // 跳过 'data:image/png;base64,' 前缀
            const cleanedBase64 = base64Part.replace(/\s+/g, '');
            imageSrc = `data:image/png;base64,${cleanedBase64}`;
          } else if (imageDataStr.startsWith('data:')) {
            // 其他 data URI 格式，保持原样
            imageSrc = imageDataStr;
          } else if (imageDataStr.startsWith('http://') || imageDataStr.startsWith('https://')) {
            // URL 格式
            imageSrc = imageDataStr;
          } else {
            // 纯 base64 数据，清理空白字符后添加前缀
            const cleanedBase64 = imageDataStr.replace(/\s+/g, '');
            imageSrc = `data:image/png;base64,${cleanedBase64}`;
          }
          
          console.log('[NotebookCell] 渲染 PNG 图片:', {
            originalLength: imageDataStr.length,
            srcLength: imageSrc.length,
            srcPrefix: imageSrc.substring(0, 30),
            hasDataPrefix: imageSrc.startsWith('data:image/png;base64,')
          });
          
          return (
            <div 
              key={index}
              className="p-4 bg-white border-2 border-gray-200 rounded-lg shadow-sm"
            >
              <img 
                src={imageSrc} 
                alt="Plot" 
                className="max-w-full h-auto rounded"
                style={{ maxHeight: '600px' }}
                onError={(e) => {
                  console.error('[NotebookCell] PNG 图片加载失败:', {
                    srcLength: imageSrc.length,
                    srcPrefix: imageSrc.substring(0, 50),
                    originalDataLength: imageDataStr.length,
                    originalDataPreview: imageDataStr.substring(0, 50)
                  });
                  const target = e.target as HTMLImageElement;
                  target.style.display = 'none';
                  const parent = target.parentElement;
                  if (parent) {
                    parent.innerHTML = `
                      <div class="p-4 bg-red-50 border-2 border-red-200 rounded-lg text-red-800">
                        <p class="font-semibold">图片加载失败</p>
                        <p class="text-sm mt-1">数据长度: ${imageDataStr.length} 字符</p>
                        <p class="text-sm">src 长度: ${imageSrc.length} 字符</p>
                        <p class="text-sm">数据预览: ${imageDataStr.substring(0, 100)}...</p>
                      </div>
                    `;
                  }
                }}
                onLoad={() => {
                  console.log('[NotebookCell] PNG 图片加载成功');
                }}
              />
            </div>
          );
        }
        
        if (output.data?.['image/jpeg']) {
          const imageData = output.data['image/jpeg'];
          // 确保是字符串类型
          let imageDataStr = typeof imageData === 'string' ? imageData : String(imageData);
          
          // 构建 data URI
          let imageSrc: string;
          
          // 检查是否已经是完整的 data URI
          if (imageDataStr.startsWith('data:image/jpeg;base64,')) {
            // 已经是完整的 data URI，清理 base64 部分中的空白字符
            const base64Part = imageDataStr.substring(23); // 跳过 'data:image/jpeg;base64,' 前缀
            const cleanedBase64 = base64Part.replace(/\s+/g, '');
            imageSrc = `data:image/jpeg;base64,${cleanedBase64}`;
          } else if (imageDataStr.startsWith('data:image/jpg;base64,')) {
            // 处理 jpg 别名
            const base64Part = imageDataStr.substring(22);
            const cleanedBase64 = base64Part.replace(/\s+/g, '');
            imageSrc = `data:image/jpeg;base64,${cleanedBase64}`;
          } else if (imageDataStr.startsWith('data:')) {
            // 其他 data URI 格式，保持原样
            imageSrc = imageDataStr;
          } else if (imageDataStr.startsWith('http://') || imageDataStr.startsWith('https://')) {
            // URL 格式
            imageSrc = imageDataStr;
          } else {
            // 纯 base64 数据，清理空白字符后添加前缀
            const cleanedBase64 = imageDataStr.replace(/\s+/g, '');
            imageSrc = `data:image/jpeg;base64,${cleanedBase64}`;
          }
          
          console.log('[NotebookCell] 渲染 JPEG 图片:', {
            originalLength: imageDataStr.length,
            srcLength: imageSrc.length,
            hasDataPrefix: imageSrc.startsWith('data:image/jpeg;base64,')
          });
          
          return (
            <div 
              key={index}
              className="p-4 bg-white border-2 border-gray-200 rounded-lg shadow-sm"
            >
              <img 
                src={imageSrc} 
                alt="Plot" 
                className="max-w-full h-auto rounded"
                style={{ maxHeight: '600px' }}
                onError={(e) => {
                  console.error('[NotebookCell] JPEG 图片加载失败:', {
                    srcLength: imageSrc.length,
                    srcPrefix: imageSrc.substring(0, 50),
                    originalDataLength: imageDataStr.length
                  });
                  const target = e.target as HTMLImageElement;
                  target.style.display = 'none';
                  const parent = target.parentElement;
                  if (parent) {
                    parent.innerHTML = `
                      <div class="p-4 bg-red-50 border-2 border-red-200 rounded-lg text-red-800">
                        <p class="font-semibold">图片加载失败</p>
                        <p class="text-sm mt-1">数据长度: ${imageDataStr.length} 字符</p>
                        <p class="text-sm">src 长度: ${imageSrc.length} 字符</p>
                      </div>
                    `;
                  }
                }}
                onLoad={() => {
                  console.log('[NotebookCell] JPEG 图片加载成功');
                }}
              />
            </div>
          );
        }
        
        // 优先显示 text/plain，如果有 text/html 则显示 HTML
        const textData = output.data?.['text/plain'] || output.data?.['text/html'];
        const displayText = Array.isArray(textData) 
          ? textData.join('') 
          : (textData || '');
        
        if (output.data?.['text/html']) {
          return (
            <div 
              key={index}
              className="p-4 bg-white border-2 border-gray-200 rounded-lg shadow-sm"
              dangerouslySetInnerHTML={{ __html: displayText }}
            />
          );
        }
        
        return (
          <div 
            key={index}
            className="font-mono text-sm p-4 bg-gradient-to-br from-blue-50 to-indigo-50/50 border-2 border-blue-200 rounded-lg shadow-sm"
          >
            <pre className="whitespace-pre-wrap leading-relaxed text-gray-900">{displayText}</pre>
          </div>
        );

      case 'error':
        const errorName = output.ename || 'Error';
        const errorValue = output.evalue || '未知错误';
        const traceback = output.traceback || [];
        
        return (
          <div 
            key={index}
            className="p-5 bg-gradient-to-br from-red-50 to-red-100/50 border-2 border-red-300 rounded-lg shadow-sm"
          >
            <div className="flex items-start gap-3 mb-3">
              <div className="text-2xl">⚠️</div>
              <div className="flex-1">
                <div className="font-bold text-red-900 text-base mb-1">
                  {errorName}
                </div>
                <div className="text-red-800 text-sm">
                  {errorValue}
                </div>
              </div>
            </div>
            {traceback.length > 0 && (
              <div className="mt-4 pt-4 border-t border-red-300">
                <div className="font-mono text-xs text-red-700 bg-red-50/50 p-3 rounded border border-red-200">
                  <pre className="whitespace-pre-wrap leading-relaxed">
                    {traceback.join('\n')}
                  </pre>
                </div>
              </div>
            )}
          </div>
        );

      default:
        return null;
    }
  };

  return (
    <div className="bg-white rounded-xl border border-gray-200 mb-4 shadow-sm hover:shadow-md transition-all duration-200 overflow-hidden">
      {/* 工具栏 */}
      <div className="flex items-center justify-between px-4 py-2.5 bg-gradient-to-r from-gray-50 to-gray-100/50 border-b border-gray-200">
        <div className="flex items-center gap-3">
          {/* 单元格类型标识 */}
          {type === 'markdown' ? (
            <div className="flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-purple-500"></div>
              <span className="text-xs font-semibold text-gray-600 uppercase tracking-wide">
                Markdown
              </span>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <div className="w-2 h-2 rounded-full bg-blue-500"></div>
              <span className="text-xs font-mono font-semibold text-gray-600">
                {executionCount !== null ? `In [${executionCount}]` : 'In [ ]'}
              </span>
            </div>
          )}

          {/* 类型切换按钮 */}
          <div className="flex gap-0.5 bg-white rounded-lg border border-gray-300 p-0.5 shadow-sm">
            <button
              onClick={() => handleTypeChange('markdown')}
              className={`px-3 py-1 text-xs font-medium transition-all duration-150 rounded ${
                type === 'markdown'
                  ? 'bg-purple-500 text-white shadow-sm'
                  : 'text-gray-600 hover:bg-gray-50'
              }`}
            >
              📝 Markdown
            </button>
            <button
              onClick={() => handleTypeChange('code')}
              className={`px-3 py-1 text-xs font-medium transition-all duration-150 rounded ${
                type === 'code'
                  ? 'bg-blue-500 text-white shadow-sm'
                  : 'text-gray-600 hover:bg-gray-50'
              }`}
            >
              💻 Code
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {/* 上移/下移按钮（暂时禁用） */}
          {/* <div className="flex flex-col gap-0.5">
            <button
              onClick={() => onMoveUp?.(id)}
              disabled={!canMoveUp}
              className="px-2 py-1 text-xs text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded transition-all duration-150 disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:text-gray-400 disabled:hover:bg-transparent"
              aria-label="上移单元格"
              title="上移单元格"
            >
              <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 15l7-7 7 7" />
              </svg>
            </button>
            <button
              onClick={() => onMoveDown?.(id)}
              disabled={!canMoveDown}
              className="px-2 py-1 text-xs text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded transition-all duration-150 disabled:opacity-30 disabled:cursor-not-allowed disabled:hover:text-gray-400 disabled:hover:bg-transparent"
              aria-label="下移单元格"
              title="下移单元格"
            >
              <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
              </svg>
            </button>
          </div> */}

          {/* Markdown 编辑/预览切换 */}
          {type === 'markdown' && (
            <button
              onClick={() => setIsEditing(!isEditing)}
              className="px-3 py-1.5 text-xs font-medium text-gray-700 hover:text-gray-900 hover:bg-white rounded-lg transition-all duration-150 border border-gray-300 shadow-sm hover:shadow"
            >
              {isEditing ? '👁️ 预览' : '✏️ 编辑'}
            </button>
          )}

          {/* 运行按钮（仅代码单元格） */}
          {type === 'code' && (
            <button
              onClick={handleRun}
              disabled={isRunning}
              className={`px-4 py-1.5 text-xs font-semibold rounded-lg transition-all duration-150 shadow-sm hover:shadow-md disabled:shadow-none flex items-center gap-1.5 disabled:cursor-not-allowed ${
                isRunning
                  ? 'bg-gradient-to-r from-gray-400 to-gray-500 text-white'
                  : runStatus === 'success'
                  ? 'bg-gradient-to-r from-green-500 to-green-600 text-white hover:from-green-600 hover:to-green-700'
                  : runStatus === 'error'
                  ? 'bg-gradient-to-r from-red-500 to-red-600 text-white hover:from-red-600 hover:to-red-700'
                  : 'bg-gradient-to-r from-blue-600 to-blue-700 text-white hover:from-blue-700 hover:to-blue-800'
              }`}
            >
              {isRunning ? (
                <>
                  <span className="animate-spin">⏳</span>
                  <span>运行中...</span>
                </>
              ) : runStatus === 'success' ? (
                <>
                  <span>✅</span>
                  <span>运行成功</span>
                </>
              ) : runStatus === 'error' ? (
                <>
                  <span>❌</span>
                  <span>运行失败</span>
                </>
              ) : (
                <>
                  <span>▶️</span>
                  <span>运行</span>
                </>
              )}
            </button>
          )}

          {/* AI助手按钮（仅代码单元格） */}
          {type === 'code' && (aiSessionId || localAISessionId) && (
            <>
              <button
                onClick={() => handleAIAction('explain', content)}
                disabled={aiLoading || !content.trim()}
                className="px-3 py-1.5 text-xs font-medium bg-gradient-to-r from-purple-500 to-purple-600 text-white rounded-lg hover:from-purple-600 hover:to-purple-700 disabled:from-gray-400 disabled:to-gray-500 disabled:cursor-not-allowed transition-all duration-150 shadow-sm hover:shadow-md disabled:shadow-none flex items-center gap-1.5"
                title="解释代码"
              >
                {aiLoading && aiAction === 'explain' ? (
                  <>
                    <span className="animate-spin">⏳</span>
                    <span>解释中...</span>
                  </>
                ) : (
                  <>
                    <span>💡</span>
                    <span>解释</span>
                  </>
                )}
              </button>
              <button
                onClick={() => handleAIAction('optimize', content)}
                disabled={aiLoading || !content.trim()}
                className="px-3 py-1.5 text-xs font-medium bg-gradient-to-r from-green-500 to-green-600 text-white rounded-lg hover:from-green-600 hover:to-green-700 disabled:from-gray-400 disabled:to-gray-500 disabled:cursor-not-allowed transition-all duration-150 shadow-sm hover:shadow-md disabled:shadow-none flex items-center gap-1.5"
                title="优化代码"
              >
                {aiLoading && aiAction === 'optimize' ? (
                  <>
                    <span className="animate-spin">⏳</span>
                    <span>优化中...</span>
                  </>
                ) : (
                  <>
                    <span>⚡</span>
                    <span>优化</span>
                  </>
                )}
              </button>
            </>
          )}

          {/* 删除按钮 */}
          {onDelete && (
            <button
              onClick={() => onDelete(id)}
              className="px-2.5 py-1.5 text-lg text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-all duration-150"
              aria-label="删除单元格"
              title="删除单元格"
            >
              🗑️
            </button>
          )}
        </div>
      </div>

      {/* 内容区域 */}
      <div className="p-5">
        {type === 'markdown' ? (
          // Markdown 单元格
          isEditing ? (
            <div className="border-2 border-gray-200 rounded-lg overflow-hidden shadow-inner bg-gray-50/50">
              <Editor
                key={`markdown-${id}`}
                height="200px"
                defaultLanguage="markdown"
                value={content}
                onChange={(value) => {
                  setContent(value || '');
                  if (onContentChange) {
                    onContentChange(id, value || '');
                  }
                }}
                onMount={(editor) => {
                  // Markdown 编辑器也需要管理实例，避免移动时出错
                  // 但不需要像代码编辑器那样复杂的管理
                  // 清理之前的引用（如果有）
                  if (editorRef.current && editorRef.current !== editor) {
                    try {
                      editorRef.current = null;
                    } catch (e) {
                      // 忽略错误
                    }
                  }
                }}
                theme="vs-light"
                options={{
                  minimap: { enabled: false },
                  fontSize: 14,
                  lineNumbers: 'off',
                  scrollBeyondLastLine: false,
                  automaticLayout: true,
                  wordWrap: 'on',
                  padding: { top: 16, bottom: 16 },
                  fontFamily: 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace',
                }}
              />
            </div>
          ) : (
            <div className="prose prose-sm max-w-none p-6 min-h-[100px] bg-gradient-to-br from-gray-50 to-white rounded-lg border border-gray-100">
              {content ? (
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {content}
                </ReactMarkdown>
              ) : (
                <span className="text-gray-400 italic">*空单元格*</span>
              )}
            </div>
          )
        ) : (
          // 代码单元格
          <div className="border-2 border-gray-200 rounded-lg overflow-hidden shadow-inner bg-gradient-to-br from-gray-50 to-gray-100/30">
            <Editor
              key={`code-${id}`}
              height={`${editorHeight}px`}
              defaultLanguage="python"
              value={content}
              onChange={(value) => {
                setContent(value || '');
                if (onContentChange) {
                  onContentChange(id, value || '');
                }
              }}
              onMount={(editor, monaco) => {
                // 清理之前的引用（如果有）
                if (editorRef.current && editorRef.current !== editor) {
                  try {
                    editorRef.current = null;
                  } catch (e) {
                    // 忽略错误
                  }
                }
                
                // 保存编辑器实例引用
                editorRef.current = editor;
                setEditorMounted(true);
                
                // 添加右键菜单：解释和优化
                if ((aiSessionId || localAISessionId) && monaco) {
                  // 解释代码
                  editor.addAction({
                    id: 'ai-explain',
                    label: '💡 AI解释代码',
                    contextMenuGroupId: 'ai',
                    contextMenuOrder: 1,
                    run: () => {
                      handleSelectedCodeAction('explain');
                    }
                  });

                  // 优化代码
                  editor.addAction({
                    id: 'ai-optimize',
                    label: '⚡ AI优化代码',
                    contextMenuGroupId: 'ai',
                    contextMenuOrder: 2,
                    run: () => {
                      handleSelectedCodeAction('optimize');
                    }
                  });
                }
                
                // 确保编辑器在挂载后正确布局
                setTimeout(() => {
                  // 检查编辑器是否仍然有效
                  if (!editor || !editor.getContainerDomNode) {
                    return;
                  }
                  
                  try {
                    // 重新计算高度（处理 \r 换行符）
                    const codeToMeasure = content || '';
                    const normalizedContent = codeToMeasure.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
                    const lines = normalizedContent.split('\n').length;
                    const calculatedHeight = Math.max(120, Math.min(600, lines * 22 + 40));
                    
                    // 更新编辑器高度
                    const containerNode = editor.getContainerDomNode();
                    if (containerNode) {
                      const container = containerNode.parentElement;
                      if (container) {
                        container.style.height = `${calculatedHeight}px`;
                      }
                    }
                    
                    editor.layout();
                    
                    // 再次延迟布局，确保高度正确
                    setTimeout(() => {
                      if (editor) {
                        try {
                          // 检查编辑器是否仍然有效
                          const containerNode = editor.getContainerDomNode();
                          if (containerNode && containerNode.parentElement) {
                            editor.layout();
                          }
                        } catch (e) {
                          // 编辑器可能已销毁，忽略
                        }
                      }
                    }, 100);
                  } catch (e) {
                    // 编辑器可能已销毁，忽略错误
                    console.warn('编辑器初始化失败（可能已销毁）:', e);
                  }
                }, 50);
              }}
              theme="vs-light"
              options={{
                minimap: { enabled: false },
                fontSize: 15,
                lineHeight: 22,
                letterSpacing: 0.3,
                lineNumbers: 'on',
                lineNumbersMinChars: 3,
                scrollBeyondLastLine: false,
                automaticLayout: true,
                tabSize: 4,
                insertSpaces: true,
                wordWrap: 'on',
                wrappingIndent: 'indent',
                padding: { top: 20, bottom: 20 },
                fontFamily: '"JetBrains Mono", "Fira Code", "SF Mono", "Monaco", "Cascadia Code", "Consolas", "Courier New", monospace',
                fontLigatures: 'on',
                renderLineHighlight: 'all',
                selectionHighlight: true,
                occurrencesHighlight: 'singleFile',
                renderWhitespace: 'selection',
                cursorBlinking: 'smooth',
                cursorSmoothCaretAnimation: 'on',
                smoothScrolling: true,
                bracketPairColorization: {
                  enabled: true,
                },
                guides: {
                  indentation: true,
                  bracketPairs: true,
                },
                colorDecorators: true,
                suggest: {
                  showKeywords: true,
                  showSnippets: true,
                },
                quickSuggestions: {
                  other: true,
                  comments: false,
                  strings: true,
                },
                formatOnPaste: false,
                formatOnType: false,
                scrollbar: {
                  vertical: 'auto',
                  horizontal: 'auto',
                  useShadows: false,
                  verticalHasArrows: false,
                  horizontalHasArrows: false,
                  verticalScrollbarSize: 10,
                  horizontalScrollbarSize: 10,
                },
                overviewRulerBorder: false,
                hideCursorInOverviewRuler: true,
              }}
            />
          </div>
        )}

        {/* 输出区域（仅代码单元格） */}
        {type === 'code' && outputs.length > 0 && (
          <div className="mt-5 border-t-2 border-gray-200 pt-5 space-y-3">
            <div className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2 flex items-center gap-2">
              <div className="w-1 h-1 rounded-full bg-gray-400"></div>
              Output
            </div>
            {outputs.map((output, index) => renderOutput(output, index))}
          </div>
        )}
      </div>

      {/* AI助手回复对话框 */}
      {showAIDialog && (
        <>
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-sm z-50 transition-opacity"
            onClick={() => {
              setShowAIDialog(false);
              setAiResponse('');
              setAiAction(null);
            }}
          />
          <div className="fixed inset-0 flex items-center justify-center z-50 p-4">
            <div
              className="bg-white rounded-2xl shadow-2xl p-6 w-full max-w-3xl max-h-[80vh] border border-gray-200/50 backdrop-blur-md flex flex-col"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 bg-gradient-to-br from-purple-500 to-purple-600 rounded-xl flex items-center justify-center">
                    {aiAction === 'explain' ? (
                      <span className="text-2xl">💡</span>
                    ) : (
                      <span className="text-2xl">⚡</span>
                    )}
                  </div>
                  <h3 className="text-xl font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent">
                    {aiAction === 'explain' ? 'AI代码解释' : 'AI代码优化'}
                  </h3>
                </div>
                <button
                  onClick={() => {
                    setShowAIDialog(false);
                    setAiResponse('');
                    setAiAction(null);
                  }}
                  className="p-2 hover:bg-gray-100 rounded-lg transition-colors"
                >
                  <svg className="w-5 h-5 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              
              <div className="flex-1 overflow-y-auto mb-4">
                {aiLoading ? (
                  <div className="flex flex-col items-center justify-center py-12">
                    <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div>
                    <div className="text-gray-500 text-sm">AI正在思考中...</div>
                  </div>
                ) : aiResponse ? (
                  <div className="prose prose-sm max-w-none p-4 bg-gray-50 rounded-lg border border-gray-200">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>
                      {aiResponse}
                    </ReactMarkdown>
                  </div>
                ) : null}
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-gray-200">
                <button
                  onClick={() => {
                    setShowAIDialog(false);
                    setAiResponse('');
                    setAiAction(null);
                  }}
                  className="px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
                >
                  关闭
                </button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
