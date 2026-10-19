import os
import re
import subprocess
import sys
import textwrap
from html.parser import HTMLParser
from pathlib import Path

import pytest

import html_report
from html_report import capture

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _reset_html_report():
    yield
    capture.stop_all()
    html_report._reporter = None
    html_report._runner = None


@pytest.fixture
def run_py(tmp_path):
    """Run Python source in a fresh interpreter (cwd = tmp_path); returns CompletedProcess."""

    def run(source, *args, cli=None, timeout=120):
        script = tmp_path / "script.py"
        script.write_text(textwrap.dedent(source), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(REPO), os.environ.get("PYTHONPATH")])),
                   PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
        cmd = [sys.executable]
        if cli is not None:
            cmd += ["-m", "html_report", *cli]
        cmd += [str(script), *args]
        return subprocess.run(cmd, cwd=tmp_path, env=env, capture_output=True, text=True,
                              encoding="utf-8", timeout=timeout)

    return run


class _TagChecker(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            self.errors.append(f"unexpected </{tag}> with open tags {self.stack[-4:]}")


def assert_well_formed(page: str) -> None:
    checker = _TagChecker()
    checker.feed(page)
    assert not checker.errors, checker.errors[:5]
    assert not checker.stack, f"unclosed tags: {checker.stack[-5:]}"


def body(page: str) -> str:
    """The report without its inline CSS and JS (so assertions can't match the stylesheet)."""
    return page.split("</style>", 1)[1].split("<script>", 1)[0]


def status_of(page: str) -> str:
    match = re.search(r'class="status st-(\w+)"', page)
    assert match, "no status badge in the report"
    return match.group(1)


def console_lines(rep):
    """[(stream, text)] for every captured console line, in order."""
    lines = []
    for entry in rep.entries:
        if entry["type"] == "console":
            for _, stream, text in list(entry["lines"]) + list(entry["tail"] or ()):
                lines.append((stream, text))
    return lines
