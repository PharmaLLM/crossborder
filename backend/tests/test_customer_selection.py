"""Business acceptance: stale drafts, real state, cost boundaries and missing evidence."""
import asyncio
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from services.unit_economics import UnitEconomicsInput, calculate_economics
from services.selection_evidence import (CandidateInput, SelectionConstraints, TrialInput, get_candidate,
                                        import_csv, save_candidates, evaluate_candidate, save_trial)
from services.customer_assist import PolicyInput, add_policy, build_context, retire_policy
from services.run_store import RunStore
from services.run_worker import RunWorker


@pytest.fixture
def business(monkeypatch):
    from models.database import DatabaseManager
    from services import customer_service, product_analysis
    db = DatabaseManager()
    for table in ('customer_messages', 'customer_sessions', 'customer_tickets', 'customer_policies',
                  'customer_assist_feedback', 'selection_candidates', 'selection_trials', 'orders', 'products', 'trend_data'):
        db._get_conn().execute(f'DELETE FROM {table}')
    db._get_conn().commit()
    cs = customer_service.CustomerServiceDB(db)
    products = product_analysis.ProductAnalysisDB(db)
    RunStore(db.db_path)
    before = {r[0] for r in db._get_conn().execute('SELECT id FROM agent_runs')}
    monkeypatch.setattr(customer_service, 'customer_service_db', cs)
    monkeypatch.setattr(product_analysis, 'product_analysis_db', products)
    yield db, cs, products
    created = [r[0] for r in db._get_conn().execute('SELECT id FROM agent_runs') if r[0] not in before]
    for run_id in created:
        for table in ('run_events', 'run_artifacts'):
            db._get_conn().execute(f'DELETE FROM {table} WHERE run_id=?', (run_id,))
        db._get_conn().execute('DELETE FROM agent_runs WHERE id=?', (run_id,))
    db._get_conn().commit()


def example(**changes):
    return UnitEconomicsInput.model_validate({
        'currency': 'USD', 'net_revenue': 30, 'purchase_cost': 8, 'packaging_cost': 0,
        'inbound_shipping': 2, 'duties': 0, 'platform_fee_rate': .15, 'fulfillment_cost': 4,
        'storage_cost': .5, 'advertising_cost': 5, 'after_sales_loss': 1.2, 'payment_cost': .3,
        'source': 'supplier quotation and fees', 'observed_at': datetime.now(timezone.utc).isoformat(), **changes})


def constraints(**changes):
    return SelectionConstraints.model_validate({'platform': 'shopify', 'market': 'US', 'currency': 'USD', 'budget': 1000, **changes})


def complete_candidate(business, **changes):
    evidence = {'source': 'merchant research', 'observed_at': datetime.now(timezone.utc).isoformat(),
                'description': 'verified comparable samples', 'score': 80, 'estimated': False}
    data = {'name': 'test product', 'platform': 'shopify', 'market': 'US', 'category': 'home', 'source': 'quote',
            'supplier': 'supplier A', 'moq': 10, 'lead_time_days': 14, 'compliance_confirmed': True,
            'logistics_compatible': True, 'demand': evidence, 'competition': evidence, 'differentiation': evidence,
            'economics': example(net_revenue=50, initial_quantity=10).model_dump(mode='json'), **changes}
    cid = save_candidates([CandidateInput.model_validate(data)])[0]
    return get_candidate(cid)


def policy(**changes):
    return add_policy(PolicyInput.model_validate({'topic': 'returns', 'title': 'Returns', 'content': 'Contact support before returning the item.',
        'platform': 'shopify', 'market': 'US', 'version': '1', 'source': 'approved merchant policy',
        'effective_from': datetime.now(timezone.utc)-timedelta(days=1), **changes}))


def session(business):
    cs = business[1]
    sid = cs.create_session('buyer', platform='shopify', customer_id='BUYER1', market='US')
    cs.add_message(sid, 'user', 'Can I return this item?', 'en')
    return sid


def test_example_and_sensitivity_are_exact():
    answer = calculate_economics(example(initial_quantity=100))
    assert answer['total_variable_cost'] == 25.5
    assert answer['contribution_profit'] == 4.5
    assert answer['contribution_margin'] == 15
    assert answer['scenarios'][1]['contribution_profit'] == -.45
    assert answer['scenarios'][1]['total_variable_cost'] == 27.45
    assert answer['break_even_roas'] == 3.16 and answer['target_roas'] == 6
    assert answer['initial_cash_required'] == 1500  # 1000 procurement/inbound + 500 ads


