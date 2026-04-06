'use client';

import { useState, useEffect, useCallback } from 'react';
import { apiClient, FileItem } from '@/lib/api';

interface FileExplorerProps {
  onFileSelect?: (path: string, content: string, encoding?: string) => void;
  currentFilePath?: string;
}

export default function FileExplorer({ onFileSelect, currentFilePath }: FileExplorerProps) {
  const [files, setFiles] = useState<FileItem[]>([]);
  const [currentPath, setCurrentPath] = useState<string>('');
  const [expandedPaths, setExpandedPaths] = useState<Set<string>>(new Set(['']));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contextMenu, setContextMenu] = useState<{ x: number; y: number; path: string } | null>(null);
  const [showCreateDialog, setShowCreateDialog] = useState(false);
  const [newFileName, setNewFileName] = useState('');
  const [isDirectory, setIsDirectory] = useState(false);
  const [showRenameDialog, setShowRenameDialog] = useState(false);
  const [renamePath, setRenamePath] = useState<string>('');
  const [renameName, setRenameName] = useState('');

  // 加载文件列表
  const loadFiles = useCallback(async (path: string = '') => {
    setLoading(true);
    setError(null);
    
    // 内部重试函数
    const tryLoadFiles = async (retryCount: number = 0): Promise<void> => {
      try {
        const result = await apiClient.listFiles(path);
        // 过滤隐藏文件夹（以.开头的文件夹）
        const filteredFiles = result.files.filter(file => {
          if (file.type === 'directory' && file.name.startsWith('.')) {
            return false;
          }
          return true;
        });
        setFiles(filteredFiles);
        setCurrentPath(result.current_path);
      } catch (err: any) {
        // 如果错误是会话不存在，等待一段时间后重试（给会话初始化一些时间）
        if ((err.status === 404 || err.message?.includes('会话不存在')) && retryCount < 2) {
          // 等待 1 秒后重试，最多重试 2 次
          await new Promise(resolve => setTimeout(resolve, 1000));
          try {
            // 先检查会话状态，如果不存在再创建
            try {
              await apiClient.getSessionStatus();
            } catch (statusErr: any) {
              // 会话不存在，创建会话
              await apiClient.createSession();
              // 等待会话就绪
              await new Promise(resolve => setTimeout(resolve, 500));
            }
            // 递归重试
            return tryLoadFiles(retryCount + 1);
          } catch (retryErr: any) {
            // 如果重试仍然失败，再次重试一次
            if (retryCount < 1) {
              await new Promise(resolve => setTimeout(resolve, 1000));
              return tryLoadFiles(retryCount + 1);
            }
            setError(retryErr.message || '加载文件列表失败，请确保会话已创建');
            console.error('加载文件列表失败:', retryErr);
          }
        } else {
          setError(err.message || '加载文件列表失败');
          console.error('加载文件列表失败:', err);
        }
      }
    };
    
    try {
      await tryLoadFiles();
    } finally {
      setLoading(false);
    }
  }, []);

  // 初始加载
  useEffect(() => {
    loadFiles();
  }, [loadFiles]);

  // 切换目录展开/折叠
  const toggleDirectory = (path: string) => {
    const newExpanded = new Set(expandedPaths);
    if (newExpanded.has(path)) {
      newExpanded.delete(path);
    } else {
      newExpanded.add(path);
    }
    setExpandedPaths(newExpanded);
  };

  // 处理文件点击
  const handleFileClick = async (file: FileItem) => {
    if (file.type === 'directory') {
      toggleDirectory(file.path);
      loadFiles(file.path);
    } else {
      // 读取文件内容
      try {
        const result = await apiClient.readFile(file.path);
        if (onFileSelect) {
          // 传递 encoding 信息，以便前端正确处理
          onFileSelect(file.path, result.content, result.encoding);
        }
      } catch (err: any) {
        setError(err.message || '读取文件失败');
        console.error('读取文件失败:', err);
      }
    }
  };

  // 处理右键菜单
  const handleContextMenu = (e: React.MouseEvent, path: string) => {
    e.preventDefault();
    setContextMenu({ x: e.clientX, y: e.clientY, path });
  };

  // 关闭右键菜单
  const closeContextMenu = () => {
    setContextMenu(null);
  };

  // 删除文件
  const handleDelete = async (path: string) => {
    if (!confirm('确定要删除此文件/目录吗？')) {
      return;
    }
    try {
      await apiClient.deleteFile(path);
      closeContextMenu();
      loadFiles(currentPath);
    } catch (err: any) {
      setError(err.message || '删除失败');
      console.error('删除失败:', err);
    }
  };

  // 下载文件
  const handleDownload = async (path: string) => {
    try {
      const blob = await apiClient.downloadFile(path);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = path.split('/').pop() || 'file';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
      closeContextMenu();
    } catch (err: any) {
      setError(err.message || '下载失败');
      console.error('下载失败:', err);
    }
  };

  // 重命名文件/目录
  const handleRename = (path: string) => {
    const file = files.find(f => f.path === path);
    if (file) {
      setRenamePath(path);
      setRenameName(file.name);
      setShowRenameDialog(true);
      closeContextMenu();
    }
  };

  // 确认重命名
  const handleConfirmRename = async () => {
    if (!renameName.trim()) {
      setError('名称不能为空');
      return;
    }
    try {
      // 构建新路径
      const pathParts = renamePath.split('/');
      pathParts[pathParts.length - 1] = renameName.trim();
      const newPath = pathParts.join('/');
      
      await apiClient.renameFile(renamePath, newPath);
      setShowRenameDialog(false);
      setRenamePath('');
      setRenameName('');
      loadFiles(currentPath);
      
      // 如果重命名的是当前打开的文件，更新路径
      if (onFileSelect && currentFilePath === renamePath) {
        try {
          const result = await apiClient.readFile(newPath);
          onFileSelect(newPath, result.content, result.encoding);
        } catch (readErr: any) {
          console.error('重新打开文件失败:', readErr);
        }
      }
    } catch (err: any) {
      setError(err.message || '重命名失败');
      console.error('重命名失败:', err);
    }
  };

  // 创建文件/目录
  const handleCreate = async () => {
    if (!newFileName.trim()) {
      return;
    }
    try {
      const fullPath = currentPath ? `${currentPath}/${newFileName}` : newFileName;
      
      // 如果是新建 .ipynb 文件，创建空的 Notebook 结构
      let fileContent = '';
      if (!isDirectory && newFileName.endsWith('.ipynb')) {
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
        fileContent = JSON.stringify(emptyNotebook, null, 2);
      }
      
      await apiClient.createFile(fullPath, fileContent, isDirectory);
      setShowCreateDialog(false);
      setNewFileName('');
      setIsDirectory(false);
      loadFiles(currentPath);
      
      // 如果是新建 .ipynb 文件，自动打开它
      if (!isDirectory && newFileName.endsWith('.ipynb')) {
        try {
          const result = await apiClient.readFile(fullPath);
          if (onFileSelect) {
            onFileSelect(fullPath, result.content, result.encoding);
          }
        } catch (readErr: any) {
          console.error('打开新创建的 Notebook 失败:', readErr);
        }
      }
    } catch (err: any) {
      setError(err.message || '创建失败');
      console.error('创建失败:', err);
    }
  };

  // 上传文件
  const handleUpload = () => {
    const input = document.createElement('input');
    input.type = 'file';
    input.onchange = async (e) => {
      const file = (e.target as HTMLInputElement).files?.[0];
      if (!file) return;
      try {
        const fullPath = currentPath ? `${currentPath}/${file.name}` : file.name;
        await apiClient.uploadFile(fullPath, file);
        loadFiles(currentPath);
      } catch (err: any) {
        setError(err.message || '上传失败');
        console.error('上传失败:', err);
      }
    };
    input.click();
  };

  // 渲染文件树
  const renderFileTree = (items: FileItem[], level: number = 0) => {
    return items.map((file) => {
      const isSelected = currentFilePath === file.path;
      const isExpanded = expandedPaths.has(file.path);
      
      return (
        <div key={file.path}>
          <div
            className={`group flex items-center gap-2 px-3 py-2 mx-1 my-0.5 cursor-pointer rounded-lg transition-all duration-200 ${
              isSelected 
                ? 'bg-gradient-to-r from-blue-500 to-purple-600 text-white shadow-md' 
                : 'hover:bg-white/70 hover:shadow-sm text-gray-700'
            }`}
            style={{ paddingLeft: `${level * 16 + 12}px` }}
            onClick={() => handleFileClick(file)}
            onContextMenu={(e) => handleContextMenu(e, file.path)}
          >
            {file.type === 'directory' ? (
              <span className={`flex-shrink-0 ${isSelected ? 'text-white' : 'text-yellow-500'}`}>
                {isExpanded ? (
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                    <path d="M2 6a2 2 0 012-2h5l2 2h5a2 2 0 012 2v6a2 2 0 01-2 2H4a2 2 0 01-2-2V6z" />
                  </svg>
                ) : (
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                    <path d="M2 6a2 2 0 012-2h5l2 2h5a2 2 0 012 2v6a2 2 0 01-2 2H4a2 2 0 01-2-2V6z" />
                  </svg>
                )}
              </span>
            ) : (
              <span className={`flex-shrink-0 ${isSelected ? 'text-white' : file.name.endsWith('.ipynb') ? 'text-purple-500' : 'text-gray-400'}`}>
                {file.name.endsWith('.ipynb') ? (
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                    <path d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" />
                  </svg>
                ) : (
                  <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                    <path fillRule="evenodd" d="M4 4a2 2 0 012-2h4.586A2 2 0 0112 2.586L15.414 6A2 2 0 0116 7.414V16a2 2 0 01-2 2H6a2 2 0 01-2-2V4z" clipRule="evenodd" />
                  </svg>
                )}
              </span>
            )}
            <span className={`flex-1 truncate font-medium ${isSelected ? 'text-white' : 'text-gray-800'}`}>
              {file.name}
            </span>
            {file.size !== undefined && (
              <span className={`text-xs ${isSelected ? 'text-white/80' : 'text-gray-500'} group-hover:text-gray-700`}>
                {(file.size / 1024).toFixed(1)} KB
              </span>
            )}
          </div>
        </div>
      );
    });
  };

  return (
    <div className="h-full flex flex-col bg-gradient-to-br from-white via-gray-50 to-gray-100 border-r border-gray-200/50 shadow-lg">
      {/* 工具栏 */}
      <div className="flex items-center justify-between p-3 border-b border-gray-200/50 bg-white/60 backdrop-blur-sm">
        <h2 className="font-bold text-sm bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent">
          文件管理器
        </h2>
        <div className="flex gap-1.5">
          <button
            onClick={() => setShowCreateDialog(true)}
            className="p-1.5 hover:bg-blue-50 rounded-lg text-gray-600 hover:text-blue-600 transition-all duration-200 hover:scale-110"
            title="新建文件/目录"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
          </button>
          <button
            onClick={handleUpload}
            className="p-1.5 hover:bg-green-50 rounded-lg text-gray-600 hover:text-green-600 transition-all duration-200 hover:scale-110"
            title="上传文件"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
            </svg>
          </button>
          <button
            onClick={() => loadFiles(currentPath)}
            className="p-1.5 hover:bg-purple-50 rounded-lg text-gray-600 hover:text-purple-600 transition-all duration-200 hover:scale-110"
            title="刷新"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
          </button>
        </div>
      </div>

      {/* 路径导航 */}
      {currentPath && (
        <div className="px-3 py-2 bg-white/40 backdrop-blur-sm border-b border-gray-200/50 text-xs">
          <div className="flex items-center gap-2">
            <button
              onClick={() => {
                const parentPath = currentPath.split('/').slice(0, -1).join('/');
                loadFiles(parentPath);
              }}
              className="px-2 py-1 hover:bg-blue-50 rounded-md text-gray-600 hover:text-blue-600 transition-colors font-medium"
            >
              ← 返回
            </button>
            <span className="text-gray-400">/</span>
            <span className="truncate text-gray-700 font-medium">{currentPath}</span>
          </div>
        </div>
      )}

      {/* 文件列表 */}
      <div className="flex-1 overflow-y-auto p-2 file-explorer-scrollbar">
        {loading ? (
          <div className="flex flex-col items-center justify-center h-full">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600 mb-2"></div>
            <div className="text-gray-500 text-sm">加载中...</div>
          </div>
        ) : error ? (
          <div className="p-4 text-center">
            <div className="inline-flex items-center gap-2 px-3 py-2 bg-red-50 border border-red-200 rounded-lg text-red-600 text-sm">
              <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
              </svg>
              {error}
            </div>
          </div>
        ) : files.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-gray-400">
            <svg className="w-12 h-12 mb-2 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
            </svg>
            <div className="text-sm">空目录</div>
          </div>
        ) : (
          <div className="py-1">{renderFileTree(files)}</div>
        )}
      </div>

      {/* 右键菜单 */}
      {contextMenu && (
        <>
          <div
            className="fixed inset-0 z-10"
            onClick={closeContextMenu}
          />
          <div
            className="fixed z-20 bg-white/95 backdrop-blur-md border border-gray-200/50 rounded-xl shadow-xl py-2 min-w-[140px] overflow-hidden"
            style={{ left: contextMenu.x, top: contextMenu.y }}
          >
            <button
              className="w-full px-4 py-2.5 text-left text-sm hover:bg-blue-50 text-gray-700 hover:text-blue-600 transition-colors flex items-center gap-2"
              onClick={() => {
                const file = files.find(f => f.path === contextMenu.path);
                if (file && file.type === 'file') {
                  handleDownload(contextMenu.path);
                }
              }}
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
              </svg>
              下载
            </button>
            <button
              className="w-full px-4 py-2.5 text-left text-sm hover:bg-blue-50 text-blue-600 hover:text-blue-700 transition-colors flex items-center gap-2"
              onClick={() => handleRename(contextMenu.path)}
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
              </svg>
              重命名
            </button>
            <div className="h-px bg-gray-200 my-1"></div>
            <button
              className="w-full px-4 py-2.5 text-left text-sm hover:bg-red-50 text-red-600 hover:text-red-700 transition-colors flex items-center gap-2"
              onClick={() => handleDelete(contextMenu.path)}
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
              </svg>
              删除
            </button>
          </div>
        </>
      )}

      {/* 重命名对话框 */}
      {showRenameDialog && (
        <>
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-sm z-30 transition-opacity"
            onClick={() => {
              setShowRenameDialog(false);
              setRenamePath('');
              setRenameName('');
            }}
          />
          <div className="fixed inset-0 flex items-center justify-center z-40 p-4">
            <div
              className="bg-white rounded-2xl shadow-2xl p-6 w-full max-w-md border border-gray-200/50 backdrop-blur-md"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-3 mb-6">
                <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-purple-600 rounded-xl flex items-center justify-center">
                  <svg className="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                  </svg>
                </div>
                <h3 className="text-xl font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent">
                  重命名
                </h3>
              </div>
              <div className="mb-5">
                <label className="block text-sm font-semibold text-gray-700 mb-2">
                  新名称
                </label>
                <input
                  type="text"
                  value={renameName}
                  onChange={(e) => setRenameName(e.target.value)}
                  className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
                  placeholder="输入新名称"
                  autoFocus
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      handleConfirmRename();
                    } else if (e.key === 'Escape') {
                      setShowRenameDialog(false);
                      setRenamePath('');
                      setRenameName('');
                    }
                  }}
                />
              </div>
              {error && (
                <div className="mb-4 p-3 bg-red-50 border border-red-200 rounded-lg text-red-600 text-sm">
                  {error}
                </div>
              )}
              <div className="flex justify-end gap-3">
                <button
                  onClick={() => {
                    setShowRenameDialog(false);
                    setRenamePath('');
                    setRenameName('');
                    setError(null);
                  }}
                  className="px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
                >
                  取消
                </button>
                <button
                  onClick={handleConfirmRename}
                  className="px-4 py-2 text-sm font-medium text-white bg-gradient-to-r from-blue-500 to-purple-600 rounded-lg hover:from-blue-600 hover:to-purple-700 transition-all shadow-md hover:shadow-lg"
                >
                  确认
                </button>
              </div>
            </div>
          </div>
        </>
      )}

      {/* 创建对话框 */}
      {showCreateDialog && (
        <>
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-sm z-30 transition-opacity"
            onClick={() => setShowCreateDialog(false)}
          />
          <div className="fixed inset-0 flex items-center justify-center z-40 p-4">
            <div
              className="bg-white rounded-2xl shadow-2xl p-6 w-full max-w-md border border-gray-200/50 backdrop-blur-md"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-3 mb-6">
                <div className="w-10 h-10 bg-gradient-to-br from-blue-500 to-purple-600 rounded-xl flex items-center justify-center">
                  <svg className="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                  </svg>
                </div>
                <h3 className="text-xl font-bold bg-gradient-to-r from-gray-800 to-gray-600 bg-clip-text text-transparent">
                  新建文件/目录
                </h3>
              </div>
              <div className="mb-5">
                <label className="block text-sm font-semibold text-gray-700 mb-2">
                  名称
                </label>
                <input
                  type="text"
                  value={newFileName}
                  onChange={(e) => setNewFileName(e.target.value)}
                  className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all"
                  placeholder="文件名或目录名"
                  autoFocus
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      handleCreate();
                    } else if (e.key === 'Escape') {
                      setShowCreateDialog(false);
                    }
                  }}
                />
              </div>
              <div className="mb-6">
                <label className="flex items-center gap-3 cursor-pointer group">
                  <div className="relative">
                    <input
                      type="checkbox"
                      checked={isDirectory}
                      onChange={(e) => setIsDirectory(e.target.checked)}
                      className="sr-only"
                    />
                    <div className={`w-10 h-6 rounded-full transition-colors ${isDirectory ? 'bg-blue-500' : 'bg-gray-300'}`}>
                      <div className={`w-5 h-5 bg-white rounded-full shadow-md transform transition-transform ${isDirectory ? 'translate-x-4' : 'translate-x-0.5'} mt-0.5`}></div>
                    </div>
                  </div>
                  <span className="text-sm font-medium text-gray-700 group-hover:text-gray-900">创建为目录</span>
                </label>
              </div>
              <div className="flex justify-end gap-3">
                <button
                  onClick={() => {
                    setShowCreateDialog(false);
                    setNewFileName('');
                    setIsDirectory(false);
                  }}
                  className="px-5 py-2.5 text-gray-700 hover:bg-gray-100 rounded-xl font-medium transition-colors"
                >
                  取消
                </button>
                <button
                  onClick={handleCreate}
                  className="px-5 py-2.5 bg-gradient-to-r from-blue-500 to-purple-600 text-white rounded-xl font-medium hover:from-blue-600 hover:to-purple-700 transition-all shadow-md hover:shadow-lg transform hover:scale-105"
                >
                  创建
                </button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

