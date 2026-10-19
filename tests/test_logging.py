"""logging and warnings become structured entries, without duplicates or lost terminal output."""
from pathlib import Path

from .conftest import body


def report_body(tmp_path, name="r.html"):
    return body((Path(tmp_path) / name).read_text(encoding="utf-8"))


def test_logging_configured_before_init(run_py, tmp_path):
    proc = run_py("""
        import logging, html_report as report
        logging.basicConfig(level=logging.INFO)
        report.init(filename="r.html")
        logging.getLogger("etl.load").info("loaded %d rows", 42)
    """)
    assert "INFO:etl.load:loaded 42 rows" in proc.stderr  # terminal output unchanged
    page = report_body(tmp_path)
    assert 'data-f="info"' in page and "loaded 42 rows" in page and "etl.load" in page
    assert page.count("loaded 42 rows") == 1  # not duplicated as console output


def test_basic_config_after_init_still_works(run_py, tmp_path):
    proc = run_py("""
        import logging, html_report as report
        report.init(filename="r.html")
        print("handlers before:", logging.root.handlers)
        logging.basicConfig(level=logging.DEBUG, format="%(levelname)s|%(message)s")
        logging.debug("tiny detail")
        logging.error("something broke")
    """)
    assert "handlers before: []" in proc.stdout  # init() doesn't make logging look configured
    assert "DEBUG|tiny detail" in proc.stderr and "ERROR|something broke" in proc.stderr
    page = report_body(tmp_path)
    assert page.count("something broke") == 1 and page.count("tiny detail") == 1
    assert 'data-f="debug"' in page and 'data-f="error"' in page
    assert 'class="ln err"' not in page


def test_unconfigured_logging_still_prints_warnings(run_py, tmp_path):
    proc = run_py("""
        import logging, html_report as report
        report.init(filename="r.html")
        logging.warning("disk almost full")
        logging.info("not shown: below the default WARNING level")
    """)
    assert "disk almost full" in proc.stderr
    page = report_body(tmp_path)
    assert page.count("disk almost full") == 1 and 'data-f="warning"' in page
    assert "not shown" not in page


def test_non_propagating_logger_is_captured(run_py, tmp_path):
    proc = run_py("""
        import logging, sys, html_report as report
        log = logging.getLogger("isolated")
        log.propagate = False
        log.addHandler(logging.StreamHandler(sys.stdout))
        log.setLevel(logging.INFO)
        report.init(filename="r.html")
        log.info("kept to itself")
    """)
    assert "kept to itself" in proc.stdout
    page = report_body(tmp_path)
    assert page.count("kept to itself") == 1 and "isolated" in page


def test_capture_logging_can_be_turned_off(run_py, tmp_path):
    run_py("""
        import logging, html_report as report
        report.init(filename="r.html", capture_logging=False)
        logging.warning("plain stderr")
    """)
    page = report_body(tmp_path)
    assert 'data-f="warning"' not in page
    assert 'class="ln err"' in page and "plain stderr" in page


def test_logged_exception_keeps_its_traceback(run_py, tmp_path):
    run_py("""
        import logging, html_report as report
        report.init(filename="r.html")
        try:
            int("x")
        except ValueError:
            logging.exception("parse failed")
    """)
    page = report_body(tmp_path)
    assert "parse failed" in page and "invalid literal for int()" in page
    assert page.count("Traceback (most recent call last)") == 1


def test_warnings_are_recorded_as_warnings(run_py, tmp_path):
    proc = run_py("""
        import warnings, html_report as report
        report.init(filename="r.html")
        warnings.warn("careful")
    """)
    assert "UserWarning: careful" in proc.stderr  # still shown in the terminal
    page = report_body(tmp_path)
    assert "UserWarning: careful" in page and 'data-f="warning"' in page
    assert 'class="ln err"' not in page
