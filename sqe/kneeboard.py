"""Kneeboard pages (PNG 768x1024), laid out like a printed form: shaded section bands, ruled rows, and exactly three type sizes.
Page 1: comms ladder + waypoints (numbered the way YOUR jet's cockpit numbers them), the tolerances, the time zone and the minimum safe altitude (with the ground-height grid).
Page 1 (plain F-14A / B, S175): a route point the jet cannot hold has its position on a line under its row; Page 1b only when those lines do not fit.
Page 2: a north-up map with the route, the bullseye's bearings and ranges, enemy SAM rings and a scale (kneeboard_map.py).
Page 3: fuel, codes, weather, target lat/long, bullseye, package who's-who (with Link 16 STNs).
Page 4: the other packages in the mission (own push / TOT), threats near the target, intelligence.
Every clock time is hh:mm:ss. Text wraps only at logical breaks (after a comma or a sentence), never inside an item."""
from __future__ import annotations
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from dcs import mapping

W, H = 768, 1024
BG, INK, DIM, RULE, BAND, ROWRULE = (245, 242, 232), (20, 20, 20), (95, 95, 95), (170, 165, 150), (226, 222, 208), (214, 209, 194)
TITLE, LABEL, VALUE = 24, 11, 16              # the only three sizes on the card
_F = ["DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf",
      "C:/Windows/Fonts/cour.ttf", "/System/Library/Fonts/Menlo.ttc"]
_FB = ["DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
       "C:/Windows/Fonts/consolab.ttf", "C:/Windows/Fonts/courbd.ttf"]


# Fonts already loaded, by (size, bold). The card asks for the same three sizes hundreds of times per mission, and loading a font by name can
# search the whole system font folder: that was more than a quarter of a mission build.
_FONTS: dict = {}


def _font(size, bold=False):
    key = (size, bold)
    if key not in _FONTS:
        _FONTS[key] = _load_font(size, bold)
    return _FONTS[key]


def _load_font(size, bold):
    """The first of the monospace fonts above that this computer has."""
    names = _F
    if bold:
        names = _FB + _F
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _ddm(v, pos, neg, w):
    h = pos if v >= 0 else neg
    v = abs(v); d = int(v)
    return f"{h}{d:0{w}d}\u00b0{(v - d) * 60:06.3f}'"


def latlon(x, y, terrain):
    ll = mapping.Point(x, y, terrain).latlng()
    return f"{_ddm(ll.lat, 'N', 'S', 2)} {_ddm(ll.lng, 'E', 'W', 3)}"


def _tol(t) -> str:
    """'+/-30s' and '+/-1m' read as '+/-30 s' and '+/-1 min', matching the notes at the bottom of page 1."""
    return re.sub(r"\+/-1m\b", "+/-1 min", re.sub(r"\+/-(\d+)s\b", r"+/-\1 s", str(t)))


def hms(t) -> str:
    """Every clock time on the card as hh:mm:ss (a stray hh:mm gets :00)."""
    return re.sub(r"(?<![\d:])(\d\d:\d\d)(?![\d:])", r"\1:00", str(t))


PLAN_CHARS = 22          # FOURSHIP: the room under the buildings band's PLAN heading (column 58 of the card's 80)


def _plan_lines(plan, width) -> list:
    """FOURSHIP: a building's PLAN text ("Two 1 each + you 1 + Ford 4 1 each") cut at its " + " into lines of at most `width` characters; each line after
    the first starts with "+ ". A part too long for one line is cut between words. Never empty: [""] for no text."""
    parts = []
    for part in str(plan or "").split(" + "):
        # a part longer than the room: cut between words (a long callsign)
        while len(part) > width and " " in part[:width]:
            cut = part[:width].rindex(" ")
            parts.append(part[:cut])
            part = part[cut + 1:]
        parts.append(part)
    lines = []
    current = ""
    for part in parts:
        if not current:
            current = part
            continue
        if len(current) + 3 + len(part) <= width:
            current = current + " + " + part
            continue
        lines.append(current)
        current = "+ " + part
    lines.append(current)
    return lines


