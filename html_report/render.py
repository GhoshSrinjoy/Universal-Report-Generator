"""Render an HTMLReporter as one self-contained HTML page (inline CSS and JS, no network).

Everything is rendered server-side, so the page reads fine with JavaScript off;
the script only adds search, filters, sorting, folding and copy buttons.
"""
from __future__ import annotations

import builtins
import datetime as _dt
import html
import io
import json
import keyword
import re
import tokenize
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from ._version import __version__

_ASSETS = Path(__file__).resolve().parent / "assets"
THEMES = ("light", "dark", "auto")
_STATUS = {
    "success": ("✓", "Succeeded"),
    "completed": ("✓", "Completed"),
    "failed": ("✗", "Failed"),
    "interrupted": ("■", "Interrupted"),
}
_FILTER = {"DEBUG": "debug", "INFO": "info", "SUCCESS": "success",
           "WARNING": "warning", "ERROR": "error", "CRITICAL": "error"}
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
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return esc(code)


def _highlight_python(src: str) -> str:
    starts = [0]
    for line in src.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    out: List[str] = []
    pos = 0
    prev = None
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
    out.append(esc(src[pos:]))
    return "".join(out)


def _meta_value(value: Any) -> str:
    if isinstance(value, (dict, list, tuple)):
        try:
            text = json.dumps(value, default=str, ensure_ascii=False)
        except Exception:
            text = repr(value)
    else:
        text = str(value)
    return text if len(text) <= 500 else text[:500] + "…"


# -- page --------------------------------------------------------------------

