"""
AI 客户端模块
封装 LLM 调用逻辑
支持 混元 OpenAI 兼容模型
"""

import logging
from typing import Optional, AsyncIterator
from openai import AsyncOpenAI
from config.settings import (
    HUNYUAN_API_KEY,
    HUNYUAN_OPENAI_BASE,
    HUNYUAN_CHAT_MODEL
)

logger = logging.getLogger(__name__)

# 系统提示词
SYSTEM_PROMPT = """你是Notebook中的AI助手，帮助用户解释、优化、注释代码，或提供编程指导。你的回答应清晰、简洁、专业。"""


class AIClient:
    """AI 客户端（OpenAI 兼容：腾讯混元）"""
    
    def __init__(self):
        """初始化 AI 客户端"""
        if not HUNYUAN_API_KEY:
            logger.warning("HUNYUAN_API_KEY 未设置，AI 功能将不可用")
            self.client = None
        else:
            # 使用混元 OpenAI 兼容端点
            self.client = AsyncOpenAI(
                api_key=HUNYUAN_API_KEY,
                base_url=HUNYUAN_OPENAI_BASE
            )
            logger.info(f"Hunyuan(OpenAI) 客户端初始化成功，base: {HUNYUAN_OPENAI_BASE}")
    
    def _normalize_messages(self, messages: list[dict]) -> list[dict]:
        """
        规范化消息以满足混元要求：以 user 开始，user/tool 与 assistant 交替；
        移除 system（折叠到首个 user），合并连续同角色；确保以 user/tool 结束。
        """
        raw = messages or []
        # 去掉 system，并保存内置 system 提示
        system_text = SYSTEM_PROMPT.strip()
        filtered = [m for m in raw if m.get("role") != "system"]
        # 确保第一条为 user/tool
        if not filtered or filtered[0].get("role") not in ("user", "tool"):
            filtered = [{"role": "user", "content": ""}] + filtered
        # 折叠 system 到首条 user/tool
        if system_text:
            first = filtered[0]
            first["content"] = (system_text + "\n\n" + str(first.get("content") or "")).strip()
            filtered[0] = first
        # 合并连续同角色
        merged: list[dict] = []
        for m in filtered:
            role = m.get("role") or "user"
            content = str(m.get("content") or "")
            if not merged:
                merged.append({"role": role, "content": content})
                continue
            if merged[-1]["role"] == role:
                merged[-1]["content"] = (merged[-1]["content"] + "\n\n" + content).strip()
            else:
                merged.append({"role": role, "content": content})
        # 结尾若是 assistant，移除，保证“以 user(tool) 提问结束”
        if merged and merged[-1]["role"] == "assistant":
            merged = merged[:-1]
        # 再次保障第一条为 user/tool
        if not merged or merged[0]["role"] not in ("user", "tool"):
            merged = [{"role": "user", "content": ""}] + merged
        return merged
    
    async def call_ai(
        self, 
        messages: list[dict], 
        model: str = None
    ) -> str:
        """
        调用 AI 模型（混元 OpenAI 兼容）
        
        Args:
            messages: 消息列表，格式为 [{"role": "user", "content": "..."}, ...]
            model: 模型名称，默认为 moonshot-v1-8k (Kimi K2)
        
        Returns:
            AI 回复的文本内容
        
        Raises:
            ValueError: 如果 API key 未设置
            Exception: 如果 API 调用失败
        """
        if not self.client:
            raise ValueError("HUNYUAN_API_KEY 未设置，无法调用 AI 服务")
        
        try:
            use_model = model or HUNYUAN_CHAT_MODEL
            norm_messages = self._normalize_messages(messages)
            logger.info(f"调用混元(OpenAI) 模型: {use_model}, 消息数量: {len(norm_messages)}")
            
            # 打印发送给混元API的完整消息内容（用于调试RAG）
            logger.info("=" * 80)
            logger.info("发送给混元API的消息内容:")
            for i, msg in enumerate(norm_messages):
                logger.info(f"消息 {i+1} [{msg.get('role', 'unknown')}]:")
                content = msg.get('content', '')
                # 如果内容太长，只打印前1000字符和最后200字符
                if len(content) > 1200:
                    logger.info(f"  (前1000字符)\n{content[:1000]}")
                    logger.info(f"  ... (省略 {len(content) - 1200} 字符) ...")
                    logger.info(f"  (后200字符)\n{content[-200:]}")
                else:
                    logger.info(f"  {content}")
            logger.info("=" * 80)
            
            # 调用 Kimi API（兼容 OpenAI 格式）
            response = await self.client.chat.completions.create(
                model=use_model,
                messages=norm_messages,
                temperature=0.7,
                max_tokens=8000
            )
            
            # 提取回复内容
            answer = response.choices[0].message.content
            logger.info(f"混元(OpenAI) 回复长度: {len(answer)} 字符")
            
            return answer
            
        except Exception as e:
            logger.error(f"混元(OpenAI) 调用失败: {e}")
            raise Exception(f"AI 调用失败: {str(e)}")
    
    async def call_ai_stream(
        self, 
        messages: list[dict], 
        model: str = None
    ) -> AsyncIterator[str]:
        """
        流式调用 AI 模型（混元 OpenAI 兼容）
        
        Args:
            messages: 消息列表，格式为 [{"role": "user", "content": "..."}, ...]
            model: 模型名称，默认为 moonshot-v1-8k (Kimi K2)
        
        Yields:
            AI 回复的文本片段（逐个token）
        
        Raises:
            ValueError: 如果 API key 未设置
            Exception: 如果 API 调用失败
        """
        if not self.client:
            raise ValueError("HUNYUAN_API_KEY 未设置，无法调用 AI 服务")
        
        try:
            use_model = model or HUNYUAN_CHAT_MODEL
            norm_messages = self._normalize_messages(messages)
            logger.info(f"流式调用 混元(OpenAI) 模型: {use_model}, 消息数量: {len(norm_messages)}")
            
            # 打印发送给混元API的完整消息内容（用于调试RAG）
            logger.info("=" * 80)
            logger.info("流式调用 - 发送给混元API的消息内容:")
            for i, msg in enumerate(norm_messages):
                logger.info(f"消息 {i+1} [{msg.get('role', 'unknown')}]:")
                content = msg.get('content', '')
                # 如果内容太长，只打印前1000字符和最后200字符
                if len(content) > 1200:
                    logger.info(f"  (前1000字符)\n{content[:1000]}")
                    logger.info(f"  ... (省略 {len(content) - 1200} 字符) ...")
                    logger.info(f"  (后200字符)\n{content[-200:]}")
                else:
                    logger.info(f"  {content}")
            logger.info("=" * 80)
            
            # 流式调用混元 API（兼容 OpenAI 格式）
            try:
                # 增加 max_tokens 以避免 length 限制
                stream = await self.client.chat.completions.create(
                    model=use_model,
                    messages=norm_messages,
                    temperature=0.7,
                    max_tokens=8000,  # 增加最大 token 数，避免 length 限制
                    stream=True  # 启用流式传输
                )
            except Exception as e:
                logger.error(f"[AI客户端-流式] 创建流式请求失败: {e}")
                raise
            
            # 逐个yield token
            chunk_count = 0
            total_content = ""
            empty_chunk_count = 0
            async for chunk in stream:
                # 调试：记录 chunk 结构（前几个 chunk）
                if chunk_count == 0 and empty_chunk_count < 5:
                    logger.info(f"[AI客户端-流式] chunk #{empty_chunk_count + chunk_count + 1} 类型: {type(chunk).__name__}")
                    if hasattr(chunk, 'choices') and chunk.choices:
                        logger.info(f"[AI客户端-流式] chunk 有 choices，数量: {len(chunk.choices)}")
                        choice = chunk.choices[0]
                        logger.info(f"[AI客户端-流式] choice 类型: {type(choice).__name__}, 属性: {[x for x in dir(choice) if not x.startswith('_') and not callable(getattr(choice, x, None))]}")
                        if hasattr(choice, 'delta'):
                            delta = choice.delta
                            logger.info(f"[AI客户端-流式] delta 类型: {type(delta).__name__}, 属性: {[x for x in dir(delta) if not x.startswith('_') and not callable(getattr(delta, x, None))]}")
                            if hasattr(delta, 'content'):
                                logger.info(f"[AI客户端-流式] delta.content 值: {repr(delta.content)}")
                        if hasattr(choice, 'finish_reason'):
                            logger.info(f"[AI客户端-流式] finish_reason: {choice.finish_reason}")
                    else:
                        logger.info(f"[AI客户端-流式] chunk 没有 choices 或 choices 为空")
                
                if chunk.choices and len(chunk.choices) > 0:
                    choice = chunk.choices[0]
                    # 检查 finish_reason（如果存在，说明流式响应结束）
                    if hasattr(choice, 'finish_reason') and choice.finish_reason:
                        if choice.finish_reason != 'stop':
                            logger.warning(f"[AI客户端-流式] 非正常结束: {choice.finish_reason}")
                            # 如果是 length 限制，记录警告
                            if choice.finish_reason == 'length':
                                logger.warning(f"[AI客户端-流式] 响应达到最大长度限制，可能被截断")
                    
                    # 优先检查 delta.content
                    if hasattr(choice, 'delta'):
                        delta = choice.delta
                        if delta:
                            # 检查是否有 refusal 字段（混元 API 可能使用此字段表示拒绝）
                            if hasattr(delta, 'refusal') and delta.refusal:
                                logger.warning(f"[AI客户端-流式] 检测到 refusal 字段: {delta.refusal}")
                                # 如果检测到 refusal，记录但继续处理
                            
                            # 检查 content 字段
                            if hasattr(delta, 'content'):
                                content = delta.content
                                if content and content.strip():  # 确保 content 不为空且不是纯空白
                                    total_content += content
                                    chunk_count += 1
                                    yield content
                                else:
                                    empty_chunk_count += 1
                            else:
                                empty_chunk_count += 1
                        else:
                            empty_chunk_count += 1
                    # 备选：检查 message.content（某些 API 可能使用 message 而不是 delta）
                    elif hasattr(choice, 'message'):
                        message = choice.message
                        if hasattr(message, 'content') and message.content:
                            content = message.content
                            total_content += content
                            chunk_count += 1
                            yield content
                        else:
                            empty_chunk_count += 1
                    else:
                        empty_chunk_count += 1
                else:
                    empty_chunk_count += 1
            
            logger.info(f"[AI客户端-流式] 流式调用完成，收到 {chunk_count} 个有效chunk，{empty_chunk_count} 个空chunk，总长度: {len(total_content)} 字符")
            
            # 如果没有收到任何内容，尝试使用非流式调用作为备选
            if not total_content:
                logger.warning(f"[AI客户端-流式] 警告：流式调用未返回任何内容")
                logger.warning(f"[AI客户端-流式] 空chunk数: {empty_chunk_count}, 有效chunk数: {chunk_count}")
                logger.info(f"[AI客户端-流式] 尝试使用非流式调用作为备选方案...")
                
                try:
                    # 使用非流式调用作为备选
                    response = await self.client.chat.completions.create(
                        model=use_model,
                        messages=norm_messages,
                        temperature=0.7,
                        max_tokens=4000,
                        stream=False  # 非流式
                    )
                    
                    if response.choices and len(response.choices) > 0:
                        answer = response.choices[0].message.content
                        if answer:
                            logger.info(f"[AI客户端-流式] 非流式调用成功，返回长度: {len(answer)} 字符")
                            # 将完整答案作为单个 chunk 返回
                            yield answer
                            return
                        else:
                            logger.warning(f"[AI客户端-流式] 非流式调用返回空内容")
                    else:
                        logger.warning(f"[AI客户端-流式] 非流式调用无响应")
                except Exception as e:
                    logger.error(f"[AI客户端-流式] 非流式调用失败: {e}")
                
                logger.warning(f"[AI客户端-流式] 可能原因：")
                logger.warning(f"[AI客户端-流式] 1. 混元 API 内容过滤或安全策略")
                logger.warning(f"[AI客户端-流式] 2. 消息格式问题导致 API 拒绝响应")
                logger.warning(f"[AI客户端-流式] 3. API 配置问题")
                logger.warning(f"[AI客户端-流式] 建议：检查混元 API 控制台或联系技术支持")
            
        except Exception as e:
            logger.error(f"混元(OpenAI) 流式调用失败: {e}")
            raise Exception(f"AI 流式调用失败: {str(e)}")


# 全局 AI 客户端实例
_ai_client: Optional[AIClient] = None


def get_ai_client() -> AIClient:
    """获取 AI 客户端实例（单例模式）"""
    global _ai_client
    if _ai_client is None:
        _ai_client = AIClient()
    return _ai_client

