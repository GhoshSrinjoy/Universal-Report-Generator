"""html_report: turn a Python run into one self-contained, shareable HTML report.

    import html_report as report

    report.init("Nightly ETL")       # captures prints, logging, warnings, plt.show() and crashes
    report.section("Load")
    report.table(df.head(), title="Sample rows")
    # The report is written when the script ends, even if it crashes.

Or run any script unchanged:  python -m html_report my_script.py --its --args
"""
from __future__ import annotations

import sys
import warnings
from contextlib import contextmanager
from typing import Any, Iterator, Mapping, Optional, Sequence

from ._version import __version__
from .capture import StreamCapture
from .reporter import HTMLReporter

OutputCapture = StreamCapture  # the name used in version 1

__all__ = [
    "HTMLReporter", "OutputCapture", "StreamCapture", "__version__",
    "init", "report", "get_reporter", "stop", "save",
    "log", "debug", "info", "success", "warning", "error", "exception",
    "section", "table", "plot", "code",
]

_DEFAULT_TITLE = "Execution Report"
_reporter: Optional[HTMLReporter] = None  # target of the module-level functions
_runner: Optional[HTMLReporter] = None  # set while running under ``python -m html_report``


def init(title: str = _DEFAULT_TITLE, theme: str = "light", *, filename: Optional[str] = None,
         autosave: Optional[bool] = None, capture_logging: bool = True, run_info: bool = True,
         partial: Optional[bool] = None, interactive_plots: bool = True) -> HTMLReporter:
    """Start capturing into a new report and make it the target of the module-level functions.

    A report previously started with ``init()`` is stopped first. When the program
    exits, the report is written to *filename* (default ``report.html``) if it was
    never saved or if the program crashed. Pass ``autosave=False`` to turn that off;
    it is off by default in Jupyter and the interactive prompt.

    Until then, an unfinished copy is kept next to it (``report.partial.html``), which
    is what remains if the process is killed. *partial* turns that on or off; by
    default it goes with *autosave*.

    Plots become interactive charts, unless *interactive_plots* is false.
    """
    global _reporter
    if _runner is not None and _runner.capturing:
        # Under ``python -m html_report`` the whole run goes into the runner's report.
        if title != _DEFAULT_TITLE:
            _runner.title = title
        _reporter = _runner
        return _runner
    if _reporter is not None:
        _reporter.stop()
        _reporter._drop_copy()
    _reporter = HTMLReporter(title, theme, filename=filename, autosave=autosave,
                             capture_logging=capture_logging, run_info=run_info, partial=partial,
                             interactive_plots=interactive_plots)
    _reporter.start()
    return _reporter


def get_reporter() -> HTMLReporter:
    """The current report, starting one (with a warning) if ``init()`` was never called."""
    if _reporter is None:
        warnings.warn("html_report: no report was started, so one is being started now. "
                      "Call html_report.init() first to choose its title and file name.", stacklevel=3)
        init()
    assert _reporter is not None
    return _reporter


def _exit_status(code: Any) -> int:
    if code is None:
        return 0
    return code if isinstance(code, int) else 1


@contextmanager
def report(title: str = _DEFAULT_TITLE, filename: str = "report.html", theme: str = "light", *,
           capture_logging: bool = True, run_info: bool = True, partial: bool = True,
           interactive_plots: bool = True) -> Iterator[HTMLReporter]:
    """Capture everything inside the ``with`` block and save the report when it ends.

    If the block raises, the exception and its traceback are recorded, the report is
    still saved, and the exception propagates as usual. If the process is killed, the
    unfinished copy (``report.partial.html``) remains, unless *partial* is false.
    """
    global _reporter
    previous = _reporter
    rep = HTMLReporter(title, theme, filename=filename, autosave=False,
                       capture_logging=capture_logging, run_info=run_info, partial=partial,
                       interactive_plots=interactive_plots)
    _reporter = rep
    rep.start()
    in_flight = False
    try:
        yield rep
    except SystemExit as exc:
        in_flight = True
        rep.exit_code = _exit_status(exc.code)
        raise
    except BaseException:
        in_flight = True
        rep._record_exception(*sys.exc_info(), fatal=True)
        raise
    else:
        rep.exit_code = 0
    finally:
        rep.stop()
        if previous is not None:
            _reporter = previous
        try:
            rep.save(filename)
        except Exception as exc:
            if not in_flight:
                raise
            # Never let a failed save hide the exception that actually happened.
            warnings.warn(rep._save_error(filename, exc), stacklevel=3)


def stop() -> None:
    """Stop capturing into the current report."""
    if _reporter is not None:
        _reporter.stop()


def save(filename: Optional[str] = None) -> str:
    """Write the current report (default ``report.html``) and return its path."""
    return get_reporter().save(filename)


def log(message: Any, level: Any = "INFO", metadata: Optional[Mapping[str, Any]] = None) -> None:
    get_reporter().log(message, level, metadata)


def debug(message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
    get_reporter().debug(message, metadata)


def info(message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
    get_reporter().info(message, metadata)


def success(message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
    get_reporter().success(message, metadata)


def warning(message: Any, metadata: Optional[Mapping[str, Any]] = None) -> None:
    get_reporter().warning(message, metadata)


def error(message: Any, metadata: Optional[Mapping[str, Any]] = None, *, exc_info: bool = False) -> None:
    get_reporter().error(message, metadata, exc_info=exc_info)


def exception(message: Any = "", metadata: Optional[Mapping[str, Any]] = None) -> None:
    """Log an ERROR with the traceback of the exception being handled (call inside ``except``)."""
    get_reporter().exception(message, metadata)


def section(title: str) -> None:
    get_reporter().section(title)


def table(data: Any, title: str = "Table", *, headers: Optional[Sequence[Any]] = None,
          max_rows: Optional[int] = 500) -> None:
    get_reporter().table(data, title, headers=headers, max_rows=max_rows)


def plot(fig: Any = None, title: str = "Plot", *, close: bool = True, dpi: int = 150) -> None:
    get_reporter().plot(fig, title, close=close, dpi=dpi)


def code(code: str, language: str = "python", title: str = "Code") -> None:
    get_reporter().code(code, language, title)
