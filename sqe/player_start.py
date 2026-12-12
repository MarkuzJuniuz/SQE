"""S276 (XO 2026-12-08): where your own flight starts: on the runway (the default), or on the ramp with engines running, or cold.
S277 (XO 2026-12-08): the carrier has a setting of its own: the catapult (the default) or the deck with engines running.
S278 (XO 2026-12-09): and the deck, cold. A real carrier jet normally starts cold on the deck: spotted with engines off, start-up and INS alignment
there, then taxi to the catapult (FROM MEMORY, not sourced).

A ramp or deck start adds time before the take-off on your card: taxi (both) and start-up with alignment (a cold start only). Every other time
in the mission hangs on your take-off time, so the whole plan moves with it. Takeoff Buffer (Settings) is added on top: it is your own correction.

Every figure below is a JUDGMENT CALL from memory of the DCS modules; none is measured in DCS or taken from a checklist.

Pure functions, no pydcs."""
from __future__ import annotations

RUNWAY, HOT, COLD = "runway", "hot", "cold"
# (saved value, the words in Settings), in the order the drop-down shows them: at a field, and on the carrier (a setting of its own)
CHOICES = ((RUNWAY, "Runway"), (HOT, "Ramp, Engines Running"), (COLD, "Ramp, Cold"))
CARRIER_CHOICES = ((RUNWAY, "Catapult"), (HOT, "Deck, Engines Running"), (COLD, "Deck, Cold"))
# the words after your TAKEOFF row on the card and the Launch line of the briefing (nothing for the runway)
CARD_WORDS = {HOT: "ramp, engines on", COLD: "ramp, cold"}
CARRIER_CARD_WORDS = {HOT: "deck, engines on", COLD: "deck, cold"}
# what the briefing says you do first
DO_FIRST = {HOT: "taxi first", COLD: "start up and taxi first"}
CARRIER_DO_FIRST = {HOT: "taxi to the catapult first", COLD: "start up and taxi to the catapult first"}

TAXI_S = 5 * 60                      # from the parking spot to rolling
DECK_TAXI_S = 5 * 60                 # from the deck spot to the catapult and hooked up: a JUDGMENT CALL, the same figure as the field until a person's flight tunes it
# start-up and alignment, cold only (field and deck alike), by aircraft key
START_UP_S = {
    "F-15C": 4 * 60,                 # Flaming Cliffs: a few switches
    "A-10A": 4 * 60,                 # Flaming Cliffs
    "FA-18C": 10 * 60,
    "F-16C": 12 * 60,
    "A-10C": 12 * 60,
    "A-10C2": 12 * 60,
    "F-14B": 12 * 60,
    "F-14BU": 12 * 60,
}
START_UP_OTHER_S = 12 * 60           # a type with no entry: the long figure
# F-14 RIO navigation after a cold start: Jester waits until this long before your take-off time (or until you are airborne), because a mission
# script cannot see whether the jet has power
RIO_BEFORE_TAKEOFF_S = 2 * 60


def choice(value) -> str:
    """The saved value as one of RUNWAY, HOT, COLD; anything else counts as the runway."""
    if value == HOT or value == COLD:
        return value
    return RUNWAY


def carrier_choice(value) -> str:
    """The saved carrier value as RUNWAY (the catapult), HOT (the deck, engines running) or COLD (the deck, cold); anything else is the catapult."""
    if value == HOT or value == COLD:
        return value
    return RUNWAY


def words(kind: str, on_carrier: bool = False) -> str:
    """The card words for this start (nothing for the runway or catapult)."""
    if on_carrier:
        return CARRIER_CARD_WORDS.get(kind, "")
    return CARD_WORDS.get(kind, "")


def do_first(kind: str, on_carrier: bool = False) -> str:
    """What the briefing says you do before the take-off roll (nothing for the runway or catapult)."""
    if kind == RUNWAY:
        return ""
    if on_carrier:
        return CARRIER_DO_FIRST.get(kind, "")
    return DO_FIRST.get(kind, "")


def allowance_s(kind: str, aircraft_key: str, on_carrier: bool = False) -> int:
    """The seconds this start adds before your take-off."""
    start_up_s = START_UP_S.get(aircraft_key, START_UP_OTHER_S)
    if kind == HOT and on_carrier:
        return DECK_TAXI_S
    if kind == COLD and on_carrier:
        return DECK_TAXI_S + start_up_s
    if kind == HOT:
        return TAXI_S
    if kind == COLD:
        return TAXI_S + start_up_s
    return 0