class _Form:
    def __init__(self, title):
        self.img = Image.new("RGB", (W, H), BG); self.d = ImageDraw.Draw(self.img); self.y = 14
        self.cw = _font(VALUE).getlength("M")               # exact monospace advance
        self.d.text((20, self.y), title, font=_font(TITLE, True), fill=INK); self.y += TITLE + 10

    def band(self, label, cols=None):
        self.d.rectangle([14, self.y, W - 14, self.y + LABEL + 8], fill=BAND)
        for xc, t in (cols or [(0, label.upper())]):
            self.d.text((20 + int(xc * self.cw), self.y + 3), t, font=_font(LABEL, True), fill=DIM)
        self.y += LABEL + 14

    def row(self, cells, bold=False, color=INK, gap=6):
        """cells: [(x in characters, text)]. A thin rule closes the row, like a printed form."""
        for xc, t in cells:
            self.d.text((20 + int(xc * self.cw), self.y), str(t), font=_font(VALUE, bold), fill=color)
        self.y += VALUE + gap
        self.d.line([(16, self.y - 2), (W - 16, self.y - 2)], fill=ROWRULE, width=1)

    def line(self, t, bold=False, color=INK, indent=0, gap=6, hang=None):
        """Wrap at logical breaks only: after ', ' or a sentence end. A number is never parted from its unit ('+/-30 s', '2xF-16C').
        An item too long for one line falls back to word wrap."""
        width = int((W - 40) // self.cw) - indent
        hang = indent if hang is None else hang
        items = [x for x in re.split(r"(?<=[,.;:])\s+(?=\S)", str(t)) if x]
        cur, first = "", True

        def flush():
            nonlocal cur, first
            if cur:
                self.row([(indent if first else hang, cur)], bold, color, gap); first = False; cur = ""
        for it in items:
            room = width - (0 if first else (hang - indent))
            if len(it) > room:
                flush()
                c2 = ""
                for w in it.split():
                    if len(c2) + len(w) + 1 > room:
                        self.row([(indent if first else hang, c2)], bold, color, gap); first = False; c2 = w
                    else:
                        c2 = (c2 + " " + w).strip()
                cur = c2
                continue
            if cur and len(cur) + 1 + len(it) > room:
                flush()
            cur = (cur + " " + it).strip()
        flush()

    def save(self, p):
        self.img.save(p); return p


def _tgt_note(r, has_target):
    """Remark under the TGT row: where the coordinates are, then the jet's own note."""
    parts = []
    if r.get("bld"):
        parts.append(r["bld"])                  # TGTKIND: "Building A: Chemical tank." first
    if has_target:
        # The page by name: its number depends on the jet (the plain F-14B may have an extra page before it).
        parts.append("TGT LAT/LONG - SEE FUEL / CODES PAGE.")
    for x in (r.get("win", ""), r.get("note", "")):
        if x:
            parts.append(x if x.endswith(".") else x + ".")
    return " ".join(parts)


# v0.41.177 (XO 2026-10-28, from DCS's airfield panels): the land fields' approach aids. The ILS belongs to the runway named (the other end has none).
NAV = {"Batumi": "BATUMI  ILS 110.30 RWY13  TACAN 16X BTM",
       "Kobuleti": "KOBULETI  ILS 111.50 RWY07  TACAN 67X KBL  NDB 870/490",
       "Kutaisi": "KUTAISI  ILS 109.75 RWY07  TACAN 44X KTS  VOR 113.60",
       "Senaki-Kolkhi": "SENAKI  ILS 108.90 RWY09  TACAN 31X TSK  NDB 335/688",
       # v0.41.252 (XO 2026-11-03, from the Mission Editor airfield panels): the five fields we can take. Only Sochi has an ILS; none has a TACAN.
       "Sukhumi-Babushara": "SUKHUMI  NDB 489/995 RWY30  no ILS, no TACAN",
       "Gudauta": "GUDAUTA  no ILS, TACAN or NDB",
       "Sochi-Adler": "SOCHI  ILS 111.10 RWY06  no TACAN",
       "Gelendzhik": "GELENDZHIK  VOR 114.30  no ILS, no TACAN",
       "Krymsk": "KRYMSK  NDB 408/803  no ILS, no TACAN",
       # Phase 9a (XO data, 2026-11-10: Mission Editor airfield panels as screenshots for all three; only the ILS courses come from XO's text): the three eastern divert fields.
       # These entries also carry the tower frequency. The Tbilisi panel shows a TACAN, a VOR and NDBs (the first text said "no TACAN"); the panels win.
       "Vaziani": "VAZIANI  TWR 140.00  ILS 108.75 RWY13 crs 129, RWY31 crs 309  TACAN 22X VAS",
       "Tbilisi-Lochini": "TBILISI  TWR 138.00  ILS RWY13 110.30 crs 126, RWY31 108.90 crs 306  TACAN 25X GTB  VOR 113.70  NDB RWY13 342/923, RWY31 211/435",
       "Soganlug": "SOGANLUG  TWR 139.00  no ILS, no TACAN"}


def nav_line(airport):
    """The kneeboard's approach-aid line of an airport: the active pack's `nav` table (S90 J5) when it has one, else NAV (the Caucasus)."""
    from . import theatres
    nav = theatres.active().get("nav")
    return (NAV if nav is None else nav).get(airport or "", "")


def render_pages(outdir, ctx: dict) -> list:
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    head = f"{ctx['date']}  {ctx['callsign']}  {ctx['role']}"
    pages = []

    # ------------------------------------------------ page 1: comms + the times YOU must hit
    # S175: the plain F-14B's by-hand route points get their position on a line under their row ("-" in the WP column) when the page has
    # room; if those lines would run off the bottom, page 1 is drawn again without them and they go on page 1b instead.
    def draw_page_one(positions_inline):
        f = _Form(head)
        f.line(ctx["objective"][:60], color=DIM, gap=8)
        if ctx.get("fc3"):                      # FC3 radios have no channels: just the frequencies
            f.band("FREQUENCIES")
            for e in list(ctx["comm1"].values()) + list(ctx["comm2"].values()):
                f.row([(0, e.label), (12, f"{e.mhz:7.3f}"), (21, (e.callsign + " " + e.note).strip()[:40])], True)
        else:
            # A10COMM2: a jet whose radios have their own names (the A-10C: UHF ARC-164, ARC-210) shows them in the band titles
            comm1_name = "UHF"
            comm2_name = "VHF"
            if ctx.get("radio_names"):
                comm1_name = ctx["radio_names"][0]
                comm2_name = ctx["radio_names"][1]
            f.band("COMM 1 (" + comm1_name + ")")
            for ch, e in ctx["comm1"].items():
                comm1_text = e.callsign or e.note
                # S262: a tanker row also shows its TACAN (the note, "TACAN 88X Basket"), so the TKR point's TACAN can be found here too
                if e.callsign and e.note.startswith("TACAN"):
                    comm1_text = e.callsign + "  " + e.note
                f.row([(0, f"CH{ch}"), (4, e.label), (14, f"{e.mhz:7.3f}"), (23, comm1_text.replace("carrier control", "CVN").strip()[:36])], True)
            f.band("COMM 2 (" + comm2_name + ")")
            for ch, e in ctx["comm2"].items():
                f.row([(0, f"CH{ch}"), (4, "TOWER" if e.label == "ATC" else e.label), (14, f"{e.mhz:7.3f}"), (23, ((e.callsign or e.note).replace("carrier control", "CVN")).strip()[:36])], True)
        f.band("", [(0, "WP"), (3, "NAME"), (12, "TIME"), (22, "ALT"), (29, "KTS"), (34, "HDG/NM")])
        for r in ctx["waypoints"]:
            # TGTLETTERS: "TGT A" is the target row; "TGT B", "TGT C"... are the other lettered buildings, at the same TOT
            hot = r["name"] in ("MSHL", "PUSH", "TGT", "SEAD", "CAP1") or r["name"].startswith("TGT ")
            f.row([(0, r["wp"]), (3, r["name"]), (12, hms(r["time"])), (22, r["alt"]), (29, r["kts"]), (34, r["leg"])], hot, gap=4)
            if r["name"] in ("TGT", "TGT A"):
                note = _tgt_note(r, bool(ctx.get("target_data")))
            else:
                note = " ".join(x for x in (r["win"], r["note"]) if x) if (hot or r["name"] in ("TKR", "RTB", "DIVERT", "TAKEOFF", "BULLS")) else ""
            if note:
                f.line(_tol(hms(note)), False, INK if hot else DIM, indent=3, gap=6)
            if positions_inline and r.get("pos"):
                f.line(r["pos"], False, INK, indent=3, gap=6)
        f.band("NOTES")
        # KBNOTES (XO 2026-12-06): only the notes a pilot uses in the cockpit, for every jet: the timing tolerance, local time, the tanker, the MSA.
        # The waypoint numbering, the SAM-detour line and the F-14 RIO menu lines are no longer printed (the builder still passes them in `ctx`).
        notes = ["PUSH +/-30 s, TOT +/-1 min.", ctx.get("zulu_note", "Times are local.")]
        if ctx.get("tkr_line"):
            notes.append(ctx["tkr_line"])                   # S103d: no jet has a tanker waypoint
        if ctx.get("msa"):
            notes.append(f"MSA {int(ctx['msa']):,} ft along the route.")
        for note in notes:
            f.line(note, color=DIM, gap=4)
        if ctx.get("nav"):                      # v0.41.182 (XO 2026-10-28): the recovery block closes the page; at the top it read as part of the task line
            f.band("RECOVERY: ILS / TACAN / ICLS")
            for ln in ctx["nav"]:
                f.line(ln, True, gap=2)
        return f

    f = draw_page_one(True)
    hand_on_page_one = True
    if ctx.get("hand_table") and f.y > H - 10:
        f = draw_page_one(False)
        hand_on_page_one = False
    pages.append(f.save(outdir / "1_comms_times.png"))

    # ------------------------------------------------ page 1b (plain F-14A / B only, when page 1 has no room): every route point the jet cannot hold
    if ctx.get("hand_table") and not hand_on_page_one:
        f = _Form(head)
        f.band("", [(0, "#"), (3, "ROUTE POINTS (ENTER BY HAND)"), (27, "LAT / LONG"), (53, "ALT")])
        for r in ctx["hand_table"]:
            label = r["name"]
            if r["leg"]:
                label = r["name"] + " " + r["leg"]
            f.row([(0, r["n"]), (3, label[:23]), (27, r["pos"]), (53, r["alt"])], gap=3)
        pages.append(f.save(outdir / "1b_route_points.png"))

    # ------------------------------------------------ page 2: the map, right behind the times (XO 2026-12-18)
    if ctx.get("map"):
        from . import kneeboard_map              # here, not at the top: that file uses this one's fonts and colours
        f = _Form(head)
        kneeboard_map.draw_map(f, ctx["map"])
        pages.append(f.save(outdir / "2_map.png"))

    # ------------------------------------------------ page 3: fuel, codes, weather, target, package
    f = _Form(head)
    f.band("FUEL")
    f.row([(0, f"BINGO {ctx['bingo']}"), (17, f"JOKER {ctx['joker']}")], True)
    f.band("CODES")
    f.row([(0, f"IFF M3 {ctx['mode3']}"), (17, f"LASER {ctx['laser']}")], True)
    f.band("WEATHER")
    f.row([(0, ctx.get("weather_short") or ctx["weather"])], True)
    if ctx.get("target_data"):
        f.band("TARGET LAT/LONG")
        coord = ctx["target_data"].split("  ", 1)[1].split("   (")[0].strip()
        f.row([(0, coord)], True, gap=2)
        f.line(ctx["objective"], color=DIM)
    if ctx.get("cbu_aim"):
        # VEHCLUMP (XO 2026-12-06): where your cluster bombs cover the most soft vehicles; the F10 map has a CBU AIM mark there
        f.band("CBU AIM (F10)")
        f.row([(0, ctx["cbu_aim"]["pos"])], True, gap=2)
        f.line(ctx["cbu_aim"]["text"], color=DIM)
    if ctx.get("buildings"):
        # the strike target's buildings, lettered as the F10 map marks: pick one with the pod, then send a wingman with Engage > My Target
        # BOMBSPER (XO 2026-12-06): with SQE's bomb plan the band also says how many direct hits each building needs and who drops them
        if ctx.get("bomb_line"):
            f.band("", [(0, "BLDG (F10)"), (8, "LAT/LONG"), (33, "FROM TGT"), (45, "NEEDS"), (58, "PLAN")])
            for building in ctx["buildings"]:
                plan_lines = _plan_lines(building.get("plan", ""), PLAN_CHARS)
                f.row([(0, building["name"].replace("Building ", "Bldg ")), (8, building["pos"]), (33, building["from_tgt"]), (45, building.get("bombs", "")),
                       (58, plan_lines[0])], gap=3)
                # FOURSHIP: a plan with a second element goes on more rows under PLAN ("+ Ford 4 1 each")
                for more in plan_lines[1:]:
                    f.row([(58, more)], gap=3)
            f.line(ctx["bomb_line"], color=DIM)
            needs_note = "NEEDS = direct hits."
            if ctx.get("bomb_dumb"):
                needs_note = "NEEDS = direct hits; dumb bombs scatter (tested: 15 to 136 m), so plan on misses."
            f.line(needs_note + " Wingmen bomb their plan on Complete mission and rejoin, called just before the IP.", color=DIM)
        else:
            f.band("", [(0, "BUILDINGS (F10 MARKS)"), (24, "LAT/LONG"), (51, "FROM TGT")])
            for building in ctx["buildings"]:
                f.row([(0, building["name"]), (24, building["pos"]), (51, building["from_tgt"])], gap=3)
            # STANDOFFWING: on a SLAM-ER strike with wingmen the note says which buildings their missiles go to
            f.line(ctx.get("slam_note") or "Designate a building, then Wingman > Engage > My Target.", color=DIM)
    f.band("BULLSEYE")
    f.row([(0, ctx["bullseye"])])
    l16 = not ctx.get("link16_off")                  # S103a: a campaign with Link 16 off has no STN column
    # KNEEPKG: the heading is only "PACKAGE" (the old "PACKAGE (STN = LINK 16 / SADL)" ran into TYPE); what STN means goes in a note under the rows
    headings = [(0, "PACKAGE"), (19, "TYPE"), (26, "TASK"), (34, "M3")]
    if l16:
        headings.append((39, "STN"))
    f.band("", headings)
    for r in ctx["whois"]:
        cells = [(0, r["cs"].replace("..", "-")[:18]), (19, r["ac"]), (26, r["role"][:7]), (34, r["m3"])]
        if l16:
            cells.append((39, r["stn"][:5]))
        f.row(cells, r["you"], gap=4)
    if l16:
        f.line("STN = Link 16 / SADL number.", color=DIM)
    pages.append(f.save(outdir / "3_fuel_codes_package.png"))

    # ------------------------------------------------ page 4: other packages, threats, intelligence
    f = _Form(head)
    if ctx.get("others"):
        f.band("OTHER PACKAGES - OWN PUSH / TOT")
        for o in ctx["others"][:3]:
            f.line(o["line"], True, gap=2)
            f.row([(1, f"PUSH {hms(o['push'])}"), (17, f"TOT {hms(o['tot'])}"), (31, f"DONE {hms(o['rtb'])}")], gap=6)
            if o.get("status"):
                f.line(o["status"], False, DIM, indent=1, gap=4)
            f.line(o["flights"], False, DIM, indent=1, gap=8, hang=3)
    f.band("THREATS NEAR TARGET")
    for t in (ctx["threats"][:8] or ["No known SAM or radar sites within 60 nm."]):
        f.line("- " + t, gap=7)
    f.band("INTELLIGENCE")
    f.line(f"About {ctx['n_def']} enemy fighters (CAP and alert aircraft) in the area." if ctx["n_def"]
           else "No organised fighter defence expected.", gap=7)
    if ctx.get("awacs_line"):
        f.line(ctx["awacs_line"], gap=7)                # AWACSREACH step 6a: where the AWACS picture ends short of the target
    if ctx.get("link4_line"):
        f.line(ctx["link4_line"], gap=7)                # S258: where the F-14B finds the AWACS data link frequency
    for l in ctx.get("intel", []):
        f.line(l, color=DIM, gap=7)
    pages.append(f.save(outdir / "4_other_threats_intel.png"))

    return pages
