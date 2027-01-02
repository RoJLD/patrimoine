"""What a protocol's reader gives back: the lines held and owed, and how far a debt is from a liquidation."""

from __future__ import annotations

from dataclasses import dataclass

NOW, SEVEN_DAYS = "now", "seven_days"   # what a yearly rate rests on: the rate of this block, or what was earned


@dataclass(frozen=True)
class Line:
    symbol: str
    asset: str
    amount: float
    usd: float | None    # None: no price for this token, and the value is then said unknown, never zero
    rate: float | None   # over a year, compounded: 0.03 is 3 %. Rewards paid in another token are not in it
    collateral: bool = False
    basis: str = NOW


@dataclass(frozen=True)
class Account:
    protocol: str
    supplied: list[Line]
    borrowed: list[Line]
    health_factor: float | None      # None without a debt
    market: str | None = None        # which of the protocol's markets or vaults; None when it has one account for all

    @property
    def fall_to_liquidation(self) -> float | None:
        """By how much the whole collateral can fall, the debt not moving, before a liquidation: 0.25 is 25 %."""
        return None if self.health_factor is None else max(0.0, 1.0 - 1.0 / max(self.health_factor, 1.0))


def total_usd(lines: list[Line]) -> float | None:
    """The lines added up; None as soon as one has no price."""
    known = [x.usd for x in lines if x.usd is not None]
    return sum(known) if len(known) == len(lines) else None
