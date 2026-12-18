"""Kneeboard page 2: a north-up map of the sortie with the route, the bullseye's bearing lines and range rings, the enemy SAM rings, place names and a scale.

It is there to learn bullseye calls on, so it never says where a called contact is.
Bearings run from the map's own north: DCS's radio calls do too (measured 2026-12-18 on the Caucasus: 10 "on station at bullseye" calls of tankers and AWACS
at their orbit point, all within 1 degree of the map bearing), and so do SQE's shot calls (hook_lua.py).
Coordinates are DCS's: x north, y east, metres."""
from __future__ import annotations
import math
from PIL import Image, ImageDraw
from . import kneeboard, theatres
from .models import AssetKind, BaseKind
from .routes import NM, ring_nm

SMALLEST_RING_NM = 8           # the same limit as the map in SQE's window: the SA-15 (8 nm) has a ring; guns, shoulder-fired missiles and smaller sites have none
SAME_PLACE_NM = 15             # a town this close to an airfield of the same name is not named a second time
SMALLEST_SPAN_NM = 40          # a short route is not blown up further than this
MARGIN_PART = 0.09             # room left round the route, as a part of the map's width and height
SPOKE_STEP = 30                # degrees between two bearing lines
MOST_RINGS = 5                 # about this many range rings between the bullseye and the far end of the route
RING_STEPS_NM = [5, 10, 20, 25, 50, 100]
SCALE_STEPS_NM = [5, 10, 20, 25, 50, 100]
FINE = 2                       # lines are drawn this much larger and scaled down, so they come out smooth
MERGE_PIXELS = 12              # route points closer than this on the page share one dot and one label

SEA, LAND, COAST, BORDER = (205, 221, 230), (240, 236, 222), (120, 135, 140), (165, 155, 140)
ROUTE, BULL, SAM = (20, 20, 20), (25, 75, 165), (185, 30, 30)
FIELD, TOWN = (70, 85, 70), (105, 105, 100)


def _airfields(state) -> list:
    """Every airfield of both sides once: [(name, x, y)]. A ship is left out: it moves. A captured field is a base of ours and still one of the enemy's
    assets: the base stands for it."""
    fields = []
    listed_airports = set()
    for base in state.bases.values():
        if base.kind == BaseKind.AIRFIELD:
            fields.append((base.name.removesuffix(" AB"), base.x, base.y))
            listed_airports.add(base.airport)
    for asset in state.assets.values():
        if asset.kind == AssetKind.AIRFIELD and (asset.airport is None or asset.airport not in listed_airports):
            fields.append((asset.name, asset.x, asset.y))
    return fields


def _towns(airfields) -> list:
    """The theatre's bigger towns, most important first: [(name, x, y)], without those whose airfield already carries the name."""
    towns = []
    for name, x, y in theatres.places():
        named_already = False
        for field_name, field_x, field_y in airfields:
            if name.lower() in field_name.lower() and math.hypot(x - field_x, y - field_y) < SAME_PLACE_NM * NM:
                named_already = True
        if not named_already:
            towns.append((name, x, y))
    return towns


def map_facts(state, rows, n_route, labels, card_rows, bullseye, in_mission, blind) -> dict:
    """What the page draws. `rows`: the builder's waypoint rows (name, x, y, ...), the first `n_route` are the route; `labels`: row index -> the name on
    the card; `card_rows`: page 1's table, for the jet's own waypoint numbers. `in_mission`: ids of the sites this mission really has; `blind`: ids of
    those built without their radars."""
    points = []
    for i in range(n_route):
        name = labels.get(i, rows[i][0])
        number = str(card_rows[i]["wp"])
        points.append({"name": name, "wp": number, "x": rows[i][1], "y": rows[i][2]})
    sams = []
    for asset in state.assets.values():
        if asset.kind != AssetKind.SAM or asset.destroyed or asset.sam_out:
            continue
        if asset.suppressed or asset.id in blind:        # its radars are gone: it cannot shoot in this mission, and routes may cross it
            continue
        if asset.id not in in_mission:                   # the campaign has more sites than one mission can hold
            continue
        reach_nm = ring_nm(asset.variant)
        if reach_nm and reach_nm >= SMALLEST_RING_NM:
            sams.append({"name": asset.variant, "x": asset.x, "y": asset.y, "nm": reach_nm})
    airfields = _airfields(state)
    return {"points": points, "bullseye": bullseye, "sams": sams, "geo": theatres.geo(), "airfields": airfields, "towns": _towns(airfields)}


