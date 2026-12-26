from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from loguru import logger
from services.tenant import tenant_manager

router = APIRouter()


class CreateTenantRequest(BaseModel):
    name: str
    plan: str = "free"
    owner_user_id: str = ""


class UpdateTenantRequest(BaseModel):
    name: str = None
    plan: str = None
    config: dict = None


class AddMemberRequest(BaseModel):
    user_id: str
    role: str = "member"


class UpdateMemberRoleRequest(BaseModel):
    role: str


class MigrateRequest(BaseModel):
    pass


@router.post("/api/tenants")
async def create_tenant(req: CreateTenantRequest):
    if req.plan not in ("free", "pro", "enterprise"):
        raise HTTPException(status_code=400, detail="Invalid plan")
    tenant_id = tenant_manager.create_tenant(
        name=req.name, plan=req.plan, owner_user_id=req.owner_user_id
    )
    return {"success": True, "data": {"tenant_id": tenant_id}}


@router.get("/api/tenants")
async def list_tenants(user_id: str = ""):
    if user_id:
        tenants = tenant_manager.get_user_tenants(user_id)
    else:
        tenants = tenant_manager.list_all_tenants()
    return {"success": True, "data": tenants}


@router.get("/api/tenants/{tenant_id}")
async def get_tenant(tenant_id: str):
    tenant = tenant_manager.get_tenant(tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return {"success": True, "data": tenant}


@router.put("/api/tenants/{tenant_id}")
async def update_tenant(tenant_id: str, req: UpdateTenantRequest):
    if req.plan is not None and req.plan not in ("free", "pro", "enterprise"):
        raise HTTPException(status_code=400, detail="Invalid plan")
    tenant_manager.update_tenant(
        tenant_id=tenant_id, name=req.name, plan=req.plan, config=req.config
    )
    return {"success": True}


@router.delete("/api/tenants/{tenant_id}")
async def delete_tenant(tenant_id: str):
    tenant_manager.delete_tenant(tenant_id)
    return {"success": True}


@router.post("/api/tenants/{tenant_id}/members")
async def add_member(tenant_id: str, req: AddMemberRequest):
    if req.role not in ("owner", "admin", "member", "viewer"):
        raise HTTPException(status_code=400, detail="Invalid role")
    if not tenant_manager.check_quota(tenant_id, "users"):
        raise HTTPException(status_code=403, detail="User quota exceeded")
    tenant_manager.add_member(tenant_id, req.user_id, req.role)
    tenant_manager.increment_usage(tenant_id, "users")
    return {"success": True}


@router.delete("/api/tenants/{tenant_id}/members/{user_id}")
async def remove_member(tenant_id: str, user_id: str):
    tenant_manager.remove_member(tenant_id, user_id)
    return {"success": True}


@router.put("/api/tenants/{tenant_id}/members/{user_id}")
async def update_member_role(tenant_id: str, user_id: str, req: UpdateMemberRoleRequest):
    if req.role not in ("owner", "admin", "member", "viewer"):
        raise HTTPException(status_code=400, detail="Invalid role")
    tenant_manager.update_member_role(tenant_id, user_id, req.role)
    return {"success": True}


@router.get("/api/tenants/{tenant_id}/members")
async def list_members(tenant_id: str):
    members = tenant_manager.get_members(tenant_id)
    return {"success": True, "data": members}


@router.get("/api/tenants/{tenant_id}/usage")
async def get_usage(tenant_id: str):
    usage = tenant_manager.get_usage(tenant_id)
    return {"success": True, "data": usage}


@router.post("/api/tenants/{tenant_id}/migrate")
async def migrate_data(tenant_id: str):
    tenant = tenant_manager.get_tenant(tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    tenant_manager.migrate_existing_data(tenant_id)
    return {"success": True}
