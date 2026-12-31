"""Dark, flat, modern look. One stylesheet, one palette."""
BG, PANEL, CARD, BORDER = "#0e1319", "#151c25", "#1b2430", "#2a3644"
TEXT, DIM = "#e6edf3", "#8b9bb0"
BLUE, RED, GREEN, AMBER = "#3ea6ff", "#ff5d6c", "#3ddc97", "#ffb454"

# Font sizes are in points (0.75 pt = 1 px at Windows' 96 dpi, so the same size on screen): with pixel sizes Qt's windows11 style printed
# "QFont::setPointSize: Point size <= 0" warnings on spin boxes and combo box lists. Keep new sizes in pt.
QSS = f"""
* {{ font-family: 'Segoe UI', 'Inter', 'Helvetica Neue', Arial, sans-serif; font-size: 9.75pt; color: {TEXT}; }}
QMainWindow, QDialog, QWidget#root {{ background: {BG}; }}
QFrame#sidebar {{ background: {PANEL}; border-right: 1px solid {BORDER}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
QFrame#rule {{ background: {BORDER}; border: none; }}
QLabel#title {{ font-size: 16.5pt; font-weight: 700; }}
QLabel#h2 {{ font-size: 11.25pt; font-weight: 600; }}
QLabel#dim, QLabel#small {{ color: {DIM}; }}
QLabel#head {{ color: {DIM}; font-weight: 700; }}      /* v0.41.216 (XO): the box headings on the Overview */
QLabel#big {{ font-size: 19.5pt; font-weight: 700; }}
QFrame#hero {{ background: #16263a; border: 1px solid {BLUE}; border-radius: 12px; }}      /* OVERVIEW-CLEAN: the tasking card, the first thing to read on the Overview */
QLabel#heroline {{ font-size: 24pt; font-weight: 700; }}      /* not "hero": a QLabel is a QFrame and would take the card's border */
QLabel#cell {{ font-size: 13.5pt; font-weight: 600; }}      /* OVERVIEW-CLEAN: the values of the compact strip under the tasking card */
QLabel#figure {{ font-size: 12pt; font-weight: 600; }}
QPushButton#link {{ background: transparent; border: none; color: {BLUE}; padding: 2px 0; text-align: left; }}
QPushButton#link:hover {{ color: #62b8ff; text-decoration: underline; }}
QLabel#pill {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 3px 10px; color: {DIM}; }}
QPushButton {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 14px; }}
QPushButton:hover {{ border-color: {BLUE}; }}
QPushButton:disabled {{ color: #566275; border-color: #222c38; }}
QPushButton#nav {{ background: transparent; border: none; text-align: left; padding: 11px 16px; color: {DIM}; font-size: 10.5pt; border-radius: 8px; }}
QPushButton#nav[tight="true"] {{ padding: 4px 16px; }}
QPushButton#nav:hover {{ background: {CARD}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {CARD}; color: {TEXT}; border-left: 3px solid {BLUE}; }}
QPushButton#primary {{ background: {BLUE}; color: #04101c; border: none; font-weight: 700; font-size: 12pt; padding: 14px 26px; }}
QPushButton#primary:hover {{ background: #62b8ff; }}
QPushButton#primary:disabled {{ background: #26425a; color: #6c8196; }}
QPushButton#fly {{ background: {BLUE}; color: #04101c; border: none; font-weight: 800; padding: 6px 20px; border-radius: 6px; }}
QPushButton#fly:hover {{ background: #62b8ff; }}
QPushButton#danger {{ border-color: {RED}; color: {RED}; }}
QPushButton#good {{ background: {GREEN}; color: #04140c; border: none; font-weight: 700; }}
QPushButton#good:disabled {{ background: #1f4a39; color: #5f8a79; }}
QListWidget, QTableWidget, QTextEdit, QTextBrowser, QLineEdit, QComboBox, QSpinBox {{
    background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px; selection-background-color: #22476b; }}
QSpinBox QLineEdit {{ background: transparent; border: none; padding: 0; margin: 0; }}
QSpinBox#flatspin::up-button, QSpinBox#flatspin::down-button {{ width: 0px; border: none; margin: 0; padding: 0; }}
QToolButton#step {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 8px; min-width: 34px; min-height: 30px; font-size: 12pt; font-weight: 700; color: {TEXT}; }}
QToolButton#step:hover {{ background: {CARD}; border-color: {BLUE}; }}
QToolButton#step:pressed {{ background: #22476b; }}
QListWidget::item {{ padding: 10px; border-radius: 8px; }}
QListWidget::item:selected {{ background: #1f3a55; border: 1px solid {BLUE}; }}
QListWidget::item:hover {{ background: {CARD}; }}
QHeaderView::section {{ background: {CARD}; color: {DIM}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px; font-weight: 600; }}
QTableWidget {{ gridline-color: {BORDER}; }}
QFrame#intel {{ background: #3a1a22; border: 1px solid {RED}; border-radius: 12px; }}      /* S115: the intelligence banner of a staged carrier raid (mockup A); XO restyles */
QLabel#intelchip {{ background: {RED}; color: #2a0a10; border-radius: 23px; font-size: 18pt; font-weight: 800; }}
QLabel#intelhead {{ color: #ff9aa5; font-size: 8.25pt; font-weight: 800; letter-spacing: 1px; background: transparent; }}
QLabel#inteltext {{ font-size: 12pt; font-weight: 600; background: transparent; }}
QLabel#intelsub {{ color: #f1c4cb; background: transparent; }}
QProgressBar {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 6px; text-align: center; height: 14px; color: {TEXT}; }}
QProgressBar::chunk {{ background: {BLUE}; border-radius: 5px; }}
QMenuBar {{ background: {PANEL}; }} QMenuBar::item:selected, QMenu::item:selected {{ background: #22476b; }}
QMenu {{ background: {PANEL}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 36px 6px 22px; margin: 1px 2px; border-radius: 3px; }}
QMenu::item:disabled {{ color: #6b7a8c; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 10px; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 8px; }}
QTabBar::tab {{ background: {PANEL}; padding: 8px 16px; border-top-left-radius: 8px; border-top-right-radius: 8px; color: {DIM}; }}
QTabBar::tab:selected {{ background: {CARD}; color: {TEXT}; }}
QScrollBar:vertical {{ background: {PANEL}; width: 10px; }} QScrollBar::handle:vertical {{ background: {BORDER}; border-radius: 5px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: {PANEL}; height: 10px; }} QScrollBar::handle:horizontal {{ background: {BORDER}; border-radius: 5px; }}
"""
