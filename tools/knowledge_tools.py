"""
知识库检索工具
基于 SQLite 的分类+关键词模糊匹配。
"""

import json
from tools.base import BaseTool, get_db_connection


class QueryKnowledgeBaseTool(BaseTool):
    """知识库检索"""

    name = "query_knowledge_base"
    description = "从知识库中检索信息，包括退款政策、物流规则、商品说明、促销活动、通用FAQ等。"
    parameters = {
        "query": {
            "type": "string",
            "description": "检索关键词或问题描述",
            "required": True,
        },
        "cat": {
            "type": "string",
            "description": "知识库分类: refund_policy(退款政策) / logistics(物流) / general_faq(通用FAQ) / product_manual(商品说明) / promotion(促销活动)",
            "required": True,
        },
    }

    VALID_CATEGORIES = {
        "refund_policy", "logistics", "general_faq", "product_manual", "promotion"
    }

    def execute(self, query: str = None, cat: str = None, **kwargs) -> str:
        if not query:
            return self._error("缺少必填参数: query")
        if not cat:
            return self._error("缺少必填参数: cat")
        if cat not in self.VALID_CATEGORIES:
            return self._error(
                f"无效分类: {cat}。有效值为: {', '.join(self.VALID_CATEGORIES)}"
            )

        conn = get_db_connection()
        try:
            cursor = conn.cursor()

            # 先按分类过滤，再做关键词匹配
            cursor.execute(
                "SELECT content, query_keywords FROM knowledge_base WHERE category = ?",
                (cat,)
            )
            rows = cursor.fetchall()

            if not rows:
                return self._ok({"cat": cat, "results": [], "msg": "该分类下暂无知识库内容"})

            # 关键词匹配评分
            query_chars = set(query)
            scored_results = []
            for row in rows:
                keywords = row["query_keywords"]
                content = row["content"]

                # 计算匹配度：查询词中的字符/词汇在 keywords 中出现的数量
                score = 0
                for char in query:
                    if char in keywords:
                        score += 1

                # 额外加分：查询词中的完整词汇匹配
                for word in query.split():
                    if word in keywords:
                        score += 5

                if score > 0:
                    scored_results.append((score, content))

            # 按得分排序，取 top-3
            scored_results.sort(key=lambda x: x[0], reverse=True)
            top_results = [r[1] for r in scored_results[:3]]

            if not top_results:
                # 没有匹配到关键词，返回该分类下第一条作为通用结果
                top_results = [rows[0]["content"]]

            # 拼接结果
            combined = "\n".join(top_results)
            return self._ok(combined)
        finally:
            conn.close()
