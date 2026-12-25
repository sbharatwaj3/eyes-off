"""Every ending and every "because of you" line, reached by really playing."""

import pytest

from on_loan.narrative import facts, fits, load_story
from on_loan.world import danger

LOW = ("clinic", "tunnel", "pipes", "drain", "pier")


def job(p):
    return p.say("yes")


def open_box(p):
    return p.do("talk:box").say("open", "yes")


def get_caught(p):
    """Walk into danger on purpose, twice."""
    while not p.state.ending:
        p.shrug()
        world, state = p.game.world, p.state
        listed = [c.action for c in p.game.view().choices]
        bad = ["stay"] if danger(world, state, state.place) else []
        bad += [
            f"go:{r.to}"
            for r in world.place(state.place).roads
            if danger(world, state, r.to, r.hazard) and f"go:{r.to}" in listed
        ]
        p.do((bad or ["stay"])[0])
    return p


def wait(p):
    while not p.state.ending:
        p.do("stay")
    return p


def roofs(p, *talk):
    """The box is open, Tiko has been asked, and you stand at the dishes."""
    open_box(job(p)).to("station", "pigeons")
    return p.say("no", "code", *talk, "leave").to("sign", "dishes")


ROUTES = {
    "stayed_home": lambda p: p.say("ask", "no"),
    "clean": lambda p: job(p).to("station", *LOW).say("give"),
    "promises": lambda p: job(p).to("station", "clinic").say("no", "heat", "fix").to(*LOW[1:]).say("give"),
    "followed": lambda p: (
        job(p).to("station", "clinic").shrug().do("talk:pay").say("yes").to(*LOW[1:]).say("give")
    ),
    "you_looked": lambda p: open_box(job(p)).to("station", *LOW).say("give"),
    "double_cross": lambda p: job(p).to("station", "clinic").say("yes").to(*LOW[1:]).say("give"),
    "every_name": lambda p: job(p).to("station", *LOW[:2]).say("take").to(*LOW[2:]).say("names"),
    "kept_secret": lambda p: job(p).to("station", *LOW).say("ask", "give"),
    "partners": lambda p: job(p).to("station", *LOW).say("ask", "partner"),
    "sailed": lambda p: job(p).to("station", *LOW[:4]).say("take").to("pier").say("sail"),
    "kept": lambda p: job(p).to("station", *LOW).say("keep"),
    "company": lambda p: (
        job(p).to("station", "gate").meet("marrow").say("pay").to("bridge", "desk").say("give")
    ),
    "hush": lambda p: (
        job(p).to("station", *LOW[:2]).say("take").to("pipes", "dishes", "road", "desk").say("list", "yes")
    ),
    "new_eyes": lambda p: open_box(job(p)).to("station", "clinic").say("no", "implant", "yes"),
    "sold": lambda p: roofs(p, "buyer").say("sell"),
    "everybody_sees": lambda p: roofs(p, "come").say("together").to("road", "pier").say("give"),
    "late_truth": lambda p: wait(roofs(p, "come").say("together").to("pipes")),
    "caught_truth": lambda p: get_caught(roofs(p, "stay").say("alone")),
    "caught": lambda p: get_caught(job(p).to("station")),
    "late": lambda p: wait(job(p)),
}

