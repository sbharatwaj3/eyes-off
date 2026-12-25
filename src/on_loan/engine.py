"""One run. Every change happens in `Game.act`, and a save is nothing but the list of actions."""

from __future__ import annotations

import random
from dataclasses import replace
from uuid import uuid4

from on_loan import world as city
from on_loan.contracts import (
    BLIND,
    BLURRY,
    CLEAR,
    Card,
    Choice,
    City,
    EndingView,
    HostError,
    Outcome,
    Road,
    State,
    Story,
    View,
    World,
)
from on_loan.implants import BLURRY_MINUTES, eyes, look_at_map, minutes_until_worse, road_choices, sees_ads
from on_loan.narrative import (
    Ledger,
    can_talk,
    facts,
    first,
    fits,
    hint,
    lesson,
    minutes_left,
    options,
)

ADS_NEWS = "VEX is putting ads on your map, because you did not pay."
PAID_MINUTES, FIXED_MINUTES = 10, 15
MOVES_BEFORE_RENT = 2


class NotPossible(Exception):
    """An action that is not on the list right now."""


class Game:
    def __init__(
        self,
        story: Story,
        maps: City,
        ledger: Ledger,
        *,
        seed: int,
        practice: bool = True,
        blind: bool = False,
        actions: tuple[str, ...] = (),
    ) -> None:
        self.story, self.maps, self.ledger = story, maps, ledger
        self.setup = {"seed": seed, "practice": practice, "blind": blind}
        self.run_id = uuid4().hex
        self.actions: list[str] = []
        self.points: list[tuple[int, str]] = []
        self.save_problem = ""
        self.new_ending = False
        self.state = (
            State(practice=True, place=maps.practice.start) if practice else self._nightfall(frozenset())
        )
        if not practice:
            self.state = replace(self.state, scenes=("job",))
        for action in actions:
            try:
                self._do(action)
            except (NotPossible, StopIteration, AttributeError) as error:
                raise HostError("The saved game is damaged and cannot be continued.") from error

    # --- for the screen

    @property
    def world(self) -> World:
        return self.maps.practice if self.state.practice else self.maps.night

    def view(self) -> View:
        s, story = self.state, self.story
        place = self.world.place(s.place)
        scene = story.scenes[s.scenes[0]] if s.scenes else None
        ending = next((e for e in story.endings if e.id == s.ending), None)
        if ending:
            choices = []
        elif scene:
            choices = [
                Choice(
                    f"pick:{o.id}",
                    o.say,
                    ", ".join(
                        part
                        for part in (
                            f"${o.money}" if o.money else "",
                            f"{o.minutes} min" if o.minutes else "",
                            "a promise" if o.promise else "",
                        )
                        if part
                    ),
                    why=f"you have ${s.money}" if o.money > s.money else "",
                    enabled=o.money <= s.money,
                )
                for o in options(scene, s)
            ]
        else:
            choices = road_choices(self.world, s)
            if not s.practice:
                choices += [
                    Choice(f"talk:{key}", other.talk)
                    for key, other in story.scenes.items()
                    if can_talk(other, s)
                ]
        return View(
            practice=s.practice,
            eyes=eyes(s),
            eyes_minutes=minutes_until_worse(s),
            minutes_left=max(0, minutes_left(s)),
            money=s.money,
            lives=max(0, 2 - s.caught),
            promises=s.promises,
            goal=first(story.goals, facts(s)),
            title=place.name,
            text=lesson(story, self.world, s)
            if s.practice and not scene and not ending
            else place.dark
            if eyes(s) == BLIND
            else place.look,
            news=s.news or (ADS_NEWS if sees_ads(s) else ""),
            map=look_at_map(self.world, s),
            choices=tuple(choices),
            things=tuple(f"{t.name}: {t.power}" for flag, t in story.things.items() if flag in s.flags),
            scene=scene and Card(scene.who, first(scene.texts, facts(s)) or scene.text),
            ending=ending
            and EndingView(
                title=ending.title,
                text=ending.text,
                money=s.money + ending.money,
                echoes=tuple(line.text for line in story.echoes if fits(line.when, facts(s))),
                new=self.new_ending,
            ),
            save_problem=self.save_problem,
        )

    def hint(self) -> str:
        return hint(self.story, self.world, self.state)

    def how_to_play(self) -> str:
        return self.story.how_to_play

    def act(self, action: str) -> Outcome:
        try:
            cards = self._do(action)
        except NotPossible:
            return Outcome(self.view())
        self._save()
        return Outcome(self.view(), tuple(cards))

    def turning_points(self) -> tuple[tuple[int, str], ...]:
        return tuple(self.points)

    def back_to(self, point: int) -> Game:
        """The same night, up to just before that choice."""
        game = Game(self.story, self.maps, self.ledger, **self.setup, actions=tuple(self.actions[:point]))
        game._save()
        return game

    # --- saving

    def _save(self) -> None:
        try:
            if self.state.ending:
                self.new_ending = self.ledger.finish(self.run_id, self.state.ending, self.state.minutes)
            else:
                self.ledger.save(
                    self.run_id,
                    {"revision": self.story.revision, **self.setup, "actions": self.actions},
                )
            self.save_problem = ""
        except HostError as error:
            self.save_problem = str(error)

    # --- the rules

    def _nightfall(self, flags: frozenset[str]) -> State:
        night, rng = self.maps.night, random.Random(self.setup["seed"])
        offsets = [(w.id, rng.randrange(len(w.path))) for w in night.walkers]
        offsets += [(h.id, rng.randrange(h.period)) for h in night.hazards]
        blind = self.setup["blind"]
        return State(
            practice=False,
            place=night.start,
            flags=flags | ({"blind_start"} if blind else set()),
            offsets=tuple(offsets),
            seen=frozenset({"job"}),
            late_since=-BLURRY_MINUTES if blind else None,
        )

    def _do(self, action: str) -> list[Card]:
        kind, _, what = action.partition(":")
        before = self.state
        if before.ending or bool(before.scenes) != (kind == "pick"):
            raise NotPossible(action)
        if kind == "go":
            road = next((r for r in city.roads(self.world, before) if r.to == what), None)
            if road is None:
                raise NotPossible(action)
            if not city.is_open(road, before.flags):
                return [Card("LOCKED", road.locked)]
            cards = self._step(road.to, road)
        elif kind == "stay":
            cards = self._step(before.place)
        elif kind == "talk":
            if what not in self.story.scenes or not can_talk(self.story.scenes[what], before):
                raise NotPossible(action)
            self.state = replace(before, scenes=(what,))
            cards = []
        elif kind == "pick":
            cards = self._pick(what)
        else:
            raise NotPossible(action)
        self.actions.append(action)
        cards += self._eyes_changed(before)
        known = facts(self.state)
        if ending := next((e.id for e in self.story.endings if fits(e.when, known)), None):
            self.state = replace(self.state, ending=ending, scenes=())
        return cards

    def _step(self, target: str, road: Road | None = None) -> list[Card]:
        """Everybody moves at once: you, and all the walkers."""
        s = self.state
        by = city.danger(self.world, s, target, road and road.hazard)
        turn, minutes = s.turn + 1, s.minutes + (road.minutes if road else 1)
        s = replace(s, turn=turn, news="")
        if by and s.practice:
            self.state = s
            return [Card("CAUGHT!", self.story.lessons["caught_dark" if eyes(s) == BLIND else "caught"])]
        if by:
            self.state = replace(s, minutes=s.minutes + city.CAUGHT_MINUTES, caught=s.caught + 1)
            if self.state.caught >= 2:
                return [Card("CAUGHT AGAIN!", f"It was the {by}. That was your last chance.")]
            self.state = replace(self.state, news=f"The {by} got you once. Don't let it happen again!")
            if by == "collector":
                self._open("bruno")
            what = "pushes you back" if by in ("steam", "laser") else "sends you back"
            return [
                Card(
                    "CAUGHT!",
                    f"The {by} {what}. You lose {city.CAUGHT_MINUTES} minutes.",
                    "That was your one free chance. If you are caught again, the game is over.",
                )
            ]
        s = replace(s, minutes=s.minutes if s.practice else minutes)
        if road is None:
            heard = "You stop and listen. Now you know which roads are SAFE."
            self.state = replace(
                s,
                listened=turn,
                news="" if s.practice else heard if eyes(s) == BLIND else "One minute goes by.",
            )
            return []
        s = replace(s, place=target, moves=s.moves + 1)
        rent = MOVES_BEFORE_RENT if not self.setup["blind"] else 1
        call = not s.practice and s.moves == rent
        if call and s.late_since is None:
            s = replace(s, late_since=minutes)
        self.state = s
        if call:
            self._open("vex_call")
        for key, scene in self.story.scenes.items():
            if scene.at == s.place and fits(scene.when, facts(s)):
                self._open(key)
        return []

    def _open(self, key: str) -> None:
        s = self.state
        if key not in s.seen:
            self.state = replace(s, scenes=(*s.scenes, key), seen=s.seen | {key})

    def _pick(self, option_id: str) -> list[Card]:
        s = self.state
        key, *waiting = s.scenes
        scene = self.story.scenes[key]
        option = next((o for o in options(scene, s) if o.id == option_id), None)
        if option is None or option.money > s.money:
            raise NotPossible(option_id)
        if option.gives and not option.gives[0].startswith("asked"):
            self.points.append((len(self.actions), f"{scene.who}: {option.say}"))
        if option.goto:
            waiting = [option.goto, *waiting]
        elif option.again:
            waiting = [key, *waiting]
        s = replace(
            s,
            flags=s.flags | set(option.gives),
            scenes=tuple(waiting),
            money=s.money - option.money,
            minutes=s.minutes + option.minutes,
            promises=s.promises + option.promise,
            news="",
        )
        if "paid" in option.gives:
            s = replace(s, clear_until=s.minutes + PAID_MINUTES)
        if "fixed" in option.gives:
            s = replace(s, clear_until=max(s.minutes, s.clear_until) + FIXED_MINUTES)
        self.state = s
        cards = [Card(scene.who, option.reply, option.now or "")] if option.reply else []
        if "job" in option.gives:
            self.state = self._nightfall(s.flags)
            if not self.setup["practice"]:
                cards.append(Card("HOW TO PLAY", self.story.how_to_play))
            cards.append(Card("TIKO", self.story.lessons["night"]))
        if key == "vex_call" and not option.again and eyes(s) == BLURRY:
            cards.append(Card("BLURRY EYES", self.story.eyes["blurry"]))
        return cards

    def _eyes_changed(self, before: State) -> list[Card]:
        s, was, now = self.state, eyes(self.state if before.practice else before), eyes(self.state)
        if s.practice or was == now or "broadcast" in s.flags:
            return []
        if now == BLIND:
            return [Card("YOUR EYES ARE OFF", self.story.eyes["dark"])]
        if now == BLURRY and was == CLEAR and before.late_since is not None:
            self.state = replace(s, news="Your eyes are BLURRY again. You can't read the names.")
        return []
