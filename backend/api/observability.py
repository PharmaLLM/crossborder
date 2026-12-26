from fastapi import APIRouter, Query
from services.observability import trace_collector
from utils.metrics import METRICS_REGISTRY

router = APIRouter(prefix="/api/observability", tags=["observability"])


@router.get("/metrics")
async def get_metrics():
    return {"success": True, "data": trace_collector.get_metrics()}


@router.get("/traces")
async def get_traces(limit: int = Query(default=20, le=100)):
    return {"success": True, "data": trace_collector.get_recent_traces(limit)}


@router.get("/agents")
async def get_agent_stats():
    return {"success": True, "data": trace_collector.get_agent_stats()}


def _collect_labeled_samples(metric_family):
    """从 metric family 收集带 label 的样本值,返回 {label_tuple: value}。"""
    samples = {}
    for sample in metric_family.samples:
        # 跳过 _sum / _count / _bucket 等 histogram 衍生样本
        if sample.name.endswith(("_sum", "_count", "_bucket")):
            continue
        key = tuple(sorted(sample.labels.items()))
        samples[key] = sample.value
    return samples


def _collect_histogram_samples(metric_family):
    """从 histogram metric family 收集 bucket / sum / count。"""
    buckets = []
    total_count = 0.0
    total_sum = 0.0
    for sample in metric_family.samples:
        if sample.name.endswith("_bucket"):
            le = sample.labels.get("le", "+Inf")
            buckets.append({"le": le, "count": int(sample.value)})
        elif sample.name.endswith("_count"):
            total_count = sample.value
        elif sample.name.endswith("_sum"):
            total_sum = sample.value
    return {
        "count": int(total_count),
        "sum": total_sum,
        "buckets": buckets,
    }


def _histogram_percentiles(hist_data, pcts=(0.5, 0.95, 0.99)):
    """从 histogram bucket 数据近似计算分位数(线性插值)。"""
    buckets = hist_data.get("buckets", [])
    total = hist_data.get("count", 0)
    if not buckets or total == 0:
        return {f"p{int(p * 100)}": 0.0 for p in pcts}
    # 按 le 升序排序(+Inf 放最后)
    def _le_key(b):
        le = b["le"]
        if le == "+Inf":
            return float("inf")
        try:
            return float(le)
        except (ValueError, TypeError):
            return float("inf")
    sorted_buckets = sorted(buckets, key=_le_key)
    result = {}
    for p in pcts:
        target = p * total
        prev_le = 0.0
        prev_count = 0
        found = False
        for b in sorted_buckets:
            le = _le_key(b)
            count = b["count"]
            if count >= target:
                if le == float("inf"):
                    result[f"p{int(p * 100)}"] = prev_le if prev_le > 0 else 0.0
                else:
                    # 线性插值
                    bucket_width = le - prev_le
                    bucket_count = count - prev_count
                    if bucket_count > 0:
                        offset = (target - prev_count) / bucket_count
                        result[f"p{int(p * 100)}"] = (prev_le + offset * bucket_width) * 1000  # 转 ms
                    else:
                        result[f"p{int(p * 100)}"] = le * 1000
                found = True
                break
            prev_le = le
            prev_count = count
        if not found:
            result[f"p{int(p * 100)}"] = 0.0
    return result


