"""Owns the run. Every state change happens in `GameEngine.submit`."""

from __future__ import annotations

from uuid import uuid4

from on_loan.contracts import (
    COMM_MINUTES,
    CRACK_MINUTES,
    LISTEN_MINUTES,
    RENEW_MINUTES,
    RENEWAL_COST,
    SWAP_MINUTES,
    WAIT_MINUTES,
    ActiveListenCommand,
    CommActionCommand,
    CommEffect,
    CommRejection,
    CrackSealCommand,
    Edge,
    EngineSnapshot,
    GameEvent,
    HardwareMod,
    HardwareView,
    InspectParcelCommand,
    MoveCommand,
    OpticsTier,
    PlayerCommand,
    PlayerView,
    RenewOpticsCommand,
    StoryTrigger,
    SwapHardwareCommand,
    TurnOutcome,
    WaitCommand,
    WorldData,
)
from on_loan.implants import LeaseManager, perceive, viewport_mode
from on_loan.narrative import NarrativeEngine, RunLedger, delivery_choices, evaluate_ending
from on_loan.world import WorldSimulation

LATE_MINUTES = 15

HARDWARE = {
    HardwareMod.NONE: ("VEYLAN OPTICS", "Your own leased eyes, at whatever tier you can afford."),
    HardwareMod.THERMAL_STRIP: (
        "THERMAL STRIP",
        "Warm bodies through walls, two hops out. Cannot read signs or screens.",
    ),
    HardwareMod.RF_SNIFFER: (
        "RF SNIFFER",
        "Transmitters, tripwires and sweep timers. Talks to wireless locks. No walls, no signs.",
    ),
    HardwareMod.KID_DASHCAM: ("KID'S DASHCAM", "A clean map, two turns late. Lead your targets."),
}

FLAG_NEWS = {
    "skybridge_override": "Skybridge badge override loaded.",
    "rooftop_hatch_code": "Rooftop hatch code memorised.",
    "fence_offer": "A buyer is waiting at the relay dishes.",
}

TIER_NEWS = {
    OpticsTier.FULL_LEASE: "Optics restored to full lease.",
    OpticsTier.THROTTLED: "Optics throttled. Signage and hazard layers revoked.",
    OpticsTier.DELINQUENT: "Optics delinquent. Billing overlays active.",
    OpticsTier.REPO_BLACKOUT: "Optics repossessed. You still have your ears.",
}


class Rejected(Exception):
    """A command that costs nothing and changes nothing."""


