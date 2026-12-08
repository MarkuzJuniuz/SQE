"""S276 (XO 2026-12-08): where your own flight starts: on the runway or catapult (the default), or on the ramp with engines running, or cold.

A ramp start adds time before the take-off on your card: taxi (both ramp starts) and start-up with alignment (cold only). Every other time in the
mission hangs on your take-off time, so the whole plan moves with it. Takeoff Buffer (Settings) is added on top: it is your own correction.

Every figure below is a JUDGMENT CALL from memory of the DCS modules; none is measured in DCS or taken from a checklist.

Pure functions, no pydcs."""
from __future__ import annotations

RUNWAY, HOT, COLD = "runway", "hot", "cold"
# (saved value, the words in Settings), in the order the drop-down shows them
CHOICES = ((RUNWAY, "Runway or Catapult"), (HOT, "Ramp, Engines Running"), (COLD, "Ramp, Cold"))
# the words after your TAKEOFF row on the card and the Launch line of the briefing (nothing for the runway)
CARD_WORDS = {HOT: "ramp, engines on", COLD: "ramp, cold"}

# False: a carrier flight starts on the catapult whatever the setting says. The deck start has not been flown with a person leading the taxi
# (the question is whether the AI wingmen follow and launch, or the deck jams).
CARRIER_RAMP_START = False

TAXI_S = 5 * 60                      # from the parking spot to rolling
# start-up and alignment, cold only, by aircraft key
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


def allowance_s(kind: str, aircraft_key: str) -> int:
    """The seconds this start adds before your take-off."""
    if kind == HOT:
        return TAXI_S
    if kind == COLD:
        return TAXI_S + START_UP_S.get(aircraft_key, START_UP_OTHER_S)
    return 0
