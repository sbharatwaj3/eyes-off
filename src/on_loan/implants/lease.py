from __future__ import annotations

from on_loan.contracts import RENEWAL_COST, LeaseState, LeaseView, OpticsTier

STAGE_MINUTES = 12  # length of the Tier 2 stage and of the Tier 1 stage
TOPUP_MINUTES = 10
BYPASS_MINUTES = 15

_STATUS = {
    OpticsTier.FULL_LEASE: "FULL LEASE",
    OpticsTier.THROTTLED: "THROTTLED",
    OpticsTier.DELINQUENT: "DELINQUENT",
    OpticsTier.REPO_BLACKOUT: "REPO BLACKOUT",
}


def _base_tier(lease: LeaseState, minute: int) -> OpticsTier:
    if lease.bounce_minute is None:
        return OpticsTier.FULL_LEASE
    stage = max(0, minute - lease.bounce_minute) // STAGE_MINUTES
    return OpticsTier(max(0, OpticsTier.THROTTLED - stage))


class LeaseManager:
    """Pure functions over LeaseState. `minute` is always the elapsed minute after the action."""

    @staticmethod
    def initial(start_blind: bool = False) -> LeaseState:
        if not start_blind:
            return LeaseState()
        return LeaseState(
            tier=OpticsTier.REPO_BLACKOUT, grace_moves_remaining=0, bounce_minute=-2 * STAGE_MINUTES
        )

    @staticmethod
    def tier_at(lease: LeaseState, minute: int) -> OpticsTier:
        expiries = (lease.renewal_expires_at, lease.kestrel_bypass_expires_at)
        if lease.vexcorp_unlocked or any(e is not None and minute < e for e in expiries):
            return OpticsTier.FULL_LEASE
        return _base_tier(lease, minute)

    @staticmethod
    def refresh(lease: LeaseState, minute: int) -> LeaseState:
        """Recompute `tier` for this minute."""
        return lease.model_copy(update={"tier": LeaseManager.tier_at(lease, minute)})

    @staticmethod
    def record_move(lease: LeaseState, minute: int) -> LeaseState:
        """Count one successful move; the second one bounces the payment at `minute`."""
        left = lease.grace_moves_remaining - 1
        if left < 0:
            return lease
        update = {"grace_moves_remaining": left}
        if left == 0:
            update["bounce_minute"] = minute
        return LeaseManager.refresh(lease.model_copy(update=update), minute)

    @staticmethod
    def renew_blocked_reason(lease: LeaseState, credits: int) -> str | None:
        if lease.vexcorp_unlocked:
            return "VexCorp already covers your optics."
        if lease.bounce_minute is None:
            return "Your lease is paid up."
        if credits < RENEWAL_COST:
            return f"A top-up costs {RENEWAL_COST}₵."
        return None

    @staticmethod
    def renew(lease: LeaseState, minute: int) -> LeaseState:
        expires = max(minute, lease.renewal_expires_at or 0) + TOPUP_MINUTES
        update = {"renewal_expires_at": expires, "renewals_purchased": lease.renewals_purchased + 1}
        return LeaseManager.refresh(lease.model_copy(update=update), minute)

    @staticmethod
    def kestrel_bypass(lease: LeaseState, minute: int) -> LeaseState:
        if lease.kestrel_bypass_used:
            return lease
        update = {"kestrel_bypass_expires_at": minute + BYPASS_MINUTES, "kestrel_bypass_used": True}
        return LeaseManager.refresh(lease.model_copy(update=update), minute)

    @staticmethod
    def vexcorp_unlock(lease: LeaseState) -> LeaseState:
        return lease.model_copy(update={"vexcorp_unlocked": True, "tier": OpticsTier.FULL_LEASE})

    @staticmethod
    def view(lease: LeaseState, minute: int, credits: int) -> LeaseView:
        tier = LeaseManager.tier_at(lease, minute)
        status = _STATUS[tier]
        if tier > _base_tier(lease, minute):
            if lease.vexcorp_unlocked:
                status += " (VEXCORP)"
            elif (lease.kestrel_bypass_expires_at or 0) > max(minute, lease.renewal_expires_at or 0):
                status += " (BYPASS)"
            else:
                status += " (TOP-UP)"

        boundaries = [lease.renewal_expires_at, lease.kestrel_bypass_expires_at]
        if lease.bounce_minute is not None:
            boundaries += [lease.bounce_minute + STAGE_MINUTES, lease.bounce_minute + 2 * STAGE_MINUTES]
        changes = (
            m - minute
            for m in sorted(b for b in boundaries if b is not None and b > minute)
            if LeaseManager.tier_at(lease, m) != tier
        )
        reason = LeaseManager.renew_blocked_reason(lease, credits)
        return LeaseView(
            status=status,
            minutes_to_change=next(changes, None),
            can_renew=reason is None,
            renew_blocked_reason=reason,
            renewals_purchased=lease.renewals_purchased,
        )
