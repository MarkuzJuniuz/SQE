from __future__ import annotations
import html
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QSize, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QPen
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QCheckBox, QScrollArea, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
                               QSizePolicy, QStyledItemDelegate, QVBoxLayout, QWidget)

from .. import APP_NAME, CAMPAIGN_EXT, __version__, companion_app, narrative, overview_detail, posture, story
from ..aircraft import AIRCRAFT
from ..briefing import threat_lines
from .. import clock, crew_writing
from ..timeofday import is_night
from ..difficulty import LEVELS
from ..engine import Session
from ..packages import PackageBuilder, folded_n_def
from ..settings import AppSettings, config_dir
from . import theme
from ..textcase import title_case as _tc          # S128: table headers and tab titles read in Title Case
from .campaigns_view import CampaignsPage
from .companion_line import CompanionLine
from .dialogs import NewCampaignDialog, SettingsDialog
from . import drawer as D
from .warlog_view import war_log_html
from .widgets import FrontStrip, MapView, StatCard, StepSpin, TaskingCard, card
from . import overview_view as V

URGENT_ROLE = Qt.UserRole + 1     # "" | "red" | "mixed": the row's mission carries no red package / only red's / red's and yours together (S39)
URGENT_COLOR = "#d8453b"          # red border: only red's packages (raid intercepts, troops in contact, raid prep)
MIXED_COLOR = theme.AMBER         # amber border: your packages and red's flying in one mission
AUTOSKIP_MAX_TURNS = 42          # an auto-skip run stops after at most a week of turns from its start (6 a day; S25, was 84 at 12 a day), a judgment call (campaign rules plan Phase 11)


class UrgentDelegate(QStyledItemDelegate):
    """v0.41.304 (XO 2026-11-05: "show the scrambles with red borders on the main UI"): a job red is doing to you now (a raid on your fleet, field or supply site, troops in contact)
    keeps the normal row and gets a red border. S39: the border comes from the whole mission (the row's package plus what flies with it): "red" = only red's packages,
    "mixed" = red's and yours together, drawn amber; no border when none is red's."""
    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        role = index.data(URGENT_ROLE)
        if role:
            painter.save()
            painter.setPen(QPen(QColor(MIXED_COLOR if role == "mixed" else URGENT_COLOR), 2))
            painter.drawRect(option.rect.adjusted(1, 1, -2, -2))
            painter.restore()


RELEASES_URL = "https://github.com/MarkuzJuniuz/SQE/releases/latest"
CAMPAIGN_URL = "https://github.com/MarkuzJuniuz/SQE/blob/main/docs/CAMPAIGN.md"     # the online copy (the newest code, may run ahead of the build you have)


# The Overview page's default getters (the main window replaces them with the real ones): they answer "nothing".
def _no_value():
    return None


def campaign_doc_path() -> Path | None:
    """S74: the copy of docs/CAMPAIGN.md that goes with this build: beside SQE.exe in a release zip (build_exe.bat copies `docs`), the repo's own `docs` when run from source. None when it is not there."""
    base = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
    p = base / "docs" / "CAMPAIGN.md"
    return p if p.is_file() else None


def _tbl(headers, stretch_last=True) -> QTableWidget:
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels([_tc(h, True) for h in headers]); t.verticalHeader().setVisible(False)
    t.setEditTriggers(QTableWidget.NoEditTriggers); t.setSelectionBehavior(QTableWidget.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); t.setAlternatingRowColors(False)
    return t


def _item(text, color=None, center=False):
    i = QTableWidgetItem(str(text))
    if color:
        i.setForeground(QColor(color))
    if center:
        i.setTextAlignment(Qt.AlignCenter)
    return i


class OverviewPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QHBoxLayout(self); root.setSpacing(16)
        left = QVBoxLayout(); root.addLayout(left, 5)
        c = card(); left.addWidget(c, 1)
        h = QLabel("SITUATION"); h.setObjectName("head"); c.layout().addWidget(h)
        # OVERVIEW-CLEAN: the operation and its posture on one line, in the normal text colour (colour is kept for meaning: threat, attention, a good change)
        self.op = QLabel(narrative.TITLE); self.op.setObjectName("title"); self.op.setWordWrap(True); c.layout().addWidget(self.op)
        self.txt = QTextBrowser(); self.txt.setFrameShape(QFrame.NoFrame); self.txt.setStyleSheet("background:transparent;border:none;")   # v0.41.149: Background and Intent, scrollable, collapsible
        c.layout().addWidget(self.txt, 1)
        self.now = QLabel(); self.now.setWordWrap(True); self.now.setStyleSheet("font-size:10.5pt;"); c.layout().addWidget(self.now)              # the Now line stays pinned at the bottom, open or closed
        # OVERVIEW-CLEAN: open on the first view of a turn, then folded to its Now line; this link opens or folds it (remembered within the turn)
        self.sit_btn = QPushButton(); self.sit_btn.setObjectName("link"); self.sit_btn.setCursor(Qt.PointingHandCursor)
        c.layout().addWidget(self.sit_btn, 0, Qt.AlignLeft)
        self.sit_btn.clicked.connect(self._toggle_situation)
        self._sit_open = True; self._st = None; self.get_settings = _no_value; self.get_session = _no_value; self._left = left; self._sit_card = c
        self.open_missions = _no_value                                      # the main window sets it: show the Missions page
        self._seen_fallback = {}                                            # the per-campaign memory when there are no settings (tools)
        self._shown_turn = None                                             # (campaign id, turn) while the briefing was on screen open by itself in that turn
        gc = card(); left.addWidget(gc, 1)                                 # v0.41.149: the detail tabs (they replaced the one long sector list)
        self.dtabs = QTabWidget(); gc.layout().addWidget(self.dtabs)
        self.dviews = {}
        from .. import tempo as _tp0
        for key, title in (("ground", "Ground"), ("supply", "Force Index"), ("ad", "Air Defense"), ("air", "Air Operations")) + ((("edge", "Tactical Edge"),) if _tp0.EDGE_ENABLED else ()):        # S144b: the Tactical Edge tab is hidden while tempo.EDGE_ENABLED is off
            v = QTextBrowser(); v.setFrameShape(QFrame.NoFrame); v.setStyleSheet("background:transparent;border:none;"); self.dviews[key] = v
            if key == "ground":                                              # v0.41.207: the base notes sit in an expandable section above the sector table
                w = QWidget(); wl = QVBoxLayout(w); wl.setContentsMargins(0, 0, 0, 0); wl.setSpacing(4)
                self.notes_btn = QPushButton("Notes  \u25b8"); self.notes_btn.setFlat(True); self.notes_btn.setCursor(Qt.PointingHandCursor)
                self.notes_btn.setStyleSheet("text-align:left;padding:4px 6px;")
                self.notes_view = QTextBrowser(); self.notes_view.setFrameShape(QFrame.NoFrame); self.notes_view.setStyleSheet("background:transparent;border:none;")
                self.notes_view.setMaximumHeight(230); self.notes_view.setVisible(False)
                self.notes_btn.clicked.connect(self._toggle_notes)
                wl.addWidget(self.notes_btn); wl.addWidget(self.notes_view); wl.addWidget(v, 1)
                self.dtabs.addTab(w, _tc(title, True))
            else:
                self.dtabs.addTab(v, _tc(title, True))
        right = QVBoxLayout(); right.setSpacing(12); root.addLayout(right, 6)
        # OVERVIEW-CLEAN (Reddit critique via Ops O 2026-12-09): what to do first, the tasking, as the large card; the front and the forces as one compact strip under it
        self.today = TaskingCard(); right.addWidget(self.today)
        self.today.button.clicked.connect(self._open_missions)
        self.strip = FrontStrip(); right.addWidget(self.strip)
        self.warn_card = card(); right.addWidget(self.warn_card)                # v0.41.148: warnings (a base about to fall, the counter-force), hidden when there are none
        wh = QLabel("WARNINGS"); wh.setObjectName("head"); self.warn_card.layout().addWidget(wh)
        self.warn = QLabel(); self.warn.setWordWrap(True); self.warn.setStyleSheet(f"color:{theme.AMBER};"); self.warn_card.layout().addWidget(self.warn)
        mc = card(); right.addWidget(mc, 1)
        top = QHBoxLayout(); mc.layout().addLayout(top)
        t = QLabel("THEATRE"); t.setObjectName("head"); top.addWidget(t); top.addStretch(1)
        self.rings = QCheckBox("SAM rings (red / blue)"); self.rings.setChecked(True); top.addWidget(self.rings)
        self.map = MapView(); mc.layout().addWidget(self.map, 1)
        self.rings.toggled.connect(self.map.set_rings)

    def _set_situation(self, on: bool):
        self._sit_open = on
        self.txt.setVisible(on)
        # a closed Situation panel gives the room to the detail tabs
        if on:
            self.sit_btn.setText("Hide the briefing  \u25be")
            self._sit_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            self._left.setStretch(0, 3)
            self._left.setStretch(1, 2)
        else:
            self.sit_btn.setText("Read the full briefing  \u25b8")
            self._sit_card.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
            self._left.setStretch(0, 0)
            self._left.setStretch(1, 1)

    # ---- OVERVIEW-CLEAN: what the page remembers per campaign (settings `overview_seen`): last turn's figures and the briefing's state within the turn
    def _seen_store(self) -> dict:
        stg = self.get_settings()
        if stg is not None and isinstance(getattr(stg, "overview_seen", None), dict):
            return stg.overview_seen
        return self._seen_fallback

    def _save_settings(self):
        stg = self.get_settings()
        if stg is None:
            return
        try:
            stg.save()
        except OSError:
            pass

    def _seen_record(self, st, figures: dict) -> dict:
        """This campaign's record for the turn on screen. A new turn moves the figures last shown into "before" and opens the briefing again ("auto")."""
        store = self._seen_store()
        key = str(st.campaign_id)
        record = store.get(key)
        if isinstance(record, dict) and record.get("turn") == st.turn:
            if figures:
                record["now"] = figures
            return record
        before = None
        if isinstance(record, dict) and record.get("now"):
            before = record["now"]
        record = {"turn": st.turn, "now": figures, "before": before, "situation": "auto"}
        store[key] = record
        self._save_settings()
        return record

    def _current_record(self):
        st = self._st
        if st is None:
            return None
        record = self._seen_store().get(str(st.campaign_id))
        if isinstance(record, dict) and record.get("turn") == st.turn:
            return record
        return None

    def _toggle_situation(self):
        self._set_situation(not self._sit_open)
        record = self._current_record()
        if record is not None:
            if self._sit_open:
                record["situation"] = "open"
            else:
                record["situation"] = "closed"
            self._save_settings()

    def _note_shown(self):
        """The briefing was on screen open by itself ("auto") in this turn: when the page is left it folds to its Now line."""
        record = self._current_record()
        if record is not None and record.get("situation") == "auto" and self.isVisible():
            self._shown_turn = (str(self._st.campaign_id), self._st.turn)

    def showEvent(self, event):
        super().showEvent(event)
        self._note_shown()

    def hideEvent(self, event):
        super().hideEvent(event)
        if event.spontaneous():                                             # the window was minimised: the page was not left
            return
        record = self._current_record()
        if record is None or record.get("situation") != "auto":
            return
        if self._shown_turn == (str(self._st.campaign_id), self._st.turn):
            record["situation"] = "closed"
            self._set_situation(False)
            self._save_settings()

    def _open_missions(self):
        self.open_missions()

    @staticmethod
    def _table(headers, rows, note: str = "") -> str:
        th = "".join(f"<th align='left' style='color:#8fa3b8;padding-right:14px'>{html.escape(_tc(str(h), True))}</th>" for h in headers)
        tr = "".join("<tr>" + "".join(f"<td style='padding-right:14px'>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
        return (f"<p style='color:#b9c6d6'>{html.escape(note)}</p>" if note else "") + f"<table cellspacing='2'><tr>{th}</tr>{tr}</table>"

    def _toggle_notes(self):
        on = not self.notes_view.isVisible()
        if on:
            d = self.notes_view.document(); d.setTextWidth(max(300, self.notes_view.width() - 20))
            self.notes_view.setFixedHeight(min(230, int(d.size().height()) + 14))
        self.notes_view.setVisible(on); self.notes_btn.setText("Notes  \u25be" if on else "Notes  \u25b8")

    def _fill_details(self, st):
        import re
        from .. import ground, tempo, blue_barcap as _bb, bombers as _bomb, works as _works
        od, en, e = overview_detail, story.enemy(st), V.e
        fe, fb = posture.supply_pct(st, "red"), posture.supply_pct(st, "blue")
        ae, ab = round(100 * posture.iads_pct(st, "red")), round(100 * posture.iads_pct(st, "blue"))
        # ---- Ground: the base notes (expandable), then the sector table with strength bars
        notes, rows, hist = od.ground_notes(st), od.ground_rows(st), od.history(st)
        base_rows, plain = [], []
        for n in notes:
            m = re.match(r"^(.+?): (next objective|held by the enemy|taken|LOST)$", n)
            (base_rows.append((m.group(1), V.title(m.group(2)))) if m else plain.append(n))
        self.notes_view.setHtml(("<p>" + "<br>".join(e(x) for x in plain) + "</p>" if plain else "") + (V.table(("Base", "Status"), base_rows) if base_rows else "<p>No ground war.</p>"))
        im = V.Images()
        raw = [(ground.red_strength(st, i) / posture.POINTS_PER_BATTALION, ground.blue_strength(st, i) / posture.POINTS_PER_BATTALION) for i in range(len(rows))] if rows else []
        trs = []
        for (name, r, b, tag), (rf, bf) in zip(rows, raw):
            trs.append([name, im.bar(r, rf / 10.0, V.pct_band(rf * 10)), im.bar(b, bf / 10.0, V.pct_band(bf * 10)), V.title(tag)])
        body = V.table(("Sector", en, "Coalition", "Status"), trs) if trs else ""
        body += V.section("Front History", "<br>".join(e(x) for x in hist)) if hist else "<p style='margin-top:14px;color:#8fa3b8'>The front has not moved yet.</p>"
        im.apply(self.dviews["ground"], body)
        # ---- Force Index (the old Supply tab; code names stay)
        im3 = V.Images()
        top = V.table(("Side", "Force Index"), [["Coalition", im3.cbar(fb, V.supply_band(fb))], [en, im3.cbar(fe, V.supply_band(fe))]], widths=(V.W_SITE, V.W_HEALTH))
        srows = od.supply_rows(st)
        site_html = ""
        wsum = _works.summary(st)
        if wsum:                                                                  # S131: the works first, they are red's depots too (the Force Index counts them)
            wt = V.table(("Site", "Health", "State"), [[a.name, im3.cbar(h, V.pct_band(h)), w] for a, h, w in _works.rows(st)], center=(2,), nowrap=True, widths=(V.W_SITE, V.W_HEALTH, V.W_STATE))
            site_html += V.section(wsum[0], f"<p style='color:#8fa3b8;margin-top:0'>{e(wsum[1])}.</p>" + wt)
        for side, head in (("Coalition", "Coalition Sites"), (None, f"{en} Sites")):
            rs = [r for r in srows if (r[0] == "Coalition") == (side is not None)]
            if rs:
                site_html += V.section(head, V.table(("Site", "Health", "State"), [[b, im3.cbar(c, V.pct_band(c)), V.short_state(d)] for a, b, c, d in rs], center=(2,), nowrap=True, widths=(V.W_SITE, V.W_HEALTH, V.W_STATE)))
        im3.apply(self.dviews["supply"], top + site_html
                  + "<p style='margin-top:14px;color:#8fa3b8'>A site mends in about 6 days at full Force Index (longer when it is low), and not on a night after it was struck. Lutorin Works mends only when it is rebuilt.</p>")
        # ---- Air defence: the transit section only when a battery is on its way
        orders = od.asks_rows(st)
        im4 = V.Images()
        top = V.table(("Side", "Air Defense"), [["Coalition", im4.cbar(ab, V.pct_band(ab))], [en, im4.cbar(ae, V.pct_band(ae))]], widths=(V.W_SITE, V.W_TYPE + V.W_HEALTH))
        transit = V.section("SAM Batteries in Transit", V.table(("Side", "Battery"), [(a, V.first_cap(b)) for a, b in orders])) if orders else ""
        ad_html = ""
        adrows = od.air_defence_rows(st)
        for side, head in (("Coalition", "Coalition Sites"), (None, f"{en} Sites")):         # S147: one table per side, the same columns and widths in both (and as on the Force Index tab)
            rs = [r for r in adrows if (r[0] == "Coalition") == (side is not None)]
            if rs:
                ad_html += V.section(head, V.table(("Site", "Type", "Health", "State"), [[b, c, im4.cbar(d, V.pct_band(d)), V.short_state(x)] for a, b, c, d, x in rs], center=(1, 3), nowrap=True, widths=(V.W_SITE, V.W_TYPE, V.W_HEALTH, V.W_STATE)))
        im4.apply(self.dviews["ad"], top + transit + ad_html)
        # ---- Air Operations: BARCAP cover and the tanker / AWACS guards, under their own headings
        lines = _bb.status_lines(st)
        cover = [tuple((ln.strip().split(": ", 1) + [""])[:2]) for ln in lines if ln.startswith("   ")]
        head = next((ln for ln in lines if ln.startswith("BARCAP")), "")
        guard = next((ln.split(": ", 1)[1] for ln in lines if ln.startswith("Tanker / AWACS")), "")
        guard = guard.replace(" sorties planned", " guard sorties planned")
        extra = _bomb.status_lines(st)
        air = V.section("BARCAP Cover", "<p style='color:#8fa3b8'>Share of today's 24 hours with a pair up.</p>" + (V.table(("Area", "Cover"), cover) if cover else "")) if head else ""
        air += V.section("Tanker/AWACS", f"<p>{e(V.first_cap(guard))}</p>") if guard else ""
        air += V.section("Red Air", "<p>" + "<br>".join(e(x) for x in extra) + "</p>") if extra else ""
        self.dviews["air"].setHtml(air or "<p style='color:#8fa3b8'>Nothing is planned yet.</p>")
        # ---- Tactical Edge: a bar per job kind, full at the +40% cap
        if tempo.EDGE_ENABLED:
            im2 = V.Images()
            names = {"CAS": "Close Air Support", "STRIKE": "Strike", "DEAD": "SEAD/DEAD", "AIR": "Air Cover and Counter-Air"}
            trs = []
            for k in tempo.KINDS:
                v = tempo.get(st, k) * 100
                trs.append([names[k], im2.bar(f"{v:+.0f}%", v / (tempo.TEMPO_CAP * 100), "edge"), ])
            im2.apply(self.dviews["edge"], "<p style='color:#b9c6d6'>What your flown sorties do to the odds of the same kind of job done in the background: 0 to +40 points, fading 3% a night. "
                      "A full bar is the +40% cap.</p><p style='margin:0'>&nbsp;</p>" + V.table(("Job", "Edge"), trs))

    def _fill_strip(self, st, figures: dict, before):
        """OVERVIEW-CLEAN: The Front, Ground Odds and the force table. Neutral words in the normal text colour; red for losing; the figures keep XO's bands
        (v0.41.207) only when low, with a small up / down mark when they moved since the last turn the page showed (`before`)."""
        if not figures:
            self.strip.set_cell("front", "-")
            self.strip.set_cell("odds", "-")
            self.strip.set_forces((("Coalition", "-", "-"), (story.enemy(st), "-", "-")))
            return
        stage_number, stage_total = posture.stage(st)
        next_base = posture.objective(st)
        base_words = []
        for base_name, base_state in posture.bases_status(st):
            word = "enemy"
            if base_state == "ours":
                word = "taken"
            elif base_state == "next":
                word = "next"
            base_words.append(f"{base_name} ({word})")
        bases_tip = ", ".join(base_words)
        if next_base is not None:
            self.strip.set_cell("front", f"Stage {stage_number} of {stage_total}", "Next: " + next_base["name"], tip=bases_tip)
        else:
            self.strip.set_cell("front", "All taken", bases_tip, tip=bases_tip)
        odds = posture.front_odds(st)
        if st.status != "ACTIVE":
            self.strip.set_cell("odds", posture.posture(st)[0], "The war is over", theme.DIM)
        elif odds is None:
            self.strip.set_cell("odds", "No contact", posture.odds_line(st), theme.DIM)
        else:
            odds_colour = None                                              # holding and even are not news: normal text
            if odds["word"] == "losing":
                odds_colour = V.BAD
            self.strip.set_cell("odds", odds["word"].capitalize(), posture.odds_line(st), odds_colour)
        enemy_name = story.enemy(st)
        if not isinstance(before, dict):
            before = {}
        rows = (("Coalition",
                 V.figure_html(figures["blue_force"], V.supply_band(figures["blue_force"]), before.get("blue_force"), True),
                 V.figure_html(figures["blue_ad"], V.pct_band(figures["blue_ad"]), before.get("blue_ad"), True)),
                (enemy_name,
                 V.figure_html(figures["red_force"], V.supply_band(figures["red_force"]), before.get("red_force"), False),
                 V.figure_html(figures["red_ad"], V.pct_band(figures["red_ad"]), before.get("red_ad"), False)))
        transit_lines = []
        blue_transit = posture.transit_text(st, "blue")
        red_transit = posture.transit_text(st, "red")
        if blue_transit:
            transit_lines.append("Coalition: " + blue_transit)
        if red_transit:
            transit_lines.append(enemy_name + ": " + red_transit)
        self.strip.set_forces(rows, "\n".join(transit_lines))

    def refresh(self, st):
        from .. import posture
        n, name, text = narrative.phase(st)
        # S90: the operation name of THIS campaign's theatre; OVERVIEW-CLEAN: the posture label (v0.41.148) on the same line, title case, normal colour
        self.op.setText(f"{narrative.TITLE} \u00b7 {V.title(name.lower())}")
        self._st = st
        sit = overview_detail.situation(st)
        self.now.setText(f"<b>Now:</b> {html.escape(sit['now'])}")
        self.txt.setHtml("".join(f"<p style='color:#b9c6d6;line-height:150%'>{html.escape(p)}</p>" for p in sit["background"]) +
                         (f"<hr><p style='line-height:150%'><b>Intent.</b> {html.escape(sit['intent'])}</p>" if sit["intent"] else ""))
        figures = {}
        if posture._active(st):
            figures["blue_force"] = posture.supply_pct(st, "blue")
            figures["red_force"] = posture.supply_pct(st, "red")
            figures["blue_ad"] = round(100 * posture.iads_pct(st, "blue"))
            figures["red_ad"] = round(100 * posture.iads_pct(st, "red"))
        record = self._seen_record(st, figures)
        # the briefing: open by itself on the first view of a turn ("auto"), then as the player left it within the turn
        self._set_situation(record.get("situation") != "closed")
        self._note_shown()
        self._fill_strip(st, figures, record.get("before"))
        sess = self.get_session()
        if sess is not None and sess.state is st:
            self.today.set(*overview_detail.tasking_hero(sess))
        ws = posture.fall_warnings(st)
        self.warn.setText("\n".join(ws)); self.warn_card.setVisible(bool(ws))
        self._fill_details(st)
        self.map.set_state(st)


class MissionsPage(QWidget):
    def __init__(self, win):
        super().__init__(); self.win = win; self.pkgs = []; self.members = {}
        root = QHBoxLayout(self); root.setSpacing(16)
        left = QVBoxLayout(); root.addLayout(left, 4)
        self.day = QLabel(); self.day.setObjectName("h2"); left.addWidget(self.day)
        frow = QHBoxLayout(); fl = QLabel("Show"); fl.setObjectName("small"); frow.addWidget(fl)
        self.flt = QComboBox(); self.flt.addItem("My squadron", "squadron"); self.flt.addItem("All packages", "all")
        self.flt.setToolTip("My squadron: only packages with a flight from your squadron.  All: every package of the day, for looking only: you can fly only your own squadron's flights.")
        frow.addWidget(self.flt, 1); left.addLayout(frow)
        self.flt.currentIndexChanged.connect(self._filter_changed)
        self.lst = QListWidget(); self.lst.setItemDelegate(UrgentDelegate(self.lst)); left.addWidget(self.lst, 1); self.lst.currentRowChanged.connect(self._show)
        right = QVBoxLayout(); root.addLayout(right, 6)
        # FIRSTFLIGHT: one line for a new player, shown until the first FLY (`settings.first_fly_hint`)
        self.first_hint = QLabel("You're ready to fly. Pick a mission on the left, then press the blue FLY button next to your flight.")
        self.first_hint.setWordWrap(True)
        self.first_hint.setStyleSheet(f"background: #13261d; color: {theme.GREEN}; border: 1px solid {theme.GREEN}; border-radius: 6px; padding: 10px 14px; font-weight: 700;")
        self.first_hint.hide(); right.addWidget(self.first_hint)
        self.c = card(); right.addWidget(self.c, 1)
        L = self.c.layout()
        # everything that depends on the selected package lives in a scroll area, so a merged group of packages can be as tall as it needs
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget { background: transparent; }")
        self.body = QWidget(); self.bl = QVBoxLayout(self.body); self.bl.setContentsMargins(0, 0, 6, 0); self.bl.setSpacing(8)
        self.scroll.setWidget(self.body); L.addWidget(self.scroll, 1)
        self.note = QLabel("Press FLY on your flight. Push time, TOT and the briefing are built when you do."); self.note.setObjectName("small"); L.addWidget(self.note)
        self.skip = QPushButton("Skip Turn"); self.skip.setToolTip(f"Stand down for this turn ({clock.TURN_MIN // 60} hours): this turn's packages are resolved by the war simulation and the clock moves on {clock.TURN_MIN // 60} hours. A night with no night flying is resolved for you.")
        self.skip.clicked.connect(win.skip_turn)
        L.addWidget(self.skip, 0, Qt.AlignRight)                      # S23 (XO 2026-11-11): the Skip Turn button stands alone again (v0.41.364 look)
        # Phase 11 / S23: the Auto-Skip options live in a card-look box that MainWindow places in the sidebar (this page keeps the widgets: refresh, save, enable)
        self.auto_box = card(margins=(10, 8, 10, 8), spacing=4)
        ab = self.auto_box.layout()
        ab.addWidget(self._label("Auto-Skip", "head"))
        self.auto_stand = QCheckBox("Stand-Down Turns"); self.auto_stand.setToolTip("Skip turns where you have no flight to fly.")
        self.auto_night = QCheckBox("Night Turns"); self.auto_night.setToolTip("Skip night turns, even when a flight is on offer.")
        self.auto_dur_on = QCheckBox("Crew Rest"); self.auto_dur_on.setToolTip("After a flown sortie, skip this many hours before your next flight.")
        self.auto_dur = StepSpin(); self.auto_dur.setRange(4, 24); self.auto_dur.setSingleStep(4); self.auto_dur.setSuffix(" hrs"); self.auto_dur.setValue(12)
        # S23 fit (measured with the real Segoe UI font): the box has 160 px inside, "Crew Rest" is 90 px and the -/12 hrs/+ spin 202 px, so they cannot share a row. The spin goes on its own
        # line under Crew Rest, indented past the check box, at a fixed width (the two step buttons are 34 px each, the field gets the rest)
        # S23d (XO 2026-11-19): no frame; a thin rule above Crew Rest marks it and its hours field as their own group, and every tick box starts at the same left edge
        self.auto_rule = QFrame(); self.auto_rule.setObjectName("rule"); self.auto_rule.setFixedHeight(1)
        self.auto_dur_row = QWidget(); drow = QHBoxLayout(self.auto_dur_row); drow.setContentsMargins(0, 0, 0, 0); drow.setSpacing(0)
        self.auto_dur.setFixedWidth(160); drow.addWidget(self.auto_dur); drow.addStretch(1)
        # S21: the three option rows get one height (the check boxes' own height, like one CSS height for every row); the spin line under Crew Rest is that row's second line
        row_h = max(w.sizeHint().height() for w in (self.auto_stand, self.auto_night, self.auto_dur_on))
        for w in (self.auto_stand, self.auto_night, self.auto_dur_on):
            w.setFixedHeight(row_h)
        ab.addWidget(self.auto_stand); ab.addWidget(self.auto_night); ab.addWidget(self.auto_rule)
        ab.addWidget(self.auto_dur_on); ab.addWidget(self.auto_dur_row)
        for w in (self.auto_stand, self.auto_night, self.auto_dur_on):
            w.toggled.connect(self._auto_changed)
        self.auto_dur.valueChanged.connect(self._auto_changed)

    def auto_options(self) -> tuple:
        """(Stand-Down Turns, Night Turns, Crew Rest hours or None when Crew Rest is unticked)."""
        return self.auto_stand.isChecked(), self.auto_night.isChecked(), (self.auto_dur.value() if self.auto_dur_on.isChecked() else None)

    def set_auto_enabled(self, on: bool):
        for w in (self.skip, self.auto_stand, self.auto_night, self.auto_dur_on, self.auto_dur):
            w.setEnabled(on)

    def _auto_changed(self, *_):
        if getattr(self, "sess", None) is None or getattr(self, "_loading", False):
            return
        s = self.sess.settings
        s.autoskip_stand_down, s.autoskip_night, s.autoskip_crew_rest = self.auto_stand.isChecked(), self.auto_night.isChecked(), self.auto_dur_on.isChecked()
        s.autoskip_crew_rest_hours = self.auto_dur.value()
        try:
            s.save()
        except OSError:
            pass

    def _filter_changed(self):
        if getattr(self, "sess", None) is None or getattr(self, "_loading", False):
            return
        self.sess.settings.list_filter = self.flt.currentData()
        try:
            self.sess.settings.save()
        except OSError:
            pass
        self.refresh(self.sess)

    def refresh(self, sess: Session):
        st = sess.state; self.sess = sess
        if st.status != "ACTIVE":                           # v0.41.150: the war is over: no tasking order, the ending instead
            self.lst.blockSignals(True); self.lst.clear(); self.lst.blockSignals(False)
            self.pkgs = []; self.members = {}
            self.day.setText(f"{st.campaign_date().strftime('%d %b %Y').upper()}  -  Day {st.day}  -  the war is over")
            self.skip.setEnabled(False); self.note.hide(); self.auto_box.hide(); self.first_hint.hide()
            self._clear_body()
            lab, text = posture.posture(st)
            self.bl.addWidget(self._label(lab, "title"))
            self.bl.addWidget(self._label(text, "dim"))
            self.bl.addWidget(self._label("There is nothing left to fly. Start a new campaign from the File menu.", "small"))
            self.bl.addStretch(1)
            return
        self.note.show(); self.auto_box.show()
        keep = None                                         # v0.41.311: remember the pick, so FLY's refresh does not jump to row 0 behind the waiting window
        cur = self.lst.currentItem() if getattr(self, "_sel_day", None) == st.turn else None             # v0.41.337: the pick is remembered per TURN
        if cur is not None:
            keep = cur.data(Qt.UserRole)
        self._sel_day = st.turn
        self._loading = True
        self.flt.setCurrentIndex(0 if sess.settings.list_filter != "all" else 1)
        if not getattr(self.win, "_auto_busy", False):               # Phase 11: the Autoskip boxes show the saved choice (not while it is running)
            cs = sess.settings
            self.auto_stand.setChecked(bool(cs.autoskip_stand_down)); self.auto_night.setChecked(bool(cs.autoskip_night))
            self.auto_dur_on.setChecked(bool(cs.autoskip_crew_rest)); self.auto_dur.setValue(int(cs.autoskip_crew_rest_hours))
        self._loading = False
        mine_only = sess.settings.list_filter != "all"
        visible = [p for p in sess.packages() if (bool(sess.flyable(p)) or not mine_only)]
        groups = sess.collapse(visible)                     # a package that another one folds in is shown inside it, not as its own row
        self.pkgs = [h for h, _ in groups]; self.members = {h.number: m for h, m in groups}
        self.day.setText(f"{st.campaign_date().strftime('%d %b %Y').upper()}  -  {sess.turn_label()} tasking  ({len(self.pkgs)} shown)")
        self.lst.blockSignals(True); self.lst.clear()
        for p in self.pkgs:
            ok = bool(sess.flyable(p))
            night = is_night(st.campaign_date(), p.start)
            extra = sess.merge_candidates(p) if ok else []
            it = QListWidgetItem(f"#{p.number}  {p.title}   {p.start}{' (night)' if night else ''}"
                                 f"{'   [JOINT]' if p.joint else ''}{f'   +{len(extra)} package' + ('s' if len(extra) > 1 else '') if extra else ''}"
                                 f"\n{p.objective.description}{' (no warning)' if (p.extra or {}).get('unwarned') else ''}" + ("" if ok else "\n(no flight for your aircraft)"))
            it.setData(Qt.UserRole, p.number); it.setData(URGENT_ROLE, self._urgent_role(p, extra if ok else self.members.get(p.number, []))); it.setSizeHint(QSize(0, 66))
            if not ok:
                it.setForeground(QColor(theme.DIM))
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        self.skip.setEnabled(st.status == "ACTIVE" and not getattr(self.win, "_auto_busy", False))
        something_to_fly = any(sess.flyable(p) for p in self.pkgs)
        self.first_hint.setVisible(bool(sess.settings.first_fly_hint) and something_to_fly)          # not on a stand-down turn: there is no FLY button then
        if something_to_fly:
            row = next((i for i, p in enumerate(self.pkgs) if p.number == keep), 0) if keep is not None else 0
            self.lst.setCurrentRow(row)
        else:
            self._clear_body()
            self._idle_note(sess)

    def _idle_note(self, sess: Session):
        """Nothing to fly this turn: say so on the same pane, with the reasons, and a quiet pointer to Skip Turn."""
        if not sess.state or sess.state.status != "ACTIVE":
            return
        self.bl.addWidget(self._label(f"No flights for {sess.state.squadrons[sess.state.player.squadron_id].name} this turn.", "title"))
        for r in sess.idle_reasons():
            self.bl.addWidget(self._label(r, "dim"))
        self.bl.addWidget(self._label(f"Stand-down turn for you. Skip Turn takes {clock.TURN_MIN // 60} hours.", "small"))
        self.bl.addStretch(1)

    # ---- the right-hand panel ------------------------------------------------------------------------------------------------
    def _clear_body(self):
        while self.bl.count():
            it = self.bl.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()

    def _label(self, text, obj=None, color=None, wrap=True):
        l = QLabel(text)
        if obj:
            l.setObjectName(obj)
        l.setWordWrap(wrap)
        if color:
            l.setStyleSheet(f"color:{color};")
        return l

    def _fly_note(self, p) -> str:
        """What pressing FLY on this package's flight gives you: the start time, the nearby packages listed with it, and (S139b) a note that other packages in the time window fly too as far as the unit limit allows."""
        ex = self.sess.merge_candidates(p)
        listed = {x.number for x in ex}
        more = [x for x in self.sess.fly_candidates(p) if x.number not in listed]
        if not ex and not more:
            return f"FLY here: the mission starts {p.start}, this package alone."
        parts = [f"#{x.number} ({'already airborne, started ' if x.start < p.start else 'starts '}{x.start})" for x in ex]
        text = f"FLY here: the mission starts {p.start}" + (" and also flies " + ", ".join(parts) if parts else "")
        if more:
            text += ("; " if parts else " and ") + f"{len(more)} other package{'s' if len(more) > 1 else ''} in the time window fly{'' if len(more) > 1 else 's'} too, as far as the unit limit allows (the furthest are left out first)"
        return text + "."

    def _flight_table(self, p):
        st = self.sess.state
        t = _tbl(["Flight", "Aircraft", "Qty", "Task", "Based at", ""])
        t.setSelectionMode(QTableWidget.NoSelection); t.setFocusPolicy(Qt.NoFocus)
        t.setStyleSheet("QTableWidget::item:selected, QTableWidget::item:hover, QTableWidget::item:focus { background: transparent; border: none; }")
        t.verticalHeader().setDefaultSectionSize(42)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff); t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        hh = t.horizontalHeader()
        for c, m in enumerate((QHeaderView.ResizeToContents, QHeaderView.Stretch, QHeaderView.ResizeToContents, QHeaderView.Stretch,
                               QHeaderView.Stretch, QHeaderView.Fixed)):
            hh.setSectionResizeMode(c, m)
        hh.resizeSection(5, 100)
        t.setRowCount(len(p.flights)); t.setFixedHeight(64 + 42 * len(p.flights))
        opts = {f.id for f in self.sess.flyable(p)}
        sp = bool(p.extra.get("setpiece"))                  # v0.41.107: the carrier raid: every flight listed, those you cannot fly greyed out
        active = st.status == "ACTIVE"
        for i, f in enumerate(p.flights):
            spec = AIRCRAFT[f.aircraft]; yours = f.id in opts
            vals = (f.callsign, spec.display, f.count, f.task, st.bases[f.base_id].name.replace(" AB", ""))
            for j, v in enumerate(vals):
                t.setItem(i, j, _item(v, theme.GREEN if (yours and j == 0) else (theme.DIM if (f.tag or (sp and not yours)) else None), center=(j == 2)))
            if yours:
                b = QPushButton("FLY"); b.setObjectName("fly"); b.setEnabled(active); b.setFixedSize(84, 30)
                b.setToolTip(self._fly_note(p))
                # The defaults bind THIS row's mission and flight now (a plain closure would see the last row's values when the button is pressed); `_` takes the `checked` flag Qt sends.
                def fly_this_mission(_=0, n=p.number, fid=f.id):
                    self.win.do_fly(n, fid)

                b.clicked.connect(fly_this_mission)
                cont = QWidget(); cl = QHBoxLayout(cont); cl.setContentsMargins(4, 4, 4, 4); cl.addWidget(b, 0, Qt.AlignCenter)
                t.setCellWidget(i, 5, cont)
            else:
                t.setItem(i, 5, _item("AI Support" if f.tag else ("On alert (AI)" if sp else f"AI {spec.service}"), theme.DIM))
        return t, bool(opts)

    @staticmethod
    def _urgent_role(p, others) -> str:
        """S39: the list border of a mission: "red" when every package in it is red's (`urgent`), "mixed" when red's and yours fly together, "" when none is red's."""
        u = [bool(x.urgent) for x in [p] + list(others)]
        return "" if not any(u) else "red" if all(u) else "mixed"

    def _section(self, urgent: bool):
        """S39: the layout one package's section of the right panel goes into. A red package's section sits in a red frame; the others go straight into the body."""
        if not urgent:
            return self.bl
        fr = QFrame(); fr.setObjectName("urgentBox"); fr.setStyleSheet(f"QFrame#urgentBox {{ border: 2px solid {URGENT_COLOR}; }}")
        lay = QVBoxLayout(fr); lay.setContentsMargins(8, 6, 8, 6)
        self.bl.addWidget(fr)
        return lay

    def _show(self, row):
        if row < 0 or row >= len(self.pkgs):
            return
        p = self.pkgs[row]; st = self.sess.state; mem = self.members.get(p.number, [])
        self._clear_body()
        night = is_night(st.campaign_date(), p.start)
        L = self._section(bool(p.urgent) and bool(mem))
        L.addWidget(self._label(p.objective.description, "title"))
        from .. import weather as _wx
        _w = self.sess.wx_of(p)
        L.addWidget(self._label(f"Mission start {p.start} local ({'night' if night else 'day'})   -   " + (_wx.describe(_w) if _w else "clear weather"), "h2", theme.AMBER))
        if p.extra.get("scrub"):
            L.addWidget(self._label("SCRUBBED: " + p.extra["scrub"] + ". Nobody flies this package and the war simulation leaves its target alone.", None, theme.RED))
        for _n in p.extra.get("wx_notes", []):
            L.addWidget(self._label("Weather loadout: " + _n, "small", theme.AMBER))
        sp = bool(p.extra.get("setpiece"))
        tbl, yours = self._flight_table(p)
        if sp:
            for i_, para in enumerate(narrative.setpiece_text(st, p, yours, AIRCRAFT[st.player.aircraft].display)):
                L.addWidget(self._label(para, "dim" if i_ else None))
        else:
            L.addWidget(self._label(narrative.intent_for(st, p), "dim"))
        if yours:
            L.addWidget(self._label(self._fly_note(p), "small"))
        L.addWidget(tbl)
        for x in mem:                                       # the packages that fly with this one: each with its own flights and FLY button
            line = QFrame(); line.setFrameShape(QFrame.HLine); line.setStyleSheet(f"color:{theme.DIM};"); self.bl.addWidget(line)
            xnight = is_night(st.campaign_date(), x.start)
            XL = self._section(bool(x.urgent))
            XL.addWidget(self._label(f"Also in this mission: #{x.number}  {x.title}   {x.start}{' (night)' if xnight else ''}", "h2", theme.AMBER))
            XL.addWidget(self._label(x.objective.description, "title"))
            xt, xyours = self._flight_table(x)
            if xyours:
                XL.addWidget(self._label(self._fly_note(x), "small"))
            XL.addWidget(xt)
        sup = ("Support: " + ", ".join(f"{s.label} ({s.slot.title()})" for s in p.support) +
               ("  |  JTAC on the ground" if p.jtac else "") + ("  |  Joint Navy / Air Force package" if p.joint else ""))
        ex = self.sess.merge_candidates(p)
        if ex and yours:
            sup += "  |  Merged mission: also flies " + ", ".join(f"#{x.number}" for x in ex) + " (and the other packages in the time window, as the unit limit allows)"
        self.bl.addWidget(self._label(sup, "dim"))
        if sp:
            self.bl.addStretch(1)
            return
        tx, ty = PackageBuilder(st).target_xy(p.objective)
        th = threat_lines(st, tx, ty)[:4]
        nd = folded_n_def(p, ex, self.sess.options.enemy_air_sum)
        self.bl.addWidget(self._label((f"Expect about {nd} hostile fighters at the target" + (f" (includes {', '.join('#%d' % x.number for x in ex)})" if ex else "") + ".  " if nd else "") +
                                      "Threats near target: " + ("; ".join(th) if th else "none known"), None, theme.AMBER))
        self.bl.addStretch(1)


class ForcesPage(QWidget):
    def __init__(self):
        super().__init__(); lay = QVBoxLayout(self)
        self.air_line = QLabel(); self.air_line.setObjectName("small"); self.air_line.setWordWrap(True); lay.addWidget(self.air_line)         # v0.41.152: aircraft counts, a detail line (jets no longer decide the war)
        self.tabs = QTabWidget(); lay.addWidget(self.tabs)
        self.sq = _tbl(["Squadron", "Aircraft", "Service", "Based at", "Aircraft on hand", "Strength"])
        self.ea = _tbl(["Squadron", "Aircraft", "Based at", "On hand", "Strength"])
        self.as_ = _tbl(["Enemy asset", "Type", "Depth", "Condition"])
        self.bs = _tbl(["Coalition base", "Type", "Patriot", "HAWK", "AAA"])
        self.gw = _tbl(["Sector", "Enemy force", "Friendly force", "Enemy forward garrison", "Friendly forward garrison"])
        self.sup = _tbl(["Support aircraft", "Type", "Based at", "Serviceable", "Cycle", "Cover today", "Strength"])
        for t, n in ((self.sq, "Coalition squadrons"), (self.sup, "Tankers and AWACS"), (self.bs, "Coalition bases"), (self.gw, "Ground war"), (self.ea, "Enemy air wings"), (self.as_, "Enemy assets")):
            self.tabs.addTab(t, _tc(n, True))

    @staticmethod
    def _bar(frac, color):
        b = QProgressBar(); b.setRange(0, 100); b.setValue(int(round(frac * 100))); b.setFormat("%p%")
        b.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; border-radius:5px; }}"); return b

    @staticmethod
    def _red_sqn_names(st) -> dict:
        """v0.41.436 (XO): in-universe red squadron names, "<home field> <type> Sqn #<n>", worked out for display only. The home field is the id's prefix, so a
        squadron that withdraws keeps its designation; n counts the same type at that field in id order."""
        by = {}
        for w in st.enemy_air:
            for q in w.sqns:
                home, _, num = q.id.rpartition("_")
                by.setdefault((home, q.aircraft), []).append((int(num) if num.isdigit() else 0, q.id))
        out = {}
        for (home, typ), lst in by.items():
            a = st.assets.get(home)
            for n, (_, qid) in enumerate(sorted(lst), 1):
                out[qid] = f"{a.name if a else home} {typ.replace('_', '-')} Sqn #{n}"
        return out

    @staticmethod
    def _refit_note(st, s) -> str:
        """S104d: \" (n returning, m refitting)\": the opening strike's F-117As are returning until they land, then refitting like any jet (`f117.returning`); \"\" when none."""
        from .. import f117
        ret = f117.returning(st, s)
        parts = ([f"{ret} returning"] if ret else []) + ([f"{n} refitting"] if (n := max(0, len(s.refit) + s.reserve - ret)) else [])
        return f" ({', '.join(parts)})" if parts else ""

    def refresh(self, st):
        from .. import war as _war
        t = _war.totals(st); en = story.enemy(st)
        self.air_line.setText(f"Aircraft serviceable: Coalition {t['fa']} of {t['fz']}, {en} {t['ea']} of {t['ez']}.")
        self.tabs.setTabText(4, _tc(f"{en} air wings", True)); self.tabs.setTabText(5, _tc(f"{en} assets", True))
        self.gw.setHorizontalHeaderLabels([_tc(h, True) for h in ["Sector", f"{en} force", "Coalition force", f"{en} forward garrison", "Coalition forward garrison"]])
        self.ea.setHorizontalHeaderLabels(["Squadron", "Aircraft", "Based at", "On Hand", "Strength"]); self.as_.setHorizontalHeaderLabels([_tc(f"{en} asset", True), "Type", "Depth", "Condition"])
        sqs = list(st.squadrons.values()); self.sq.setRowCount(len(sqs))
        for i, s in enumerate(sqs):
            sp = AIRCRAFT[s.aircraft]
            for j, v in enumerate((s.name, sp.display, sp.service, st.bases[s.base_id].name, f"{s.on_hand} / {s.authorized}" + self._refit_note(st, s))):
                self.sq.setItem(i, j, _item(v))
            self.sq.setCellWidget(i, 5, self._bar(s.on_hand / max(1, s.authorized), theme.BLUE))
        rows_ = [(w, q) for w in st.enemy_air for q in w.sqns]                     # v0.41.208 (XO): laid out like the Coalition squadrons: one row per squadron, its in-universe name (v0.41.436), airframe, base, serviceable and strength
        self.ea.setRowCount(len(rows_)); names = self._red_sqn_names(st)
        for i, (w, q) in enumerate(rows_):
            for j, v in enumerate((names.get(q.id, q.name), q.aircraft.replace("_", "-"), st.assets[w.base_asset_id].name,
                                   f"{q.on_hand} / {q.authorized}")):
                self.ea.setItem(i, j, _item(v))
            self.ea.setCellWidget(i, 4, self._bar(q.on_hand / max(1, q.authorized), theme.RED))
        from .. import sams as _sams, support_assets as _sa
        bl = list(st.bases.values()); self.bs.setRowCount(len(bl))
        # The bar colour for a health figure: green above 0.6, amber above 0.25, else red.
        def col(h):
            if h > 0.6:
                return theme.GREEN
            if h > 0.25:
                return theme.AMBER
            return theme.RED

        for i, b in enumerate(bl):
            self.bs.setItem(i, 0, _item(b.name)); self.bs.setItem(i, 1, _item("Carrier (escorted)" if b.kind.value == "CARRIER" else "Airfield"))
            if b.kind.value == "AIRFIELD":
                sites = _sams.blue_sites(st, b)                       # v0.41.100: one bar per site (an older save without sites shows its single defence figure on the Patriot)
                for j, k in enumerate(("pat", "hawk", "aaa")):
                    h = (sites[k].health if k in sites else None) if sites else (b.defense if k == "pat" else None)       # a divert field has no Patriot site (Phase 9b): "-"
                    if h is None:
                        self.bs.setItem(i, 2 + j, _item("-", theme.DIM))
                    else:
                        self.bs.setCellWidget(i, 2 + j, self._bar(h, col(h)))
            else:
                self.bs.setItem(i, 2, _item("Cruiser + 2 escorts", theme.DIM))
                for j in (3, 4):
                    self.bs.setItem(i, j, _item("", theme.DIM))
        # tankers and AWACS (v0.41.100): the support assets, with the hours an aircraft of the type has been on orbit so far today (the orbit is planned turn by turn, v0.41.339)
        nice = {"bl_e3": "E-3A AWACS", "bl_e2": "E-2C AWACS (carrier)", "bl_kc135": "KC-135 tanker (boom)",
                "bl_s3": "S-3B tanker (carrier)"}
        from .. import clock as _clock
        sa = _sa.ensure(st)
        fl = (getattr(st, "barcap", None) or {}).get("support_flights") or {}
        self.sup.setRowCount(len(sa))
        # Blue's assets first, then red's, each by key.
        def blue_first_then_key(item):
            return (item[1]["side"] != "blue", item[0])

        for i, (k, a) in enumerate(sorted(sa.items(), key=blue_first_then_key)):
            red = a["side"] != "blue"
            base = st.bases.get(a["base_id"]) or st.assets.get(a["base_id"])
            mins = 0; hi = 0
            upto = _clock.minute(st.turn + 1) - _clock.day_start_minute(st.day)      # to the end of this turn (an airframe's window runs on to its own end)
            for s0, e0 in sorted(fl.get(k, [])):                       # union of the day's windows so far (`upto`)
                e0 = min(e0, upto); s0 = max(s0, hi); mins += max(0, e0 - s0); hi = max(hi, e0)
            cover = "-" if red else f"{mins / 60:.1f} h so far"
            cyc = f"{a['sortie_min'] / 60:g} h on orbit, {a['turnaround_min'] / 60:g} h turnaround"
            dim = theme.DIM if red else None
            for j, v in enumerate((f"{a['label']}" + ("  (red)" if red else ""), nice.get(k, a["dcs_class"]), getattr(base, "name", a["base_id"]),
                                   f"{a['available']} / {a['authorized']}", cyc, cover)):
                self.sup.setItem(i, j, _item(v, dim))
            fr = a["available"] / max(1, a["authorized"])
            self.sup.setCellWidget(i, 6, self._bar(fr, theme.DIM if red else col(fr)))
        # the ground war (v0.41.102): each sector's two forces and the dug-in forward garrison each side holds there
        from .. import ground as _gr
        if _gr.active(st):
            n_ = _gr.n_zones(st.ground); self.gw.setRowCount(n_)
            for i in range(n_):
                zi = _gr.info(st, i)
                self.gw.setItem(i, 0, _item(zi["name"] + ("  (contested)" if zi["contested"] else "")))
                for j, (v, c) in enumerate(((zi["red"], theme.RED), (zi["blue"], theme.BLUE))):
                    self.gw.setCellWidget(i, 1 + j, self._bar(min(1.0, v / _gr.MAX_FORCE), c))
                for j, side in enumerate(("red", "blue")):
                    h = _gr.fwd_health(st, side, i)
                    held = (zi["red"] if side == "red" else zi["blue"]) >= _gr.MIN_FORCE
                    if (st.assets if side == "red" else st.blue_assets).get(_gr.fwd_id(side, i)) is None or not held:
                        self.gw.setItem(i, 3 + j, _item("-", theme.DIM))
                    else:
                        self.gw.setCellWidget(i, 3 + j, self._bar(h, col(h)))
        else:
            self.gw.setRowCount(0)
        from .. import works as _works
        self.as_.setRowCount(0); self.as_.clearSpans()                                       # a fresh table: no stale spans, row heights or bars from the last refresh
        wk = _works.rows(st)                                                                # S131: a pack's works are pinned at the top under their own heading (they are hard to find among the depots)
        def kind_then_name(asset):
            return (asset.kind.value, asset.name)

        al = sorted((a for a in st.assets.values() if not _works.is_works(a)), key=kind_then_name)
        off = (1 + len(wk)) if wk else 0
        self.as_.setRowCount(off + len(al))
        from .. import theatres as _th; _tl = _th.active()["tier_labels"]

        def tier_of(a):
            return _tl[min(len(_tl) - 1, max(1, a.tier))]

        def hbar(a):
            return self._bar(a.health, theme.GREEN if a.health > 0.6 else theme.AMBER if a.health > 0.25 else theme.RED)
        if wk:
            lbl, word = _works.summary(st)
            self.as_.setSpan(0, 0, 1, 4)
            hd = _item(f"{lbl}  \u00b7  {word}"); f = hd.font(); f.setBold(True); hd.setFont(f); hd.setForeground(QColor(theme.BLUE)); hd.setBackground(QColor(theme.CARD))
            self.as_.setItem(0, 0, hd); self.as_.setRowHeight(0, 34)
            for n, (a, _h, _w) in enumerate(wk, start=1):
                self.as_.setItem(n, 0, _item(a.name, theme.DIM if a.destroyed else None)); self.as_.setItem(n, 1, _item("Depot")); self.as_.setItem(n, 2, _item(tier_of(a)))
                self.as_.setCellWidget(n, 3, hbar(a))
        for i, a in enumerate(al, start=off):
            kind = "Garrison" if a.variant == "GARRISON" else (f"SAM {a.variant}" if a.kind.value == "SAM" else ("EWR" if a.kind.value == "EWR" else a.kind.value.title()))
            if a.suppressed:
                kind += "  (radars suppressed)"
            self.as_.setItem(i, 0, _item(a.name, theme.DIM if a.destroyed else None)); self.as_.setItem(i, 1, _item(kind))
            self.as_.setItem(i, 2, _item(tier_of(a)))
            self.as_.setCellWidget(i, 3, hbar(a))


