import itertools
import random
import re
from dataclasses import replace

import pytest

from on_loan.contracts import BLIND, BLURRY, CLEAR, City, HostError, State, Story
from on_loan.data import load
from on_loan.engine import Game
from on_loan.implants import eyes, look_at_map, road_choices
from on_loan.narrative import Ledger, hint, load_story
from on_loan.world import danger, is_open, load_city, roads, ways_to_goal

NIGHT = load_city().night
IDS = [w.id for w in NIGHT.walkers] + [h.id for h in NIGHT.hazards]
SIZES = [len(w.path) for w in NIGHT.walkers] + [h.period for h in NIGHT.hazards]


def night(place="station", **changes) -> State:
    return State(practice=False, place=place, offsets=tuple((i, 0) for i in IDS), **changes)


# --- the city is fair


def test_there_is_always_a_safe_choice():
    """Whatever everybody is doing, and with every lock still shut."""
    for offsets in itertools.product(*map(range, SIZES)):
        for place in NIGHT.places:
            state = replace(night(place.id), offsets=tuple(zip(IDS, offsets, strict=True)))
            ways = [(place.id, None)] + [
                (r.to, r.hazard) for r in roads(NIGHT, state) if is_open(r, state.flags)
            ]
            assert any(not danger(NIGHT, state, *way) for way in ways), (place.id, offsets)


ROUTES = {
    "bridge": (["station", "gate", "bridge", "desk", "road", "pier"], {"gate_open"}),
    "roofs": (["station", "pigeons", "sign", "dishes", "road", "pier"], {"hatch_code"}),
    "tunnels": (["station", "clinic", "tunnel", "pipes", "drain", "pier"], set()),
}


@pytest.mark.parametrize("name", ROUTES)
def test_every_route_works_on_every_night(name):
    """Without getting caught, waiting where needed, and with time left for talking on the way."""
    route, flags = ROUTES[name]
    worst = 0
    for offsets in itertools.product(*map(range, SIZES)):
        start = replace(night("shop", flags=frozenset(flags)), offsets=tuple(zip(IDS, offsets, strict=True)))
        left, seen = [(0, 0, 0)], set()  # minutes, turn, places done
        while left:
            left.sort()
            minutes, turn, done = left.pop(0)
            if done == len(route):
                worst = max(worst, minutes)
                break
            here = ("shop", *route)[done]
            if (turn, done) in seen or minutes > 75:
                continue
            seen.add((turn, done))
            state = replace(start, place=here, turn=turn)
            road = next(r for r in roads(NIGHT, state) if r.to == route[done])
            if not danger(NIGHT, state, road.to, road.hazard):
                left.append((minutes + road.minutes, turn + 1, done + 1))
            if not danger(NIGHT, state, here):
                left.append((minutes + 1, turn + 1, done))
        else:
            raise AssertionError(f"no way through on {offsets}")
    assert worst <= 55


def careful(game, limit=100):
    """Only what is on the screen: take the way Tiko names when it says SAFE, else wait or step aside."""
    for _ in range(limit):
        view = game.view()
        if view.ending:
            return view.ending.title
        if view.scene:
            listed = {c.action for c in view.choices}
            wanted = ("pick:yes",) if not game.actions else ()
            wanted += ("pick:no", "pick:leave", "pick:silent", "pick:give")
            game.act(next(a for a in wanted if a in listed))
            continue
        named = re.search(r'Pick "(.+?)"', game.hint())
        go = next(c for c in view.choices if not named or c.label.startswith(named[1]))
        stay = next(c for c in view.choices if c.action == "stay")
        safe = [c for c in view.choices if c.action.startswith("go:") and c.status == "SAFE"]
        unknown = [c for c in view.choices if c.status == "?"]
        if go.status == "SAFE":
            game.act(go.action)
        elif stay.status == "SAFE":
            game.act("stay")
        else:
            game.act((safe or unknown)[0].action)
    raise AssertionError("never arrived")


@pytest.mark.parametrize("blind", [False, True])
def test_doing_what_tiko_says_always_works(player, blind):
    """Also with the eyes off from the start, without paying anyone."""
    for seed in range(150):
        game = player(seed=seed, blind=blind).game
        game._save = lambda: None
        assert careful(game) == "The Perfect Runner", seed
        assert game.state.caught == 0 and game.state.money == 110


