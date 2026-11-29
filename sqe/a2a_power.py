"""S248 (XO 2026-11-28: the war sim's air fighting by type, from what DCS showed): each fighter type's air-to-air power, used by the war sim for the fights
nobody flies. Before S248 every red fighter counted the same and blue fighters counted by role only.

Evidence (dedicated server, all AI, pair against pair, 100 nm head-on at 20,000 ft, two legs a match; `test-runs/S236/REPORT.md`; S231 missile ranges
`sqe/data/missile_ranges.json`). Exchanges are jets lost by each side, missiles still flying after their shooter died included ("trades"):
- F-14B(U) vs F-16C 2 : 4, vs F/A-18C 3 : 4; F-14B vs F-15C 4 : 4, vs MiG-31 0 : 4; F-14B vs F-14B(U) 4 : 4 (AIM-54 at 50 to 60 nm).
- F-15C vs MiG-29S 3 : 4, vs MiG-23MLD 0 : 4; F-16C vs Su-27 0 : 4, vs F-4E 0 : 4; F/A-18C vs MiG-29A 0 : 4.
- Su-30 (six R-77) vs F-14B(U) 4 : 2, F-14B 4 : 4, F-15C 3 : 4, F-16C 4 : 3, F/A-18C 4 : 4 (19 lost for 17).
- Semi-active red missiles (R-27ER, R-24, R-33, R-40) die with their shooter: those types lost their head-to-heads against blue without a kill.
The figures below turn those exchanges into one power per type, the F-16C = 1.0; an exchange of 2 : 1 is read as about 1.4 times the power (the square root:
a pair against a pair is one sample, so the step is damped; judgment call, firmness low to medium, one or two legs a match). Types not in the duels get
the figure of the closest type and say so.

Both tables are scaled in the war sim (`war.RED_POWER_SCALE` per theatre, `war.BLUE_POWER_SCALE`) so that a Level 3 starting fleet counts as much as
before S248: the types shape each fight, each theatre's overall air strength stays where the earlier tuning put it.
"""
from __future__ import annotations

# red fighter types (pydcs class names)
RED_POWER = {
    "Su_30": 1.0,        # traded 19 for 17 against the five blue fighters: about even with the blue average, a little under the F-16C (4 : 3)
    "MiG_29S": 0.8,      # R-77 plus R-27ER: 3 F-15C for 4
    "Su_27": 0.35,       # R-27ER, semi-active: 0 : 4 against the F-16C; kept above the old types for its reach (25.6 nm at 20,000 ft, S231)
    "MiG_31": 0.35,      # R-33, semi-active: 0 : 4 against the F-14B
    "MiG_29A": 0.3,      # R-27ER, semi-active: 0 : 4 against the F/A-18C
    "MiG_25PD": 0.25,    # R-40, semi-active: lost to the MiG-31 (not flown against blue): judgment call below the MiG-31
    "MiG_23MLD": 0.25,   # R-24R, semi-active: 0 : 4 against the F-15C
    "F_4E": 0.15,        # AIM-7E: never fired against the F-16C (0 : 4)
    "F_5E_3": 0.15,      # AIM-9B only: never fired against the MiG-29S
    "MiG_21Bis": 0.15,   # R-60 only: never fired against the Su-27
}
RED_POWER_DEFAULT = 0.35

# blue fighter types (SQE aircraft keys)
BLUE_POWER = {
    "F-14BU": 1.4,       # AIM-54 first at 50 to 60 nm: 2 : 4 against the F-16C (an exchange of 2: about 1.4)
    "F-14B": 1.3,        # the same Phoenix; even with the F-15C (4 : 4), a hair under the F-14B(U) on the tie-break
    "F-15C": 1.2,        # even with the F-14B; 3 : 4 against the MiG-29S
    "F-16C": 1.0,        # the reference
    "FA-18C": 1.0,       # 3 : 4 against the F-14B(U), as the F-16C did 2 : 4 (judgment call: equal to the F-16C)
}
BLUE_POWER_DEFAULT = 1.0


def red_power(cls_name: str) -> float:
    return RED_POWER.get(cls_name, RED_POWER_DEFAULT)


def blue_power(aircraft: str) -> float:
    return BLUE_POWER.get(aircraft, BLUE_POWER_DEFAULT)
