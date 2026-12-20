"""Fixed money rules. Changing any of these is a deliberate, reviewed code change.

Money is integer micro-dollars (1,000,000 = $1) and payout amounts are integer cents. No floats anywhere.
"""
GB = 1_000_000_000  # decimal gigabyte
RATE_MICROS_PER_GB = 100_000  # $0.10 per GB paid to the user (placeholder until partner contracts exist)
MICROS_PER_CENT = 10_000
DAILY_CAP_BYTES = 100 * GB  # hard server-side ceiling
DAILY_CAP_MICROS = 10_000_000  # $10 per user per UTC day (= 100 GB at the rate above)
DEFAULT_USER_CAP_GB = 10
FEE_PERCENT = 20  # withdrawal fee, taken from the amount withdrawn
MIN_PAYOUT_CENTS = 500


def earning_micros(nbytes: int) -> int:
    """Micro-dollars earned for `nbytes`, rounded down (a report under 10 KB earns zero)."""
    return nbytes * RATE_MICROS_PER_GB // GB


def fee_cents(gross_cents: int) -> int:
    """20% of the gross payout, rounded half up to the cent."""
    return (gross_cents * FEE_PERCENT + 50) // 100


def net_cents(gross_cents: int) -> int:
    return gross_cents - fee_cents(gross_cents)