@pytest.mark.parametrize("part", range(4))
def test_nobody_gets_stuck(player, part):
    """Random answers: there is always something to pick, and every night ends."""
    ends = set()
    for seed in range(part * 100, part * 100 + 100):
        game = player(seed=seed, blind=seed % 5 == 0, practice=seed % 7 == 0).game
        game._save = lambda: None
        rng = random.Random(seed)
        for _ in range(3000):
            view = game.view()
            if view.ending:
                ends.add(view.ending.title)
                break
            picks = [c.action for c in view.choices if c.enabled]
            assert picks and (view.scene or game.hint())
            game.act(rng.choice(picks))
        else:
            raise AssertionError(f"night {seed} never ended")
    assert len(ends) >= 5


# --- what you see


@pytest.mark.parametrize(
    ("changes", "seen"),
    [
        ({}, CLEAR),
        ({"late_since": 10, "minutes": 10}, BLURRY),
        ({"late_since": 10, "minutes": 33}, BLURRY),
        ({"late_since": 10, "minutes": 34}, BLIND),
        ({"late_since": 10, "minutes": 34, "clear_until": 35}, CLEAR),
        ({"late_since": 10, "minutes": 35, "clear_until": 35}, BLIND),
        ({"late_since": 10, "minutes": 60, "flags": frozenset({"vex_deal"})}, CLEAR),
        ({"flags": frozenset({"vex_deal", "broadcast"})}, BLIND),
    ],
)
def test_eyes(changes, seen):
    assert eyes(night(**changes)) == seen


def names_shown(state):
    """Every place name on the map or in the list, apart from where you are and where you must go."""
    shown = " ".join(c.label for c in road_choices(NIGHT, state))
    if picture := look_at_map(NIGHT, state):
        shown += "\n".join(picture.rows) + " ".join(t.text for t in picture.tags)
    return {p.name for p in NIGHT.places if p.name in shown and p.id not in (state.place, NIGHT.goal)}


def test_blurry_eyes_hide_names_and_dark_eyes_hide_danger():
    clear, blurry = night(), night(late_since=0, minutes=5)
    dark = night(late_since=0, minutes=30)
    assert len(names_shown(clear)) == 12
    assert names_shown(blurry) == names_shown(dark) == set()
    assert {c.status for c in road_choices(NIGHT, blurry)} <= {"SAFE", "DANGER"}
    assert {c.status for c in road_choices(NIGHT, dark) if c.action != "stay"} == {"?"}
    listened = replace(dark, listened=dark.turn)
    assert [c.status for c in road_choices(NIGHT, listened)] == [c.status for c in road_choices(NIGHT, clear)]


def test_things_help_in_the_dark():
    dark = night(late_since=0, minutes=30)
    heat = replace(dark, flags=frozenset({"heat"}))
    assert "?" not in {c.status for c in road_choices(NIGHT, heat)}
    assert look_at_map(NIGHT, heat) is None
    bird = replace(dark, flags=frozenset({"biscuit"}))
    assert len(names_shown(bird)) == 12
    assert not any(t.kind == "danger" for t in look_at_map(NIGHT, bird).tags)
    assert "LOCKED" not in {c.status for c in road_choices(NIGHT, night("sign", flags=frozenset({"radio"})))}


def test_the_label_is_the_truth(player):
    """SAFE never gets you caught and DANGER always does, everywhere, in any phase."""
    for seed in range(60):
        rng = random.Random(seed)
        game = player(seed=seed).say("yes").game
        game._save = lambda: None
        while not game.state.ending:
            view = game.view()
            choice = rng.choice([c for c in view.choices if c.enabled])
            before = game.state.caught
            game.act(choice.action)
            if choice.status in ("SAFE", "DANGER"):
                assert (game.state.caught > before) == (choice.status == "DANGER"), choice


def test_you_always_hear_someone_coming_at_you():
    """Even with your eyes off and without listening first."""
    for turn in range(12):
        state = night("station", turn=turn, late_since=0, minutes=30)
        stay = road_choices(NIGHT, state)[-1]
        assert (stay.status == "DANGER") == bool(danger(NIGHT, state, "station"))


