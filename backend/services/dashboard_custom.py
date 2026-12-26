import json
import time
from loguru import logger
from models.database import database


class DashboardCustomizer:

    def __init__(self):
        self._ensure_table()

    def _ensure_table(self):
        conn = database._get_conn()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS dashboard_layouts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                layout_name TEXT DEFAULT 'default',
                widgets TEXT NOT NULL,
                time_range TEXT DEFAULT '7d',
                is_default INTEGER DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dashboard_layouts_user ON dashboard_layouts(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_dashboard_layouts_user_name ON dashboard_layouts(user_id, layout_name)")
        conn.commit()
        logger.info("DashboardCustomizer table ensured")

    def save_layout(self, user_id: str, layout_name: str, widgets: list, time_range: str = "7d") -> int:
        conn = database._get_conn()
        now = time.time()
        widgets_json = json.dumps(widgets) if isinstance(widgets, list) else widgets

        cursor = conn.execute(
            "SELECT id FROM dashboard_layouts WHERE user_id = ? AND layout_name = ?",
            (user_id, layout_name)
        )
        existing = cursor.fetchone()

        if existing:
            conn.execute(
                """UPDATE dashboard_layouts
                   SET widgets = ?, time_range = ?, updated_at = ?
                   WHERE id = ?""",
                (widgets_json, time_range, now, existing[0])
            )
            conn.commit()
            logger.info(f"Updated layout '{layout_name}' for user {user_id}")
            return existing[0]
        else:
            cursor = conn.execute(
                """INSERT INTO dashboard_layouts (user_id, layout_name, widgets, time_range, is_default, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 0, ?, ?)""",
                (user_id, layout_name, widgets_json, time_range, now, now)
            )
            conn.commit()
            logger.info(f"Created layout '{layout_name}' for user {user_id}")
            return cursor.lastrowid

    def get_layout(self, user_id: str, layout_name: str = "default") -> dict:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, user_id, layout_name, widgets, time_range, is_default, created_at, updated_at "
            "FROM dashboard_layouts WHERE user_id = ? AND layout_name = ?",
            (user_id, layout_name)
        )
        row = cursor.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "user_id": row[1],
            "layout_name": row[2],
            "widgets": json.loads(row[3]),
            "time_range": row[4],
            "is_default": row[5],
            "created_at": row[6],
            "updated_at": row[7],
        }

    def list_layouts(self, user_id: str) -> list[dict]:
        conn = database._get_conn()
        cursor = conn.execute(
            "SELECT id, user_id, layout_name, widgets, time_range, is_default, created_at, updated_at "
            "FROM dashboard_layouts WHERE user_id = ? ORDER BY is_default DESC, updated_at DESC",
            (user_id,)
        )
        results = []
        for row in cursor.fetchall():
            results.append({
                "id": row[0],
                "user_id": row[1],
                "layout_name": row[2],
                "widgets": json.loads(row[3]),
                "time_range": row[4],
                "is_default": row[5],
                "created_at": row[6],
                "updated_at": row[7],
            })
        return results

    def delete_layout(self, user_id: str, layout_name: str):
        conn = database._get_conn()
        conn.execute(
            "DELETE FROM dashboard_layouts WHERE user_id = ? AND layout_name = ?",
            (user_id, layout_name)
        )
        conn.commit()
        logger.info(f"Deleted layout '{layout_name}' for user {user_id}")

    def set_default_layout(self, user_id: str, layout_name: str):
        conn = database._get_conn()
        conn.execute(
            "UPDATE dashboard_layouts SET is_default = 0 WHERE user_id = ?",
            (user_id,)
        )
        conn.execute(
            "UPDATE dashboard_layouts SET is_default = 1, updated_at = ? WHERE user_id = ? AND layout_name = ?",
            (time.time(), user_id, layout_name)
        )
        conn.commit()
        logger.info(f"Set default layout '{layout_name}' for user {user_id}")

    def _parse_time_range(self, time_range: str) -> tuple[float, float]:
        now = time.time()
        units = {"d": 86400, "h": 3600, "w": 604800, "m": 2592000}
        try:
            value = int(time_range[:-1])
            unit = time_range[-1]
            seconds = value * units.get(unit, 86400)
        except (ValueError, IndexError):
            seconds = 7 * 86400
        return now - seconds, now

    def get_widget_data(self, widget_type: str, config: dict, time_range: str) -> dict:
        start_ts, end_ts = self._parse_time_range(time_range)
        try:
            if widget_type == "kpi_card":
                return self._get_kpi_card_data(config, start_ts, end_ts)
            elif widget_type == "chart":
                return self._get_chart_data(config, start_ts, end_ts)
            elif widget_type == "table":
                return self._get_table_data(config, start_ts, end_ts)
            elif widget_type == "list":
                return self._get_list_data(config, start_ts, end_ts)
            elif widget_type == "alert_feed":
                return self._get_alert_feed_data(config, start_ts, end_ts)
            elif widget_type == "trend_sparkline":
                return self._get_trend_sparkline_data(config, start_ts, end_ts)
            else:
                return {"error": f"Unknown widget type: {widget_type}"}
        except Exception as e:
            logger.error(f"get_widget_data failed for {widget_type}: {e}")
            return {"error": str(e)}

    def _get_kpi_card_data(self, config: dict, start_ts: float, end_ts: float) -> dict:
        conn = database._get_conn()
        metric = config.get("metric", "revenue")

        if metric == "revenue":
            cursor = conn.execute(
                "SELECT COALESCE(SUM(revenue), 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch')",
                (start_ts, end_ts)
            )
            value = cursor.fetchone()[0]
            prev_start = start_ts - (end_ts - start_ts)
            cursor = conn.execute(
                "SELECT COALESCE(SUM(revenue), 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date < datetime(?, 'unixepoch')",
                (prev_start, start_ts)
            )
            prev_value = cursor.fetchone()[0]
            change = ((value - prev_value) / prev_value * 100) if prev_value else 0
            return {"metric": "revenue", "value": round(value, 2), "trend": round(change, 1), "unit": "$"}

        elif metric == "orders":
            cursor = conn.execute(
                "SELECT COUNT(*) FROM purchase_orders WHERE created_at >= datetime(?, 'unixepoch') AND created_at <= datetime(?, 'unixepoch')",
                (start_ts, end_ts)
            )
            value = cursor.fetchone()[0]
            prev_start = start_ts - (end_ts - start_ts)
            cursor = conn.execute(
                "SELECT COUNT(*) FROM purchase_orders WHERE created_at >= datetime(?, 'unixepoch') AND created_at < datetime(?, 'unixepoch')",
                (prev_start, start_ts)
            )
            prev_value = cursor.fetchone()[0]
            change = ((value - prev_value) / prev_value * 100) if prev_value else 0
            return {"metric": "orders", "value": value, "trend": round(change, 1), "unit": ""}

        elif metric == "conversion_rate":
            cursor = conn.execute(
                "SELECT COALESCE(SUM(clicks), 0), COALESCE(SUM(conversions), 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch')",
                (start_ts, end_ts)
            )
            row = cursor.fetchone()
            clicks, conversions = row[0], row[1]
            rate = (conversions / clicks * 100) if clicks else 0
            return {"metric": "conversion_rate", "value": round(rate, 2), "trend": 0, "unit": "%"}

        elif metric == "ad_spend":
            cursor = conn.execute(
                "SELECT COALESCE(SUM(spend), 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch')",
                (start_ts, end_ts)
            )
            value = cursor.fetchone()[0]
            return {"metric": "ad_spend", "value": round(value, 2), "trend": 0, "unit": "$"}

        elif metric == "acos":
            cursor = conn.execute(
                "SELECT COALESCE(AVG(acos), 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch')",
                (start_ts, end_ts)
            )
            value = cursor.fetchone()[0]
            return {"metric": "acos", "value": round(value, 2), "trend": 0, "unit": "%"}

        elif metric == "roas":
            cursor = conn.execute(
                "SELECT COALESCE(AVG(roas), 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch')",
                (start_ts, end_ts)
            )
            value = cursor.fetchone()[0]
            return {"metric": "roas", "value": round(value, 2), "trend": 0, "unit": "x"}

        else:
            return {"metric": metric, "value": 0, "trend": 0, "unit": ""}

    def _get_chart_data(self, config: dict, start_ts: float, end_ts: float) -> dict:
        conn = database._get_conn()
        chart_type = config.get("chart_type", "ad_spend")

        if chart_type == "ad_spend":
            cursor = conn.execute(
                "SELECT date, SUM(spend) as total_spend FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch') GROUP BY date ORDER BY date",
                (start_ts, end_ts)
            )
            data = [{"date": row[0], "value": round(row[1], 2)} for row in cursor.fetchall()]
            return {"chart_type": "ad_spend", "data": data, "x_key": "date", "y_key": "value"}

        elif chart_type == "revenue":
            cursor = conn.execute(
                "SELECT date, SUM(revenue) as total_revenue FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch') GROUP BY date ORDER BY date",
                (start_ts, end_ts)
            )
            data = [{"date": row[0], "value": round(row[1], 2)} for row in cursor.fetchall()]
            return {"chart_type": "revenue", "data": data, "x_key": "date", "y_key": "value"}

        elif chart_type == "conversions":
            cursor = conn.execute(
                "SELECT date, SUM(conversions) as total_conversions FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch') GROUP BY date ORDER BY date",
                (start_ts, end_ts)
            )
            data = [{"date": row[0], "value": row[1]} for row in cursor.fetchall()]
            return {"chart_type": "conversions", "data": data, "x_key": "date", "y_key": "value"}

        elif chart_type == "impressions_clicks":
            cursor = conn.execute(
                "SELECT date, SUM(impressions) as total_impressions, SUM(clicks) as total_clicks FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch') GROUP BY date ORDER BY date",
                (start_ts, end_ts)
            )
            data = [{"date": row[0], "impressions": row[1], "clicks": row[2]} for row in cursor.fetchall()]
            return {"chart_type": "impressions_clicks", "data": data, "x_key": "date", "y_keys": ["impressions", "clicks"]}

        else:
            return {"chart_type": chart_type, "data": [], "x_key": "date", "y_key": "value"}

    def _get_table_data(self, config: dict, start_ts: float, end_ts: float) -> dict:
        conn = database._get_conn()
        table_type = config.get("table_type", "top_products")
        limit = config.get("limit", 10)

        if table_type == "top_products":
            cursor = conn.execute(
                "SELECT product_id, name, price, sales_trend, profit_margin, rating, reviews_count FROM products ORDER BY rating DESC LIMIT ?",
                (limit,)
            )
            columns = ["product_id", "name", "price", "sales_trend", "profit_margin", "rating", "reviews_count"]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return {"table_type": "top_products", "columns": columns, "rows": rows}

        elif table_type == "recent_orders":
            cursor = conn.execute(
                "SELECT order_id, product_id, product_name, quantity, status, total_cost, created_at FROM purchase_orders ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
            columns = ["order_id", "product_id", "product_name", "quantity", "status", "total_cost", "created_at"]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return {"table_type": "recent_orders", "columns": columns, "rows": rows}

        elif table_type == "ad_campaigns":
            cursor = conn.execute(
                "SELECT campaign_id, name, platform, budget, status FROM ad_campaigns ORDER BY budget DESC LIMIT ?",
                (limit,)
            )
            columns = ["campaign_id", "name", "platform", "budget", "status"]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return {"table_type": "ad_campaigns", "columns": columns, "rows": rows}

        elif table_type == "inventory_status":
            cursor = conn.execute(
                "SELECT product_id, product_name, quantity, reorder_point, status, warehouse FROM inventory ORDER BY quantity ASC LIMIT ?",
                (limit,)
            )
            columns = ["product_id", "product_name", "quantity", "reorder_point", "status", "warehouse"]
            rows = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return {"table_type": "inventory_status", "columns": columns, "rows": rows}

        else:
            return {"table_type": table_type, "columns": [], "rows": []}

    def _get_list_data(self, config: dict, start_ts: float, end_ts: float) -> dict:
        conn = database._get_conn()
        list_type = config.get("list_type", "recent_alerts")
        limit = config.get("limit", 10)

        if list_type == "recent_alerts":
            cursor = conn.execute(
                "SELECT id, event_type, source, data_json, created_at FROM event_history ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
            items = []
            for row in cursor.fetchall():
                items.append({
                    "id": row[0],
                    "event_type": row[1],
                    "source": row[2],
                    "data": json.loads(row[3]) if row[3] else {},
                    "created_at": row[4],
                })
            return {"list_type": "recent_alerts", "items": items}

        elif list_type == "pending_tasks":
            cursor = conn.execute(
                "SELECT id, agent, action_type, description, risk_level, created_at FROM approval_requests WHERE status = 'pending' ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
            items = []
            for row in cursor.fetchall():
                items.append({
                    "id": row[0],
                    "agent": row[1],
                    "action_type": row[2],
                    "description": row[3],
                    "risk_level": row[4],
                    "created_at": row[5],
                })
            return {"list_type": "pending_tasks", "items": items}

        elif list_type == "low_stock":
            cursor = conn.execute(
                "SELECT product_id, product_name, quantity, reorder_point, status FROM inventory WHERE quantity <= reorder_point ORDER BY quantity ASC LIMIT ?",
                (limit,)
            )
            items = []
            for row in cursor.fetchall():
                items.append({
                    "product_id": row[0],
                    "product_name": row[1],
                    "quantity": row[2],
                    "reorder_point": row[3],
                    "status": row[4],
                })
            return {"list_type": "low_stock", "items": items}

        else:
            return {"list_type": list_type, "items": []}

    def _get_alert_feed_data(self, config: dict, start_ts: float, end_ts: float) -> dict:
        conn = database._get_conn()
        limit = config.get("limit", 20)
        cursor = conn.execute(
            "SELECT id, event_type, source, data_json, created_at FROM event_history WHERE created_at >= ? AND created_at <= ? ORDER BY created_at DESC LIMIT ?",
            (start_ts, end_ts, limit)
        )
        alerts = []
        for row in cursor.fetchall():
            alerts.append({
                "id": row[0],
                "event_type": row[1],
                "source": row[2],
                "data": json.loads(row[3]) if row[3] else {},
                "created_at": row[4],
            })
        return {"alerts": alerts, "total": len(alerts)}

    def _get_trend_sparkline_data(self, config: dict, start_ts: float, end_ts: float) -> dict:
        conn = database._get_conn()
        metric = config.get("metric", "revenue")

        if metric in ("revenue", "spend", "conversions", "clicks", "impressions"):
            cursor = conn.execute(
                f"SELECT date, SUM({metric}) as total FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch') GROUP BY date ORDER BY date",
                (start_ts, end_ts)
            )
            points = [round(row[1], 2) if row[1] else 0 for row in cursor.fetchall()]
        else:
            points = []

        return {"metric": metric, "points": points}

    def get_dashboard_data(self, user_id: str, time_range: str = "7d") -> dict:
        layouts = self.list_layouts(user_id)
        default_layout = None
        for layout in layouts:
            if layout.get("is_default"):
                default_layout = layout
                break
        if not default_layout and layouts:
            default_layout = layouts[0]

        if not default_layout:
            return {
                "layout": None,
                "widgets_data": {},
                "message": "No layout found for user",
            }

        widgets_data = {}
        for widget in default_layout.get("widgets", []):
            widget_id = widget.get("id")
            widget_type = widget.get("type")
            widget_config = widget.get("config", {})
            if widget_id and widget_type:
                widgets_data[widget_id] = self.get_widget_data(widget_type, widget_config, time_range)

        return {
            "layout": default_layout,
            "widgets_data": widgets_data,
        }

    def get_comparison_data(self, metric: str, time_range: str) -> dict:
        start_ts, end_ts = self._parse_time_range(time_range)
        period_length = end_ts - start_ts
        prev_start = start_ts - period_length
        conn = database._get_conn()

        metric_map = {
            "revenue": "SUM(revenue)",
            "spend": "SUM(spend)",
            "conversions": "SUM(conversions)",
            "clicks": "SUM(clicks)",
            "impressions": "SUM(impressions)",
            "acos": "AVG(acos)",
            "roas": "AVG(roas)",
            "ctr": "AVG(ctr)",
        }

        agg = metric_map.get(metric, f"SUM({metric})")

        cursor = conn.execute(
            f"SELECT COALESCE({agg}, 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date <= datetime(?, 'unixepoch')",
            (start_ts, end_ts)
        )
        current = cursor.fetchone()[0]

        cursor = conn.execute(
            f"SELECT COALESCE({agg}, 0) FROM ad_metrics WHERE date >= datetime(?, 'unixepoch') AND date < datetime(?, 'unixepoch')",
            (prev_start, start_ts)
        )
        previous = cursor.fetchone()[0]

        change_percent = ((current - previous) / previous * 100) if previous else 0

        return {
            "current": {"value": round(current, 2), "period_start": start_ts, "period_end": end_ts},
            "previous": {"value": round(previous, 2), "period_start": prev_start, "period_end": start_ts},
            "change_percent": round(change_percent, 1),
        }


dashboard_customizer = DashboardCustomizer()
