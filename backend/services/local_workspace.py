"""Access boundary for legacy business tables that do not have tenant ownership."""
import os

from fastapi import HTTPException, Request


def require_local_owner(owner):
    if owner != os.getenv("AGENT_LOCAL_OWNER", "local_user"):
        raise ValueError("此业务入口仅支持本地工作区，跨用户或店铺隔离尚未启用")


def local_workspace_owner(request: Request):
    owner = getattr(request.state, "user_id", None) or os.getenv("AGENT_LOCAL_OWNER", "local_user")
    try:
        require_local_owner(owner)
    except ValueError as exc:
        raise HTTPException(403, str(exc)) from exc
    return owner


def validate_local_context(context):
    if any(context.get(k) for k in ("store_id", "tenant_id")):
        raise ValueError("当前业务表未启用店铺隔离，不能处理指定店铺或租户的请求")
