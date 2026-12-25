"""How errors and warnings are shown: step by step, with the code around each step."""
import re
import sys
import textwrap

import pytest

from html_report import tracebacks
from html_report.reporter import HTMLReporter

from .conftest import assert_well_formed


def new_reporter(**kwargs):
    return HTMLReporter(run_info=False, autosave=False, **kwargs)


def raised(tmp_path, source, name="orders.py"):
    """Run *source* from a file and return the exception it raises."""
    path = tmp_path / name
    path.write_text(textwrap.dedent(source).lstrip("\n"), encoding="utf-8")
    try:
        exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), {"__name__": "orders"})
    except Exception as exc:
        # Without the frame of this function.
        return exc.with_traceback(exc.__traceback__.tb_next if exc.__traceback__.tb_next else exc.__traceback__)
    raise AssertionError("nothing was raised")


def page_with(exc, **kwargs):
    rep = new_reporter()
    rep._record_exception(type(exc), exc, exc.__traceback__, **{"fatal": True, **kwargs})
    page = rep.generate_html()
    assert_well_formed(page)
    return page


def steps(page):
    """What a reader sees of each step: (place and function, [(number, code, failed)])."""
    shown = []
    for step in re.findall('<div class="step">(.*?)</div>', page, re.S):
        head, *code = re.split("<pre>", step)
        lines = re.findall(r'<span class="cl( hit)?"><i>(\d+)</i>(.*?)</span></span>', (code or [""])[0] + "</span>", re.S)
        shown.append((text_of(head), [(int(n), text_of(line), bool(hit)) for hit, n, line in lines]))
    return shown


def text_of(markup):
    text = re.sub("<[^>]+>", "", markup)
    for entity, char in (("&#x27;", "'"), ("&quot;", '"'), ("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&")):
        text = text.replace(entity, char)
    return text


BROKEN = """
    def total(rows):
        # Add up the amounts.
        result = 0
        for row in rows:
            result += row["amount"]
        return result


    total([{"amount": 1}, {}])
"""


def test_each_step_shows_the_code_around_it(tmp_path):
    first, last = steps(page_with(raised(tmp_path, BROKEN)))
    assert first == ("orders.py:9 in <module>", [(9, 'total([{"amount": 1}, {}])', True)])
    assert last == ("orders.py:5 in total", [
        (3, "result = 0", False), (4, "for row in rows:", False), (5, '    result += row["amount"]', True),
        (6, "return result", False)])


def test_the_code_is_the_code_that_ran(tmp_path):
    exc = raised(tmp_path, BROKEN)
    rep = new_reporter()
    rep._record_exception(type(exc), exc, exc.__traceback__, fatal=False)
    (tmp_path / "orders.py").write_text("edited while the program was still running\n" * 20, encoding="utf-8")
    assert 'result += row["amount"]' in text_of(rep.generate_html())


def test_values_of_variables_stay_out_of_the_report(tmp_path):
    exc = raised(tmp_path, """
        import base64
        def connect(password):
            return 1 / 0
        connect(base64.b64decode("aHVudGVyMg==").decode())
    """)
    assert exc.__traceback__.tb_next.tb_frame.f_locals["password"] == "hunter2"
    assert "hunter2" not in page_with(exc)


def test_the_plain_text_is_there_once_for_copying(tmp_path):
    page = page_with(raised(tmp_path, BROKEN))
    assert page.count("Traceback (most recent call last)") == 1
    assert '<button type="button" class="btn copy" hidden>' in page


def test_other_peoples_code_is_folded(tmp_path):
    exc = raised(tmp_path, """
        import json
        json.loads("{oops}")
    """)
    page = page_with(exc)
    folded = re.search(r"<details><summary>3 steps in the standard library</summary>(.*?)</details>", page, re.S).group(1)
    assert [place for place, _ in steps(folded)][0].replace("\\", "/").startswith("json/__init__.py:")
    assert steps(page)[0][0] == "orders.py:2 in <module>"
    assert "<details><summary>1 step in the standard library" not in page


def test_the_header_names_the_last_step_in_your_own_code(tmp_path):
    page = page_with(raised(tmp_path, "import json\njson.loads('{oops}')\n"))
    banner = re.search('<p class="fail">.*?</p>', page, re.S).group(0)
    assert text_of(banner).startswith("JSONDecodeError: Expecting property name") and text_of(banner).endswith(" at orders.py:2")


def test_steps_that_are_all_in_a_library_are_shown(tmp_path):
    exc = raised(tmp_path, "import json\njson.loads('{oops}')\n")
    page = page_with(exc.with_traceback(exc.__traceback__.tb_next))
    assert len(steps(page)) == 3 and "steps in the standard library" not in page


@pytest.mark.parametrize("path, package", [
    ("/usr/lib/python3/dist-packages/yaml/loader.py", "yaml"),
    ("C:\\venv\\Lib\\site-packages\\pandas\\core\\frame.py", "pandas"),
    ("/venv/lib/python3.12/site-packages/six.py", "six"),
    ("<frozen importlib._bootstrap>", "the standard library"),
    (textwrap.__file__, "the standard library"),
    (tracebacks.__file__, "html_report"),
    ("/home/ada/site/orders.py", None), ("<string>", None), ("orders.py", None),
])
def test_whose_code_it_is(path, package):
    assert tracebacks.package_of(path) == package


