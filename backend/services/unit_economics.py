"""Deterministic per-unit contribution economics; missing costs are never zero."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

Money = Annotated[Decimal, Field(ge=0, le=1_000_000_000, allow_inf_nan=False), PlainSerializer(float, return_type=float, when_used="json")]
Rate = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False), PlainSerializer(float, return_type=float, when_used="json")]
COST_FIELDS = ("purchase_cost", "packaging_cost", "inbound_shipping", "duties", "fulfillment_cost",
               "storage_cost", "advertising_cost", "after_sales_loss", "payment_cost")


class UnitEconomicsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    net_revenue: Money = Field(gt=0)
    purchase_cost: Money | None = None
    packaging_cost: Money | None = None
    inbound_shipping: Money | None = None
    duties: Money | None = None
    platform_fee_rate: Rate | None = None
    fulfillment_cost: Money | None = None
    storage_cost: Money | None = None
    advertising_cost: Money | None = None
    after_sales_loss: Money | None = None
    payment_cost: Money | None = None
    target_margin: Rate = Decimal("0.15")
    initial_quantity: int = Field(default=1, ge=1, le=1_000_000)
    fixed_launch_cost: Money = Decimal(0)
    cash_buffer: Money = Decimal(0)
    source: str = Field(default="", max_length=1000)
    observed_at: str = Field(default="", max_length=100)
    estimated: bool = True


def rounded(value):
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calculate_economics(body: UnitEconomicsInput):
    missing = [k for k in (*COST_FIELDS, "platform_fee_rate") if getattr(body, k) is None]
    result = {"currency": body.currency, "missing_fields": missing, "complete": not missing,
              "input": body.model_dump(mode="json"), "basis": "单位贡献利润，非会计净利润",
              "refund_basis": "净收入尚未扣退款；全部退款增量净损失计入 after_sales_loss，勿重复扣减"}
    if missing:
        return {**result, "contribution_profit": None, "contribution_margin": None, "scenarios": []}

    def scenario(name, price_factor, inbound_factor, ad_factor):
        revenue = body.net_revenue * price_factor
        fees = revenue * body.platform_fee_rate
        costs = {k: getattr(body, k) for k in COST_FIELDS}
        costs["inbound_shipping"] *= inbound_factor
        costs["advertising_cost"] *= ad_factor
        total = sum(costs.values()) + fees
        profit = revenue - total
        return {"name": name, "net_revenue": rounded(revenue), "platform_fee": rounded(fees),
                "total_variable_cost": rounded(total), "contribution_profit": rounded(profit),
                "contribution_margin": rounded(profit / revenue * 100),
                "cost_breakdown": {k: rounded(v) for k, v in costs.items()}}

    scenarios = [scenario("base", Decimal(1), Decimal(1), Decimal(1)),
                 scenario("conservative", Decimal("0.9"), Decimal("1.2"), Decimal("1.4")),
                 scenario("optimistic", Decimal("1.05"), Decimal(1), Decimal("0.9"))]
    # ROAS assumes the sales amount and net revenue use the same basis and all orders are ad-attributed.
    base = scenarios[0]
    exact_total = sum(getattr(body, k) for k in COST_FIELDS) + body.net_revenue * body.platform_fee_rate
    conservative_revenue = body.net_revenue * Decimal("0.9")
    conservative_cost = (exact_total - body.net_revenue * body.platform_fee_rate
                         + conservative_revenue * body.platform_fee_rate
                         + body.inbound_shipping * Decimal("0.2") + body.advertising_cost * Decimal("0.4"))
    pre_ad = body.net_revenue - exact_total + body.advertising_cost
    ad_cap = pre_ad - body.net_revenue * body.target_margin
    quantity = body.initial_quantity
    cash = ((body.purchase_cost + body.packaging_cost + body.inbound_shipping + body.duties
             + body.advertising_cost) * quantity + body.fixed_launch_cost + body.cash_buffer)
    return {**result, **{k: base[k] for k in ("total_variable_cost", "contribution_profit", "contribution_margin")},
            "scenarios": scenarios, "break_even_ad_cost": rounded(pre_ad), "target_ad_cost": rounded(ad_cap),
            "break_even_roas": rounded(body.net_revenue / pre_ad) if pre_ad > 0 else None,
            "target_roas": rounded(body.net_revenue / ad_cap) if ad_cap > 0 else None,
            "initial_cash_required": rounded(cash), "cash_basis": "采购包装、头程税费、推广、固定启动成本及缓冲；非全部会计费用",
            "contribution_profit_unrounded": str(body.net_revenue - exact_total),
            "conservative_profit_unrounded": str(conservative_revenue - conservative_cost),
            "initial_cash_unrounded": str(cash),
            "warnings": (["保守情景亏损，建议先补证或调整参数"] if conservative_revenue < conservative_cost else [])
                        + (["该目标利润率在当前成本下不可达"] if ad_cap < 0 else [])}
