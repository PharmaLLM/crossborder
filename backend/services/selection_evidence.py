"""Evidence snapshots, hard constraints and local trial drafts for product selection."""
import csv
import hashlib
import io
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from models.database import DatabaseManager
from services.customer_service import now, rows
from services.local_workspace import require_local_owner, validate_local_context
from services.unit_economics import Money, Rate, UnitEconomicsInput, calculate_economics


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: str = Field(min_length=1, max_length=1000)
    observed_at: datetime
    description: str = Field(min_length=1, max_length=3000)
    score: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    estimated: bool = True


class CandidateInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    platform: str = Field(min_length=1, max_length=100)
    market: str = Field(min_length=1, max_length=100)
    category: str = Field(default="", max_length=200)
    source: str = Field(min_length=1, max_length=1000)
    product_url: str = Field(default="", max_length=2000)
    supplier: str = Field(default="", max_length=300)
    moq: int | None = Field(default=None, ge=1, le=1_000_000)
    lead_time_days: int | None = Field(default=None, ge=0, le=3650)
    compliance_confirmed: bool | None = None
    logistics_compatible: bool | None = None
    demand: EvidenceInput | None = None
    competition: EvidenceInput | None = None
    differentiation: EvidenceInput | None = None
    economics: UnitEconomicsInput | None = None


