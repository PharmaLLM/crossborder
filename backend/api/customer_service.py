from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from services.customer_service import customer_service_db, now
from services.customer_assist import PolicyInput, add_policy, list_policies, retire_policy, build_context
from services.local_workspace import local_workspace_owner
from services.run_worker import get_worker, default_budget

router = APIRouter(dependencies=[Depends(local_workspace_owner)])


class SessionOutput(BaseModel):
    model_config = ConfigDict(extra='allow')
    id: str
    session_id: str
    customer_name: str
    email: str
    platform: str
    status: str
    customer_id: str
    order_id: str
    market: str
    created_at: str
    last_message_at: str


class MessageOutput(BaseModel):
    model_config = ConfigDict(extra='allow')
    id: str
    session_id: str
    role: str
    content: str
    language: str
    created_at: str
    delivery_status: Literal['saved', 'sent']


class StatsOutput(BaseModel):
    model_config = ConfigDict(extra='allow')
    total_sessions: int
    active_sessions: int
    total_messages: int
    today_messages: int
    avg_response_time: float | None
    total_tickets: int
    resolved_tickets: int
    open_tickets: int
    window_timezone: str
    delivery_capability: str


class MessageInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    role: Literal['user', 'agent', 'assistant']
    content: str = Field(min_length=1, max_length=12000)
    language: str = Field(default='en', min_length=2, max_length=20)
    source_run_id: str | None = None
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=160)


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    idempotency_key: str = Field(min_length=8, max_length=160)


