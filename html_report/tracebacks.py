"""An exception as data: every step of its traceback with the code around it, for the report to lay out.

This is recorded when the exception happens, because source files can change while a program runs.
The values of variables are left out on purpose: they can hold passwords, and reports get shared.
"""
from __future__ import annotations

import linecache
import os
import traceback
from typing import Any, Dict, List, Optional, Tuple

_AROUND = 2  # lines of code before and after the one that failed
_FIRST_STEPS, _LAST_STEPS = 10, 30  # of a very long traceback
_MAX_ERRORS = 8  # in a chain of "caused by"
_PACKAGE = os.path.dirname(os.path.abspath(__file__))
_STDLIB = os.path.dirname(os.path.abspath(os.__file__))


def describe(etype, value, tb) -> Tuple[str, List[Dict[str, Any]]]:
    """The traceback as Python prints it, and as data: the exception itself, then those that led to it."""
    te = traceback.TracebackException(etype, value, tb)
    text = "".join(te.format()).rstrip()
    try:
        return text, _errors(te)
    except Exception:  # the text says it all, if less nicely
        return text, []


def _errors(te) -> List[Dict[str, Any]]:
    errors: List[Dict[str, Any]] = []
    how = ""
    while te is not None and len(errors) < _MAX_ERRORS:
        if getattr(te, "exceptions", None):
            return []  # an exception group is a tree, which the text shows best
        said = "".join(te.format_exception_only()).rstrip().split("\n")
        while len(said) > 1 and said[0].startswith("  "):  # where a SyntaxError is: that becomes a step
            del said[0]
        name, _, message = "\n".join(said).partition(": ")
        errors.append({"how": how, "type": name, "message": message, "steps": _steps(te)})
        if te.__cause__ is not None:
            how, te = "cause", te.__cause__
        elif te.__context__ is not None and not te.__suppress_context__:
            how, te = "context", te.__context__
        else:
            te = None
    return errors


def _steps(te) -> List[Dict[str, Any]]:
    frames: List[List[Any]] = []  # [frame, how many times in a row]
    for frame in te.stack:
        if frames and (frame.filename, frame.lineno, frame.name) == (
                frames[-1][0].filename, frames[-1][0].lineno, frames[-1][0].name):
            frames[-1][1] += 1  # a function calling itself
        else:
            frames.append([frame, 1])
    left_out = len(frames) - _FIRST_STEPS - _LAST_STEPS
    if left_out > 1:
        frames[_FIRST_STEPS:-_LAST_STEPS] = []
    steps = [_step(frame, times) for frame, times in frames]
    if left_out > 1:
        steps.insert(_FIRST_STEPS, {"left_out": left_out})
    if getattr(te, "text", None) and getattr(te, "lineno", None):  # a SyntaxError
        steps.append(_syntax_step(te))
    return steps


def _step(frame, times: int) -> Dict[str, Any]:
    package, line = package_of(frame.filename), frame.lineno or 0
    around = 0 if package else _AROUND
    last = getattr(frame, "end_lineno", None) or line  # Python 3.11+ knows which part of the code failed
    if last > line + 5:
        last = line
    source = linecache.getlines(frame.filename)
    code = [(n, source[n - 1].rstrip().expandtabs(4), line <= n <= last)
            for n in range(max(1, line - around), min(len(source), last + around) + 1)]
    start, end = getattr(frame, "colno", None), getattr(frame, "end_colno", None)
    exact = source[line - 1] if 0 < line <= len(source) else ""
    part = None
    if last == line and start is not None and end is not None and exact.isascii() and "\t" not in exact:
        if end - start < len(exact.strip()):  # marking the whole line would say nothing
            part = (start, end)
    return _tidy({"file": frame.filename, "line": line, "func": frame.name, "package": package,
                  "times": times, "code": code, "part": part})


def _syntax_step(te) -> Dict[str, Any]:
    text, line = te.text.rstrip("\n").expandtabs(4), int(te.lineno)
    part = None
    if te.offset and te.offset > 0:
        end = getattr(te, "end_offset", None) or 0
        part = (te.offset - 1, max(te.offset, end - 1))
    return _tidy({"file": te.filename or "<string>", "line": line, "func": None, "package": None,
                  "times": 1, "code": [(line, text, True)], "part": part})


def _tidy(step: Dict[str, Any]) -> Dict[str, Any]:
    """Drop blank lines at the edges and the indentation that all lines share."""
    code = step["code"]
    while code and not code[0][1] and not code[0][2]:
        del code[0]
    while code and not code[-1][1] and not code[-1][2]:
        del code[-1]
    indent = min((len(text) - len(text.lstrip()) for _, text, _ in code if text), default=0)
    step["code"] = [(n, text[indent:], failed) for n, text, failed in code]
    if step["part"]:
        step["part"] = (max(0, step["part"][0] - indent), max(1, step["part"][1] - indent))
    return step


def package_of(filename: str) -> Optional[str]:
    """The installed package a file belongs to, or None for the user's own code."""
    path = filename.replace("\\", "/")
    for folder in ("/site-packages/", "/dist-packages/"):
        if folder in path:
            return path.rsplit(folder, 1)[1].split("/")[0].split(".")[0]
    if filename.startswith("<frozen ") or _inside(filename, _STDLIB):
        return "the standard library"
    return "html_report" if _inside(filename, _PACKAGE) else None


def short_path(filename: str, folder: str) -> str:
    """*filename* the way people talk about it: from *folder* or its package on, or else just its name."""
    for base in (folder, _STDLIB):
        if base and _inside(filename, base) and "site-packages" not in filename:
            return filename[len(base):].lstrip("\\/")
    path = filename.replace("\\", "/")
    for part in ("/site-packages/", "/dist-packages/", "/"):
        if part in path:
            return path.rsplit(part, 1)[1]
    return filename


def _inside(filename: str, folder: str) -> bool:
    return os.path.normcase(filename).startswith(os.path.normcase(folder).rstrip(os.sep) + os.sep)
