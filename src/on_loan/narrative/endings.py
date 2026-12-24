from __future__ import annotations

from on_loan.contracts import EndingId, EngineSnapshot


def evaluate_ending(snapshot: EngineSnapshot) -> EndingId | None:
    """Second strike, then cutoff, then a valid handoff."""
    world, parcel = snapshot.world, snapshot.world.parcel
    if world.intercept_strikes >= 2:
        return EndingId.REPO_FLATLINED
    if world.elapsed_minutes >= world.cutoff_minutes:
        return EndingId.DEAD_DROP_MISSED
    if parcel.fenced:
        return EndingId.BLACK_MARKET_FENCE
    at_destination = world.current_node_id == world.destination_node_id
    if parcel.extracted or (at_destination and parcel.manifest_transmitted):
        return EndingId.COMPANY_ASSET
    if not (at_destination and parcel.seal_intact):
        return None
    if snapshot.lease.renewals_purchased >= 1 or snapshot.favors_owed >= 2:
        return EndingId.INDENTURED_EYES
    return EndingId.GHOST_COURIER


def delivery_choices(snapshot: EngineSnapshot) -> tuple[str, ...]:
    """Plain-language ways this run can still end well, given the seal and the manifest."""
    parcel = snapshot.world.parcel
    if parcel.seal_intact:
        return ("Get the sealed parcel to the Pier 9 locker before 04:00.",)
    if parcel.manifest_transmitted:
        return (
            "Reach the Corporate Checkpoint and ask VEX-09 for extraction from the comm.",
            "Or carry the parcel to Pier 9, where VexCorp will collect it.",
        )
    when = "from the comm" if snapshot.lease.bounce_minute is not None else "once Dispatch calls"
    buyer = (
        "Meet Tiko's buyer at the Relay Dish Array"
        if "fence_offer" in snapshot.world.unlocked_flags
        else "Ask Tiko for a buyer"
    )
    return (
        f"Transmit the manifest to VEX-09 {when}, then reach the Corporate Checkpoint or Pier 9.",
        f"{buyer}, and send VexCorp nothing.",
    )
