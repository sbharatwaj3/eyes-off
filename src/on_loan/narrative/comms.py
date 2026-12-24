from __future__ import annotations

from importlib.resources import files
from typing import Annotated, Any, NamedTuple

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from on_loan.contracts import (
    CommEffect,
    CommMessage,
    CommRejection,
    ContactId,
    ContactView,
    DialogueOption,
    EndingId,
    EngineSnapshot,
    FavorRecord,
    HardwareMod,
    OpticsTier,
    ParcelReading,
    RunSummary,
    StoryTrigger,
    ViewportMode,
    clock_str,
)

PRICE = 30
FREE, FAVOR, PAID = "FREE", "1 Owed Favor", f"{PRICE}₵"


class _Rule(NamedTuple):
    """How an option is paid for, what it changes, and where it must be used."""

    contact: ContactId
    cost: str
    effect: dict[str, Any] = {}
    places: tuple[str, ...] = ()  # empty: works over the line from anywhere
    elsewhere: str = ""  # reason shown away from `places`


_SNIFFER_PLACES = (
    ("N03", "N10"),
    "Marrow keeps one at the Skybridge Gate and a spare on the Neon Scaffolding. Be at either.",
)
_CLINIC = (("N06",), "Kestrel works by hand. Come to the clinic.")
_COOP = (("N09",), "Tiko only does this face to face, at the coop.")
_OFF_PATCH = "You are off this contact's patch. Ask someone who works where you are standing."

_OVERRIDE = {"grant_flags": frozenset({"skybridge_override"})}
_SNIFFER = {"grant_mod": HardwareMod.RF_SNIFFER}
_STRIP = {"grant_mod": HardwareMod.THERMAL_STRIP}
_BYPASS = {"kestrel_bypass": True}
_TRADE = {"grant_flags": frozenset({"clue_traded"})}

_RULES = {
    "vex_transmit": _Rule(ContactId.VEXCORP, FREE, {"transmit_manifest": True}),
    "vex_extract": _Rule(
        ContactId.VEXCORP,
        FREE,
        {"extract": True},
        ("N05",),
        "Extraction is by appointment, at the Corporate Checkpoint.",
    ),
    "marrow_override_pay": _Rule(ContactId.MARROW, PAID, _OVERRIDE),
    "marrow_override_favor": _Rule(ContactId.MARROW, FAVOR, _OVERRIDE),
    "marrow_sniffer_pay": _Rule(ContactId.MARROW, PAID, _SNIFFER, *_SNIFFER_PLACES),
    "marrow_sniffer_favor": _Rule(ContactId.MARROW, FAVOR, _SNIFFER, *_SNIFFER_PLACES),
    "marrow_directions": _Rule(
        ContactId.MARROW, FREE, {}, ("N01", "N02", "N03", "N04", "N05", "N13"), _OFF_PATCH
    ),
    "kestrel_thermal_favor": _Rule(ContactId.KESTREL, FAVOR, _STRIP, *_CLINIC),
    "kestrel_thermal_clue": _Rule(ContactId.KESTREL, FREE, _STRIP | _TRADE, *_CLINIC),
    "kestrel_bypass_favor": _Rule(ContactId.KESTREL, FAVOR, _BYPASS, *_CLINIC),
    "kestrel_bypass_clue": _Rule(ContactId.KESTREL, FREE, _BYPASS | _TRADE, *_CLINIC),
    "kestrel_directions": _Rule(
        ContactId.KESTREL, FREE, {}, ("N01", "N02", "N06", "N07", "N08", "N12"), _OFF_PATCH
    ),
    "tiko_hatch": _Rule(ContactId.TIKO, FREE, {"grant_flags": frozenset({"rooftop_hatch_code"})}, *_COOP),
    "tiko_dashcam": _Rule(ContactId.TIKO, FAVOR, {"grant_mod": HardwareMod.KID_DASHCAM}, *_COOP),
    "tiko_offer": _Rule(ContactId.TIKO, FREE, {"grant_flags": frozenset({"fence_offer"})}),
    "tiko_fence": _Rule(
        ContactId.TIKO, FREE, {"fence": True}, ("N11",), "The buyer is waiting at the Relay Dish Array."
    ),
    "tiko_directions": _Rule(
        ContactId.TIKO, FREE, {}, ("N01", "N02", "N09", "N10", "N11", "N13"), _OFF_PATCH
    ),
    "sable_terms": _Rule(ContactId.SABLE, FREE),
}

