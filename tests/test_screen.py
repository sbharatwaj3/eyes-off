"""The real app, played with the keyboard."""

import pytest

from on_loan.app import LocalHost, main
from on_loan.contracts import HostError
from on_loan.narrative import load_story
from on_loan.tui import OnLoanApp
from on_loan.tui import app as tui
from on_loan.tui.widgets import Pick
from on_loan.world import danger, load_city, roads

SIZES = [(80, 24), (120, 30), (140, 40)]


@pytest.fixture
def host(tmp_path):
    return LocalHost(tmp_path / "ledger.db", seed=3)


def text(app):
    strips = app.screen._compositor.render_strips()
    return "\n".join("".join(segment.text for segment in strip) for strip in strips)


async def press(pilot, *keys):
    for key in keys:
        await pilot.press(key)
        await pilot.pause()
        await pilot.pause()


async def pick(pilot, words):
    """Go to a line with the arrow keys and press Enter, like a person."""
    app = pilot.app
    for _ in range(12):
        if isinstance(app.focused, Pick) and words in app.focused.label.plain:
            await press(pilot, "enter")
            return
        await press(pilot, "down")
    raise AssertionError(f"no line {words!r} in\n{text(app)}")


def fits_on_screen(app):
    """Nothing to read or pick is cut off, and nothing has to be scrolled during play."""
    screen = app.screen
    for line in screen.query(Pick):
        if line.display and line.region.height:
            assert screen.region.contains_region(line.region), line.label.plain
    if isinstance(screen, tui.GameScreen):
        story = screen.query_one("#story")
        assert story.max_scroll_y == 0, screen.view.text


async def to_night(pilot):
    await press(pilot, "enter")  # Play
    for page in load_story().intro:
        assert page.title in text(pilot.app)
        await press(pilot, "enter")


@pytest.mark.parametrize("size", SIZES)
async def test_the_very_first_game(host, size):
    """A new player: story, practice, first real road. Each lesson is there when it is needed."""
    app = OnLoanApp(host)
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        assert "Continue" not in text(app)
        await to_night(pilot)
        assert "Press ENTER" in text(app) and "TIME LEFT" not in text(app)
        assert len([p for p in app.screen.query(Pick) if p.display]) == 1
        await press(pilot, "enter")
        assert "DANGER guard" in text(app)
        await pick(pilot, "Stay here")
        assert "leaving" in text(app)
        fits_on_screen(app)
        await pick(pilot, "Walk on")
        assert "YOUR EYES ARE OFF" in text(app) and "listen first" in text(app)
        fits_on_screen(app)
        await pick(pilot, "Stop and listen")
        assert "DANGER guard" in text(app)
        await pick(pilot, "Listen again")
        await pick(pilot, "Walk on")
        assert "SABLE" in text(app)
        await pick(pilot, "What's in the box")
        assert "Something I lost" in text(app)
        await press(pilot, "enter")
        await pick(pilot, "I'll do it")
        await press(pilot, "enter")
        assert "COLLECTOR" in text(app) and "TIKO" in text(app)
        fits_on_screen(app)
        await press(pilot, "enter")
        assert "TIME LEFT 75 min" in text(app) and "SHOP" in text(app)
        fits_on_screen(app)


@pytest.mark.parametrize("size", SIZES)
async def test_a_whole_night_by_keyboard(host, size):
    """Through the tunnels to the pier, one screen at a time, and back in time from the ending."""
    app = OnLoanApp(host)
    route = {"shop": "station", "station": "clinic", "clinic": "tunnel", "tunnel": "pipes"}
    route |= {"pipes": "drain", "drain": "pier"}
    answers = {"SABLE": "Give her", "VEX IS CALLING": "No.", "AN OLD MAN": "Take his arm"}
    answers |= {"DR. KESTREL": "I have to go", "A FLOATING BAG": "Take the list", "A LITTLE BOAT": "Leave it"}
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()
        await pick(pilot, "I'll do it")
        for _ in range(150):
            await pilot.pause()
            screen = app.screen
            fits_on_screen(app)
            if isinstance(screen, tui.EndingScreen):
                break
            if isinstance(screen, tui.Page):
                known = answers.get(screen.heading)
                await (pick(pilot, known) if known and len(screen.picks) > 1 else press(pilot, "enter"))
                continue
            state, world = screen.session.state, load_city().night
            road = next(r for r in roads(world, state) if r.to == route[state.place])
            go = not danger(world, state, road.to, road.hazard)
            waiting = next(c.label for c in screen.view.choices if c.action == "stay")
            await pick(pilot, road.go if go else waiting)
        assert "THE PERFECT RUNNER" in text(app) and "BECAUSE OF YOU" in text(app) and "OSLO" in text(app)
        await pick(pilot, "Go back in time")
        await pick(pilot, "Take the list")
        assert "A FLOATING BAG" in text(app)
        await pick(pilot, "Leave it")
        assert "floats away" in text(app)