class _View:
    """Turns map metres into pixels inside the frame: left, top, right, bottom."""
    def __init__(self, frame, points):
        self.left, self.top, self.right, self.bottom = frame
        width = self.right - self.left
        height = self.bottom - self.top
        norths = []
        easts = []
        for x, y in points:
            norths.append(x)
            easts.append(y)
        span_north = max(max(norths) - min(norths), 1.0)
        span_east = max(max(easts) - min(easts), 1.0)
        room = 1 - 2 * MARGIN_PART
        self.scale = min(width * room / span_east, height * room / span_north, width / (SMALLEST_SPAN_NM * NM))      # pixels per metre
        self.mid_x = (max(norths) + min(norths)) / 2
        self.mid_y = (max(easts) + min(easts)) / 2
        self.centre_across = (self.left + self.right) / 2
        self.centre_down = (self.top + self.bottom) / 2

    def pixel(self, x, y):
        return self.centre_across + (y - self.mid_y) * self.scale, self.centre_down - (x - self.mid_x) * self.scale

    def holds(self, across, down, edge=0):
        return self.left + edge <= across <= self.right - edge and self.top + edge <= down <= self.bottom - edge


def ring_step(far_nm: float) -> int:
    """Miles between two range rings, so that about MOST_RINGS of them reach the far end of the route."""
    for step in RING_STEPS_NM:
        if far_nm / step <= MOST_RINGS:
            return step
    return RING_STEPS_NM[-1]


def spoke_end(view, across, down, bearing_deg):
    """Where a bearing line from this pixel leaves the frame."""
    step_across = math.sin(math.radians(bearing_deg))
    step_down = -math.cos(math.radians(bearing_deg))
    lengths = []
    if step_across > 1e-9:
        lengths.append((view.right - across) / step_across)
    if step_across < -1e-9:
        lengths.append((view.left - across) / step_across)
    if step_down > 1e-9:
        lengths.append((view.bottom - down) / step_down)
    if step_down < -1e-9:
        lengths.append((view.top - down) / step_down)
    length = min(lengths)
    return across + step_across * length, down + step_down * length


class _Lines:
    """The map without its words, drawn FINE times larger. Every method takes page pixels."""
    def __init__(self, view):
        self.view = view
        size = (round((view.right - view.left) * FINE), round((view.bottom - view.top) * FINE))
        self.image = Image.new("RGB", size, SEA)
        self.draw = ImageDraw.Draw(self.image)

    def fine(self, pixel):
        return (pixel[0] - self.view.left) * FINE, (pixel[1] - self.view.top) * FINE

    def outline(self, map_points):
        out = []
        for x, y in map_points:
            out.append(self.fine(self.view.pixel(x, y)))
        return out

    def box(self, centre, radius):
        across, down = self.fine(centre)
        radius = radius * FINE
        return [across - radius, down - radius, across + radius, down + radius]

    def ground(self, geo):
        for ring in geo["land"]:
            self.draw.polygon(self.outline(ring), fill=LAND, outline=COAST)
        for ring in geo["lakes"]:
            self.draw.polygon(self.outline(ring), fill=SEA, outline=COAST)
        for border in geo["borders"]:
            if len(border) > 1:
                self.draw.line(self.outline(border), fill=BORDER, width=FINE)
        self._blank_past_the_data(geo["land"])

    def _blank_past_the_data(self, land):
        """Paper colour where the ground data stops, instead of sea that is not there. A side of the data is a straight cut when two or more land points
        share its outermost value (all four sides on Syria, none on the Caucasus)."""
        norths = []
        easts = []
        for ring in land:
            for x, y in ring:
                norths.append(x)
                easts.append(y)
        wide, high = self.image.size
        far_left, far_up = self.fine(self.view.pixel(max(norths), min(easts)))
        far_right, far_down = self.fine(self.view.pixel(min(norths), max(easts)))
        if norths.count(max(norths)) > 1 and far_up > 0:
            self.draw.rectangle([0, 0, wide, far_up], fill=kneeboard.BG)
        if norths.count(min(norths)) > 1 and far_down < high:
            self.draw.rectangle([0, far_down, wide, high], fill=kneeboard.BG)
        if easts.count(min(easts)) > 1 and far_left > 0:
            self.draw.rectangle([0, 0, far_left, high], fill=kneeboard.BG)
        if easts.count(max(easts)) > 1 and far_right < wide:
            self.draw.rectangle([far_right, 0, wide, high], fill=kneeboard.BG)

    def sam_rings(self, circles):
        """circles: [(centre pixel, radius in pixels)]. One light tint for all of them together, so overlaps do not hide the map."""
        tint = Image.new("L", self.image.size, 0)
        tint_draw = ImageDraw.Draw(tint)
        for centre, radius in circles:
            tint_draw.ellipse(self.box(centre, radius), fill=32)
        self.image.paste(Image.new("RGB", self.image.size, SAM), (0, 0), tint)
        self.draw = ImageDraw.Draw(self.image)
        for centre, radius in circles:
            self.draw.ellipse(self.box(centre, radius), outline=SAM, width=2 * FINE)

    def dashed_ring(self, centre, radius):
        """A dashed circle: dashes of about 7 pixels with gaps of 5. Dashes outside the map are skipped."""
        dashes = max(12, int(2 * math.pi * radius / 12))
        turn = 2 * math.pi / dashes
        for i in range(dashes):
            start = (centre[0] + radius * math.sin(i * turn), centre[1] - radius * math.cos(i * turn))
            if not self.view.holds(start[0], start[1], -10):
                continue
            angle = (i + 0.58) * turn
            end = (centre[0] + radius * math.sin(angle), centre[1] - radius * math.cos(angle))
            self.line([start, end], BULL, 1)

    def line(self, pixels, color, width):
        fine_points = []
        for pixel in pixels:
            fine_points.append(self.fine(pixel))
        self.draw.line(fine_points, fill=color, width=round(width * FINE), joint="curve")

    def dot(self, centre, radius, color):
        self.draw.ellipse(self.box(centre, radius), fill=color)


