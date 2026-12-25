"""Render an HTMLReporter as one self-contained HTML page (inline CSS and JS, no network).

Everything is rendered server-side, so the page reads fine with JavaScript off;
the script only adds search, filters, sorting, folding and copy buttons.
"""
from __future__ import annotations

import builtins
import datetime as _dt
import html
import io
import itertools
import json
import keyword
import os
import re
import time
import tokenize
from bisect import bisect_right
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import tracebacks
from ._version import __version__

_ASSETS = Path(__file__).resolve().parent / "assets"
THEMES = ("light", "dark", "auto")
_STATUS = {  # icon and label in the header; colour and drawing of the browser tab's icon
    "success": ("✓", "Succeeded in {}", "0b8a24", "M4.5 8.5 7 11l4.5-5.5"),
    "completed": ("✓", "Completed in {}", "0b8a24", "M4.5 8.5 7 11l4.5-5.5"),
    "failed": ("✗", "Failed after {}", "dc3c3d", "m5 5 6 6m0-6-6 6"),
    "interrupted": ("■", "Interrupted after {}", "c97a00", "M6 5v6m4-6v6"),
    "unfinished": ("…", "Unfinished", "c97a00", "M4 8h0m4 0h0m4 0h0"),
}
_FILTER = {"DEBUG": "debug", "INFO": "info", "SUCCESS": "success",
           "WARNING": "warning", "ERROR": "error", "CRITICAL": "error"}
_COPY = '<button type="button" class="btn copy" hidden>Copy</button>'
# In a traceback that the program printed itself: the lines with a place, and the one with the error.
_PRINTED = re.compile(r'(\s*File ")(.+?)(", line )(\d+)((?:, in .*)?)$'
                      r'|((?:\w+\.)*\w*(?:Error|Exception|Interrupt|Warning))((?:: .*)?)$')
# ANSI colour/cursor sequences and control characters HTML can't contain.
_JUNK = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[@-Z\\-_]|[\x00-\x08\x0b-\x1f\x7f]")


def esc(value: Any) -> str:
    return html.escape(_JUNK.sub("", str(value)), quote=True)


@lru_cache(maxsize=None)
def _asset(name: str) -> str:
    return (_ASSETS / name).read_text(encoding="utf-8")


def fmt_offset(seconds: float) -> str:
    """Time since the run started, e.g. ``+0:07.3`` or ``+1:02:03.0``."""
    tenths = max(0, int(round(seconds * 10)))
    minutes, rem = divmod(tenths, 600)
    hours, minutes = divmod(minutes, 60)
    sec = f"{rem // 10:02d}.{rem % 10}"
    return f"+{hours}:{minutes:02d}:{sec}" if hours else f"+{minutes}:{sec}"


def fmt_duration(seconds: float) -> str:
    if seconds < 0.001:
        return "< 1 ms"
    if seconds < 1:
        return f"{seconds * 1000:.0f} ms"
    if seconds < 60:
        return f"{seconds:.1f} s"
    minutes, sec = divmod(int(round(seconds)), 60)
    if minutes < 60:
        return f"{minutes} min {sec:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def _plural(n: int, word: str) -> str:
    return f"{n:,} {word}{'' if n == 1 else 's'}"


# -- Python syntax highlighting (stdlib tokenize, no JavaScript needed) --------

_PY_LANGS = {"python", "py", "python3", "py3"}
_PY_BUILTINS = frozenset(dir(builtins))
_NOT_PYTHON = (tokenize.TokenError, SyntaxError, ValueError)  # what tokenize raises, depending on Python's version
_SKIP_TOKENS = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}


def _token_class(tok: tokenize.TokenInfo, prev: Optional[tokenize.TokenInfo]) -> Optional[str]:
    if tok.type == tokenize.COMMENT:
        return "tk-c"
    if tok.type == tokenize.STRING or tokenize.tok_name.get(tok.type, "").startswith("FSTRING"):
        return "tk-s"
    if tok.type == tokenize.NUMBER:
        return "tk-n"
    if tok.type == tokenize.NAME:
        if keyword.iskeyword(tok.string):
            return "tk-k"
        if prev is not None and prev.type == tokenize.NAME and prev.string in ("def", "class"):
            return "tk-f"
        if prev is not None and prev.string == "@":
            return "tk-d"
        if tok.string in _PY_BUILTINS:
            return "tk-b"
    return None


