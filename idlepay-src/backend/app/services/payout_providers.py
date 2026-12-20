from typing import Callable, Protocol


class PayoutProvider(Protocol):
    def send(self, *, payout_id: str, method: str, destination: str, amount_cents: int) -> str:
        """Send `amount_cents` to `destination` and return the provider's reference.

        `payout_id` must be passed to the provider as its idempotency key so a retry after a crash
        cannot pay twice.
        """


# Real providers must be added here after review: name -> factory. Nothing is registered by default,
# and PAYOUTS_ENABLED stays false, so this code can never move real money until you decide to.
PROVIDERS: dict[str, Callable[[], PayoutProvider]] = {}
