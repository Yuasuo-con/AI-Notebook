"""
混元 OpenAI 兼容嵌入模型，用于 LangChain，兼容 OpenAI 接口，支持流式嵌入。
"""

from typing import List

try:
    from langchain_core.embeddings import Embeddings
except Exception:  # pragma: no cover
    from langchain.embeddings.base import Embeddings  # type: ignore

from openai import OpenAI


class HunyuanOpenAIEmbeddings(Embeddings):
    def __init__(self, api_key: str, base_url: str, model: str):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        for t in texts:
            s = t if isinstance(t, str) else str(t)
            resp = self.client.embeddings.create(model=self.model, input=s)
            vectors.append(list(resp.data[0].embedding))
        return vectors

    def embed_query(self, text: str) -> List[float]:
        s = text if isinstance(text, str) else str(text)
        resp = self.client.embeddings.create(model=self.model, input=s)
        return list(resp.data[0].embedding)


