"""Deterministic developer installment and bank mortgage calculations using Decimal."""

from decimal import Decimal, InvalidOperation, Overflow, ROUND_HALF_UP
import logging
import math

from data.schemas import PlanResult

logger = logging.getLogger(__name__)
_CENT = Decimal("0.01")


class InstallmentCalculationError(ValueError):
    """Raised when an installment plan input is invalid."""


def _to_decimal(name: str, value: float | int | Decimal) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise InstallmentCalculationError(f"{name} must be a finite number")
    if isinstance(value, float) and not math.isfinite(value):
        raise InstallmentCalculationError(f"{name} must be a finite number")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise InstallmentCalculationError(f"{name} must be a finite number") from exc
    if not dec.is_finite():
        raise InstallmentCalculationError(f"{name} must be a finite number")
    return dec


def _quantize_money(value: Decimal) -> Decimal:
    try:
        return value.quantize(_CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, Overflow) as exc:
        raise InstallmentCalculationError(
            "inputs produce an installment outside the supported numeric range"
        ) from exc


def installment_calc(
    price: float | Decimal,
    down_payment_pct: float | Decimal,
    years: float | Decimal,
    annual_rate: float | Decimal = 0.0,
) -> PlanResult:
    """Calculate a plan using exact Decimal arithmetic; ``annual_rate`` is a decimal fraction (e.g. 0.08).

    A zero rate splits principal into equal monthly installments. Positive rates
    use monthly amortization. Inputs are EGP, percent for down_payment_pct, and
    years for duration.
    """
    price_dec = _to_decimal("price", price)
    down_pct_dec = _to_decimal("down_payment_pct", down_payment_pct)
    years_dec = _to_decimal("years", years)
    rate_dec = _to_decimal("annual_rate", annual_rate)

    if price_dec <= Decimal("0"):
        raise InstallmentCalculationError("price must be greater than zero")
    if not (Decimal("0") <= down_pct_dec < Decimal("100")):
        raise InstallmentCalculationError(
            "down_payment_pct must be at least 0 and less than 100"
        )
    if years_dec <= Decimal("0"):
        raise InstallmentCalculationError("years must be greater than zero")
    if rate_dec < Decimal("0"):
        raise InstallmentCalculationError("annual_rate cannot be negative")

    month_count = years_dec * Decimal("12")
    rounded_months = int(month_count.to_integral_value(rounding=ROUND_HALF_UP))
    if abs(month_count - Decimal(rounded_months)) > Decimal("1e-9") or rounded_months <= 0:
        raise InstallmentCalculationError(
            "years must result in a whole number of monthly installments"
        )
    months = rounded_months

    down_payment_raw = price_dec * down_pct_dec / Decimal("100")
    financed_raw = price_dec - down_payment_raw
    monthly_rate = rate_dec / Decimal("12")

    if monthly_rate == Decimal("0"):
        monthly_payment_raw = financed_raw / Decimal(months)
    else:
        try:
            factor = (Decimal("1") + monthly_rate) ** months
            denominator = factor - Decimal("1")
            if denominator == Decimal("0"):
                raise InstallmentCalculationError(
                    "inputs produce an installment outside the supported numeric range"
                )
            monthly_payment_raw = financed_raw * monthly_rate * factor / denominator
        except (Overflow, InvalidOperation, ZeroDivisionError) as exc:
            raise InstallmentCalculationError(
                "inputs produce an installment outside the supported numeric range"
            ) from exc

    price_q = _quantize_money(price_dec)
    down_payment_q = _quantize_money(down_payment_raw)
    financed_q = _quantize_money(financed_raw)
    monthly_payment_q = _quantize_money(monthly_payment_raw)
    total_paid_q = _quantize_money(down_payment_q + monthly_payment_q * Decimal(months))
    total_interest_q = _quantize_money(total_paid_q - price_q)

    rate_pct_display = (rate_dec * Decimal("100")).quantize(_CENT, rounding=ROUND_HALF_UP)
    schedule_summary = (
        f"{months} monthly installments of EGP {monthly_payment_q:,.2f}; "
        f"down payment EGP {down_payment_q:,.2f}; annual rate "
        f"{rate_pct_display:.2f}%."
    )

    result = PlanResult(
        price=float(price_q),
        down_payment=float(down_payment_q),
        financed_amount=float(financed_q),
        monthly_payment=float(monthly_payment_q),
        total_paid=float(total_paid_q),
        total_interest=float(total_interest_q),
        annual_rate=float(rate_dec),
        years=float(years_dec),
        schedule_summary=schedule_summary,
    )
    logger.info(
        "Calculated installment plan",
        extra={
            "price": result.price,
            "annual_rate": result.annual_rate,
            "years": result.years,
            "monthly_payment": result.monthly_payment,
        },
    )
    return result