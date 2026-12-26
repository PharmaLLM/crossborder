import json

from loguru import logger
from langchain_core.messages import SystemMessage, HumanMessage

from utils.llm_client import get_llm_no_stream
from utils.embedding import get_embeddings


class QueryRewriter:

    HYPE_PROMPT = "请针对以下问题生成一个详细的假设性回答：{query}\n回答："

    EXPAND_PROMPT = '针对以下查询，生成2-3个相关的检索子查询，覆盖不同角度。原始查询: {query}\n返回JSON数组: ["子查询1", "子查询2", ...]'

    SEARCH_STRATEGIES = {
        "factual": {"mode": "bm25", "top_k": 5, "vector_weight": 0.3, "bm25_weight": 0.7},
        "analytical": {"mode": "hybrid", "top_k": 10, "vector_weight": 0.8, "bm25_weight": 0.2},
        "navigational": {"mode": "bm25", "top_k": 3, "vector_weight": 0.2, "bm25_weight": 0.8},
        "general": {"mode": "hybrid", "top_k": 5, "vector_weight": 0.7, "bm25_weight": 0.3},
    }

    def __init__(self):
        self.llm = get_llm_no_stream()

    def rewrite(self, query: str, mode: str = "hyde") -> list[str]:
        if mode == "hyde":
            return self._rewrite_hyde(query)
        elif mode == "expand":
            return self._rewrite_expand(query)
        elif mode == "both":
            hyde_results = self._rewrite_hyde(query)
            expand_results = self._rewrite_expand(query)
            seen = set()
            combined = []
            for q in hyde_results + expand_results:
                if q not in seen:
                    seen.add(q)
                    combined.append(q)
            return combined
        return [query]

    def _rewrite_hyde(self, query: str) -> list[str]:
        try:
            prompt = self.HYPE_PROMPT.format(query=query)
            messages = [
                SystemMessage(content="你是一个跨境电商领域的专家，请生成专业详细的回答。"),
                HumanMessage(content=prompt),
            ]
            response = self.llm.invoke(messages)
            hypothetical_answer = response.content.strip()
            if hypothetical_answer:
                return [query, hypothetical_answer]
        except Exception as e:
            logger.error(f"HyDE rewrite failed: {e}")
        return [query]

    def _rewrite_expand(self, query: str) -> list[str]:
        try:
            prompt = self.EXPAND_PROMPT.format(query=query)
            messages = [
                SystemMessage(content="你是一个查询扩展助手，请生成相关的检索子查询。"),
                HumanMessage(content=prompt),
            ]
            response = self.llm.invoke(messages)
            content = response.content.strip()
            start = content.find('[')
            end = content.rfind(']') + 1
            if start != -1 and end > start:
                sub_queries = json.loads(content[start:end])
                if isinstance(sub_queries, list):
                    return [query] + [str(q) for q in sub_queries]
        except Exception as e:
            logger.error(f"Expand rewrite failed: {e}")
        return [query]

    def detect_query_type(self, query: str) -> str:
        factual_keywords = ["是什么", "什么是", "定义", "解释"]
        analytical_keywords = ["分析", "趋势", "对比", "为什么", "原因"]
        navigational_keywords = ["查看", "找到", "打开", "跳转"]

        for kw in factual_keywords:
            if kw in query:
                return "factual"
        for kw in analytical_keywords:
            if kw in query:
                return "analytical"
        for kw in navigational_keywords:
            if kw in query:
                return "navigational"
        return "general"

    def get_search_strategy(self, query_type: str) -> dict:
        return self.SEARCH_STRATEGIES.get(query_type, self.SEARCH_STRATEGIES["general"]).copy()
