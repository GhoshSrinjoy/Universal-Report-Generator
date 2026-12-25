"""Process-wide capture hooks shared by every active reporter.

Nothing is patched at import time. The hooks go in when the first reporter
starts and come out when the last one stops. Each captured line, log record,
warning or uncaught exception is handed to every active reporter, so nested
reports (and reports stopped out of order) never fight over ``sys.stdout``.
"""
from __future__ import annotations

import atexit
import functools
import importlib.util
import io
import logging
import os
import sys
import threading
import time
import warnings
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

from . import partial, tracebacks

if TYPE_CHECKING:  # pragma: no cover
    from .reporter import HTMLReporter

# A partial line (no newline yet) longer than this is recorded anyway.
_MAX_PARTIAL = 64 * 1024

_lock = threading.RLock()
_active: List["HTMLReporter"] = []
_tls = threading.local()
_out: Optional["StreamCapture"] = None
_err: Optional["StreamCapture"] = None
_installed: List[Tuple[Any, str, Any, Any]] = []  # (owner, attr, original, replacement)
_generation = 0  # bumped on every install; hooks from older installs do nothing
_atexit_registered = False


@contextmanager
def passthrough():
    """Writes made in this block (this thread only) reach the real stream unrecorded."""
    _tls.depth = getattr(_tls, "depth", 0) + 1
    try:
        yield
    finally:
        _tls.depth -= 1


_HERE = passthrough.__wrapped__.__code__.co_filename  # type: ignore[attr-defined]


def _suppressed() -> bool:
    return getattr(_tls, "depth", 0) > 0


@contextmanager
def no_warnings():
    """Warnings raised in this block (this thread only) are dropped.

    For our own calls into other libraries. warnings.catch_warnings() would affect the whole
    process: used by two threads at once, it can turn off warnings for the rest of the run.
    """
    before, _tls.no_warnings = getattr(_tls, "no_warnings", False), True
    try:
        yield
    finally:
        _tls.no_warnings = before


def _visible(line: str) -> str:
    """What a terminal shows for a line containing carriage returns (progress bars)."""
    if "\r" not in line:
        return line
    parts = [p for p in line.split("\r") if p]
    return parts[-1] if parts else ""


def _compact(partial: str) -> str:
    """Drop text a carriage return already overwrote, so progress bars stay small."""
    if "\r" not in partial:
        return partial
    return _visible(partial) + ("\r" if partial.endswith("\r") else "")


class StreamCapture(io.TextIOBase):
    """Stand-in for ``sys.stdout``/``sys.stderr`` that records complete lines.

    Every write is forwarded unchanged to the original stream, so the terminal
    behaves exactly as before. Attributes not defined here (``buffer``,
    ``reconfigure``, ...) are looked up on the original stream.
    """

    def __init__(self, original, stream: str):
        self.original = original
        self.stream = stream  # "out" or "err"
        self.live = True
        self._partial = ""
        self._buf_lock = threading.Lock()

    def write(self, text):
        if not isinstance(text, str):
            raise TypeError(f"write() argument must be str, not {type(text).__name__}")
        if text and self.live and _active and not _suppressed():
            try:
                self._feed(text)
            except Exception:  # reporting must never break the user's program
                pass
        if self.original is None:  # e.g. pythonw.exe has no console
            return len(text)
        return self.original.write(text)

    def _feed(self, text: str) -> None:
        with self._buf_lock:
            *lines, rest = (self._partial + text).split("\n")
            if len(rest) > _MAX_PARTIAL:
                lines.append(rest)
                rest = ""
            self._partial = _compact(rest)
        for line in lines:
            _dispatch_line(self.stream, _visible(line))
        if "\r" in text and self._partial:
            _broadcast("_pending_changed")

    def flush_partial(self) -> None:
        """Record a pending line that never got its newline."""
        with self._buf_lock:
            rest, self._partial = self._partial, ""
        rest = _visible(rest)
        if rest:
            _dispatch_line(self.stream, rest)

    def flush(self):
        if self._partial and self.live:
            _broadcast("_pending_changed")
        if self.original is not None:
            self.original.flush()

    def close(self):
        """Never close the real stream on someone else's behalf."""

    @property
    def encoding(self):
        return getattr(self.original, "encoding", None) or "utf-8"

    @property
    def errors(self):
        return getattr(self.original, "errors", None) or "strict"

    def fileno(self):
        if self.original is None:
            raise io.UnsupportedOperation("fileno")
        return self.original.fileno()

    def isatty(self):
        try:
            return bool(self.original is not None and self.original.isatty())
        except Exception:
            return False

    def writable(self):
        return True

    def __getattr__(self, name):
        original = self.__dict__.get("original")
        if original is None:
            raise AttributeError(name)
        return getattr(original, name)


