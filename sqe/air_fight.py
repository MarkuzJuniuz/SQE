"""S251 stage 3 (XO 2026-11-29: "a model that predicts the outcomes of the missions to be as close as to how it would've come up if actually done inside
DCS"): the air fight of a package nobody flies, as DCS showed it.

Who meets whom: the mission builder puts `package.n_def` red fighters against a package (patrols first, the rest alert pairs: red_air_picture.py,
threat.expected_defenders). In 35 whole-turn all-AI DCS runs (S251 batches A / B, 130 strike-side packages) the red jets that really fought a package
(fired at it, or were fired at or killed by it) were a steady share of n_def that depends on the kind of package (MEET_SHARE): a DEAD package lingers by
the SAM sites the patrols guard, a plain strike or a standoff release is in and out. That share counts only the jets that fired or were fired at, so it
undercounts the jets in the fight: ENGAGE_FACTOR, fitted so the red losses add up to DCS's (held-out: fit on half the runs, predict the other half).

The exchange: S249's model (`a2a_power`, fitted on High-skill DCS duels): each red jet that fights dies with chance
1 - exp(-exp(C + p_blue - p_red) x (n_blue / n_red) ^ ALPHA), each blue jet the same with the sides swapped and x BLUE_FACTOR (fitted the same way:
in a mission red fights with the set-up on its side, ground control, scrambles from close by, blue's strikers busy with their job).
p = the log of the type power, unscaled (the powers are DCS's own; the war's RED_POWER_SCALE is for the older defence term). Blue's shooters are its
fighters plus OTHER_SHOOTER_WEIGHT of the rest (SEAD and strike jets carry a few air-to-air missiles).

Fitted on exactly the war sim's inputs (probes/s251/fit_air_war.py, 2026-11-29: the planned flights, red's fighter squadrons nearest the target, n_def):
per kind the model's red / blue losses match the flown ones (56 runs: Standoff DEAD red 4.01 / 3.86 flown, blue 1.60 / 1.80; strike 1.44 / 1.50, 0.71 / 0.97;
CAS 1.74 / 1.90, 0.79 / 0.45). The two halves of the runs differ by up to half in their totals (a whole case can lose 22 red jets): refit as more runs come in.
Plain Python, no pydcs. Its own seeded Random (campaign, day, turn, package), so the war sim's own random stream is untouched.
"""
from __future__ import annotations
import math
import random

from . import a2a_power
from .loadouts import ENEMY_FIGHTERS, red_fighter
from .models import Role

C = -0.21                # S249 BVR fit (how deadly a fight is overall)
ALPHA = 1.13             # S249: what numbers are worth (about Lanchester's square law)
ENGAGE_FACTOR = 0.82     # S259b: red fighters in the fight = this x MEET_SHARE x n_def (refit on the 56 new-track runs of batches A / B, v0.41.746+, red fighter losses in total; halves 0.87 / 0.73; was 0.91 on the old track)
BLUE_FACTOR = 1.58       # S259b: blue dies this much faster than in the duels (56 new-track runs, blue air losses in total; halves 1.40 / 2.01, a wide gap: refit as runs come in; was 1.90 on the old track)
OTHER_SHOOTER_WEIGHT = 0.5   # a SEAD / strike jet counts as half a fighter among blue's shooters (judgment call; a fitted value moved 0.2 to 1.0 between halves)
REACH_NM = 130           # red's fighters come from fields this close to the target (red_air_picture.ALERT_REACH_NM)
NM = 1852.0
SEED_SALT = ""           # probes only: the harness sets it per sample so its 300 samples draw different fights (the war leaves it empty)

