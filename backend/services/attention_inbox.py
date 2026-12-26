"""Read-only aggregation of the three operator intervention queues."""
import os


def attention_inbox(store, owner):
    items, errors, total = [], [], 0
    for status in ("waiting_approval", "verification_required"):
        total += store.count(owner, status)
        items.extend({"id": f"run:{r['id']}", "source": "task", "title": r["prompt"],
                      "status": status, "created_at": r["created_at"], "detail": r.get("error", ""),
                      "href": f"/tasks/{r['id']}"} for r in store.list(owner, 200, status=status))
    if owner == os.getenv("AGENT_LOCAL_OWNER", "local_user"):
        try:
            from services.approval import approval_engine
            from services.action_store import ActionStore
            total += approval_engine.count_requests("pending")
            items.extend({"id": f"approval:{r['id']}", "source": "approval", "title": r["description"],
                          "status": "waiting_approval", "created_at": r["created_at"],
                          "href": f"/approval?request={r['id']}"} for r in approval_engine.list_requests("pending", 200))
            receipts = ActionStore()
            offset = 0
            while True:
                approved = approval_engine.list_requests("approved", 200, offset)
                for r in approved:
                    receipt = receipts.get(f"approval:{r['id']}")
                    if not receipt or not receipt.get("ok"):
                        total += 1
                        items.append({"id": f"approval:{r['id']}", "source": "approval", "title": r["description"],
                                      "status": "verification_required", "created_at": r["created_at"],
                                      "detail": (receipt or {}).get("error", "已批准，尚未取得成功回执"),
                                      "href": f"/approval?request={r['id']}"})
                if len(approved) < 200:
                    break
                offset += 200
        except Exception:
            errors.append("历史审批加载失败，请到审批页重试")
        try:
            from services.workflow_engine import workflow_engine
            for status in ("waiting_approval", "verification_required", "paused"):
                workflows = workflow_engine.get_executions(status, 100000)
                total += len(workflows)
                items.extend({"id": f"workflow:{r['id']}", "source": "workflow", "title": r["name"],
                              "status": status, "created_at": r["created_at"], "detail": r.get("error", ""),
                              "href": f"/execution?tab=workflows&execution={r['id']}"} for r in workflows)
        except Exception:
            errors.append("工作流加载失败，请到执行页重试")
    items.sort(key=lambda item: item["created_at"], reverse=True)
    return {"data": items, "total": total, "errors": errors, "truncated": len(items) < total}