@pytest.mark.parametrize('field', ['purchase_cost', 'platform_fee_rate', 'advertising_cost', 'after_sales_loss'])
def test_missing_costs_do_not_become_zero(field):
    answer = calculate_economics(example(**{field: None}))
    assert not answer['complete'] and field in answer['missing_fields']
    assert answer['contribution_profit'] is None and answer['scenarios'] == []


@pytest.mark.parametrize('values', [{'purchase_cost': -1}, {'net_revenue': 0}, {'net_revenue': 'NaN'},
                                   {'platform_fee_rate': 1.1}, {'currency': 'US'}, {'initial_quantity': 0}])
def test_invalid_economics_are_rejected(values):
    with pytest.raises(ValidationError):
        example(**values)


def test_economics_serializes_numeric_contract_and_unreachable_target():
    data = example().model_dump(mode='json')
    assert isinstance(data['net_revenue'], float)
    answer = calculate_economics(example(purchase_cost=40))
    assert answer['target_roas'] is None and answer['break_even_roas'] is None


def test_selection_does_not_score_missing_evidence(business):
    cid = save_candidates([CandidateInput(name='unknown', platform='shopify', market='US', source='user import')])[0]
    item = evaluate_candidate(get_candidate(cid), constraints())
    assert item['status'] == 'awaiting_evidence' and item['score'] is None
    assert 'MOQ' in item['missing_fields'] and '需求依据' in item['missing_fields']


@pytest.mark.parametrize('changes,expected', [({'moq': 101}, 'MOQ超过上限'), ({'lead_time_days': 40}, '交期超过上限'),
    ({'compliance_confirmed': False}, '合规资格不满足'), ({'platform': 'amazon'}, '平台或目标市场不匹配')])
def test_hard_constraints_eliminate_before_scoring(business, changes, expected):
    item = evaluate_candidate(complete_candidate(business, **changes), constraints())
    assert item['status'] == 'eliminated' and item['score'] is None
    assert expected in item['elimination_reasons']


def test_stress_loss_and_currency_block_trial(business):
    item = evaluate_candidate(complete_candidate(business, economics=example(initial_quantity=10).model_dump(mode='json')), constraints())
    assert '保守情景亏损' in item['elimination_reasons']
    item = evaluate_candidate(complete_candidate(business, economics=example(currency='EUR', net_revenue=50, initial_quantity=10).model_dump(mode='json')), constraints())
    assert any('币种不一致' in r for r in item['elimination_reasons'])


def test_rounded_display_cannot_bypass_margin_and_budget_limits(business):
    # 30% displays as 30.00%, but the exact result is just below the threshold.
    economic = example(net_revenue=50, purchase_cost=14.5001, initial_quantity=10)
    item = evaluate_candidate(complete_candidate(business, economics=economic.model_dump(mode='json')), constraints(min_margin=.30))
    assert item['economics']['contribution_margin'] == 30.0
    assert '基准贡献利润率不足' in item['elimination_reasons']
    economic = example(net_revenue=50, purchase_cost=8.0001, initial_quantity=10)
    item = evaluate_candidate(complete_candidate(business, economics=economic.model_dump(mode='json')), constraints(budget=150))
    assert item['economics']['initial_cash_required'] == 150
    assert '首批现金需求超预算' in item['elimination_reasons']


def test_stale_or_future_evidence_requires_refresh(business):
    evidence = {'source': 'report', 'description': 'data', 'score': 80, 'observed_at': (datetime.now(timezone.utc)-timedelta(days=8)).isoformat()}
    item = evaluate_candidate(complete_candidate(business, demand=evidence), constraints())
    assert item['status'] == 'awaiting_evidence' and any('需求依据需更新' in r for r in item['missing_fields'])


def test_csv_import_is_atomic_and_handles_bom_quotes(business):
    with pytest.raises(ValueError):
        import_csv('name,platform,market,source,moq\nvalid,shopify,US,quote,10\ninvalid,shopify,US,quote,-1')
    assert business[0]._get_conn().execute('SELECT count(*) FROM selection_candidates').fetchone()[0] == 0
    ids = import_csv('\ufeffname,platform,market,source\n"product, with comma",shopify,US,quote')
    assert get_candidate(ids[0])['name'] == 'product, with comma'
    with pytest.raises(ValueError):
        import_csv('name,name,platform,market,source\na,b,shopify,US,quote')