class _Words:
    """Writes the labels; a label goes to the first spot beside its point that no earlier label covers."""
    def __init__(self, draw, view):
        self.draw = draw
        self.view = view
        self.taken = []

    def _free(self, box):
        for other in self.taken:
            if box[0] < other[2] and box[2] > other[0] and box[1] < other[3] and box[3] > other[1]:
                return False
        return True

    def keep_clear(self, box):
        self.taken.append(box)

    def put_on(self, text, centre, color):
        """Write `text` with its middle on the pixel `centre`, if it fits there. -> was it written?"""
        wide = kneeboard._font(kneeboard.VALUE, True).getlength(text)
        high = kneeboard.VALUE
        left = centre[0] - wide / 2
        top = centre[1] - high / 2
        if not self.view.holds(left, top, 3) or not self.view.holds(left + wide, top + high, 3):
            return False
        if not self._free((left - 2, top - 1, left + wide + 2, top + high + 1)):
            return False
        self._write(text, left, top, wide, high, color)
        return True

    def _write(self, text, left, top, wide, high, color, bold=True):
        self.taken.append((left - 2, top - 1, left + wide + 2, top + high + 1))
        self.draw.text((left, top), text, font=kneeboard._font(kneeboard.VALUE, bold), fill=color, stroke_width=2, stroke_fill=kneeboard.BG)

    def put(self, text, centre, color, away=8, must=False, bold=True, gaps=(0, 14, 28)):
        """Write `text` beside the pixel `centre`, `away` pixels off plus one of the `gaps`. Without a free spot: left out, or with `must` on the first spot."""
        wide = kneeboard._font(kneeboard.VALUE, bold).getlength(text)
        high = kneeboard.VALUE
        across, down = centre
        spots = []
        for more in gaps:
            gap = away + more
            spots.append((across + gap, down - high / 2))
            spots.append((across - gap - wide, down - high / 2))
            spots.append((across - wide / 2, down - gap - high))
            spots.append((across - wide / 2, down + gap))
            spots.append((across + gap, down - gap - high))
            spots.append((across + gap, down + gap))
            spots.append((across - gap - wide, down - gap - high))
            spots.append((across - gap - wide, down + gap))
        inside = []
        for left, top in spots:
            if self.view.holds(left, top, 3) and self.view.holds(left + wide, top + high, 3):
                inside.append((left, top))
        chosen = None
        for left, top in inside:
            if self._free((left - 2, top - 1, left + wide + 2, top + high + 1)):
                chosen = (left, top)
                break
        if chosen is None and must and inside:
            chosen = inside[0]
        if chosen is None:
            return False
        self._write(text, chosen[0], chosen[1], wide, high, color, bold)
        return True


