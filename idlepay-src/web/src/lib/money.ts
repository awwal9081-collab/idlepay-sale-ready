// Shared constants and formatting. Kept free of "use client" so server components can import it.
// Money is stored as integer micro-dollars (1,000,000 = $1) to avoid float drift.
export const RATE_MICROS_PER_GB = 100_000; // $0.10 / GB (placeholder rate)
export const DAILY_MAX_GB = 100; // = $10 per day maximum
export const FEE_PERCENT = 20; // withdrawal fee, taken from the amount withdrawn
export const MIN_PAYOUT_CENTS = 500;

export const feeCents = (grossCents: number) => Math.round((grossCents * FEE_PERCENT) / 100);
export const usd = (micros: number, digits = 2) => `$${(micros / 1_000_000).toFixed(digits)}`;
export const usdCents = (cents: number) => `$${(cents / 100).toFixed(2)}`;
