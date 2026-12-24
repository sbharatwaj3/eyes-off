import pytest
from factories import make_snapshot

from on_loan.contracts import (
    ContactId,
    EndingId,
    FavorRecord,
    LeaseState,
    ParcelState,
)
from on_loan.narrative import delivery_choices, evaluate_ending

SEALED = ParcelState()
CRACKED = ParcelState(seal_intact=False)
SENT = ParcelState(seal_intact=False, manifest_transmitted=True)
FENCED = ParcelState(seal_intact=False, fenced=True)
EXTRACTED = ParcelState(seal_intact=False, manifest_transmitted=True, extracted=True)
BOUNCED = LeaseState(bounce_minute=9)


def favors(count):
    return tuple(
        FavorRecord(contact=ContactId.MARROW, description="a favor", is_owed_favor=True) for _ in range(count)
    )


# --- endings ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("world", "changes", "expected"),
    [
        ({}, {}, None),
        ({"current_node_id": "N14"}, {}, EndingId.GHOST_COURIER),
        ({"current_node_id": "N14"}, {"records": favors(1)}, EndingId.GHOST_COURIER),
        ({"current_node_id": "N14"}, {"records": favors(2)}, EndingId.INDENTURED_EYES),
        ({"current_node_id": "N14"}, {"lease": LeaseState(renewals_purchased=1)}, EndingId.INDENTURED_EYES),
        ({"current_node_id": "N14", "parcel": SENT}, {}, EndingId.COMPANY_ASSET),
        ({"current_node_id": "N14", "parcel": CRACKED}, {}, None),
        ({"current_node_id": "N05", "parcel": SENT}, {}, None),
        ({"current_node_id": "N05", "parcel": EXTRACTED}, {}, EndingId.COMPANY_ASSET),
        ({"current_node_id": "N11", "parcel": FENCED}, {}, EndingId.BLACK_MARKET_FENCE),
        ({"intercept_strikes": 1}, {}, None),
        ({"intercept_strikes": 2}, {}, EndingId.REPO_FLATLINED),
        ({"current_node_id": "N14", "elapsed_minutes": 89}, {}, EndingId.GHOST_COURIER),
        ({"current_node_id": "N14", "elapsed_minutes": 90}, {}, EndingId.DEAD_DROP_MISSED),
        ({"parcel": FENCED, "elapsed_minutes": 90}, {}, EndingId.DEAD_DROP_MISSED),
        ({"intercept_strikes": 2, "elapsed_minutes": 95}, {}, EndingId.REPO_FLATLINED),
        ({"intercept_strikes": 2, "parcel": FENCED}, {}, EndingId.REPO_FLATLINED),
    ],
)
def test_ending_rules_and_precedence(world, changes, expected):
    assert evaluate_ending(make_snapshot(world=world, **changes)) is expected


def test_paid_credits_are_not_favors():
    paid = tuple(FavorRecord(contact=ContactId.MARROW, description="paid", cost_credits=30) for _ in range(2))
    snapshot = make_snapshot(world={"current_node_id": "N14"}, records=paid)
    assert evaluate_ending(snapshot) is EndingId.GHOST_COURIER


@pytest.mark.parametrize(
    ("world", "lease", "mentions"),
    [
        ({}, BOUNCED, [["Pier 9", "sealed"]]),
        ({"parcel": CRACKED}, BOUNCED, [["VEX-09", "comm"], ["Tiko", "buyer"]]),
        ({"parcel": CRACKED}, LeaseState(), [["VEX-09", "once Dispatch calls"], ["Tiko", "buyer"]]),
        (
            {"parcel": CRACKED, "unlocked_flags": frozenset({"fence_offer"})},
            BOUNCED,
            [["VEX-09"], ["Tiko", "Relay Dish Array"]],
        ),
        ({"parcel": SENT}, BOUNCED, [["Corporate Checkpoint"], ["Pier 9"]]),
    ],
)
def test_delivery_choices_match_the_parcel(world, lease, mentions):
    choices = delivery_choices(make_snapshot(world=world, lease=lease))
    assert len(choices) == len(mentions)
    for choice, words in zip(choices, mentions, strict=True):
        assert all(word in choice for word in words), choice