def _place_names(words, view, places, color, bold, mark):
    """Names of airfields or towns, each with its small mark. A name without a free spot right beside its place is left out, and so is its mark:
    the route, the bullseye and the SAM sites come first."""
    for name, x, y in places:
        pixel = view.pixel(x, y)
        if view.holds(pixel[0], pixel[1], 6) and words.put(name, pixel, color, away=6, bold=bold, gaps=(0,)):
            mark(pixel)


def _spoke_number(words, view, bull, spoke):
    """A bearing line's number, on the line itself: at the edge of the map, or a little further in when something else stands there."""
    end = spoke_end(view, bull[0], bull[1], spoke)
    length = math.dist(bull, end)
    back = 12
    while back < length - 30:
        across = end[0] - (end[0] - bull[0]) * back / length
        down = end[1] - (end[1] - bull[1]) * back / length
        if words.put_on(f"{spoke:03d}", (across, down), BULL):
            return
        back += 6


def _edge_name(words, view, centre, radius, name):
    """The name of a SAM site that stands outside the map, just inside its ring where the ring shows."""
    toward = math.degrees(math.atan2(view.centre_across - centre[0], -(view.centre_down - centre[1])))
    for turn in (0, 10, -10, 20, -20, 30, -30, 45, -45, 60, -60, 75, -75, 90, -90):
        across = centre[0] + (radius - 26) * math.sin(math.radians(toward + turn))
        down = centre[1] - (radius - 26) * math.cos(math.radians(toward + turn))
        if words.put_on(name, (across, down), SAM):
            return


def merged_points(points, view) -> list:
    """The route points as dots on the page: [(pixel, label)]. Points on (nearly) the same spot share one label, "0 TAKEOFF, 9 RTB"."""
    dots = []
    for point in points:
        pixel = view.pixel(point["x"], point["y"])
        text = point["name"]
        if point["wp"] not in ("", "-", point["name"]):
            text = point["wp"] + " " + point["name"]
        found = None
        for dot in dots:
            if math.dist(dot["pixel"], pixel) < MERGE_PIXELS:
                found = dot
                break
        if found is None:
            dots.append({"pixel": pixel, "names": [text]})
        elif text not in found["names"]:
            found["names"].append(text)
    out = []
    for dot in dots:
        out.append((dot["pixel"], ", ".join(dot["names"])))
    return out


def _scale_bar(draw, view, words):
    """The scale in the lower left corner: the longest step that is at most a third of the map's width."""
    length_nm = SCALE_STEPS_NM[0]
    for step in SCALE_STEPS_NM:
        if step * NM * view.scale <= (view.right - view.left) / 3:
            length_nm = step
    length = length_nm * NM * view.scale
    left = view.left + 14
    down = view.bottom - 14
    font = kneeboard._font(kneeboard.VALUE, True)
    box = (view.left + 6, down - 26, left + length + 62, view.bottom - 5)
    draw.rectangle(box, fill=kneeboard.BG, outline=kneeboard.RULE)
    draw.line([(left, down), (left + length, down)], fill=ROUTE, width=3)
    for part in (0, 0.5, 1):
        draw.line([(left + length * part, down - 6), (left + length * part, down)], fill=ROUTE, width=2)
    draw.text((left + length + 6, down - 14), f"{length_nm} nm", font=font, fill=ROUTE)
    words.keep_clear(box)


