'use client';

import { useMemo } from 'react';
import Editor from '@monaco-editor/react';

interface FileViewerProps {
  filePath: string;
  content: string;
  onContentChange?: (content: string) => void;
  editable?: boolean;
}

export default function FileViewer({ 
  filePath, 
  content, 
  onContentChange,
  editable = false 
}: FileViewerProps) {
  // 根据文件扩展名确定文件类型和语言
  const fileInfo = useMemo(() => {
    const ext = filePath.split('.').pop()?.toLowerCase() || '';
    const name = filePath.split('/').pop() || '';
    
    // 图片文件
    if (['png', 'jpg', 'jpeg', 'gif', 'svg', 'webp', 'bmp'].includes(ext)) {
      return { type: 'image', mimeType: `image/${ext === 'jpg' ? 'jpeg' : ext}` };
    }
    
    // 代码文件 - 确定语言
    const codeLanguages: Record<string, string> = {
      'py': 'python',
      'js': 'javascript',
      'jsx': 'javascript',
      'ts': 'typescript',
      'tsx': 'typescript',
      'json': 'json',
      'html': 'html',
      'css': 'css',
      'scss': 'scss',
      'sass': 'sass',
      'less': 'less',
      'xml': 'xml',
      'yaml': 'yaml',
      'yml': 'yaml',
      'toml': 'toml',
      'ini': 'ini',
      'sh': 'shell',
      'bash': 'shell',
      'zsh': 'shell',
      'ps1': 'powershell',
      'sql': 'sql',
      'go': 'go',
      'rs': 'rust',
      'cpp': 'cpp',
      'c': 'c',
      'h': 'c',
      'java': 'java',
      'kt': 'kotlin',
      'swift': 'swift',
      'php': 'php',
      'rb': 'ruby',
      'r': 'r',
      'm': 'matlab',
      'matlab': 'matlab',
      'lua': 'lua',
      'pl': 'perl',
      'vim': 'vim',
      'dockerfile': 'dockerfile',
      'makefile': 'makefile',
    };
    
    if (codeLanguages[ext]) {
      return { type: 'code', language: codeLanguages[ext] };
    }
    
    // Markdown 文件
    if (ext === 'md' || ext === 'markdown') {
      return { type: 'markdown' };
    }
    
    // 文本文件
    if (['txt', 'log', 'text'].includes(ext)) {
      return { type: 'text' };
    }
    
    // 默认作为文本处理
    return { type: 'text' };
  }, [filePath]);
  
  // 渲染图片
  if (fileInfo.type === 'image') {
    // 如果是 base64 数据，直接使用
    // 否则假设是 URL 或路径
    const imageSrc = content.startsWith('data:') || content.startsWith('http') 
      ? content 
      : `data:${fileInfo.mimeType};base64,${content}`;
    
    return (
      <div className="w-full h-full flex items-center justify-center bg-gray-50 p-8">
        <div className="max-w-full max-h-full">
          <img 
            src={imageSrc} 
            alt={filePath}
            className="max-w-full max-h-[80vh] object-contain rounded-lg shadow-lg"
            onError={(e) => {
              // 如果图片加载失败，显示错误信息
              const target = e.target as HTMLImageElement;
              target.style.display = 'none';
              const parent = target.parentElement;
              if (parent) {
                parent.innerHTML = `
                  <div class="p-4 bg-red-50 border-2 border-red-200 rounded-lg text-red-800">
                    <p class="font-semibold">无法显示图片</p>
                    <p class="text-sm mt-1">文件路径: ${filePath}</p>
                    <p class="text-sm">内容长度: ${content.length} 字符</p>
                  </div>
                `;
              }
            }}
          />
        </div>
      </div>
    );
  }
  
  // 渲染 Markdown
  if (fileInfo.type === 'markdown') {
    // 使用简单的文本显示，如果需要可以集成 react-markdown
    return (
      <div className="w-full h-full p-6 bg-white overflow-auto">
        <div className="prose max-w-none">
          <pre className="whitespace-pre-wrap font-sans text-gray-900 leading-relaxed">
            {content}
          </pre>
        </div>
      </div>
    );
  }
  
  // 渲染 JSON（格式化显示）
  if (fileInfo.type === 'code' && fileInfo.language === 'json') {
    try {
      const parsed = JSON.parse(content);
      const formatted = JSON.stringify(parsed, null, 2);
      return (
        <div className="w-full h-full">
          <Editor
            height="100%"
            language="json"
            value={formatted}
            onChange={editable ? (value) => onContentChange?.(value || '') : undefined}
            options={{
              readOnly: !editable,
              minimap: { enabled: false },
              fontSize: 14,
              lineNumbers: 'on',
              scrollBeyondLastLine: false,
              automaticLayout: true,
              wordWrap: 'on',
              formatOnPaste: true,
              formatOnType: true,
            }}
            theme="vs"
          />
        </div>
      );
    } catch {
      // JSON 解析失败，作为普通代码显示
    }
  }
  
  // 渲染代码文件（使用 Monaco Editor）
  if (fileInfo.type === 'code') {
    return (
      <div className="w-full h-full">
        <Editor
          height="100%"
          language={fileInfo.language || 'plaintext'}
          value={content}
          onChange={editable ? (value) => onContentChange?.(value || '') : undefined}
          options={{
            readOnly: !editable,
            minimap: { enabled: false },
            fontSize: 14,
            lineNumbers: 'on',
            scrollBeyondLastLine: false,
            automaticLayout: true,
            wordWrap: 'on',
            formatOnPaste: true,
            formatOnType: true,
          }}
          theme="vs"
        />
      </div>
    );
  }
  
  // 渲染普通文本
  return (
    <div className="w-full h-full">
      <Editor
        height="100%"
        language="plaintext"
        value={content}
        onChange={editable ? (value) => onContentChange?.(value || '') : undefined}
        options={{
          readOnly: !editable,
          minimap: { enabled: false },
          fontSize: 14,
          lineNumbers: 'on',
          scrollBeyondLastLine: false,
          automaticLayout: true,
          wordWrap: 'on',
        }}
        theme="vs"
      />
    </div>
  );
}

