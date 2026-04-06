'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import NotebookCell, { CellType } from '@/components/NotebookCell';
import FileExplorer from '@/components/FileExplorer';
import FileViewer from '@/components/FileViewer';
import AIAssistant from '@/components/AIAssistant';
import { useAuth } from '@/contexts/AuthContext';
import { apiClient, SessionStartResponse, SessionStatus } from '@/lib/api';
import { JupyterResponse } from '@/types/jupyter';

interface Cell {
  id: string;
  type: CellType;
  content: string;
}

export default function Home() {
  const { user, loading: authLoading, isAuthenticated } = useAuth();
  const router = useRouter();
  const [cells, setCells] = useState<Cell[]>([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const [saveStatus, setSaveStatus] = useState<'saved' | 'saving' | 'unsaved'>('saved');
  const [lastSavedTime, setLastSavedTime] = useState<Date | null>(null);
  const [showFileExplorer, setShowFileExplorer] = useState(true);
  const [currentFilePath, setCurrentFilePath] = useState<string | null>(null);
  const [sessionInitialized, setSessionInitialized] = useState(false);
  const [containerReady, setContainerReady] = useState(false);
  const [initializationMessage, setInitializationMessage] = useState<string>('');
  const [isResetting, setIsResetting] = useState(false);
  const [viewMode, setViewMode] = useState<'notebook' | 'file'>('notebook');
  const [fileContent, setFileContent] = useState<string>('');
  const [showAIAssistant, setShowAIAssistant] = useState(true);
  const [currentAISessionId, setCurrentAISessionId] = useState<string | null>(null);
  const [fileInitialized, setFileInitialized] = useState(false);
  const [showWelcomeGuide, setShowWelcomeGuide] = useState(false);

  // 检查认证状态
  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login');
    }
  }, [authLoading, isAuthenticated, router]);

  // 加载会话状态
  useEffect(() => {
    if (isAuthenticated) {
      loadAISession();
    }
  }, [isAuthenticated]);

  // 加载或创建AI会话
  const loadAISession = async () => {
    try {
      const response = await apiClient.getAISessions();
      if (response.status === 'ok' && response.data && response.data.length > 0) {
        // 使用第一个会话
        setCurrentAISessionId(response.data[0].session_id);
      } else {
        // 如果没有会话，创建一个新的
        const createResponse = await apiClient.createAISession();
        if (createResponse.status === 'ok' && createResponse.data) {
          setCurrentAISessionId(createResponse.data.session_id);
        }
      }
    } catch (error) {
      console.error('加载AI会话失败:', error);
    }
  };


  const handleAddCell = (type: CellType = 'code') => {
    const newId = Date.now().toString();
    setCells([...cells, { id: newId, type, content: '' }]);
    setSaveStatus('unsaved');
  };

  const handleDeleteCell = (id: string) => {
    setCells(cells.filter(cell => cell.id !== id));
    setSaveStatus('unsaved');
  };

  const handleTypeChange = (id: string, newType: CellType) => {
    setCells(cells.map(cell => 
      cell.id === id ? { ...cell, type: newType } : cell
    ));
    setSaveStatus('unsaved');
  };

  const handleContentChange = (id: string, content: string) => {
    setCells(cells.map(cell => 
      cell.id === id ? { ...cell, content } : cell
    ));
    // 标记为未保存（不自动保存）
    setSaveStatus('unsaved');
  };

  // 上移单元格
  const handleMoveCellUp = (id: string) => {
    const index = cells.findIndex(cell => cell.id === id);
    if (index > 0) {
      const newCells = [...cells];
      [newCells[index - 1], newCells[index]] = [newCells[index], newCells[index - 1]];
      setCells(newCells);
      setSaveStatus('unsaved');
    }
  };

  // 下移单元格
  const handleMoveCellDown = (id: string) => {
    const index = cells.findIndex(cell => cell.id === id);
    if (index < cells.length - 1) {
      const newCells = [...cells];
      [newCells[index], newCells[index + 1]] = [newCells[index + 1], newCells[index]];
      setCells(newCells);
      setSaveStatus('unsaved');
    }
  };

  // 保存文件内容
  const saveFile = useCallback(async () => {
    if (!currentFilePath || viewMode !== 'file') return;
    if (saveStatus === 'saving') return;
    
    setSaveStatus('saving');
    try {
      await apiClient.createFile(currentFilePath, fileContent, false);
      setSaveStatus('saved');
      setLastSavedTime(new Date());
    } catch (error) {
      console.error('保存文件失败:', error);
      setSaveStatus('unsaved');
    }
  }, [currentFilePath, fileContent, viewMode, saveStatus]);

  // 保存 Notebook 函数（保存到文件系统）
  const saveNotebook = useCallback(async () => {
    if (!currentFilePath) {
      // 如果没有当前文件路径，提示用户先选择或创建文件
      alert('请先选择一个文件或创建新文件');
      return;
    }
    
    // 如果已经是保存中状态，不重复保存
    if (saveStatus === 'saving') return;
    
    setSaveStatus('saving');
    
    try {
      // 构建 Jupyter Notebook 格式的 JSON
      const notebookContent = {
        cells: cells.map(cell => {
          // 将 cell.content（字符串）转换为 Jupyter Notebook 格式的 source 数组
          // 在 Jupyter Notebook 格式中，source 数组的每个元素应该包含换行符（除了最后一个元素）
          let source: string[];
          if (typeof cell.content === 'string') {
            // 将字符串按换行符分割，然后为每行添加换行符（除了最后一行）
            const lines = cell.content.split('\n');
            source = lines.map((line, index) => {
              // 除了最后一行，其他行都添加换行符
              // 如果最后一行是空字符串（原内容以换行符结尾），也添加换行符
              if (index < lines.length - 1) {
                return line + '\n';
              } else {
                // 最后一行：如果原内容以换行符结尾，添加换行符；否则不添加
                // 检查原内容是否以换行符结尾
                const originalEndsWithNewline = cell.content.endsWith('\n');
                return originalEndsWithNewline ? line + '\n' : line;
              }
            });
            // 如果最后一行是空字符串且原内容以换行符结尾，保留这个空字符串元素
            if (lines.length > 1 && lines[lines.length - 1] === '' && cell.content.endsWith('\n')) {
              // 已经在上面处理了
            }
          } else {
            // 如果已经是数组，直接使用（不应该发生，但为了安全）
            source = cell.content as string[];
          }
          
          return {
            id: cell.id,
            cell_type: cell.type,
            source: source,
            metadata: {},
            outputs: [],
            execution_count: null,
          };
        }),
        metadata: {
          kernelspec: {
            display_name: "Python 3",
            language: "python",
            name: "python3"
          },
          language_info: {
            name: "python",
            version: "3.8.0"
          }
        },
        nbformat: 4,
        nbformat_minor: 4
      };
      
      // 将 Notebook 内容保存到文件
      const content = JSON.stringify(notebookContent, null, 2);
      await apiClient.createFile(currentFilePath, content, false);
      
      setSaveStatus('saved');
      setLastSavedTime(new Date());
      console.log('Notebook 已保存到:', currentFilePath);
    } catch (error) {
      console.error('保存 Notebook 失败:', error);
      setSaveStatus('unsaved');
    }
  }, [currentFilePath, cells, saveStatus]);

  // 手动保存
  const handleManualSave = async () => {
    if (viewMode === 'notebook') {
      await saveNotebook();
    } else {
      await saveFile();
    }
  };

  // 监听 Ctrl+S / Cmd+S 快捷键
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      // 检查是否按下了 Ctrl+S (Windows/Linux) 或 Cmd+S (Mac)
      if ((event.ctrlKey || event.metaKey) && event.key === 's') {
        event.preventDefault(); // 阻止浏览器默认的保存行为
        
        // 只有在有当前文件时才保存
        if (currentFilePath && saveStatus !== 'saving') {
          if (viewMode === 'notebook') {
            saveNotebook();
          } else {
            saveFile();
          }
        }
      }
    };

    // 添加事件监听器
    window.addEventListener('keydown', handleKeyDown);

    // 清理函数：组件卸载时移除事件监听器
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [currentFilePath, saveStatus, saveNotebook, saveFile, viewMode]);


  // 处理代码执行（使用 JWT token）
  const handleRunCode = async (cellId: string, code: string): Promise<JupyterResponse> => {
    try {
      // 确保会话存在
      try {
        await apiClient.createSession();
      } catch (error) {
        // 会话可能已存在，忽略
      }

      console.log('[handleRunCode] 开始执行代码:', { cellId, codeLength: code.length });
      const result = await apiClient.executeCode(code, cellId);
      
      console.log('[handleRunCode] 收到响应:', {
        hasResult: !!result,
        resultKeys: result ? Object.keys(result) : [],
        hasOutputs: result && 'outputs' in result,
        outputsLength: result && 'outputs' in result ? (result.outputs as any[]).length : 0
      });
      
      
      // 确保返回正确的格式
      if (result && 'outputs' in result) {
        const outputs = result.outputs || [];
        console.log('[handleRunCode] 返回输出:', {
          count: outputs.length,
          types: outputs.map((o: any) => o.type),
          hasImages: outputs.some((o: any) => o.data && (o.data['image/png'] || o.data['image/jpeg']))
        });
        return {
          outputs: outputs,
          execution_count: result.execution_count,
        };
      } else {
        // 如果格式不对，尝试转换
        console.warn('[handleRunCode] 响应格式异常:', result);
        return {
          outputs: [{
            type: 'error',
            ename: 'FormatError',
            evalue: `响应格式不正确: ${JSON.stringify(result).substring(0, 200)}`,
            traceback: [],
          }],
        };
      }
    } catch (error: any) {
      console.error('[handleRunCode] 执行代码出错:', error);
      console.error('[handleRunCode] 错误详情:', {
        name: error.name,
        message: error.message,
        stack: error.stack?.substring(0, 200)
      });
      return {
        outputs: [{
          type: 'error',
          ename: error.name || 'NetworkError',
          evalue: error.message || '网络请求失败',
          traceback: error.stack ? error.stack.split('\n').slice(0, 5) : [],
        }],
      };
    }
  };

  const handleWebSocketMessage = (cellId: string, message: any) => {
    // WebSocket 消息处理（预留）
    console.log('WebSocket message:', cellId, message);
  };

  // 处理文件内容更改
  const handleFileContentChange = useCallback(async (newContent: string) => {
    setFileContent(newContent);
    setSaveStatus('unsaved');
  }, []);

  // 重置内核
  const handleResetKernel = async () => {
    if (isResetting) return; // 防止重复点击
    
    setIsResetting(true);
    try {
      const result = await apiClient.restartKernel();
      if (result.success) {
        // 重置成功，清空所有单元格的输出（保持内容不变）
        setCells(cells.map(cell => ({ ...cell })));
      }
    } catch (error: any) {
      console.error('重置内核失败:', error);
      // 静默失败，不显示弹窗
    } finally {
      setIsResetting(false);
    }
  };

  const { logout } = useAuth();

  const handleLogout = async () => {
    try {
      await apiClient.shutdownSession();
    } catch (error) {
      // 忽略错误
    }
    logout();
    router.push('/login');
  };

  // 初始化会话（页面加载时自动创建，等待容器就绪）
  useEffect(() => {
    const initSession = async () => {
      if (!isAuthenticated || sessionInitialized) return;
      
      try {
        setInitializationMessage('正在创建会话...');
        const sessionInfo = await apiClient.createSession();
        
        // 检查容器是否已就绪
        if (sessionInfo.container_ready !== false) {
          // 容器已就绪，或者后端已等待就绪
          setSessionInitialized(true);
          setContainerReady(true);
          setInitializationMessage('');
          console.log('会话初始化成功，容器已就绪');
        } else {
          // 容器可能还在启动，等待就绪
          setInitializationMessage('等待容器就绪...');
          await waitForContainerReady(sessionInfo.container_url);
          setSessionInitialized(true);
          setContainerReady(true);
          setInitializationMessage('');
          console.log('容器已就绪');
        }
      } catch (error: any) {
        // 如果会话已存在，检查容器状态
        if (error.message?.includes('已存在') || error.status === 400) {
          setInitializationMessage('检查容器状态...');
          try {
            const status = await apiClient.getSessionStatus();
            if (status.status === 'active') {
              // 等待容器就绪
              setInitializationMessage('等待容器就绪...');
              await waitForContainerReady(status.container_url || '');
              setSessionInitialized(true);
              setContainerReady(true);
              setInitializationMessage('');
              console.log('会话已存在，容器已就绪');
            } else {
              setSessionInitialized(true);
              setContainerReady(false);
              setInitializationMessage('');
            }
          } catch (statusError) {
            setSessionInitialized(true);
            setContainerReady(false);
            setInitializationMessage('');
          }
        } else {
          console.error('初始化会话失败:', error);
          setSessionInitialized(true);
          setContainerReady(false);
          setInitializationMessage('会话初始化失败，请刷新页面重试');
        }
      }
    };

    // 等待容器就绪的辅助函数
    const waitForContainerReady = async (containerUrl: string, maxRetries: number = 30): Promise<void> => {
      if (!containerUrl) {
        throw new Error('容器 URL 不存在');
      }

      const healthUrl = `${containerUrl}/health`;
      
      for (let attempt = 0; attempt < maxRetries; attempt++) {
        try {
          const response = await fetch(healthUrl, { 
            method: 'GET',
            signal: AbortSignal.timeout(2000) // 2秒超时
          });
          
          if (response.ok) {
            const result = await response.json();
            if (result.status === 'healthy') {
              return; // 容器已就绪
            }
          }
        } catch (error) {
          // 继续重试
          if (attempt < maxRetries - 1) {
            await new Promise(resolve => setTimeout(resolve, 1000)); // 等待1秒
            continue;
          } else {
            throw new Error('容器就绪检查超时');
          }
        }
        
        // 等待后重试
        if (attempt < maxRetries - 1) {
          await new Promise(resolve => setTimeout(resolve, 1000));
        }
      }
      
      throw new Error('容器就绪检查超时');
    };

    if (isAuthenticated && !authLoading) {
      initSession();
    }
  }, [isAuthenticated, authLoading, sessionInitialized]);

  // 处理文件选择（从文件管理器）
  const handleFileSelect = useCallback(async (path: string, content: string, encoding?: string) => {
    setCurrentFilePath(path);
    
    // 如果是 .ipynb 文件，使用 notebook 模式
    if (path.endsWith('.ipynb')) {
      setViewMode('notebook');
      try {
        // 确保内容是文本格式，不是 base64 编码
        let notebookContent = content;
        if (encoding === 'base64') {
          // 如果内容是 base64 编码，先解码
          try {
            notebookContent = atob(content);
          } catch (e) {
            console.error('Base64 解码失败:', e);
            // 如果解码失败，尝试直接使用原内容
          }
        }
        const notebookData = JSON.parse(notebookContent);
        if (notebookData.cells) {
          const notebookCells = notebookData.cells.map((cell: any, index: number) => {
            // 处理 cell.source：可能是字符串或字符串数组
            // 在 Jupyter Notebook 格式中，source 可以是：
            // 1. 字符串：直接使用（保留所有空格和换行）
            // 2. 字符串数组：每个元素是一行，数组元素本身不包含换行符
            //    标准格式：数组元素不包含换行符，需要用空字符串连接（因为每个元素本身就是一行）
            //    但为了兼容性，我们也检查元素是否包含换行符
            let cellContent = '';
            if (Array.isArray(cell.source)) {
              // 如果是数组，检查数组元素是否已经包含换行符
              // 如果元素已经包含换行符，直接用空字符串连接
              // 如果元素不包含换行符，也用空字符串连接（因为每个元素本身就是一行）
              // 关键：保留所有空格和换行，不做任何修改
              cellContent = cell.source.join('');
            } else if (typeof cell.source === 'string') {
              // 如果是字符串，直接使用（保留所有空格和换行）
              cellContent = cell.source;
            } else {
              cellContent = '';
            }
            
            return {
              id: cell.id || `cell-${Date.now()}-${index}`,
              type: cell.cell_type === 'markdown' ? 'markdown' : 'code',
              content: cellContent,
            };
          });
          setCells(notebookCells);
          setSaveStatus('saved');
          setLastSavedTime(new Date());
        } else {
          // 空 Notebook，创建默认单元格
          setCells([]);
          setSaveStatus('saved');
        }
      } catch (error) {
        console.error('解析 Notebook 文件失败:', error);
        // 如果解析失败，检查是否是空文件或无效 JSON
        if (!content || content.trim() === '') {
          // 空文件，创建空的 Notebook 结构
          setCells([]);
          setSaveStatus('saved');
        } else {
          // 如果不是有效的 JSON，作为普通文件处理
          setViewMode('file');
          setFileContent(content);
          setSaveStatus('unsaved');
        }
      }
    } else {
      // 普通文件，使用文件查看器模式
      setViewMode('file');
      setFileContent(content);
      setSaveStatus('unsaved');
    }
    // 如果打开了文件，隐藏欢迎引导
    if (path.endsWith('.ipynb')) {
      setShowWelcomeGuide(false);
    }
  }, []);

  // 递归查找所有 .ipynb 文件
  const findAllNotebookFiles = async (path: string = '', maxDepth: number = 3, currentDepth: number = 0): Promise<string[]> => {
    if (currentDepth >= maxDepth) return [];
    
    try {
      const result = await apiClient.listFiles(path);
      const notebookFiles: string[] = [];
      
      for (const file of result.files) {
        if (file.type === 'file' && file.name.endsWith('.ipynb')) {
          notebookFiles.push(file.path);
        } else if (file.type === 'directory' && !file.name.startsWith('.')) {
          // 递归查找子目录
          const subFiles = await findAllNotebookFiles(file.path, maxDepth, currentDepth + 1);
          notebookFiles.push(...subFiles);
        }
      }
      
      return notebookFiles;
    } catch (error) {
      console.error('查找文件失败:', error);
      return [];
    }
  };

  // 初始化文件：查找并打开第一个 .ipynb 文件
  const initializeFiles = useCallback(async () => {
    if (fileInitialized || !containerReady || !sessionInitialized) return;
    
    try {
      // 查找所有 .ipynb 文件
      const notebookFiles = await findAllNotebookFiles();
      
      if (notebookFiles.length > 0) {
        // 找到文件，打开第一个
        const firstNotebook = notebookFiles[0];
        try {
          const result = await apiClient.readFile(firstNotebook);
          await handleFileSelect(firstNotebook, result.content, result.encoding);
          setFileInitialized(true);
        } catch (error) {
          console.error('打开第一个 Notebook 失败:', error);
          setShowWelcomeGuide(true);
          setFileInitialized(true);
        }
      } else {
        // 没有找到文件，显示引导界面
        setShowWelcomeGuide(true);
        setFileInitialized(true);
      }
    } catch (error) {
      console.error('初始化文件失败:', error);
      setShowWelcomeGuide(true);
      setFileInitialized(true);
    }
  }, [fileInitialized, containerReady, sessionInitialized, handleFileSelect]);

  // 当容器就绪时，初始化文件
  useEffect(() => {
    if (containerReady && sessionInitialized && !fileInitialized) {
      initializeFiles();
    }
  }, [containerReady, sessionInitialized, fileInitialized, initializeFiles]);

  // 创建新的 Notebook 文件
  const handleCreateNewNotebook = async () => {
    const defaultName = `notebook_${new Date().getTime()}.ipynb`;
    const emptyNotebook = {
      cells: [],
      metadata: {
        kernelspec: {
          display_name: "Python 3",
          language: "python",
          name: "python3"
        },
        language_info: {
          name: "python",
          version: "3.8.0"
        }
      },
      nbformat: 4,
      nbformat_minor: 4
    };
    
    try {
      await apiClient.createFile(defaultName, JSON.stringify(emptyNotebook, null, 2), false);
      const result = await apiClient.readFile(defaultName);
      await handleFileSelect(defaultName, result.content, result.encoding);
      setShowWelcomeGuide(false);
    } catch (error) {
      console.error('创建 Notebook 失败:', error);
    }
  };

  // 早期返回必须在所有 hooks 之后
  if (authLoading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="text-gray-600">加载中...</div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return null; // 会重定向到登录页
  }

  return (
    <div className="h-screen bg-gradient-to-br from-gray-50 via-gray-50 to-gray-100 flex overflow-hidden">
      {/* 文件管理器侧边栏 */}
      {showFileExplorer && (
        <div className="w-64 flex-shrink-0 h-full overflow-hidden">
          <FileExplorer
            onFileSelect={handleFileSelect}
            currentFilePath={currentFilePath || undefined}
          />
        </div>
      )}
      
      {/* 主内容区域 */}
      <div className="flex-1 flex flex-col min-w-0 relative h-full overflow-hidden">
        {/* 顶部导航栏 */}
        <nav className="bg-white/95 backdrop-blur-md shadow-sm border-b border-gray-200/60 flex-shrink-0 z-10">
          <div className="max-w-full mx-auto px-4 sm:px-6">
            <div className="flex items-center justify-between h-16 gap-4">
              {/* 左侧：Logo 和主要操作 */}
              <div className="flex items-center gap-3 min-w-0 flex-1">
                {/* Logo */}
                <div className="w-9 h-9 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-lg flex items-center justify-center shadow-md flex-shrink-0">
                  <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </div>
                
                {/* 标题 */}
                <h1 className="text-lg font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent hidden sm:block flex-shrink-0">
                  AI Notebook
                </h1>

                {/* 分隔线 */}
                <div className="h-6 w-px bg-gray-300 mx-1 flex-shrink-0"></div>

                {/* 工具栏按钮 */}
                <div className="flex items-center gap-1.5 flex-shrink-0">
                  <button
                    onClick={() => setShowFileExplorer(!showFileExplorer)}
                    className={`p-2 rounded-lg transition-all duration-200 ${
                      showFileExplorer 
                        ? 'bg-blue-50 text-blue-600' 
                        : 'text-gray-500 hover:bg-gray-100 hover:text-gray-700'
                    }`}
                    title={showFileExplorer ? '隐藏文件管理器' : '显示文件管理器'}
                  >
                    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
                    </svg>
                  </button>
                  <button
                    onClick={() => setShowAIAssistant(!showAIAssistant)}
                    className={`p-2 rounded-lg transition-all duration-200 ${
                      showAIAssistant 
                        ? 'bg-purple-50 text-purple-600' 
                        : 'text-gray-500 hover:bg-gray-100 hover:text-gray-700'
                    }`}
                    title={showAIAssistant ? '隐藏 AI 助手' : '显示 AI 助手'}
                  >
                    <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
                    </svg>
                  </button>
                </div>

                {/* 文件路径 */}
                {currentFilePath && (
                  <>
                    <div className="h-6 w-px bg-gray-300 mx-1 flex-shrink-0"></div>
                    <div className="flex items-center gap-2 min-w-0 flex-1">
                      <svg className="w-4 h-4 text-gray-400 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                      </svg>
                      <span className="text-sm text-gray-600 truncate font-mono" title={currentFilePath}>
                        {currentFilePath}
                      </span>
                    </div>
                  </>
                )}
              </div>

              {/* 右侧：操作按钮和用户信息 */}
              <div className="flex items-center gap-2.5 flex-shrink-0">
                {/* 保存状态指示器 */}
                {currentFilePath && (
                  <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-gray-50 border border-gray-200">
                    {saveStatus === 'saving' ? (
                      <>
                        <svg className="w-4 h-4 text-gray-400 animate-spin" fill="none" viewBox="0 0 24 24">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                        </svg>
                        <span className="text-xs text-gray-500">保存中</span>
                      </>
                    ) : saveStatus === 'unsaved' ? (
                      <>
                        <div className="w-2 h-2 bg-orange-500 rounded-full"></div>
                        <span className="text-xs text-gray-600">未保存</span>
                      </>
                    ) : (
                      <>
                        <svg className="w-4 h-4 text-green-500" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                        </svg>
                        <span className="text-xs text-gray-600">已保存</span>
                      </>
                    )}
                  </div>
                )}

                {/* 保存按钮 */}
                {currentFilePath && (
                  <button
                    onClick={handleManualSave}
                    disabled={saveStatus === 'saving'}
                    className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all duration-200 flex items-center gap-2 ${
                      saveStatus === 'saving'
                        ? 'bg-gray-100 text-gray-400 cursor-not-allowed'
                        : saveStatus === 'unsaved'
                        ? 'bg-orange-500 text-white hover:bg-orange-600 shadow-sm hover:shadow'
                        : 'bg-green-500 text-white hover:bg-green-600 shadow-sm hover:shadow'
                    }`}
                    title={saveStatus === 'saving' ? '保存中...' : saveStatus === 'unsaved' ? '点击保存 (Ctrl+S)' : '已保存 (Ctrl+S)'}
                  >
                    {saveStatus === 'saving' ? (
                      <>
                        <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                          <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                        </svg>
                        <span className="hidden sm:inline">保存中</span>
                      </>
                    ) : saveStatus === 'unsaved' ? (
                      <>
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 7H5a2 2 0 00-2 2v9a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-3m-1 4l-3 3m0 0l-3-3m3 3V4" />
                        </svg>
                        <span className="hidden sm:inline">保存</span>
                        <span className="text-xs opacity-75 hidden md:inline">(Ctrl+S)</span>
                      </>
                    ) : (
                      <>
                        <svg className="w-4 h-4" fill="currentColor" viewBox="0 0 20 20">
                          <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
                        </svg>
                        <span className="hidden sm:inline">已保存</span>
                      </>
                    )}
                  </button>
                )}

                {/* 重置内核按钮 */}
                <button
                  onClick={handleResetKernel}
                  disabled={isResetting}
                  className={`px-3.5 py-2 rounded-lg text-sm font-medium transition-all duration-200 flex items-center gap-2 ${
                    isResetting
                      ? 'bg-gray-100 text-gray-400 cursor-not-allowed'
                      : 'text-red-600 hover:bg-red-50 border border-red-200 hover:border-red-300'
                  }`}
                  title={isResetting ? "正在重置内核..." : "重置内核（清除所有变量和状态）"}
                >
                  {isResetting ? (
                    <>
                      <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                      </svg>
                      <span className="hidden sm:inline">重置中</span>
                    </>
                  ) : (
                    <>
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                      </svg>
                      <span className="hidden sm:inline">重置</span>
                    </>
                  )}
                </button>

                {/* 分隔线 */}
                <div className="h-6 w-px bg-gray-300 mx-1"></div>

                {/* 用户信息 */}
                <div className="flex items-center gap-2.5">
                  <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 bg-gray-50 rounded-lg border border-gray-200">
                    <svg className="w-4 h-4 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                    </svg>
                    <span className="text-sm font-medium text-gray-700">{user?.username}</span>
                  </div>
                  <button
                    onClick={handleLogout}
                    className="px-3.5 py-2 text-sm font-medium text-gray-600 hover:text-gray-900 transition-all duration-200 border border-gray-300 rounded-lg hover:bg-gray-50 flex items-center gap-2"
                    title="登出"
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
                    </svg>
                    <span className="hidden sm:inline">登出</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </nav>

      {/* 主体区域 */}
      <div className="flex-1 flex overflow-hidden h-full">
        <main className="flex-1 overflow-hidden flex flex-col min-w-0 h-full">
          {viewMode === 'file' ? (
            // 文件查看器模式
            <div className="flex-1 h-full overflow-y-auto">
              {currentFilePath && (
                <FileViewer
                  filePath={currentFilePath}
                  content={fileContent}
                  onContentChange={handleFileContentChange}
                  editable={true}
                />
              )}
            </div>
          ) : (
            // Notebook 模式
            <div className="flex-1 overflow-y-auto h-full">
              <div className="max-w-5xl mx-auto px-6 py-8">
                <div className="space-y-4">
                  {showWelcomeGuide && !currentFilePath ? (
                    // 欢迎引导界面
                    <div className="text-center py-20">
                      <div className="mb-8">
                        <div className="w-24 h-24 bg-gradient-to-br from-blue-500 to-purple-600 rounded-3xl flex items-center justify-center shadow-2xl mx-auto mb-6 transform transition-transform hover:scale-105">
                          <svg className="w-12 h-12 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                          </svg>
                        </div>
                        <h2 className="text-3xl font-bold bg-gradient-to-r from-blue-600 to-indigo-600 bg-clip-text text-transparent mb-3">
                          欢迎使用 AI Notebook
                        </h2>
                        <p className="text-gray-600 mb-2">您的工作目录中还没有 Notebook 文件</p>
                        <p className="text-sm text-gray-500 mb-8">创建一个新的 Notebook 开始您的数据科学之旅</p>
                      </div>
                      <div className="flex gap-4 justify-center">
                        <button
                          onClick={handleCreateNewNotebook}
                          className="px-8 py-4 bg-gradient-to-r from-blue-600 to-indigo-600 text-white rounded-xl hover:from-blue-700 hover:to-indigo-700 transition-all duration-200 shadow-lg hover:shadow-xl font-semibold flex items-center gap-3 transform hover:scale-105"
                        >
                          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                          </svg>
                          <span>创建新 Notebook</span>
                        </button>
                      </div>
                      <div className="mt-8 pt-8 border-t border-gray-200">
                        <p className="text-sm text-gray-500 mb-4">或者，您也可以：</p>
                        <div className="flex gap-3 justify-center">
                          <button
                            onClick={() => setShowFileExplorer(true)}
                            className="px-4 py-2 text-sm text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors border border-gray-300"
                          >
                            在文件管理器中创建
                          </button>
                        </div>
                      </div>
                    </div>
                  ) : cells.length === 0 ? (
                    <div className="text-center py-20">
                      <div className="mb-6">
                        <div className="w-20 h-20 bg-gradient-to-br from-blue-500 to-purple-600 rounded-2xl flex items-center justify-center shadow-xl mx-auto mb-4">
                          <span className="text-white text-4xl">📓</span>
                        </div>
                        <p className="text-xl font-semibold text-gray-700 mb-2">还没有单元格</p>
                        <p className="text-sm text-gray-500 mb-6">创建你的第一个单元格开始使用</p>
                      </div>
                      <div className="flex gap-4 justify-center">
                        <button
                          onClick={() => handleAddCell('markdown')}
                          className="px-6 py-3 bg-white text-gray-700 rounded-xl hover:bg-gray-50 transition-all duration-150 border-2 border-gray-300 hover:border-purple-400 hover:shadow-lg font-medium flex items-center gap-2"
                        >
                          <span className="text-xl">📝</span>
                          <span>Markdown 单元格</span>
                        </button>
                        <button
                          onClick={() => handleAddCell('code')}
                          className="px-6 py-3 bg-gradient-to-r from-blue-600 to-blue-700 text-white rounded-xl hover:from-blue-700 hover:to-blue-800 transition-all duration-150 shadow-lg hover:shadow-xl font-medium flex items-center gap-2"
                        >
                          <span className="text-xl">💻</span>
                          <span>代码单元格</span>
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="flex justify-end mb-6">
                        <div className="relative">
                          <button
                            onClick={() => setShowDropdown(!showDropdown)}
                            className="px-6 py-3 bg-gradient-to-r from-blue-600 to-blue-700 text-white rounded-xl hover:from-blue-700 hover:to-blue-800 transition-all duration-150 font-semibold flex items-center gap-2 shadow-lg hover:shadow-xl"
                          >
                            <span className="text-lg">+</span>
                            <span>新建单元格</span>
                            <span className="text-xs opacity-75">▼</span>
                          </button>
                          {showDropdown && (
                            <>
                              <div 
                                className="fixed inset-0 z-10" 
                                onClick={() => setShowDropdown(false)}
                              />
                              <div className="absolute right-0 mt-2 w-56 bg-white rounded-xl shadow-xl border-2 border-gray-200 z-20 overflow-hidden">
                                <button
                                  onClick={() => {
                                    handleAddCell('markdown');
                                    setShowDropdown(false);
                                  }}
                                  className="w-full text-left px-4 py-3 text-sm text-gray-700 hover:bg-purple-50 transition-colors flex items-center gap-2 border-b border-gray-100"
                                >
                                  <span className="text-lg">📝</span>
                                  <span className="font-medium">Markdown 单元格</span>
                                </button>
                                <button
                                  onClick={() => {
                                    handleAddCell('code');
                                    setShowDropdown(false);
                                  }}
                                  className="w-full text-left px-4 py-3 text-sm text-gray-700 hover:bg-blue-50 transition-colors flex items-center gap-2"
                                >
                                  <span className="text-lg">💻</span>
                                  <span className="font-medium">代码单元格</span>
                                </button>
                              </div>
                            </>
                          )}
                        </div>
                      </div>
                      {cells.map((cell, index) => (
                        <NotebookCell
                          key={cell.id}
                          id={cell.id}
                          type={cell.type}
                          initialContent={cell.content}
                          onRun={handleRunCode}
                          onMessage={handleWebSocketMessage}
                          onDelete={cells.length > 1 ? handleDeleteCell : undefined}
                          onTypeChange={handleTypeChange}
                          onContentChange={handleContentChange}
                          aiSessionId={currentAISessionId || undefined}
                          onMoveUp={handleMoveCellUp}
                          onMoveDown={handleMoveCellDown}
                          canMoveUp={index > 0}
                          canMoveDown={index < cells.length - 1}
                        />
                      ))}
                    </>
                  )}
                </div>
              </div>
            </div>
          )}
        </main>

        {/* AI 助手侧边栏 */}
        {showAIAssistant && (
          <div className="w-[500px] flex-shrink-0 border-l border-gray-200 h-full overflow-hidden">
            <AIAssistant />
          </div>
        )}
      </div>
      </div>
    </div>
  );
}
