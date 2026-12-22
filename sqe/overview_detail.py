"""The Overview's Situation panel and detail tabs (Campaign Revamp, Stage C2, v0.41.149). Data only: the GUI draws it, the smoke test reads it.
Like posture.py it only READS the state."""
from __future__ import annotations
import re
from . import battery_parts
from . import ground, posture, tempo, narrative, sams, story
from .models import AssetKind

EVENT_RE = re.compile(r"HAS FALLEN|has been retaken|back in our hands|counter-force|VICTORY|DEFEAT|The last objective|takeover", re.I)


def situation(state) -> dict:
    """The Situation panel: the Background (full text), the Intent, and the Now line pinned under them. They come from the level's story (`story.py`);
    a level with no story shows one plain line and no Intent."""
    st_ = story.get(state)
    if st_.get("background"):
        paras, intent = list(st_["background"]), st_.get("intent", "")
    else:
        paras, intent = ["The war goes on; the packages go out every day."], ""
    label, now = posture.posture(state)
    return {"background": paras, "intent": intent, "label": label, "now": now}


# Sort key: an asset's name.
def _asset_name(asset):
    return asset.name


def _bn(x: float) -> str:
    n = round(x / posture.POINTS_PER_BATTALION)
    return str(n) if n >= 1 else ("<1" if x >= ground.MIN_FORCE else "0")


def ground_rows(state) -> list:
    """One row per sector, from red's end: (name, enemy battalions, Coalition battalions, tag)."""
    if not posture._active(state):
        return []
    g, out = state.ground, []
    for i in range(ground.n_zones(g)):
        r, b = ground.red_strength(state, i), ground.blue_strength(state, i)
        tag = "contested" if (r >= ground.MIN_FORCE and b >= ground.MIN_FORCE) else ("enemy holds" if r >= ground.MIN_FORCE else "Coalition holds" if b >= ground.MIN_FORCE else "empty")
        out.append((g["names"][i], _bn(r), _bn(b), tag))
    return out


def ground_notes(state) -> list:
    """The takeover clock, each base's state, and the front's history (the war log lines that moved the front, newest first, up to 12)."""
    if not posture._active(state):
        return []
    g, out = state.ground, []
    clock = int(g.get("clock", 0))
    if g["taken"] and clock > state.day:
        out.append(f"Takeover clock: our next attack in about {clock - state.day} day{'s' if clock - state.day != 1 else ''} (day {clock})")
    elif g["taken"]:
        out.append("Takeover clock: finished, the next attack is allowed")
    for nm, st_ in posture.bases_status(state):
        out.append(f"{nm}: " + {"ours": "taken", "next": "next objective", "enemy": "held by the enemy"}[st_])
    for rb in g["rbases"]:
        d = g.get("taken_day", {}).get(rb["id"])
        if d is not None:
            out.append(f"{rb['name']} taken on day {d}")
    for bid in g.get("fallen", []):
        if bid in state.bases:
            out.append(f"{state.bases[bid].name}: LOST")
    from . import fleet as _fleet
    if _fleet.status_line(state):
        out.append(_fleet.status_line(state))
    return out


def history(state, limit: int = 12) -> list:
    """The war log lines that moved the front, newest first."""
    from .state import log_text
    ev = []
    for entry in state.log:
        line = log_text(entry)                          # WARLOGLOOK: without its tag
        if EVENT_RE.search(line):
            ev.append(line)
    return list(reversed(ev))[:limit]


def supply_rows(state) -> list:
    """(side, site, health %, status) for every fuel farm and depot either side holds. Status: intact, down, struck last (no repair tonight), repairing with the days
    to full at the holder's rate. A site that changed hands says so."""
    if not posture._active(state):
        return []
    g, out = state.ground, []
    prev = g.get("sup_h", {})
    for side, label, pool in (("blue", "Coalition", getattr(state, "blue_assets", {})), ("red", story.enemy(state), state.assets)):
        rate = ground.supply(state, side) / ground.SUPPLY_REPAIR_DAYS
        for a in sorted(pool.values(), key=_asset_name):
            if not ground.is_supply(a):
                continue
            h = a.health
            days = max(1, round((1.0 - h) / rate)) if rate > 0 else 99
            if a.id in (g.get("road_fell") or []):
                st_ = "lost, the front cut its road"
            elif h < prev.get(a.id, h) - 1e-6:
                st_ = "struck since last night, no repair tonight"
            elif h <= 0.05:
                st_ = f"destroyed, about {days} day{'s' if days != 1 else ''} to rebuild"
            elif h < 1.0 - 1e-6:
                st_ = f"repairing, about {days} day{'s' if days != 1 else ''} to full"
            else:
                st_ = "intact"
            mine = (a.id.startswith("b") and side == "blue") or (not a.id.startswith("b") and side == "red")
            out.append((label, a.name + ("" if mine else " (captured)"), round(100 * h), st_))
    return out