class SelectionConstraints(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    platform: str = Field(min_length=1, max_length=100)
    market: str = Field(min_length=1, max_length=100)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    budget: Money = Field(gt=0)
    max_moq: int = Field(default=100, ge=1, le=1_000_000)
    max_lead_time_days: int = Field(default=30, ge=0, le=3650)
    min_margin: Rate = Decimal("0.15")


class SelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_ids: list[str] = Field(min_length=1, max_length=200)
    constraints: SelectionConstraints
    idempotency_key: str = Field(min_length=8, max_length=160)


class TrialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    context_version: str = Field(min_length=64, max_length=64)
    constraints: SelectionConstraints
    responsible_person: str = Field(min_length=1, max_length=100)
    quantity: int = Field(ge=1, le=1_000_000)
    max_cash: Money = Field(gt=0)
    advertising_budget: Money
    observation_days: int = Field(ge=7, le=365)
    stop_rule: str = Field(min_length=1, max_length=2000)
    target_margin: Rate
    max_return_rate: Rate


def list_candidates():
    return [{"id": r["id"], **json.loads(r["payload_json"]), "created_at": r["created_at"], "updated_at": r["updated_at"]}
            for r in rows(DatabaseManager()._get_conn().execute("SELECT * FROM selection_candidates ORDER BY created_at DESC,id"))]


def get_candidate(candidate_id):
    cur = DatabaseManager()._get_conn().execute("SELECT * FROM selection_candidates WHERE id=?", (candidate_id,))
    found = rows(cur)
    if not found:
        raise LookupError("候选商品不存在")
    r = found[0]
    return {"id": r["id"], **json.loads(r["payload_json"]), "created_at": r["created_at"], "updated_at": r["updated_at"]}


def save_candidates(items, candidate_id=None):
    with DatabaseManager().get_connection() as c:
        c.execute("BEGIN IMMEDIATE")
        ids = []
        for body in items:
            payload = body.model_dump(mode="json")
            cid = candidate_id or uuid.uuid4().hex
            encoded = json.dumps(payload, ensure_ascii=False)
            if candidate_id:
                result = c.execute("UPDATE selection_candidates SET payload_json=?,updated_at=? WHERE id=?", (encoded, now(), cid))
                if not result.rowcount:
                    raise LookupError("候选商品不存在")
            else:
                c.execute("INSERT INTO selection_candidates VALUES (?,?,?,?)", (cid, encoded, now(), now()))
            ids.append(cid)
        c.commit()
    return ids


def import_csv(text):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    fields = reader.fieldnames or []
    allowed = {"name", "platform", "market", "category", "source", "product_url", "supplier", "moq", "lead_time_days"}
    if not {"name", "platform", "market", "source"}.issubset(fields) or len(fields) != len(set(fields)) or set(fields) - allowed:
        raise ValueError("CSV需要name、platform、market、source；支持category、product_url、supplier、moq、lead_time_days，不允许重复或未知列")
    bodies = []
    for index, record in enumerate(reader, 2):
        if len(bodies) >= 200:
            raise ValueError("每次最多导入200个候选商品")
        if None in record or any(v is None for v in record.values()):
            raise ValueError(f"CSV第{index}行列数不一致")
        data = {k: v.strip() for k, v in record.items() if v.strip()}
        try:
            bodies.append(CandidateInput.model_validate(data))
        except ValueError as exc:
            raise ValueError(f"CSV第{index}行数据不合法：{exc}") from exc
    if not bodies:
        raise ValueError("CSV没有可导入的候选商品")
    # Parse and validate the entire file before starting a transaction.
    return save_candidates(bodies)


def fresh(value, max_days=7):
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            return False
        age = (datetime.now(timezone.utc) - stamp).total_seconds()
        return 0 <= age <= max_days * 86400
    except (ValueError, TypeError):
        return False


def evaluate_candidate(candidate, constraints):
    constraints = SelectionConstraints.model_validate(constraints)
    body = CandidateInput.model_validate({k: v for k, v in candidate.items() if k not in {"id", "created_at", "updated_at"}})
    failures, missing = [], []
    if not body.category:
        missing.append("可比较的品类")
    if body.platform.lower() != constraints.platform.lower() or body.market.lower() != constraints.market.lower():
        failures.append("平台或目标市场不匹配")
    for key, label in (("compliance_confirmed", "合规资格"), ("logistics_compatible", "物流适配")):
        value = getattr(body, key)
        if value is False:
            failures.append(label+"不满足")
        elif value is None:
            missing.append(label)
    if body.moq is None:
        missing.append("MOQ")
    elif body.moq > constraints.max_moq:
        failures.append("MOQ超过上限")
    if body.lead_time_days is None:
        missing.append("供应商交期")
    elif body.lead_time_days > constraints.max_lead_time_days:
        failures.append("交期超过上限")
    if not body.supplier:
        missing.append("供应商")
    for key, label in (("demand", "需求依据"), ("competition", "竞争依据"), ("differentiation", "差异化依据")):
        value = getattr(body, key)
        if value is None or value.score is None:
            missing.append(label)
        elif not fresh(value.observed_at.isoformat()):
            missing.append(label+"需更新（7天有效期）")
    economics = calculate_economics(body.economics) if body.economics else None
    if not economics:
        missing.append("单位贡献利润测算")
    else:
        if body.economics.currency != constraints.currency:
            failures.append("币种不一致，需要确认汇率后重新测算")
        missing.extend(economics["missing_fields"])
        if not body.economics.source or not fresh(body.economics.observed_at, 30):
            missing.append("有效费用报价与来源（30天有效期）")
        if economics["complete"]:
            if body.economics.initial_quantity < (body.moq or 1):
                failures.append("首批数量低于MOQ")
            if Decimal(economics["initial_cash_unrounded"]) > constraints.budget:
                failures.append("首批现金需求超预算")
            if Decimal(economics["contribution_profit_unrounded"]) / body.economics.net_revenue < constraints.min_margin:
                failures.append("基准贡献利润率不足")
            if Decimal(economics["conservative_profit_unrounded"]) < 0:
                failures.append("保守情景亏损")
    status = "eliminated" if failures else "awaiting_evidence" if missing else "ready_for_trial"
    score = None
    dimensions = {}
    if status == "ready_for_trial":
        dimensions = {"demand": body.demand.score, "competition": body.competition.score,
                      "profit": min(100, max(0, economics["contribution_margin"]*2)),
                      "supply": 100*(1-body.lead_time_days/max(1, constraints.max_lead_time_days)*0.5),
                      "differentiation": body.differentiation.score}
        score = round(sum(dimensions[k]*w for k, w in {"demand": .25, "competition": .20, "profit": .25, "supply": .15, "differentiation": .15}.items()), 1)
    basis = {"candidate": candidate, "constraints": constraints.model_dump(mode="json")}
    version = hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {"candidate_id": candidate["id"], "name": body.name, "platform": body.platform, "market": body.market,
            "category": body.category, "status": status, "score": score, "dimensions": dimensions,
            "score_basis": "需求、竞争、差异化分数为商家录入；规则评分不代表市场销量或盈利概率",
            "score_comparison_scope": "仅比较同品类、平台和市场的完整候选", "missing_fields": sorted(set(missing)),
            "elimination_reasons": failures, "economics": economics, "context_version": version,
            "evidence_snapshot": basis, "next_step": "补齐资料并复算" if missing else "核对淘汰原因" if failures else "确认试销预算和止损条件"}


async def execute_product_selection(run, store):
    require_local_owner(run["owner"])
    validate_local_context(run["context"])
    body = SelectionRequest.model_validate({**run["context"], "idempotency_key": run["id"]})
    constraints = body.constraints.model_dump(mode="json")
    items = [evaluate_candidate(get_candidate(cid), constraints) for cid in dict.fromkeys(body.candidate_ids)]
    # Incomplete candidates retain null scores; no renormalisation manufactures rankings.
    items.sort(key=lambda item: (item["status"] != "ready_for_trial", item["category"], -(item["score"] or 0)))
    result = {"summary": f"已分析{len(items)}个候选：{sum(i['status']=='ready_for_trial' for i in items)}个可拟定试销计划，"
              f"{sum(i['status']=='awaiting_evidence' for i in items)}个待补证，{sum(i['status']=='eliminated' for i in items)}个已淘汰。",
              "selection": {"items": items, "constraints": constraints, "observed_at": now(), "rule_version": "selection-v1"}}
    store.artifact(run["id"], "selection_evidence", result["selection"], run["lease_owner"])
    return "completed", result


def save_trial(candidate_id, body):
    with DatabaseManager().get_connection() as c:
        c.execute("BEGIN IMMEDIATE")
        current = evaluate_candidate(get_candidate(candidate_id), body.constraints.model_dump(mode="json"))
        if current["context_version"] != body.context_version:
            raise ValueError("候选资料或约束已变化，请重新分析")
        if current["status"] != "ready_for_trial":
            raise ValueError("候选未通过证据和约束检查，不能立项")
        economic = UnitEconomicsInput.model_validate(current["evidence_snapshot"]["candidate"]["economics"])
        actual = calculate_economics(economic.model_copy(update={"initial_quantity": body.quantity,
            "advertising_cost": body.advertising_budget / body.quantity, "target_margin": body.target_margin}))
        if body.quantity < current["evidence_snapshot"]["candidate"]["moq"]:
            raise ValueError("试销数量低于MOQ")
        if body.max_cash > body.constraints.budget or body.advertising_budget > body.max_cash:
            raise ValueError("试销预算超过商家限制")
        cash = Decimal(actual["initial_cash_unrounded"])
        if cash > body.max_cash:
            raise ValueError("试销数量与广告预算的现金需求超过上限")
        if Decimal(actual["contribution_profit_unrounded"]) / economic.net_revenue < body.target_margin:
            raise ValueError("试销目标利润率高于当前测算")
        encoded = body.model_dump_json()
        old = rows(c.execute("SELECT * FROM selection_trials WHERE candidate_id=? AND status='draft'", (candidate_id,)))
        if old:
            if old[0]["plan_json"] != encoded:
                raise ValueError("该候选已有不同的试销草稿，请先处理原计划")
            c.commit()
            return {**old[0], "plan": json.loads(old[0]["plan_json"]), "snapshot": json.loads(old[0]["snapshot_json"])}
        trial_id = uuid.uuid4().hex
        c.execute("INSERT INTO selection_trials VALUES (?,?,?,?,?,?)",
                  (trial_id, candidate_id, json.dumps(current, ensure_ascii=False), encoded, "draft", now()))
        c.commit()
    return {"id": trial_id, "candidate_id": candidate_id, "status": "draft", "plan": body.model_dump(mode="json"),
            "snapshot": current, "message": "已保存本地试销草稿，未采购、上架或投放"}


def list_trials():
    return [{"id": r["id"], "candidate_id": r["candidate_id"], "status": r["status"], "plan": json.loads(r["plan_json"]),
             "created_at": r["created_at"]} for r in rows(DatabaseManager()._get_conn().execute("SELECT * FROM selection_trials ORDER BY created_at DESC"))]
