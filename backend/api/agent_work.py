from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from services.agent_work import agent_work_store
router=APIRouter(prefix='/api/agent-work',tags=['agent work'])
class Update(BaseModel):
 status:str|None=None; assignee:str|None=Field(None,max_length=120); actor:str|None=Field(None,max_length=120); manual_proof:str|None=Field(None,max_length=2000)
@router.get('/sessions/{session_id}')
async def list_work(session_id:str): return {'data':agent_work_store.list(session_id)}
@router.get('/{work_id}')
async def get_work(work_id:str):
 item=agent_work_store.get(work_id)
 if not item: raise HTTPException(404,'agent work not found')
 return {'data':item}
@router.patch('/{work_id}')
async def update_work(work_id:str,body:Update):
 try:return {'data':agent_work_store.update(work_id,**body.model_dump())}
 except ValueError as e: raise HTTPException(400,str(e))
