from __future__ import annotations
import math
from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QPolygonF, QFont
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget
from ..models import AssetKind, BaseKind
from . import theme


def card(layout_cls=QVBoxLayout, margins=(16, 14, 16, 14), spacing=8) -> QFrame:
    f = QFrame(); f.setObjectName("card")
    lay = layout_cls(f); lay.setContentsMargins(*margins); lay.setSpacing(spacing)
    return f


class StepSpin(QWidget):
    """v0.41.224 (XO 2026-10-31): a number box with its own minus and plus buttons OUTSIDE the field. Qt's built-in spin arrows sit inside the field and their click area
    drifts at a display scale above 100% (the arrow turned into a text cursor). Same calls as QSpinBox for what the dialogs use: value, setValue, setRange, setSuffix,
    setToolTip, valueChanged. The mouse wheel and typing still work."""
    valueChanged = Signal(int)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(4)
        self._spin = QSpinBox(); self._spin.setObjectName("flatspin"); self._spin.setAlignment(Qt.AlignCenter)      # its own arrows are squeezed to zero width in theme.py (NoButtons + the stylesheet's border leaves the text field 1 px wide)
        self._minus, self._plus = QToolButton(), QToolButton()
        for b, txt, step in ((self._minus, "\u2212", self._spin.stepDown), (self._plus, "+", self._spin.stepUp)):
            b.setText(txt); b.setObjectName("step"); b.setAutoRepeat(True); b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor)
            # The default `f=step` binds THIS button's step method now (a plain closure would see the last one); `_` takes the `checked` flag so it is not passed on as a step count.
            def press_step(_=False, f=step):
                f()

            b.clicked.connect(press_step)
        lay.addWidget(self._minus); lay.addWidget(self._spin, 1); lay.addWidget(self._plus)
        self._spin.valueChanged.connect(self.valueChanged)

    def value(self) -> int: return self._spin.value()
    def setValue(self, v) -> None: self._spin.setValue(int(v))
    def setRange(self, a, b) -> None: self._spin.setRange(int(a), int(b))
    def setSuffix(self, s: str) -> None: self._spin.setSuffix(s)
    def setSingleStep(self, n) -> None: self._spin.setSingleStep(int(n))
    def setToolTip(self, s: str) -> None: self._spin.setToolTip(s); super().setToolTip(s)


class StatCard(QFrame):
    def __init__(self, label: str, color: str):
        super().__init__(); self.setObjectName("card"); self.color = color
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 12, 16, 12); lay.setSpacing(2)
        self.l = QLabel(label.upper()); self.l.setObjectName("head")
        self.v = QLabel("-"); self.v.setObjectName("big"); self.v.setStyleSheet(f"color:{color};")
        self.s = QLabel(""); self.s.setObjectName("dim"); self.s.setWordWrap(True)
        for w in (self.l, self.v, self.s):
            lay.addWidget(w)

    def set(self, value: str, sub: str = "", color: str | None = None):
        self.v.setText(value); self.s.setText(sub)
        if color:
            self.v.setStyleSheet(f"color:{color};")


class TaskingCard(QFrame):
    """OVERVIEW-CLEAN (Reddit critique via Ops O 2026-12-09, "I don't know where to even look"): this turn's tasking as the Overview's first card on the right,
    larger than the rest, with one button that opens the Missions page (ATOBUTTON, XO 2026-12-09: "Open the Tasking Order", the ATO the Missions page really is;
    not "Plan missions", SQE does not plan them by itself, nor "Choose Your Mission", it sounded corny)."""
    def __init__(self):
        super().__init__(); self.setObjectName("hero")
        lay = QHBoxLayout(self); lay.setContentsMargins(22, 16, 22, 16); lay.setSpacing(18)
        text = QVBoxLayout(); text.setSpacing(2); lay.addLayout(text, 1)
        head = QLabel("THIS TURN'S TASKING"); head.setObjectName("head"); head.setStyleSheet(f"color:{theme.BLUE};")
        self.v = QLabel("-"); self.v.setObjectName("heroline"); self.v.setWordWrap(True)
        self.s = QLabel(""); self.s.setWordWrap(True); self.s.setStyleSheet("color:#b9c6d6;")
        text.addWidget(head); text.addWidget(self.v); text.addWidget(self.s)
        self.button = QPushButton("Open the Tasking Order  \u2192"); self.button.setObjectName("primary"); self.button.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.button, 0, Qt.AlignVCenter)

    def set(self, value: str, sub: str = ""):
        self.v.setText(value); self.s.setText(sub)


