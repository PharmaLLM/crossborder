import time
import json
import re
from loguru import logger
from models.database import database
from utils.llm_client import get_llm_no_stream


class QualityRubric:
    RELEVANCE_RUBRIC = """你是一个专业的AI回答质量评估专家。请根据以下标准对回答的"相关性"进行评分（1-5分）：

1分：回答与问题完全无关
2分：回答与问题关联很弱，大部分内容偏离主题
3分：回答部分相关，但存在一些偏离主题的内容
4分：回答大部分相关，仅有少量偏离
5分：回答完全切题，精准回应了问题的核心

用户问题：{query}
AI回答：{response}

请仅输出一个1-5的整数分数，不要输出其他内容。"""

    COMPLETENESS_RUBRIC = """你是一个专业的AI回答质量评估专家。请根据以下标准对回答的"完整性"进行评分（1-5分）：

1分：回答严重缺失，几乎没有涉及问题的要点
2分：回答覆盖了少部分要点，但遗漏了很多重要内容
3分：回答覆盖了约一半的要点，但仍有明显遗漏
4分：回答覆盖了大部分要点，仅有少量细节缺失
5分：回答全面完整，涵盖了问题的所有方面和细节

用户问题：{query}
AI回答：{response}

请仅输出一个1-5的整数分数，不要输出其他内容。"""

    ACCURACY_RUBRIC = """你是一个专业的AI回答质量评估专家。请根据以下标准对回答的"准确性"进行评分（1-5分）：

1分：回答中存在严重的事实错误或虚假信息
2分：回答中有多处不准确的信息或数据
3分：回答中有少量不准确之处，但大体方向正确
4分：回答基本准确，仅有极小的瑕疵
5分：回答完全准确，所有事实和数据都正确无误
{context_section}

用户问题：{query}
AI回答：{response}

请仅输出一个1-5的整数分数，不要输出其他内容。"""

    CLARITY_RUBRIC = """你是一个专业的AI回答质量评估专家。请根据以下标准对回答的"清晰度"进行评分（1-5分）：

1分：回答极度混乱，无法理解
2分：回答结构混乱，理解困难，需要反复阅读
3分：回答有一定结构，但表达不够清晰，部分内容模糊
4分：回答结构清晰，表达流畅，易于理解
5分：回答结构完美，逻辑清晰，表达精准，一目了然

用户问题：{query}
AI回答：{response}

请仅输出一个1-5的整数分数，不要输出其他内容。"""

    COMBINED_RUBRIC = """你是一个专业的AI回答质量评估专家。请对以下AI回答进行多维度质量评估。

请从四个维度分别评分（1-5分）：

1. 相关性：回答是否切题，是否精准回应了问题的核心
2. 完整性：回答是否全面覆盖了问题的所有要点
3. 准确性：回答中的事实和数据是否正确{context_hint}
4. 清晰度：回答是否结构清晰、表达流畅、易于理解

同时请给出1-2条改进建议。

{context_section}
用户问题：{query}
AI回答：{response}

请严格按照以下JSON格式输出，不要输出其他内容：
{{"relevance": 分数, "completeness": 分数, "accuracy": 分数, "clarity": 分数, "suggestions": ["建议1", "建议2"]}}"""


QUALITY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS quality_evaluations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    user_id TEXT,
    intent TEXT,
    agent_name TEXT,
    query TEXT,
    response TEXT,
    auto_score REAL,
    auto_score_dimensions TEXT DEFAULT '{}',
    user_rating INTEGER,
    user_feedback TEXT,
    hallucination_flags TEXT DEFAULT '[]',
    response_time_ms INTEGER,
    token_count INTEGER,
    model_name TEXT,
    created_at REAL NOT NULL
);
"""

QUALITY_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_quality_eval_session ON quality_evaluations(session_id);
CREATE INDEX IF NOT EXISTS idx_quality_eval_agent ON quality_evaluations(agent_name);
CREATE INDEX IF NOT EXISTS idx_quality_eval_intent ON quality_evaluations(intent);
CREATE INDEX IF NOT EXISTS idx_quality_eval_score ON quality_evaluations(auto_score);
CREATE INDEX IF NOT EXISTS idx_quality_eval_created ON quality_evaluations(created_at);
"""