class GameEngine:
    def __init__(
        self, data: WorldData, narrative: NarrativeEngine, ledger: RunLedger, snapshot: EngineSnapshot
    ) -> None:
        self.sim = WorldSimulation(data)
        self.narrative = narrative
        self.ledger = ledger
        self.snapshot = snapshot
        self._recorded = False

    @classmethod
    def new_run(
        cls,
        data: WorldData,
        narrative: NarrativeEngine,
        ledger: RunLedger,
        *,
        seed: int,
        start_blind: bool = False,
    ) -> GameEngine:
        snapshot = EngineSnapshot(
            scenario_revision=data.revision,
            run_id=uuid4().hex,
            start_blind=start_blind,
            world=WorldSimulation(data).initial_state(seed),
            lease=LeaseManager.initial(start_blind),
        )
        opening = StoryTrigger.BLIND_START if start_blind else StoryTrigger.OPENING
        fired = {opening}
        if start_blind:
            fired |= {StoryTrigger.BOUNCE, StoryTrigger.TIER_1, StoryTrigger.TIER_0}
        messages = narrative.story(opening, snapshot)
        snapshot = snapshot.model_copy(update={"messages": messages, "fired": frozenset(fired)})
        return cls(data, narrative, ledger, snapshot)

    # --- GameSession ---

    def view(self) -> PlayerView:
        s = self.snapshot
        mode = viewport_mode(s.lease.tier, s.active_mod)
        prose = self.narrative.room_prose(s.world.current_node_id, mode)
        return PlayerView(
            frame=perceive(s.world, s.lease, s.active_mod, prose),
            turn=s.world.turn,
            credits=s.world.credits,
            strikes=s.world.intercept_strikes,
            favors_owed=s.favors_owed,
            seal_intact=s.world.parcel.seal_intact,
            manifest_transmitted=s.world.parcel.manifest_transmitted,
            lease=LeaseManager.view(s.lease, s.world.elapsed_minutes, s.world.credits),
            hardware=tuple(
                HardwareView(
                    mod=mod, name=HARDWARE[mod][0], description=HARDWARE[mod][1], active=mod is s.active_mod
                )
                for mod in map(HardwareMod, s.world.owned_mods)
            ),
            contacts=self.narrative.contacts(s),
            messages=s.messages,
            events=s.events,
            delivery_choices=delivery_choices(s),
            summary=self.narrative.summarize(s, s.ending) if s.ending else None,
        )

    def submit(self, command: PlayerCommand) -> TurnOutcome:
        if self.snapshot.ending:
            retrying = not self._recorded
            self._record()
            error = None if retrying else "This run is over."
            return TurnOutcome(ok=retrying, error=error, ending=self.snapshot.ending, view=self.view())
        try:
            after = self._resolve(self.snapshot, command)
        except Rejected as rejection:
            return TurnOutcome(ok=False, error=str(rejection), view=self.view())
        events = after.events[len(self.snapshot.events) :]
        self.snapshot = after
        if after.ending:
            self._record()
        return TurnOutcome(ok=True, events=events, ending=after.ending, view=self.view())

    def save(self) -> None:
        if self.snapshot.ending:  # recording failed earlier: a checkpoint would hide the finished run
            self._record()
            return
        self.ledger.save_checkpoint(self.snapshot)

    # --- rules ---

    def _record(self) -> None:
        if not self._recorded:
            self.ledger.complete_run(self.narrative.summarize(self.snapshot, self.snapshot.ending))
            self._recorded = True

    def _resolve(self, s: EngineSnapshot, command: PlayerCommand) -> EngineSnapshot:
        match command:
            case MoveCommand(exit_id=exit_id):
                check = self.sim.check_move(s.world, exit_id, s.active_mod)
                if check.edge is None:
                    raise Rejected(check.error)
                return self._pass_time(s, check.edge.travel_minutes, check.edge)
            case WaitCommand():
                return self._pass_time(s, WAIT_MINUTES)
            case ActiveListenCommand():
                return self._pass_time(s, LISTEN_MINUTES, listen=True)
            case RenewOpticsCommand():
                return self._pass_time(self._renew(s), RENEW_MINUTES)
            case SwapHardwareCommand(mod=mod):
                return self._pass_time(self._swap(s, mod), SWAP_MINUTES)
            case CommActionCommand(contact=contact, option_id=option_id):
                effect = self.narrative.resolve(s, contact, option_id)
                if isinstance(effect, CommRejection):
                    raise Rejected(effect.reason)
                return self._pass_time(self._apply_comm(s, effect), COMM_MINUTES)
            case CrackSealCommand():
                if not s.world.parcel.seal_intact:
                    raise Rejected("The seal is already broken.")
                cracked = _with_parcel(s, seal_intact=False)
                news = _event(s, "parcel", "The fuse snaps. The seal is broken for good.", urgent=True)
                return self._pass_time(_log(cracked, news), CRACK_MINUTES)
            case InspectParcelCommand():
                reading = self.narrative.inspect_parcel(s)
                clues = s.clues | ({reading.clue} if reading.clue else set())
                return _log(s.model_copy(update={"clues": clues}), _event(s, "parcel", reading.text))
        raise AssertionError(f"unhandled command {command!r}")

    def _renew(self, s: EngineSnapshot) -> EngineSnapshot:
        blocked = LeaseManager.renew_blocked_reason(s.lease, s.world.credits)
        if blocked:
            raise Rejected(blocked)
        paid = _with_world(s, credits=s.world.credits - RENEWAL_COST)
        lease = LeaseManager.renew(s.lease, s.world.elapsed_minutes + RENEW_MINUTES)
        news = _event(s, "lease", f"{RENEWAL_COST}₵ paid. Ten minutes of full lease.")
        return _log(paid.model_copy(update={"lease": lease}), news)

    def _swap(self, s: EngineSnapshot, mod: HardwareMod) -> EngineSnapshot:
        if mod.value not in s.world.owned_mods:
            raise Rejected("You do not have that hardware.")
        if mod is s.active_mod:
            raise Rejected("Already wired in.")
        used = s.mods_used
        name = HARDWARE[mod][0]
        if mod is not HardwareMod.NONE and name not in used:
            used = (*used, name)
        news = _event(s, "hardware", f"{name} wired in.")
        return _log(s.model_copy(update={"active_mod": mod, "mods_used": used}), news)

    def _apply_comm(self, s: EngineSnapshot, effect: CommEffect) -> EngineSnapshot:
        world = s.world
        news = [_event(s, "comm", FLAG_NEWS[flag]) for flag in sorted(effect.grant_flags & FLAG_NEWS.keys())]
        owned_mods = world.owned_mods
        if effect.grant_mod:
            owned_mods = (*owned_mods, effect.grant_mod.value)
            news.append(_event(s, "hardware", f"{HARDWARE[effect.grant_mod][0]} acquired. Press H to equip."))
        if effect.credits_spent:
            news.append(_event(s, "comm", f"{effect.credits_spent}₵ sent."))
        if effect.record and effect.record.is_owed_favor:
            news.append(_event(s, "comm", f"You owe a favor: {effect.record.description}"))
        lease = s.lease
        if effect.kestrel_bypass:
            lease = LeaseManager.kestrel_bypass(lease, world.elapsed_minutes + COMM_MINUTES)
        if effect.transmit_manifest:
            lease = LeaseManager.vexcorp_unlock(lease)
        parcel = world.parcel.model_copy(
            update={
                "manifest_transmitted": world.parcel.manifest_transmitted or effect.transmit_manifest,
                "extracted": world.parcel.extracted or effect.extract,
                "fenced": world.parcel.fenced or effect.fence,
            }
        )
        s = _with_world(
            s,
            credits=world.credits - effect.credits_spent,
            unlocked_flags=world.unlocked_flags | effect.grant_flags,
            owned_mods=owned_mods,
            parcel=parcel,
        )
        records = (*s.records, effect.record) if effect.record else s.records
        s = s.model_copy(
            update={"lease": lease, "records": records, "messages": (*s.messages, *effect.replies)}
        )
        return _log(s, *news)

    def _pass_time(
        self, s: EngineSnapshot, minutes: int, edge: Edge | None = None, *, listen: bool = False
    ) -> EngineSnapshot:
        """Clock, patrols, intercepts, then the lease at the final minute, then the ending."""
        # The tier the player last saw, not the one a purchase this turn just set.
        tier_before = self.snapshot.lease.tier
        step = self.sim.advance(s.world, minutes, edge)
        world = step.state
        if listen:
            world = world.model_copy(update={"last_active_listen_turn": world.turn})
        lease = s.lease
        if step.moved:
            lease = LeaseManager.record_move(lease, world.elapsed_minutes)
        lease = LeaseManager.refresh(lease, world.elapsed_minutes)
        s = _log(s.model_copy(update={"world": world, "lease": lease}), *step.events)
        if lease.tier is not tier_before:
            s = _log(s, _event(s, "lease", TIER_NEWS[lease.tier], urgent=lease.tier < tier_before))
        s = s.model_copy(update={"ending": evaluate_ending(s)})
        if s.ending:
            return s
        at_pier = step.moved and world.current_node_id == world.destination_node_id
        if at_pier and not world.parcel.seal_intact:
            s = _log(s, _event(s, "parcel", "The locker reads the broken fuse and stays shut.", urgent=True))
        return self._tell_story(s)

    def _tell_story(self, s: EngineSnapshot) -> EngineSnapshot:
        world, parcel = s.world, s.world.parcel
        due = {
            StoryTrigger.BOUNCE: s.lease.bounce_minute is not None,
            StoryTrigger.TIER_1: s.lease.tier is OpticsTier.DELINQUENT,
            StoryTrigger.TIER_0: s.lease.tier is OpticsTier.REPO_BLACKOUT,
            StoryTrigger.FIRST_STRIKE: world.intercept_strikes == 1,
            StoryTrigger.SEAL_CRACKED: not parcel.seal_intact,
            StoryTrigger.TRANSMITTED: parcel.manifest_transmitted,
            StoryTrigger.LATE: world.cutoff_minutes - world.elapsed_minutes <= LATE_MINUTES,
        }
        for trigger, is_due in due.items():
            if is_due and trigger not in s.fired:
                messages = (*s.messages, *self.narrative.story(trigger, s))
                s = s.model_copy(update={"messages": messages, "fired": s.fired | {trigger}})
        return s


def _event(s: EngineSnapshot, kind: str, text: str, *, urgent: bool = False) -> GameEvent:
    return GameEvent(kind=kind, turn=s.world.turn, text=text, urgent=urgent)


def _log(s: EngineSnapshot, *events: GameEvent) -> EngineSnapshot:
    return s.model_copy(update={"events": (*s.events, *events)})


def _with_world(s: EngineSnapshot, **changes) -> EngineSnapshot:
    return s.model_copy(update={"world": s.world.model_copy(update=changes)})


def _with_parcel(s: EngineSnapshot, **changes) -> EngineSnapshot:
    return _with_world(s, parcel=s.world.parcel.model_copy(update=changes))