class FrontStrip(QFrame):
    """OVERVIEW-CLEAN: one compact strip in place of the four big cards (The Front, Ground Odds, the two side cards). Two cells, then the force figures as ONE small
    table (XO via Ops O 2026-12-09: "the force index figures should be in tables so that no extra text is needed"): FORCE and AIR DEFENSE across, Coalition and
    the enemy down, right-aligned. The transit line only when a SAM battery is on its way."""
    def __init__(self):
        super().__init__(); self.setObjectName("card")
        outer = QVBoxLayout(self); outer.setContentsMargins(18, 12, 18, 12); outer.setSpacing(6)
        row = QHBoxLayout(); row.setSpacing(18); outer.addLayout(row)
        self.cells = {}
        for key, name in (("front", "THE FRONT"), ("odds", "GROUND ODDS")):
            cell = QVBoxLayout(); cell.setSpacing(1)
            head = QLabel(name); head.setObjectName("head")
            value = QLabel("-"); value.setObjectName("cell")
            sub = QLabel(""); sub.setObjectName("dim"); sub.setWordWrap(True)
            cell.addWidget(head); cell.addWidget(value); cell.addWidget(sub); cell.addStretch(1)
            row.addLayout(cell, 1)
            row.addWidget(self._rule())
            self.cells[key] = (value, sub)
        grid = QGridLayout(); grid.setHorizontalSpacing(22); grid.setVerticalSpacing(4); row.addLayout(grid, 1)
        for column, name in ((1, "FORCE"), (2, "AIR DEFENSE")):
            head = QLabel(name); head.setObjectName("head"); head.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(head, 0, column)
        self.side_names = []
        self.figures = []
        for line in (1, 2):
            name = QLabel("-"); self.side_names.append(name)
            grid.addWidget(name, line, 0)
            pair = []
            for column in (1, 2):
                figure = QLabel("-"); figure.setObjectName("figure"); figure.setAlignment(Qt.AlignRight | Qt.AlignVCenter); figure.setTextFormat(Qt.RichText)
                grid.addWidget(figure, line, column); pair.append(figure)
            self.figures.append(pair)
        grid.setRowStretch(3, 1)
        self.transit = QLabel(""); self.transit.setObjectName("dim"); self.transit.setWordWrap(True); self.transit.setVisible(False)
        outer.addWidget(self.transit)

    @staticmethod
    def _rule() -> QFrame:
        line = QFrame(); line.setObjectName("rule"); line.setFixedWidth(1)
        return line

    def set_cell(self, key: str, value: str, sub: str = "", color: str | None = None, tip: str = ""):
        value_label, sub_label = self.cells[key]
        value_label.setText(value); sub_label.setText(sub); sub_label.setToolTip(tip); value_label.setToolTip(tip)
        value_label.setStyleSheet(f"color:{color or theme.TEXT};")

    def set_forces(self, rows, transit: str = ""):
        """rows: two (side name, force figure as rich text, air-defence figure as rich text), Coalition first."""
        for line, (name, force_html, ad_html) in enumerate(rows):
            self.side_names[line].setText(name)
            self.figures[line][0].setText(force_html)
            self.figures[line][1].setText(ad_html)
        self.transit.setText(transit); self.transit.setVisible(bool(transit))


def _load_geo():
    from .. import theatres
    return theatres.active()["id"], theatres.geo()


_GEO = None
_GEO_ID = None
SEA, LAND, COAST, BORDER = "#0a141f", "#16212e", "#33485f", "#3d5169"


