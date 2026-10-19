"""How a run ends: crashes, autosave at exit, context manager, threads (fresh interpreters)."""
from pathlib import Path

from .conftest import status_of


def read(tmp_path, name):
    return (Path(tmp_path) / name).read_text(encoding="utf-8")


def test_context_manager_records_an_uncaught_exception(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        with report.report(filename="crash.html"):
            print("step 1 ok")
            1 / 0
    """)
    assert proc.returncode == 1
    assert "ZeroDivisionError" in proc.stderr  # still raised normally
    page = read(tmp_path, "crash.html")
    assert "step 1 ok" in page and "ZeroDivisionError" in page and status_of(page) == "failed"


def test_context_manager_success_status(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        with report.report(title="Fine", filename="ok.html"):
            print("all good")
    """)
    assert proc.returncode == 0, proc.stderr
    assert status_of(read(tmp_path, "ok.html")) == "success"


def test_crash_in_init_mode_still_writes_the_report(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        report.init("Crashy", filename="out/crash.html")
        print("working...")
        raise RuntimeError("boom")
    """)
    assert proc.returncode == 1
    assert proc.stderr.count("Traceback (most recent call last)") == 1
    page = read(tmp_path, "out/crash.html")
    assert "working..." in page and "RuntimeError" in page and "boom" in page and status_of(page) == "failed"
    # The traceback shows once (in the exception card), not again as console output.
    assert page.count("Traceback (most recent call last)") == 1


def test_unsaved_report_is_written_at_exit(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        report.init()
        print("hello")
    """)
    assert proc.returncode == 0, proc.stderr
    assert "Report saved to report.html" in proc.stdout
    page = read(tmp_path, "report.html")
    assert "hello" in page and status_of(page) == "completed"


def test_saved_report_is_not_rewritten_at_normal_exit(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        report.init()
        print("before save")
        report.save("a.html")
        print("after save")
    """)
    assert proc.returncode == 0, proc.stderr
    page = read(tmp_path, "a.html")
    assert "before save" in page and "after save" not in page


def test_autosave_can_be_turned_off(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        report.init(autosave=False)
        raise SystemExit("bye")
    """)
    assert proc.returncode == 1
    assert not list(Path(tmp_path).glob("*.html"))


def test_keyboard_interrupt_is_reported_as_interrupted(run_py, tmp_path):
    run_py("""
        import html_report as report
        report.init(filename="int.html")
        raise KeyboardInterrupt
    """)
    assert status_of(read(tmp_path, "int.html")) == "interrupted"


def test_failed_save_does_not_hide_the_real_exception(run_py, tmp_path):
    (Path(tmp_path) / "taken").mkdir()
    proc = run_py("""
        import html_report as report
        with report.report(filename="taken"):   # a directory: saving will fail
            raise ValueError("the real problem")
    """)
    assert proc.returncode == 1
    assert "ValueError: the real problem" in proc.stderr
    assert "could not save the report" in proc.stderr


def test_exception_in_a_thread_is_recorded(run_py, tmp_path):
    proc = run_py("""
        import threading, html_report as report
        report.init(filename="t.html")
        def work():
            raise LookupError("thread failed")
        t = threading.Thread(target=work, name="worker-1")
        t.start(); t.join()
        print("main continues")
    """)
    assert proc.returncode == 0
    assert "LookupError" in proc.stderr  # still printed as usual
    page = read(tmp_path, "t.html")
    assert "Exception in thread worker-1" in page and "main continues" in page
    assert status_of(page) == "completed"  # a thread failure doesn't fail the run


def test_import_does_not_load_heavy_libraries_or_change_anything(run_py):
    proc = run_py("""
        import sys
        before = (sys.stdout, sys.stderr, sys.excepthook)
        import html_report
        print(sorted(m for m in ("pandas", "matplotlib", "numpy") if m in sys.modules))
        print((sys.stdout, sys.stderr, sys.excepthook) == before)
    """)
    assert proc.stdout.split() == ["[]", "True"], proc.stderr