def test_the_errors_behind_an_error(tmp_path):
    page = page_with(raised(tmp_path, """
        def load():
            try:
                {}["port"]
            except KeyError as error:
                raise ValueError("no port") from error
        try:
            load()
        except ValueError:
            raise RuntimeError("can't start")
    """))
    assert [text_of(p) for p in re.findall('<p class="(?:exc-title|led)">(.*?)</p>', page, re.S)] == [
        "RuntimeError: can't start", "While handling ValueError: no port", "Caused by KeyError: 'port'"]


def test_an_error_raised_from_none_hides_the_one_before(tmp_path):
    page = page_with(raised(tmp_path, """
        try:
            {}["port"]
        except KeyError:
            raise ValueError("no port") from None
    """))
    assert 'class="led"' not in page


def test_a_function_calling_itself_is_one_step(tmp_path):
    page = page_with(raised(tmp_path, """
        def down(n):
            return down(n - 1) if n else 1 / 0
        down(50)
    """))
    assert [place for place, _ in steps(page)] == ["orders.py:3 in <module>", "orders.py:2 in down, 51 times in a row"]


def test_a_very_long_traceback_leaves_out_its_middle(tmp_path):
    page = page_with(raised(tmp_path, """
        def a(n):
            return b(n - 1)
        def b(n):
            return a(n) if n else 1 / 0
        a(100)
    """))
    assert len(steps(page)) == 40 and "… 161 more steps …" in page


def test_a_syntax_error_shows_where_it_is(tmp_path):
    exc = raised(tmp_path, 'compile("total = (1 +", "rules.txt", "exec")\n')
    page = page_with(exc)
    assert steps(page)[-1] == ("rules.txt:1", [(1, "total = (1 +", True)])
    assert '<u style="left:' in page


def test_code_without_a_source_file():
    try:
        exec("1 / 0")
    except ZeroDivisionError as exc:
        assert steps(page_with(exc))[-1] == ("<string>:1 in <module>", [])


@pytest.mark.skipif(sys.version_info < (3, 11), reason="Python 3.11+ knows which part of a line failed")
def test_the_part_that_failed_is_underlined(tmp_path):
    page = page_with(raised(tmp_path, 'prices = {"a": 1}\nprint(1 + prices["b"])\n'))
    assert '<u style="left:10ch;width:11ch"></u>' in page  # prices["b"]


@pytest.mark.skipif(sys.version_info < (3, 11), reason="needs exception groups")
def test_an_exception_group_is_shown_as_text(tmp_path):
    page = page_with(raised(tmp_path, 'raise ExceptionGroup("two problems", [ValueError("one"), KeyError("two")])\n'))
    assert 'class="step"' not in page and "ValueError: one" in page and "two problems" in page


def test_an_error_without_a_readable_message(tmp_path):
    page = page_with(raised(tmp_path, """
        class Odd(Exception):
            def __str__(self):
                raise RuntimeError("no")
        raise Odd()
    """))
    assert "Odd" in page and "Uncaught exception" in page


def test_logged_errors_say_what_happened_and_unfold(tmp_path):
    rep = new_reporter()
    for message in ("order skipped", ""):
        try:
            raise raised(tmp_path, BROKEN)
        except KeyError:
            rep.exception(message)
    page = rep.generate_html()
    assert_well_formed(page)
    assert "<summary><b>KeyError</b>: &#x27;amount&#x27;</summary>" in page  # next to the message
    assert "<summary>Traceback</summary>" in page  # here the message says it already
    assert [place for place, _ in steps(page)].count("orders.py:5 in total") == 2


def test_a_flood_of_errors_keeps_the_report_small(tmp_path):
    rep, exc = new_reporter(), raised(tmp_path, BROKEN)
    for _ in range(300):
        try:
            raise exc.with_traceback(None)
        except KeyError:
            rep.exception("again")
    page = rep.generate_html()
    assert page.count('<div class="steps">') == 200
    assert page.count("Traceback (most recent call last)") == 300


def test_a_warning_shows_the_line_it_came_from(run_py, tmp_path):
    run_py("""
        import warnings, html_report as report
        report.init(filename="r.html")
        rate = "3 days old"
        warnings.warn(f"the rate is {rate}")
    """)
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    origin = re.search('<div class="from">(.*?)</div>', page, re.S).group(1)
    assert text_of(origin) == 'script.py:5warnings.warn(f"the rate is {rate}")'
    assert "UserWarning: the rate is 3 days old" in page


def test_a_traceback_the_program_printed_is_readable_in_the_console(run_py, tmp_path):
    run_py("""
        import sys, traceback, html_report as report
        report.init(filename="r.html")
        try:
            int("x")
        except ValueError:
            traceback.print_exc()
        print("ValueError: only text", file=sys.stdout)
    """)
    page = (tmp_path / "r.html").read_text(encoding="utf-8")
    assert "line <b>5</b>, in &lt;module&gt;</span>" in page and "<b>ValueError</b>: invalid literal" in page
    assert "</span>ValueError: only text</span>" in page
