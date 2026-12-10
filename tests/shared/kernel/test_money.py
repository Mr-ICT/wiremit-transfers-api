from decimal import Decimal

import pytest

from app.shared.kernel.money import calculate_fee


@pytest.mark.parametrize(
    "amount, expected_fee",
    [
        (Decimal("10.00"), Decimal("2.00")),
        (Decimal("50.00"), Decimal("2.00")),
        (Decimal("66.67"), Decimal("2.00")),
        (Decimal("100.00"), Decimal("3.00")),
        (Decimal("1000.00"), Decimal("30.00")),
        (Decimal("83.50"), Decimal("2.51")),
        (Decimal("123.45"), Decimal("3.70")),
    ],
    ids=[
        "minimum_floor_at_10",
        "minimum_floor_at_50",
        "just_above_floor_before_rounding",
        "three_percent_not_thirty",
        "upper_boundary",
        "half_up_on_exact_half_cent",
        "cents_kept_not_whole_dollars",
    ],
)
def test_calculate_fee(amount: Decimal, expected_fee: Decimal) -> None:
    assert calculate_fee(amount) == expected_fee


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("9.99"),
        Decimal("1000.01"),
        Decimal("-5.00"),
    ],
    ids=["below_min", "above_max", "negative"],
)
def test_calculate_fee_rejects_out_of_range(amount: Decimal) -> None:
    with pytest.raises(ValueError, match="between 10.00 and 1000.00"):
        calculate_fee(amount)


def test_calculate_fee_rejects_too_many_decimals() -> None:
    with pytest.raises(ValueError, match="at most 2 decimal places"):
        calculate_fee(Decimal("10.001"))


def test_calculate_fee_rejects_non_decimal() -> None:
    with pytest.raises(TypeError, match="must be a Decimal"):
        calculate_fee(100.00)  # type: ignore[arg-type]


def test_total_equals_amount_plus_fee() -> None:
    amount = Decimal("250.00")
    fee = calculate_fee(amount)
    total = amount + fee
    assert total == Decimal("257.50")
