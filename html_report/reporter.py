"""HTMLReporter: collects what a run produced and writes it as one HTML file."""
from __future__ import annotations

import base64
import collections
import datetime as _dt
import hashlib
import io
import linecache
import logging
import os
import sys
import textwrap
import threading
import time
import warnings
import weakref
from collections.abc import Mapping
from typing import Any, Dict, List, Optional, Sequence

from . import capture, charts, render, runinfo, tables, tracebacks
from .partial import PartialReport

_MAX_DETAILED = 200  # tracebacks shown step by step; the text is enough for the rest of a flood


def _interactive() -> bool:
    return "ipykernel" in sys.modules or hasattr(sys, "ps1") or bool(sys.flags.interactive)


def _starting_worker() -> bool:
    """Whether this is a worker process that is just starting, and running the script's top level again.

    ``multiprocessing`` does that wherever it doesn't simply fork, and so does the process it
    forks its workers from. ``multiprocess`` is a variant of it that some libraries use.
    """
    for name in ("multiprocessing.process", "multiprocess.process"):
        process = sys.modules.get(name)
        if process is not None and getattr(process.current_process(), "_inheriting", False):
            return True
    return False


def _level_name(level: Any) -> str:
    if isinstance(level, int):
        return logging.getLevelName(level)
    return str(level).upper()


def _figure_title(fig) -> str:
    suptitle = getattr(fig, "_suptitle", None)
    if suptitle is not None and suptitle.get_text():
        return suptitle.get_text()
    for ax in getattr(fig, "axes", []):
        if ax.get_title():
            return ax.get_title()
    number = getattr(fig, "number", None)
    return f"Figure {number}" if number is not None else "Figure"


def _has_content(fig) -> bool:
    return any(getattr(fig, name, None) for name in ("axes", "texts", "images", "lines", "patches", "artists"))


def _png(fig, dpi: int) -> bytes:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=dpi, bbox_inches="tight")
    return buffer.getvalue()


