from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def format_cop(value, *, with_suffix=False) -> str:
    try:
        amount = Decimal(str(value if value is not None else 0)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    except (InvalidOperation, TypeError, ValueError):
        return str(value)
    formatted = f"${int(amount):,}".replace(",", ".")
    return f"{formatted} COP" if with_suffix else formatted


def normalize_phone_digits(value: str) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def format_phone_display(value: str) -> str:
    digits = normalize_phone_digits(value)
    if len(digits) == 12 and digits.startswith("57"):
        return f"+{digits[:2]} {digits[2:5]} {digits[5:8]} {digits[8:]}"
    return f"+{digits}" if digits else ""
