"""The unfinished copy of a report that is on disk while the program runs.

A process that is killed (``kill -9``, out of memory, a crash in native code) gets no
chance to write its report. So everything a report records is also written to
``<name>.partial.html``, before the call that recorded it returns. The file is a whole
page after every write. It is deleted when the report has been saved or the program ends
normally, so a file that is left behind belongs to a run that was killed.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import weakref
from typing import TYPE_CHECKING, Callable, List, NamedTuple, Optional, Set, Tuple

from . import render

if TYPE_CHECKING:  # pragma: no cover
    from .reporter import HTMLReporter

_MAX_COPIES = 100  # programs that can be writing the same report at the same time
_LOOK_EVERY = 1.0  # seconds between checks that the file is still where it belongs
# How much time writing may take: some seconds, plus a share of the run. Past that (a flood of
# output, a slow network drive) the file is brought up to date every _BATCH_SECONDS instead.
# Lines that have no newline yet, such as progress bars, may change all the time and get less.
_BUDGET = (1.0, 0.05)
_PENDING_BUDGET = (0.1, 0.01)
_BATCH_SECONDS = 0.5

_ENDED = (b"<!DOCTYPE html>\n<title>Finished</title>\n<p>This was a temporary copy of a report. The program "
          b"that wrote it has ended normally, so this file can be deleted.</p>\n")

_on_disk: Set["PartialReport"] = set()


def starting_worker() -> bool:
    """Whether a new ``multiprocessing`` worker is re-running the main script, ``init()`` included.

    That report isn't the run's report, and pools end their workers by killing them.
    """
    process = sys.modules.get("multiprocessing.process")
    return process is not None and getattr(process.current_process(), "_inheriting", False)


def release_all() -> None:
    """The program is ending normally: leave nothing behind that looks like a killed run."""
    for copy in list(_on_disk):
        copy.release()


class _Cursor(NamedTuple):
    """What is in the file so far, and which of its tags are still open."""
    end: int = 0  # file offset where the next entry goes
    entries: int = 0  # entries written completely
    # The console block that may still grow: how many of its first lines are written, and
    # which of its last lines (by number) are, starting at file offset tail_at.
    lines: int = 0
    tail_at: int = 0
    tail_from: int = 0
    tail_to: int = 0
    label: Optional[str] = None
    in_console: bool = False
    in_section: bool = False


class PartialReport:
    """Keeps the unfinished copy of one report up to date. Call its methods with the report's lock held."""

    def __init__(self, rep: "HTMLReporter", pending: Callable[[], List[Tuple[str, str]]]):
        self.path: Optional[str] = None  # the file, while there is one
        self.keep = False  # saving the report failed, so this is the only copy of it
        self._rep = weakref.ref(rep)
        self._pending = pending
        self._pid = os.getpid()
        self._off = self._busy = False
        self._fd: Optional[int] = None
        self._size = self._links = 0
        self._cursor = _Cursor()
        self._page: Optional[render.Page] = None
        self._top: Optional[tuple] = None
        self._filename: Optional[str] = None
        self._folder = ""
        self._timer: Optional[threading.Timer] = None
        self._since = time.perf_counter()
        self._spent = self._looked = 0.0

    # -- called by the report ------------------------------------------------------

    def update(self, *, pending: bool = False, late: bool = False) -> None:
        """Write what was recorded since the last call.

        *pending* means that only a line without a newline changed (a progress bar);
        *late* that this is the catching up scheduled by an earlier call.
        """
        rep, now = self._rep(), time.perf_counter()
        # A forked child has a copy of this object, but the file belongs to its parent.
        if rep is None or self._off or self._busy or os.getpid() != self._pid:
            return
        seconds, share = _PENDING_BUDGET if pending else _BUDGET
        if not late and self._spent > seconds + share * (now - self._since):
            self._catch_up_later()
            return
        self._busy = True
        try:
            self._sync(rep, now)
        except Exception:  # a full disk, a read-only folder...: the program must not notice
            self._off = True
        finally:
            self._busy = False
            self._spent += time.perf_counter() - now

    def saved(self) -> None:
        """The report is safely on disk. There is no copy until something new is recorded."""
        self._off = self.keep = False
        self._cancel()
        self._close(delete=True)

    def release(self) -> None:
        """This report is done with: stop for good, and delete the copy unless it is the only one."""
        self._off = True
        self._cancel()
        self._close(delete=not self.keep)

    # -- the file --------------------------------------------------------------------

    def _open(self, rep: "HTMLReporter") -> None:
        self._filename = rep.filename
        self._folder, name = os.path.split(os.path.abspath(os.fspath(rep.filename or "report.html")))
        folder = self._folder
        # Don't create the report's folder yet: the program may be about to, and may expect
        # it not to exist. Until then, use the closest folder that does.
        while not os.path.isdir(folder):
            folder, last = os.path.dirname(folder), folder
            if folder == last:
                raise FileNotFoundError(self._folder)
        stem, ext = os.path.splitext(name)
        for n in range(1, _MAX_COPIES + 1):
            path = os.path.join(folder, f"{stem}.partial{'' if n == 1 else f'-{n}'}{ext or '.html'}")
            fd = _claim(path)
            if fd is not None:
                info = os.fstat(fd)
                self._fd, self.path, self._size, self._links = fd, path, info.st_size, info.st_nlink
                _on_disk.add(self)
                return
        raise PermissionError(folder)

    def _close(self, delete: bool) -> None:
        fd, path = self._fd, self.path
        self._fd = self.path = None
        self._cursor = _Cursor()
        _on_disk.discard(self)
        if os.getpid() != self._pid:
            delete = False
        if delete and path is not None:
            try:
                os.unlink(path)
            except OSError:
                pass
        if fd is None:
            return
        try:
            if delete and os.fstat(fd).st_nlink:
                # Its folder was renamed, or another program has it open. If it can't be
                # deleted, it should at least not look like a run that was killed.
                self._write(fd, 0, _ENDED)
        except OSError:
            pass
        finally:
            os.close(fd)

    def _write(self, fd: int, at: int, data: bytes) -> None:
        """Replace everything from file offset *at* on."""
        end = at + len(data)
        self._size = max(self._size, end)
        os.lseek(fd, at, os.SEEK_SET)
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        if end < self._size:
            os.ftruncate(fd, end)
            self._size = end

    def _look(self) -> None:
        """Start a new file if the program deleted ours, or has created the folder it belongs in."""
        assert self._fd is not None and self.path is not None
        if os.fstat(self._fd).st_nlink < self._links:  # not "== 0": some network drives always say 0
            self._close(delete=False)
        elif os.path.dirname(self.path) != self._folder and os.path.isdir(self._folder):
            self._close(delete=True)

    # -- its content -----------------------------------------------------------------

    def _sync(self, rep: "HTMLReporter", now: float) -> None:
        if self._fd is not None and now - self._looked > _LOOK_EVERY:
            self._looked = now
            self._look()
        if self._fd is not None and rep.filename != self._filename:
            self._close(delete=True)
        if self._fd is None:
            self._open(rep)
        assert self._fd is not None
        probe = (rep.run_info or {}).get("git")
        top = (rep.title, rep.theme, probe.info if probe is not None else None)
        if top != self._top or len(rep.entries) < self._cursor.entries:
            self._cursor = _Cursor()  # the top of the page changed: write it all again
        if not self._cursor.end:
            # Through a proxy, because this object must not keep its report alive.
            self._top, self._page = top, render.Page(weakref.proxy(rep), unfinished=True)
        page = self._page
        assert page is not None

        end, entry, lines, tail_at, tail_from, tail_to, label, in_console, in_section = self._cursor
        start = end
        chunks: List[bytes] = []

        def add(html: str) -> None:
            nonlocal end
            data = html.encode("utf-8", "backslashreplace")
            chunks.append(data)
            end += len(data)

        if not end:
            add(page.top())
        entries = rep.entries
        while entry < len(entries):
            e = entries[entry]
            if e["type"] == "console":
                if not in_console:
                    in_console = True
                    add(page.console_start(f"e{entry}"))
                for line in e["lines"][lines:]:
                    html, label = page.console_line(line, label)
                    add(html)
                lines = len(e["lines"])
                tail = e["tail"]
                if tail:
                    seen = e["omitted"] + len(tail)
                    tail_at = tail_at or end
                    if tail_to < e["omitted"] or seen - tail_from > 2 * tail.maxlen:
                        # Only the last lines of a flood are kept: write those over the ones in the file.
                        if tail_at < start:
                            start = end = tail_at
                        tail_from = tail_to = e["omitted"]
                        label = None
                        if tail_from:
                            add(page.console_gap(tail_from))
                    new = seen - tail_to
                    for line in ([tail[-1]] if new == 1 else list(tail)[-new:] if new else ()):
                        html, label = page.console_line(line, label)
                        add(html)
                    tail_to = seen
                if entry == len(entries) - 1:
                    break  # the next line goes into this block too
                in_console, label = False, None
                lines = tail_at = tail_from = tail_to = 0
                add(render.CONSOLE_END + "\n")
            elif e["type"] == "section":
                if in_section:
                    add(render.SECTION_END)
                in_section = True
                add(page.section_start(e, entry))
            else:
                add(page.fragment(e, entry))
            entry += 1

        pending = self._pending() if rep.capturing else ()
        rest = "".join(page.console_line((time.time(), stream, text), label)[0] for stream, text in pending)
        if in_console:
            rest += render.CONSOLE_END
        elif rest:
            rest = page.console_start("pending") + rest + render.CONSOLE_END
        if in_section:
            rest += render.SECTION_END
        chunks.append((rest + page.unfinished_bottom()).encode("utf-8", "backslashreplace"))
        self._write(self._fd, start, b"".join(chunks))
        self._cursor = _Cursor(end, entry, lines, tail_at, tail_from, tail_to, label, in_console, in_section)

    # -- catching up -------------------------------------------------------------------

    def _catch_up_later(self) -> None:
        if self._timer is None:
            self._timer = threading.Timer(_BATCH_SECONDS, self._catch_up)
            self._timer.daemon = True
            self._timer.start()

    def _catch_up(self) -> None:
        rep = self._rep()
        if rep is not None:
            with rep._lock:
                if self._timer is not None:  # else the report was saved in the meantime
                    self._timer = None
                    self.update(late=True)

    def _cancel(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None


def _claim(path: str) -> Optional[int]:
    """Open *path* for this process alone, or return None if another program is using it.

    A copy left by a run that was killed is free to use. On Windows the file is opened so
    that it can still be deleted: a program that clears its output folder keeps working.
    """
    if os.name == "nt":
        import _winapi
        import msvcrt

        try:
            handle = _winapi.CreateFile(path, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE,
                                        1 | 4,  # FILE_SHARE_READ | FILE_SHARE_DELETE
                                        0, 4, 0x80, 0)  # OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL
        except PermissionError:
            return None
        return msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)

    import fcntl

    for _ in range(3):
        try:
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o666)
        except PermissionError:
            return None
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
        except OSError:  # this file system has no locks: do without
            return fd
        if os.fstat(fd).st_nlink or os.path.exists(path):
            return fd
        os.close(fd)  # its owner finished and deleted it at this very moment: try again
    return None