class MapView(QWidget):
    """Theatre map: coastline and borders (Natural Earth, public domain) with bases, targets and SAM threat rings. North is up."""
    def __init__(self):
        super().__init__(); self.state = None; self.rings = True; self.setMinimumSize(420, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_state(self, st):
        self.state = st; self.update()

    def set_rings(self, on: bool):
        self.rings = on; self.update()

    def _draw_ground(self, p, P, st):
        """The ground war: strengths at the sector centres and the contact line across the axis."""
        from .. import ground
        if not ground.active(st):
            return
        import math
        g = st.ground; c = g["centers"]
        f = QFont(); f.setPointSize(8); f.setBold(True); p.setFont(f)
        for i, (cx, cy) in enumerate(c):                                      # a sector number and a small red | blue bar: the figures are in the list above the map
            q = P(cx, cy); r, b = g["red"][i], g["blue"][i]
            w = 24.0; tot = max(1.0, r + b); x0 = q.x() - w / 2; y0 = q.y() + 9
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(theme.RED if r >= ground.MIN_FORCE else theme.DIM))); p.drawRect(QRectF(x0, y0, w * r / tot, 4))
            p.setBrush(QBrush(QColor(theme.BLUE if b >= ground.MIN_FORCE else theme.DIM))); p.drawRect(QRectF(x0 + w * r / tot, y0, w * b / tot, 4))
            p.setPen(QColor(theme.TEXT)); p.drawText(QPointF(q.x() - 3, q.y() + 7), str(i + 1))
        lx, ly = ground.line_xy(g)
        dx, dy = c[-1][0] - c[0][0], c[-1][1] - c[0][1]; n = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / n, dx / n; half = 25000.0
        pen = QPen(QColor(theme.AMBER), 2); pen.setStyle(Qt.DashLine); p.setPen(pen)
        p.drawLine(P(lx + nx * half, ly + ny * half), P(lx - nx * half, ly - ny * half))
        p.setPen(QColor(theme.AMBER)); p.drawText(P(lx + nx * half, ly + ny * half) + QPointF(8, -6), "front line")

    def paintEvent(self, _):
        global _GEO, _GEO_ID
        from .. import theatres
        if _GEO is None or _GEO_ID != theatres.active()["id"]:
            _GEO_ID, _GEO = _load_geo()
        from ..briefing import RANGE_NM
        from ..routes import ring_nm
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(SEA))
        st = self.state
        if not st:
            return
        pts = [(b.y, -b.x) for b in st.bases.values()] + [(a.y, -a.x) for a in st.assets.values()]
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        pad = 0.14 * max(max(xs) - min(xs), max(ys) - min(ys), 1)
        minx, maxx, miny, maxy = min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad
        sc = min(self.width() / max(1, maxx - minx), self.height() / max(1, maxy - miny))
        ox = (self.width() - sc * (maxx - minx)) / 2; oy = (self.height() - sc * (maxy - miny)) / 2
        # A map point (x north, y east) to a screen point.
        def P(x, y):
            return QPointF(ox + (y - minx) * sc, oy + ((-x) - miny) * sc)

        # land, lakes, coast, borders
        p.setPen(QPen(QColor(COAST), 1.2)); p.setBrush(QBrush(QColor(LAND)))
        for ring in _GEO["land"]:
            p.drawPolygon(QPolygonF([P(x, y) for x, y in ring]))
        p.setPen(Qt.NoPen); p.setBrush(QBrush(QColor(SEA)))
        for ring in _GEO["lakes"]:
            p.drawPolygon(QPolygonF([P(x, y) for x, y in ring]))
        pen = QPen(QColor(BORDER), 1); pen.setStyle(Qt.DashLine); p.setPen(pen); p.setBrush(Qt.NoBrush)
        for line in _GEO["borders"]:
            p.drawPolyline(QPolygonF([P(x, y) for x, y in line]))
        # SAM threat rings: red (live sites; a damaged site's ring is fainter) and blue (Patriot / HAWK sites); a destroyed site, or one that is out, has none
        if self.rings:
            for a in st.assets.values():
                if a.kind == AssetKind.SAM and not a.sam_out and a.variant in RANGE_NM and RANGE_NM[a.variant] >= 8:
                    c = P(a.x, a.y); r = ring_nm(a.variant) * 1852 * sc; h = max(0.25, min(1.0, a.health))      # S140b1: the avoid ring, as the routes keep it
                    p.setPen(QPen(QColor(255, 93, 108, int(60 + 110 * h)), 1)); p.setBrush(QBrush(QColor(255, 93, 108, int(8 + 18 * h))))
                    p.drawEllipse(c, r, r)
            from ..raids import PATRIOT_NM, HAWK_NM
            from .. import battery_parts
            for k, a in (getattr(st, "blue_sams", None) or {}).items():
                rng = PATRIOT_NM if k.endswith("_pat") else HAWK_NM if k.endswith("_hawk") else 0
                if rng and battery_parts.can_fire(a):            # S216: no ring for a battery that cannot fire
                    c = P(a.x, a.y); r = rng * 1852 * sc; h = max(0.25, min(1.0, a.health))
                    p.setPen(QPen(QColor(90, 160, 255, int(60 + 110 * h)), 1)); p.setBrush(QBrush(QColor(90, 160, 255, int(8 + 18 * h))))
                    p.drawEllipse(c, r, r)
        f = QFont(); f.setPointSize(8); p.setFont(f)
        from .. import ground
        def _unheld(a, red):     # S91: a forward garrison in a sector its side does not hold is not drawn (the war sim counts it as 0 there too)
            i = ground.sector_of(st, a.id)
            if i is None:
                return False
            return (ground.red_strength(st, i) if red else ground.blue_strength(st, i)) < ground.MIN_FORCE
        for a in st.assets.values():
            if a.id.startswith("rfwd_") and _unheld(a, True):
                continue
            q = P(a.x, a.y); dead = a.destroyed
            col = QColor("#4a5566") if dead else QColor(theme.RED).darker(int(100 + 70 * (1 - a.health)))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(col))
            if a.kind == AssetKind.AIRFIELD:
                p.drawRect(QRectF(q.x() - 5, q.y() - 5, 10, 10))
            elif a.kind == AssetKind.SAM:
                p.drawPolygon(QPolygonF([QPointF(q.x(), q.y() - 5), QPointF(q.x() - 5, q.y() + 4), QPointF(q.x() + 5, q.y() + 4)]))
            elif a.kind == AssetKind.ARMOR:
                p.drawRect(QRectF(q.x() - 8, q.y() - 3, 16, 6))
            elif a.kind == AssetKind.EWR:
                p.drawEllipse(q, 3, 3)
            else:
                p.drawPolygon(QPolygonF([QPointF(q.x(), q.y() - 5), QPointF(q.x() + 5, q.y()), QPointF(q.x(), q.y() + 5), QPointF(q.x() - 5, q.y())]))
            if a.kind in (AssetKind.AIRFIELD, AssetKind.C2):
                p.setPen(QColor("#9fb0c4")); p.drawText(QPointF(q.x() + 8, q.y() + 4), a.name.split(" (")[0][:18])
        for a in (getattr(st, "blue_assets", None) or {}).values():          # v0.41.245: blue's own supply sites and garrisons (the map used to draw red assets only)
            if a.id.startswith("bfwd_") and _unheld(a, False):
                continue
            q = P(a.x, a.y)
            col = QColor("#4a5566") if a.destroyed else QColor(theme.BLUE).darker(int(100 + 70 * (1 - a.health)))
            p.setPen(Qt.NoPen); p.setBrush(QBrush(col))
            if a.kind == AssetKind.ARMOR:
                p.drawRect(QRectF(q.x() - 8, q.y() - 3, 16, 6))
            else:
                p.drawPolygon(QPolygonF([QPointF(q.x(), q.y() - 5), QPointF(q.x() + 5, q.y()), QPointF(q.x(), q.y() + 5), QPointF(q.x() - 5, q.y())]))
        for b in st.bases.values():
            q = P(b.x, b.y)
            p.setPen(Qt.NoPen); p.setBrush(QBrush(QColor(theme.BLUE)))
            if b.kind == BaseKind.CARRIER:
                p.drawPolygon(QPolygonF([QPointF(q.x() - 11, q.y() - 4), QPointF(q.x() + 11, q.y() - 4), QPointF(q.x() + 7, q.y() + 5), QPointF(q.x() - 11, q.y() + 5)]))
            else:
                p.drawEllipse(q, 5, 5)
            p.setPen(QColor(theme.TEXT)); p.drawText(QPointF(q.x() + 9, q.y() + 4), b.name.replace(" AB", "")[:20])
        self._draw_ground(p, P, st)
        p.setPen(QColor(theme.DIM))
        p.drawText(10, self.height() - 22, "North up. Friendly in blue, enemy in red. Circles = SAM threat range.")
        p.drawText(10, self.height() - 8, "Square airfield, triangle SAM, bar armor, diamond HQ/depot.")
