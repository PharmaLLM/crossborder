import json
import logging
from datetime import datetime, timedelta
from models.database import DatabaseManager

logger = logging.getLogger(__name__)


class PriceMonitorService:
    def __init__(self):
        from models.database import DatabaseManager
        self.db = DatabaseManager()

    def record_price(self, product_id: str, platform: str, price: float,
                     competitor_price: float = None, source: str = "scraper") -> dict:
        conn = self.db._get_conn()

        last = conn.execute(
            "SELECT price, competitor_price FROM price_history "
            "WHERE product_id = ? AND platform = ? ORDER BY recorded_at DESC LIMIT 1",
            (product_id, platform)
        ).fetchone()

        price_change = None
        competitor_change = None

        if last:
            old_price = last[0]
            old_comp = last[1]
            if old_price and old_price > 0:
                price_change = round((price - old_price) / old_price * 100, 2)
            if competitor_price and old_comp and old_comp > 0:
                competitor_change = round((competitor_price - old_comp) / old_comp * 100, 2)

        conn.execute(
            "INSERT INTO price_history (product_id, platform, price, competitor_price, source) "
            "VALUES (?, ?, ?, ?, ?)",
            (product_id, platform, price, competitor_price, source)
        )
        conn.commit()

        return {
            "product_id": product_id,
            "platform": platform,
            "price": price,
            "competitor_price": competitor_price,
            "price_change_pct": price_change,
            "competitor_change_pct": competitor_change,
            "is_anomaly": abs(competitor_change or 0) > 10,
        }

    def get_price_trend(self, product_id: str, platform: str = "", days: int = 30) -> list[dict]:
        conn = self.db._get_conn()
        since = (datetime.now() - timedelta(days=days)).isoformat()

        query = "SELECT * FROM price_history WHERE product_id = ? AND recorded_at >= ?"
        params = [product_id, since]
        if platform:
            query += " AND platform = ?"
            params.append(platform)
        query += " ORDER BY recorded_at ASC"

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def detect_anomalies(self, threshold_pct: float = 10.0) -> list[dict]:
        conn = self.db._get_conn()

        since = (datetime.now() - timedelta(hours=24)).isoformat()

        cursor = conn.execute("""
            SELECT ph1.product_id, ph1.platform, ph1.competitor_price as new_price,
                   ph2.competitor_price as old_price,
                   ROUND((ph1.competitor_price - ph2.competitor_price) / ph2.competitor_price * 100, 2) as change_pct,
                   ph1.recorded_at
            FROM price_history ph1
            JOIN price_history ph2 ON ph1.product_id = ph2.product_id
                AND ph1.platform = ph2.platform
                AND ph2.recorded_at < ph1.recorded_at
            WHERE ph1.recorded_at >= ?
                AND ph2.id = (
                    SELECT MAX(id) FROM price_history
                    WHERE product_id = ph1.product_id AND platform = ph1.platform AND id < ph1.id
                )
                AND ph2.competitor_price > 0
                AND ABS((ph1.competitor_price - ph2.competitor_price) / ph2.competitor_price * 100) > ?
            ORDER BY ABS(change_pct) DESC
        """, (since, threshold_pct))

        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_price_comparison(self, platform: str = "") -> list[dict]:
        conn = self.db._get_conn()

        query = """
            SELECT p.product_id, p.name, p.platform, p.price as our_price,
                   ca.competitor_price, ca.competitor_name,
                   ROUND((p.price - ca.competitor_price) / ca.competitor_price * 100, 2) as price_diff_pct,
                   CASE
                       WHEN p.price > ca.competitor_price * 1.2 THEN 'overpriced'
                       WHEN p.price < ca.competitor_price * 0.8 THEN 'underpriced'
                       ELSE 'competitive'
                   END as price_status
            FROM products p
            LEFT JOIN competitor_analysis ca ON p.product_id = ca.product_id
            WHERE ca.competitor_price IS NOT NULL AND ca.competitor_price > 0
        """
        params = []
        if platform:
            query += " AND p.platform = ?"
            params.append(platform)

        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_alerts(self) -> list[dict]:
        anomalies = self.detect_anomalies(threshold_pct=5.0)
        alerts = []
        for a in anomalies:
            direction = "降价" if a["change_pct"] < 0 else "涨价"
            severity = "high" if abs(a["change_pct"]) > 15 else "medium"
            alerts.append({
                "type": f"competitor_{direction}",
                "product_id": a["product_id"],
                "platform": a["platform"],
                "old_price": a["old_price"],
                "new_price": a["new_price"],
                "change_pct": a["change_pct"],
                "severity": severity,
                "message": f"竞品{direction} {abs(a['change_pct'])}%: {a['old_price']} → {a['new_price']}",
                "timestamp": a["recorded_at"],
            })
        return alerts