def highlight(code: str, language: str) -> str:
    """Escaped *code*, with ``<span class="tk-*">`` around Python tokens."""
    if (language or "").lower() not in _PY_LANGS:
        return esc(code)
    try:
        return _highlight_python(code)
    except _NOT_PYTHON:
        return esc(code)


@lru_cache(maxsize=2000)
def highlight_line(line: str) -> str:
    """The same for one line of Python, which is often only part of a statement."""
    code = line.lstrip()
    return line[:len(line) - len(code)] + _highlight_python(code, whole=False)


def _highlight_python(src: str, whole: bool = True) -> str:
    starts = [0]
    for line in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    out: List[str] = []
    pos = 0
    prev = None
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type in _SKIP_TOKENS:
                continue
            cls = _token_class(tok, prev)
            prev = tok
            if cls is None:
                continue
            start = starts[tok.start[0] - 1] + tok.start[1]
            end = starts[tok.end[0] - 1] + tok.end[1]
            if start < pos or end < start:
                continue
            out.append(esc(src[pos:start]))
            out.append(f'<span class="{cls}">{esc(src[start:end])}</span>')
            pos = end
    except _NOT_PYTHON:
        if whole:
            raise
    out.append(esc(src[pos:]))
    return "".join(out)


def meta_text(value: Any) -> str:
    """A metadata value as the report shows it: JSON for containers, shortened when long."""
    try:
        text = json.dumps(value, default=str, ensure_ascii=False) if isinstance(value, (dict, list, tuple)) else str(value)
    except Exception:
        try:
            text = repr(value)
        except Exception:
            text = f"<{type(value).__name__}>"
    return text if len(text) <= 500 else text[:500] + "…"


# -- page --------------------------------------------------------------------

CONSOLE_END = "</pre></div>"
SECTION_END = "</div></details>\n"