def trial_for(item, **changes):
    return TrialInput.model_validate({'context_version': item['context_version'], 'constraints': item['evidence_snapshot']['constraints'],
        'responsible_person': 'operator', 'quantity': 10, 'max_cash': 1000, 'advertising_budget': 50,
        'observation_days': 30, 'stop_rule': 'Stop at budget or negative contribution', 'target_margin': .15, 'max_return_rate': .05, **changes})


def test_trial_rechecks_budget_snapshot_and_is_idempotent(business):
    candidate = complete_candidate(business)
    item = evaluate_candidate(candidate, constraints())
    assert item['status'] == 'ready_for_trial' and item['score'] is not None
    first = save_trial(candidate['id'], trial_for(item))
    again = save_trial(candidate['id'], trial_for(item))
    assert again['id'] == first['id'] and first['status'] == 'draft'
    with pytest.raises(ValueError, match='现金需求'):
        save_trial(candidate['id'], trial_for(item, quantity=1000))
    updated = CandidateInput.model_validate({k: v for k,v in candidate.items() if k not in {'id','created_at','updated_at'}})
    updated.moq = 20
    save_candidates([updated], candidate['id'])
    with pytest.raises(ValueError, match='已变化'):
        save_trial(candidate['id'], trial_for(item))


def test_trial_ad_budget_changes_profit_not_only_cash(business):
    candidate = complete_candidate(business)
    item = evaluate_candidate(candidate, constraints())
    with pytest.raises(ValueError, match='目标利润率'):
        save_trial(candidate['id'], trial_for(item, advertising_budget=350))


def test_local_message_state_ids_stats_and_negative_margin(business):
    _, cs, products = business
    sid = cs.create_session('buyer')
    assert cs.get_sessions()[0]['id'] == sid
    result = cs.add_message(sid, 'agent', 'Draft')
    assert result['status'] == 'saved' and not result['sent']
    assert cs.get_messages(sid)[0]['delivery_status'] == 'saved'
    assert cs.get_stats()['avg_response_time'] is None
    assert cs.get_stats()['today_messages'] == 1
    products.add_product('profit', price=10, cost=5)
    products.add_product('loss', price=10, cost=15)
    assert products.get_stats()['avg_gross_margin'] == 0


def test_save_retry_is_idempotent_even_after_context_changes(business):
    sid = session(business)
    cs = business[1]
    version = build_context(sid)['context_version']
    first = cs.add_message(sid, 'agent', 'accepted draft', expected_version=version, request_key='request-123')
    second = cs.add_message(sid, 'agent', 'accepted draft', expected_version=version, request_key='request-123')
    assert first == second and len(cs.get_messages(sid)) == 2
    with pytest.raises(ValueError, match='不同消息'):
        cs.add_message(sid, 'agent', 'changed text', request_key='request-123')


def test_nonexistent_session_and_mismatched_order_are_rejected(business):
    db, cs, _ = business
    with pytest.raises(LookupError):
        cs.add_message('missing', 'agent', 'anything')
    sid = session(business)
    db._get_conn().execute("INSERT INTO orders(order_id,customer_id,platform,status) VALUES ('O1','OTHER','shopify','shipped')")
    db._get_conn().commit()
    with pytest.raises(ValueError, match='标识'):
        cs.bind_order(sid, 'O1', 'BUYER1')
    assert cs.get_session(sid)['order_id'] == ''


def test_policies_scope_expiry_conflict_and_version_fencing(business):
    sid = session(business)
    valid = policy()
    policy(platform='amazon')
    policy(market='DE')
    policy(effective_until=datetime.now(timezone.utc)-timedelta(hours=1))
    context = build_context(sid)
    assert len(context['evidence']) == 1 and context['evidence'][0]['id'] == 'policy:'+valid['id']
    old_version = context['context_version']
    second = policy(version='2')
    assert build_context(sid)['policy_conflicts'] == ['returns']
    retire_policy(second['id'])
    assert build_context(sid)['context_version'] == old_version
    business[1].add_message(sid, 'user', 'A new question')
    with pytest.raises(ValueError, match='已变化'):
        business[1].add_message(sid, 'agent', 'old reply', expected_version=old_version)