def _dispatch_line(stream: str, text: str) -> None:
    ts = time.time()
    for rep in list(_active):
        rep._add_console_line(ts, stream, text)


def pending_lines() -> List[Tuple[str, str]]:
    """Text that has no newline yet, such as a progress bar, as (stream, what the terminal shows)."""
    texts = [(cap.stream, _visible(cap._partial)) for cap in (_out, _err) if cap is not None and cap.live]
    return [(stream, text) for stream, text in texts if text]


def _broadcast(method: str, *args, **kwargs) -> None:
    for rep in list(_active):
        try:
            getattr(rep, method)(*args, **kwargs)
        except Exception:
            pass


# -- lifecycle ---------------------------------------------------------------

def activate(rep: "HTMLReporter") -> None:
    global _atexit_registered
    with _lock:
        if rep in _active:
            return
        if not _active:
            _install()
        _active.append(rep)
        if not _atexit_registered:
            atexit.register(_at_exit)
            if hasattr(os, "register_at_fork"):
                os.register_at_fork(after_in_child=_after_fork_in_child)
            _atexit_registered = True


def deactivate(rep: "HTMLReporter") -> None:
    with _lock:
        if rep not in _active:
            return
        for cap in (_out, _err):
            if cap is not None:
                cap.flush_partial()
        _active.remove(rep)
        if not _active:
            _uninstall()


def active_reporters() -> List["HTMLReporter"]:
    return list(_active)


def stop_all() -> None:
    for rep in list(_active):
        rep.stop()


def _at_exit() -> None:
    for rep in list(_active):
        try:
            rep._at_exit()
        except Exception:
            pass
    partial.release_all()


def _after_fork_in_child() -> None:
    """Replace the locks: one that another thread held during the fork would stay locked here forever."""
    global _lock
    _lock = threading.RLock()
    for cap in (_out, _err):
        if cap is not None:
            cap._buf_lock = threading.Lock()
    for rep in _active:
        rep._lock = threading.RLock()


def _wrap(stream, name: str) -> StreamCapture:
    if isinstance(stream, StreamCapture):  # left in place by an earlier session
        stream.live = True
        return stream
    return StreamCapture(stream, name)


def _swap(owner, attr: str, factory) -> None:
    """Replace ``owner.attr`` with ``factory(original, generation)``.

    Each hook keeps its own reference to the function it wraps, so a hook that
    outlives its session (because another library wrapped it and put it back
    later) still delegates correctly; the generation number makes it inert.
    """
    original = getattr(owner, attr)
    replacement = factory(original, _generation)
    _installed.append((owner, attr, original, replacement))
    setattr(owner, attr, replacement)


def _live(generation: int) -> bool:
    return generation == _generation and bool(_active)


def _install() -> None:
    global _out, _err, _generation
    _generation += 1
    _out = _wrap(sys.stdout, "out")
    _err = _wrap(sys.stderr, "err")
    sys.stdout, sys.stderr = _out, _err
    _swap(sys, "excepthook", _make_excepthook)
    if hasattr(threading, "excepthook"):
        _swap(threading, "excepthook", _make_thread_excepthook)
    _swap(warnings, "showwarning", _make_showwarning)
    _swap(logging.Logger, "callHandlers", _make_call_handlers)
    _hook_pyplot()


def _uninstall() -> None:
    for cap, name in ((_out, "stdout"), (_err, "stderr")):
        if cap is None:
            continue
        cap.live = False
        # If something wrapped our stream since, leave it: it is now a plain passthrough.
        if getattr(sys, name) is cap:
            setattr(sys, name, cap.original)
    for owner, attr, original, replacement in reversed(_installed):
        if getattr(owner, attr, None) is replacement:
            setattr(owner, attr, original)
    _installed.clear()
    _remove_pyplot_finder()


# -- uncaught exceptions -----------------------------------------------------

def _make_excepthook(original, generation):
    def excepthook(etype, value, tb):
        if _live(generation):
            _broadcast("_record_exception", etype, value, tb, fatal=True)
        with passthrough():  # the traceback is already in the report as an exception card
            return original(etype, value, tb)
    return excepthook


