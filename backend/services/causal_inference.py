import json
import sqlite3
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from loguru import logger
from models.config import get_settings

settings = get_settings()


class CausalInferenceEngine:

    def __init__(self, db_path: str = None):
        from models.database import DatabaseManager
        self._db = DatabaseManager(db_path)

    def _get_conn(self) -> sqlite3.Connection:
        return self._db._get_conn()

    def difference_in_differences(
        self,
        treatment_group: str,
        control_group: str,
        treatment_start: str,
        pre_period_start: str,
        post_period_end: str,
        metric: str = "conversion_value"
    ) -> Dict:
        """
        双重差分法 (DID) - 评估处理效应
        
        Args:
            treatment_group: 处理组标识（如 campaign_id）
            control_group: 对照组标识
            treatment_start: 处理开始时间
            pre_period_start: 处理前期间开始时间
            post_period_end: 处理后期间结束时间
            metric: 评估指标
        
        Returns:
            DID 分析结果
        """
        conn = self._get_conn()

        query = """
            SELECT 
                tp.channel,
                ce.value,
                ce.timestamp,
                CASE 
                    WHEN tp.campaign_id = ? THEN 'treatment'
                    ELSE 'control'
                END as group_type,
                CASE 
                    WHEN ce.timestamp < ? THEN 'pre'
                    ELSE 'post'
                END as period
            FROM conversion_events ce
            LEFT JOIN touchpoints tp ON ce.user_id = tp.user_id
            WHERE ce.timestamp >= ? AND ce.timestamp <= ?
              AND (tp.campaign_id = ? OR tp.campaign_id = ?)
            ORDER BY ce.timestamp
        """

        cursor = conn.execute(query, (
            treatment_group,
            treatment_start,
            pre_period_start,
            post_period_end,
            treatment_group,
            control_group
        ))

        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        if not rows:
            return {"error": "No data found for DID analysis"}

        treatment_pre = [r['value'] for r in rows if r['group_type'] == 'treatment' and r['period'] == 'pre' and r['value']]
        treatment_post = [r['value'] for r in rows if r['group_type'] == 'treatment' and r['period'] == 'post' and r['value']]
        control_pre = [r['value'] for r in rows if r['group_type'] == 'control' and r['period'] == 'pre' and r['value']]
        control_post = [r['value'] for r in rows if r['group_type'] == 'control' and r['period'] == 'post' and r['value']]

        def mean(values):
            return sum(values) / len(values) if values else 0

        treatment_pre_mean = mean(treatment_pre)
        treatment_post_mean = mean(treatment_post)
        control_pre_mean = mean(control_pre)
        control_post_mean = mean(control_post)

        treatment_effect = treatment_post_mean - treatment_pre_mean
        control_effect = control_post_mean - control_pre_mean
        did_effect = treatment_effect - control_effect

        return {
            "method": "difference_in_differences",
            "treatment_group": treatment_group,
            "control_group": control_group,
            "treatment_start": treatment_start,
            "treatment_pre_mean": round(treatment_pre_mean, 2),
            "treatment_post_mean": round(treatment_post_mean, 2),
            "control_pre_mean": round(control_pre_mean, 2),
            "control_post_mean": round(control_post_mean, 2),
            "treatment_effect": round(treatment_effect, 2),
            "control_effect": round(control_effect, 2),
            "did_effect": round(did_effect, 2),
            "interpretation": self._interpret_did_effect(did_effect),
            "sample_sizes": {
                "treatment_pre": len(treatment_pre),
                "treatment_post": len(treatment_post),
                "control_pre": len(control_pre),
                "control_post": len(control_post)
            }
        }

    def propensity_score_matching(
        self,
        treatment_campaign: str,
        control_campaign: str,
        matching_features: List[str] = None,
        outcome_metric: str = "conversion_value"
    ) -> Dict:
        """
        倾向得分匹配 (PSM) - 控制选择偏差
        
        Args:
            treatment_campaign: 处理组活动
            control_campaign: 对照组活动
            matching_features: 匹配特征列表
            outcome_metric: 结果指标
        
        Returns:
            PSM 分析结果
        """
        if not matching_features:
            matching_features = ["touchpoint_count", "channel_diversity", "avg_cost"]

        conn = self._get_conn()

        treatment_query = """
            SELECT 
                ce.user_id,
                ce.value as outcome,
                COUNT(DISTINCT tp.id) as touchpoint_count,
                COUNT(DISTINCT tp.channel) as channel_diversity,
                AVG(tp.cost) as avg_cost,
                SUM(ce.value) as total_value
            FROM conversion_events ce
            LEFT JOIN touchpoints tp ON ce.user_id = tp.user_id
            WHERE tp.campaign_id = ?
            GROUP BY ce.user_id
        """

        control_query = treatment_query.replace("= ?", "= ?")

        treatment_cursor = conn.execute(treatment_query, (treatment_campaign,))
        control_cursor = conn.execute(control_query, (control_campaign,))

        treatment_columns = [desc[0] for desc in treatment_cursor.description]
        treatment_users = [dict(zip(treatment_columns, row)) for row in treatment_cursor.fetchall()]

        control_users = [dict(zip(treatment_columns, row)) for row in control_cursor.fetchall()]

        if not treatment_users or not control_users:
            return {"error": "Insufficient data for PSM"}

        def calculate_propensity_score(user: Dict) -> float:
            score = 0
            if user.get('touchpoint_count', 0) > 0:
                score += min(user['touchpoint_count'] / 10, 1.0) * 0.4
            if user.get('channel_diversity', 0) > 0:
                score += min(user['channel_diversity'] / 5, 1.0) * 0.3
            if user.get('avg_cost', 0) > 0:
                score += min(user['avg_cost'] / 100, 1.0) * 0.3
            return min(max(score, 0), 1)

        for user in treatment_users:
            user['propensity_score'] = calculate_propensity_score(user)
        for user in control_users:
            user['propensity_score'] = calculate_propensity_score(user)

        matched_pairs = []
        used_control_indices = set()

        for t_user in treatment_users:
            best_match = None
            best_distance = float('inf')
            best_idx = -1

            for idx, c_user in enumerate(control_users):
                if idx in used_control_indices:
                    continue

                distance = abs(t_user['propensity_score'] - c_user['propensity_score'])
                if distance < best_distance:
                    best_distance = distance
                    best_match = c_user
                    best_idx = idx

            if best_match and best_distance < 0.2:
                matched_pairs.append({
                    "treatment": t_user,
                    "control": best_match,
                    "propensity_distance": best_distance
                })
                used_control_indices.add(best_idx)

        if not matched_pairs:
            return {"error": "No matches found within caliper distance"}

        treatment_outcomes = [p['treatment']['outcome'] for p in matched_pairs]
        control_outcomes = [p['control']['outcome'] for p in matched_pairs]

        def mean(values):
            return sum(values) / len(values) if values else 0

        treatment_mean = mean(treatment_outcomes)
        control_mean = mean(control_outcomes)
        ate = treatment_mean - control_mean

        return {
            "method": "propensity_score_matching",
            "treatment_campaign": treatment_campaign,
            "control_campaign": control_campaign,
            "matched_pairs": len(matched_pairs),
            "treatment_mean_outcome": round(treatment_mean, 2),
            "control_mean_outcome": round(control_mean, 2),
            "average_treatment_effect": round(ate, 2),
            "interpretation": self._interpret_treatment_effect(ate),
            "matching_quality": {
                "avg_propensity_distance": round(
                    sum(p['propensity_distance'] for p in matched_pairs) / len(matched_pairs), 4
                ) if matched_pairs else 0,
                "match_rate": round(len(matched_pairs) / len(treatment_users) * 100, 1) if treatment_users else 0
            },
            "sample_sizes": {
                "treatment_original": len(treatment_users),
                "control_original": len(control_users),
                "matched": len(matched_pairs)
            }
        }

    def incrementality_test(
        self,
        campaign_id: str,
        test_period_start: str,
        test_period_end: str,
        baseline_period_start: str,
        baseline_period_end: str
    ) -> Dict:
        """
        增量性测试 - 评估广告活动的真实增量效果
        
        Args:
            campaign_id: 活动ID
            test_period_start: 测试期开始
            test_period_end: 测试期结束
            baseline_period_start: 基线期开始
            baseline_period_end: 基线期结束
        
        Returns:
            增量性分析结果
        """
        conn = self._get_conn()

        query = """
            SELECT 
                ce.value,
                ce.timestamp,
                CASE 
                    WHEN ce.timestamp >= ? AND ce.timestamp <= ? THEN 'test'
                    WHEN ce.timestamp >= ? AND ce.timestamp <= ? THEN 'baseline'
                    ELSE 'other'
                END as period
            FROM conversion_events ce
            LEFT JOIN touchpoints tp ON ce.user_id = tp.user_id
            WHERE tp.campaign_id = ?
              AND (
                  (ce.timestamp >= ? AND ce.timestamp <= ?)
                  OR (ce.timestamp >= ? AND ce.timestamp <= ?)
              )
        """

        cursor = conn.execute(query, (
            test_period_start, test_period_end,
            baseline_period_start, baseline_period_end,
            campaign_id,
            test_period_start, test_period_end,
            baseline_period_start, baseline_period_end
        ))

        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        test_values = [r['value'] for r in rows if r['period'] == 'test' and r['value']]
        baseline_values = [r['value'] for r in rows if r['period'] == 'baseline' and r['value']]

        def mean(values):
            return sum(values) / len(values) if values else 0

        test_mean = mean(test_values)
        baseline_mean = mean(baseline_values)
        incremental_lift = test_mean - baseline_mean
        lift_percentage = (incremental_lift / baseline_mean * 100) if baseline_mean > 0 else 0

        return {
            "method": "incrementality_test",
            "campaign_id": campaign_id,
            "test_period": {
                "start": test_period_start,
                "end": test_period_end,
                "mean_value": round(test_mean, 2),
                "sample_size": len(test_values)
            },
            "baseline_period": {
                "start": baseline_period_start,
                "end": baseline_period_end,
                "mean_value": round(baseline_mean, 2),
                "sample_size": len(baseline_values)
            },
            "incremental_lift": round(incremental_lift, 2),
            "lift_percentage": round(lift_percentage, 1),
            "interpretation": self._interpret_incrementality(lift_percentage),
            "statistical_significance": self._estimate_significance(test_values, baseline_values)
        }

    def _interpret_did_effect(self, effect: float) -> str:
        """解释 DID 效应"""
        if abs(effect) < 0.01:
            return "处理效应不显著，处理组和对照组变化相似"
        elif effect > 0:
            return f"处理组相对于对照组有正向提升，增量效应为 {effect:.2f}"
        else:
            return f"处理组相对于对照组有负向影响，效应为 {effect:.2f}"

    def _interpret_treatment_effect(self, effect: float) -> str:
        """解释处理效应"""
        if abs(effect) < 0.01:
            return "处理效应不显著"
        elif effect > 0:
            return f"处理组平均结果高于对照组，平均处理效应为 {effect:.2f}"
        else:
            return f"处理组平均结果低于对照组，平均处理效应为 {effect:.2f}"

    def _interpret_incrementality(self, lift_percentage: float) -> str:
        """解释增量性"""
        if abs(lift_percentage) < 5:
            return "增量提升不显著，活动效果与基线相似"
        elif lift_percentage > 0:
            return f"活动带来正向增量，提升 {lift_percentage:.1f}%"
        else:
            return f"活动带来负向影响，下降 {abs(lift_percentage):.1f}%"

    def _estimate_significance(self, group1: List[float], group2: List[float]) -> Dict:
        """估计统计显著性（简化版）"""
        try:
            from scipy import stats as scipy_stats

            if len(group1) < 3 or len(group2) < 3:
                return {"significant": False, "p_value": None, "note": "样本量不足"}

            t_stat, p_value = scipy_stats.ttest_ind(group1, group2, equal_var=False)

            return {
                "significant": p_value < 0.05,
                "p_value": round(p_value, 4),
                "t_statistic": round(t_stat, 4),
                "confidence_level": "95%" if p_value < 0.05 else "Not significant"
            }
        except ImportError:
            return {"significant": None, "note": "scipy not installed"}
        except Exception as e:
            return {"significant": None, "error": str(e)}


causal_inference_engine = CausalInferenceEngine()
