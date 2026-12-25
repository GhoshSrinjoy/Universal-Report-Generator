"""The README shows the version of the package it describes."""
from html_report import __version__

from .conftest import REPO


def test_the_version_badge_is_up_to_date():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert f"[![Version {__version__}](https://img.shields.io/badge/version-{__version__}-" in readme