# S259b (2026-12-01): refit on the 56 NEW-track runs (201 strike-side packages): the race-track cover keeps red's fighters off plain strikes (0.26 -> 0.05), CAS 0.33 -> 0.13, SEAD 0.54 -> 0.38.
# Too few packages to move (judgment calls): STRIKE STANDOFF (4, measured 0.00) and STRIKE RUNWAY (3, 0.00) take the plain strike's share (in and out), CAS SEAD (1) takes STRIKE SEAD's, COUNTER_AIR SWEEP (2, measured 0.58) stays 0.29.
# red FIGHTERS that fought a package / its n_def, by kind of package (S251, all 56 runs of batches A / B, 181 packages, 2026-11-29; the kind is the objective type and its aim; raid bombers
# a package's fighters met on the way are left out: the war takes these losses off red's fighter squadrons)
MEET_SHARE = {
    "DEAD STANDOFF": 0.57,
    "STRIKE SEAD": 0.38,
    "CAS SEAD": 0.38,
    "STRIKE STANDOFF": 0.05,
    "CAS": 0.13,
    "COUNTER_AIR SWEEP": 0.29,
    "STRIKE": 0.05,
    "STRIKE RUNWAY": 0.05,
}
# kinds the runs did not fly yet take their type's measured kind (judgment call): any DEAD lingers by its site like the Standoff DEAD, and so on
MEET_SHARE_BY_TYPE = {"DEAD": 0.57, "STRIKE": 0.05, "CAS": 0.13, "COUNTER_AIR": 0.29}
MEET_SHARE_DEFAULT = 0.40

BLUE_FIGHTER_ROLES = (Role.TARCAP, Role.ESCORT, Role.SWEEP, Role.CAP)

# S257 (XO 2026-11-29: "How about if I change the AI difficulty per side?"): each DCS AI skill's air-to-air power offset (log scale), fitted on mixed-skill duels
# (probes/s257, blue High against red Average / Good / Excellent and blue Good against red High, S249's layout; type powers, C and ALPHA fixed at S249's).
# High = 0: S249's duels were High against High. The war sim adds the side's offset to its type powers (the skill DCS will fly: Settings, else the level's).
# Fitted 2026-11-29 on 349 clean legs (191 matches; 200 bootstrap fits, 5 to 95 %): Average -0.58 (x0.56) [-0.91, -0.39], Good -0.01 (x0.99) [-0.21, +0.18],
# Excellent -0.16 (x0.85) [-0.45, +0.04]. Good split by side: red +0.14, blue -0.16, both bands round 0: one offset fits either side.
SKILL_OFFSET = {"Average": -0.58, "Good": -0.01, "High": 0.0, "Excellent": -0.16}


def kind_of(objective) -> str:
    text = objective.type.value
    if objective.aim:
        text += " " + objective.aim
    return text


def meet_share(objective) -> float:
    kind = kind_of(objective)
    if kind in MEET_SHARE:
        return MEET_SHARE[kind]
    if objective.type.value in MEET_SHARE_BY_TYPE:
        return MEET_SHARE_BY_TYPE[objective.type.value]
    return MEET_SHARE_DEFAULT


def ready_jets(state, squadron) -> int:
    """A red squadron's ready jets that may fight: `available` less the jets held for a staged carrier raid's escort (HANDOVER, `bombers.relief_hold`)."""
    from .bombers import relief_hold
    held = relief_hold(state, state.turn).get(squadron.id, 0)
    return max(0, squadron.available - held)


def red_squadrons_near(state, tx, ty) -> list:
    """Red's fighter squadrons with jets ready, at fields within REACH_NM of the target, nearest first. None in reach: all of red's, nearest first. HANDOVER: a relief escort squadron's held jets do not count (`ready_jets`)."""
    found = []
    for wing in state.enemy_air:
        base = state.assets.get(wing.base_asset_id)
        if base is None or base.destroyed:
            continue
        distance = math.hypot(base.x - tx, base.y - ty)
        for squadron in wing.sqns:
            if red_fighter(squadron) and ready_jets(state, squadron) > 0:          # S250: not a strikers-first Su-30 squadron
                found.append((distance, squadron))
    def distance_of(entry):
        return entry[0]
    found.sort(key=distance_of)                 # nearest first (a key function, as a Java Comparator)
    near = []
    for distance, squadron in found:
        if distance <= REACH_NM * NM:
            near.append(squadron)
    if near:
        return near
    every = []
    for distance, squadron in found:
        every.append(squadron)
    return every


def mean_log_power(pairs) -> float | None:
    """pairs: (count, power). The count-weighted mean of log(power)."""
    total = 0
    value = 0.0
    for count, power in pairs:
        if count > 0:
            value += count * math.log(power)
            total += count
    if total == 0:
        return None
    return value / total


