# Where the game departs from the spec

The original document is kept unchanged in `docs/superpowers/specs/`. The first version followed it closely, and the first real player was lost from the first screen. The second version keeps the idea and the rules underneath, and rebuilds everything a player reads or touches.

## Kept from the spec

The rented eyes that fade in steps, the box for Pier 9 before 04:00, three routes of which the tunnels are always free, walkers that move when you move, two strikes, listening in the dark, paying to see, borrowed gear, favors, the sealed parcel with somebody's sight in it, and a screen that never gets to know more than the player does.

## Changed

0. **New name.** The spec calls the game "Your Eyes Are On Loan". It is now Eyes Off, and `eyesoff` starts it. The Python package is still called `on_loan`.
1. **One list instead of ten keys.** Movement, talking, waiting, listening, paying and the box are lines in one list.
2. **Danger is said in words.** The spec let the player work it out from patrol headings and sound cues. Now each road says `SAFE`, `DANGER` or `?`. The puzzle is where to go, when, and at what price, not how to read the screen.
3. **A story opening and a practice level.**
4. **New story.** Fewer names, one company instead of two, no jargon. Sable, Marrow, Kestrel, Tiko and VEX are still here; Oslo, Bruno, the drone, the list and the boat are new. See [STORY.md](STORY.md).
5. **20 endings instead of 6,** a "because of you" line for the people you met, and a way back to any choice.
6. **Eyes have three states,** clear, blurry and off. The spec had four tiers; the ads of its third one now come in the second half of blurry.
7. **Borrowed gear simply works once you have it.** No slot, no swapping, one sentence each.
8. **Every part of the city has its own danger,** and each of them can become a friend.
9. **The night is 75 minutes long,** 2:45 to 4:00. The spec gave 90, which never felt close.
10. **Every night is different.** The seed decides where the walkers start. The tests go through all of them.
11. **Talking takes minutes but nobody walks meanwhile,** so a conversation can never get you caught.
12. **A save is the list of your actions,** written after each one. That is also what makes going back in time possible.
13. **No animated static,** so `--reduced-motion` is gone.
14. **The project prefers an installed Python** over the one uv downloads. Windows Smart App Control blocks the downloaded one because it is unsigned.