class _Page:
    def __init__(self, rep):
        self.rep = rep
        self.t0 = rep._t0
        self.entries = rep._snapshot()
        self.ids: Dict[int, str] = {}
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.counts = {"table": 0, "plot": 0, "lines": 0}
        self.sections: List[Dict[str, Any]] = []

    def html(self) -> str:
        content = self.content()  # first: it fills in the counts the header needs
        header = self.header()
        toc = self.toc()
        theme = self.rep.theme if self.rep.theme in THEMES else "light"
        now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return (
            "<!DOCTYPE html>\n"
            f'<html lang="en" class="no-js" data-theme="{theme}">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="generator" content="html_report {__version__}">\n'
            f"<title>{esc(self.rep.title)}</title>\n<style>\n{_asset('report.css')}</style>\n</head>\n<body>\n"
            f'<div class="layout{" has-toc" if toc else ""}">\n{toc}<main id="top">\n{header}{self.toolbar()}'
            f'<div class="content">\n{content}</div>\n'
            f"<footer>Generated {now} by html_report {__version__}</footer>\n</main>\n</div>\n"
            f"<script>\n{_asset('report.js')}</script>\n</body>\n</html>\n"
        )

    # -- header / chrome --

    def header(self) -> str:
        rep = self.rep
        status = rep.status
        icon, label = _STATUS.get(status, ("•", status.title()))
        parts = [f'<header class="hdr">\n<div class="hdr-top"><h1>{esc(rep.title)}</h1>'
                 f'<span class="status st-{status}">{icon} {label}</span></div>\n']
        fatal = rep._fatal
        if fatal is not None:
            target = self.ids.get(id(fatal), "")
            where = f' <span class="dim">at {esc(fatal["location"])}</span>' if fatal.get("location") else ""
            message = f': {esc(fatal["message"])}' if fatal.get("message") else ""
            parts.append(f'<p class="fail"><a href="#{target}">{esc(fatal["exc_type"])}{message}</a>{where}</p>\n')
        elif rep.exit_code:
            parts.append(f'<p class="fail">Exited with code {int(rep.exit_code)}</p>\n')

        facts = [("Started", esc(rep.start_time.strftime("%Y-%m-%d %H:%M:%S")), False),
                 ("Duration", esc(fmt_duration(rep.duration)), False)]
        info = rep.run_info or {}
        if info:
            facts.append(("Python", f'<span title="{esc(info.get("executable", ""))}">{esc(info.get("python", ""))}</span>', False))
            host = " · ".join(x for x in (info.get("host"), info.get("platform")) if x)
            if host:
                facts.append(("Host", esc(host), False))
            probe = info.get("git")
            git = probe.result() if probe is not None else None
            if git:
                text = f'{git["branch"]} @ {git["commit"]}' if git.get("branch") else git["commit"]
                if git.get("dirty"):
                    text += " (uncommitted changes)"
                facts.append(("Git", f"<code>{esc(text)}</code>", False))
            if info.get("cwd"):
                facts.append(("Directory", f'<code>{esc(info["cwd"])}</code>', True))
            if info.get("command"):
                facts.append(("Command", f'<code>{esc(info["command"])}</code>', True))
        parts.append('<dl class="facts">' + "".join(
            f'<div class="{"wide" if wide else "fact"}"><dt>{name}</dt><dd>{value}</dd></div>'
            for name, value, wide in facts) + "</dl>\n")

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
        if chips:
            parts.append('<div class="chips">' + "".join(chips) + "</div>\n")
        parts.append("</header>\n")
        return "".join(parts)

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
            items.append(f'<li><a href="#{sec["id"]}"><span class="nm">{esc(sec["title"])}</span>{badges}</a></li>')
        return '<nav class="toc" aria-label="Sections"><h2>Sections</h2><ol>' + "".join(items) + "</ol></nav>\n"

    # -- body --

    def content(self) -> str:
        out: List[str] = []
        section: Optional[Dict[str, Any]] = None
        body: List[str] = []

        def close_section():
            if section is not None:
                inner = "".join(body) or '<p class="empty">Nothing was recorded in this section.</p>'
                out.append(f'{section["head"]}<div class="sec-body">\n{inner}</div></details>\n')

        for i, entry in enumerate(self.entries):
            eid = f"e{i}"
            self.ids[id(entry)] = eid
            kind = entry.get("type")
            if kind == "section":
                close_section()
                body = []
                section = {"id": f"s{i}", "title": entry.get("title", ""), "errors": 0, "warnings": 0,
                           "head": f'<details class="sec" id="s{i}" open><summary><h2>{esc(entry.get("title", ""))}</h2>'
                                   f"{self._time(entry)}</summary>"}
                self.sections.append(section)
                continue
            renderer = getattr(self, f"_{kind}", None)
            if renderer is None:
                continue
            fragment = renderer(entry, eid)
            severity = self._severity(entry)
            if severity == "error":
                self.errors.append(eid)
            elif severity == "warning":
                self.warnings.append(eid)
            if section is not None and severity:
                section[severity + "s"] += 1
            (body if section is not None else out).append(fragment + "\n")
        close_section()
        if not self.entries:
            out.append('<p class="empty">Nothing was captured.</p>\n')
        return "".join(out)

    @staticmethod
    def _severity(entry) -> Optional[str]:
        if entry.get("type") == "exception":
            return "error"
        if entry.get("type") == "log":
            level = _FILTER.get(str(entry.get("level", "")).upper())
            return level if level in ("error", "warning") else None
        return None

    def _time(self, entry) -> str:
        ts = entry.get("ts")
        if ts is None:
            return ""
        absolute = _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        return f'<span class="t" title="{absolute}">{fmt_offset(ts - self.t0)}</span>'

    def _log(self, e, eid) -> str:
        level = str(e.get("level", "INFO")).upper()
        kind = _FILTER.get(level, "info")
        extra = ""
        if e.get("logger"):
            extra += f'<span class="src">{esc(e["logger"])}</span>'
        if e.get("location"):
            extra += f'<span class="src">{esc(e["location"])}</span>'
        meta = e.get("metadata") or {}
        if meta:
            extra += '<dl class="meta">' + "".join(
                f"<div><dt>{esc(k)}</dt><dd>{esc(_meta_value(v))}</dd></div>" for k, v in meta.items()) + "</dl>"
        if e.get("traceback"):
            extra += f'<details><summary>Traceback</summary><pre class="tb">{esc(e["traceback"])}</pre></details>'
        return (f'<div class="entry log lv-{kind}" id="{eid}" data-f="{kind}">{self._time(e)}'
                f'<span class="lv">{esc(level)}</span><div class="msg"><span class="mt">{esc(e.get("message", ""))}</span>'
                f"{extra}</div></div>")

    def _console(self, e, eid) -> str:
        lines, tail, omitted = e["lines"], e.get("tail") or [], e.get("omitted", 0)
        self.counts["lines"] += len(lines) + len(tail) + omitted
        out = [f'<div class="entry console" id="{eid}" data-f="console"><pre class="con">']
        last = None
        for line in (lines + [None] + list(tail)) if (tail or omitted) else lines:
            if line is None:
                if omitted:
                    out.append(f'<span class="ln skip"><span class="g"></span>… {omitted:,} lines omitted …</span>')
                continue
            ts, stream, text = line
            label = fmt_offset(ts - self.t0)
            gutter = label if label != last else ""
            last = label
            cls = "ln err" if stream == "err" else "ln"
            out.append(f'<span class="{cls}"><span class="g">{gutter}</span>{esc(text)}</span>')
        out.append("</pre></div>")
        return "".join(out)

    def _table(self, e, eid) -> str:
        self.counts["table"] += 1
        columns, rows = e["columns"], e["rows"]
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
                elif num is not None:
                    cells.append(f'<td class="num"{value}>{esc(text)}</td>')
                else:
                    cells.append(f"<td>{esc(text)}</td>")
            body.append("<tr>" + "".join(cells) + "</tr>")
        size = f"{_plural(total, 'row')} × {_plural(len(columns) - index_columns, 'column')}"
        note = ""
        if len(rows) < total:
            note = f'<p class="note">Showing the first {len(rows):,} of {total:,} rows.</p>'
        table = (f'<div class="tw"><table class="data-table"><thead><tr>{head}</tr></thead>'
                 f'<tbody>{"".join(body)}</tbody></table></div>' if columns else '<p class="note">Empty table.</p>')
        return (f'<div class="entry block table" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>'
                f'<span class="dim">{size}</span>{self._time(e)}</div>{table}{note}</div>')

    def _plot(self, e, eid) -> str:
        self.counts["plot"] += 1
        return (f'<figure class="entry block plot" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>'
                f'{self._time(e)}</div><img class="plot-image" src="data:{esc(e.get("mime", "image/png"))};base64,'
                f'{e["data"]}" alt="{esc(e["title"])}"></figure>')

    def _code(self, e, eid) -> str:
        language = e.get("language") or ""
        return (f'<div class="entry block code" id="{eid}"><div class="bh"><h3>{esc(e["title"])}</h3>'
                f'<span class="dim">{esc(language)}</span>{self._time(e)}'
                '<button type="button" class="btn copy" hidden>Copy</button></div>'
                f'<pre class="src-code"><code class="language-{esc(language)}">{highlight(e["content"], language)}</code></pre></div>')

    def _exception(self, e, eid) -> str:
        if e.get("fatal"):
            label = "Uncaught exception"
        elif e.get("thread"):
            label = f'Exception in thread {e["thread"]}'
        else:
            label = "Exception"
        message = f': <span class="exc-msg">{esc(e["message"])}</span>' if e.get("message") else ""
        where = ""
        if e.get("location"):
            func = f' in <code>{esc(e["func"])}</code>' if e.get("func") else ""
            where = f'<p class="exc-at">at <code>{esc(e["location"])}</code>{func}</p>'
            if e.get("line"):
                where += f'<pre class="exc-line">{highlight(e["line"], "python")}</pre>'
        return (f'<div class="entry exc" id="{eid}" data-f="error"><div class="exc-h">{self._time(e)}'
                f'<span class="lv">{esc(label)}</span></div>'
                f'<p class="exc-title"><span class="exc-name">{esc(e["exc_type"])}</span>{message}</p>{where}'
                f'<details{" open" if e.get("fatal") else ""}><summary>Full traceback</summary>'
                f'<pre class="tb">{esc(e.get("traceback", ""))}</pre></details></div>')


def render(rep) -> str:
    return _Page(rep).html()
