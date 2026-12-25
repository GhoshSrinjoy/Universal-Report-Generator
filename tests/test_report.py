"""Report content and rendering: escaping, logs, code, structure, saving."""
import html
import logging
import re

import pytest

import html_report
from html_report.render import fmt_duration, fmt_offset, highlight
from html_report.reporter import HTMLReporter

from .conftest import assert_well_formed, status_of


def new_reporter(**kwargs):
    kwargs.setdefault("run_info", False)
    kwargs.setdefault("autosave", False)
    return HTMLReporter(**kwargs)


EVIL = '<script>alert("x")</script> & <b>'


def test_all_user_text_is_escaped():
    rep = new_reporter(title=EVIL).start()
    print(EVIL)
    rep.info(EVIL, metadata={EVIL: EVIL})
    rep.section(EVIL)
    rep.code(EVIL, language=EVIL, title=EVIL)
    rep.table({EVIL: [EVIL]}, title=EVIL)
    rep.log("x", level=EVIL)
    rep.stop()
    page = rep.generate_html()
    assert "<script>alert" not in page
    assert "<b>" not in page
    assert html.escape(EVIL) in page
    assert_well_formed(page)


def test_every_entry_type_renders_well_formed_html(tmp_path):
    rep = new_reporter(title="All kinds").start()
    print("console line")
    rep.debug("d")
    rep.info("i", metadata={"rows": 3, "nested": {"a": [1, 2]}})
    rep.success("s")
    rep.warning("w")
    rep.error("e")
    rep.section("Tables")
    rep.table([["Name", "Age"], ["Alice", 25]], title="People")
    rep.table([], title="Nothing")
    rep.section("Code")
    rep.code("def f():\n    return 1\n")
    try:
        {}["missing"]
    except KeyError:
        rep.exception("lookup failed")
    rep.section("Empty section")
    rep.stop()
    page = rep.generate_html()
    assert_well_formed(page)
    assert page.count('<details class="sec"') == 3
    assert page.count('<li><a href="#s') == 3  # sidebar links to each section
    assert page.count("Nothing was recorded in this section.") == 1


def test_metadata_is_rendered():
    rep = new_reporter()
    rep.log("Processing file", metadata={"rows_processed": 10000})
    page = rep.generate_html()
    assert "rows_processed" in page and "10000" in page


def test_success_exception_and_numeric_levels():
    rep = new_reporter()
    rep.success("trained")
    try:
        1 / 0
    except ZeroDivisionError:
        rep.exception()
    rep.log("numeric", level=logging.WARNING)
    rep.error("plain")
    levels = [(e["level"], e["message"]) for e in rep.entries]
    assert levels[0] == ("SUCCESS", "trained")
    assert levels[1] == ("ERROR", "ZeroDivisionError: division by zero")
    assert "ZeroDivisionError" in rep.entries[1]["traceback"]
    assert levels[2] == ("WARNING", "numeric")
    assert "traceback" not in rep.entries[3]


def test_header_counts_errors_and_warnings_with_links():
    rep = new_reporter()
    rep.warning("careful")
    rep.error("broken")
    rep.error("broken again")
    page = rep.generate_html()
    assert re.search(r'<a class="chip err" href="#e1">2 errors</a>', page)
    assert re.search(r'<a class="chip warn" href="#e0">1 warning</a>', page)


def test_status_reflects_how_the_run_ended():
    rep = new_reporter()
    assert rep.status == "completed"
    rep.exit_code = 0
    assert rep.status == "success"
    rep.exit_code = 3
    assert rep.status == "failed"
    try:
        raise KeyboardInterrupt
    except KeyboardInterrupt as exc:
        rep._record_exception(type(exc), exc, exc.__traceback__, fatal=True)
    assert rep.status == "interrupted"
    assert status_of(rep.generate_html()) == "interrupted"


@pytest.mark.parametrize("theme", ["light", "dark", "auto"])
def test_theme_attribute(theme):
    assert f'data-theme="{theme}"' in new_reporter(theme=theme).generate_html()


def test_unknown_theme_falls_back_to_light():
    assert 'data-theme="light"' in new_reporter(theme="neon").generate_html()


def test_run_info_appears_in_the_header():
    rep = HTMLReporter(autosave=False)
    page = rep.generate_html()
    assert "Python" in page and "Command" in page and "Directory" in page


def test_save_creates_folders_and_leaves_no_temp_files(tmp_path):
    rep = new_reporter()
    target = tmp_path / "nested" / "dir" / "out.html"
    assert rep.save(target, announce=False) == str(target)
    assert target.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert [p.name for p in target.parent.iterdir()] == ["out.html"]


def test_code_is_dedented_and_highlighted():
    rep = new_reporter()
    rep.code("""
        def greet(name):
            # say hi
            return f"hi {name}" + '<b>'
    """)
    content = rep.entries[0]["content"]
    assert content.startswith("def greet")
    page = rep.generate_html()
    assert '<span class="tk-k">def</span> <span class="tk-f">greet</span>' in page
    assert '<span class="tk-c"># say hi</span>' in page


@pytest.mark.parametrize("source", [
    'x = "<tag>" + \'quote\'  # comment & more\n',
    "def f(a, *b, **c):\n\treturn [i ** 2 for i in range(10) if i % 2]\n",
    'value = f"{x!r:>{width}} {{literal}}"\nprint(value)\n',
    "s = '''multi\nline'''\n@decorator\nclass K(Base):\n    pass\n",
    "unicode = 'héllo → 世界'\n",
    "broken = (1, 2\n",
    "  bad indent\n x\n",
    "open('caf\udce9')\n",
])
def test_highlighting_never_changes_the_code(source):
    rendered = highlight(source, "python")
    assert html.unescape(re.sub(r"<[^>]+>", "", rendered)) == source


def test_other_languages_are_escaped_not_highlighted():
    assert highlight("<div>", "html") == "&lt;div&gt;"


def test_time_formatting():
    assert fmt_offset(0) == "+0:00.0"
    assert fmt_offset(59.96) == "+1:00.0"
    assert fmt_offset(3725.25) == "+1:02:05.2"
    assert fmt_duration(0.25) == "250 ms"
    assert fmt_duration(12.34) == "12.3 s"
    assert fmt_duration(125) == "2 min 05 s"
    assert fmt_duration(7380) == "2 h 03 min"


def test_ansi_colour_codes_are_stripped():
    rep = new_reporter().start()
    print("\x1b[31mred\x1b[0m text")
    rep.stop()
    page = rep.generate_html()
    assert "red text" in page and "\x1b" not in page


def test_auto_start_warns_but_still_works():
    with pytest.warns(UserWarning, match="no report was started"):
        html_report.info("hello")
    rep = html_report.get_reporter()
    assert rep.capturing and rep.entries[-1]["message"] == "hello"


def test_stop_without_a_report_does_nothing():
    html_report.stop()
    assert html_report._reporter is None