def draw_map(form, facts: dict) -> None:
    """Draw the map and its notes on a kneeboard form (`kneeboard._Form`), from the form's current height down."""
    form.band("MAP - NORTH UP")
    notes_height = 5 * (kneeboard.VALUE + 4) + 8            # five lines of notes under the map
    frame = (14, form.y, kneeboard.W - 14, kneeboard.H - 10 - notes_height)
    bull_x, bull_y = facts["bullseye"]
    shown = [(bull_x, bull_y)]
    for point in facts["points"]:
        shown.append((point["x"], point["y"]))
    view = _View(frame, shown)
    bull = view.pixel(bull_x, bull_y)

    far_nm = 0.0
    for x, y in shown:
        far_nm = max(far_nm, math.hypot(x - bull_x, y - bull_y) / NM)
    step_nm = ring_step(far_nm)

    lines = _Lines(view)
    lines.ground(facts["geo"])
    sams = []
    for sam in facts["sams"]:
        centre = view.pixel(sam["x"], sam["y"])
        radius = sam["nm"] * NM * view.scale
        nearest_across = min(max(centre[0], view.left), view.right)
        nearest_down = min(max(centre[1], view.top), view.bottom)
        if math.dist(centre, (nearest_across, nearest_down)) < radius:          # the ring reaches into the map
            sams.append((centre, radius, sam["name"]))
    circles = []
    for centre, radius, _name in sams:
        circles.append((centre, radius))
    lines.sam_rings(circles)

    corner_pixels = 0.0
    for corner in ((view.left, view.top), (view.right, view.top), (view.left, view.bottom), (view.right, view.bottom)):
        corner_pixels = max(corner_pixels, math.dist(bull, corner))
    rings = []
    ring_miles = step_nm
    while ring_miles * NM * view.scale < corner_pixels:
        rings.append((ring_miles, ring_miles * NM * view.scale))
        ring_miles += step_nm
    for _miles, radius in rings:
        lines.dashed_ring(bull, radius)
    for spoke in range(0, 360, SPOKE_STEP):
        lines.line([bull, spoke_end(view, bull[0], bull[1], spoke)], BULL, 1)

    route = []
    for point in facts["points"]:
        route.append(view.pixel(point["x"], point["y"]))
    if len(route) > 1:
        lines.line(route, ROUTE, 2.5)
    dots = merged_points(facts["points"], view)
    for pixel, _text in dots:
        lines.dot(pixel, 5, ROUTE)
    for centre, _radius, _name in sams:
        lines.dot(centre, 3, SAM)
    lines.dot(bull, 9, BULL)
    lines.dot(bull, 6, kneeboard.BG)
    lines.dot(bull, 3, BULL)

    small = lines.image.reduce(FINE)
    form.img.paste(small, (frame[0], frame[1]))
    draw = form.d
    draw.rectangle(frame, outline=kneeboard.RULE)

    words = _Words(draw, view)
    _scale_bar(draw, view, words)
    # the bearing numbers stand at the edge of the map, where each line leaves it
    for spoke in range(0, 360, SPOKE_STEP):
        _spoke_number(words, view, bull, spoke)
    words.put("BULLSEYE", bull, BULL, away=12, must=True)
    for pixel, text in dots:
        words.put(text, pixel, ROUTE, must=True)
    for centre, radius, name in sams:
        if view.holds(centre[0], centre[1]):
            words.put(name, centre, SAM, away=6)
        else:
            _edge_name(words, view, centre, radius, name)
    # each range ring has its miles on it, twice where there is room, between two bearing lines
    for miles, radius in rings:
        written = 0
        for side in (45, 225, 135, 315, 15, 75, 105, 165, 195, 255, 285, 345):
            across = bull[0] + radius * math.sin(math.radians(side))
            down = bull[1] - radius * math.cos(math.radians(side))
            if written < 2 and view.holds(across, down, 14) and words.put_on(str(miles), (across, down), BULL):
                written += 1

    def field_mark(pixel):
        draw.rectangle([pixel[0] - 3, pixel[1] - 3, pixel[0] + 3, pixel[1] + 3], fill=kneeboard.BG, outline=FIELD, width=2)

    def town_mark(pixel):
        draw.ellipse([pixel[0] - 2, pixel[1] - 2, pixel[0] + 2, pixel[1] + 2], fill=TOWN)

    # last, so they only take the room that is left
    _place_names(words, view, facts["airfields"], FIELD, True, field_mark)
    _place_names(words, view, facts["towns"], TOWN, False, town_mark)

    form.y = frame[3] + 8
    form.line(f"Blue: bullseye. Rings every {step_nm} nm, bearings from map north, as DCS calls them.", color=kneeboard.DIM, gap=4)
    form.line("Red: enemy SAM sites in this mission, radars up at the start. They can fire from a little outside the ring.", color=kneeboard.DIM, gap=4)
    form.line("Not shown: guns, shoulder-fired missiles, SAMs under 8 nm. Squares: airfields.", color=kneeboard.DIM, gap=4)
