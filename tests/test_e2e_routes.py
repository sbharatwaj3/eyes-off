"""Whole runs through the real app: keyboard in, rendered screen out, temporary ledger underneath."""

from contextlib import asynccontextmanager

import pytest
from autoplay import plan
from blindbot import BlindBot
from test_tui import flat

from on_loan.app import LocalHost
from on_loan.contracts import EndingId, HardwareMod, MoveCommand, OpticsTier, ViewportMode
from on_loan.tui import OnLoanApp
from on_loan.tui.modals import IncomingModal
from on_loan.tui.screens import EndingScreen, HudScreen, TitleScreen

SMALL, LARGE = (80, 24), (140, 40)
UNDERBELLY = ["N02", "N06", "N07", "N08", "N12", "N14"]


class Player:
    """Presses keys. Reads the engine only to plan ahead, never to act."""

    def __init__(self, app, pilot):
        self.app, self.pilot = app, pilot
        self.calls = []

    @property
    def screen(self):
        return self.app.screen

    @property
    def engine(self):
        return next(s for s in self.app.screen_stack if isinstance(s, HudScreen)).session

    async def press(self, *keys):
        """Press keys one at a time, reading and closing any call that comes in."""
        for key in keys:
            await self._press(key)
            if isinstance(self.screen, IncomingModal):
                self.calls.append(flat(self.app))
                await self._press("enter")

    async def _press(self, key):
        await self.pilot.press(key)
        await self.pilot.pause()
        for _ in range(20):  # the HUD drops input until the frame it belongs to is drawn
            if not getattr(self.screen, "_busy", False):
                break
            await self.pilot.pause(0.01)

    async def choose(self, label):
        """Arrow down an open dialog or menu to the button that says `label`, then press Enter."""
        for _ in range(60):
            if label in str(self.screen.focused.label):
                return await self.press("enter")
            await self.press("down")
        raise AssertionError(f"{label!r} is not offered on {self.screen}")

    async def comm(self, label):
        await self.press("c")
        await self.choose(label)

    async def walk(self, route):
        for command in plan(self.engine, route):
            if isinstance(command, MoveCommand):
                exits = self.engine.view().frame.exits
                await self.press(str(next(e.slot for e in exits if e.exit_id == command.exit_id)))
            else:
                await self.press("full_stop")


@asynccontextmanager
async def playing(path, size=SMALL, seed=11, start_blind=False):
    # Seed 11: a night on which every scripted deal below happens to be out of a patrol's way.
    app = OnLoanApp(LocalHost(path, seed=seed, start_blind=start_blind))
    async with app.run_test(size=size) as pilot:
        yield Player(app, pilot)


@pytest.fixture
def ledger(tmp_path):
    return tmp_path / "ledger.db"


def ended(player, ending):
    assert isinstance(player.screen, EndingScreen)
    assert player.screen.summary.ending is ending
    return flat(player.app)


@pytest.mark.parametrize("size", [SMALL, LARGE])
async def test_ghost_courier_through_the_underbelly(ledger, size):
    async with playing(ledger, size) as p:
        assert "0/6 Endings Discovered" in flat(p.app)
        await p.choose("New Run")
        await p.walk(UNDERBELLY)
        assert "Ghost Courier" in ended(p, EndingId.GHOST_COURIER)
        await p.press("q")
        assert isinstance(p.screen, TitleScreen)
        assert "1/6 Endings Discovered" in flat(p.app)


@pytest.mark.parametrize("size", [SMALL, LARGE])
async def test_company_asset_over_the_skybridge(ledger, size):
    async with playing(ledger, size) as p:
        await p.choose("New Run")
        await p.comm("Buy the skybridge badge override")
        await p.walk(["N02", "N03"])
        await p.press("P")
        await p.choose("Crack the seal")
        await p.comm("Transmit the manifest")
        assert p.engine.view().frame.optics_tier is OpticsTier.FULL_LEASE
        await p.walk(["N04", "N05"])
        await p.comm("Hand yourself and the parcel over")
        ended(p, EndingId.COMPANY_ASSET)


@pytest.mark.parametrize("size", [SMALL, LARGE])
async def test_dead_drop_missed_after_every_tier_has_shown(ledger, size):
    seen = set()
    async with playing(ledger, size) as p:
        await p.choose("New Run")
        await p.walk(["N02", "N01"])
        while isinstance(p.screen, HudScreen):  # nothing patrols the kiosk, so the clock runs out
            view = p.engine.view()
            seen.add(view.frame.optics_tier)
            assert p.screen.has_class(f"tier-{view.frame.optics_tier.value}")
            if view.frame.occlusions:
                assert "DELINQUENT" in flat(p.app, "#viewport")
            await p.press("full_stop")
        ended(p, EndingId.DEAD_DROP_MISSED)
    assert seen == set(OpticsTier) - {OpticsTier.FULL_LEASE}