def poisson(rng, mean: float) -> int:
    """A Poisson draw (Knuth's method; the means here are a few jets)."""
    if mean <= 0:
        return 0
    limit = math.exp(-mean)
    count = 0
    product = rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def fight(state, package, tx, ty, cut: float = 1.0, skills: dict | None = None) -> dict:
    """The air fight of `package` (target at tx, ty). `cut` scales the red jets that meet it (1.0 normally). `skills`: {"red": ..., "blue": ...}, the DCS
    skill names each side's AI flies (S257: their power offsets); None counts both as High.
    -> {"blue_lost": {flight id: jets}, "red_lost": [(squadron, jets)], "red_met": n, "red_down": n}. Nothing is taken off yet: `apply` does that."""
    rng = random.Random("%s:%s:%s:%s:airfight%s" % (state.campaign_id, state.day, state.turn, package.number, SEED_SALT))
    result = {"blue_lost": {}, "red_lost": [], "red_met": 0, "red_down": 0}
    expected = ENGAGE_FACTOR * meet_share(package.objective) * max(0, package.n_def) * cut
    squadrons = red_squadrons_near(state, tx, ty)
    ready = 0
    for squadron in squadrons:
        ready += ready_jets(state, squadron)
    n_red = min(ready, poisson(rng, expected))
    if n_red <= 0:
        return result
    # which squadrons the red jets come from: nearest first, as the scrambles and the patrols of the builder
    taken = []
    left = n_red
    for squadron in squadrons:
        if left <= 0:
            break
        k = min(ready_jets(state, squadron), left)
        taken.append((squadron, k))
        left -= k
    red_pairs = []
    for squadron, k in taken:
        red_pairs.append((k, a2a_power.red_power(squadron.aircraft)))
    p_red = mean_log_power(red_pairs)
    fighters = []
    others = []
    for flight in package.flights:
        if flight.count <= 0 or flight.tag:
            continue
        if flight.role in BLUE_FIGHTER_ROLES:
            fighters.append(flight)
        else:
            others.append(flight)
    blue_pairs = []
    for flight in fighters:
        blue_pairs.append((flight.count, a2a_power.blue_power(flight.aircraft)))
    p_blue = mean_log_power(blue_pairs)
    if p_blue is None:
        other_pairs = []
        for flight in others:
            other_pairs.append((flight.count, a2a_power.blue_power(flight.aircraft)))
        p_blue = mean_log_power(other_pairs)
    if p_blue is None:
        return result
    # S257: each side's AI skill
    if skills:
        p_red += SKILL_OFFSET.get(skills.get("red") or "High", 0.0)
        p_blue += SKILL_OFFSET.get(skills.get("blue") or "High", 0.0)
    n_shooters = 0.0
    for flight in fighters:
        n_shooters += flight.count
    for flight in others:
        n_shooters += OTHER_SHOOTER_WEIGHT * flight.count
    n_shooters = max(0.5, n_shooters)
    ratio = n_shooters / n_red
    q_red = 1.0 - math.exp(-math.exp(C + p_blue - p_red) * ratio ** ALPHA)
    q_blue = 1.0 - math.exp(-BLUE_FACTOR * math.exp(C + p_red - p_blue) * (1.0 / ratio) ** ALPHA)
    result["red_met"] = n_red
    for squadron, k in taken:
        down = 0
        for _ in range(k):
            if rng.random() < q_red:
                down += 1
        if down:
            result["red_lost"].append((squadron, down))
            result["red_down"] += down
    for flight in fighters + others:
        lost = 0
        for _ in range(flight.count):
            if rng.random() < q_blue:
                lost += 1
        if lost:
            result["blue_lost"][flight.id] = lost
    return result


def apply(state, package, result, lines: list, lost_by: dict) -> None:
    """Takes the fight's losses off: blue's off its squadrons (added to `lost_by`, the refit commit reads it), red's off the squadrons that fought."""
    for flight in package.flights:
        lost = result["blue_lost"].get(flight.id, 0)
        if not lost:
            continue
        squadron = state.squadrons[flight.squadron_id]
        lost = min(lost, max(0, squadron.available))
        if not lost:
            continue
        squadron.available -= lost
        lost_by[flight.id] = lost_by.get(flight.id, 0) + lost
        lines.append(f"   {flight.callsign} lost {lost} aircraft to enemy fighters")
    down = 0
    for squadron, k in result["red_lost"]:
        k = min(k, squadron.available)
        squadron.available -= k
        down += k
    if down:
        lines.append(f"   {down} enemy fighters shot down")
