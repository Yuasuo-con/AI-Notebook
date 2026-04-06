// Jupyter Kernel 响应格式类型定义

export type OutputType = 'stream' | 'execute_result' | 'error' | 'display_data';

export interface JupyterOutput {
  type: OutputType;
  text?: string | string[];
  data?: {
    'text/plain'?: string | string[];
    'text/html'?: string;
    'image/png'?: string;
    'image/jpeg'?: string;
    [key: string]: any;
  };
  name?: string; // stream 类型使用，如 'stdout', 'stderr'
  traceback?: string[]; // error 类型使用
  ename?: string; // error 类型使用
  evalue?: string; // error 类型使用
}

export interface JupyterResponse {
  outputs: JupyterOutput[];
  execution_count?: number;
}

// WebSocket 消息类型
export interface WebSocketMessage {
  type: 'output' | 'status' | 'error';
  cellId?: string;
  data?: JupyterResponse | JupyterOutput | any;
}

