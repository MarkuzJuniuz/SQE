"""S248 / S249 (XO 2026-11-28: the war sim's air fighting by type, from what DCS showed; "a complex model out of the data"): each fighter type's air-to-air
power, used by the war sim for the fights nobody flies. Before S248 every red fighter counted the same and blue fighters counted by role only.

S249 evidence (dedicated server, all AI, BOTH SIDES AT HIGH SKILL as SQE flies blue always and red at Level 3; 2026-11-28 / 29):
- Duel matrix: every blue fighter against every red one, 2 v 2, 4 v 2 and 2 v 4, two repeats, each match two legs with the sides swapped, 100 nm head-on
  at 20,000 ft over open sea, SQE's air-to-air kit, AttackGroup + Open Fire (20 missions, 480 legs, plus a second flight of one mission on the server box;
  320 legs clean: a leg where a missile from another lane hit a jet before the fight ended is left out). Missiles still flying after their shooter died count.
- Merge set: 2 v 2 starting 6 nm head-on (7 missions, 160 legs, 153 clean).
- Model (Lanchester-style, fitted by maximum likelihood with a weak pull toward equal): each jet of a side dies with chance 1 - exp(-rate),
  rate = exp(c + p_foe - p_own) x (n_foe / n_own) ^ alpha. The power below is exp(p), the F-16C = 1.0; alpha came out 1.13 (5 to 95 %: 0.91 to 1.48):
  numbers count about squared, as Lanchester's square law has it.
- Each power = the BVR fit x 0.93 + the merge fit x 0.07 on the log scale (about 7 % of air kills in XO's flown SQE runs were IR missiles or guns).
- Check on legs the fit never saw (fit on repeat 1, predict repeat 2, and back): 0.35 jets wrong per side and leg, against 0.43 / 0.49 for S248's hand
  table and 1.09 if every type counted the same.
- At pydcs's default (Average) skill, the first eight missions showed the F-14s far stronger and the F-15C weak: the AI skill, not the jets (kept in
  `test-runs/S249-avg`). Tools: `.claude/crew-chief-internal/probes/s249/`.

Both tables are scaled in the war sim (`war.RED_POWER_SCALE` per theatre, `war.BLUE_POWER_SCALE`) so that a Level 3 starting fleet counts as much as
before S248: the types shape each fight, each theatre's overall air strength stays where the earlier tuning put it.
"""
from __future__ import annotations

# red fighter types (pydcs class names); in brackets the BVR / merge fits and the BVR fit's 5 to 95 % band
RED_POWER = {
    "MiG_29S": 0.34,     # BVR 0.32 (0.24 to 0.42), merge 0.85: the only red fighter that won up close (27 kills for 11 lost)
    "Su_30": 0.27,       # BVR 0.26 (0.19 to 0.35), merge 0.43; nearly even with the F-14B (14 kills for 18 lost), 1 for 14 against the F-15C
    "MiG_29A": 0.23,     # BVR 0.23 (0.13 to 0.33), merge 0.26
    "Su_27": 0.17,       # BVR 0.16 (0.11 to 0.22), merge 0.34
    "MiG_31": 0.16,      # BVR 0.16 (0.09 to 0.24), merge 0.08
    "MiG_25PD": 0.10,    # BVR 0.11 (0.06 to 0.16), merge 0.02
    "MiG_23MLD": 0.10,   # BVR 0.09 (0.06 to 0.13), merge 0.42
    "F_4E": 0.10,        # not in the matrix (no pack fields it today): judgment call, the MiG-23MLD's figure (a semi-active missile of that age)
    "MiG_21Bis": 0.06,   # BVR 0.06 (0.02 to 0.08), merge 0.10
    "F_5E_3": 0.06,      # not in the matrix: judgment call, the MiG-21Bis's figure (heat-seekers only)
}
RED_POWER_DEFAULT = 0.16     # a type nobody measured: the middle of the fitted red types (the Su-27 / MiG-31)

# blue fighter types (SQE aircraft keys)
BLUE_POWER = {
    "F-15C": 1.64,       # BVR 1.67 (1.30 to 2.51), merge 1.26: the best blue fighter at long range and up close
    "F-16C": 1.0,        # the reference
    "FA-18C": 0.64,      # BVR 0.68 (0.49 to 1.05), merge 0.31
    "F-14BU": 0.47,      # BVR 0.51 (0.37 to 0.74), merge 0.17: strong first shots, caught once the fight closes
    "F-14B": 0.44,       # BVR 0.47 (0.35 to 0.60), merge 0.22
}
BLUE_POWER_DEFAULT = 1.0


def red_power(cls_name: str) -> float:
    return RED_POWER.get(cls_name, RED_POWER_DEFAULT)


def blue_power(aircraft: str) -> float:
    return BLUE_POWER.get(aircraft, BLUE_POWER_DEFAULT)
