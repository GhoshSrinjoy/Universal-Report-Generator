"""``python -m html_report script.py [args]``: run a script unchanged and save its report."""
from __future__ import annotations

import argparse
import os
import runpy
import sys
import traceback
import webbrowser
from pathlib import Path
from typing import List, Optional, Tuple

import html_report
from html_report import capture
from html_report.render import THEMES
from html_report.reporter import HTMLReporter

_VALUE_OPTIONS = {"-o", "--output", "-t", "--title", "--theme"}
_USAGE = ("python -m html_report [options] script.py [args ...]\n"
          "       python -m html_report [options] -m module [args ...]")


def _split(argv: List[str]) -> Tuple[List[str], Optional[Tuple[str, str]], List[str]]:
    """Split argv into (our options, (kind, target), target's args), the way python does."""
    ours: List[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "-m" and i + 1 < len(argv):
            return ours, ("module", argv[i + 1]), argv[i + 2:]
        if arg == "--" and i + 1 < len(argv):
            return ours, ("script", argv[i + 1]), argv[i + 2:]
        if not arg.startswith("-"):
            return ours, ("script", arg), argv[i + 1:]
        ours.append(arg)
        if arg in _VALUE_OPTIONS and i + 1 < len(argv):
            ours.append(argv[i + 1])
            i += 1
        i += 1
    return ours, None, []


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m html_report", usage=_USAGE,
        description="Run a Python script unchanged and save everything it prints, logs and plots "
                    "(and any crash) as one HTML report.")
    parser.add_argument("-o", "--output", metavar="FILE", help="report file (default: <script>_report.html)")
    parser.add_argument("-t", "--title", help="report title (default: the script name)")
    parser.add_argument("--theme", choices=THEMES, default="auto", help="colour theme (default: auto)")
    parser.add_argument("--open", action="store_true", help="open the report in a browser when done")
    parser.add_argument("--no-logging", action="store_true", help="don't record logging module output")
    parser.add_argument("--no-partial", action="store_true",
                        help="don't keep an unfinished copy on disk while the script runs")
    parser.add_argument("--picture-plots", action="store_true",
                        help="add plots as pictures instead of interactive charts")
    return parser


def _strip_runner_frames(tb):
    """Drop this module's and runpy's frames so the traceback starts in the user's script."""
    while tb is not None and tb.tb_frame.f_globals.get("__name__") in (__name__, runpy.__name__):
        tb = tb.tb_next
    return tb


def main(argv: Optional[List[str]] = None) -> int:
    ours, target, args = _split(list(sys.argv[1:] if argv is None else argv))
    parser = _parser()
    opts = parser.parse_args(ours)
    if target is None:
        parser.error("missing the script (or -m module) to run")
    kind, name = target
    if kind == "script":
        path = os.path.abspath(name)
        if not os.path.exists(path):
            parser.error(f"can't open file {name!r}")
        stem = Path(path).stem if os.path.isfile(path) else Path(path).name
        title = opts.title or os.path.basename(name)
        sys.argv = [name, *args]
        sys.path[0] = path if os.path.isdir(path) else os.path.dirname(path)
    else:
        stem = name.rsplit(".", 1)[-1]
        title = opts.title or f"python -m {name}"
        sys.argv = [name, *args]
    output = opts.output or f"{stem}_report.html"

    rep = HTMLReporter(title, opts.theme, filename=output, autosave=False, capture_logging=not opts.no_logging,
                       partial=not opts.no_partial, interactive_plots=not opts.picture_plots)
    html_report._runner = html_report._reporter = rep
    rep.start()
    code = 0
    try:
        if kind == "script":
            runpy.run_path(path, run_name="__main__")
        else:
            runpy.run_module(name, run_name="__main__", alter_sys=True)
    except SystemExit as exc:
        code = html_report._exit_status(exc.code)
        if exc.code is not None and not isinstance(exc.code, int):
            print(exc.code, file=sys.stderr)  # what python itself does with sys.exit("message")
    except BaseException as exc:  # noqa: B902 - the report must record every way the run can end
        tb = _strip_runner_frames(exc.__traceback__)
        rep._record_exception(type(exc), exc, tb, fatal=True)
        with capture.passthrough():
            traceback.print_exception(type(exc), exc, tb)
        code = 130 if isinstance(exc, KeyboardInterrupt) else 1
    finally:
        rep.exit_code = code
        rep.stop()
        html_report._runner = None

    try:
        saved = rep.save(output, announce=False)
    except OSError as exc:
        print(rep._save_error(output, exc), file=sys.stderr)
        return code or 1
    print(f"html_report: report saved to {saved}", file=sys.stderr)
    if opts.open:
        webbrowser.open(Path(os.path.abspath(saved)).as_uri())
    return code