_CLUE_OPTIONS = ("kestrel_thermal_clue", "kestrel_bypass_clue")
_VARIANTS = {ViewportMode.BLACKOUT: "blind", ViewportMode.THERMAL: "thermal", ViewportMode.RF: "rf"}
_READING_CLUES = {
    "warm": "parcel_warm",
    "beacon": "parcel_beacon",
    "pulse": "parcel_pulse",
    "sighted": None,
    "blind": None,
}

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class _Authored(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class _Room(_Authored):
    sighted: Text
    blind: Text
    thermal: Text
    rf: Text


class _Contact(_Authored):
    name: Text
    away: Text
    here: Text


class _Option(_Authored):
    label: Text
    reply: Text | dict[str, Text]  # a mapping is per node, for options with more than one place
    record: Text | None = None


class _Line(_Authored):
    sender: Text
    text: Text
    opened: Text | None = None  # said instead of `text` once the seal is broken
    urgent: bool = False


class _Reading(_Authored):
    sealed: Text
    opened: Text


class _Ending(_Authored):
    title: Text
    reward: int = Field(ge=0)
    outcome: Text
    epilogue: Text


class Dialogues(_Authored):
    """The authored text, checked against every id the code will look up."""

    rooms: dict[str, _Room]
    contacts: dict[str, _Contact]
    options: dict[str, _Option]
    story: dict[str, Annotated[tuple[_Line, ...], Field(min_length=1)]]
    parcel: dict[str, _Reading]
    endings: dict[str, _Ending]

    @model_validator(mode="after")
    def _covers_every_id(self) -> Dialogues:
        expected = {
            "rooms": [f"N{i:02d}" for i in range(1, 15)],
            "contacts": [c.value for c in ContactId],
            "options": _RULES,
            "story": [t.value for t in StoryTrigger],
            "parcel": _READING_CLUES,
            "endings": [e.value for e in EndingId],
        }
        for section, ids in expected.items():
            if wrong := set(ids) ^ set(getattr(self, section)):
                raise ValueError(f"{section}: missing or unknown {sorted(wrong)}")
        for option_id, rule in _RULES.items():
            option = self.options[option_id]
            nodes = set(option.reply) if isinstance(option.reply, dict) else set()
            if nodes != (set(rule.places) if len(rule.places) > 1 else set()):
                raise ValueError(f"options.{option_id}.reply: needs one text per place {rule.places}")
            if (option.record is None) != (rule.cost == FREE):
                raise ValueError(f"options.{option_id}.record: needed exactly when the option has a cost")
        return self


def parse_dialogues(text: str) -> Dialogues:
    """Safely parse and validate dialogue YAML. Raises ValueError naming the offending key."""
    try:
        return Dialogues.model_validate(yaml.safe_load(text))
    except yaml.YAMLError as error:
        raise ValueError(f"dialogues.yaml is not valid YAML: {error}") from error


def _hidden(option_id: str, snapshot: EngineSnapshot) -> bool:
    """Options whose very existence would spoil something the player has not reached."""
    if option_id == "vex_transmit":
        return snapshot.lease.bounce_minute is None  # set from turn 0 on a blind start
    if option_id in ("vex_extract", "tiko_offer", "tiko_fence"):
        return snapshot.world.parcel.seal_intact
    return option_id in _CLUE_OPTIONS and not snapshot.clues


def _refusal(option_id: str, snapshot: EngineSnapshot) -> str | None:
    """Why the option cannot be taken right now, or None if it can."""
    world, lease, parcel = snapshot.world, snapshot.lease, snapshot.world.parcel
    flags, rule = world.unlocked_flags, _RULES[option_id]
    mod = rule.effect.get("grant_mod")
    needs = (
        ("vex_transmit", not parcel.fenced, "The parcel has been sold. There is nothing left to transmit."),
        ("vex_transmit", not parcel.manifest_transmitted, "VEX-09 already has the manifest."),
        ("vex_transmit", not parcel.seal_intact, "The manifest is inside. Crack the seal first (Shift+P)."),
        ("vex_extract", parcel.manifest_transmitted, "Transmit the manifest first."),
        ("marrow_override", "skybridge_override" not in flags, "The badge gate already opens for you."),
        ("kestrel_bypass", not lease.kestrel_bypass_used, "It works once, and you have had it."),
        (
            "kestrel_bypass",
            not lease.vexcorp_unlocked,
            "VexCorp is running your eyes now. Nothing to bypass.",
        ),
        ("kestrel_bypass", lease.bounce_minute is not None, "Your lease is still paid. Nothing to bypass."),
        ("tiko_hatch", "rooftop_hatch_code" not in flags, "You already have the hatch code."),
        ("tiko_offer", "fence_offer" not in flags, "Tiko has already found you a buyer."),
        (
            ("tiko_offer", "tiko_fence"),
            not parcel.manifest_transmitted,
            "VexCorp has the manifest. No buyer.",
        ),
        ("tiko_fence", "fence_offer" in flags, "Ask Tiko to find a buyer first."),
        ("sable_terms", parcel.seal_intact, "Sable stopped answering when the seal broke."),
        (_CLUE_OPTIONS, "clue_traded" not in flags, "Kestrel already knows what you know."),
        (option_id, mod is None or mod.value not in world.owned_mods, "You already carry it."),
        (option_id, not rule.places or world.current_node_id in rule.places, rule.elsewhere),
        (
            option_id,
            rule.cost != PAID or world.credits >= PRICE,
            f"You have {world.credits}₵. This costs {PRICE}₵.",
        ),
    )
    return next((why for ids, met, why in needs if option_id.startswith(ids) and not met), None)


class NarrativeEngine:
    """Reads snapshots, returns text and explicit effects. Never mutates or stores run state."""

    def __init__(self) -> None:
        """Load and validate the packaged dialogues.yaml."""
        self.dialogues = parse_dialogues(
            files("on_loan.data").joinpath("dialogues.yaml").read_text(encoding="utf-8")
        )

    def room_prose(self, node_id: str, mode: ViewportMode) -> str:
        return getattr(self.dialogues.rooms[node_id], _VARIANTS.get(mode, "sighted"))

    def inspect_parcel(self, snapshot: EngineSnapshot) -> ParcelReading:
        if snapshot.active_mod is HardwareMod.THERMAL_STRIP:
            sense = "warm"
        elif snapshot.active_mod is HardwareMod.RF_SNIFFER:
            sense = "beacon"
        elif snapshot.world.listening:
            sense = "pulse"
        elif snapshot.active_mod is HardwareMod.NONE and snapshot.lease.tier is OpticsTier.REPO_BLACKOUT:
            sense = "blind"
        else:
            sense = "sighted"
        reading = self.dialogues.parcel[sense]
        text = reading.sealed if snapshot.world.parcel.seal_intact else reading.opened
        return ParcelReading(text=text, clue=_READING_CLUES[sense])

    def contacts(self, snapshot: EngineSnapshot) -> tuple[ContactView, ...]:
        views = []
        for contact in ContactId:
            options = []
            for option_id, rule in _RULES.items():
                if rule.contact is not contact or _hidden(option_id, snapshot):
                    continue
                reason = _refusal(option_id, snapshot)
                options.append(
                    DialogueOption(
                        id=option_id,
                        label=self.dialogues.options[option_id].label,
                        cost_summary=rule.cost,
                        available=reason is None,
                        unavailable_reason=reason,
                    )
                )
            who = self.dialogues.contacts[contact.value]
            present = snapshot.world.current_node.contact_present == contact.value
            views.append(
                ContactView(
                    contact=contact,
                    name=who.name,
                    subtitle=who.here if present else who.away,
                    options=tuple(options),
                )
            )
        return tuple(views)

    def resolve(
        self, snapshot: EngineSnapshot, contact: ContactId, option_id: str
    ) -> CommEffect | CommRejection:
        rule = _RULES.get(option_id)
        if rule is None or rule.contact is not contact or _hidden(option_id, snapshot):
            return CommRejection(reason="Nobody on this line is offering that.")
        if reason := _refusal(option_id, snapshot):
            return CommRejection(reason=reason)
        option = self.dialogues.options[option_id]
        reply = option.reply
        if isinstance(reply, dict):
            reply = reply[snapshot.world.current_node_id]
        credits_spent = PRICE if rule.cost == PAID else 0
        record = option.record and FavorRecord(
            contact=contact,
            description=option.record,
            cost_credits=credits_spent,
            is_owed_favor=rule.cost == FAVOR,
        )
        return CommEffect(
            replies=(_message(snapshot, self.dialogues.contacts[contact.value].name, reply),),
            credits_spent=credits_spent,
            record=record,
            **rule.effect,
        )

    def story(self, trigger: StoryTrigger, snapshot: EngineSnapshot) -> tuple[CommMessage, ...]:
        """Messages for one scripted beat, stamped with the snapshot's turn and clock."""
        opened = not snapshot.world.parcel.seal_intact
        return tuple(
            _message(snapshot, line.sender, (opened and line.opened) or line.text, line.urgent)
            for line in self.dialogues.story[trigger.value]
        )

    def summarize(self, snapshot: EngineSnapshot, ending: EndingId) -> RunSummary:
        world, authored = snapshot.world, self.dialogues.endings[ending.value]
        return RunSummary(
            run_id=snapshot.run_id,
            ending=ending,
            ending_title=authored.title,
            epilogue=authored.epilogue,
            outcome_line=authored.outcome,
            reward_credits=authored.reward,
            final_clock=clock_str(world.elapsed_minutes),
            elapsed_minutes=world.elapsed_minutes,
            credits_remaining=world.credits + authored.reward,
            renewals_purchased=snapshot.lease.renewals_purchased,
            favors_owed=snapshot.favors_owed,
            seal_intact=world.parcel.seal_intact,
            mods_used=snapshot.mods_used,
            route_nodes=tuple(world.node(node_id).name for node_id in world.route_history),
        )


def _message(snapshot: EngineSnapshot, sender: str, text: str, urgent: bool = False) -> CommMessage:
    return CommMessage(
        turn=snapshot.world.turn,
        clock_str=clock_str(snapshot.world.elapsed_minutes),
        sender=sender,
        text=text,
        urgent=urgent,
    )