class QualityEvaluator:

    def __init__(self):
        self._ensure_table()

    def _ensure_table(self):
        with database.get_connection() as conn:
            conn.executescript(QUALITY_TABLE_SQL)
            conn.executescript(QUALITY_INDEX_SQL)
            conn.commit()
        logger.info("QualityEvaluator table ensured")

    def auto_evaluate(self, query: str, response: str, intent: str, context: dict = None) -> dict:
        try:
            return self._llm_evaluate(query, response, intent, context)
        except Exception as e:
            logger.error(f"LLM evaluation failed, falling back to heuristics: {e}")
            return self._heuristic_evaluate(query, response, context)

    def evaluate(self, user_input: str, response: str, subtask_results: list[dict] = None) -> dict:
        """兼容接口：供 SupervisorAgent 调用，返回包含 overall 键的评估结果"""
        context = subtask_results[0] if subtask_results else None
        result = self.auto_evaluate(user_input, response, intent="", context=context)
        # 映射 overall_score → overall，保持与 collaboration.py 兼容
        result["overall"] = result.get("overall_score", 0)
        return result

    def should_re_aggregate(self, evaluation: dict, threshold: float = 3.0) -> bool:
        """基于 overall_score 判断是否需要重新聚合（满分5分，阈值默认3.0）"""
        overall = evaluation.get("overall_score", evaluation.get("overall", 0))
        return overall < threshold

    def _llm_evaluate(self, query: str, response: str, intent: str, context: dict = None) -> dict:
        llm = get_llm_no_stream()
        context_section = ""
        context_hint = ""
        if context:
            context_str = json.dumps(context, ensure_ascii=False, indent=2)[:2000]
            context_section = f"\n参考上下文：\n{context_str}"
            context_hint = "（请与参考上下文交叉验证）"

        prompt = QualityRubric.COMBINED_RUBRIC.format(
            query=query,
            response=response[:3000],
            context_section=context_section,
            context_hint=context_hint,
        )

        messages = [{"role": "user", "content": prompt}]
        result = llm.invoke(messages)
        content = result.content if hasattr(result, "content") else str(result)

        parsed = self._parse_combined_result(content)
        dimensions = parsed.get("dimensions", {})
        scores = [dimensions.get("relevance", 3), dimensions.get("completeness", 3),
                  dimensions.get("accuracy", 3), dimensions.get("clarity", 3)]
        overall = round(sum(scores) / len(scores), 2)

        return {
            "overall_score": overall,
            "dimensions": dimensions,
            "suggestions": parsed.get("suggestions", []),
        }

    def _parse_combined_result(self, content: str) -> dict:
        try:
            json_match = re.search(r'\{.*?\}', content, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                return {
                    "dimensions": {
                        "relevance": max(1, min(5, int(data.get("relevance", 3)))),
                        "completeness": max(1, min(5, int(data.get("completeness", 3)))),
                        "accuracy": max(1, min(5, int(data.get("accuracy", 3)))),
                        "clarity": max(1, min(5, int(data.get("clarity", 3)))),
                    },
                    "suggestions": data.get("suggestions", []),
                }
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"Failed to parse LLM evaluation result: {e}")

        return {
            "dimensions": {
                "relevance": 3,
                "completeness": 3,
                "accuracy": 3,
                "clarity": 3,
            },
            "suggestions": [],
        }

    def _heuristic_evaluate(self, query: str, response: str, context: dict = None) -> dict:
        query_lower = query.lower()
        response_lower = response.lower()

        query_chars = set(query_lower)
        response_chars = set(response_lower)
        char_overlap = query_chars & response_chars
        char_overlap_ratio = len(char_overlap) / max(len(query_chars), 1)

        query_words = set(query_lower.split())
        response_words = set(response_lower.split())
        word_overlap = query_words & response_words
        word_overlap_ratio = len(word_overlap) / max(len(query_words), 1)

        overlap_ratio = max(char_overlap_ratio, word_overlap_ratio)
        relevance = min(5, max(1, round(1 + overlap_ratio * 4)))

        response_len = len(response)
        if response_len < 20:
            completeness = 1
        elif response_len < 50:
            completeness = 2
        elif response_len < 150:
            completeness = 3
        elif response_len < 500:
            completeness = 4
        else:
            completeness = 5

        accuracy = 3
        if context:
            context_str = json.dumps(context, ensure_ascii=False).lower()
            response_lower = response.lower()
            shared_terms = sum(1 for w in response_lower.split() if w in context_str)
            total_terms = max(len(response_lower.split()), 1)
            accuracy = min(5, max(1, round(1 + (shared_terms / total_terms) * 4)))

        has_structure = any(m in response for m in ["1.", "•", "-", "\n\n", "：", "第一", "首先"])
        clarity = 4 if has_structure else 3

        dimensions = {
            "relevance": relevance,
            "completeness": completeness,
            "accuracy": accuracy,
            "clarity": clarity,
        }
        scores = list(dimensions.values())
        overall = round(sum(scores) / len(scores), 2)

        suggestions = []
        if relevance < 3:
            suggestions.append("回答与问题的相关性较低，建议更紧密地围绕用户问题作答")
        if completeness < 3:
            suggestions.append("回答不够完整，建议补充更多细节和信息")
        if accuracy < 3:
            suggestions.append("回答准确性存疑，建议核实事实和数据")
        if clarity < 3:
            suggestions.append("回答结构不够清晰，建议使用分点或分段组织内容")

        return {
            "overall_score": overall,
            "dimensions": dimensions,
            "suggestions": suggestions,
        }

    def check_hallucination(self, query: str, response: str, context: dict = None) -> list[str]:
        flags = []

        if not context:
            return flags

        context_str = json.dumps(context, ensure_ascii=False).lower()
        response_lower = response.lower()

        number_pattern = re.compile(r'\d+\.?\d*%?')
        response_numbers = number_pattern.findall(response)
        context_numbers = number_pattern.findall(context_str)

        for num in response_numbers:
            if num not in context_numbers and len(num) >= 2:
                flags.append(f"回答中包含上下文未提及的数据：{num}")

        date_pattern = re.compile(r'\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?|\d{4}[-/年]\d{1,2}[月]?')
        response_dates = date_pattern.findall(response)
        context_dates = date_pattern.findall(context_str)

        for date in response_dates:
            if date not in context_dates:
                flags.append(f"回答中包含上下文未提及的日期：{date}")

        product_pattern = re.compile(r'[\u4e00-\u9fff\w]+(?:产品|商品|型号|款式|系列)')
        response_products = product_pattern.findall(response)
        context_products = product_pattern.findall(context_str)

        for product in response_products:
            if product.lower() not in context_str:
                flags.append(f"回答中包含上下文未提及的产品名称：{product}")

        try:
            llm = get_llm_no_stream()
            hallucination_prompt = f"""你是一个专业的AI回答幻觉检测专家。请检查以下AI回答中是否存在与参考上下文矛盾或不一致的内容。

参考上下文：
{context_str[:2000]}

AI回答：
{response[:2000]}

请列出回答中所有与上下文矛盾或上下文中未提及但回答中作为事实陈述的内容。每条单独一行，如果没有幻觉内容则输出"无"。

格式：
- 幻觉内容1
- 幻觉内容2
或
无"""

            messages = [{"role": "user", "content": hallucination_prompt}]
            result = llm.invoke(messages)
            content = result.content if hasattr(result, "content") else str(result)

            if "抱歉" in content or "不可用" in content:
                logger.warning("LLM hallucination check returned degraded response, skipping LLM flags")
            elif content.strip() != "无":
                llm_flags = [line.strip().lstrip("-• ").strip() for line in content.strip().split("\n") if line.strip() and line.strip() not in ["-", "•"]]
                flags.extend(llm_flags)
        except Exception as e:
            logger.warning(f"LLM hallucination check failed: {e}")

        return flags

    def record_evaluation(self, session_id: str, user_id: str, intent: str, agent_name: str,
                          query: str, response: str, auto_score: float, dimensions: dict,
                          hallucination_flags: list, response_time_ms: int, token_count: int,
                          model_name: str) -> int:
        with database.get_connection() as conn:
            cursor = conn.execute(
                """INSERT INTO quality_evaluations
                   (session_id, user_id, intent, agent_name, query, response,
                    auto_score, auto_score_dimensions, hallucination_flags,
                    response_time_ms, token_count, model_name, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id, user_id, intent, agent_name, query, response,
                    auto_score, json.dumps(dimensions, ensure_ascii=False),
                    json.dumps(hallucination_flags, ensure_ascii=False),
                    response_time_ms, token_count, model_name, time.time(),
                )
            )
            conn.commit()
            eval_id = cursor.lastrowid
        logger.info(f"Quality evaluation recorded: id={eval_id}, score={auto_score}")
        return eval_id

    def record_user_feedback(self, evaluation_id: int, rating: int, feedback: str = "") -> bool:
        if rating < 1 or rating > 5:
            logger.warning(f"Invalid user rating: {rating}, must be 1-5")
            return False

        with database.get_connection() as conn:
            cursor = conn.execute(
                "UPDATE quality_evaluations SET user_rating = ?, user_feedback = ? WHERE id = ?",
                (rating, feedback, evaluation_id)
            )
            conn.commit()
            if cursor.rowcount > 0:
                logger.info(f"User feedback recorded: evaluation_id={evaluation_id}, rating={rating}")
                return True
        logger.warning(f"Evaluation not found: id={evaluation_id}")
        return False

    def get_quality_trends(self, agent_name: str = None, intent: str = None, days: int = 30) -> dict:
        with database.get_connection() as conn:
            cutoff = time.time() - days * 86400

            conditions = ["created_at >= ?"]
            params: list = [cutoff]

            if agent_name:
                conditions.append("agent_name = ?")
                params.append(agent_name)
            if intent:
                conditions.append("intent = ?")
                params.append(intent)

            where = " AND ".join(conditions)

            cursor = conn.execute(
                f"SELECT COUNT(*), AVG(auto_score), MIN(auto_score), MAX(auto_score) FROM quality_evaluations WHERE {where}",
                params
            )
            row = cursor.fetchone()
            total, avg_score, min_score, max_score = row

            cursor = conn.execute(
                f"""SELECT date(created_at, 'unixepoch', 'localtime') as day,
                           COUNT(*), AVG(auto_score)
                    FROM quality_evaluations
                    WHERE {where}
                    GROUP BY day
                    ORDER BY day""",
                params
            )
            daily_trends = [
                {"date": r[0], "count": r[1], "avg_score": round(r[2], 2) if r[2] else 0}
                for r in cursor.fetchall()
            ]

            cursor = conn.execute(
                f"""SELECT
                    CASE
                        WHEN auto_score >= 4.5 THEN '4.5-5.0'
                        WHEN auto_score >= 3.5 THEN '3.5-4.4'
                        WHEN auto_score >= 2.5 THEN '2.5-3.4'
                        WHEN auto_score >= 1.5 THEN '1.5-2.4'
                        ELSE '1.0-1.4'
                    END as score_range,
                    COUNT(*)
                    FROM quality_evaluations
                    WHERE {where}
                    GROUP BY score_range
                    ORDER BY score_range DESC""",
                params
            )
            score_distribution = {r[0]: r[1] for r in cursor.fetchall()}

            cursor = conn.execute(
                f"""SELECT json_each.value as flag, COUNT(*) as cnt
                    FROM quality_evaluations, json_each(hallucination_flags)
                    WHERE {where} AND hallucination_flags != '[]'
                    GROUP BY flag
                    ORDER BY cnt DESC
                    LIMIT 10""",
                params
            )
            common_issues = [{"issue": r[0], "count": r[1]} for r in cursor.fetchall()]

            return {
                "total_evaluations": total or 0,
                "avg_score": round(avg_score, 2) if avg_score else 0,
                "min_score": round(min_score, 2) if min_score else 0,
                "max_score": round(max_score, 2) if max_score else 0,
                "daily_trends": daily_trends,
                "score_distribution": score_distribution,
                "common_issues": common_issues,
            }

    def get_low_quality_responses(self, threshold: float = 2.5, limit: int = 20) -> list[dict]:
        with database.get_connection() as conn:
            cursor = conn.execute(
                """SELECT id, session_id, user_id, intent, agent_name, query, response,
                          auto_score, auto_score_dimensions, hallucination_flags, created_at
                   FROM quality_evaluations
                   WHERE auto_score < ?
                   ORDER BY auto_score ASC, created_at DESC
                   LIMIT ?""",
                (threshold, limit)
            )
            columns = [desc[0] for desc in cursor.description]
            results = []
            for row in cursor.fetchall():
                item = dict(zip(columns, row))
                item["auto_score_dimensions"] = json.loads(item.get("auto_score_dimensions", "{}"))
                item["hallucination_flags"] = json.loads(item.get("hallucination_flags", "[]"))
                results.append(item)
            return results

    def get_summary(self, days: int = 7) -> dict:
        with database.get_connection() as conn:
            cutoff = time.time() - days * 86400

            cursor = conn.execute(
                "SELECT COUNT(*), AVG(auto_score) FROM quality_evaluations WHERE created_at >= ?",
                (cutoff,)
            )
            row = cursor.fetchone()
            total_evaluations = row[0] or 0
            avg_score = round(row[1], 2) if row[1] else 0

            cursor = conn.execute(
                """SELECT intent, AVG(auto_score), COUNT(*)
                   FROM quality_evaluations
                   WHERE created_at >= ? AND intent IS NOT NULL
                   GROUP BY intent
                   ORDER BY AVG(auto_score) DESC""",
                (cutoff,)
            )
            score_by_intent = [
                {"intent": r[0], "avg_score": round(r[1], 2) if r[1] else 0, "count": r[2]}
                for r in cursor.fetchall()
            ]

            cursor = conn.execute(
                """SELECT agent_name, AVG(auto_score), COUNT(*)
                   FROM quality_evaluations
                   WHERE created_at >= ? AND agent_name IS NOT NULL
                   GROUP BY agent_name
                   ORDER BY AVG(auto_score) DESC""",
                (cutoff,)
            )
            score_by_agent = [
                {"agent_name": r[0], "avg_score": round(r[1], 2) if r[1] else 0, "count": r[2]}
                for r in cursor.fetchall()
            ]

            cursor = conn.execute(
                """SELECT COUNT(*), AVG(user_rating)
                   FROM quality_evaluations
                   WHERE created_at >= ? AND user_rating IS NOT NULL""",
                (cutoff,)
            )
            row = cursor.fetchone()
            rated_count = row[0] or 0
            avg_user_rating = round(row[1], 2) if row[1] else 0
            satisfaction_rate = 0
            if rated_count > 0:
                cursor2 = conn.execute(
                    """SELECT COUNT(*) FROM quality_evaluations
                       WHERE created_at >= ? AND user_rating >= 4""",
                    (cutoff,)
                )
                satisfied = cursor2.fetchone()[0]
                satisfaction_rate = round(satisfied / rated_count, 4)

            return {
                "total_evaluations": total_evaluations,
                "avg_score": avg_score,
                "score_by_intent": score_by_intent,
                "score_by_agent": score_by_agent,
                "user_rated_count": rated_count,
                "avg_user_rating": avg_user_rating,
                "satisfaction_rate": satisfaction_rate,
            }


quality_evaluator = QualityEvaluator()
