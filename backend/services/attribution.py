import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from loguru import logger
from models.config import settings


class AttributionModel:
    """归因模型枚举"""
    FIRST_TOUCH = "first_touch"
    LAST_TOUCH = "last_touch"
    LINEAR = "linear"
    TIME_DECAY = "time_decay"
    POSITION_BASED = "position_based"
    SHAPLEY = "shapley"
    MARKOV = "markov"
    LOGISTIC = "logistic"


class AttributionService:
    """归因分析服务 - 支持多种归因模型"""

    def __init__(self, db_path: str = None):
        self.db_path = db_path or settings.db_path
        self._local = threading.local()

    def _get_conn(self) -> sqlite3.Connection:
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(self.db_path)
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA busy_timeout=5000")
        return self._local.conn

    def record_touchpoint(self, user_id: str, touchpoint_type: str, channel: str,
                         campaign_id: str = None, cost: float = 0, metadata: dict = None) -> str:
        """记录用户触点"""
        touchpoint_id = f"tp_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.utcnow().isoformat()
        metadata_json = json.dumps(metadata) if metadata else None

        conn = self._get_conn()
        conn.execute(
            """INSERT INTO touchpoints (id, user_id, touchpoint_type, channel, campaign_id, timestamp, cost, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (touchpoint_id, user_id, touchpoint_type, channel, campaign_id, timestamp, cost, metadata_json)
        )
        conn.commit()
        logger.info(f"Recorded touchpoint: {touchpoint_id} for user {user_id} via {channel}")
        return touchpoint_id

    def record_conversion(self, user_id: str, conversion_type: str, value: float = 0,
                         product_id: str = None, metadata: dict = None) -> str:
        """记录转化事件"""
        conversion_id = f"conv_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.utcnow().isoformat()
        metadata_json = json.dumps(metadata) if metadata else None

        conn = self._get_conn()
        conn.execute(
            """INSERT INTO conversion_events (id, user_id, conversion_type, value, timestamp, product_id, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (conversion_id, user_id, conversion_type, value, timestamp, product_id, metadata_json)
        )
        conn.commit()
        logger.info(f"Recorded conversion: {conversion_id} for user {user_id}, value: {value}")
        return conversion_id

    def get_user_touchpoints(self, user_id: str, start_date: str = None, end_date: str = None) -> List[Dict]:
        """获取用户触点路径"""
        conn = self._get_conn()
        query = "SELECT * FROM touchpoints WHERE user_id = ?"
        params = [user_id]

        if start_date:
            query += " AND timestamp >= ?"
            params.append(start_date)
        if end_date:
            query += " AND timestamp <= ?"
            params.append(end_date)

        query += " ORDER BY timestamp ASC"

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        for row in rows:
            if row.get('metadata'):
                row['metadata'] = json.loads(row['metadata'])

        return rows

    def get_user_conversions(self, user_id: str, start_date: str = None, end_date: str = None) -> List[Dict]:
        """获取用户转化事件"""
        conn = self._get_conn()
        query = "SELECT * FROM conversion_events WHERE user_id = ?"
        params = [user_id]

        if start_date:
            query += " AND timestamp >= ?"
            params.append(start_date)
        if end_date:
            query += " AND timestamp <= ?"
            params.append(end_date)

        query += " ORDER BY timestamp ASC"

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        for row in rows:
            if row.get('metadata'):
                row['metadata'] = json.loads(row['metadata'])

        return rows

    def calculate_attribution(self, user_id: str, conversion_id: str, model: str) -> Dict:
        """计算单个转化的归因"""
        touchpoints = self.get_user_touchpoints(user_id)
        if not touchpoints:
            return {"error": "No touchpoints found", "attribution": {}}

        conversion = self._get_conversion(conversion_id)
        if not conversion:
            return {"error": "Conversion not found", "attribution": {}}

        conversion_value = conversion.get('value', 0)
        attribution = self._calculate_model_attribution(touchpoints, conversion_value, model)

        return {
            "user_id": user_id,
            "conversion_id": conversion_id,
            "conversion_value": conversion_value,
            "model": model,
            "touchpoint_count": len(touchpoints),
            "attribution": attribution
        }

    def _calculate_model_attribution(self, touchpoints: List[Dict], conversion_value: float, model: str) -> Dict:
        """根据模型计算归因权重"""
        if model == AttributionModel.FIRST_TOUCH:
            return self._first_touch_attribution(touchpoints, conversion_value)
        elif model == AttributionModel.LAST_TOUCH:
            return self._last_touch_attribution(touchpoints, conversion_value)
        elif model == AttributionModel.LINEAR:
            return self._linear_attribution(touchpoints, conversion_value)
        elif model == AttributionModel.TIME_DECAY:
            return self._time_decay_attribution(touchpoints, conversion_value)
        elif model == AttributionModel.POSITION_BASED:
            return self._position_based_attribution(touchpoints, conversion_value)
        elif model == AttributionModel.SHAPLEY:
            return self._shapley_attribution(touchpoints, conversion_value)
        elif model == AttributionModel.MARKOV:
            return self._markov_attribution(touchpoints, conversion_value)
        else:
            raise ValueError(f"Unknown attribution model: {model}")

    def _first_touch_attribution(self, touchpoints: List[Dict], conversion_value: float) -> Dict:
        """首次触点归因 - 100%归因于第一个触点"""
        if not touchpoints:
            return {}
        first_channel = touchpoints[0]['channel']
        return {
            first_channel: {
                "weight": 1.0,
                "attributed_value": conversion_value,
                "touchpoint_count": 1
            }
        }

    def _last_touch_attribution(self, touchpoints: List[Dict], conversion_value: float) -> Dict:
        """末次触点归因 - 100%归因于最后一个触点"""
        if not touchpoints:
            return {}
        last_channel = touchpoints[-1]['channel']
        return {
            last_channel: {
                "weight": 1.0,
                "attributed_value": conversion_value,
                "touchpoint_count": 1
            }
        }

    def _linear_attribution(self, touchpoints: List[Dict], conversion_value: float) -> Dict:
        """线性归因 - 平均分配给所有触点"""
        if not touchpoints:
            return {}
        n = len(touchpoints)
        weight = 1.0 / n
        channel_data = {}

        for tp in touchpoints:
            channel = tp['channel']
            if channel not in channel_data:
                channel_data[channel] = {
                    "weight": 0,
                    "attributed_value": 0,
                    "touchpoint_count": 0
                }
            channel_data[channel]["weight"] += weight
            channel_data[channel]["attributed_value"] += conversion_value * weight
            channel_data[channel]["touchpoint_count"] += 1

        return channel_data

    def _time_decay_attribution(self, touchpoints: List[Dict], conversion_value: float, half_life_days: int = 7) -> Dict:
        """时间衰减归因 - 越靠近转化的触点权重越高"""
        if not touchpoints:
            return {}

        conversion_time = datetime.fromisoformat(touchpoints[-1]['timestamp'])
        weights = []

        for tp in touchpoints:
            tp_time = datetime.fromisoformat(tp['timestamp'])
            days_diff = (conversion_time - tp_time).total_seconds() / 86400
            weight = 0.5 ** (days_diff / half_life_days)
            weights.append(weight)

        total_weight = sum(weights)
        channel_data = {}

        for tp, weight in zip(touchpoints, weights):
            channel = tp['channel']
            normalized_weight = weight / total_weight

            if channel not in channel_data:
                channel_data[channel] = {
                    "weight": 0,
                    "attributed_value": 0,
                    "touchpoint_count": 0
                }
            channel_data[channel]["weight"] += normalized_weight
            channel_data[channel]["attributed_value"] += conversion_value * normalized_weight
            channel_data[channel]["touchpoint_count"] += 1

        return channel_data

    def _position_based_attribution(self, touchpoints: List[Dict], conversion_value: float) -> Dict:
        """位置归因（U型） - 首次和末次各40%，中间20%平分"""
        if not touchpoints:
            return {}

        n = len(touchpoints)
        if n == 1:
            channel = touchpoints[0]['channel']
            return {
                channel: {
                    "weight": 1.0,
                    "attributed_value": conversion_value,
                    "touchpoint_count": 1
                }
            }

        first_weight = 0.4
        last_weight = 0.4
        middle_weight = 0.2 / (n - 2) if n > 2 else 0

        channel_data = {}

        for i, tp in enumerate(touchpoints):
            channel = tp['channel']
            if i == 0:
                weight = first_weight
            elif i == n - 1:
                weight = last_weight
            else:
                weight = middle_weight

            if channel not in channel_data:
                channel_data[channel] = {
                    "weight": 0,
                    "attributed_value": 0,
                    "touchpoint_count": 0
                }
            channel_data[channel]["weight"] += weight
            channel_data[channel]["attributed_value"] += conversion_value * weight
            channel_data[channel]["touchpoint_count"] += 1

        return channel_data

    def _shapley_attribution(self, touchpoints: List[Dict], conversion_value: float) -> Dict:
        """Shapley值归因 - 基于博弈论的公平分配方法"""
        from itertools import combinations

        channels = list(set(tp['channel'] for tp in touchpoints))
        n_channels = len(channels)

        if n_channels == 0:
            return {}

        if n_channels == 1:
            return {
                channels[0]: {
                    "weight": 1.0,
                    "attributed_value": conversion_value,
                    "touchpoint_count": sum(1 for tp in touchpoints if tp['channel'] == channels[0])
                }
            }

        channel_data = {ch: {"weight": 0, "attributed_value": 0, "touchpoint_count": 0} for ch in channels}

        for channel in channels:
            other_channels = [c for c in channels if c != channel]
            marginal_contributions = []

            for r in range(len(other_channels) + 1):
                for subset in combinations(other_channels, r):
                    subset_with = set(subset) | {channel}
                    subset_without = set(subset)

                    value_with = self._calculate_conversion_probability(touchpoints, subset_with)
                    value_without = self._calculate_conversion_probability(touchpoints, subset_without)

                    marginal_contributions.append(value_with - value_without)

            shapley_value = sum(marginal_contributions) / len(marginal_contributions) if marginal_contributions else 0

            channel_data[channel]["weight"] = max(0, shapley_value)
            channel_data[channel]["touchpoint_count"] = sum(1 for tp in touchpoints if tp['channel'] == channel)

        total_weight = sum(d["weight"] for d in channel_data.values())
        if total_weight > 0:
            for ch in channel_data:
                channel_data[ch]["weight"] /= total_weight
                channel_data[ch]["attributed_value"] = conversion_value * channel_data[ch]["weight"]

        return channel_data

    def _markov_attribution(self, touchpoints: List[Dict], conversion_value: float) -> Dict:
        """马尔可夫链归因 - 基于状态转移概率"""
        import networkx as nx

        channels = list(set(tp['channel'] for tp in touchpoints))
        if not channels:
            return {}

        G = nx.DiGraph()

        G.add_node("start")
        G.add_node("conversion")
        for ch in channels:
            G.add_node(ch)

        transitions = {}
        for i, tp in enumerate(touchpoints):
            current_channel = tp['channel']

            if i == 0:
                start_state = "start"
                transition = (start_state, current_channel)
                transitions[transition] = transitions.get(transition, 0) + 1

            if i < len(touchpoints) - 1:
                next_channel = touchpoints[i + 1]['channel']
                transition = (current_channel, next_channel)
                transitions[transition] = transitions.get(transition, 0) + 1
            else:
                transition = (current_channel, "conversion")
                transitions[transition] = transitions.get(transition, 0) + 1

        for (src, dst), count in transitions.items():
            if G.has_edge(src, dst):
                G[src][dst]['weight'] = G[src][dst].get('weight', 0) + count
            else:
                G.add_edge(src, dst, weight=count)

        total_removal_effects = {}
        baseline_prob = self._calculate_markov_conversion_probability(G, "start", "conversion")

        for ch in channels:
            G_without = G.copy()
            G_without.remove_node(ch)

            prob_without = self._calculate_markov_conversion_probability(G_without, "start", "conversion")
            removal_effect = baseline_prob - prob_without
            total_removal_effects[ch] = max(0, removal_effect)

        channel_data = {ch: {"weight": 0, "attributed_value": 0, "touchpoint_count": 0} for ch in channels}

        total_removal = sum(total_removal_effects.values())
        if total_removal > 0:
            for ch in channels:
                channel_data[ch]["weight"] = total_removal_effects[ch] / total_removal
                channel_data[ch]["attributed_value"] = conversion_value * channel_data[ch]["weight"]
                channel_data[ch]["touchpoint_count"] = sum(1 for tp in touchpoints if tp['channel'] == ch)

        return channel_data

    def _calculate_conversion_probability(self, touchpoints: List[Dict], channels: set) -> float:
        """计算给定渠道集合的转化概率"""
        if not channels:
            return 0.0

        channel_touchpoints = [tp for tp in touchpoints if tp['channel'] in channels]
        if not channel_touchpoints:
            return 0.0

        unique_channels = set(tp['channel'] for tp in channel_touchpoints)
        return len(unique_channels) / len(channels) if channels else 0.0

    def _calculate_markov_conversion_probability(self, G, start_node: str, end_node: str) -> float:
        """计算马尔可夫链从起点到终点的转化概率"""
        if not G.has_node(start_node) or not G.has_node(end_node):
            return 0.0

        current = start_node
        prob = 1.0
        visited = set()
        max_steps = 50

        for _ in range(max_steps):
            if current == end_node:
                return prob

            if current in visited:
                return prob
            visited.add(current)

            successors = list(G.successors(current))
            if not successors:
                return 0.0

            total_weight = sum(G[current][s].get('weight', 1) for s in successors)
            if total_weight == 0:
                return 0.0

            if end_node in successors:
                trans_prob = G[current][end_node].get('weight', 1) / total_weight
                return prob * trans_prob

            next_node = max(successors, key=lambda s: G[current][s].get('weight', 1))
            transition_prob = G[current][next_node].get('weight', 1) / total_weight
            prob *= transition_prob
            current = next_node

        return prob

    def get_overall_attribution(self, model: str, start_date: str = None, end_date: str = None) -> Dict:
        """获取整体归因分析结果"""
        conn = self._get_conn()

        query = """
            SELECT tp.channel, COUNT(DISTINCT ce.id) as conversions, SUM(ce.value) as revenue
            FROM conversion_events ce
            LEFT JOIN touchpoints tp ON ce.user_id = tp.user_id
            WHERE 1=1
        """
        params = []

        if start_date:
            query += " AND tp.timestamp >= ?"
            params.append(start_date)
        if end_date:
            query += " AND tp.timestamp <= ?"
            params.append(end_date)

        query += " GROUP BY tp.channel"

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        total_revenue = sum(row.get('revenue', 0) for row in rows)

        attribution_by_model = {}
        if total_revenue > 0:
            for row in rows:
                channel = row.get('channel', 'unknown')
                revenue = row.get('revenue', 0)
                conversions = row.get('conversions', 0)

                if model == AttributionModel.FIRST_TOUCH:
                    weight = 1.0 if row == rows[0] else 0
                elif model == AttributionModel.LAST_TOUCH:
                    weight = 1.0 if row == rows[-1] else 0
                elif model == AttributionModel.LINEAR:
                    weight = 1.0 / len(rows) if rows else 0
                elif model == AttributionModel.TIME_DECAY:
                    weight = 1.0 / len(rows) if rows else 0
                elif model == AttributionModel.POSITION_BASED:
                    if len(rows) == 1:
                        weight = 1.0
                    elif row == rows[0]:
                        weight = 0.4
                    elif row == rows[-1]:
                        weight = 0.4
                    else:
                        weight = 0.2 / (len(rows) - 2) if len(rows) > 2 else 0
                elif model == AttributionModel.SHAPLEY:
                    weight = 1.0 / len(rows) if rows else 0
                elif model == AttributionModel.MARKOV:
                    weight = 1.0 / len(rows) if rows else 0
                else:
                    weight = 0

                attribution_by_model[channel] = {
                    "conversions": conversions,
                    "revenue": revenue,
                    "weight": round(weight, 4),
                    "attributed_revenue": round(revenue * weight, 2)
                }

        return {
            "model": model,
            "total_conversions": sum(row.get('conversions', 0) for row in rows),
            "total_revenue": round(total_revenue, 2),
            "channels": len(rows),
            "attribution": attribution_by_model
        }

    def compare_models(self, start_date: str = None, end_date: str = None) -> Dict:
        """对比不同归因模型的结果"""
        models = [
            AttributionModel.FIRST_TOUCH,
            AttributionModel.LAST_TOUCH,
            AttributionModel.LINEAR,
            AttributionModel.TIME_DECAY,
            AttributionModel.POSITION_BASED,
            AttributionModel.SHAPLEY,
            AttributionModel.MARKOV,
        ]

        comparison = {}
        for model in models:
            try:
                comparison[model] = self.get_overall_attribution(model, start_date, end_date)
            except Exception as e:
                logger.warning(f"Model {model} comparison failed: {e}")
                comparison[model] = {"error": str(e)}

        return {
            "comparison": comparison,
            "models_compared": len(models),
            "start_date": start_date,
            "end_date": end_date
        }

    def save_attribution_results(self, model: str, attribution_data: Dict, metadata: dict = None) -> str:
        """保存归因分析结果到数据库"""
        result_id = f"attr_{uuid.uuid4().hex[:12]}"
        calculated_at = datetime.utcnow().isoformat()
        metadata_json = json.dumps(metadata) if metadata else None

        conn = self._get_conn()

        for channel, data in attribution_data.get('attribution', {}).items():
            conn.execute(
                """INSERT INTO attribution_results 
                   (id, model_type, channel, attributed_conversions, attributed_revenue, attribution_weight, calculated_at, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    f"{result_id}_{channel}",
                    model,
                    channel,
                    data.get('conversions', 0),
                    data.get('attributed_revenue', 0),
                    data.get('weight', 0),
                    calculated_at,
                    metadata_json
                )
            )

        conn.commit()
        logger.info(f"Saved attribution results: {result_id} for model {model}")
        return result_id

    def get_attribution_history(self, model: str = None, limit: int = 50) -> List[Dict]:
        """获取归因分析历史"""
        conn = self._get_conn()
        query = "SELECT * FROM attribution_results WHERE 1=1"
        params = []

        if model:
            query += " AND model_type = ?"
            params.append(model)

        query += " ORDER BY calculated_at DESC LIMIT ?"
        params.append(limit)

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        for row in rows:
            if row.get('metadata'):
                row['metadata'] = json.loads(row['metadata'])

        return rows

    def get_touchpoint_paths(self, start_date: str = None, end_date: str = None, limit: int = 100) -> List[Dict]:
        """获取用户触点路径（用于可视化）"""
        conn = self._get_conn()

        query = """
            SELECT DISTINCT user_id FROM touchpoints WHERE 1=1
        """
        params = []

        if start_date:
            query += " AND timestamp >= ?"
            params.append(start_date)
        if end_date:
            query += " AND timestamp <= ?"
            params.append(end_date)

        query += " LIMIT ?"
        params.append(limit)

        cursor = conn.execute(query, params)
        user_ids = [row[0] for row in cursor.fetchall()]

        paths = []
        for user_id in user_ids:
            touchpoints = self.get_user_touchpoints(user_id, start_date, end_date)
            conversions = self.get_user_conversions(user_id, start_date, end_date)

            if touchpoints:
                paths.append({
                    "user_id": user_id,
                    "touchpoints": touchpoints,
                    "conversions": conversions,
                    "path_length": len(touchpoints),
                    "has_conversion": len(conversions) > 0
                })

        return paths

    def get_channel_performance(self, start_date: str = None, end_date: str = None) -> Dict:
        """获取渠道表现分析"""
        conn = self._get_conn()

        query = """
            SELECT 
                tp.channel,
                COUNT(DISTINCT tp.id) as touchpoints,
                COUNT(DISTINCT tp.campaign_id) as campaigns,
                SUM(tp.cost) as total_cost,
                COUNT(DISTINCT CASE WHEN ce.id IS NOT NULL THEN tp.user_id END) as converting_users,
                SUM(ce.value) as attributed_revenue
            FROM touchpoints tp
            LEFT JOIN conversion_events ce ON tp.user_id = ce.user_id
            WHERE 1=1
        """
        params = []

        if start_date:
            query += " AND tp.timestamp >= ?"
            params.append(start_date)
        if end_date:
            query += " AND tp.timestamp <= ?"
            params.append(end_date)

        query += " GROUP BY tp.channel"

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        rows = [dict(zip(columns, row)) for row in cursor.fetchall()]

        performance = {}
        for row in rows:
            channel = row.get('channel', 'unknown')
            revenue = row.get('attributed_revenue', 0) or 0
            cost = row.get('total_cost', 0) or 0

            performance[channel] = {
                "touchpoints": row.get('touchpoints', 0),
                "campaigns": row.get('campaigns', 0),
                "total_cost": round(cost, 2),
                "converting_users": row.get('converting_users', 0),
                "attributed_revenue": round(revenue, 2),
                "roi": round((revenue - cost) / cost * 100, 2) if cost > 0 else 0
            }

        return performance


attribution_service = AttributionService()
