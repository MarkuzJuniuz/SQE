"""Briefing text (SMEAC) and threat summary."""
from __future__ import annotations
import random
from . import narrative, credit_line
from .aircraft import AIRCRAFT
from .radio import RADIO_NAMES
from .words import chance_word
from .models import AssetKind
from .routes import dist, NM, ring_nm

_SAM_NAME = {"SA-8": "SA-8 Gecko", "AAA": "AAA", "MANPAD": "MANPADS", "SA-2": "SA-2 Guideline", "SA-3": "SA-3 Goa", "SA-6": "SA-6 Gainful",
             "SA-11": "SA-11 Gadfly", "SA-10": "SA-10 Grumble", "SA-15": "SA-15 Gauntlet", "SA-19": "SA-19 Grison",
             "SA-5": "SA-5 Gammon", "SA-9": "SA-9 Gaskin"}
from .samtier import RANGE_NM      # S90 P4: the one ring table (it was a second copy here)


def threat_sites(state, tx, ty) -> list:
    """The live SAM and radar sites near the target, nearest first: [(nm from the target, name, ring in nm or 0)]. The briefing's lines and the radio facts file read it."""
    out = []
    for a in state.assets.values():
        if a.kind not in (AssetKind.SAM, AssetKind.EWR) or a.destroyed or a.sam_out:        # SAMDOWN: a site that is out is no threat
            continue
        d = dist(a.x, a.y, tx, ty) / NM
        if d <= 60:
            nm = _SAM_NAME.get(a.variant, "Early-warning radar")
            rng = ring_nm(a.variant)          # S140b1: the ring the routes keep out of (the map draws the same)
            out.append((d, nm, rng or 0))
    out.sort()
    return out[:8]


def threat_lines(state, tx, ty) -> list:
    lines = []
    for d, nm, rng in threat_sites(state, tx, ty):
        ring_text = ""
        if rng:
            ring_text = f" (~{rng:g} nm)"
        lines.append(f"{nm}{ring_text}, {d:.0f} nm from target")
    return lines


def squadron_line(state, flight) -> str:
    """One briefing line naming the flight's squadron, callsign and ship or field; "" when the squadron or its base is unknown."""
    # DCS-FlightOps parses this line from descriptionText / descriptionBlueTask: keep its form
    # ("Squadron: <name>, callsign <word>, aboard <ship>." or "... based at <field>.").
    squadron = state.squadrons.get(getattr(flight, "squadron_id", ""))
    if squadron is None:
        return ""
    base = state.bases.get(squadron.base_id)
    if base is None:
        return ""
    # A carrier squadron moved ashore after its ship sank has a land base, so it reads "based at"
    where = "based at"
    if base.kind.value == "CARRIER":
        where = "aboard"
    return f"Squadron: {squadron.name}, callsign {flight.callsign}, {where} {base.name}."


