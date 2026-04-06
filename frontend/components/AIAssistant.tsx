'use client';

import { useState, useEffect, useRef, useCallback } from 'react';
import { apiClient } from '@/lib/api';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';

interface AISession {
  session_id: string;
  created_at: string;
  message_count: number;
  title: string;
}

interface AIMessage {
  role: 'user' | 'assistant';
  content: string;
  timestamp?: string;
}

interface AISessionDetail {
  session_id: string;
  created_at: string;
  messages: AIMessage[];
}

export default function AIAssistant() {
  const [sessions, setSessions] = useState<AISession[]>([]);
  const [currentSession, setCurrentSession] = useState<string | null>(null);
  const [messages, setMessages] = useState<AIMessage[]>([]);
  const [inputMessage, setInputMessage] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isLoadingSessions, setIsLoadingSessions] = useState(false);
  const [selectedCode, setSelectedCode] = useState<string>('');
  const [copiedCodeIndex, setCopiedCodeIndex] = useState<number | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const sessionsScrollRef = useRef<HTMLDivElement>(null);

  // 滚动到底部（只滚动消息容器，不影响整个页面）
  const scrollToBottom = useCallback(() => {
    if (messagesContainerRef.current) {
      // 使用容器的 scrollTo 来滚动，而不是 scrollIntoView
      // 这样可以确保只滚动消息容器，不会影响整个页面
      const container = messagesContainerRef.current;
      container.scrollTo({
        top: container.scrollHeight,
        behavior: 'smooth'
      });
    }
  }, []);

  useEffect(() => {
    // 使用 setTimeout 确保 DOM 更新完成后再滚动
    const timeoutId = setTimeout(() => {
      scrollToBottom();
    }, 100);
    return () => clearTimeout(timeoutId);
  }, [messages, scrollToBottom]);

  // 加载会话列表
  const loadSessions = useCallback(async () => {
    try {
      setIsLoadingSessions(true);
      const response = await apiClient.getAISessions();
      if (response.status === 'ok') {
        setSessions(response.data || []);
      }
    } catch (error) {
      console.error('加载会话列表失败:', error);
    } finally {
      setIsLoadingSessions(false);
    }
  }, []);

  // 加载会话详情
  const loadSessionDetail = useCallback(async (sessionId: string) => {
    try {
      const response = await apiClient.getAISessionDetail(sessionId);
      if (response.status === 'ok' && response.data) {
        const messages = (response.data.messages || []).map(msg => ({
          role: msg.role as 'user' | 'assistant',
          content: msg.content,
          timestamp: msg.timestamp
        }));
        setMessages(messages);
        setCurrentSession(sessionId);
      }
    } catch (error) {
      console.error('加载会话详情失败:', error);
    }
  }, []);

  // 初始化：加载会话列表
  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  // 创建新会话
  const handleCreateSession = async () => {
    try {
      setIsLoading(true);
      const response = await apiClient.createAISession();
      if (response.status === 'ok' && response.data) {
        await loadSessions();
        await loadSessionDetail(response.data.session_id);
        // 滚动到新会话
        setTimeout(() => {
          if (sessionsScrollRef.current) {
            sessionsScrollRef.current.scrollLeft = sessionsScrollRef.current.scrollWidth;
          }
        }, 100);
      }
    } catch (error) {
      console.error('创建会话失败:', error);
    } finally {
      setIsLoading(false);
    }
  };

  // 切换会话
  const handleSelectSession = async (sessionId: string) => {
    if (sessionId === currentSession) return;
    await loadSessionDetail(sessionId);
  };

  // 删除会话
  const handleDeleteSession = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm('确定要删除此会话吗？')) return;
    try {
      const response = await apiClient.deleteAISession(sessionId);
      if (response.status === 'ok') {
        if (sessionId === currentSession) {
          setCurrentSession(null);
          setMessages([]);
        }
        await loadSessions();
      }
    } catch (error) {
      console.error('删除会话失败:', error);
    }
  };

  // 清空会话
  const handleClearSession = async (sessionId: string) => {
    if (!confirm('确定要清空此会话的所有消息吗？')) return;
    try {
      const response = await apiClient.clearAISession(sessionId);
      if (response.status === 'ok') {
        setMessages([]);
        await loadSessions();
      }
    } catch (error) {
      console.error('清空会话失败:', error);
    }
  };

  // 发送消息
  const handleSendMessage = async () => {
    if (!inputMessage.trim() || !currentSession || isLoading) return;

    const userMessage = inputMessage.trim();
    setInputMessage('');
    setIsLoading(true);

    // 添加用户消息到界面
    const newUserMessage: AIMessage = {
      role: 'user',
      content: userMessage,
      timestamp: new Date().toISOString()
    };
    
    // 添加一个空的AI消息，用于流式更新
    const initialAiMessage: AIMessage = {
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString()
    };
    
    // 同时添加用户消息和空的AI消息
    setMessages(prev => {
      const newMessages = [...prev, newUserMessage, initialAiMessage];
      return newMessages;
    });
    
    // AI消息的索引是当前消息数组长度（添加用户消息后）+ 1（AI消息）
    const aiMessageIndex = messages.length + 1;

    try {
      // 使用流式传输调用 AI API
      await apiClient.sendAIMessageStream(
        currentSession,
        userMessage,
        selectedCode,
        (chunk: string) => {
          // 接收到每个chunk时，更新AI消息内容
          setMessages(prev => {
            const newMessages = [...prev];
            if (newMessages[aiMessageIndex]) {
              newMessages[aiMessageIndex] = {
                ...newMessages[aiMessageIndex],
                content: newMessages[aiMessageIndex].content + chunk
              };
            }
            return newMessages;
          });
        },
        (error: string) => {
          // 错误处理
          setMessages(prev => {
            const newMessages = [...prev];
            if (newMessages[aiMessageIndex]) {
              newMessages[aiMessageIndex] = {
                ...newMessages[aiMessageIndex],
                content: `错误: ${error}`
              };
            }
            return newMessages;
          });
          setIsLoading(false);
        },
        async () => {
          // 完成回调
          setIsLoading(false);
          // 重新加载会话列表以更新消息数量
          await loadSessions();
        }
      );
    } catch (error: any) {
      console.error('发送消息失败:', error);
      setMessages(prev => {
        const newMessages = [...prev];
        if (newMessages[aiMessageIndex]) {
          newMessages[aiMessageIndex] = {
            ...newMessages[aiMessageIndex],
            content: `错误: ${error.message || '网络请求失败'}`
          };
        }
        return newMessages;
      });
      setIsLoading(false);
    }
  };

  // 处理键盘事件
  const handleKeyPress = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  // 复制代码到剪贴板
  const handleCopyCode = async (code: string, index: number) => {
    try {
      await navigator.clipboard.writeText(code);
      setCopiedCodeIndex(index);
      setTimeout(() => setCopiedCodeIndex(null), 2000);
    } catch (err) {
      console.error('复制失败:', err);
    }
  };

  // 解析消息内容，提取代码块
  const parseMessageContent = (content: string) => {
    const codeBlockRegex = /```(\w+)?\n([\s\S]*?)```/g;
    const parts: Array<{ type: 'text' | 'code'; content: string; language?: string; index: number }> = [];
    let lastIndex = 0;
    let codeIndex = 0;
    let match;

    while ((match = codeBlockRegex.exec(content)) !== null) {
      // 添加代码块前的文本
      if (match.index > lastIndex) {
        parts.push({
          type: 'text',
          content: content.substring(lastIndex, match.index),
          index: -1
        });
      }

      // 添加代码块
      parts.push({
        type: 'code',
        content: match[2],
        language: match[1] || 'text',
        index: codeIndex++
      });

      lastIndex = match.index + match[0].length;
    }

    // 添加剩余的文本
    if (lastIndex < content.length) {
      parts.push({
        type: 'text',
        content: content.substring(lastIndex),
        index: -1
      });
    }

    // 如果没有代码块，返回整个内容作为文本
    if (parts.length === 0) {
      parts.push({
        type: 'text',
        content: content,
        index: -1
      });
    }

    return parts;
  };

  return (
    <div className="h-full flex flex-col bg-gradient-to-br from-white via-purple-50/30 to-blue-50/30 border-l border-gray-200/50">
      {/* 头部 */}
      <div className="px-4 py-3 border-b border-gray-200/50 bg-white/80 backdrop-blur-sm flex-shrink-0">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-bold bg-gradient-to-r from-purple-600 to-blue-600 bg-clip-text text-transparent flex items-center gap-2">
            <span className="text-2xl">🤖</span>
            <span>AI 助手</span>
          </h2>
          <button
            onClick={handleCreateSession}
            disabled={isLoading}
            className="px-4 py-1.5 text-sm font-semibold text-white bg-gradient-to-r from-purple-600 to-blue-600 rounded-lg hover:from-purple-700 hover:to-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-150 shadow-md hover:shadow-lg transform hover:scale-105"
          >
            {isLoading ? (
              <span className="flex items-center gap-2">
                <span className="animate-spin">⏳</span>
                <span>创建中...</span>
              </span>
            ) : (
              <span className="flex items-center gap-1.5">
                <span>+</span>
                <span>新会话</span>
              </span>
            )}
          </button>
        </div>

        {/* 会话列表 - 横向滚动 */}
        <div className="relative">
          <div
            ref={sessionsScrollRef}
            className="flex gap-2 overflow-x-auto pb-2 scrollbar-thin scrollbar-thumb-purple-300 scrollbar-track-transparent"
            style={{
              scrollbarWidth: 'thin',
              scrollbarColor: '#c084fc transparent'
            }}
          >
            {isLoadingSessions ? (
              <div className="flex items-center gap-2 px-3 py-2 text-sm text-gray-500">
                <span className="animate-spin">⏳</span>
                <span>加载中...</span>
              </div>
            ) : sessions.length === 0 ? (
              <div className="px-3 py-2 text-sm text-gray-500 italic">
                暂无会话，点击上方按钮创建
              </div>
            ) : (
              sessions.map((session) => (
                <div
                  key={session.session_id}
                  className={`group relative flex-shrink-0 px-4 py-2 rounded-lg cursor-pointer transition-all duration-200 ${
                    currentSession === session.session_id
                      ? 'bg-gradient-to-r from-purple-600 to-blue-600 text-white shadow-lg scale-105'
                      : 'bg-white/80 hover:bg-white border border-gray-200/50 hover:border-purple-300 hover:shadow-md'
                  }`}
                  onClick={() => handleSelectSession(session.session_id)}
                >
                      <div className="flex items-center gap-2 min-w-0">
                    <div className="flex-1 min-w-0">
                      <div
                        className={`text-sm font-medium truncate max-w-[200px] ${
                          currentSession === session.session_id ? 'text-white' : 'text-gray-800'
                        }`}
                        title={session.title}
                      >
                        {session.title}
                      </div>
                      <div className={`text-xs mt-0.5 ${
                        currentSession === session.session_id ? 'text-white/80' : 'text-gray-500'
                      }`}>
                        {session.message_count} 条消息
                      </div>
                    </div>
                    <button
                      onClick={(e) => handleDeleteSession(session.session_id, e)}
                      className={`ml-2 opacity-0 group-hover:opacity-100 transition-opacity text-lg font-bold leading-none ${
                        currentSession === session.session_id
                          ? 'text-white/80 hover:text-white'
                          : 'text-gray-400 hover:text-red-600'
                      }`}
                      title="删除会话"
                    >
                      ×
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      {/* 聊天区域 */}
      <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
        {!currentSession ? (
          <div className="flex-1 flex items-center justify-center bg-gradient-to-br from-gray-50 to-white">
            <div className="text-center px-6">
              <div className="text-6xl mb-4 animate-bounce">💬</div>
              <p className="text-lg font-semibold text-gray-700 mb-2">选择一个会话开始对话</p>
              <p className="text-sm text-gray-500 mb-6">或创建新会话开始新的对话</p>
              <button
                onClick={handleCreateSession}
                className="px-6 py-3 text-sm font-semibold text-white bg-gradient-to-r from-purple-600 to-blue-600 rounded-xl hover:from-purple-700 hover:to-blue-700 transition-all duration-150 shadow-lg hover:shadow-xl transform hover:scale-105"
              >
                创建新会话
              </button>
            </div>
          </div>
        ) : (
          <>
            {/* 消息列表 */}
            <div 
              ref={messagesContainerRef}
              className="flex-1 overflow-y-auto p-4 space-y-4 bg-gradient-to-b from-white to-gray-50/50"
            >
              {messages.length === 0 ? (
                <div className="flex items-center justify-center h-full text-gray-400">
                  <div className="text-center">
                    <div className="text-5xl mb-3 animate-pulse">👋</div>
                    <p className="text-lg font-medium text-gray-600">开始与 AI 助手对话吧！</p>
                    <p className="text-sm text-gray-500 mt-2">输入你的问题，AI 会帮助你解答</p>
                  </div>
                </div>
              ) : (
                messages.map((message, messageIndex) => {
                  const isUser = message.role === 'user';
                  const contentParts = parseMessageContent(message.content);
                  
                  return (
                    <div
                      key={messageIndex}
                      className={`flex ${isUser ? 'justify-end' : 'justify-start'} animate-fade-in`}
                    >
                      <div
                        className={`max-w-[85%] rounded-2xl shadow-md transition-all duration-200 ${
                          isUser
                            ? 'bg-gradient-to-r from-purple-600 to-blue-600 text-white'
                            : 'bg-white border-2 border-gray-200/50 text-gray-800 hover:border-purple-200'
                        }`}
                      >
                        <div className="px-4 py-3">
                          {contentParts.map((part, partIndex) => {
                            if (part.type === 'code') {
                              const uniqueCodeIndex = messageIndex * 1000 + part.index;
                              const isCopied = copiedCodeIndex === uniqueCodeIndex;
                              
                              return (
                                <div key={partIndex} className="my-2 first:mt-0 last:mb-0">
                                  <div className="relative group">
                                    {/* 代码块头部 */}
                                    <div className={`flex items-center justify-between px-3 py-1.5 rounded-t-lg ${
                                      isUser 
                                        ? 'bg-black/20 text-white/90' 
                                        : 'bg-gray-100 text-gray-600'
                                    }`}>
                                      <span className="text-xs font-medium">
                                        {part.language || 'text'}
                                      </span>
                                      <button
                                        onClick={() => handleCopyCode(part.content, uniqueCodeIndex)}
                                        className={`flex items-center gap-1.5 px-2 py-1 rounded text-xs font-medium transition-all ${
                                          isUser
                                            ? isCopied
                                              ? 'bg-green-500/80 text-white'
                                              : 'bg-white/20 hover:bg-white/30 text-white'
                                            : isCopied
                                              ? 'bg-green-500 text-white'
                                              : 'bg-gray-200 hover:bg-gray-300 text-gray-700'
                                        }`}
                                        title="复制代码"
                                      >
                                        {isCopied ? (
                                          <>
                                            <svg className="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 20 20">
                                              <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                                            </svg>
                                            <span>已复制</span>
                                          </>
                                        ) : (
                                          <>
                                            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z" />
                                            </svg>
                                            <span>复制</span>
                                          </>
                                        )}
                                      </button>
                                    </div>
                                    {/* 代码内容 */}
                                    <pre className={`overflow-x-auto rounded-b-lg p-3 text-xs leading-relaxed ${
                                      isUser
                                        ? 'bg-white/20 text-white'
                                        : 'bg-white text-gray-800 border border-gray-200'
                                    }`}>
                                      <code>{part.content}</code>
                                    </pre>
                                  </div>
                                </div>
                              );
                            } else {
                              // 文本内容使用 markdown 渲染
                              return (
                                <div key={partIndex} className={`my-2 first:mt-0 last:mb-0 ${
                                  partIndex > 0 ? 'mt-3' : ''
                                }`}>
                                  <div className={`prose prose-sm max-w-none ${
                                    isUser 
                                      ? 'prose-invert prose-headings:text-white prose-p:text-white/90 prose-strong:text-white prose-code:text-white/90 prose-code:bg-white/20' 
                                      : ''
                                  }`}>
                                    <ReactMarkdown
                                      remarkPlugins={[remarkGfm, remarkMath]}
                                      rehypePlugins={[rehypeKatex]}
                                      components={{
                                        code: ({ className, children, ...props }: any) => {
                                          const isInline = !className;
                                          if (isInline) {
                                            return (
                                              <code 
                                                className={`px-1.5 py-0.5 rounded text-xs font-mono ${
                                                  isUser
                                                    ? 'bg-white/20 text-white'
                                                    : 'bg-gray-100 text-gray-800'
                                                }`}
                                                {...props}
                                              >
                                                {children}
                                              </code>
                                            );
                                          }
                                          return <code className={className} {...props}>{children}</code>;
                                        },
                                        p: ({ children }) => (
                                          <p className={`mb-2 last:mb-0 ${isUser ? 'text-white/90' : 'text-gray-800'}`}>
                                            {children}
                                          </p>
                                        ),
                                      }}
                                    >
                                      {part.content}
                                    </ReactMarkdown>
                                  </div>
                                </div>
                              );
                            }
                          })}
                        </div>
                        {message.timestamp && (
                          <div className={`px-4 pb-2 text-xs ${
                            isUser ? 'text-white/70' : 'text-gray-400'
                          }`}>
                            {new Date(message.timestamp).toLocaleTimeString('zh-CN', {
                              hour: '2-digit',
                              minute: '2-digit'
                            })}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
              {isLoading && (
                <div className="flex justify-start animate-fade-in">
                  <div className="bg-white border-2 border-gray-200/50 rounded-2xl px-4 py-3 shadow-md">
                    <div className="flex items-center gap-2 text-gray-600">
                      <span className="animate-pulse text-lg">●</span>
                      <span className="text-sm">AI 正在思考...</span>
                    </div>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* 输入区域 */}
            <div className="border-t border-gray-200/50 bg-white/80 backdrop-blur-sm p-4 flex-shrink-0">
              {selectedCode && (
                <div className="mb-3 p-3 bg-gradient-to-r from-blue-50 to-purple-50 border border-blue-200/50 rounded-xl">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-semibold text-blue-700 flex items-center gap-1.5">
                      <span>📝</span>
                      <span>已选择代码上下文</span>
                    </span>
                    <button
                      onClick={() => setSelectedCode('')}
                      className="text-xs text-blue-600 hover:text-blue-700 font-medium px-2 py-1 hover:bg-blue-100 rounded transition-colors"
                    >
                      清除
                    </button>
                  </div>
                  <pre className="whitespace-pre-wrap text-xs bg-white/80 p-2 rounded-lg border border-blue-100 max-h-24 overflow-y-auto text-gray-700">
                    {selectedCode.substring(0, 200)}
                    {selectedCode.length > 200 ? '...' : ''}
                  </pre>
                </div>
              )}
              <div className="flex gap-2">
                <textarea
                  value={inputMessage}
                  onChange={(e) => setInputMessage(e.target.value)}
                  onKeyPress={handleKeyPress}
                  placeholder="输入消息... (Shift+Enter 换行, Enter 发送)"
                  className="flex-1 px-4 py-3 border-2 border-gray-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent resize-none transition-all text-sm"
                  rows={3}
                  disabled={isLoading}
                />
                <button
                  onClick={handleSendMessage}
                  disabled={!inputMessage.trim() || isLoading}
                  className="px-6 py-3 text-white bg-gradient-to-r from-purple-600 to-blue-600 rounded-xl hover:from-purple-700 hover:to-blue-700 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-150 shadow-lg hover:shadow-xl transform hover:scale-105 disabled:transform-none font-semibold flex items-center justify-center"
                  title={!inputMessage.trim() ? '请输入消息' : isLoading ? '发送中...' : '发送消息 (Enter)'}
                >
                  {isLoading ? (
                    <span className="animate-spin text-lg">⏳</span>
                  ) : (
                    <span className="text-sm">发送</span>
                  )}
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