def air_defence_rows(state) -> list:
    """(side, site, kind, health %, status) for every SAM site and radar; the Coalition's sites are listed by field."""
    out = []
    for a in sorted(state.assets.values(), key=_asset_name):
        if a.kind in (AssetKind.SAM, AssetKind.EWR):
            st_ = "operational"
            if a.destroyed:
                st_ = "destroyed"
            elif a.sam_out:
                st_ = "out of action, under repair"        # SAMDOWN
            elif getattr(a, "suppressed", False):
                st_ = "radars blinded today"
            out.append((story.enemy(state), a.name, a.variant or a.kind.value, round(100 * a.health), st_))
    for a in sorted((getattr(state, "blue_sams", None) or {}).values(), key=_asset_name):
        status = "operational"
        if a.destroyed:
            status = "destroyed"
        elif not battery_parts.can_fire(a):                # S216
            status = "cannot fire (parts lost)"
            if not battery_parts.standing(a).get("Patriot str" if a.id.endswith("_pat") else "Hawk tr"):
                status = "no radar"
        out.append(("Coalition", a.name, a.variant or "SAM", round(100 * a.health), status))
    return out


def asks_rows(state) -> list:
    """SAM batteries in transit: (side, text)."""
    rec = getattr(state, "sams", None) or {}
    out = []
    for o in rec.get("blue_asks", []):
        b = state.bases.get(o.get("to"))
        kind = sams.BLUE_SITES.get(o.get("key"), ("", "battery"))[0]
        out.append(("Coalition", f"{kind} battery from {o.get('from_name', '?')} to {b.name if b else o.get('to')}, due day {o['due']} ({_when(state, o)})"))
    for o in rec.get("red_asks", []):
        to, fr = state.assets.get(o.get("to")), state.assets.get(o.get("from"))
        out.append((story.enemy(state), f"battery from {fr.name if fr else o.get('from')} to {to.name if to else o.get('to')}, due day {o['due']} ({_when(state, o)})"))
    return out


def _when(state, o) -> str:
    d = int(o["due"]) - state.day
    return "arrives today" if d <= 0 else f"in {d} day{'s' if d != 1 else ''}"


def tempo_lines(state) -> list:
    """The air tempo of each job kind (Tactical Edge) as a word: how much your flown sorties help the background jobs of that kind."""
    out = []
    for k in tempo.KINDS:
        v = tempo.get(state, k) * 100
        out.append(f"{tempo.LABEL[k][:1].upper() + tempo.LABEL[k][1:]}: {v:+.0f}%" + ("  (at the cap)" if abs(v) >= tempo.TEMPO_CAP * 100 - 0.5 else ""))
    return out


TYPE_WORDS = (("CAS", "CAS"), ("STRIKE", "strike"), ("DEAD", "SEAD / DEAD"), ("COUNTER_AIR", "counter-air"), ("BARCAP", "patrol"), ("FLEET_DEFENSE", "fleet defense"), ("RAID_DEFENSE", "raid defense"))


def tasking(sess) -> tuple:
    """This turn's tasking for the Overview: (headline, detail). The packages on the order by kind, how many your squadron can fly, or why it has none."""
    st = sess.state
    pk = sess.packages()
    if st.status != "ACTIVE":
        return "War over", "There is nothing left to fly."
    n_you = sum(1 for p in pk if sess.flyable(p))
    kinds = {}
    for p in pk:
        kinds[p.kind] = kinds.get(p.kind, 0) + 1
    parts = [f"{kinds[k]} {w}" for k, w in TYPE_WORDS if kinds.get(k)]
    head = f"{len(pk)} package{'s' if len(pk) != 1 else ''}"
    if not pk:
        return "No jobs this turn", " ".join(sess.idle_reasons()) or "Nothing is open on this turn's tasking order."
    if n_you:
        return head, ", ".join(parts) + f". You can fly {n_you}."
    return head, ", ".join(parts) + ". Stand-down turn for you: " + " ".join(sess.idle_reasons())


def tasking_hero(sess) -> tuple:
    """OVERVIEW-CLEAN: the same tasking for the Overview's large card: (headline, detail). The headline carries both counts ("9 packages \u00b7 you can fly 4");
    the detail is the packages by kind, plus why you have none on a stand-down turn."""
    st = sess.state
    if st.status != "ACTIVE":
        return "War over", "There is nothing left to fly."
    packages = sess.packages()
    if not packages:
        return "No jobs this turn", " ".join(sess.idle_reasons()) or "Nothing is open on this turn's tasking order."
    flyable_count = 0
    kind_counts = {}
    for package in packages:
        if sess.flyable(package):
            flyable_count += 1
        kind_counts[package.kind] = kind_counts.get(package.kind, 0) + 1
    kind_parts = []
    for kind, word in TYPE_WORDS:
        if kind_counts.get(kind):
            kind_parts.append(f"{kind_counts[kind]} {word}")
    plural = "s"
    if len(packages) == 1:
        plural = ""
    headline = f"{len(packages)} package{plural} \u00b7 "
    detail = ", ".join(kind_parts)
    if flyable_count:
        headline += f"you can fly {flyable_count}"
    else:
        headline += "stand-down for you"
        detail += ". " + " ".join(sess.idle_reasons())
    return headline, detail