def test_policy_retrieval_prefers_buyer_language_and_excludes_other_languages(business):
    sid = session(business)
    policy(language='zh')
    english = policy(language='en')
    policy(language='fr')
    context = build_context(sid)
    assert [e['id'] for e in context['evidence']] == ['policy:'+english['id']]
    assert context['policy_conflicts'] == []


class FakeLLM:
    _is_mock = False
    def __init__(self, invalid=False):
        self.messages = []
        self.invalid = invalid
    def invoke(self, messages):
        self.messages = messages
        data = json.loads(messages[-1].content)
        evidence = data['evidence'][0]
        return AIMessage(content=json.dumps({'reply_original': 'Please contact support before returning.',
            'reply_zh': '请先联系客服确认退货。', 'evidence_ids': ['nonexistent'] if self.invalid else [evidence['id']],
            'cited_facts': [{'evidence_id': evidence['id'], 'quote': evidence['content']}]}))


def create_run(business, mode, sid, context, owner='local_user'):
    store = RunStore(business[0].db_path)
    run = store.create(owner=owner, session_id=sid, mode=mode, prompt='test', context=context, request_key=__import__('uuid').uuid4().hex)
    worker = RunWorker(store)
    asyncio.run(worker.execute_once())
    return store.get(run['id']), worker


def test_durable_draft_reads_history_and_citations_without_sending(business, monkeypatch):
    import utils.llm_client
    sid = session(business)
    policy()
    llm = FakeLLM()
    monkeypatch.setattr(utils.llm_client, 'get_llm_no_stream', lambda: llm)
    run, worker = create_run(business, 'customer_assist', sid, {'context_version': build_context(sid)['context_version']})
    assert run['status'] == 'completed' and run['result']['usage']['model_calls'] == 1
    draft = run['result']['draft']
    assert draft['sent'] is False and draft['risk_level'] == 'high'
    assert 'Can I return this item?' in llm.messages[-1].content
    assert worker.store.artifacts(run['id'])[0]['kind'] == 'customer_reply_draft'
    assert len(business[1].get_messages(sid)) == 1


def test_bad_citation_and_stale_queue_do_not_publish_drafts(business, monkeypatch):
    import utils.llm_client
    sid = session(business)
    policy()
    monkeypatch.setattr(utils.llm_client, 'get_llm_no_stream', lambda: FakeLLM(invalid=True))
    run, _ = create_run(business, 'customer_assist', sid, {'context_version': build_context(sid)['context_version']})
    assert run['status'] == 'failed' and '不存在的依据' in run['error']
    run, _ = create_run(business, 'customer_assist', sid, {'context_version': 'stale'})
    assert run['status'] == 'failed' and run['result']['usage']['model_calls'] == 0


def test_message_change_during_model_call_prevents_publication(business, monkeypatch):
    import utils.llm_client
    sid = session(business)
    policy()
    class ChangingLLM(FakeLLM):
        def invoke(self, messages):
            response = super().invoke(messages)
            business[1].add_message(sid, 'user', 'Changed while generating')
            return response
    monkeypatch.setattr(utils.llm_client, 'get_llm_no_stream', lambda: ChangingLLM())
    run, worker = create_run(business, 'customer_assist', sid, {'context_version': build_context(sid)['context_version']})
    assert run['status'] == 'failed' and '生成期间' in run['error']
    assert worker.store.artifacts(run['id']) == []


def test_unconfigured_model_returns_failure_not_demo_reply(business, monkeypatch):
    import utils.llm_client
    sid = session(business)
    llm = FakeLLM()
    llm._is_mock = True
    monkeypatch.setattr(utils.llm_client, 'get_llm_no_stream', lambda: llm)
    run, _ = create_run(business, 'customer_assist', sid, {'context_version': build_context(sid)['context_version']})
    assert run['status'] == 'failed' and '尚未配置可用模型' in run['error']
    assert run['result']['usage']['model_calls'] == 0


def test_new_modes_refuse_cross_owner_or_store(business):
    sid = session(business)
    run, _ = create_run(business, 'customer_assist', sid, {}, owner='someone_else')
    assert run['status'] == 'failed' and '工作区' in run['error']
    run, _ = create_run(business, 'product_selection', 'selection', {'store_id': 'other'})
    assert run['status'] == 'failed' and '店铺隔离' in run['error']


