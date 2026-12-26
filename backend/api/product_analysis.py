from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from services.product_analysis import product_analysis_db
from services.unit_economics import UnitEconomicsInput, calculate_economics
from services.selection_evidence import (CandidateInput, SelectionRequest, TrialInput, list_candidates, save_candidates,
                                         import_csv, get_candidate, save_trial, list_trials)
from services.local_workspace import local_workspace_owner
from services.run_worker import get_worker, default_budget

router = APIRouter(dependencies=[Depends(local_workspace_owner)])


class CsvInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    csv_text: str = Field(min_length=1, max_length=250000)


@router.get('/api/product-analysis/products')
def get_products(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    return product_analysis_db.get_products(limit, offset)


@router.post('/api/product-analysis/products')
def add_product(name: str = Query(min_length=1, max_length=200), platform: str = Query('', max_length=100),
                price: float = Query(0, ge=0, allow_inf_nan=False), cost: float = Query(0, ge=0, allow_inf_nan=False),
                category: str = Query('', max_length=200), currency: str | None = Query(None, pattern=r'^[A-Z]{3}$'),
                market: str = Query('', max_length=100), source: str = Query('', max_length=1000)):
    product_id = product_analysis_db.add_product(name.strip(), platform, price, cost, category, currency, market, source)
    return {'product_id': product_id}


@router.get('/api/product-analysis/trends')
def get_trends(platform: str = '', limit: int = Query(50, ge=1, le=500)):
    return product_analysis_db.get_trends(platform, limit)


@router.post('/api/product-analysis/profit')
def calculate_profit(product_id: str, revenue: float = Query(ge=0, allow_inf_nan=False),
                     cost: float = Query(ge=0, allow_inf_nan=False), platform_fee: float = Query(0, ge=0, allow_inf_nan=False),
                     shipping_cost: float = Query(0, ge=0, allow_inf_nan=False)):
    try:
        return product_analysis_db.calculate_profit(product_id, revenue, cost, platform_fee, shipping_cost)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post('/api/product-analysis/unit-economics')
def unit_economics(body: UnitEconomicsInput):
    return calculate_economics(body)


@router.get('/api/product-analysis/candidates')
def candidates():
    return list_candidates()


@router.post('/api/product-analysis/candidates', status_code=201)
def create_candidate(body: CandidateInput):
    return get_candidate(save_candidates([body])[0])


@router.put('/api/product-analysis/candidates/{candidate_id}')
def update_candidate(candidate_id: str, body: CandidateInput):
    try:
        save_candidates([body], candidate_id)
        return get_candidate(candidate_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post('/api/product-analysis/candidates/import', status_code=201)
def import_candidates(body: CsvInput):
    try:
        ids = import_csv(body.csv_text)
        return {'imported': len(ids), 'candidate_ids': ids}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post('/api/product-analysis/selection', status_code=202)
async def selection(body: SelectionRequest, owner=Depends(local_workspace_owner)):
    try:
        for cid in body.candidate_ids:
            get_candidate(cid)
        worker = get_worker()
        context = body.model_dump(mode='json', exclude={'idempotency_key'})
        item = worker.store.create(owner=owner, session_id='product_selection', prompt='分析候选商品的证据、约束和试销条件',
            mode='product_selection', context=context, request_key=body.idempotency_key, budget=default_budget())
        worker.start()
        return {'run_id': item['id'], 'status': item['status']}
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/api/product-analysis/trials')
def trials():
    return list_trials()


@router.post('/api/product-analysis/candidates/{candidate_id}/trial', status_code=201)
def create_trial(candidate_id: str, body: TrialInput):
    try:
        return save_trial(candidate_id, body)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get('/api/product-analysis/stats')
def get_product_analysis_stats():
    return product_analysis_db.get_stats()