# Other nights, for the "because of you" lines that the shortest ways to an ending do not touch.
SIDE_STEPS = {
    "oslo and marrow": lambda p: (
        job(p)
        .to("station")
        .say("walk")
        .to("gate")
        .meet("marrow")
        .say("dad")
        .to("bridge", "desk")
        .say("pizza")
        .to("road", "pier")
        .say("give")
    ),
    "oslo, but marrow is paid": lambda p: (
        job(p)
        .to("station")
        .say("taxi")
        .to("gate")
        .meet("marrow")
        .say("promise")
        .to("bridge", "desk", "road", "pier")
        .say("give")
    ),
    "oslo sees again": lambda p: (
        open_box(job(p))
        .to("station")
        .say("walk")
        .to("pigeons")
        .say("no", "code", "come")
        .to("sign")
        .say("free")
        .to("dishes")
        .say("together")
        .to("road", "pier")
        .say("give")
    ),
    "oslo is left, and sees again": lambda p: (
        open_box(job(p))
        .to("station")
        .say("leave")
        .to("pigeons")
        .say("no", "code", "biscuit")
        .to("sign")
        .say("radio")
        .to("dishes")
        .say("alone")
        .to("road", "pier")
        .say("give")
    ),
    "tiko is caught too": lambda p: get_caught(
        job(p).to("station", "pigeons").say("no", "come").to("station")
    ),
    "tiko waves": lambda p: (
        job(p)
        .to("station", "pigeons")
        .say("no", "come")
        .to("sign", "dishes", "pipes", "drain")
        .say("take")
        .to("pier")
        .say("sail")
    ),
    "the boat stays": lambda p: job(p).to("station", *LOW[:4]).say("take").to("pier").say("give"),
    "biscuit goes home": lambda p: get_caught(
        job(p).to("station", "pigeons").say("no", "biscuit").to("station")
    ),
    "one promise to dr. kestrel": lambda p: (
        job(p).to("station", "clinic").say("no", "fix").to(*LOW[1:]).say("give")
    ),
    "no quiet deal": lambda p: (
        job(p)
        .to("station", *LOW[:2])
        .say("take")
        .to("pipes", "dishes", "road", "desk")
        .say("list", "no")
        .to("road", "pier")
        .say("give")
    ),
    "bruno sleeps late": lambda p: (
        meet_bruno(open_box(job(p)).to("station"), "leave")
        .to("pigeons")
        .meet("tiko")
        .say("come")
        .to("sign", "dishes")
        .say("together")
        .to("road", "pier")
        .say("give")
    ),
    "the list is left": lambda p: job(p).to("station", *LOW[:2]).say("leave").to(*LOW[2:]).say("give"),
    "the list is kept": lambda p: job(p).to("station", *LOW[:2]).say("take").to(*LOW[2:]).say("give"),
}


@pytest.mark.parametrize("ending", ROUTES)
@pytest.mark.parametrize("seed", range(6))
def test_ending(ending, seed, player):
    p = ROUTES[ending](player(seed=seed))
    assert p.state.ending == ending
    assert p.game.view().ending.text


def test_every_ending_is_covered():
    assert set(ROUTES) == {e.id for e in load_story().endings}


def bruno(p, answer):
    """Take the list, go back up, get caught by the collector once and talk to him."""
    job(p).to("station", *LOW[:2]).say("take").to("clinic")
    return meet_bruno(p, answer).to("tunnel", "pipes", "drain", "pier").say("give")


def meet_bruno(p, answer):
    p.shrug()
    while p.state.caught == 0:
        coming = danger(p.game.world, p.state, p.state.place)
        p.do("stay")
        assert coming in (None, "collector")
    return p.say(answer)


@pytest.mark.parametrize("seed", range(4))
def test_every_line_about_your_choices_can_come_up(player, seed):
    seen = set()
    nights = [*ROUTES.values(), *SIDE_STEPS.values()]
    nights += [lambda p, a=answer: bruno(p, a) for answer in ("list", "ask", "leave")]
    for night in nights:
        state = night(player(seed=seed)).state
        seen |= {line.text for line in load_story().echoes if fits(line.when, facts(state))}
    assert {line.text for line in load_story().echoes} == seen


def test_helping_people_makes_the_city_safer(player):
    p = SIDE_STEPS["oslo and marrow"](player(seed=2))
    assert "guard_friend" in p.state.flags
    assert all(danger(p.game.maps.night, p.state, place) != "guard" for place in ("gate", "bridge", "desk"))


@pytest.mark.parametrize("seed", range(5))
def test_go_back_in_time(player, seed):
    p = ROUTES["everybody_sees"](player(seed=seed))
    point, label = next(t for t in p.game.turning_points() if "plug it in" in t[1])
    p.game = p.game.back_to(point)
    assert p.state.ending is None and "broadcast" not in p.state.flags
    assert p.game.view().scene.title == "THE GIANT DISHES"
    p.say("leave").to("road", "pier").say("give")
    assert p.state.ending == "you_looked"