def test_selection_run_preserves_snapshot_and_honest_result(business):
    candidate = complete_candidate(business)
    run, worker = create_run(business, 'product_selection', 'product_selection', {'candidate_ids': [candidate['id']], 'constraints': constraints().model_dump(mode='json')})
    assert run['status'] == 'completed'
    assert run['result']['selection']['items'][0]['status'] == 'ready_for_trial'
    assert run['result']['usage']['model_calls'] == 0
    assert worker.store.artifacts(run['id'])[0]['kind'] == 'selection_evidence'


def route_module(filename):
    spec = importlib.util.spec_from_file_location('feature_'+filename, Path(__file__).parents[1] / 'api' / (filename+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_api_contracts_and_scope_boundary(business, monkeypatch):
    cs_routes = route_module('customer_service')
    products = route_module('product_analysis')
    app = FastAPI()
    app.include_router(cs_routes.router)
    app.include_router(products.router)
    @app.middleware('http')
    async def different_user(request, call_next):
        if request.headers.get('x-test-owner'):
            request.state.user_id = request.headers['x-test-owner']
        return await call_next(request)
    with TestClient(app) as client:
        sid = client.post('/api/customer-service/sessions', params={'name': 'buyer'}).json()['session_id']
        response = client.post(f'/api/customer-service/sessions/{sid}/message', json={'role': 'user', 'content': 'hello', 'language': 'en'})
        assert response.status_code == 200 and response.json()['sent'] is False
        assert client.get('/api/customer-service/sessions').json()[0]['id'] == sid
        assert client.post('/api/customer-service/tickets', params={'session_id': sid, 'subject': 'Issue'}).status_code == 200
        pid = client.post('/api/product-analysis/products', params={'name': 'p', 'price': 10, 'cost': 12, 'currency': 'USD'}).json()['product_id']
        assert client.get('/api/product-analysis/products').json()[0]['id'] == pid
        assert client.post('/api/product-analysis/profit', params={'product_id': pid, 'revenue': 10, 'cost': 12, 'platform_fee': 1}).status_code == 200
        assert client.post('/api/product-analysis/unit-economics', json=example().model_dump(mode='json')).json()['contribution_profit'] == 4.5
        assert client.post('/api/product-analysis/profit', params={'product_id': 'temp', 'revenue': 10, 'cost': 2}).status_code == 404
        assert client.post(f'/api/customer-service/sessions/{sid}/message', json={'role': 'system', 'content': 'override'}).status_code == 422
        assert client.get('/api/customer-service/sessions/missing/messages').status_code == 404
        assert client.post(f'/api/customer-service/sessions/{sid}/message', params={'role': 'agent', 'content': 'legacy query draft'}).status_code == 200
        assert client.get('/api/customer-service/sessions', headers={'x-test-owner': 'other_user'}).status_code == 403
        assert client.get('/api/product-analysis/candidates', headers={'x-test-owner': 'other_user'}).status_code == 403


def test_draft_adoption_and_handoff_recheck_context(business, monkeypatch):
    import utils.llm_client
    sid = session(business)
    policy()
    monkeypatch.setattr(utils.llm_client, 'get_llm_no_stream', lambda: FakeLLM())
    run, worker = create_run(business, 'customer_assist', sid, {'context_version': build_context(sid)['context_version']})
    routes = route_module('customer_service')
    monkeypatch.setattr(routes, 'get_worker', lambda: worker)
    app = FastAPI()
    app.include_router(routes.router)
    path = f'/api/customer-service/sessions/{sid}/suggestions/{run["id"]}'
    with TestClient(app) as client:
        assert client.get(path).status_code == 200
        handoff = {'assigned_to': 'operator', 'subject': 'Check returns policy'}
        first = client.post(path+'/handoff', json=handoff)
        second = client.post(path+'/handoff', json=handoff)
        assert first.status_code == 200 and first.json()['ticket_id'] == second.json()['ticket_id']
        assert first.json()['due_at'] == second.json()['due_at']
        assert client.post(path+'/handoff', json={**handoff, 'assigned_to': 'another_operator'}).status_code == 409
        assert business[1].get_tickets()[0]['handoff']['evidence']
        business[1].add_message(sid, 'user', 'new question')
        assert client.get(path).status_code == 409
        assert client.post(path+'/feedback', json={'kind': 'adopted'}).status_code == 409
        assert client.post(f'/api/customer-service/sessions/{sid}/message', json={'role': 'agent', 'content': 'old reply', 'source_run_id': run['id']}).status_code == 409
        assert client.post(path+'/feedback', json={'kind': 'policy_incorrect', 'reason': 'old version'}).status_code == 200
