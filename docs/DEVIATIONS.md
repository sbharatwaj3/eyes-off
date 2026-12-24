# Where the game departs from the spec

Each of these was a deliberate choice. The original document is kept unchanged in `docs/superpowers/specs/`.

## Changes you will notice while playing

1. **Every night is different.** The spec used the seed only for ambient detail. Here it also sets where each patrol starts and when each hazard fires. Without that, one memorised key sequence would win every run. The tests check every patrol and hazard combination: each route can always be cleared without a strike.
2. **A steam hazard in the Underbelly.** As specified, the blind route had almost nothing to listen for. A steam purge on the way out of the manifold now runs on a rhythm you can hear.
3. **Renewals are refused when they would do nothing.** You cannot pay 40₵ before the lease bounces or after the VexCorp deal. A stray `R` would otherwise have cost you the Ghost Courier ending for no benefit.
4. **Listening to the parcel is worth something.** The spec mentions trading Kestrel a "parcel clue". Inspecting the parcel with the thermal strip, the RF sniffer, or right after Active Listen earns one clue trade, so attention can replace a favor.
5. **Thermal vision shows no locks or hazards on the map.** The spec left this open; a heat sensor should not be able to read a keypad.
6. **Payouts.** The spec asked for rewards without amounts: Ghost Courier 600₵, Indentured Eyes 350₵, Black Market Fence 900₵, the others nothing.
7. **Messages arrive as a call.** At 80x24 the comm feed has room for about three lines, which hid the missed payment and VexCorp's offer. New messages now open in a dialog you dismiss with Enter. The feed and the log under `C` still keep them all.
8. **The drone lingers at the relay dishes.** With the obvious patrol loop it passed over every second turn, so stopping there to sell the parcel always got you caught. The tests now also check that every place you can make a deal has a safe moment to stand still.

9. **The run is saved after every action,** not only on Save & Quit. Closing the terminal window would otherwise lose it.
10. **News cannot be skipped by accident.** For half a second after a message or the debrief opens, Enter does nothing, so a double press on a deal does not close the reply unread.

## Changes under the hood

11. **`engine.py` is its own module.** The spec put the engine, the app and the CLI in one `app.py`.
12. **Patrol history travels inside the world state**, keyed by turn, instead of being passed to `perceive()` separately. The two cannot get out of step.
13. **The frame carries map links.** A map cannot be drawn from a list of nodes alone.
14. **The interface never receives node ids**, only opaque exit ids and grid positions, so it cannot leak a hidden path even by accident.
15. **Pickups, extraction and the black-market sale are comm options** tied to a location. The spec implied extra actions but listed no commands for them.
16. **Some contract details changed before they were frozen:** command deserialization uses a discriminated union, run ids are stable strings so a run cannot be recorded twice, and `TurnOutcome` carries a sanitized view.
17. **The project prefers an installed Python** over the one uv downloads, and does not pin 3.12. Windows Smart App Control blocks the downloaded one because it is unsigned. Any Python from 3.12 up works.
