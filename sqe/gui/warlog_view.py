"""WARLOGLOOK (XO 2026-12-09: "Can we also make the war log look similar to the theater wide reports?"): the War Log page as HTML, laid out like the after-action report.

One heading per turn ("Day 2, 04:00"), newest turn first; inside a turn the lines keep their written order, so a turn reads top to bottom like a report:
* Your sortie: your own sortie's lines (tag "you").
* the packages: each result line bold in the report's colours (green succeeded, amber scrubbed or turned back, red failed), its detail lines as bullets under it.
* Overnight: the "Overnight: " lines, under their own small heading.
* Also this turn: everything else (replacements, runway open / cut, moves, story beats).
The stamps leave the lines (the heading carries them). Old saves have no tags: a line shaped like a result line (it ends with ":" or its verdict after ": " is in capitals)
is bold in the text colour, never a result colour, and the lines after it are its bullets; the rest are plain lines.
"""
from __future__ import annotations
import html
import re
from ..state import log_parts
from . import theme

# An old save's result line: "Standoff DEAD: destroy X Site:" or "Intercept a raid on X: RAID GOT THROUGH" / "...: HELD - the radars ...".
_OLD_HEADLINE_RE = re.compile(r"(:$)|(: [A-Z][A-Z ,'\-]{3,}( - .*)?$)")
# old saves: these lines are news, never a package's detail
_NEWS_STARTS = ("You stood down", "Campaign '", "VICTORY", "DEFEAT")
OUTCOME_COLOURS = {"good": theme.GREEN, "bad": theme.RED, "held": theme.AMBER}


def _turn_label(stamp: str) -> str:
    """"[Day 2, 04:00]" -> "Day 2, 04:00"."""
    return stamp.strip("[]")


def _group_by_turn(entries: list) -> list:
    """[(label, [(tag, text), ...]), ...] in written order, one group per run of lines with the same stamp."""
    groups = []
    for entry in entries:
        stamp, tag, text = log_parts(entry)
        label = _turn_label(stamp)
        if not groups or groups[-1][0] != label:
            groups.append((label, []))
        groups[-1][1].append((tag, text))
    return groups


def _split_turn(lines: list) -> tuple:
    """One turn's (tag, text) lines -> (your sortie lines, packages [(outcome, headline, [details])], overnight lines, other lines).
    outcome: "good" / "bad" / "held", or "" for an old save's result line (shown in the text colour)."""
    tagged = False
    for tag, _text in lines:
        if tag:
            tagged = True
            break
    yours = []
    packages = []
    overnight = []
    other = []
    current = None
    for tag, text in lines:
        if text.startswith("Overnight: "):
            overnight.append(text[len("Overnight: "):])
            current = None
            continue
        if tag == "you":
            yours.append(text)
            current = None
            continue
        if tag in OUTCOME_COLOURS:
            current = (tag, text, [])
            packages.append(current)
            continue
        if tag == "d":
            if current is None:
                other.append(text)
            else:
                current[2].append(text)
            continue
        if tagged:
            # a turn written with tags: an untagged line is news
            other.append(text)
            current = None
            continue
        # an old save: find the result lines by their shape
        if text.startswith(_NEWS_STARTS):
            other.append(text)
            current = None
        elif _OLD_HEADLINE_RE.search(text):
            current = ("", text, [])
            packages.append(current)
        elif current is not None:
            current[2].append(text)
        else:
            other.append(text)
    return yours, packages, overnight, other


def _bullets(lines: list) -> str:
    """S133's bullet look: the bullet carries the indent, a wrapped line stays under its own bullet."""
    if not lines:
        return ""
    items = []
    for line in lines:
        items.append(f"<li style='margin:0 0 0 -30px;'>{html.escape(line.strip())}</li>")
    return "<ul style='margin-top:2px;margin-bottom:0'>" + "".join(items) + "</ul>"


def _small_heading(text: str) -> str:
    return f"<p style='margin:8px 0 2px 0; color:{theme.DIM}; font-weight:600;'>{html.escape(text)}</p>"


def _plain_lines(lines: list) -> str:
    parts = []
    for line in lines:
        parts.append(f"<p style='margin:0'>{html.escape(line.strip())}</p>")
    return "".join(parts)


def war_log_html(entries: list) -> str:
    """The War Log as HTML: `entries` = the log lines (oldest first, as the state keeps them)."""
    parts = []
    for label, lines in reversed(_group_by_turn(entries)):
        yours, packages, overnight, other = _split_turn(lines)
        if label:
            parts.append(f"<h3 style='margin-bottom:2px'>{html.escape(label)}</h3>")
        if yours:
            parts.append(_small_heading("Your sortie"))
            parts.append(_plain_lines(yours))
        for outcome, headline, details in packages:
            colour = OUTCOME_COLOURS.get(outcome, theme.TEXT)
            parts.append(f"<p style='margin:6px 0 0 0'><b style='color:{colour}'>{html.escape(headline.strip())}</b></p>{_bullets(details)}")
        if overnight:
            parts.append(_small_heading("Overnight"))
            parts.append(_plain_lines(overnight))
        if other:
            # a turn with nothing else needs no heading over its lines
            if yours or packages or overnight:
                parts.append(_small_heading("Also this turn"))
            parts.append(_plain_lines(other))
    return "".join(parts)
