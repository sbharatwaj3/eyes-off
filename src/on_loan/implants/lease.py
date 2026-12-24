from __future__ import annotations

from on_loan.contracts import LeaseState, LeaseView, OpticsTier


class LeaseManager:
    """Pure functions over LeaseState. `minute` is always the elapsed minute after the action."""

    @staticmethod
    def initial(start_blind: bool = False) -> LeaseState:
        raise NotImplementedError

    @staticmethod
    def tier_at(lease: LeaseState, minute: int) -> OpticsTier:
        raise NotImplementedError

    @staticmethod
    def refresh(lease: LeaseState, minute: int) -> LeaseState:
        """Recompute `tier` for this minute."""
        raise NotImplementedError

    @staticmethod
    def record_move(lease: LeaseState, minute: int) -> LeaseState:
        """Count one successful move; the second one bounces the payment at `minute`."""
        raise NotImplementedError

    @staticmethod
    def renew_blocked_reason(lease: LeaseState, credits: int) -> str | None:
        raise NotImplementedError

    @staticmethod
    def renew(lease: LeaseState, minute: int) -> LeaseState:
        raise NotImplementedError

    @staticmethod
    def kestrel_bypass(lease: LeaseState, minute: int) -> LeaseState:
        raise NotImplementedError

    @staticmethod
    def vexcorp_unlock(lease: LeaseState) -> LeaseState:
        raise NotImplementedError

    @staticmethod
    def view(lease: LeaseState, minute: int, credits: int) -> LeaseView:
        raise NotImplementedError