def collect_prometheus_metrics() -> dict:
    """从 prometheus_client registry 收集指标并转为结构化 JSON。

    供 /api/observability/prometheus 端点使用,避免前端解析 Prometheus text format。
    """
    llm_calls = {"total": 0, "by_agent": {}, "by_status": {}}
    tool_calls = {"total": 0, "by_tool": {}, "by_status": {}, "error_rate": 0.0}
    agent_executions = {"total": 0, "by_agent": {}}
    supervisor = {"subtasks_total": 0, "replans_total": 0, "replan_attempts": 0}
    http = {"requests_total": 0, "in_progress": 0, "error_rate": 0.0}
    llm_latency = {"p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "buckets": []}

    for metric_family in METRICS_REGISTRY.collect():
        name = metric_family.name

        if name == "llm_calls_total":
            samples = _collect_labeled_samples(metric_family)
            total = 0
            for labels_tuple, value in samples.items():
                labels = dict(labels_tuple)
                agent = labels.get("agent", "unknown")
                status = labels.get("status", "unknown")
                llm_calls["by_agent"][agent] = llm_calls["by_agent"].get(agent, 0) + int(value)
                llm_calls["by_status"][status] = llm_calls["by_status"].get(status, 0) + int(value)
                total += int(value)
            llm_calls["total"] = total

        elif name == "llm_call_duration_seconds":
            hist = _collect_histogram_samples(metric_family)
            pcts = _histogram_percentiles(hist)
            llm_latency["p50_ms"] = round(pcts.get("p50", 0.0), 2)
            llm_latency["p95_ms"] = round(pcts.get("p95", 0.0), 2)
            llm_latency["p99_ms"] = round(pcts.get("p99", 0.0), 2)
            llm_latency["buckets"] = hist.get("buckets", [])

        elif name == "tool_calls_total":
            samples = _collect_labeled_samples(metric_family)
            total = 0
            errors = 0
            for labels_tuple, value in samples.items():
                labels = dict(labels_tuple)
                tool = labels.get("tool_name", "unknown")
                status = labels.get("status", "unknown")
                tool_calls["by_tool"][tool] = tool_calls["by_tool"].get(tool, 0) + int(value)
                tool_calls["by_status"][status] = tool_calls["by_status"].get(status, 0) + int(value)
                total += int(value)
                if status == "error":
                    errors += int(value)
            tool_calls["total"] = total
            tool_calls["error_rate"] = round(errors / total * 100, 2) if total > 0 else 0.0

        elif name == "agent_executions_total":
            samples = _collect_labeled_samples(metric_family)
            total = 0
            agent_counts = {}
            for labels_tuple, value in samples.items():
                labels = dict(labels_tuple)
                agent = labels.get("agent_name", "unknown")
                agent_counts[agent] = agent_counts.get(agent, 0) + int(value)
                total += int(value)
            agent_executions["total"] = total
            for agent, count in agent_counts.items():
                agent_executions["by_agent"][agent] = {
                    "count": count,
                    "avg_duration_s": 0.0,  # 从 histogram 填充
                }

        elif name == "agent_execution_duration_seconds":
            # 按 agent 聚合 histogram,计算平均时长
            agent_hist = {}
            for sample in metric_family.samples:
                agent = sample.labels.get("agent_name", "unknown")
                if agent not in agent_hist:
                    agent_hist[agent] = {"count": 0.0, "sum": 0.0}
                if sample.name.endswith("_count"):
                    agent_hist[agent]["count"] = sample.value
                elif sample.name.endswith("_sum"):
                    agent_hist[agent]["sum"] = sample.value
            for agent, data in agent_hist.items():
                avg = data["sum"] / data["count"] if data["count"] > 0 else 0.0
                if agent in agent_executions["by_agent"]:
                    agent_executions["by_agent"][agent]["avg_duration_s"] = round(avg, 3)
                else:
                    agent_executions["by_agent"][agent] = {
                        "count": 0,
                        "avg_duration_s": round(avg, 3),
                    }

        elif name == "supervisor_subtasks_total":
            samples = _collect_labeled_samples(metric_family)
            total = 0
            for labels_tuple, value in samples.items():
                total += int(value)
            supervisor["subtasks_total"] = total

        elif name == "supervisor_replans_total":
            samples = _collect_labeled_samples(metric_family)
            total = 0
            for labels_tuple, value in samples.items():
                total += int(value)
            supervisor["replans_total"] = total

        elif name == "supervisor_replan_attempts":
            for sample in metric_family.samples:
                supervisor["replan_attempts"] = int(sample.value)

        elif name == "http_requests_total":
            samples = _collect_labeled_samples(metric_family)
            total = 0
            errors = 0
            for labels_tuple, value in samples.items():
                labels = dict(labels_tuple)
                sg = labels.get("status_group", "")
                total += int(value)
                if sg == "5xx":
                    errors += int(value)
            http["requests_total"] = total
            http["error_rate"] = round(errors / total * 100, 2) if total > 0 else 0.0

        elif name == "http_in_progress_requests":
            for sample in metric_family.samples:
                http["in_progress"] = int(sample.value)

    return {
        "llm_calls": llm_calls,
        "llm_latency": llm_latency,
        "tool_calls": tool_calls,
        "agent_executions": agent_executions,
        "supervisor": supervisor,
        "http": http,
    }


@router.get("/prometheus")
async def get_prometheus_metrics():
    """返回结构化的 Prometheus 指标(JSON),供前端 ObservabilityPage 消费。"""
    return {"success": True, "data": collect_prometheus_metrics()}


# ---------------------------------------------------------------------------
# F16: LLM 专用线程池状态监控
# ---------------------------------------------------------------------------
@router.get("/llm-pool")
async def get_llm_pool_status():
    """返回 LLM 专用 ThreadPoolExecutor 的实时状态。

    暴露字段:
      - max_workers:        线程池最大线程数
      - active_threads:     当前存活的工作线程数
      - idle_threads:       估算的空闲线程数
      - pending_tasks:      队列中等待执行的任务数
      - utilization:        线程池利用率(0-100,百分比)
      - thread_name_prefix: 线程名前缀(用于日志排查)
      - is_initialized:     线程池是否已初始化
    """
    try:
        from utils.llm_executor import _llm_executor

        if _llm_executor is None:
            return {
                "success": True,
                "data": {
                    "max_workers": 0,
                    "active_threads": 0,
                    "idle_threads": 0,
                    "pending_tasks": 0,
                    "utilization": 0.0,
                    "thread_name_prefix": "llm-worker",
                    "is_initialized": False,
                },
            }

        max_workers = getattr(_llm_executor, "_max_workers", 0)
        # _threads 是存活工作线程的 set
        threads = getattr(_llm_executor, "_threads", set())
        active_threads = len(threads)
        # _work_queue 是 SimpleQueue/Queue, qsize() 在大多数平台可用
        try:
            pending_tasks = int(_llm_executor._work_queue.qsize())
        except (NotImplementedError, AttributeError):
            pending_tasks = 0
        thread_name_prefix = getattr(_llm_executor, "_thread_name_prefix", "llm-worker")

        # 估算利用率:
        #   - 若有 pending_tasks, 说明所有 active_threads 都在忙(否则早就被消费了)
        #   - 若无 pending_tasks, 工作线程可能正在处理刚出队的任务,近似为 0 利用率
        if pending_tasks > 0:
            working = active_threads
        else:
            working = 0  # 队列空,保守估算为空闲
        idle_threads = max(0, active_threads - working)
        utilization = round(working / max_workers * 100, 2) if max_workers > 0 else 0.0

        return {
            "success": True,
            "data": {
                "max_workers": max_workers,
                "active_threads": active_threads,
                "idle_threads": idle_threads,
                "pending_tasks": pending_tasks,
                "utilization": utilization,
                "thread_name_prefix": thread_name_prefix,
                "is_initialized": True,
            },
        }
    except Exception as e:
        from loguru import logger
        logger.warning(f"Failed to collect LLM pool status: {e}")
        return {
            "success": False,
            "error": str(e),
            "data": {
                "max_workers": 0,
                "active_threads": 0,
                "idle_threads": 0,
                "pending_tasks": 0,
                "utilization": 0.0,
                "thread_name_prefix": "llm-worker",
                "is_initialized": False,
            },
        }