class HTMLReporter:
    """Collects prints, logs, tables, plots and errors, and saves them as one HTML page.

    Use the module-level functions (``html_report.init()``, ``html_report.table()``, ...)
    for the common case; use this class directly to manage several reports yourself.
    """

    def __init__(self, title: str = "Execution Report", theme: str = "light", *,
                 filename: Optional[str] = None, autosave: Optional[bool] = None,
                 capture_logging: bool = True, run_info: bool = True,
                 max_console_lines: Optional[int] = 10_000, partial: Optional[bool] = None,
                 interactive_plots: bool = True):
        self.title = title
        self.theme = theme
        self.filename = filename
        self.autosave = (not _interactive()) if autosave is None else autosave
        self.partial = self.autosave if partial is None else partial
        self.capture_logging = capture_logging
        self.max_console_lines = max_console_lines
        self.interactive_plots = interactive_plots
        self.entries: List[Dict[str, Any]] = []
        self.capturing = False
        self._t0 = time.time()
        self.start_time = _dt.datetime.fromtimestamp(self._t0)
        self.end_time: Optional[_dt.datetime] = None
        self.exit_code: Optional[int] = None
        self.run_info = runinfo.collect() if run_info else None
        self._lock = threading.RLock()
        self._fatal: Optional[Dict[str, Any]] = None
        self._detailed = 0
        self._saved_to: Optional[str] = None
        self._figures: "weakref.WeakKeyDictionary[Any, bytes]" = weakref.WeakKeyDictionary()
        self._copy: Optional[PartialReport] = None  # the unfinished copy kept on disk while capturing
        self._duplicate = False  # made by a worker process that ran the script's init() again

    def __repr__(self):
        state = "capturing" if self.capturing else "stopped"
        return f"<HTMLReporter {self.title!r} {state}, {len(self.entries)} entries>"

    # -- lifecycle -------------------------------------------------------------

    def start(self) -> "HTMLReporter":
        """Start capturing stdout/stderr, logging, warnings, crashes and ``plt.show()``."""
        if not self.capturing:
            self.capturing = True
            self.end_time = None
            self._duplicate = _starting_worker()
            capture.activate(self)
            if self.partial and self._copy is None and not self._duplicate:
                self._copy = PartialReport(self, capture.pending_lines)
                weakref.finalize(self, self._copy.release).atexit = False
            with self._lock:
                self._update_copy()
        return self

    def stop(self) -> None:
        """Stop capturing. Safe to call more than once."""
        if self.capturing:
            capture.deactivate(self)
            self.capturing = False
            self.end_time = _dt.datetime.now()

    @property
    def status(self) -> str:
        """``success``, ``failed``, ``interrupted`` or ``completed`` (exit status unknown)."""
        if self._fatal is not None:
            return "interrupted" if self._fatal["exc_type"] == "KeyboardInterrupt" else "failed"
        if self.exit_code is not None:
            return "success" if self.exit_code == 0 else "failed"
        return "completed"

    @property
    def duration(self) -> float:
        end = self.end_time or _dt.datetime.now()
        return max(0.0, (end - self.start_time).total_seconds())

    # -- adding content --------------------------------------------------------

    def _entry(self, kind: str, ts: Optional[float] = None, **fields) -> Dict[str, Any]:
        ts = time.time() if ts is None else ts
        entry = {"type": kind, "timestamp": _dt.datetime.fromtimestamp(ts).isoformat(), "ts": ts}
        entry.update(fields)
        with self._lock:
            self.entries.append(entry)
            self._update_copy()
        return entry

    def _update_copy(self, pending: bool = False) -> None:
        if self._copy is not None:
            self._copy.update(pending=pending)

    def log(self, message: Any, level: Any = "INFO", metadata: Optional[Mapping[str, Any]] = None,
            *, exc_info: bool = False) -> None:
        """Add a log line. *level* is a name ("INFO", "SUCCESS", ...) or a logging level number."""
        if not isinstance(metadata, Mapping):
            metadata = {} if metadata is None else {"value": metadata}
        fields: Dict[str, Any] = {"level": _level_name(level), "message": "" if message is None else str(message),
                                  "metadata": {str(k): render.meta_text(v) for k, v in metadata.items()}}
        if exc_info:
            etype, value, tb = sys.exc_info()
            if etype is not None:
                fields.update(self._traceback(*tracebacks.describe(etype, value, tb)))
                if not fields["message"]:
                    fields["message"] = f"{etype.__name__}: {value}"
        self._entry("log", **fields)

    def _traceback(self, text: str, errors: List[Dict[str, Any]]) -> Dict[str, Any]:
        self._detailed += bool(errors)
        return {"traceback": text, "errors": errors if self._detailed <= _MAX_DETAILED else []}

    def debug(self, message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
        self.log(message, "DEBUG", metadata)

    def info(self, message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
        self.log(message, "INFO", metadata)

    def success(self, message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
        self.log(message, "SUCCESS", metadata)

    def warning(self, message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
        self.log(message, "WARNING", metadata)

    def error(self, message: Any, metadata: Optional[Mapping[str, Any]] = None, *, exc_info: bool = False) -> None:
        self.log(message, "ERROR", metadata, exc_info=exc_info)

    def exception(self, message: Any = "", metadata: Optional[Mapping[str, Any]] = None) -> None:
        """Log an ERROR with the traceback of the exception being handled (call inside ``except``)."""
        self.log(message, "ERROR", metadata, exc_info=True)

    def table(self, data: Any, title: str = "Table", *, headers: Optional[Sequence[Any]] = None,
              max_rows: Optional[int] = 500) -> None:
        """Add a table from a DataFrame/Series, dict, list of rows, list of dicts or 2-D array.

        A list of rows uses its first row as the header unless *headers* is given. The
        table is copied now, so later changes to *data* don't alter the report.
        """
        columns, rows, index_columns, total = tables.normalize(data, headers, max_rows)
        cells = [[tables.format_cell(v) for v in row] for row in rows]
        self._entry("table", title=str(title), columns=columns, rows=cells, index_columns=index_columns,
                    total_rows=total, figures=headers is None and tables.are_figures(data, cells))

    def plot(self, fig: Any = None, title: str = "Plot", *, close: bool = True, dpi: int = 150) -> None:
        """Add a matplotlib figure (default: the current one).

        It becomes an interactive chart. Figures with something in them that charts can't
        show, and all figures if ``interactive_plots`` is off, are added as pictures.

        The figure is closed afterwards unless ``close=False``.
        """
        if fig is None:
            import matplotlib.pyplot as plt

            if not plt.get_fignums():
                warnings.warn("html_report.plot(): there is no open matplotlib figure, so nothing was added",
                              stacklevel=2)
                return
            fig = plt.gcf()
        if not callable(getattr(fig, "savefig", None)):
            raise TypeError(f"plot() needs a matplotlib Figure (or an object with savefig()), got {type(fig).__name__}")
        self._add_figure(str(title), fig, _png(fig, dpi))
        if close and "matplotlib.pyplot" in sys.modules:
            try:
                sys.modules["matplotlib.pyplot"].close(getattr(fig, "figure", fig))
            except Exception:
                pass

    def section(self, title: str) -> None:
        """Start a new collapsible section; it also appears in the report's sidebar."""
        self._entry("section", title=str(title))

    def code(self, code: str, language: str = "python", title: str = "Code") -> None:
        """Add a code listing (Python gets syntax highlighting)."""
        text =str(code).replace("\r\n", "\n").replace("\r", "\n")
        self._entry("code", language=str(language), title=str(title), content=textwrap.dedent(text).strip("\n").rstrip())

    # -- called by the capture hooks -----------------------------------------------

    def _add_console_line(self, ts: float, stream: str, text: str) -> None:
        with self._lock:
            block = self.entries[-1] if self.entries else None
            if block is None or block["type"] != "console":
                block = {"type": "console", "timestamp": _dt.datetime.fromtimestamp(ts).isoformat(), "ts": ts,
                         "lines": [], "tail": None, "omitted": 0}
                self.entries.append(block)
            line = (ts, stream, text)
            limit = self.max_console_lines
            if limit is None or len(block["lines"]) < limit // 2:
                block["lines"].append(line)
            else:
                # Keep the first and last lines of a flood of output; count what falls out between.
                if block["tail"] is None:
                    block["tail"] = collections.deque(maxlen=max(1, limit - limit // 2))
                if len(block["tail"]) == block["tail"].maxlen:
                    block["omitted"] += 1
                block["tail"].append(line)
            self._update_copy()

    def _pending_changed(self) -> None:
        """A line that has no newline yet changed, for example a progress bar."""
        with self._lock:
            self._update_copy(pending=True)

    def _record_log(self, record: logging.LogRecord, message: str, exc_text: Optional[str],
                    errors: Sequence[Dict[str, Any]] = ()) -> None:
        fields: Dict[str, Any] = {"level": record.levelname, "message": message, "metadata": {}}
        if record.name != "root":
            fields["logger"] = record.name
        if exc_text:
            fields.update(self._traceback(exc_text, list(errors)))
        self._entry("log", ts=record.created, **fields)

    def _record_warning(self, message, category, filename, lineno) -> None:
        self._entry("log", level="WARNING", message=f"{category.__name__}: {message}", metadata={},
                    location=f"{filename}:{lineno}", line=linecache.getline(filename, lineno).strip())

    def _record_exception(self, etype, value, tb, *, fatal: bool, thread: Optional[str] = None) -> None:
        text, errors = tracebacks.describe(etype, value, tb)
        steps = [step for step in errors[0]["steps"] if "file" in step] if errors else []
        # Where to look first: the last step in the user's own code, or else simply the last one.
        step = next((s for s in reversed(steps) if not s["package"]), steps[-1] if steps else None)
        try:
            message = "" if value is None else str(value)
        except Exception:
            message = "(its message could not be read)"
        entry = self._entry(
            "exception", exc_type=etype.__name__, message=message, fatal=fatal, thread=thread,
            location=f"{step['file']}:{step['line']}" if step else None, func=step["func"] if step else None,
            **self._traceback(text, errors))
        if fatal and self._fatal is None:
            self._fatal = entry

    def _add_figure(self, title: str, fig: Any, png: bytes) -> None:
        chart = None
        if self.interactive_plots:
            with capture.no_warnings():  # after savefig(), when matplotlib has settled on limits and labels
                chart = charts.from_figure(fig, title)
        self._entry("plot", title=title, mime="image/png", data=base64.b64encode(png).decode("ascii"), chart=chart)

    def _capture_figure(self, fig) -> None:
        """Called by ``plt.show()``: add the figure unless it is unchanged since it was last added."""
        if not _has_content(fig):
            return
        png = _png(fig, 150)
        digest = hashlib.sha1(png).digest()
        if self._figures.get(fig) == digest:
            return
        self._figures[fig] = digest
        self._add_figure(_figure_title(fig), fig, png)

    def _at_exit(self) -> None:
        """Interpreter exit: write the report if it was never saved or the program crashed.

        Not in a worker process that only ran the script's init() again: that would replace the
        report of the program, which may even have ended already.
        """
        if not self.capturing:
            return
        wanted = self.autosave and not self._duplicate and (self._saved_to is None or self._fatal is not None)
        path = self._saved_to or self.filename or "report.html"
        self.stop()
        if wanted:
            try:
                self.save(path)
            except Exception as exc:
                print(self._save_error(path, exc), file=sys.stderr)

    def _save_error(self, path: Any, exc: BaseException) -> str:
        copy = self._copy.path if self._copy is not None else None
        return (f"html_report: could not save the report to {path}: {exc}"
                + (f"\nhtml_report: what it had recorded is in {copy}" if copy else ""))

    def _drop_copy(self) -> None:
        """Nobody will save this report any more."""
        if self._copy is not None:
            with self._lock:
                self._copy.release()

    # -- output ------------------------------------------------------------------

    def _snapshot(self) -> List[Dict[str, Any]]:
        with self._lock:
            entries = []
            for entry in self.entries:
                if entry["type"] == "console":
                    entry = dict(entry, lines=list(entry["lines"]), tail=list(entry["tail"] or ()))
                entries.append(entry)
            return entries

    def generate_html(self) -> str:
        """The report as a self-contained HTML string."""
        return render.render(self)

    def save(self, filename: Optional[str] = None, *, announce: bool = True) -> str:
        """Write the report (default ``report.html``) and return its path.

        The file is written to a temporary name first and then renamed, so a crash
        mid-save never leaves a half-written report behind.
        """
        path = os.fspath(filename or self.filename or "report.html")
        try:
            self._write(path, self.generate_html())
        except BaseException:
            if self._copy is not None:
                self._copy.keep = True  # until a save succeeds, it is all there is
            raise
        self._saved_to = path
        if self._copy is not None:
            with self._lock:
                self._copy.saved()
        if announce:
            with capture.passthrough():
                print(f"Report saved to {path}")
        return path

    @staticmethod
    def _write(path: str, page: str) -> None:
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        tmp = os.path.join(folder, f".{os.path.basename(path)}.{os.getpid()}.{threading.get_ident()}.tmp")
        try:
            # Undecodable file names and the like (lone surrogates) must not cost the whole report.
            with open(tmp, "w", encoding="utf-8", errors="backslashreplace", newline="\n") as fh:
                fh.write(page)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