async def test_continue_after_closing_the_window(host):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await to_night(pilot)
        await press(pilot, "enter")
        before = app.screen.view
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await press(pilot, "enter")
        assert app.screen.view == before
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pick(pilot, "Play")
        assert "in the middle of a night" in text(app)
        await press(pilot, "enter")
        assert app.screen.view == before


async def test_someone_who_has_played_may_skip_the_practice(host):
    host.new(practice=False, blind=False).act("pick:no")
    for words, eyes in (("I know how to play", "CLEAR"), ("HARD", "OFF")):
        app = OnLoanApp(host)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            if host.title().can_continue:
                host.ledger.finish("x", "stayed_home", 0)
            await pick(pilot, "Play")
            await pick(pilot, words)
            assert "SABLE" in text(app) and f"EYES {eyes}" in text(app)


async def test_endings_list(host):
    host.new(practice=False, blind=False).act("pick:no")
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pick(pilot, "Endings: 1 of 20")
        assert "You Stayed Home" in text(app) and "Too Late" not in text(app)
        assert "Take all the time you want" in text(app)
        fits_on_screen(app)


async def test_help_and_numbers(host):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()
        await press(pilot, "1", "1", "1", "1")
        assert isinstance(app.screen, tui.GameScreen)
        await press(pilot, "h")
        assert "TIKO SAYS" in text(app) and "STATION" in text(app)
        await press(pilot, "escape", "question_mark")
        assert "HOW TO PLAY" in text(app)
        await press(pilot, "escape", "9")
        await press(pilot, "escape")  # must not close the game
        assert isinstance(app.screen, tui.GameScreen) and app.screen.session.state.turn == 0
        await press(pilot, "2")
        assert app.screen.session.state.turn == 1


async def test_a_quick_second_enter_does_not_skip_a_page(host, monkeypatch):
    monkeypatch.setattr(tui, "READING_SECONDS", 1000)
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await press(pilot, "enter", "enter", "enter")
        assert "THE CITY" in text(app)
        monkeypatch.setattr(tui, "READING_SECONDS", 0)
        await press(pilot, "enter")
        assert "THE CITY" not in text(app) and "comes from one company" in text(app)


@pytest.mark.parametrize("words", ["I'll do it", "Stay here"])
async def test_a_double_tap_never_walks(host, monkeypatch, words):
    """The second tap would land on the first road of the new list."""
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()
        if words == "Stay here":
            await press(pilot, "1", "1", "1", "1")
        while words not in app.focused.label.plain:
            await press(pilot, "down")
        monkeypatch.setattr(tui, "READING_SECONDS", 0)
        await pilot.press("enter")
        monkeypatch.setattr(tui, "READING_SECONDS", 1000)
        await press(pilot, "enter", "enter", "1")
        assert app.screen_stack[-1 if words == "Stay here" else 1].session.state.place == "shop"


async def test_only_pressing_enter_never_gets_you_caught(host):
    """The bright line is never DANGER while something SAFE is there, from the title to the first ending."""
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        for _ in range(120):
            await pilot.press("enter")
            await pilot.pause()
            if isinstance(app.screen, tui.EndingScreen):
                break
            if isinstance(app.screen, tui.GameScreen):
                view = app.screen.view
                assert view.lives == 2
                line = next((c for c in view.choices if c.action == app.focused.result), None)
                assert line is None or view.scene or line.status == "SAFE"
        assert app.screen_stack[1].session.state.minutes > 10


async def test_help_during_a_conversation(host):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()
        await press(pilot, "h")
        assert "Each answer changes" in text(app)
        await press(pilot, "enter")
        assert "SABLE" in text(app)


async def test_last_chance_is_always_in_view(host):
    from dataclasses import replace

    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        game = host.new(practice=False, blind=False)
        game.act("pick:yes")
        game.state = replace(game.state, caught=1, promises=3, late_since=0, minutes=1)
        app.start(lambda: game)
        await pilot.pause()
        await pilot.pause()
        line = text(app).split("\n")[0]
        assert "LAST CHANCE!" in line and "OFF in 23" in line and "PROMISES 3" in line


async def test_down_reads_long_pages_to_the_end(host):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        await pick(pilot, "Endings")
        assert "more to read" in text(app)
        await press(pilot, *["down"] * 12)
        body = app.screen.query_one(".body")
        assert body.scroll_offset.y == body.max_scroll_y > 0
        await press(pilot, *["up"] * 12)
        assert body.scroll_offset.y == 0


async def test_going_back_with_a_very_long_list(host):
    points = [Pick(f"choice {n}", n) for n in range(30)]
    chosen = []
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.push_screen(tui.Page("GO BACK TO...", "Pick a choice.", *points), chosen.append)
        await pilot.pause()
        await press(pilot, *["down"] * 25)
        await pilot.pause(0.3)
        assert "choice 25" in text(app)
        await press(pilot, "enter")
        assert chosen == [25]