async def test_black_market_fence_over_the_rooftops(ledger):
    async with playing(ledger) as p:
        await p.choose("New Run")
        await p.walk(["N02", "N09"])
        await p.comm("Ask Tiko for the rooftop hatch code")
        await p.press("P")
        await p.choose("Crack the seal")
        await p.comm("Ask Tiko who buys")
        await p.walk(["N10", "N11"])
        await p.comm("Sell the parcel")
        ended(p, EndingId.BLACK_MARKET_FENCE)


@pytest.mark.parametrize("size", [SMALL, LARGE])
async def test_strict_blind_run_from_what_is_on_screen(ledger, size):
    """Zero mods, zero renewals, no map. Every cue the bot acts on must be readable on screen."""
    bot = BlindBot()
    async with playing(ledger, size, start_blind=True) as p:
        await p.choose("New Run")
        while isinstance(p.screen, HudScreen):
            view = p.engine.view()
            frame = view.frame
            assert frame.viewport_mode is ViewportMode.BLACKOUT and not frame.nodes
            exits, sonar = flat(p.app, "#exits"), flat(p.app, "#radar")
            assert all(e.acoustic_cue[:20] in exits for e in frame.exits)
            assert all(c.text[:12] in sonar for c in frame.audio_cues if c.urgent)
            action = bot.decide(view)
            if action == "ask":
                await p.comm("Ask Kestrel the way")
            elif action == "listen":
                await p.press("space")
            else:
                await p.press(str(next(e.slot for e in frame.exits if e.direction == action)))
        ended(p, EndingId.GHOST_COURIER)
        assert p.screen.summary.renewals_purchased == 0 and not p.screen.summary.mods_used


async def test_thermal_shortcut_bought_with_a_clue(ledger):
    async with playing(ledger) as p:
        await p.choose("New Run")
        await p.walk(["N02", "N06"])
        await p.press("space", "p")
        assert "1.1 hertz" in flat(p.app)
        await p.press("escape")
        await p.comm("Trade a parcel clue for the Thermal Strip")
        await p.walk(["N07"])
        assert len(p.engine.view().frame.exits) == 2
        await p.press("h")
        await p.choose("THERMAL STRIP")
        assert p.engine.snapshot.active_mod is HardwareMod.THERMAL_STRIP
        assert p.screen.has_class("mode-thermal")
        assert "VENT" in flat(p.app, "#exits")
        await p.walk(["N12", "N14"])
        ended(p, EndingId.GHOST_COURIER)
        assert p.screen.summary.mods_used == ("THERMAL STRIP",)


async def test_pivot_from_skybridge_to_rooftop_to_underbelly(ledger):
    """The badge gate is shut, so take the fire escape, then the lift down."""
    async with playing(ledger) as p:
        await p.choose("New Run")
        await p.walk(["N02", "N03"])
        before = p.engine.snapshot
        await p.press("d")
        assert "REFUSED" in flat(p.app) and p.engine.snapshot == before
        await p.walk(["N09", "N06", "N07", "N08", "N12", "N14"])
        ended(p, EndingId.GHOST_COURIER)


async def test_save_quit_and_continue_in_a_new_process(ledger):
    async with playing(ledger) as p:
        await p.choose("New Run")
        await p.walk(["N02", "N06"])
        await p.press("space")
        saved, view = p.engine.snapshot, p.engine.view()
        await p.press("q")
    async with playing(ledger, seed=999) as p:
        await p.choose("Continue")
        assert p.engine.snapshot == saved and p.engine.view() == view
        await p.walk(UNDERBELLY[2:])
        ended(p, EndingId.GHOST_COURIER)
        await p.press("q")
        assert not p.screen.info.has_checkpoint
        assert p.screen.info.stats.total_runs == 1


async def test_paying_for_sight(ledger):
    async with playing(ledger) as p:
        await p.choose("New Run")
        await p.press("r")
        assert "REFUSED" in flat(p.app)  # nothing is due yet
        await p.press("escape")
        await p.walk(["N02", "N06"])
        await p.press("r")
        await p.press("enter", "enter")
        view = p.engine.view()
        assert (view.credits, view.lease.renewals_purchased) == (70, 1)
        assert view.frame.optics_tier is OpticsTier.FULL_LEASE


async def test_the_story_reaches_the_player(ledger):
    """The opening, the bounce, a deal and a refused locker, all seen without hunting for them."""
    async with playing(ledger) as p:
        await p.choose("New Run")
        assert "Cylinder's in your bag" in p.calls[-1]
        await p.walk(["N02", "N06"])
        bounce = p.calls[-1]
        assert bounce.index("payment was declined") < bounce.index("Your lease dropped")
        await p.comm("Ask Kestrel the way")
        assert "through the door that sweats" in p.calls[-1]
        await p.press("P")
        await p.choose("Crack the seal")
        assert "Two ways left" in p.calls[-1]
        assert "The fuse snaps" in flat(p.app, "#notice")
        await p.walk(UNDERBELLY[2:])
        assert isinstance(p.screen, HudScreen)
        assert "The locker reads the broken fuse" in flat(p.app, "#notice")
