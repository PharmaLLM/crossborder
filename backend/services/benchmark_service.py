"""v2.1.0 行业基准线服务:从业务数据聚合 + 对外查询 + 与本店数据对比。

设计原则:
- 三级类目 × 地域 × 时段 × 指标的基准线(文章原文启发)
- 每日由 scheduler 触发聚合任务(aggregate_daily),从 ad_metrics/orders/comments 计算
- 对外提供查询与对比 API,Agent 决策时可作为"好坏"参照

数据来源:
  - ad_metrics 表 → 按 category × region × time_bucket 聚合 ctr/cvr/acos/roas/cpc
  - orders 表 → 按 category × region 聚合 repeat_rate/avg_order_value
  - comments 表 → 按 category 聚合 positive_rate

注意:本系统作为单店部署,基准线来源是本店历史数据 + 任何导入的外部数据。
未来若接入行业数据源,只需向 industry_benchmarks 表 UPSERT 即可。
"""
import json
import sqlite3
import threading
import time
from typing import Optional
from loguru import logger

from services.memory_base import BaseMemoryStore


class BenchmarkService(BaseMemoryStore):
    """行业基准线服务:聚合、查询、对比。"""

    _table_name = "industry_benchmarks"
    # 表已在 models/database.py 中创建,ensure_table 为 no-op
    TABLE_SQL = ""
    _lock = threading.Lock()

    # ============================================================
    # 写入
    # ============================================================
    @classmethod
    def upsert_benchmark(cls, category_l3: str, region: str, time_bucket: str,
                         metric_name: str, p25: float, p50: float, p75: float, p90: float,
                         sample_size: int, source: str = "aggregated",
                         tenant_id: str = "default") -> bool:
        """UPSERT 一条基准线"""
        try:
            with cls.db_conn() as conn:
                conn.execute(
                    """INSERT OR REPLACE INTO industry_benchmarks
                       (tenant_id, category_l3, region, time_bucket, metric_name,
                        p25, p50, p75, p90, sample_size, source, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (tenant_id, category_l3, region, time_bucket, metric_name,
                     p25, p50, p75, p90, sample_size, source, time.time()),
                )
                conn.commit()
            return True
        except sqlite3.Error as e:
            logger.warning(f"[Benchmark] upsert failed: {e}")
            return False
        except Exception as e:
            logger.warning(f"[Benchmark] upsert unexpected: {e}")
            return False

    # ============================================================
    # 查询
    # ============================================================
    @classmethod
    def get_benchmark(cls, category_l3: str, metric_name: str,
                      region: str = "global", time_bucket: str = "monthly",
                      tenant_id: str = "default") -> Optional[dict]:
        """查询单条基准线"""
        return cls._query_one(
            """SELECT * FROM industry_benchmarks
               WHERE tenant_id = ? AND category_l3 = ? AND region = ?
                 AND time_bucket = ? AND metric_name = ?""",
            (tenant_id, category_l3, region, time_bucket, metric_name),
        )

    @classmethod
    def list_benchmarks(cls, category_l3: str = "", region: str = "",
                        metric_name: str = "", limit: int = 50,
                        tenant_id: str = "default") -> list[dict]:
        """列表查询(支持过滤)"""
        query = "SELECT * FROM industry_benchmarks WHERE tenant_id = ?"
        params: list = [tenant_id]
        if category_l3:
            query += " AND category_l3 = ?"
            params.append(category_l3)
        if region:
            query += " AND region = ?"
            params.append(region)
        if metric_name:
            query += " AND metric_name = ?"
            params.append(metric_name)
        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)
        return cls._query(query, tuple(params))

    @classmethod
    def compare_with_benchmark(cls, my_value: float, category_l3: str, metric_name: str,
                                region: str = "global", time_bucket: str = "monthly",
                                tenant_id: str = "default") -> dict:
        """本店数据与基准对比。

        Returns:
            {value, p25, p50, p75, p90, percentile_rank, verdict, sample_size}

            - percentile_rank: 本店值在基准分布中的位置(0-100),None 表示样本不足
            - verdict: "below_p25" / "below_median" / "above_median" / "above_p75" / "above_p90" / "no_data"
        """
        bench = cls.get_benchmark(category_l3, metric_name, region, time_bucket, tenant_id)
        if not bench or bench.get("sample_size", 0) < 30:
            return {
                "value": my_value,
                "p25": None, "p50": None, "p75": None, "p90": None,
                "percentile_rank": None,
                "verdict": "no_data",
                "sample_size": bench.get("sample_size", 0) if bench else 0,
            }

        p25 = bench["p25"]
        p50 = bench["p50"]
        p75 = bench["p75"]
        p90 = bench["p90"]

        # 简化分位排名:线性插值
        if my_value <= p25:
            rank = (my_value / p25 * 25) if p25 > 0 else 0
            verdict = "below_p25"
        elif my_value <= p50:
            rank = 25 + (my_value - p25) / (p50 - p25) * 25 if p50 > p25 else 25
            verdict = "below_median"
        elif my_value <= p75:
            rank = 50 + (my_value - p50) / (p75 - p50) * 25 if p75 > p50 else 50
            verdict = "above_median"
        elif my_value <= p90:
            rank = 75 + (my_value - p75) / (p90 - p75) * 15 if p90 > p75 else 75
            verdict = "above_p75"
        else:
            rank = 90 + min(10, (my_value - p90) / p90 * 10) if p90 > 0 else 90
            verdict = "above_p90"

        return {
            "value": my_value,
            "p25": p25, "p50": p50, "p75": p75, "p90": p90,
            "percentile_rank": round(rank, 1),
            "verdict": verdict,
            "sample_size": bench["sample_size"],
        }

    @classmethod
    def list_categories(cls, tenant_id: str = "default") -> list[str]:
        """列出所有有基准数据的类目"""
        rows = cls._query(
            "SELECT DISTINCT category_l3 FROM industry_benchmarks WHERE tenant_id = ? ORDER BY category_l3",
            (tenant_id,),
        )
        return [r["category_l3"] for r in rows]

    @classmethod
    def list_metrics(cls, category_l3: str = "", tenant_id: str = "default") -> list[str]:
        """列出所有指标"""
        if category_l3:
            rows = cls._query(
                "SELECT DISTINCT metric_name FROM industry_benchmarks WHERE tenant_id = ? AND category_l3 = ? ORDER BY metric_name",
                (tenant_id, category_l3),
            )
        else:
            rows = cls._query(
                "SELECT DISTINCT metric_name FROM industry_benchmarks WHERE tenant_id = ? ORDER BY metric_name",
                (tenant_id,),
            )
        return [r["metric_name"] for r in rows]

    # ============================================================
    # 聚合(每日定时任务)
    # ============================================================
    @classmethod
    async def aggregate_daily(cls, tenant_id: str = "default") -> dict:
        """每日聚合:从 ad_metrics 计算基准线,upsert 到表。

        简化版:按 platform 作为 region 代理(因为 ad_metrics 没有 region 字段),
        按 campaign 维度聚合,monthly time_bucket。

        Returns:
            {"aggregated_count": N, "categories": [...]}
        """
        import asyncio
        try:
            # 在线程池中执行同步 SQL 聚合,避免阻塞事件循环
            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                cls._aggregate_ad_metrics_sync,
                tenant_id,
            )
            return result
        except RuntimeError:
            # 无事件循环时直接同步执行
            return cls._aggregate_ad_metrics_sync(tenant_id)
        except Exception as e:
            logger.error(f"[Benchmark] aggregate_daily failed: {e}")
            return {"aggregated_count": 0, "error": str(e)}

    @classmethod
    def _aggregate_ad_metrics_sync(cls, tenant_id: str = "default") -> dict:
        """同步聚合 ad_metrics(在线程池中调用)。

        聚合逻辑:
          - JOIN ad_metrics + ad_campaigns 获取 campaign 的 platform
          - 按 platform × metric 计算 p25/p50/p75/p90
          - category_l3 用 'unknown'(ad_campaigns 无类目字段,简化处理)
          - time_bucket = 'monthly'
        """
        # 简化分位计算:用 SQL 排序后取位置
        metrics_to_aggregate = [
            ("ctr", "ctr"),
            ("acos", "acos"),
            ("roas", "roas"),
            ("cpc", "spend / NULLIF(clicks, 0)"),  # CPC = spend / clicks
        ]

        aggregated_count = 0
        categories_touched = set()

        try:
            with cls.db_conn() as conn:
                # 获取所有 platform
                cursor = conn.execute(
                    """SELECT DISTINCT COALESCE(c.platform, 'global') AS platform
                       FROM ad_metrics m
                       LEFT JOIN ad_campaigns c ON m.campaign_id = c.campaign_id
                       WHERE m.clicks > 0 OR m.impressions > 0"""
                )
                platforms = [r[0] for r in cursor.fetchall()]

                for platform in platforms:
                    for metric_name, metric_expr in metrics_to_aggregate:
                        # 取该 platform 下所有 campaign 的该指标值(非空)
                        cursor = conn.execute(
                            f"""SELECT {metric_expr} AS val
                                FROM ad_metrics m
                                LEFT JOIN ad_campaigns c ON m.campaign_id = c.campaign_id
                                WHERE COALESCE(c.platform, 'global') = ?
                                  AND {metric_expr} IS NOT NULL
                                  AND {metric_expr} > 0""",
                            (platform,),
                        )
                        values = sorted([r[0] for r in cursor.fetchall() if r[0] is not None and r[0] > 0])
                        n = len(values)
                        if n < 5:  # 样本不足,跳过
                            continue

                        # 计算分位数
                        def percentile(p: float) -> float:
                            k = (n - 1) * p
                            f = int(k)
                            c = k - f
                            if f + 1 < n:
                                return values[f] + c * (values[f + 1] - values[f])
                            return values[f]

                        p25 = percentile(0.25)
                        p50 = percentile(0.50)
                        p75 = percentile(0.75)
                        p90 = percentile(0.90)

                        # UPSERT(region = platform,category_l3 = 'unknown',time_bucket = 'monthly')
                        conn.execute(
                            """INSERT OR REPLACE INTO industry_benchmarks
                               (tenant_id, category_l3, region, time_bucket, metric_name,
                                p25, p50, p75, p90, sample_size, source, updated_at)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (tenant_id, "unknown", platform, "monthly", metric_name,
                             p25, p50, p75, p90, n, "aggregated", time.time()),
                        )
                        aggregated_count += 1
                        categories_touched.add("unknown")

                conn.commit()

            logger.info(f"[Benchmark] Aggregated {aggregated_count} benchmarks from ad_metrics")
            return {
                "aggregated_count": aggregated_count,
                "categories": list(categories_touched),
                "platforms": platforms,
            }
        except sqlite3.Error as e:
            logger.error(f"[Benchmark] _aggregate_ad_metrics_sync failed: {e}")
            return {"aggregated_count": 0, "error": str(e)}
        except Exception as e:
            logger.error(f"[Benchmark] _aggregate_ad_metrics_sync unexpected: {e}")
            return {"aggregated_count": 0, "error": str(e)}


benchmark_service = BenchmarkService()