def _make_thread_excepthook(original, generation):
    def thread_excepthook(args):
        if _live(generation) and args.exc_type is not SystemExit:
            _broadcast("_record_exception", args.exc_type, args.exc_value, args.exc_traceback,
                       fatal=False, thread=getattr(args.thread, "name", None))
        with passthrough():
            return original(args)
    return thread_excepthook


# -- warnings ----------------------------------------------------------------

def _caller(lineno: int) -> Tuple[str, int]:
    """Where the program called the function of this module that is now at *lineno*."""
    frame = sys._getframe(1)
    while frame.f_back is not None and (frame.f_code.co_filename, frame.f_lineno) != (_HERE, lineno):
        frame = frame.f_back
    frame = frame.f_back or frame
    return frame.f_code.co_filename, frame.f_lineno


def _make_showwarning(original, generation):
    # logging.captureWarnings() routes warnings through logging, which we record already.
    via_logging = original is getattr(logging, "_showwarning", None)

    def showwarning(message, category, filename, lineno, file=None, line=None):
        if _live(generation) and getattr(_tls, "no_warnings", False):
            return None
        wrapped = filename == _HERE  # it points at our stand-in for plt.show(), not at the program
        if wrapped:
            filename, lineno = _caller(lineno)
            line = None
        in_report = wrapped and "cannot be shown" in str(message)  # not on the screen, but the report has the plot
        if _live(generation) and file is None and not via_logging:
            if not in_report:
                _broadcast("_record_warning", message, category, filename, lineno)
            with passthrough():
                return original(message, category, filename, lineno, file, line)
        return original(message, category, filename, lineno, file, line)
    return showwarning


# -- logging -----------------------------------------------------------------

def _make_call_handlers(original, generation):
    def callHandlers(self, record):
        """Logger.callHandlers, recording each record once as a structured entry.

        Wrapping the dispatch (rather than adding a handler) leaves the user's logging
        setup untouched: basicConfig() still works after init(), "last resort" output
        still appears, and loggers that don't propagate to the root are covered too.
        """
        targets = [r for r in list(_active) if r.capture_logging] if _live(generation) else []
        if not targets:
            return original(self, record)
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        details, errors = [], []
        if record.exc_info and record.exc_info[0] is not None:
            text, errors = tracebacks.describe(*record.exc_info)
            details.append(text)
        if record.stack_info:
            details.append(record.stack_info)
        for rep in targets:
            try:
                rep._record_log(record, message, "\n".join(details) or None, errors)
            except Exception:
                pass
        with passthrough():  # the handlers' console copy would duplicate the entry just made
            return original(self, record)
    return callHandlers


# -- matplotlib --------------------------------------------------------------

class _PyplotFinder:
    """One-shot import hook: patches ``pyplot.show`` when matplotlib.pyplot is first imported."""

    def find_spec(self, fullname, path=None, target=None):
        if fullname != "matplotlib.pyplot":
            return None
        _remove_pyplot_finder()
        spec = importlib.util.find_spec(fullname)
        loader = getattr(spec, "loader", None)
        if loader is not None and hasattr(loader, "exec_module"):
            exec_module = loader.exec_module

            def exec_and_patch(module):
                exec_module(module)
                patch_pyplot(module)

            loader.exec_module = exec_and_patch
        return spec


_finder = _PyplotFinder()


def _hook_pyplot() -> None:
    plt = sys.modules.get("matplotlib.pyplot")
    if plt is not None:
        patch_pyplot(plt)
    elif _finder not in sys.meta_path:
        sys.meta_path.insert(0, _finder)


def _remove_pyplot_finder() -> None:
    try:
        sys.meta_path.remove(_finder)
    except ValueError:
        pass


def _open_figures():
    from matplotlib._pylab_helpers import Gcf

    managers = sorted(Gcf.get_all_fig_managers(), key=lambda m: m.num)
    return [m.canvas.figure for m in managers]


def patch_pyplot(plt) -> None:
    """Make ``plt.show()`` add every open figure to the active reports, then show as usual."""
    show = plt.show
    if getattr(show, "_html_report_patched", False):
        return

    @functools.wraps(show)
    def show_and_capture(*args, **kwargs):
        if _active:
            try:
                figures = _open_figures()
            except Exception:
                figures = []
            for fig in figures:
                _broadcast("_capture_figure", fig)
        return show(*args, **kwargs)

    show_and_capture._html_report_patched = True  # type: ignore[attr-defined]
    plt.show = show_and_capture
