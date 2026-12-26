import csv
import io
import json
import time
from datetime import datetime, timedelta
from loguru import logger
from models.database import database, DatabaseManager
from models.database import vector_store
from utils.llm_client import get_llm_no_stream


class DataExporter:

    def __init__(self):
        self._mgr = DatabaseManager()

    def _get_conn(self):
        return self._mgr._get_conn()

    def export_csv(self, data: list[dict], filename: str) -> str:
        if not data:
            return ""
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=data[0].keys())
        writer.writeheader()
        writer.writerows(data)
        content = output.getvalue()
        output.close()
        return content

    def export_json(self, data: list[dict], filename: str) -> str:
        return json.dumps(data, ensure_ascii=False, indent=2, default=str)

    def _format_output(self, data: list[dict], filename: str, format: str) -> str:
        if format == "csv":
            return self.export_csv(data, filename)
        return self.export_json(data, filename)

    def export_products(self, format: str = "csv", platform: str = "all", category: str = "all") -> str:
        conn = self._get_conn()
        query = "SELECT * FROM products WHERE 1=1"
        params = []
        if platform != "all":
            query += " AND platform = ?"
            params.append(platform)
        if category != "all":
            query += " AND category = ?"
            params.append(category)
        query += " ORDER BY created_at DESC"
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        logger.info(f"Exporting {len(data)} products, format={format}")
        return self._format_output(data, "products", format)

    def export_orders(self, format: str = "csv", platform: str = "all", status: str = "all", days: int = 30) -> str:
        conn = self._get_conn()
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        query = "SELECT * FROM purchase_orders WHERE created_at >= ?"
        params = [cutoff]
        if status != "all":
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY created_at DESC"
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        logger.info(f"Exporting {len(data)} orders, format={format}, days={days}")
        return self._format_output(data, "orders", format)

    def export_reviews(self, format: str = "csv", platform: str = "all", sentiment: str = "all", days: int = 30) -> str:
        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
        data = vector_store.get_comments(platform=platform, sentiment=sentiment, limit=10000)
        filtered = []
        for item in data:
            ts = item.get("timestamp", item.get("created_at", ""))
            if ts and ts >= cutoff:
                filtered.append(item)
            elif not ts:
                filtered.append(item)
        logger.info(f"Exporting {len(filtered)} reviews, format={format}, days={days}")
        return self._format_output(filtered, "reviews", format)

    def export_ads(self, format: str = "csv", platform: str = "all", days: int = 30) -> str:
        conn = self._get_conn()
        cutoff = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
        query = """
            SELECT ac.campaign_id, ac.name, ac.platform, ac.budget, ac.status,
                   ac.start_date, ac.end_date, ac.created_at,
                   am.date, am.impressions, am.clicks, am.spend,
                   am.conversions, am.revenue, am.acos, am.roas, am.ctr
            FROM ad_campaigns ac
            LEFT JOIN ad_metrics am ON ac.campaign_id = am.campaign_id
            WHERE 1=1
        """
        params = []
        if platform != "all":
            query += " AND ac.platform = ?"
            params.append(platform)
        query += " AND (am.date IS NULL OR am.date >= ?)"
        params.append(cutoff)
        query += " ORDER BY ac.created_at DESC, am.date DESC"
        cursor = conn.execute(query, params)
        columns = [desc[0] for desc in cursor.description]
        data = [dict(zip(columns, row)) for row in cursor.fetchall()]
        logger.info(f"Exporting {len(data)} ad records, format={format}, days={days}")
        return self._format_output(data, "ads", format)

    def export_knowledge_base(self, format: str = "csv") -> str:
        from services.knowledge_base import _get_kb
        kb = _get_kb()
        data = kb.get_all_documents()
        for item in data:
            if isinstance(item.get("tags"), list):
                item["tags"] = json.dumps(item["tags"], ensure_ascii=False)
        logger.info(f"Exporting {len(data)} knowledge base docs, format={format}")
        return self._format_output(data, "knowledge_base", format)

    def export_dashboard_summary(self, format: str = "json", days: int = 7) -> str:
        conn = self._get_conn()
        cutoff = time.time() - days * 86400

        cursor = conn.execute("SELECT COUNT(*) FROM products")
        total_products = cursor.fetchone()[0]

        cursor = conn.execute("SELECT COUNT(*) FROM ad_campaigns WHERE status = 'active'")
        active_campaigns = cursor.fetchone()[0]

        cursor = conn.execute("SELECT AVG(acos) FROM ad_metrics WHERE acos > 0")
        avg_acos = cursor.fetchone()[0] or 0

        cursor = conn.execute("SELECT AVG(roas) FROM ad_metrics WHERE roas > 0")
        avg_roas = cursor.fetchone()[0] or 0

        cursor = conn.execute("SELECT COUNT(*) FROM inventory WHERE quantity <= reorder_point")
        low_stock = cursor.fetchone()[0]

        cursor = conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE status = 'pending'")
        pending_orders = cursor.fetchone()[0]

        comments = vector_store.get_comments(limit=10000)
        total_comments = len(comments)
        negative_comments = sum(1 for c in comments if c.get("sentiment") == "negative")
        pending_comments = sum(1 for c in comments if not c.get("replied", False))

        summary = {
            "generated_at": datetime.utcnow().isoformat(),
            "period_days": days,
            "products": {"total": total_products},
            "ads": {
                "active_campaigns": active_campaigns,
                "avg_acos": round(avg_acos, 2),
                "avg_roas": round(avg_roas, 2),
            },
            "inventory": {
                "low_stock_count": low_stock,
            },
            "orders": {
                "pending_count": pending_orders,
            },
            "comments": {
                "total": total_comments,
                "negative": negative_comments,
                "pending_reply": pending_comments,
            },
        }

        logger.info(f"Exporting dashboard summary, format={format}, days={days}")
        if format == "csv":
            return self.export_csv([summary], "dashboard_summary")
        return self.export_json(summary, "dashboard_summary")

    def generate_report(self, report_type: str, format: str = "json", days: int = 7) -> str:
        report_data = self._aggregate_report_data(report_type, days)
        narrative = self._generate_narrative(report_type, report_data, days)
        report = {
            "report_type": report_type,
            "period_days": days,
            "generated_at": datetime.utcnow().isoformat(),
            "data": report_data,
            "narrative": narrative,
        }
        logger.info(f"Generated {report_type} report, format={format}, days={days}")
        if format == "csv":
            flat = self._flatten_report(report)
            return self.export_csv(flat, f"{report_type}_report")
        return self.export_json(report, f"{report_type}_report")

    def _aggregate_report_data(self, report_type: str, days: int) -> dict:
        conn = self._get_conn()
        cutoff_dt = (datetime.utcnow() - timedelta(days=days)).isoformat()
        cutoff_ts = time.time() - days * 86400

        if report_type == "daily":
            cursor = conn.execute("SELECT COUNT(*) FROM ad_campaigns WHERE created_at >= ?", (cutoff_dt,))
            new_campaigns = cursor.fetchone()[0]
            cursor = conn.execute("SELECT SUM(spend), SUM(revenue), SUM(impressions), SUM(clicks) FROM ad_metrics WHERE date >= ?", (cutoff_dt[:10],))
            row = cursor.fetchone()
            ad_spend = row[0] or 0
            ad_revenue = row[1] or 0
            ad_impressions = row[2] or 0
            ad_clicks = row[3] or 0
            comments = vector_store.get_comments(limit=10000)
            recent_comments = [c for c in comments if c.get("timestamp", c.get("created_at", "")) >= cutoff_dt]
            return {
                "new_campaigns": new_campaigns,
                "ad_spend": round(ad_spend, 2),
                "ad_revenue": round(ad_revenue, 2),
                "ad_impressions": ad_impressions,
                "ad_clicks": ad_clicks,
                "comments_received": len(recent_comments),
                "negative_comments": sum(1 for c in recent_comments if c.get("sentiment") == "negative"),
            }

        elif report_type == "weekly":
            cursor = conn.execute("SELECT COUNT(*) FROM products")
            total_products = cursor.fetchone()[0]
            cursor = conn.execute("SELECT AVG(profit_margin) FROM products WHERE profit_margin > 0")
            avg_margin = cursor.fetchone()[0] or 0
            cursor = conn.execute("SELECT SUM(spend), SUM(revenue) FROM ad_metrics WHERE date >= ?", (cutoff_dt[:10],))
            row = cursor.fetchone()
            cursor = conn.execute("SELECT COUNT(*) FROM purchase_orders WHERE created_at >= ?", (cutoff_dt,))
            new_orders = cursor.fetchone()[0]
            cursor = conn.execute("SELECT COUNT(*) FROM inventory WHERE quantity <= reorder_point")
            low_stock = cursor.fetchone()[0]
            return {
                "total_products": total_products,
                "avg_profit_margin": round(avg_margin, 2),
                "ad_spend": round(row[0] or 0, 2),
                "ad_revenue": round(row[1] or 0, 2),
                "new_orders": new_orders,
                "low_stock_items": low_stock,
            }

        elif report_type == "competitor":
            cursor = conn.execute("SELECT * FROM competitor_analysis ORDER BY analysis_date DESC LIMIT 100")
            columns = [desc[0] for desc in cursor.description]
            competitors = [dict(zip(columns, row)) for row in cursor.fetchall()]
            cursor = conn.execute("SELECT * FROM trend_data ORDER BY recorded_at DESC LIMIT 50")
            columns = [desc[0] for desc in cursor.description]
            trends = [dict(zip(columns, row)) for row in cursor.fetchall()]
            return {
                "competitor_count": len(competitors),
                "competitors": competitors[:20],
                "trends": trends[:10],
            }

        elif report_type == "attribution":
            cursor = conn.execute("SELECT * FROM attribution_results ORDER BY calculated_at DESC LIMIT 100")
            columns = [desc[0] for desc in cursor.description]
            attributions = [dict(zip(columns, row)) for row in cursor.fetchall()]
            cursor = conn.execute("SELECT channel, COUNT(*), SUM(cost) FROM touchpoints GROUP BY channel")
            channel_stats = [{"channel": r[0], "touchpoints": r[1], "total_cost": r[2]} for r in cursor.fetchall()]
            return {
                "attribution_results": attributions[:20],
                "channel_stats": channel_stats,
            }

        elif report_type == "quality":
            cursor = conn.execute(
                "SELECT COUNT(*), AVG(auto_score) FROM quality_evaluations WHERE created_at >= ?",
                (cutoff_ts,),
            )
            row = cursor.fetchone()
            total_evals = row[0] or 0
            avg_score = round(row[1], 2) if row[1] else 0
            cursor = conn.execute(
                "SELECT agent_name, AVG(auto_score), COUNT(*) FROM quality_evaluations WHERE created_at >= ? AND agent_name IS NOT NULL GROUP BY agent_name",
                (cutoff_ts,),
            )
            by_agent = [{"agent": r[0], "avg_score": round(r[1], 2) if r[1] else 0, "count": r[2]} for r in cursor.fetchall()]
            cursor = conn.execute(
                "SELECT COUNT(*) FROM quality_evaluations WHERE created_at >= ? AND auto_score < 2.5",
                (cutoff_ts,),
            )
            low_quality = cursor.fetchone()[0]
            return {
                "total_evaluations": total_evals,
                "avg_score": avg_score,
                "low_quality_count": low_quality,
                "by_agent": by_agent,
            }

        return {}

    def _generate_narrative(self, report_type: str, data: dict, days: int) -> str:
        try:
            llm = get_llm_no_stream()
            data_str = json.dumps(data, ensure_ascii=False, default=str)[:3000]
            prompts = {
                "daily": f"你是一个跨境电商数据分析师。请根据以下{days}天的运营数据，生成一份简洁的日报摘要（200字以内），包含关键指标和行动建议：\n{data_str}",
                "weekly": f"你是一个跨境电商数据分析师。请根据以下{days}天的运营数据，生成一份周报摘要（300字以内），包含趋势分析和下周建议：\n{data_str}",
                "competitor": f"你是一个跨境电商竞争分析师。请根据以下竞品和趋势数据，生成一份竞争分析摘要（300字以内），包含市场洞察和建议：\n{data_str}",
                "attribution": f"你是一个跨境电商营销分析师。请根据以下归因分析数据，生成一份渠道归因摘要（300字以内），包含渠道效果评估和预算建议：\n{data_str}",
                "quality": f"你是一个AI质量评估专家。请根据以下质量评估数据，生成一份质量报告摘要（300字以内），包含质量趋势和改进建议：\n{data_str}",
            }
            prompt = prompts.get(report_type, f"请根据以下数据生成分析摘要：\n{data_str}")
            messages = [{"role": "user", "content": prompt}]
            result = llm.invoke(messages)
            narrative = result.content if hasattr(result, "content") else str(result)
            return narrative
        except Exception as e:
            logger.error(f"Failed to generate narrative: {e}")
            return f"报告生成失败：{str(e)[:100]}"

    def _flatten_report(self, report: dict) -> list[dict]:
        flat = [{"key": "report_type", "value": str(report.get("report_type", ""))}]
        flat.append({"key": "period_days", "value": str(report.get("period_days", ""))})
        flat.append({"key": "generated_at", "value": str(report.get("generated_at", ""))})
        flat.append({"key": "narrative", "value": str(report.get("narrative", ""))})
        data = report.get("data", {})
        for k, v in data.items():
            if isinstance(v, (list, dict)):
                flat.append({"key": k, "value": json.dumps(v, ensure_ascii=False, default=str)})
            else:
                flat.append({"key": k, "value": str(v)})
        return flat


data_exporter = DataExporter()