class BindOrder(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    order_id: str = Field(min_length=1, max_length=200)
    customer_id: str = Field(min_length=1, max_length=200)
    identity_verified: Literal[True]


class FeedbackInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['adopted', 'rejected', 'data_incorrect', 'policy_incorrect', 'tone_inappropriate']
    edited_reply: str = Field(default='', max_length=6000)
    reason: str = Field(default='', max_length=2000)


class HandoffInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    assigned_to: str = Field(min_length=1, max_length=100)
    subject: str = Field(min_length=1, max_length=300)


def session_exists(session_id):
    try:
        return customer_service_db.get_session(session_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


def draft_for_run(session_id, run_id, owner):
    item = get_worker().store.get(run_id, owner)
    if not item or item['mode'] != 'customer_assist' or item['session_id'] != session_id:
        raise HTTPException(404, '客服建议不存在')
    if item['status'] != 'completed' or not item['result'].get('draft'):
        raise HTTPException(409, '客服建议尚未完成')
    return item['result']['draft']


def current_draft(session_id, run_id, owner):
    draft = draft_for_run(session_id, run_id, owner)
    if build_context(session_id)['context_version'] != draft['context_version']:
        raise HTTPException(409, '会话、订单或政策已变化，请重新生成建议')
    return draft


@router.get('/api/customer-service/sessions', response_model=list[SessionOutput])
def get_customer_sessions(status: Literal['all', 'active', 'pending', 'closed'] = 'all', limit: int = Query(50, ge=1, le=500)):
    return customer_service_db.get_sessions(status, limit)


@router.get('/api/customer-service/sessions/{session_id}/messages', response_model=list[MessageOutput])
def get_customer_messages(session_id: str):
    session_exists(session_id)
    return customer_service_db.get_messages(session_id)


@router.post('/api/customer-service/sessions')
def create_customer_session(name: str = Query(min_length=1, max_length=200), email: str = Query('', max_length=200),
                            platform: str = Query('', max_length=100), customer_id: str = Query('', max_length=200),
                            market: str = Query('', max_length=100)):
    session_id = customer_service_db.create_session(name.strip(), email, platform.strip().lower(), customer_id, market)
    return {'session_id': session_id}


@router.post('/api/customer-service/sessions/{session_id}/message')
def add_customer_message(session_id: str, body: MessageInput | None = None,
                         role: Literal['user', 'agent', 'assistant'] | None = None,
                         content: str | None = Query(None, min_length=1, max_length=12000),
                         language: str = Query('en', min_length=2, max_length=20), owner=Depends(local_workspace_owner)):
    session_exists(session_id)
    if body is None:
        if role is None or content is None or not content.strip():
            raise HTTPException(422, '请提供合法的role和非空content')
        body = MessageInput(role=role, content=content, language=language)
    draft = draft_for_run(session_id, body.source_run_id, owner) if body.source_run_id else None
    if draft and body.role != 'agent':
        raise HTTPException(400, '建议只能用于客服草稿')
    try:
        return customer_service_db.add_message(session_id, body.role, body.content, body.language,
            ai_suggested_reply=draft['reply_original'] if draft else '',
            expected_version=draft['context_version'] if draft else None,
            request_key=body.idempotency_key, source_run_id=body.source_run_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post('/api/customer-service/sessions/{session_id}/order')
def bind_customer_order(session_id: str, body: BindOrder):
    session_exists(session_id)
    try:
        return customer_service_db.bind_order(session_id, body.order_id, body.customer_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/api/customer-service/tickets')
def get_customer_tickets():
    return customer_service_db.get_tickets()


@router.post('/api/customer-service/tickets')
def create_ticket(session_id: str, subject: str = Query(min_length=1, max_length=300),
                  priority: Literal['low', 'normal', 'high', 'urgent'] = 'normal',
                  assigned_to: str = Query('', max_length=100)):
    session_exists(session_id)
    ticket_id = customer_service_db.create_ticket(session_id, subject, priority, assigned_to)
    return {'ticket_id': ticket_id}


@router.post('/api/customer-service/tickets/{ticket_id}/resolve')
def resolve_ticket(ticket_id: str):
    try:
        customer_service_db.resolve_ticket(ticket_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {'status': 'resolved'}


@router.post('/api/customer-service/sessions/{session_id}/ai-reply', status_code=202)
async def generate_cs_reply(session_id: str, body: DraftRequest, owner=Depends(local_workspace_owner)):
    session_exists(session_id)
    try:
        context = build_context(session_id)
        worker = get_worker()
        item = worker.store.create(owner=owner, session_id=session_id, prompt='生成当前会话的客服回复草稿',
            mode='customer_assist', context={'context_version': context['context_version']},
            request_key=body.idempotency_key, budget=default_budget())
        worker.start()
        return {'run_id': item['id'], 'status': item['status'], 'context_version': context['context_version']}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/api/customer-service/sessions/{session_id}/suggestions/{run_id}')
def get_suggestion(session_id: str, run_id: str, owner=Depends(local_workspace_owner)):
    session_exists(session_id)
    return current_draft(session_id, run_id, owner)


@router.post('/api/customer-service/sessions/{session_id}/suggestions/{run_id}/feedback')
def feedback(session_id: str, run_id: str, body: FeedbackInput, owner=Depends(local_workspace_owner)):
    draft = current_draft(session_id, run_id, owner) if body.kind == 'adopted' else draft_for_run(session_id, run_id, owner)
    with customer_service_db._mgr.get_connection() as conn:
        conn.execute('''INSERT INTO customer_assist_feedback(run_id,session_id,kind,edited_reply,reason,context_version,created_at)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(run_id,kind) DO UPDATE SET edited_reply=excluded.edited_reply,reason=excluded.reason''',
            (run_id, session_id, body.kind, body.edited_reply, body.reason, draft['context_version'], now()))
        conn.commit()
    return {'status': 'recorded', 'kind': body.kind}


@router.post('/api/customer-service/sessions/{session_id}/suggestions/{run_id}/handoff')
def handoff(session_id: str, run_id: str, body: HandoffInput, owner=Depends(local_workspace_owner)):
    draft = current_draft(session_id, run_id, owner)
    packet = {k: draft[k] for k in ('history', 'evidence', 'missing_fields', 'risk_level', 'context_version', 'reply_zh')}
    due = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    try:
        ticket_id = customer_service_db.create_ticket(session_id, body.subject, 'high', body.assigned_to, packet, due, run_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    actual = next(t for t in customer_service_db.get_tickets() if t['id'] == ticket_id)
    return {'ticket_id': ticket_id, 'assigned_to': actual['assigned_to'], 'due_at': actual['due_at'], 'status': actual['status']}


@router.get('/api/customer-service/policies')
def get_policies():
    return list_policies()


@router.post('/api/customer-service/policies', status_code=201)
def create_policy(body: PolicyInput):
    return add_policy(body)


@router.post('/api/customer-service/policies/{policy_id}/retire')
def deactivate_policy(policy_id: str):
    try:
        retire_policy(policy_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {'status': 'retired'}


@router.get('/api/customer-service/stats', response_model=StatsOutput)
def get_customer_service_stats():
    return customer_service_db.get_stats()