def test_the_warm_hole_is_a_secret():
    assert "drain" not in {r.to for r in roads(NIGHT, night("tunnel"))}
    assert "secret" not in hint(load_story(), NIGHT, night("tunnel")).lower()
    warm = night("tunnel", flags=frozenset({"heat"}))
    assert "drain" in {r.to for r in roads(NIGHT, warm)}
    assert ways_to_goal(NIGHT, warm)["tunnel"][1].to == "drain"


def test_ads_never_cover_what_you_need():
    for place in NIGHT.places:
        for turn in range(30):
            state = night(place.id, turn=turn, late_since=0, minutes=15)
            tags = look_at_map(NIGHT, state).tags
            taken = {(t.x + i, t.y) for t in tags if t.kind != "ad" for i in range(len(t.text))}
            ads = {(t.x + i, t.y) for t in tags if t.kind == "ad" for i in range(len(t.text))}
            assert ads and not ads & taken


# --- locks, money, time


def test_a_locked_gate_costs_nothing_and_says_who_can_help(player):
    p = player().say("yes").to("station", "gate").shrug()
    before = p.state
    cards = p.game.act("go:bridge").cards
    assert "Marrow" in cards[0].text and p.state == before


def test_paying(player):
    p = player().say("yes").to("station", "clinic").shrug().do("talk:pay").say("yes")
    assert (p.state.money, eyes(p.state)) == (70, CLEAR)
    assert "talk:pay" not in [c.action for c in p.game.view().choices]  # nothing to buy while you can see
    p.game.state = replace(p.state, clear_until=0, money=30)
    p.do("talk:pay")
    assert not p.game.view().choices[0].enabled


def test_dr_kestrel_fixes_your_eyes(player):
    p = player().say("yes").to("station", "clinic").say("no", "fix", "leave")
    assert p.state.clear_until == p.state.minutes + 15 and p.state.promises == 1
    assert p.game.view().eyes_minutes == 15
    paid = player().say("yes").to("station", "clinic").shrug().do("talk:pay").say("yes")
    paid.do("talk:kestrel").say("fix")
    assert paid.state.clear_until == paid.state.minutes + 25


def test_you_are_told_when_your_eyes_go_off(player):
    p = player().say("yes").to("station", "clinic").say("no", "leave")
    assert any(card.title == "BLURRY EYES" for card in p.cards)
    p.game.state = replace(p.state, place="shop", minutes=p.state.late_since + 23)
    p.cards.clear()
    assert p.game.view().eyes_minutes == 1
    p.do("stay")
    assert [card.title for card in p.cards] == ["YOUR EYES ARE OFF"]
    assert eyes(p.state) == BLIND


def test_being_caught_costs_five_minutes_and_the_free_chance(player):
    p = player().say("yes").to("station").shrug()
    while not danger(NIGHT, p.state, "station"):
        p.do("stay")
    before = p.state
    p.do("stay")
    assert (p.state.minutes, p.state.caught) == (before.minutes + 5, 1)
    assert "5 minutes" in p.cards[-1].text and p.game.view().lives == 1


def test_oslo_gives_you_time(player):
    p = player().say("yes").to("station")
    left = p.game.view().minutes_left
    assert p.say("walk").game.view().minutes_left == left - 5 + 10


def test_an_action_that_is_not_listed_does_nothing(player):
    p = player()
    before = p.state
    for action in ("go:pier", "stay", "talk:box", "pick:nonsense", "rubbish", ""):
        p.game.act(action)
    p.say("yes")
    assert before.scenes == ("job",) and p.game.actions == ["pick:yes"]


# --- saving


def test_every_action_is_saved(player, tmp_path):
    p = player(practice=True, seed=5).do("go:street", "stay", "go:corner", "stay", "stay", "go:shop")
    p.say("ask", "yes").to("station", "pigeons").say("no", "biscuit")
    saved = Ledger(tmp_path / "ledger.db").load(load_story().revision)
    again = Game(load_story(), load_city(), p.game.ledger, **saved)
    assert again.state == p.state and again.view() == p.game.view()
    assert again.turning_points() == p.game.turning_points()


def test_a_finished_night_is_written_down_once(player, tmp_path):
    ledger = Ledger(tmp_path / "ledger.db")
    p = player(practice=True).do("go:street")
    assert ledger.load(load_story().revision)
    p.do("stay", "go:corner", "stay", "stay", "go:shop").say("no")
    assert p.game.view().ending.new
    assert ledger.found() == {"stayed_home": 1} and ledger.load(load_story().revision) is None
    assert not player().say("no").game.view().ending.new


