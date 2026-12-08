"""Deterministic rental yield and property appreciation estimates using Decimal."""

from decimal import Decimal, InvalidOperation, Overflow, ROUND_HALF_UP
import logging
import math

from data.schemas import ROIResult

logger = logging.getLogger(__name__)
_CENT = Decimal("0.01")
_PCT_4DP = Decimal("0.0001")


class ROIEstimationError(ValueError):
    """Raised when return-estimation inputs are invalid."""


def _to_decimal(name: str, value: float | int | Decimal) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ROIEstimationError(f"{name} must be a finite number")
    if isinstance(value, float) and not math.isfinite(value):
        raise ROIEstimationError(f"{name} must be a finite number")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise ROIEstimationError(f"{name} must be a finite number") from exc
    if not dec.is_finite():
        raise ROIEstimationError(f"{name} must be a finite number")
    return dec


def _quantize(value: Decimal, quantum: Decimal) -> Decimal:
    try:
        return value.quantize(quantum, rounding=ROUND_HALF_UP)
    except (InvalidOperation, Overflow) as exc:
        raise ROIEstimationError(
            "assumptions produce a result outside the supported numeric range"
        ) from exc


def roi_estimator(
    purchase_price: float | Decimal,
    monthly_rent: float | Decimal,
    annual_appreciation_pct: float | Decimal,
    horizon_years: int,
) -> ROIResult:
    """Estimate gross yield and appreciation from explicit user-supplied inputs using Decimal.

    Current monthly rent is annualized to calculate gross yield. Property value
    compounds annually at the supplied appreciation rate. The estimate excludes
    vacancy, costs, taxes, and financing.
    """
    price_dec = _to_decimal("purchase_price", purchase_price)
    rent_dec = _to_decimal("monthly_rent", monthly_rent)
    appreciation_rate_dec = _to_decimal(
        "annual_appreciation_pct", annual_appreciation_pct
    )

    if price_dec <= Decimal("0"):
        raise ROIEstimationError("purchase_price must be greater than zero")
    if rent_dec < Decimal("0"):
        raise ROIEstimationError("monthly_rent cannot be negative")
    if appreciation_rate_dec <= Decimal("-100"):
        raise ROIEstimationError("annual_appreciation_pct must be greater than -100")
    if isinstance(horizon_years, bool) or not isinstance(horizon_years, int):
        raise ROIEstimationError("horizon_years must be a whole number")
    if horizon_years <= 0:
        raise ROIEstimationError("horizon_years must be greater than zero")

    annual_rent_dec = rent_dec * Decimal("12")
    try:
        growth_factor = (
            Decimal("1") + appreciation_rate_dec / Decimal("100")
        ) ** horizon_years
        projected_value_dec = price_dec * growth_factor
    except (Overflow, InvalidOperation) as exc:
        raise ROIEstimationError(
            "assumptions produce a projected value outside the supported numeric range"
        ) from exc

    gross_yield_dec = (annual_rent_dec / price_dec) * Decimal("100")
    total_appreciation_dec = (
        (projected_value_dec / price_dec) - Decimal("1")
    ) * Decimal("100")

    price_q = _quantize(price_dec, _CENT)
    annual_rent_q = _quantize(annual_rent_dec, _CENT)
    gross_yield_q = _quantize(gross_yield_dec, _PCT_4DP)
    projected_value_q = _quantize(projected_value_dec, _CENT)
    appreciation_q = _quantize(total_appreciation_dec, _PCT_4DP)

    result = ROIResult(
        purchase_price=float(price_q),
        estimated_annual_rent=float(annual_rent_q),
        gross_yield_pct=float(gross_yield_q),
        projected_value=float(projected_value_q),
        appreciation_pct=float(appreciation_q),
        horizon_years=horizon_years,
        assumptions={
            "monthly_rent_egp": float(rent_dec),
            "annual_appreciation_pct": float(appreciation_rate_dec),
            "horizon_years": horizon_years,
            "annual_rent_calculated_as_monthly_rent_times_12": True,
            "appreciation_compounded_annually": True,
            "excludes_vacancy_costs_taxes_and_financing": True,
        },
    )
    logger.info(
        "Estimated property return",
        extra={
            "purchase_price": result.purchase_price,
            "gross_yield_pct": result.gross_yield_pct,
            "horizon_years": result.horizon_years,
        },
    )
    return result