class PilotPage(QWidget):
    def __init__(self):
        super().__init__(); lay = QVBoxLayout(self); lay.setSpacing(14)
        self.name = QLabel(); self.name.setObjectName("title"); lay.addWidget(self.name)
        g = QGridLayout(); g.setSpacing(12); lay.addLayout(g)
        self.cards = {k: StatCard(lbl, col) for k, lbl, col in (("sorties", "Sorties", theme.BLUE), ("hours", "Flight time", theme.BLUE),
                      ("air", "Air kills", theme.RED), ("ground", "Ground kills", theme.AMBER), ("landings", "Safe landings", theme.GREEN),
                      ("rescues", "Bail-outs (rescued)", theme.DIM))}
        for i, k in enumerate(self.cards):
            g.addWidget(self.cards[k], i // 3, i % 3)
        h = QLabel("Sortie History"); h.setObjectName("h2"); lay.addWidget(h)
        self.hist = _tbl(["Date", "Sortie", "Objective", "Result", "Kills", "Minutes", "Package losses"]); lay.addWidget(self.hist, 1)

    def refresh(self, st):
        pl = st.pilot or {}
        self.name.setText(f"{st.player.callsign} pilot log")
        h = pl.get("flight_s", 0) / 3600.0
        vals = {"sorties": (str(pl.get("sorties", 0)), ""), "hours": (f"{h:.1f} h", ""), "air": (str(pl.get("kills_air", 0)), ""),
                "ground": (str(pl.get("kills_ground", 0) + pl.get("kills_ship", 0)), "ground and ship"), "landings": (str(pl.get("landings", 0)), ""),
                "rescues": (str(pl.get("rescues", 0)), "you cannot die in this war")}
        for k, (v, s) in vals.items():
            self.cards[k].set(v, s)
        hist = list(reversed(st.history)); self.hist.setRowCount(len(hist))
        nice = {"recovered": "Recovered", "ejected": "Bailed out, rescued", "captured": "Landed at an enemy field, captured", "interned": "Landed at a neutral field, interned", "airborne": "Airborne at end"}
        for i, e in enumerate(hist):
            for j, v in enumerate((e.get("date", f"day {e['day']}"), e["sortie"], e["objective"], nice.get(e["player"], e["player"]),
                                   e.get("kills", 0), e.get("flight_min", 0), e["blue_air_lost"])):
                self.hist.setItem(i, j, _item(v, center=(j != 2)))


class LogPage(QWidget):
    def __init__(self):
        super().__init__(); lay = QVBoxLayout(self)
        h = QLabel("War Log"); h.setObjectName("h2"); lay.addWidget(h)
        # SORTIEDRAWER 2 (XO 2026-12-09: "Let's try war log links"): the last debrief and the last after-action report open again in the drawer, read-only.
        # MainWindow sets `open_last_debrief` / `open_last_report` and shows each link only when there is one to open.
        links = QHBoxLayout(); links.setSpacing(18)
        self.b_last_debrief = QPushButton("Last debrief  \u203a"); self.b_last_report = QPushButton("Last report  \u203a")
        for button in (self.b_last_debrief, self.b_last_report):
            button.setObjectName("link"); button.setCursor(Qt.PointingHandCursor); button.hide(); links.addWidget(button)
        links.addStretch(1); lay.addLayout(links)
        self.open_last_debrief = None
        self.open_last_report = None
        self.b_last_debrief.clicked.connect(self._last_debrief_clicked)
        self.b_last_report.clicked.connect(self._last_report_clicked)
        self.log = QTextBrowser(); lay.addWidget(self.log, 1)

    def _last_debrief_clicked(self):
        if self.open_last_debrief is not None:
            self.open_last_debrief()

    def _last_report_clicked(self):
        if self.open_last_report is not None:
            self.open_last_report()

    def set_links(self, has_debrief: bool, has_report: bool):
        self.b_last_debrief.setVisible(has_debrief)
        self.b_last_report.setVisible(has_report)

    def refresh(self, st):
        self.log.setHtml(war_log_html(st.log[-300:]))            # WARLOGLOOK: laid out like the after-action report (the same 300-line window)


WIN_MAX = (1700, 960)         # v0.41.151 (XO 2026-10-27): the window opens at 90% of the usable screen, at most this big, centered (1080p: about 1700 x 936)
WIN_MIN = (1100, 700)
ROOMY_HEIGHT = 800          # from this window height on the sidebar holds everything of a companion app with the page buttons at full height
WIN_FRACTION = 0.90


def default_window_rect(ax: int, ay: int, aw: int, ah: int) -> tuple:
    """(x, y, w, h) for a usable screen area of aw x ah at (ax, ay): 90% of it, capped at WIN_MAX, never under WIN_MIN, centered."""
    w = max(WIN_MIN[0], min(WIN_MAX[0], int(aw * WIN_FRACTION)))
    h = max(WIN_MIN[1], min(WIN_MAX[1], int(ah * WIN_FRACTION)))
    return ax + (aw - w) // 2, ay + (ah - h) // 2, w, h


class CrewWritingCard(QFrame):
    """The slim sidebar card while a companion app writes crew stories (`crew_writing.py` decides what it says). Only for reading: nothing waits for it.
    Its height is fixed, so a new name or a missing time never moves anything."""
    TEXT_WIDTH = 160                  # the sidebar's 210 px less its margins, the card's margins and border
    COLORS = {"writing": theme.BLUE, "paused": theme.AMBER, "stopped": theme.RED}

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(2)
        self.head = QLabel()
        self.head.setObjectName("head")
        self.piece = QLabel()
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setFormat("%p%")
        self.note = QLabel()
        self.note.setObjectName("small")
        for label in (self.head, self.piece, self.note):
            label.setTextFormat(Qt.PlainText)                 # the texts come from a file: never read them as HTML
            label.setText("Ag")                               # any text, to measure one line
            label.ensurePolished()
            label.setFixedSize(self.TEXT_WIDTH, label.sizeHint().height())
        self.bar.ensurePolished()
        self.bar.setFixedSize(self.TEXT_WIDTH, self.bar.sizeHint().height())
        for widget in (self.head, self.piece, self.bar, self.note):
            lay.addWidget(widget)
        self.setFixedHeight(self.sizeHint().height())
        self._shown = None
        self.hide()

    @staticmethod
    def _fit(label, text: str, room: int) -> str:
        return label.fontMetrics().elidedText(text, Qt.ElideRight, room)

    def show_state(self, shown):
        """`shown`: a `crew_writing.Shown`, or None for no card."""
        if shown == self._shown:
            return
        self._shown = shown
        if shown is None:
            self.hide()
            return
        self.head.setText(self._fit(self.head, shown.what + ":", self.TEXT_WIDTH))
        if shown.now:
            # A long name is cut, the count behind it never.
            count = ", " + shown.count
            room = self.TEXT_WIDTH - self.piece.fontMetrics().horizontalAdvance(count)
            self.piece.setText(self._fit(self.piece, shown.now, room) + count)
        else:
            self.piece.setText(shown.count)
        self.bar.setValue(shown.percent)
        color = self.COLORS[shown.status]
        self.bar.setStyleSheet(f"QProgressBar::chunk {{ background: {color}; border-radius: 5px; }}")
        self.note.setText(shown.note)
        tip = shown.line()
        if shown.note:
            tip += ", " + shown.note
        self.setToolTip(f"<p>{html.escape(tip)}</p>")      # as HTML, so a long line wraps
        self.show()


class MainWindow(QMainWindow):
    _auto_cursor = False                      # S21: True while the wait cursor of an auto-skip run is set
    _auto_goto_overview = False               # S23: the run follows a flown sortie: show the Overview when it stops (SORTIEDRAWER 2; was the Missions page)
    def __init__(self, session: Session):
        super().__init__(); self.session = session
        self.companion = None                  # the registered companion app (companion_app.Registration); None: no line, no timer
        self.companion_line = None
        self.companion_timer = None
        self._companion_started = False
        from .. import frame_hook
        frame_hook.sync(session.settings.dcs_saves)       # SQE_DEBUG=1: the frame-time hook goes in (otherwise it is taken out); DCS reads it at its next start
        self.setWindowTitle(f"{APP_NAME}"); self.setMinimumSize(*WIN_MIN); self._place_window()
        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        lay = QHBoxLayout(root); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(210); lay.addWidget(side)
        sl = QVBoxLayout(side); sl.setContentsMargins(14, 18, 14, 14); sl.setSpacing(4)
        lg = QLabel("SQE"); lg.setStyleSheet(f"font-size:22.5pt;font-weight:800;color:{theme.BLUE};"); sl.addWidget(lg)
        sub = QLabel("Squadron Campaign Engine"); sub.setObjectName("small"); sl.addWidget(sub); sl.addSpacing(18)
        self.stack = QStackedWidget()
        self.p_over, self.p_miss, self.p_forces, self.p_pilot, self.p_log = OverviewPage(), MissionsPage(self), ForcesPage(), PilotPage(), LogPage()
        self.p_campaigns = CampaignsPage(self)
        # The Overview page asks the window for the current session and its settings when it draws.
        def current_settings():
            return self.session.settings

        def current_session():
            return self.session

        self.p_over.get_settings = current_settings
        self.p_over.get_session = current_session
        grp = QButtonGroup(self); grp.setExclusive(True)
        for i, (name, page) in enumerate((("Overview", self.p_over), ("Missions", self.p_miss), ("Forces", self.p_forces), ("Pilot", self.p_pilot), ("War Log", self.p_log), ("Campaigns", self.p_campaigns))):
            b = QPushButton(name); b.setObjectName("nav"); b.setCheckable(True); grp.addButton(b, i); sl.addWidget(b)
            # The default `k=i` binds THIS button's page now (a plain closure would see the last page); `_` takes the `checked` flag Qt sends.
            def show_this_page(_=0, k=i):
                self.stack.setCurrentIndex(k)

            self.stack.addWidget(page); b.clicked.connect(show_this_page)
            if i == 0:
                self.nav_overview = b
            if i == 1:
                self.nav_missions = b
            if page is self.p_campaigns:
                self.nav_campaigns = b
        # OVERVIEW-CLEAN: the tasking card's "Open the Tasking Order" button does what the left nav's Missions button does, nothing more
        def show_missions_page():
            self.stack.setCurrentIndex(1)
            self.nav_missions.setChecked(True)

        self.show_missions_page = show_missions_page
        self.p_over.open_missions = show_missions_page
        self.nav_buttons = grp.buttons()
        self._is_tight = False
        grp.button(0).setChecked(True); sl.addSpacing(18); sl.addWidget(self.p_miss.auto_box)      # S23: the Auto-Skip box right under the nav buttons, away from Settings
        # The crew stories card takes its room from the empty space below it; in a short window the page buttons give some of theirs (fit_sidebar)
        self.crew_card = CrewWritingCard()
        sl.addSpacing(4)
        sl.addWidget(self.crew_card)
        sl.addStretch(1)
        st_btn = QPushButton("Settings"); st_btn.clicked.connect(self.settings); sl.addWidget(st_btn)
        vl = QLabel(f"v{__version__}"); vl.setObjectName("small"); sl.addWidget(vl)
        self.sidebar_layout = sl
        self.read_companion()
        main = QVBoxLayout(); main.setContentsMargins(22, 18, 22, 18); main.setSpacing(14); lay.addLayout(main, 1)
        self.main_layout = main
        hdr = QHBoxLayout(); main.addLayout(hdr)
        self.h_title = QLabel(); self.h_title.setObjectName("title"); hdr.addWidget(self.h_title)
        self.pills = [QLabel() for _ in range(5)]
        for p in self.pills:
            p.setObjectName("pill"); hdr.addWidget(p)
        hdr.addStretch(1)
        self.banner = QLabel(); self.banner.setObjectName("pill"); hdr.addWidget(self.banner)
        # S115 (XO 2026-11-20, mockup A): the intelligence banner of a staged carrier raid. One strip between the header and the page stack, so every page slides down while it shows;
        # hidden (no space) otherwise. Plain: the look (colours, size) is XO's, in theme.py `intel*`.
        self.intel = QFrame(); self.intel.setObjectName("intel")
        il = QHBoxLayout(self.intel); il.setContentsMargins(18, 14, 18, 14); il.setSpacing(16)
        chip = QLabel("!"); chip.setObjectName("intelchip"); chip.setFixedSize(46, 46); chip.setAlignment(Qt.AlignCenter); il.addWidget(chip)
        ic = QVBoxLayout(); ic.setSpacing(3); il.addLayout(ic, 1)
        self.intel_head, self.intel_text, self.intel_sub = QLabel(), QLabel(), QLabel()
        self.intel_head.setObjectName("intelhead"); self.intel_text.setObjectName("inteltext"); self.intel_sub.setObjectName("intelsub")
        for w in (self.intel_text, self.intel_sub):
            w.setWordWrap(True)
        for w in (self.intel_head, self.intel_text, self.intel_sub):
            ic.addWidget(w)
        ir = QVBoxLayout(); ir.setSpacing(6); il.addLayout(ir)
        self.intel_pills = [QLabel(), QLabel()]
        for p in self.intel_pills:
            p.setObjectName("pill"); ir.addWidget(p, 0, Qt.AlignRight)
        main.addWidget(self.intel); self.intel.hide()
        main.addWidget(self.stack, 1)
        # SORTIEDRAWER (XO 2026-12-09): the sortie, its debrief and the sortie's after-action report live in a fold-away drawer over the right of the window
        self.drawer = D.SortieDrawer(root)
        self.drawer.tab_shown.connect(self._drawer_tab_shown)
        self._drawer_state = None
        self.p_log.open_last_debrief = self._open_last_debrief
        self.p_log.open_last_report = self._open_last_report
        self._menus()
        self.crew_writing = crew_writing.CrewWriting(config_dir() / crew_writing.FILE_NAME)
        self.crew_timer = QTimer(self)
        self.crew_timer.setInterval(1000)
        self.crew_timer.timeout.connect(self._look_at_crew_writing)
        self.crew_timer.start()
        self._look_at_crew_writing()
        QApplication.instance().installEventFilter(self)                                    # v0.41.151: developer secret Ctrl+Space (see eventFilter)

    def _look_at_crew_writing(self):
        """Once a second: show how far the companion app is with the crew stories, or no card at all."""
        self.crew_card.show_state(self.crew_writing.look(time.time()))
        self.fit_sidebar()

    def fit_sidebar(self):
        """In a short window the page buttons get lower while something of a companion app stands under them; otherwise the Auto-Skip box would be squashed."""
        has_companion = self.companion_line is not None or not self.crew_card.isHidden()
        is_tight = has_companion and self.height() < ROOMY_HEIGHT
        if is_tight == self._is_tight:
            return
        self._is_tight = is_tight
        for button in self.nav_buttons:
            button.setProperty("tight", is_tight)
            button.style().unpolish(button)               # Qt looks at the style sheet again only when told
            button.style().polish(button)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "crew_card"):                    # the first ones come while the window is still being built
            self.fit_sidebar()

    # ---- companion app ------------------------------------------------------------------------------------
    def read_companion(self):
        """Read who is registered (at start and when Settings opens), and make or remove the sidebar line and its once-a-second look at the state file."""
        self.companion = companion_app.read_registration(self.session.settings)
        if self.companion is None:
            if self.companion_line is not None:
                self.companion_timer.stop()
                self.companion_timer.deleteLater()
                self.companion_line.hide()
                self.companion_line.deleteLater()
                self.companion_timer = None
                self.companion_line = None
            self.fit_sidebar()
            return
        if self.companion_line is None:
            self.companion_line = CompanionLine()
            self.companion_line.clicked.connect(self.show_companion)
            below_the_cards = self.sidebar_layout.indexOf(self.p_miss.auto_box) + 1
            self.sidebar_layout.insertWidget(below_the_cards, self.companion_line)
            self.companion_timer = QTimer(self)
            self.companion_timer.timeout.connect(self.poll_companion)
            self.companion_timer.start(1000)
            self.fit_sidebar()
        self.poll_companion()

    def poll_companion(self):
        state = companion_app.read_state()
        name = state.name or self.companion.name
        self.companion_line.show_state(name, state.state, state.reason)

    def start_companion(self):
        """Once, when the window is up: the registered app starts hidden, if the switch is on."""
        if self._companion_started:
            return
        self._companion_started = True
        if self.companion is not None and self.session.settings.companion_app_start:
            companion_app.start(self.session.settings, self.companion, is_hidden=True)

    def show_companion(self):
        companion_app.start(self.session.settings, self.companion, is_hidden=False)

    # ---- menus ---------------------------------------------------------------------------------------
    def _menus(self):
        mb = self.menuBar(); f = mb.addMenu("&File")
        def act(text, fn, key=None):
            a = QAction(text, self); a.triggered.connect(fn)
            if key: a.setShortcut(key)
            f.addAction(a); return a
        act("&New Campaign...", self.new_campaign, "Ctrl+N"); act("&Campaigns", self.show_campaigns_page, "Ctrl+O")
        f.addSeparator(); act("&Save", self.save, "Ctrl+S")
        f.addSeparator(); act("S&ettings...", self.settings, "Ctrl+,"); act("Reset &window size and position", self.reset_window); f.addSeparator(); act("E&xit", self.close, "Alt+F4")
        h = mb.addMenu("&Help")
        a = QAction("&About SQE...", self); a.triggered.connect(self.about); h.addAction(a)
        a = QAction("&Campaign rules", self); a.triggered.connect(self.campaign_rules); h.addAction(a)
        def open_releases_page():
            QDesktopServices.openUrl(QUrl(RELEASES_URL))

        a = QAction("&Latest release (GitHub)", self); a.triggered.connect(open_releases_page); h.addAction(a)

    def campaign_rules(self):
        """Help > Campaign rules: the page that came with this build; the online page (newest code) when it is missing."""
        p = campaign_doc_path()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)) if p is not None else QUrl(CAMPAIGN_URL))

    def about(self):
        from .. import EULA_LINE
        QMessageBox.about(self, f"About {APP_NAME}", (
            f"<h3>{APP_NAME} (SQE) v{__version__}</h3>"
            "<p>A dynamic campaign and sortie generator for DCS World. It builds light missions with few units.</p>"
            f"<p><b>{html.escape(EULA_LINE)}</b></p>"
            "<p>Creator: MarkuzJuniuz<br />markuzjuniuz@protonmail.com</p>"
            "<p><b>Credits</b></p>"
            "<ul>"
            "<li style='margin:0 0 0 -30px;'><b>Mission files:</b> pydcs (the Retribution fork)</li>"
            "<li style='margin:0 0 0 -30px;'><b>Interface:</b> PySide6 / Qt</li>"
            "<li style='margin:0 0 0 -30px;'><b>Kneeboard images:</b> Pillow</li>"
            "<li style='margin:0 0 0 -30px;'><b>Ground height:</b> SRTM (NASA / USGS Shuttle Radar Topography Mission), via the AWS open terrain tiles, public domain</li>"
            "<li style='margin:0 0 0 -30px;'><b>Map data:</b> Natural Earth (coastlines, lakes, borders), public domain</li>"
            "</ul>"))


    # ---- campaign ops -------------------------------------------------------------------------------------
    def _never_had_a_campaign(self) -> bool:
        """FIRSTFLIGHT: True for a brand-new player: no campaign was ever opened and there is no campaign file."""
        if self.session.settings.last_campaign:
            return False
        return len(self.session.list_campaigns()) == 0

    def _set_first_hint(self, on: bool):
        self.session.settings.first_fly_hint = on
        try:
            self.session.settings.save()
        except OSError:
            pass

    def skip_is_running(self) -> bool:
        """An automatic skip holds turns that are not saved yet, so the campaign is not changed or left while it runs. Says so and -> True."""
        if not getattr(self, "_auto_busy", False):
            return False
        QMessageBox.information(self, "Automatic skip", "An automatic skip is running. Try again when it has finished.")
        return True

    def show_campaigns_page(self):
        self.stack.setCurrentWidget(self.p_campaigns)
        self.nav_campaigns.setChecked(True)

    # ---- the campaign file: what could not be written, and what went elsewhere ------------------------------------------------
    _failures_told = 0                        # how many of the session's failed saves the player has heard about

    def _tell_about_saving(self):
        """One message for each thing that happened to the campaign file. `refresh_all` ends here, so the window already shows what is in memory."""
        session = self.session
        if session.copied_from is not None:
            copy = session.copied_from[1]
            session.copied_from = None
            QMessageBox.information(self, "Opened a copy", f"SQE opened a copy of that kept file, {copy.name}, in your campaign folder; the file you chose stays as it is.")
        if session.moved_to is not None:
            moved_to = session.moved_to
            session.moved_to = None
            QMessageBox.information(self, "Saved beside", "Another program (a second SQE window, or a sync tool) had changed your campaign's file, so SQE did not write over it.\n\n"
                                    f"Your campaign is now saved beside it, as {moved_to.name}.")
        if session.save_failures != self._failures_told:
            self._failures_told = session.save_failures
            if session.unsaved:
                QMessageBox.warning(self, "Not saved", f"The campaign file could not be written: {session.unsaved}\n\n{session.path}\n\n"
                                    "The turns are still here. Press Save (Ctrl+S) to try again.")

    def may_leave(self) -> bool:
        """Before the open campaign is left (another one, a new one, closing): turns that are not on the disk are saved now, or the player says
        that they may go. -> True to go on."""
        session = self.session
        if not session.unsaved:
            return True
        try:
            session.save()
        except OSError:
            pass
        else:
            self.refresh_all()
            return True
        self._failures_told = session.save_failures          # the question says it
        answer = QMessageBox.question(self, "Not saved", f"The campaign file still could not be written: {session.unsaved}\n\nLeave without the unsaved turns?",
                                      QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def new_campaign(self, prefill: dict | None = None):
        if self.skip_is_running() or not self.may_leave():
            return
        if self.session.settings.problems():
            self.settings()
            if self.session.settings.problems():
                return
        dlg = NewCampaignDialog(self, getattr(self.session.settings, "weather_mode", "clear"), getattr(self.session.settings, "ai_skill_red", "level"), getattr(self.session.settings, "ai_skill_blue", "level"), prefill=prefill)      # S88 R3: Tactical Edge starts at the dialog's own defaults (on, decay off)
        if dlg.exec() == QDialog.Accepted:
            try:
                v = dlg.values()
                self.session.settings.weather_mode = v.get("weather_mode", self.session.settings.weather_mode)
                self.session.settings.ai_skill_red = v.get("ai_skill_red", self.session.settings.ai_skill_red); self.session.settings.ai_skill_blue = v.get("ai_skill_blue", self.session.settings.ai_skill_blue)
                try:
                    self.session.settings.save()
                except OSError:
                    pass
                first_campaign = self._never_had_a_campaign()                # asked before `new` writes the campaign file
                self.session.new(v['name'], v['aircraft'], v['level'], start_date=v['start_date'], squadron=v.get('squadron'), theatre=v.get('theatre', 'caucasus'),
                                 a10_variant=v.get("a10_variant"), f14_variant=v.get("f14_variant"), link16=v.get("link16"), supercarrier=bool(v.get("supercarrier", False)))
                if first_campaign:
                    self._set_first_hint(True)
                self.refresh_all()
                if first_campaign:                                           # FIRSTFLIGHT: a new player lands where the FLY button is
                    self.show_missions_page()
            except OSError as error:
                QMessageBox.warning(self, "Could not create campaign", f"The new campaign could not be written: {error}\n\nNothing else changed.")
                self.refresh_all()
            except Exception:
                QMessageBox.critical(self, "Could not create campaign", traceback.format_exc())

    def open_path(self, path) -> bool:
        """Open a campaign file; -> True when it is the open one now. A file that cannot be opened is explained."""
        from ..state import SaveIncompatible
        if self.skip_is_running() or not self.may_leave():
            return False
        try:
            self.session.open(path); self.refresh_all()
        except SaveIncompatible as e:
            self._incompatible(path, e)
            return False
        except OSError as error:
            QMessageBox.warning(self, "Could not open campaign", f"The file could not be read or written: {error}")
            self.refresh_all()
            return False
        except Exception:
            QMessageBox.critical(self, "Could not open campaign", traceback.format_exc())
            return False
        return True

    def _incompatible(self, path, e):
        """v0.41.162: a save this build cannot open: say why, say which version could, and offer a backup + a new campaign (never a traceback)."""
        from .. import __version__
        i = e.info(); nm = i["name"] or Path(path).stem
        who = f"SQE v{i['saved_by']}" if i.get("saved_by") else "an earlier SQE"
        day = f" (day {i['day']})" if i.get("day") else ""
        box = QMessageBox(self); box.setWindowTitle("Can't open this campaign"); box.setIcon(QMessageBox.Information)
        if e.kind == "newer":
            box.setText(f"{nm} was saved by {i['saved_by'] and 'SQE v' + i['saved_by'] or 'a newer SQE'}, which is newer than this version (v{__version__}). Update SQE to open it. "
                        "This file has not been changed.")
            box.addButton("OK", QMessageBox.AcceptRole); box.exec(); return
        if e.kind == "damaged":
            box.setText(f"{nm} couldn't be opened (the file may be damaged or from a different version).")
        else:
            box.setText(f"{nm}{day} was saved by {who}. This version, v{__version__}, can't open it because the campaign format has changed.\n\n"
                        f"To keep playing that campaign, run {who}. This file has not been changed.")
        go = box.addButton("Back up and start a new campaign", QMessageBox.AcceptRole)
        box.addButton("Leave it alone", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not go:
            return
        try:
            dst = self.session.backup_incompatible(path)
        except OSError as ex:
            QMessageBox.warning(self, "Backup failed", f"The backup could not be made ({ex}). Nothing was changed."); return
        QMessageBox.information(self, "Backed up", f"A copy was saved as {dst}.")
        self.new_campaign(prefill={"name": i["name"], "aircraft": i.get("aircraft"), "level": i.get("level")})

    def save(self):
        if not self.session.state:
            return
        try:
            self.session.save()
        except OSError:
            pass                                     # `refresh_all` says it
        self.refresh_all()

    def _place_window(self, reset: bool = False):
        """Open where it was last closed (Qt keeps it on a screen that still exists), or at the default size, centered."""
        from PySide6.QtCore import QByteArray
        stg = self.session.settings
        if not reset and getattr(stg, "window_geometry", ""):
            try:
                if self.restoreGeometry(QByteArray.fromBase64(stg.window_geometry.encode())):
                    return
            except Exception:
                pass
        scr = QApplication.screenAt(self.pos()) or QApplication.primaryScreen()
        a = scr.availableGeometry()
        x, y, w, h = default_window_rect(a.x(), a.y(), a.width(), a.height())
        self.setGeometry(x, y, w, h)

    def reset_window(self):
        self.session.settings.window_geometry = ""
        if self.isMaximized() or self.isFullScreen():
            self.showNormal()
        self._place_window(reset=True)
        try:
            self.session.settings.save()
        except OSError:
            pass

    def closeEvent(self, ev):
        st = self.session.state
        if st is not None and st.pending and self.session.settings.auto_patch_scripting and \
                QMessageBox.question(self, "Sortie pending",
                    "A sortie is still pending. Closing SQE restores DCS's MissionScripting.lua, so DCS can no longer write the results "
                    "for this mission.\n\nClose anyway?") != QMessageBox.Yes:
            ev.ignore(); return
        if getattr(self, "_auto_busy", False):
            # an automatic skip saves only when it ends: end it here (no report, no ending box; its next step does nothing) and save
            self._end_auto_run()
            try:
                self.session.save()
            except OSError:
                pass
            self._failures_told = self.session.save_failures         # `may_leave` asks about a failure
            self._tell_about_saving()
        if not self.may_leave():
            ev.ignore(); self.refresh_all(); return
        try:
            self.session.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
            self.session.settings.save()
        except Exception:
            pass
        ev.accept()

    def settings(self):
        self.read_companion()
        if SettingsDialog(self.session.settings, self, state=getattr(self.session, "state", None)).exec() == QDialog.Accepted:
            if getattr(self.session, "state", None) is not None:
                self.session.refresh_weather()                            # the weather setting changes which packages fly
                try:
                    self.session.save()
                except OSError:
                    pass                                                  # `refresh_all` says it
            self.refresh_all()

    # ---- flying --------------------------------------------------------------------------------------------------------
    def do_fly(self, number, flight_id):
        sess = self.session
        if sess.state.pending and QMessageBox.question(self, "Sortie pending",
                "A sortie is already built and waiting for results. Discard it and build a new one?") != QMessageBox.Yes:
            return
        if sess.state.pending:
            sess.abort()
        if sess.settings.problems():
            QMessageBox.warning(self, "Settings", "\n".join(sess.settings.problems())); self.settings(); return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            res = sess.fly(number, flight_id)
        except Exception:
            QApplication.restoreOverrideCursor()
            QMessageBox.critical(self, "Could not build the mission", traceback.format_exc()); return
        QApplication.restoreOverrideCursor()
        if sess.settings.first_fly_hint:
            self._set_first_hint(False)                           # FIRSTFLIGHT: the player found the button
        on_server = bool(getattr(sess.settings, "dcs_server_fly", False))
        server_up = True
        if on_server:       # S161b (experimental): the sortie runs on the local DCS dedicated server
            ok, text = sess.server_start()
            server_up = ok
            if not ok:
                QMessageBox.warning(self, "DCS server", "The sortie is built, but the local DCS server did not start:\n\n" + text
                                    + "\n\nThe sortie has a client slot, so it cannot be flown in single player. Fix the problem above and press Abort Sortie in the sortie drawer, then Fly again; "
                                    + "or turn the server option off in Settings and Fly again.")
        # S255 (experimental): start DCS into the sortie (single player straight to the briefing, or joined to the local server)
        if getattr(sess.settings, "dcs_auto_launch", False) and server_up:
            from .. import dcs_launch
            black_scene = bool(getattr(sess.settings, "dcs_black_vr_scene", False))          # DCSMENU-LAUNCH (experimental)
            perf_cores = bool(getattr(sess.settings, "dcs_perf_cores_only", False))          # DCSAFFINITY (experimental)
            started, text, warning = dcs_launch.launch(sess.settings.dcs_install, sess.settings.dcs_saves, sess.settings.sortie_miz, on_server, black_scene, perf_cores)
            if not started:
                QMessageBox.information(self, "Launch DCS", text)
            elif warning:
                QMessageBox.information(self, "Launch DCS", text + "\n\n" + warning)
        self.refresh_all()
        self.drawer.open_drawer()                                 # SORTIEDRAWER: FLY opens the drawer on the new sortie (refresh_all put it there)

    def eventFilter(self, obj, ev):
        """Developer secret (XO 2026-10-27): Ctrl+Space skips a turn (v0.41.337; it skipped the day), in AI-Test only (v0.41.154). Done here and not as a QShortcut because a list or text box that has the focus (the Missions
        list) uses Ctrl+Space itself and swallowed the shortcut; the filter sees the key first."""
        from PySide6.QtCore import QEvent
        if ev.type() in (QEvent.ShortcutOverride, QEvent.KeyPress) and ev.key() == Qt.Key_Space and ev.modifiers() == Qt.ControlModifier and self.isActiveWindow() and getattr(self.session, "ai_test", False):
            if ev.type() == QEvent.KeyPress:
                self._dev_skip_day()
            ev.accept()
            return True
        return super().eventFilter(obj, ev)

    def _dev_skip_day(self):
        """Developer secret (XO 2026-10-27): Ctrl+Space skips ONE TURN at once (v0.41.337; it skipped the day), no questions and no result box, to watch the Overview and its map move.
        Not while a sortie is built (it would be thrown away) and not once the war is over."""
        st = self.session.state
        if st is None or st.status != "ACTIVE" or st.pending:
            return
        self.session.skip_turn(); self.refresh_all()
        self._ending_popup("ACTIVE")

    def _ending_popup(self, before: str):
        """v0.41.164 (XO 2026-10-27): once, the moment the war ends (the status went from ACTIVE to won / lost), a box with the ending's story line - the same
        text as the Overview. Not when a finished campaign is merely loaded."""
        st = self.session.state
        if st is None or before != "ACTIVE" or st.status == "ACTIVE":
            return
        lab, text = posture.posture(st)
        QMessageBox.information(self, ("VICTORY: " if st.status == "VICTORY" else "DEFEAT: ") + lab, text)

    # ---- Autoskip (campaign rules plan Phase 11, XO's design in the notes) -------------------------------------------------
    # Like a JS setTimeout chain: one `skip_turn` per tick, the next tick is armed only AFTER the step ran (skip_turn costs ~0.2 s, a fixed interval would stack up).
    def _auto_step_wanted(self, sess, night_ok: bool, stand_ok: bool, rest_until=None) -> str:
        """Look at the turn the clock stands on: "" = step on, else the reason to stop. S23 (XO 2026-11-11): the three options ADD UP: Crew Rest (turns before `rest_until`, set only
        after a FLOWN sortie), Night Turns and Stand-Down Turns each step on their own."""
        st = sess.state
        if rest_until is not None and st.turn < rest_until:
            return ""                                                          # crew rest: skipped whatever is on offer
        if night_ok and clock.is_night_turn(st.turn):
            return ""                                                          # decision 39: a night turn with flights steps too when Night Turns is ticked
        if st.pending or any(sess.flyable(p) for p in sess.packages()):
            return "Flight available."
        return "" if stand_ok else "Stand-down turn."

    @staticmethod
    def _skip_nosave(sess):
        """One Skip Turn without its own save (Session.skip_turn saves and writes a backup every call; the auto-skip run saves once at the end). The engine stays untouched: the instance's
        `save` is shadowed for the call (like assigning a method on an object in JS), then removed."""
        def no_save(*args, **kwargs):
            return None

        sess.save = no_save
        try:
            return sess.skip_turn()
        finally:
            del sess.save

    def _end_auto_run(self):
        """The run is over, however it ended: no further step, the cursor and the controls back."""
        self._auto_busy = False; self._auto_goto_overview = False
        if self._auto_cursor:
            QApplication.restoreOverrideCursor(); self._auto_cursor = False
        self.p_miss.set_auto_enabled(True)

    def _auto_stop(self, reason: str):
        """Every stop path ends here: controls and cursor back, ONE save (Session.save writes a backup each time), ONE refresh, the war's ending box, then ONE after-action report
        for the whole run (S21, XO 2026-11-11: it carries the ticker and the fade-in; the Missions page itself shows neither; the stop reason is its header line)."""
        before, turns = self._auto_before, self._auto_turns
        goto = self._auto_goto_overview
        self._end_auto_run()
        try:
            self.session.save()
        except OSError:
            pass
        self.refresh_all()
        # SORTIEDRAWER 2: the run's one report in the drawer (_auto_quiet: a tool or test may set it to skip the report); its Continue gives the ending box and, after a
        # flown sortie, the Overview, as the plain path after a sortie does (it was the Missions page before v0.41.834)
        if turns and not getattr(self, "_auto_quiet", False):
            self._show_report(turns, reason, before, goto_overview=goto)
            return
        self._ending_popup(before)
        if goto:
            self._show_overview()

    def _auto_tick(self):
        sess = self.session; st = sess.state
        try:
            if not self._auto_busy or st is None:
                return
            if st.status != "ACTIVE":
                return self._auto_stop("The war is over.")
            if st.turn >= self._auto_target:
                return self._auto_stop("Skip limit reached (a week).")
            why = self._auto_step_wanted(sess, self._auto_night, self._auto_stand, self._auto_rest)
            if why:
                return self._auto_stop(why)
            self._auto_turns.extend(self._skip_nosave(sess).get("turns", []))
            QTimer.singleShot(0, self._auto_tick)                          # the next step on the next event-loop turn: the window stays responsive, no per-turn redraw
        except Exception:
            self._end_auto_run()
            traceback.print_exc()
            try:
                sess.save(); self.refresh_all()
            except Exception:
                pass
            QMessageBox.warning(self, "Automatically skip", "The automatic skip stopped on an error (see the console). The turns skipped so far are kept.")

    def skip_turn(self):
        sess = self.session
        stand_down = not sess.state.pending and not any(sess.flyable(p) for p in sess.packages())
        if not stand_down:                                       # v0.41.93: a stand-down turn has nothing to choose, so no "are you sure"
            msg = f"Skip this turn? Every package of this turn (including the ones you could fly) is resolved by the war simulation and the clock moves on {clock.TURN_MIN // 60} hours."
            if sess.state.pending:
                msg += "\n\nThe sortie you built and have not finished will be discarded."
            if QMessageBox.question(self, "Skip Turn", msg) != QMessageBox.Yes:
                return
        # SORTIEDRAWER: a pending sortie is discarded by the skip (refresh_all empties its panel); an unread debrief or report goes too (its lines are in the War Log)
        self._after_sortie = None
        self.drawer.clear()
        before = sess.state.status
        stand_ok, night_ok, hours = self.p_miss.auto_options()
        if not (stand_ok or night_ok):                           # S23: Crew Rest follows a FLOWN sortie only, so on its own the button is a plain one-turn skip
            out = sess.skip_turn(); self.refresh_all()
            # S21: a plain skip gets the same report (one turn), SORTIEDRAWER 2: in the drawer; its Continue gives the war's ending box, if this turn ended it
            self._show_report(out["turns"], "", before)
            return
        # Phase 11: Stand-Down Turns / Night Turns ticked: resolve this turn once, then the steps follow on their own; S21: no redraw per turn, one report at the end
        t0 = sess.state.turn
        first = self._skip_nosave(sess).get("turns", [])
        self._auto_start(before, first, t0, None, stand_ok, night_ok)

    def _auto_start(self, before: str, first_turns: list, t0: int, rest_until, stand_ok: bool, night_ok: bool, goto_overview: bool = False):
        """S23: the one starter of an auto-skip run, used by the Skip Turn button (`rest_until` None) and by a flown sortie (`first_turns` = the night `Session.apply` resolved).
        `t0` = the turn the run starts from (the clicked turn / the turn the sortie was flown in): the week limit counts from it. The run itself is `_auto_tick`, one step per event-loop turn."""
        self._auto_busy = True; self.p_miss.set_auto_enabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor); self._auto_cursor = True
        self._auto_turns = list(first_turns)
        self._auto_before, self._auto_stand, self._auto_night, self._auto_rest = before, stand_ok, night_ok, rest_until
        self._auto_goto_overview = goto_overview
        self._auto_target = t0 + AUTOSKIP_MAX_TURNS
        QTimer.singleShot(0, self._auto_tick)

    # ---- the sortie drawer (SORTIEDRAWER, XO 2026-12-09) ---------------------------------------------------------------------------
    _after_sortie = None                      # what the debrief's Continue needs: the status before, the flown turn, the Auto-Skip options read at Accept, the applied results
    _report_before = "ACTIVE"                 # the status before the report's turns, for the war's ending box at its Continue
    _report_goto_overview = False             # the report follows a flown sortie: its Continue ends on the Overview
    # SORTIEDRAWER 2: the last debrief ({"out", "day"}) and the last report ({"turns", "reason"}), for the War Log links. In memory only, for this session (judgment call:
    # keeping them in the save would change the save format; the War Log lines themselves are saved). A new one replaces the old; another campaign drops both.
    _last_debrief = None
    _last_report = None

    def _drawer_tab_shown(self, on: bool):
        """While the folded tab shows, the page column keeps a right margin as wide as the tab, so the tab never covers a card."""
        right = 22
        if on:
            right = D.TAB_WIDTH + D.TAB_GAP + 12
        self.main_layout.setContentsMargins(22, 18, right, 18)

    def _sync_drawer(self):
        """refresh_all calls this, so the drawer follows the campaign. Another campaign loaded (or a new one): the drawer empties. A pending sortie with no panel of its own
        (SQE started or a campaign opened with a sortie built): a sortie panel, folded. No pending sortie but a sortie panel still there (skipped, aborted): empty.
        A debrief or a report stays until its Continue."""
        st = self.session.state
        if st is not self._drawer_state:
            self._drawer_state = st
            self._after_sortie = None
            self._last_debrief = None
            self._last_report = None
            self.drawer.clear()
        if st is None:
            return
        pending = st.pending
        if pending:
            same_sortie = self.drawer.has(D.SortiePanel) and self.drawer.panel.built_at == pending.get("built_at")
            if not same_sortie:
                self._new_sortie_panel()
                self.drawer.fold()
        elif self.drawer.has(D.SortiePanel):
            self.drawer.clear()

    def _new_sortie_panel(self):
        """The pending sortie into the drawer (it replaces an unread debrief: its lines are in the War Log). The drawer keeps its open / folded look."""
        self._after_sortie = None
        panel = D.SortiePanel(self.session)
        panel.accepted.connect(self._sortie_accepted)
        panel.aborted.connect(self._sortie_aborted)

        # the panel's state (waiting, in flight, results ready) and its airborne figure go to the drawer's header and folded tab
        def follow_panel_state():
            self.drawer.set_state(panel.state, panel.figure)

        panel.changed.connect(follow_panel_state)
        self.drawer.set_panel(panel, panel.state)
        self.drawer.set_state(panel.state, panel.figure)

    def _sortie_accepted(self, data):
        """Accept Results: apply the sortie, then the debrief in the drawer (open). Its Continue goes on in _debrief_continued."""
        sess = self.session
        if sess.state is None or sess.state.pending is None:
            return
        before = sess.state.status
        t0 = sess.state.turn                                       # S23: the turn the sortie was flown in (Crew Rest counts from it)
        stand_ok, night_ok, hours = self.p_miss.auto_options()
        try:
            out = sess.apply(data)
        except Exception:
            QMessageBox.critical(self, "Could not apply the results", traceback.format_exc())
            self.drawer.clear()
            self.refresh_all()
            return
        self._after_sortie = {"before": before, "t0": t0, "stand_ok": stand_ok, "night_ok": night_ok, "hours": hours, "out": out}
        self._last_debrief = {"out": out, "day": sess.state.day}
        panel = D.DebriefPanel(out, sess.state.day)
        panel.continued.connect(self._debrief_continued)
        self.drawer.set_panel(panel, D.STATE_DEBRIEF, unread=True)
        self.drawer.open_drawer()
        self.refresh_all()

    def _debrief_continued(self):
        after = self._after_sortie
        self._after_sortie = None
        if after is None:
            self.drawer.clear()
            return
        out = after["out"]
        before = after["before"]
        t0 = after["t0"]
        hours = after["hours"]
        if after["stand_ok"] or after["night_ok"] or hours is not None:
            # S23: an auto-skip run follows the sortie: ONE report (the night `apply` resolved + every skipped turn + the stop reason)
            self.drawer.clear()
            rest_until = None
            if hours is not None:
                rest_until = t0 + hours * 60 // clock.TURN_MIN
            self._auto_start(before, out.get("night") or [], t0, rest_until, after["stand_ok"], after["night_ok"], goto_overview=True)
            return
        if out.get("night"):
            # v0.41.337: the flown turn was the last of the day: the night after it was resolved for you; its report in the drawer
            self._show_report(out["night"], "", before, goto_overview=True)
            return
        self._sortie_done(before)

    def _show_report(self, turns: list, reason: str, before: str, goto_overview: bool = False):
        """An after-action report in the drawer, open (Skip Turn, the end of an Auto-Skip run, the night after a flown sortie). It becomes the War Log's "Last report".
        Its Continue: the drawer empties, the war's ending box if these turns ended it, then the Overview when the report follows a flown sortie."""
        self._last_report = {"turns": turns, "reason": reason}
        self._report_before = before
        self._report_goto_overview = goto_overview
        panel = D.ReportPanel(turns, reason=reason)
        panel.continued.connect(self._report_continued)
        self.drawer.set_panel(panel, D.STATE_REPORT, unread=True)
        self.drawer.open_drawer()
        self.p_log.set_links(self._last_debrief is not None, True)

    def _report_continued(self):
        if self._report_goto_overview:
            self._sortie_done(self._report_before)
            return
        self.drawer.clear()
        self._ending_popup(self._report_before)

    def _sortie_done(self, before: str):
        """The end of a flown sortie: the drawer empties, the war's ending box if this sortie ended it, then the Overview (the new tasking card)."""
        self.drawer.clear()
        self._ending_popup(before)
        self._show_overview()

    def show_overview_page(self):
        self._show_overview()

    def _show_overview(self):
        self.stack.setCurrentIndex(0)
        self.nav_overview.setChecked(True)

    def _open_last_debrief(self):
        """War Log link: the last debrief again, read-only; its Continue just puts it away."""
        if self._last_debrief is None:
            return
        view = D.DebriefPanel(self._last_debrief["out"], self._last_debrief["day"])
        view.continued.connect(self.drawer.close_view)
        self.drawer.show_view(view, D.STATE_DEBRIEF)

    def _open_last_report(self):
        """War Log link: the last after-action report again, read-only; its Continue just puts it away."""
        if self._last_report is None:
            return
        view = D.ReportPanel(self._last_report["turns"], reason=self._last_report["reason"])
        view.continued.connect(self.drawer.close_view)
        self.drawer.show_view(view, D.STATE_REPORT)

    def _sortie_aborted(self):
        self.session.abort()
        self.drawer.clear()
        self.refresh_all()

    # ---- refresh ----------------------------------------------------------------------------------------------------------
    def refresh_all(self):
        st = self.session.state
        self._sync_drawer()
        self.p_log.set_links(self._last_debrief is not None, self._last_report is not None)
        if self.p_campaigns.isVisible():
            self.p_campaigns.refresh()
        if not st:
            self.h_title.setText("No campaign loaded"); self._tell_about_saving(); return
        for p in (self.p_over, self.p_forces, self.p_pilot, self.p_log):
            p.refresh(st)
        self.p_miss.refresh(self.session)
        n, name, _ = narrative.phase(st)
        self.h_title.setText(st.name)
        for pill, txt in zip(self.pills, (st.campaign_date().strftime("%d %b %Y").upper(), self.session.turn_label(), LEVELS[st.level].name, name, st.player.aircraft)):
            pill.setText(txt)
        self.banner.setText({"ACTIVE": "", "VICTORY": "VICTORY", "DEFEAT": "DEFEAT"}[st.status])          # SORTIEDRAWER: no "Sortie pending" pill, the drawer's tab shows it
        self.banner.setVisible(bool(self.banner.text()))
        from .. import bombers as _bombers
        it = _bombers.intel(st) if st.status == "ACTIVE" else None          # S115: the staged carrier raid's intelligence pickup (None: no banner, no space)
        if not it:
            # S181 P4: else the runway banner (your field or the E-3's field: a raid expected, or the runway cut)
            from .. import runway_intel
            it = runway_intel.intel(st)
        if it:
            self.intel_head.setText(it["head"]); self.intel_text.setText(it["text"]); self.intel_sub.setText(it["sub"])
            for p, t in zip(self.intel_pills, it["pills"]):
                p.setText(t)
        self.intel.setVisible(bool(it))
        self.setWindowTitle(f"{APP_NAME} - {st.name}" + ("  [AI TEST: your flight is flown by the AI]" if getattr(self.session, "ai_test", False) else "") + ("  [FULL MAP: no restrictions]" if getattr(self.session, "full_map", False) else "")
                            + (f"  [LATE SEAD: +{self.session.late_sead_min} min, from the next planned day]" if getattr(self.session, "late_sead_min", 0) else ""))
        self._tell_about_saving()


def run():
    app = QApplication(sys.argv)
    app.setStyleSheet(theme.QSS); app.setApplicationName(APP_NAME)
    try:                                                       # own taskbar identity + icon (otherwise Windows groups SQE under python.exe)
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MarkuzJuniuz.SQE")
    except Exception:
        pass
    try:
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent.parent / "data" / "sqe.png")))
    except Exception:
        pass
    f = app.font(); f.setPointSize(10); app.setFont(f)
    settings = AppSettings.load(); sess = Session(settings)
    sess.ai_test = "--ai-test" in sys.argv[1:]                  # all-AI test: your flight is built as an AI flight, no player slot
    sess.full_map = "--full-map" in sys.argv[1:]                # stress test: nothing is left out of the mission (every site, garrison, column and planned patrol)
    if "--late-sead" in sys.argv[1:]:                           # hold test: SEAD-stage packages go in late, so the DEAD stage reaches its gate with the radars up
        from ..engine import LATE_SEAD_MIN
        sess.late_sead_min = LATE_SEAD_MIN
    w = MainWindow(sess); w.show()
    from .. import settings as S
    def scripting_on():
        if settings.auto_patch_scripting and settings.dcs_install:
            ok, msg = S.patch_mission_scripting(settings.dcs_install)
            if not ok:
                QMessageBox.warning(w, "MissionScripting.lua", msg + "\n\nWithout it DCS cannot write the sortie results for debriefing.")
        elif settings.auto_patch_scripting and not settings.dcs_install:
            QMessageBox.information(w, "MissionScripting.lua", "No DCS install folder is set (Settings), so MissionScripting.lua can't be patched automatically. "
                                    "Debriefing needs it.")
    def restore_scripting_on_exit():
        """S161a: a DCS server that SQE started may still be running its mission after SQE closes: it needs the patch to write the results, so the patch stays (the marker finds it at the next start)."""
        if not (settings.dcs_install and settings.auto_patch_scripting):
            return
        from .. import dcs_server
        if dcs_server.server_processes():                 # S161b: ANY running DCS server needs the patch (a test server too: closing SQE once restored the file under one)
            return
        S.restore_mission_scripting(settings.dcs_install)
    app.aboutToQuit.connect(restore_scripting_on_exit)

    def restore_vr_scene_on_exit():
        """DCSMENU-LAUNCH: SQE closes, so the stock VR scene goes back even if the DCS SQE started still runs. Harmless for that DCS: it read the scene file
        when it loaded (its menu may show the stock scene again after the flight)."""
        from .. import vr_scene
        if vr_scene.pending():
            vr_scene.restore(settings.dcs_install)
    app.aboutToQuit.connect(restore_vr_scene_on_exit)
    if settings.dcs_install:
        from .. import dcs_launch as _launch, vr_scene as _vr
        _vr.recover(settings.dcs_install, _launch.client_running)     # DCSMENU-LAUNCH: a crash left SQE's scene in place: put the stock file back (after a running DCS exits)
    if getattr(settings, "dcs_server_fly", False) and settings.dcs_saves:
        from .. import dcs_server as _srv
        _srv.recover(settings.dcs_saves)                         # S161a: a crash left the server settings changed with no server running: put the user's file back
    def start():
        w.start_companion()                                      # first: the questions below wait for an answer
        if not settings.patch_asked:
            r = QMessageBox.question(w, "Debrief results", "To read mission results, SQE can temporarily edit DCS's MissionScripting.lua "
                                     "(enable io/lfs) while SQE is open. A backup is made and the file is restored when SQE closes.\n\n"
                                     "Allow this? You can change it later in Settings.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            settings.auto_patch_scripting = (r == QMessageBox.Yes); settings.patch_asked = True; settings.save()
        scripting_on()
        if settings.problems():
            QMessageBox.information(w, "Welcome", "First, tell SQE where DCS keeps your saves (Settings).")
            w.settings()
        last = Path(settings.last_campaign) if settings.last_campaign else None
        if last and last.exists():
            w.open_path(last)
        elif not settings.problems():
            if sess.list_campaigns():                     # the last one is gone, others are there: choose one
                w.show_campaigns_page()
                w.refresh_all()
            else:
                w.new_campaign()
        w.p_campaigns.read_ahead()
    QTimer.singleShot(0, start)
    sys.exit(app.exec())
