"""The page around the entries: timeline, side panel, figures, colours, and text that can't be encoded."""
import datetime as dt
import re
from pathlib import Path

import pytest

import html_report
from html_report.reporter import HTMLReporter

from .conftest import assert_well_formed, body

CSS = (Path(html_report.__file__).parent / "assets" / "report.css").read_text(encoding="utf-8")


def page_of(*events, seconds):
    """The page of a run that took that long, with *events* like ``(1.5, "section", "Load")``."""
    rep = HTMLReporter(run_info=False, autosave=False)
    for at, kind, text in events:
        getattr(rep, kind)(text)
        rep.entries[-1]["ts"] = rep._t0 + at
    rep.end_time = rep.start_time + dt.timedelta(seconds=seconds)
    page = rep.generate_html()
    assert_well_formed(page)
    return body(page)


def blocks(page):
    found = re.findall(r'<a class="tl-b[^"]*" href="#(\w+)" style="left:([\d.]+)%;width:([\d.]+)%">', page)
    return [(target, float(left), float(width)) for target, left, width in found]


def marks(page):
    return re.findall(r'<a class="mk (\w+)[^"]*" href="#(\w+)" style="left:([\d.]+)%"><span class="tip"><b>(.*?)</b>', page)


# -- timeline ----------------------------------------------------------------

def test_timeline_shows_where_the_time_went():
    page = page_of((2, "section", "Load"), (3, "warning", "careful"), (5, "section", "Train"), (9, "error", "broken"), seconds=10)
    assert blocks(page) == [("top", 0, 20), ("s0", 20, 30), ("s2", 50, 50)]
    assert marks(page) == [("warning", "e1", "30.00", "1 warning"), ("error", "e3", "90.00", "1 error")]
    assert "<b>Before the first section</b> 2.0 s, 20% of the run" in page
    assert "<b>Train</b> 5.0 s, 50% of the run" in page


@pytest.mark.parametrize("events, seconds", [
    ([(0, "section", "Load"), (.2, "section", "Train")], .5),  # over in a moment
    ([(0, "info", "one"), (5, "info", "two")], 10),  # no sections
    ([(0, "section", "Everything"), (5, "info", "one")], 10),  # only one
], ids=["short", "no sections", "one section"])
def test_no_timeline_that_would_say_nothing(events, seconds):
    assert 'class="tl"' not in page_of(*events, seconds=seconds)


def test_sections_too_short_to_see_share_a_block():
    page = page_of(*[(n / 1000, "section", f"Step {n}") for n in range(50)], (.05, "section", "Train"), seconds=100)
    (first, _, narrow), (second, left, wide) = blocks(page)
    assert (first, second) == ("s0", "s50") and "<b>50 sections</b>" in page
    assert narrow > .3 and narrow == pytest.approx(left, abs=.02) and left + wide == pytest.approx(100, abs=.02)


def test_marks_that_would_overlap_are_drawn_as_one():
    crowd = [(50 + n / 100, "error" if n == 3 else "warning", "x") for n in range(6)]
    page = page_of((0, "section", "Load"), (40, "section", "Train"), *crowd, (90, "warning", "x"), seconds=100)
    assert [(kind, target, what) for kind, target, _, what in marks(page)] == [
        ("error", "e5", "1 error, 5 warnings"), ("warning", "e8", "1 warning")]


# -- side panel --------------------------------------------------------------

def test_side_panel_lists_the_sections_and_folds_without_scripts():
    page = page_of((0, "section", "Load"), (1, "warning", "careful"), (2, "section", "Train"), (3, "error", "broken"), seconds=4)
    panel = re.search(r'<details class="toc" open><summary.*?</details>', page).group()
    assert re.findall(r'<a href="#(\w+)"><span class="nm">(.*?)</span>', panel) == [("top", "Overview"), ("s0", "Load"), ("s2", "Train")]
    assert re.findall(r'title="(1 \w+)"', panel) == ["1 warning", "1 error"]
    assert '<div class="layout has-toc">' in page


def test_no_side_panel_without_sections():
    page = page_of((0, "info", "one"), seconds=1)
    assert 'class="toc"' not in page and '<div class="layout">' in page


# -- figures -----------------------------------------------------------------

def test_a_few_single_values_are_shown_side_by_side():
    rep = HTMLReporter(run_info=False, autosave=False)
    rep.table({"accuracy": .95, "loss": .12}, title="Test set")
    assert rep.entries[0]["columns"] == ["Key", "Value"]  # for programs it's a table like any other
    page = body(rep.generate_html())
    assert "<div><dt>accuracy</dt><dd>0.95</dd></div><div><dt>loss</dt><dd>0.12</dd></div>" in page and "<table" not in page


@pytest.mark.parametrize("data, options", [
    ({f"value {n}": n for n in range(9)}, {}),
    ({"path": "/a/rather/long/path/to/some/file.csv", "rows": 3}, {}),
    ({"a": [1, 2], "b": [3, 4]}, {}),
    ({"a": 1, "b": 2}, {"headers": ["Name", "Count"]}),
    ([{"a": 1, "b": 2}], {}),
], ids=["many", "long", "columns", "own headers", "records"])
def test_anything_else_stays_a_table(data, options):
    rep = HTMLReporter(run_info=False, autosave=False)
    rep.table(data, **options)
    page = body(rep.generate_html())
    assert "<table" in page and 'class="figs"' not in page


# -- colours -----------------------------------------------------------------

def test_the_dark_colours_are_the_same_in_both_places():
    dark = dict(re.findall(r'\n  :root\[data-theme="(\w+)"\] \{(.*?)\n  \}', CSS, re.S))
    assert set(dark) == {"dark", "auto"} and dark["dark"] == dark["auto"]
    names = set(re.findall(r"(--[\w-]+):", dark["dark"]))
    light = set(re.findall(r"(--[\w-]+):", CSS.split(":root {", 1)[1].split("\n}", 1)[0]))
    assert light - names == {"--mono", "--sans"} and not names - light


# -- odd text ----------------------------------------------------------------

def test_text_that_cannot_be_encoded_does_not_cost_the_report(tmp_path):
    name = "caf\udce9.csv"  # how Python reads a file name that isn't UTF-8
    rep = HTMLReporter(title=name, run_info=False, autosave=False)
    rep.section(name)
    rep.info(name, metadata={name: name})
    rep.table({name: [name]}, title=name)
    rep.code(f"open('{name}')")
    try:
        raise OSError(name)
    except OSError:
        rep.exception()
    page = Path(rep.save(tmp_path / "out.html", announce=False)).read_text(encoding="utf-8")
    assert_well_formed(page)
    assert "<h1>caf\\udce9.csv</h1>" in page and "OSError: caf\\udce9.csv" in page
