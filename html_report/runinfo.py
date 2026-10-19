"""Facts about the current run, shown in the report header."""
from __future__ import annotations

import os
import platform
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional

_SECRET_FLAG = re.compile(r"pass(word|wd)?|pwd|secret|token|api[-_]?key|access[-_]?key|credential", re.I)
_SAFE_ARG = re.compile(r"[\w@%+=:,./\\*-]+")


def command_line(argv: List[str]) -> str:
    """*argv* as a shell command, with the values of secret-looking flags masked."""
    shown, mask_next = [], False
    for arg in argv:
        if mask_next:
            shown.append("***")
            mask_next = False
            continue
        name, eq, _ = arg.partition("=")
        if arg.startswith("-") and _SECRET_FLAG.search(name):
            if eq:
                arg = name + "=***"
            else:
                mask_next = True
        shown.append(arg)
    return " ".join(a if _SAFE_ARG.fullmatch(a) else shlex.quote(a) for a in shown)


class _GitProbe(threading.Thread):
    """Reads branch/commit/dirty state in the background so start-up isn't delayed."""

    def __init__(self, folder: str):
        super().__init__(name="html_report-git", daemon=True)
        self.folder = folder
        self.info: Optional[Dict[str, Any]] = None
        self.start()

    def run(self):
        try:
            proc = subprocess.run(
                ["git", "status", "--porcelain=v2", "--branch", "--untracked-files=no"],
                cwd=self.folder, capture_output=True, text=True, timeout=5,
                stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            return
        if proc.returncode != 0:
            return
        commit = branch = None
        dirty = False
        for line in proc.stdout.splitlines():
            if line.startswith("# branch.oid "):
                commit = line.split(" ", 2)[2]
            elif line.startswith("# branch.head "):
                branch = line.split(" ", 2)[2]
            elif line and not line.startswith("#"):
                dirty = True
        if commit and commit != "(initial)":
            self.info = {"commit": commit[:8], "branch": None if branch == "(detached)" else branch,
                         "dirty": dirty}

    def result(self, timeout: float = 2.0) -> Optional[Dict[str, Any]]:
        self.join(timeout)
        return self.info


def _find_repo(folder: str) -> Optional[str]:
    current = os.path.abspath(folder)
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def collect() -> Dict[str, Any]:
    script = sys.argv[0] if sys.argv else ""
    folder = os.path.dirname(os.path.abspath(script)) if script and os.path.isfile(script) else os.getcwd()
    try:
        host = socket.gethostname()
    except Exception:
        host = ""
    info: Dict[str, Any] = {
        "command": "python " + command_line(sys.argv) if script else "",
        "python": f"{platform.python_version()} ({platform.python_implementation()})",
        "executable": sys.executable,
        "host": host,
        "platform": platform.platform(terse=True),
        "cwd": os.getcwd(),
        "git": None,
    }
    repo = _find_repo(folder)
    if repo and shutil.which("git"):
        info["git"] = _GitProbe(repo)
    return info