def test_saves_from_other_versions(player, tmp_path):
    ledger = Ledger(tmp_path / "ledger.db")
    ledger.save("a", {"revision": "older story", "seed": 1, "actions": []})
    assert ledger.load(load_story().revision) is None
    with ledger._transaction() as db:  # what the first version of the game wrote
        db.execute('UPDATE on_loan_checkpoint SET snapshot_json = \'{"checkpoint_version": 1, "world": {}}\'')
    assert ledger.load(load_story().revision) is None
    with ledger._transaction() as db:
        db.execute("UPDATE on_loan_checkpoint SET snapshot_json = '{\"checkpoint_version\": 99}'")
    with pytest.raises(HostError, match="newer"):
        ledger.load(load_story().revision)
    with ledger._transaction() as db:
        db.execute("UPDATE on_loan_checkpoint SET snapshot_json = 'oops'")
    with pytest.raises(HostError, match="damaged"):
        ledger.load(load_story().revision)


def test_a_save_with_impossible_actions_is_refused(player):
    game = player().game
    with pytest.raises(HostError, match="damaged"):
        Game(game.story, game.maps, game.ledger, seed=1, practice=False, actions=("go:pier",))
    with pytest.raises(HostError, match="damaged"):
        Game(game.story, game.maps, game.ledger, seed=1, practice=False, actions=(7,))


def test_a_file_that_is_not_ours_is_left_alone(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("my shopping list, which is quite long " * 5)
    with pytest.raises(HostError):
        Ledger(path)
    assert path.read_text().startswith("my shopping list")


def test_playing_goes_on_when_saving_fails(player, monkeypatch):
    p = player()

    def broken(*_):
        raise HostError("The disk is full.")

    monkeypatch.setattr(p.game.ledger, "save", broken)
    assert p.say("yes").game.view().save_problem == "The disk is full."
    monkeypatch.undo()
    assert p.do("stay").game.view().save_problem == ""


# --- the writing


def every_text():
    story = load_story()
    for page in story.intro:
        yield page.text
    yield from story.lessons.values()
    yield from (story.how_to_play, *story.eyes.values())
    yield from (line.text for line in (*story.goals, *story.tips, *story.echoes))
    yield from (t.power for t in story.things.values())
    for scene in story.scenes.values():
        yield from (scene.text, *(t.text for t in scene.texts))
        for option in scene.options:
            yield from (t for t in (option.say, option.reply, option.now) if t)
    for ending in story.endings:
        yield from (ending.text, ending.hint)
    for place in (*NIGHT.places, *load_city().practice.places):
        yield from (place.look, place.dark, *(r.locked for r in place.roads if r.locked))


def syllables(word):
    groups = len(re.findall(r"[aeiouy]+", word.lower().removesuffix("e")))
    return max(groups, 1)


def test_an_eight_year_old_can_read_it():
    """Flesch-Kincaid: the number is a US school grade. Third grade is eight years old."""
    text = "\n".join(every_text())
    sentences = [s for s in re.split(r"[.!?:\n]+", text) if re.search(r"[a-zA-Z]", s)]
    words = re.findall(r"[A-Za-z']+", text)
    grade = 0.39 * len(words) / len(sentences) + 11.8 * sum(map(syllables, words)) / len(words) - 15.59
    assert grade < 3
    longest = max(sentences, key=lambda s: len(s.split()))
    assert len(longest.split()) <= 24, longest


@pytest.mark.parametrize("model, name", [(Story, "story.yaml"), (City, "city.yaml")])
def test_files_load(model, name):
    model.model_validate(load(name))


def test_a_typo_in_the_story_is_noticed():
    raw = load("story.yaml")
    raw["endings"][0]["when"] = ["said_mo"]
    with pytest.raises(ValueError, match="said_mo"):
        Story.model_validate(raw)


def test_a_typo_in_the_city_is_noticed():
    raw = load("city.yaml")
    raw["night"]["places"][0]["roads"][0]["to"] = "pier"
    with pytest.raises(ValueError, match="shop -> pier"):
        City.model_validate(raw)