def build_text(state, pkg, tl: dict, plan, rng: random.Random, tgt_xy, x: dict) -> dict:
    """x: date, whois, mode3, laser, bingo, joker, bullseye, divert, weather, link16(bool)."""
    pf = pkg.player_flight
    spec = AIRCRAFT[pf.aircraft]
    _psq = state.squadrons.get(getattr(pf, "squadron_id", ""))
    on_boat = (state.bases[_psq.base_id].kind.value == "CARRIER") if (_psq is not None and _psq.base_id in state.bases) else spec.home.value == "CARRIER"          # v0.41.257: a carrier squadron moved ashore (its ship sunk) lands at a field
    n, pname, ptext = narrative.phase(state)
    obj = pkg.objective
    threats = threat_lines(state, *tgt_xy)
    sit = [f"{x['date']}. {narrative.TITLE}, day {state.day}. {pname}.", "", ptext, "", *narrative.sitrep(state), "",
           f"Commander's intent: {narrative.intent_for(state, pkg)}"]
    if threats:
        sit += ["", "Threats near the target:"] + [f"  - {s}" for s in threats]
    if obj.type.value == "FLEET_DEFENSE" and pkg.extra:
        e = pkg.extra
        tb = state.bases.get(obj.target_id)
        rtype_of = {"Su_24M": "Su-24M bombers", "Su_30": "Su-30 fighter-bombers", "Su_25": "Su-25 attack aircraft", "Su_17M4": "Su-17M4 attack aircraft", "Tu_22M3": "Tu-22M3 bombers"}
        rtype = rtype_of.get(e.get("raider", "Su_24M"), "attack aircraft")
        if e.get("pool"):                                    # S46: a pooled raid names every type that flies it ("4 Su-24M bombers and 2 Su-25 attack aircraft")
            from .raids import raid_members
            by_t_ = {}
            for _a, t, n in raid_members(e):
                by_t_[t] = by_t_.get(t, 0) + n                        # (two wings of one type read as one number)
            rtype_n = " and ".join(f"{n} {rtype_of.get(t, 'attack aircraft')}" for t, n in by_t_.items())
        what = obj.description.replace("Intercept a raid on ", "").replace("Intercept an air attack on ", "") if e.get("aim") else (tb.name if tb else "our airfield")
        esc_n = ""
        if e.get("esc_pool"):                                # S46: ...and the escorts ("4 Su-27 and 2 MiG-29")
            from .raids import escort_members
            by_e_ = {}
            for _a, t, n in escort_members(e):
                by_e_[t] = by_e_.get(t, 0) + n
            esc_n = " (" + " and ".join(f"{n} {t.replace('_', '-')}" for t, n in by_e_.items()) + ")" if len(by_e_) > 1 else ""      # one type: "6 fighters" as before
        from .raids import is_kh59
        kh59_ = is_kh59(e)                                   # S48: a Kh-59M raid reads like the SEAD line (it says nothing about how accurate the missiles are)
        arm_ = ("Kh-31P anti-radiation missiles", " They will fire from about 50 nm out and turn for home; stop them before they launch.")
        if e.get("sead") and e.get("land"):                  # B2: a SEAD raid's packages are Kh-58U (65 nm) and Kh-31P (50 nm) ones, alternating; the line names the kinds it has
            from .difficulty import get as _gdb
            from .raid_spawns import ARM58_LAUNCH_NM, ARM_LAUNCH_NM, sead_packages
            from .raids import raid_members as _rm, sead_n as _sn
            _k = set(sead_packages(_rm(e), _sn(_gdb(state.level)))[1])
            arm_ = (("Kh-58U and Kh-31P anti-radiation missiles", f" They will fire from about {ARM58_LAUNCH_NM} nm (Kh-58U) and {ARM_LAUNCH_NM} nm (Kh-31P) out and turn for home; stop them before they launch.") if len(_k) > 1
                    else (("Kh-58U anti-radiation missiles", f" They will fire from about {ARM58_LAUNCH_NM} nm out and turn for home; stop them before they launch.") if "Kh_58U" in _k
                          else ("Kh-31P anti-radiation missiles", f" They will fire from about {ARM_LAUNCH_NM} nm out and turn for home; stop them before they launch.")))      # S167: a one-missile raid names its own missile
        sit += ["", (f"Intelligence reports {rtype_n if e.get('pool') else str(e['bombers']) + ' ' + rtype} with {arm_[0] if e.get('sead') else 'Kh-59M cruise missiles' if kh59_ else 'free-fall bombs'} inbound toward {what}, "
                     f"approaching from a bearing of about {e['brg']:.0f} degrees."
                     + (arm_[1] if e.get("sead") else (" The missiles are aimed at the runway." if not e.get("aim") else "") + " They will fire from about 55 nm out and turn for home; stop them before they launch." if kh59_ else "") if e.get("land") else
                     f"Intelligence reports {e['bombers']} Tu-22M3 bombers armed with anti-ship missiles inbound toward the fleet, "
                     f"approaching on a bearing of about {e['brg']:.0f} degrees from the carrier. They will launch from about 100 nm out and turn for home; stop them before they fire."
                     + ((" The SEAD packages went in the turn before: a SAM site they did not take down is still up and shooting. Hold on your station, outside the SAM rings, and engage what comes to you; "
                         "you are free to cross toward the launch point at the push time on the card." if e.get("prep_rec") else
                         " SEAD flights are working the long-range SAMs over their launch point. Hold on your station, outside the SAM rings, and engage what comes to you; "
                         "you are free to cross toward the launch point when AWACS calls SEAD complete, or at the push time on the card.") if e.get("setpiece") else ""))
                    + (f" A fighter sweep of {e['sweeps']} goes in ahead of them." if e.get("sweeps") and e.get("sead") else "")
                    + (f" They are escorted by {e['escorts']} fighters{esc_n}." if e.get("escorts") else
                       (" They have no escort." if e.get("land") else " They have no escort: the enemy cannot reach this far with fighters. It is a last throw of the dice."))]
        # S181 P3b: the AWACS dash that rides with this raid (`raids.plan_awacs_dash`) is named, so the flight knows what the fast high pair is after
        dash = e.get("awacs_dash")
        if dash:
            dash_names = {"MiG_31": "MiG-31s", "MiG_25PD": "MiG-25PDs", "Su_27": "Su-27s", "Su_30": "Su-30s"}
            dash_name = dash_names.get(dash.get("type", ""), "fighters")
            sit += ["", f"Ahead of the raid, {dash.get('n', 2)} {dash_name} are going for the AWACS: high and fast, straight at its orbit, "
                        "firing long-range missiles from about 60 nm, then turning for home. Any you can reach, shoot."]
    n_def = x.get("n_def", pkg.n_def)
    inc = (" (counting the packages flown with this one: " + ", ".join(f"#{n}" for n in x["merged_nums"]) + ")") if x.get("merged_nums") else ""
    sit += ["", (f"Expect about {n_def} hostile fighters to contest the target{inc}; command is committing enough fighters to answer them."
                 if n_def and obj.type.value != "FLEET_DEFENSE" else
                 ("" if obj.type.value == "FLEET_DEFENSE" else "No organised fighter defence is expected at the target.")),
            f"Weather: {x['weather']}." + ((" Loadouts changed for the weather: " + " ".join(x["wx_notes"])) if x.get("wx_notes") else "")]
    if obj.type.value == "COUNTER_AIR" and obj.aim == "SWEEP":
        sit += ["", "Fighter Sweep. Intelligence expects more enemy fighters over the target area than the strike packages' own TARCAP and escort can "
                    "take, so you go in about 10 minutes ahead of them to clear the air. No marshal: depart, push, station, home. Your station is "
                    "short of the target and outside live SAM cover. Shoot what comes in range; do not chase into the SAMs. Hold 15 minutes, or go "
                    "home when your missiles are gone."]
    elif obj.type.value == "STRIKE" and obj.aim == "RUNWAY":
        sit += ["", "OCA: Runway Strike. Cut the runway to close the field for some time. "
                    "Nothing launches from a closed field and nothing lands there. The target point is the middle of the strip."]
        if any(getattr(f_, "kit", "") == "PEN" for f_ in pkg.flights):          # S51
            sit += ["", "The strike flight is F-15Es with AGM-154C JSOWs: they release on the middle of the runway from stand-off range (about 30 nm out) and turn straight home. "
                        "Nobody crosses the airfield."]
    elif obj.type.value == "STRIKE" and obj.aim == "STANDOFF" and (obj.description or "").startswith("EWR Strike"):      # S60
        sit += ["", "EWR strike. An early-warning radar is struck only once no SAM covers it, and always from stand-off range: no plain bombing run goes in on it."]
        if any(getattr(f_, "kit", "") for f_ in pkg.flights):
            sit += ["", "The strike flight is " + ("F-15Es with AGM-154C JSOWs" if any(getattr(f_, "kit", "") == "PEN" for f_ in pkg.flights) else (
                        "F-16s with AGM-154A JSOWs" if any(getattr(f_, "kit", "") == "JSOW" for f_ in pkg.flights) else "SLAM-ER Hornets (AGM-84H)")) +
                        ": they release on the radar from stand-off range, outside the reach of the fighters, and turn straight home. Nobody crosses the target. "
                        "The missiles fly on without you; judge the result at the debrief."]
    elif obj.type.value == "STRIKE" and obj.aim == "STANDOFF":
        sit += ["", "Standoff Strike. Red fighters in reach make a plain bombing run a bad bet here, so the strike goes out as SLAM-ER Hornets: they launch "
                    "their AGM-84Hs from a long way out (up to about 120 nm from the target, as far as the route allows), outside the reach of the fighters "
                    "over the target, and turn straight home. Nobody crosses the target area. The TARCAP and the escort hold behind the launch point and "
                    "cover the way home. The missiles fly on without you; judge the result at the debrief."]
        if getattr(pf, "kit", "") == "SLAM":
            sit += ["", "You are the Standoff Strike flight. Your route ends at the target point and you set your own launch point: launch as far out as you "
                        "get a shot, stay clear of the fighters over the target, then turn home with the package. The AI SLAM-ER flights launch from about 120 nm out."]
    elif obj.type.value == "COUNTER_AIR" and obj.aim == "STANDOFF":       # v0.41.313
        sit += ["", "Standoff Counter-Air. The fighters at this field make a bombing run over the ramp a bad bet, so the strike goes out as JSOW-A Vipers and Hornets: "
                    "they release their AGM-154As on the jets parked on the ramp from stand-off range, outside the reach of the fighters over the field, and turn straight "
                    "home. The Fighter Sweep flight covers the approach. Judge the result at the debrief."]
    elif obj.type.value == "COUNTER_AIR" and obj.aim != "SWEEP":
        sit += ["", "Counter-Air strike on the ramp. Little air cover here, so the strikers overfly the field with CBU-103 cluster bombs on the jets parked there; "
                    "the Fighter Sweep flight clears the air ahead of them."]
    elif obj.type.value == "DEAD" and obj.aim == "STANDOFF":
        from .difficulty import get as _gd3
        from .war import WarSimulator as _WS3
        _p3 = _WS3(_gd3(state.level)).sead_p(state, pkg)
        sit += ["", "Standoff DEAD. This site is, or sits under, a long-range SAM, so it is one package: two HARM flights and a JSOW flight go in "
                    "together. The first HARM flight takes the long-range radars, the second takes the Tors that cover the site, in the same salvo, so the "
                    "Tors are busy with HARMs when the JSOWs arrive. The JSOW flight comes in on its own axis, about 30 degrees off the HARM shooters', "
                    "and releases its AGM-154As on the radars, the launchers and the Tors from stand-off range. Nobody flies into the long-range SAM's "
                    "reach: release, then back out the way you came. Out of HARMs or JSOWs, go home.",
                f"Intelligence rates the chance of suppressing the radars as {chance_word(_p3)}."]
        if getattr(pf, "kit", "") == "JSOW":
            sit += ["", "You are the Standoff DEAD flight. A radar that keeps tracking is the HARMs' kill; one that shuts down to dodge them is still "
                        "where it was last seen, and that is where your JSOWs land, with the rest on the launchers and the Tors."]
    elif obj.type.value == "DEAD" and obj.aim == "DEAD":
        sit += ["", "Close DEAD. A SEAD package goes in ahead of you to suppress this site's radars. If any search or track radar is still up when you reach the gate, "
                    "you hold outside the threat and re-check. AWACS calls hold, go, or RTB. You break off and RTB on a timeout, on low fuel, "
                    "or when every SEAD flight on the site is down or gone."]
    elif obj.type.value == "DEAD" and obj.aim == "SEAD":
        from .difficulty import get as _gd2
        from .war import WarSimulator as _WS, sead_fail as _sf
        _p = _WS(_gd2(state.level)).sead_p(state, pkg)
        from .war import DEAD_STAGE_GAP_MIN as _gap
        if getattr(pf, "kit", "") == "JSOW":
            sit += ["", "You are the JSOW slingers. You push with the HARM shooters and come in on your own axis, about 30 degrees off theirs, so the "
                        "site has two directions to watch. The HARMs go first; release your AGM-154As on the radars' last-known positions from stand-off "
                        "range. A radar that keeps tracking is the HARMs' kill; one that shuts down to dodge them is still where it was last seen, and "
                        "that is where your JSOWs land."]
        sit += ["", f"Your job is only to suppress the radars. A Close DEAD package follows about {_gap} minutes behind you and goes in only if the radars are out. "
                    f"Intelligence rates the chance of suppressing this site as {chance_word(_p)}" + (f", better than it was: this site has beaten us {_sf(state, obj.target_id)} time{'s' if _sf(state, obj.target_id) != 1 else ''} running and its crews and positions are known." if _sf(state, obj.target_id) else ".")]
    if obj.after and obj.type.value in ("STRIKE", "CAS"):
        from .war import after_sites as _as, follow_ready as _fr
        _names = " and ".join(state.assets[i].name for i in _as(obj) if i in state.assets and not state.assets[i].destroyed) or "the covering SAM sites"
        sit += ["", f"Behind the SEAD. The target itself is not a SAM site: it sits under the long-range cover of {_names}. A SEAD package goes in first and your flight follows about 10 minutes behind "
                    f"it. Before you commit, the mission checks the radars: if any is still up when you reach the gate, you hold outside the threat and re-check, and you "
                    f"break off and RTB on a timeout, on low fuel, or when the SEAD flights are down. "
                    + ("Intelligence expects the SEAD to have worked." if _fr(state, obj) else "Intelligence doubts the SEAD will work today; expect to be turned back.")]
    if x.get("intel"):
        sit += ["", "Intelligence: " + " ".join(x["intel"])]
    if x.get("qra"):
        sit += ["", "QRA (quick reaction alert): " + "; ".join(x["qra"]) + ". Each is ordered up by the mission's triggers when a raid or a threat comes inside its reach; the debrief reports when each was ordered and how long it took to get airborne."]
    mis = [f"{obj.description}.", *([x["target_line"]] if x.get("target_line") else []), f"You are {pf.callsign}-1, lead of {pf.count}x {spec.display}, tasked as {_long_label(pf, obj)}."]
    player_squadron_line = squadron_line(state, pf)
    if player_squadron_line:
        mis.append(player_squadron_line)
    mis.append(f"Your task: {pf.task}.")
    exe = ["Package (push / TOT are staggered: TARCAP first, then SEAD and escorts, then strikers):"]
    for r in x["pkg_table"]:
        f = next(ff for ff in pkg.flights if ff.callsign == r["callsign"])
        exe.append(f"  {f.callsign:<14} {f.count}x {AIRCRAFT[f.aircraft].display:<16} {r['role']:<8} push {r['push']}   TOT {r['tot']}   EGR {r.get('egr', '-')}" + ("   <- YOU" if f.is_player else ""))
    launch_line = f"  Launch    {tl['launch']}"
    if tl.get("start"):
        launch_line += f"   (you start on the {tl['start']}: {tl['start_do']})"
    exe += ["", "Your timeline (local):", launch_line, f"  Marshal   {tl['marshal']}   hold at MSHL, flights stacked 1,000 ft apart",
            f"  PUSH      {tl['push']}   +/- 30 s", f"  TOT       {tl['tot']}   +/- 1 min", f"  Egress    {tl['egress']}", f"  RTB       {tl['rtb']}", "",
            "The rest of the package is airborne and holding at MSHL. Each flight pushes on its own time; be there."]
    if pkg.joint:
        exe += ["", "Joint package. Navy flights recover aboard the carrier; Air Force flights recover at their own fields."]
    if spec.fc3:           # FC3 radios have no channels: say the frequency
        tower, jtac_at = f"ATC {plan.freq('ATC'):.3f}", None
    else:
        tower, jtac_at = f"ATC {plan.where('ATC')}", (plan.where("JTAC") or None)
    adm = [f"BINGO {x['bingo']} lb   JOKER {x['joker']} lb",
           "Recovery: " + (f"carrier Case I, TACAN 74X, ICLS 11, Link 4 336.0, {tower}" if on_boat else f"home field, tower {tower.replace('ATC ', 'on ')}"),
           f"Divert: {x['divert']}", ("The tanker and the bullseye are not waypoints in your jet: see COMMS and the card." if x.get("tkr_line") else "Tanker track is steerpoint TKR. Bullseye is the last steerpoint.")]
    if spec.fc3:
        com = ["Frequencies: " + " | ".join(f"{e.label} {e.mhz:.3f}" for e in list(plan.comm1.values()) + list(plan.comm2.values()))]
    else:
        comm1_name = "UHF"
        comm2_name = "VHF"
        if spec.service == "Navy":
            comm2_name = "VHF/UHF"
        # A10COMM2: the A-10C's radios by name (COMM1 on the UHF ARC-164, COMM2 on the ARC-210, which starts in MAN: turn it to PRST)
        if pf.aircraft in RADIO_NAMES:
            comm1_name = RADIO_NAMES[pf.aircraft][0]
            comm2_name = RADIO_NAMES[pf.aircraft][1]
        com = ["COMM1 (" + comm1_name + "): " + " | ".join(f"CH{c} {e.label} {e.mhz:.3f}" for c, e in plan.comm1.items()),
               "COMM2 (" + comm2_name + "): " + " | ".join(f"CH{c} {e.label} {e.mhz:.3f}" for c, e in plan.comm2.items())]
    com += [f"IFF Mode 3: {x['mode3']}    Laser code: {x['laser']}", f"Bullseye: {x['bullseye']}"]
    if x.get("tkr_line"):
        com.append(x["tkr_line"])
    if x.get("tune_mhz"):
        com.append(f"AWACS: its calls reach you only while a radio is tuned to {x['tune_mhz']:.3f} MHz.")
    if x.get("awacs_line"):
        com.append(x["awacs_line"])                     # AWACSREACH step 6a
    if x.get("link4_line"):
        com.append(x["link4_line"])                     # S258
    if x.get("ecm_player") == "f10":
        com.append("ECM: your jet's jammer cannot be read by the mission. Press F10 > Other > SQE ECM Switch each time you flip it; SQE trusts that call (it starts off). If SQE and your jet disagree, switch the jet's ECM off and press SQE ECM OFF. Shutting the engines down clears it and the menu item returns when you start up again.")
    elif x.get("ecm_player") == "live":
        com.append("ECM: your jammer is read from your cockpit when the ECM script is installed (Settings > DCS integration); without it SQE counts it on over the attack leg.")
    if x.get("link16"):
        com.append("Link 16: your wing are members, the other Link 16 flights of your package are donors (the AWACS is not on the net). Station numbers (STN) are on your kneeboard.")
    if pkg.jtac:
        if jtac_at is None:
            jtac_at = f"{plan.freq('JTAC'):.3f}" if any(e.label == "JTAC" for e in plan.comm1.values()) else "its briefed frequency"
        com.append(f"JTAC (Axeman) is with our troops in contact, on {jtac_at}. Laser code {pkg.jtac_laser_code}.")
        exe.append("")
        exe.append("The battle (S80): about 10 minutes after your time over target the enemy column is counted. If it is still above 40 percent of its vehicles, "
                   "it overruns our company (30 to 80 percent of it is lost) and the sector loses ground. Below that, the attack is broken. Keep enemy fighters off the "
                   "CAS flight and the JTAC alive: it is a real vehicle, and without it you lose your controller.")
    text = {"situation": "\n".join(sit), "mission": "\n".join(mis), "execution": "\n".join(exe),
            "admin": "\n".join(adm), "comms": "\n".join(com), "threats": threats}
    text["full"] = (f"1. SITUATION\n{text['situation']}\n\n2. MISSION\n{text['mission']}\n\n3. EXECUTION\n{text['execution']}"
                    f"\n\n4. ADMINISTRATION AND LOGISTICS\n{text['admin']}\n\n5. COMMAND AND SIGNAL\n{text['comms']}\n\n{credit_line()}")
    text["blue_task"] = f"{text['mission']}\n\nPUSH {tl['push']}   TOT {tl['tot']}"
    return text


def _long_label(f, obj) -> str:
    """The flight's job in words, for 'tasked as ...'."""
    from .models import task_label
    return {"SO DEAD": "Standoff DEAD", "SO STRIKE": "Standoff Strike", "SO RWY STRIKE": "OCA: Standoff Runway Strike", "DEAD": "Close DEAD"}.get(task_label(f, obj), task_label(f, obj))
