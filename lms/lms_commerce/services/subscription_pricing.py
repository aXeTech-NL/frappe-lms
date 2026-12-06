"""Amounts are EUR totals, never per-month equivalents of an annual debit."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def prices(monthly, discount=0):
	cent = Decimal("0.01")
	try:
		monthly, discount = Decimal(str(monthly)), Decimal(str(discount or 0))
		if not (0 < monthly <= 999999 and monthly == monthly.quantize(cent) and 0 <= discount < 100):
			raise ValueError
		annual = (monthly * 12 * (1 - discount / 100)).quantize(cent, rounding=ROUND_HALF_UP)
		if annual <= 0:
			raise ValueError
	except (ValueError, InvalidOperation) as exc:
		raise ValueError("Invalid monthly price or annual discount") from exc
	return {
		"monthly": format(monthly, ".2f"),
		"annual": format(annual, ".2f"),
		"saving": format(monthly * 12 - annual, ".2f"),
	}