class Page:
    """Renders one report. ``partial.py`` uses the pieces to write an *unfinished* one as the program runs."""

    def __init__(self, rep, unfinished: bool = False):
        self.rep = rep
        self.unfinished = unfinished
        self._bottom = (0, "")
        try:
            self.folder = (rep.run_info or {}).get("cwd") or os.getcwd()
        except OSError:  # it was deleted
            self.folder = ""
        self.t0 = self.t1 = rep._t0
        self.entries = [] if unfinished else rep._snapshot()
        if self.entries:
            self.t1 = max(self.t0 + rep.duration, self.entries[-1]["ts"])
        self.timed = self.t1 - self.t0 >= 1  # in a shorter run, nobody wonders where the time went
        self.ids: Dict[int, str] = {}
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.marks: List[Tuple[float, str, str]] = []  # (time, "error" or "warning", entry id)
        self.counts = {"table": 0, "plot": 0, "lines": 0}
        self.charts = False
        self.sections: List[Dict[str, Any]] = []

    def html(self) -> str:
        content = self.content()  # first: it fills in the counts the header needs
        return self.top() + content + self.bottom()

    def top(self) -> str:
        """The page up to where the entries start."""
        status = "unfinished" if self.unfinished else self.rep.status
        header = self.header(status)
        toc = self.toc()
        theme = self.rep.theme if self.rep.theme in THEMES else "light"
        title, mark, script = esc(self.rep.title), "", ""
        if self.unfinished:  # the end of the page is written again and again, so the script goes first
            title, mark = f"{title} (unfinished)", " data-unfinished"
            script = ('<script>\ndocument.addEventListener("DOMContentLoaded", function () {\n'
                      f"{_asset('unfinished.js')}{_asset('report.js')}{_asset('charts.js')}}});\n</script>\n")
        return (
            "<!DOCTYPE html>\n"
            f'<html lang="en" class="no-js" data-theme="{theme}"{mark}>\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="generator" content="html_report {__version__}">\n'
            f"<title>{title}</title>\n{self.tab_icon(status)}<style>\n{_asset('report.css')}</style>\n{script}</head>\n<body>\n"
            f'<div class="layout{" has-toc" if toc else ""}">\n{toc}<main id="top">\n{header}{self.toolbar()}'
            '<div class="content">\n'
        )

    def bottom(self) -> str:
        """The rest of the page after the last entry."""
        now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (f"</div>\n<footer>Generated {now} by html_report {__version__}</footer>\n</main>\n</div>\n"
                f"<script>\n{_asset('report.js')}{_asset('charts.js') if self.charts else ''}</script>\n</body>\n</html>\n")

    def unfinished_bottom(self) -> str:
        """The same for an unfinished page. This is written after every entry, so it has to be quick."""
        second = int(time.time())
        if second != self._bottom[0]:
            now = _dt.datetime.fromtimestamp(second)
            self._bottom = second, (
                f"</div>\n<footer>Recorded up to {now:%Y-%m-%d %H:%M:%S}, {fmt_duration(max(0, second - self.t0))} "
                f"into the run, by html_report {__version__}</footer>\n</main>\n</div>\n</body>\n</html>\n")
        return self._bottom[1]

    # -- header / chrome --

    @staticmethod
    def tab_icon(status: str) -> str:
        """An icon for the browser tab, so that a failed run stands out among several open reports."""
        _, _, colour, path = _STATUS[status]
        return ("<link rel=\"icon\" href=\"data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'>"
                f"<rect width='16' height='16' rx='4' fill='%23{colour}'/><path d='{path}' fill='none' stroke='white' "
                "stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/></svg>\">\n")

    def header(self, status: str) -> str:
        rep = self.rep
        info = rep.run_info or {}
        icon, label = _STATUS[status][:2]
        parts = [f'<header class="hdr">\n<div class="hdr-top"><h1>{esc(rep.title)}</h1>'
                 f'<span class="status st-{status}">{icon} {esc(label.format(fmt_duration(rep.duration)))}</span></div>\n']
        if info.get("command"):
            parts.append(f'<p class="cmd" title="Command"><code>{esc(info["command"])}</code></p>\n')
        fatal = rep._fatal
        if self.unfinished:
            parts.append('<p class="unfinished">This copy was written while the program was running. If the program '
                         "has stopped, it was killed before it could save its report, and this is everything it "
                         "had recorded.</p>\n")
        elif fatal is not None:
            target = self.ids.get(id(fatal), "")
            where = f" at {self._place(fatal['location'])}" if fatal.get("location") else ""
            message = f': {esc(fatal["message"])}' if fatal.get("message") else ""
            parts.append(f'<p class="fail"><a href="#{target}">{esc(fatal["exc_type"])}{message}</a>{where}</p>\n')
        elif rep.exit_code:
            parts.append(f'<p class="fail">Exited with code {int(rep.exit_code)}</p>\n')

        parts += [self.chips(), self.timeline()]
        facts = [("Started", esc(rep.start_time.strftime("%Y-%m-%d %H:%M:%S")))]
        if info:
            facts.append(("Python", f'<span title="{esc(info.get("executable", ""))}">{esc(info.get("python", ""))}</span>'))
            host = " · ".join(x for x in (info.get("host"), info.get("platform")) if x)
            if host:
                facts.append(("Host", esc(host)))
            probe = info.get("git")
            git = None if probe is None else probe.info if self.unfinished else probe.result()
            if git:
                text = f'{git["branch"]} @ {git["commit"]}' if git.get("branch") else git["commit"]
                if git.get("dirty"):
                    text += " (uncommitted changes)"
                facts.append(("Git", f"<code>{esc(text)}</code>"))
            if info.get("cwd"):
                facts.append(("Directory", f'<code>{esc(info["cwd"])}</code>'))
        parts.append('<dl class="facts">' + "".join(
            f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in facts) + "</dl>\n")
        parts.append("</header>\n")
        return "".join(parts)

    def chips(self) -> str:
        chips = []
        if self.errors:
            chips.append(f'<a class="chip err" href="#{self.errors[0]}">{_plural(len(self.errors), "error")}</a>')
        if self.warnings:
            chips.append(f'<a class="chip warn" href="#{self.warnings[0]}">{_plural(len(self.warnings), "warning")}</a>')
        if self.sections:
            chips.append(f'<span class="chip">{_plural(len(self.sections), "section")}</span>')
        if self.counts["table"]:
            chips.append(f'<span class="chip">{_plural(self.counts["table"], "table")}</span>')
        if self.counts["plot"]:
            chips.append(f'<span class="chip">{_plural(self.counts["plot"], "plot")}</span>')
        if self.counts["lines"]:
            chips.append(f'<span class="chip">{_plural(self.counts["lines"], "line")} of output</span>')
        return f'<div class="chips">{"".join(chips)}</div>\n' if chips else ""

    def timeline(self) -> str:
        """Where the time went: a block for each section, with the warnings and errors marked above."""
        total = self.t1 - self.t0
        if not self.timed or not self.sections:
            return ""
        blocks: List[Dict[str, Any]] = []
        lead = self.sections[0]["start"] - self.t0
        if lead >= total / 100:
            blocks.append({"start": self.t0, "end": self.t0 + lead, "sections": []})
        for sec in self.sections:
            last = blocks[-1] if blocks else None
            if last and last["sections"] and sec["end"] - last["start"] < total / 100:
                last["end"] = sec["end"]  # neighbours too short to see share a block
                last["sections"].append(sec)
            else:
                blocks.append({"start": sec["start"], "end": sec["end"], "sections": [sec]})
        if len(blocks) < 2:
            return ""

        # A block too short to see is drawn a little wider, and the others give way.
        widths = [max(0.5, (block["end"] - block["start"]) / total * 100) for block in blocks]
        left = 0.0
        for block, width in zip(blocks, widths):
            block["left"], block["width"] = left, width / sum(widths) * 100
            left += block["width"]
        starts = [block["start"] for block in blocks]

        def place(ts: float) -> float:
            block = blocks[max(0, bisect_right(starts, ts) - 1)]
            inside = (ts - block["start"]) / ((block["end"] - block["start"]) or 1)
            return block["left"] + min(1.0, max(0.0, inside)) * block["width"]

        out = ['<nav class="tl" aria-label="Timeline">']
        # Marks that would overlap are drawn as one, for the worst of them.
        marks: List[Dict[str, Any]] = []
        for ts, kind, eid in sorted(self.marks):
            if not marks or place(ts) - place(marks[-1]["ts"]) >= 1.6:
                marks.append({"ts": ts, "error": [], "warning": []})
            marks[-1][kind].append(eid)
        for mark in marks:
            kind = "error" if mark["error"] else "warning"
            what = ", ".join(_plural(len(mark[k]), k) for k in ("error", "warning") if mark[k])
            at = place(mark["ts"])
            out.append(f'<a class="mk {kind}{" r" if at >= 50 else ""}" href="#{mark[kind][0]}" style="left:{at:.2f}%">'
                       f'<span class="tip"><b>{what}</b> at {fmt_offset(mark["ts"] - self.t0)}</span></a>')
        for block in blocks:
            left, width, inside = block["left"], block["width"], block["sections"]
            seconds = block["end"] - block["start"]
            took = esc(fmt_duration(seconds))
            if len(inside) == 1:
                name = esc(inside[0]["title"])
            else:
                name = _plural(len(inside), "section") if inside else "Before the first section"
            side = " r" if left + width / 2 >= 50 else ""
            out.append(f'<a class="tl-b{side}{"" if inside else " lead"}" href="#{inside[0]["id"] if inside else "top"}" '
                       f'style="left:{left:.2f}%;width:{width:.2f}%"><i></i>'
                       f'<span class="tl-n" aria-hidden="true"><span>{name}</span><span>{took}</span></span>'
                       f'<span class="tip"><b>{name}</b> {took}, {seconds / total:.0%} of the run</span></a>')
        return "".join(out) + "</nav>\n"

    def toolbar(self) -> str:
        return ('<div class="bar" role="toolbar" aria-label="Report controls">'
                '<input id="q" type="search" placeholder="Search the report…" aria-label="Search the report" autocomplete="off">'
                '<span id="hits" class="hits" aria-live="polite"></span>'
                '<div id="filters" class="filters" role="group" aria-label="Show or hide"></div>'
                '<button type="button" id="fold-btn">Collapse all</button>'
                '<button type="button" id="theme-btn" title="Switch between light and dark">Dark mode</button>'
                "</div>\n")

    def toc(self) -> str:
        if not self.sections:
            return ""
        items = ['<li><a href="#top"><span class="nm">Overview</span></a></li>']
        for sec in self.sections:
            badges = ""
            if sec["errors"]:
                badges += f'<span class="badge err" title="{_plural(sec["errors"], "error")}">{sec["errors"]}</span>'
            if sec["warnings"]:
                badges += f'<span class="badge warn" title="{_plural(sec["warnings"], "warning")}">{sec["warnings"]}</span>'
            took = f'<span class="dur">{esc(fmt_duration(sec["end"] - sec["start"]))}</span>' if self.timed else ""
            items.append(f'<li><a href="#{sec["id"]}"><span class="nm">{esc(sec["title"])}</span>{badges}{took}</a></li>')
        return ('<details class="toc" open><summary title="Show or hide the sections"><span>Sections</span></summary>'
                f'<nav aria-label="Sections"><ol>{"".join(items)}</ol></nav></details>\n')

    # -- body --

    def content(self) -> str:
        out: List[str] = []
        section: Optional[Dict[str, Any]] = None
        body: List[str] = []

        def close_section(end: float):
            if section is not None:
                section["end"] = max(end, section["start"])
                inner = "".join(body) or '<p class="empty">Nothing was recorded in this section.</p>'
                seconds = section["end"] - section["start"] if self.timed else None
                out.append(self.section_start(section["entry"], section["index"], seconds) + inner + SECTION_END)

        for i, entry in enumerate(self.entries):
            eid = f"e{i}"
            self.ids[id(entry)] = eid
            if entry["type"] == "section":
                close_section(entry["ts"])
                body = []
                section = {"id": f"s{i}", "title": entry["title"], "start": entry["ts"], "errors": 0, "warnings": 0,
                           "entry": entry, "index": i}
                self.sections.append(section)
                continue
            fragment = self.fragment(entry, i)
            severity = self._severity(entry)
            if severity == "error":
                self.errors.append(eid)
            elif severity == "warning":
                self.warnings.append(eid)
            if severity:
                self.marks.append((entry["ts"], severity, eid))
                if section is not None:
                    section[severity + "s"] += 1
            (body if section is not None else out).append(fragment)
        close_section(self.t1)
        if not self.entries:
            out.append('<p class="empty">Nothing was captured.</p>\n')
        return "".join(out)

    def fragment(self, entry, i: int) -> str:
        """Entry number *i* (anything but a section) as HTML."""
        return getattr(self, "_" + entry["type"])(entry, f"e{i}") + "\n"

    def section_start(self, entry, i: int, seconds: Optional[float] = None) -> str:
        took = "" if seconds is None else f'<span class="dur" title="How long it took">{esc(fmt_duration(seconds))}</span>'
        return (f'<details class="sec" id="s{i}" open><summary><h2>{esc(entry["title"])}</h2>{took}'
                f'{self._time(entry)}</summary><div class="sec-body">\n')

    @staticmethod
    def _severity(entry) -> Optional[str]:
        if entry.get("type") == "exception":
            return "error"
        if entry.get("type") == "log":
            level = _FILTER.get(str(entry.get("level", "")).upper())
            return level if level in ("error", "warning") else None
        return None

    def _place(self, location: str) -> str:
        """A place in the code ("file:line"), by its short name. The full path shows when pointed at."""
        path, _, line = location.rpartition(":")
        return f'<span class="at" title="{esc(location)}">{esc(tracebacks.short_path(path, self.folder))}:{esc(line)}</span>'

    def _time(self, entry) -> str:
        when = entry["timestamp"][:23].replace("T", " ")  # to the millisecond
        return f'<span class="t" title="{when}">{fmt_offset(entry["ts"] - self.t0)}</span>'

    def _log(self, e, eid) -> str:
        level = str(e.get("level", "INFO")).upper()
        kind = _FILTER.get(level, "info")
        extra = ""
        if e.get("logger"):
            extra += f'<span class="src">{esc(e["logger"])}</span>'
        if e.get("location"):
            line = f'<code>{highlight_line(e["line"])}</code>' if e.get("line") else ""
            extra += f'<div class="from">{self._place(e["location"])}{line}</div>'
        meta = e.get("metadata") or {}
        if meta:
            extra += '<dl class="meta">' + "".join(
                f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in meta.items()) + "</dl>"
        if e.get("traceback"):
            said = "Traceback"
            if e.get("errors"):
                error = e["errors"][0]
                if e["message"] != f'{error["type"].rpartition(".")[2]}: {error["message"]}':
                    said = self._error(error)
            extra += f'<details class="why"><summary>{said}</summary>{_COPY}{self._traceback(e)}</details>'
        return (f'<div class="entry log lv-{kind}" id="{eid}" data-f="{kind}">{self._time(e)}'
                f'<span class="lv">{esc(level)}</span><div class="msg"><span class="mt">{esc(e.get("message", ""))}</span>'
                f"{extra}</div></div>")

    def _console(self, e, eid) -> str:
        lines, tail, omitted = e["lines"], e["tail"] or (), e["omitted"]
        self.counts["lines"] += len(lines) + len(tail) + omitted
        out = [self.console_start(eid)]
        label = None
        for line in lines:
            html_, label = self.console_line(line, label)
            out.append(html_)
        if omitted:
            out.append(self.console_gap(omitted))
        for line in tail:
            html_, label = self.console_line(line, label)
            out.append(html_)
        out.append(CONSOLE_END)
        return "".join(out)

    @staticmethod
    def console_start(eid: str) -> str:
        return f'<div class="entry console" id="{eid}" data-f="console"><pre class="con">'

    def console_line(self, line, last: Optional[str]) -> Tuple[str, str]:
        """One line and its time label, which is only shown where it differs from the *last* one."""
        ts, stream, text = line
        label = fmt_offset(ts - self.t0)
        shown = label if label != last else ""
        if stream != "err":
            return f'<span class="ln"><span class="g">{shown}</span>{esc(text)}</span>', label
        found = _PRINTED.match(text)
        if found is None:
            text = esc(text)
        elif found.group(6):
            text = f"<b>{esc(found.group(6))}</b>{esc(found.group(7))}"
        else:
            before, path, middle, number, after = map(esc, found.group(1, 2, 3, 4, 5))
            text = f"{before}{path}{middle}<b>{number}</b>{after}"
        return f'<span class="ln err"><span class="g">{shown}</span>{text}</span>', label

    @staticmethod
    def console_gap(omitted: int) -> str:
        return f'<span class="ln skip"><span class="g"></span>… {omitted:,} lines omitted …</span>'

    def _table(self, e, eid) -> str:
        self.counts["table"] += 1
        columns, rows = e["columns"], e["rows"]
        if e["figures"]:
            figures = "".join(f"<div><dt>{esc(key[0])}</dt><dd>{esc(value[0])}</dd></div>" for key, value in rows)
            return (f'<div class="entry block table" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>{self._time(e)}</div>'
                    f'<dl class="figs">{figures}</dl></div>')
        index_columns, total = e.get("index_columns", 0), e.get("total_rows", len(rows))
        numeric = [j >= index_columns and any(row[j][1] is not None for row in rows)
                   and all(row[j][1] is not None or not row[j][0] for row in rows) for j in range(len(columns))]
        num_class = ' class="num"'
        head = "".join(f'<th scope="col"{num_class if numeric[j] else ""}>{esc(c)}</th>'
                       for j, c in enumerate(columns))
        body = []
        for row in rows:
            cells = []
            for j, (text, num) in enumerate(row):
                value = f' data-v="{num!r}"' if num is not None else ""
                if j < index_columns:
                    cells.append(f'<th scope="row"{value}>{esc(text)}</th>')
                else:
                    cells.append(f'<td{num_class if numeric[j] else ""}{value}>{esc(text)}</td>')
            body.append("<tr>" + "".join(cells) + "</tr>")
        size = f"{_plural(total, 'row')} × {_plural(len(columns) - index_columns, 'column')}"
        note = ""
        if len(rows) < total:
            note = f'<p class="note">Showing the first {len(rows):,} of {total:,} rows.</p>'
        table = (f'<div class="tw" tabindex="0"><table class="data-table"><thead><tr>{head}</tr></thead>'
                 f'<tbody>{"".join(body)}</tbody></table></div>' if columns else '<p class="note">Empty table.</p>')
        return (f'<div class="entry block table" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>'
                f'<span class="dim">{size}</span>{self._time(e)}</div>{table}{note}</div>')

    def _plot(self, e, eid) -> str:
        self.counts["plot"] += 1
        shown = e.get("chart")
        if shown:
            self.charts = True
        else:
            shown = (f'<img class="plot-image" src="data:{esc(e.get("mime", "image/png"))};base64,{e["data"]}" '
                     f'alt="{esc(e["title"])}">')
        return (f'<figure class="entry block plot" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>'
                f"{self._time(e)}</div>{shown}</figure>")

    def _code(self, e, eid) -> str:
        language = e.get("language") or ""
        return (f'<div class="entry block code" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>'
                f'<span class="dim">{esc(language)}</span>{self._time(e)}'
                f"{_COPY}</div>"
                f'<pre class="src-code"><code class="language-{esc(language)}">{highlight(e["content"], language)}</code></pre></div>')

    def _exception(self, e, eid) -> str:
        if e.get("fatal"):
            label = "Uncaught exception"
        elif e.get("thread"):
            label = f'Exception in thread {e["thread"]}'
        else:
            label = "Exception"
        error = e["errors"][0] if e.get("errors") else {"type": e["exc_type"], "message": e["message"]}
        return (f'<div class="entry exc" id="{eid}" data-f="error"><div class="exc-h">{self._time(e)}'
                f'<span class="lv">{esc(label)}</span>{_COPY}</div>'
                f'<p class="exc-title">{self._error(error)}</p>{self._traceback(e)}</div>')

    # -- tracebacks --

    @staticmethod
    def _error(error) -> str:
        return f'<b>{esc(error["type"])}</b>' + (f': {esc(error["message"])}' if error["message"] else "")

    def _traceback(self, e) -> str:
        """The steps that led to the error, then the errors behind it, then the text as Python prints it."""
        plain = f'<pre class="tb">{esc(e["traceback"])}</pre>'
        if not e.get("errors"):
            return plain
        out = []
        for error in e["errors"]:
            if error["how"]:
                how = "Caused by" if error["how"] == "cause" else "While handling"
                out.append(f'<p class="led">{how} {self._error(error)}</p>')
            own = any(not step.get("package") for step in error["steps"])
            for package, steps in itertools.groupby(error["steps"], key=lambda step: bool(step.get("package"))):
                steps = list(steps)
                shown = "".join(map(self._step, steps))
                if package and own:  # somebody else's code: one line, unless asked for
                    names = list(dict.fromkeys(step["package"] for step in steps))
                    where = ", ".join(names[:-1]) + (" and " if names[1:] else "") + names[-1]
                    shown = f'<details><summary>{_plural(len(steps), "step")} in {esc(where)}</summary>{shown}</details>'
                out.append(shown)
        return f'<div class="steps">{"".join(out)}</div><details><summary>As plain text</summary>{plain}</details>'

    def _step(self, step) -> str:
        if "left_out" in step:
            return f'<p class="led">… {step["left_out"]:,} more steps …</p>'
        lines = []
        for number, text, failed in step["code"]:
            part = ""
            if failed and step["part"]:
                start, end = step["part"]
                part = f'<u style="left:{start}ch;width:{end - start}ch"></u>'
            lines.append(f'<span class="cl{" hit" if failed else ""}"><i>{number}</i><span>{highlight_line(text)}{part}</span></span>')
        place = self._place(f"{step['file']}:{step['line']}")
        func = f' in <code>{esc(step["func"])}</code>' if step["func"] else ""
        times = f', {step["times"]:,} times in a row' if step["times"] > 1 else ""
        code = f'<pre>{"".join(lines)}</pre>' if lines else ""
        return f'<div class="step"><p>{place}{func}{times}</p>{code}</div>'


def render(rep) -> str:
    return Page(rep).html()