async def test_a_save_that_cannot_be_opened_is_not_thrown_away_silently(host):
    host.ledger.save("x", {"revision": host.story.revision, "seed": 1, "actions": []})
    with host.ledger._transaction() as db:
        db.execute("UPDATE on_loan_checkpoint SET snapshot_json = '{\"checkpoint_version\": 99}'")
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        assert "newer version" in text(app)
        await pick(pilot, "Play")
        assert "that saved game is gone" in text(app)
        await pick(pilot, "No, leave it")
        assert isinstance(app.screen, tui.TitleScreen)


@pytest.mark.parametrize("size", [(80, 24), (60, 20)])
async def test_q_quits_from_anywhere(host, size):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()
        assert isinstance(app.screen, tui.Page)
        await pilot.resize_terminal(*size)
        await pilot.pause()
        await pilot.pause()
        await pilot.press("q")
        await pilot.pause()
        assert not app.is_running


async def test_the_mouse_works(host):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        play = next(p for p in app.screen.query(Pick) if p.result == "play")
        await pilot.click(play)
        await pilot.pause()
        await pilot.pause()
        assert "THE CITY" in text(app)


async def test_resizing(host):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()
        await press(pilot, "1", "1", "1", "1")
        small = text(app)
        for size in ((140, 40), (60, 20), (100, 24), (80, 24)):
            await pilot.resize_terminal(*size)
            await pilot.pause()
            await pilot.pause()
            assert ("too small" in text(app)) == (size == (60, 20))
        assert text(app) == small


async def test_quitting_asks_only_when_the_save_failed(host, monkeypatch):
    app = OnLoanApp(host)
    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        app.start(lambda: host.new(practice=False, blind=False))
        await pilot.pause()

        def broken(*_):
            raise HostError("The disk is full.")

        monkeypatch.setattr(host.ledger, "save", broken)
        await press(pilot, "1", "1", "1", "1")
        assert "NOT SAVED" in text(app)
        await press(pilot, "enter", "q")
        assert "this night is lost" in text(app)
        pages = len(app.screen_stack)
        await press(pilot, "ctrl+q")
        assert len(app.screen_stack) == pages
        await press(pilot, "enter")
        assert app.is_running and isinstance(app.screen, tui.GameScreen)
        await press(pilot, "q", "down")
        await pilot.press("enter")
        await pilot.pause()
        assert not app.is_running


@pytest.mark.parametrize("size", SIZES)
async def test_every_place_and_conversation_fits(host, size):
    """All places, clear, blurry and dark, and all conversations with every answer listed."""
    from dataclasses import replace

    app = OnLoanApp(host)
    async with app.run_test(size=size) as pilot:
        await pilot.pause()
        game = host.new(practice=False, blind=False)
        game.act("pick:yes")
        base = game.state
        flags = base.flags | {"opened", "list", "helped_oslo", "buyer", "tiko_came", "boat", "knows_eyes"}
        app.start(lambda: game)
        await pilot.pause()
        for place in load_city().night.places:
            for changes in ({}, {"late_since": 0, "minutes": 15}, {"late_since": 0, "minutes": 30}):
                things = flags | {"heat", "biscuit", "radio"}
                news = "You stop and listen. Now you know which roads are SAFE."
                game.state = replace(base, place=place.id, flags=things, news=news, **changes)
                app.screen.view = game.view()
                app.screen.show()
                await pilot.pause()
                fits_on_screen(app)
        for key in load_story().scenes:
            game.state = replace(base, scenes=(key,), flags=flags, late_since=0)
            app.screen.view = game.view()
            app.screen.next_page()
            await pilot.pause()
            await pilot.pause()
            fits_on_screen(app)
            assert app.screen.query_one(".body").max_scroll_y == 0, key
            app.pop_screen()
            game.state = base
            app.screen_stack[-1].view = game.view()
            await pilot.pause()


# --- the command line


def test_reset(tmp_path, monkeypatch, capsys):
    path = tmp_path / "ledger.db"
    assert main(["--reset-ledger", "--ledger-path", str(path)]) == 0
    assert "Nothing to reset" in capsys.readouterr().out
    host = LocalHost(path)
    host.new(practice=False, blind=False).act("pick:no")
    monkeypatch.setattr("builtins.input", lambda _: "no")
    assert main(["--reset-ledger", "--ledger-path", str(path)]) == 1
    assert host.title().played

    def interrupted(_):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupted)
    assert main(["--reset-ledger", "--ledger-path", str(path)]) == 1
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    assert main(["--reset-ledger", "--ledger-path", str(path)]) == 0
    assert not host.title().played


def test_a_broken_save_file_says_what_to_do(tmp_path, capsys):
    path = tmp_path / "ledger.db"
    path.write_text("not a save file at all, but quite a long text " * 5)
    assert main(["--ledger-path", str(path)]) == 1
    assert "--ledger-path" in capsys.readouterr().err
