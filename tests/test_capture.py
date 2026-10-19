"""Capturing stdout/stderr: whole lines, progress bars, stream ownership, proxy behaviour."""
import io
import sys

import pytest

import html_report
from html_report import capture
from html_report.capture import StreamCapture
from html_report.reporter import HTMLReporter

from .conftest import console_lines


def new_reporter(**kwargs):
    kwargs.setdefault("run_info", False)
    kwargs.setdefault("autosave", False)
    return HTMLReporter(**kwargs)


def test_print_with_several_arguments_is_one_line():
    rep = new_reporter().start()
    print("Loss:", 0.5)
    print("a", end="")
    print("b")
    print()
    rep.stop()
    assert console_lines(rep) == [("out", "Loss: 0.5"), ("out", "ab"), ("out", "")]


def test_progress_bar_keeps_only_its_final_state():
    rep = new_reporter().start()
    for i in range(1, 1001):
        sys.stderr.write(f"\r{i}/1000 [####]")
    assert len(capture._err._partial) < 50  # overwritten text is dropped as it arrives
    sys.stderr.write("\n")
    print("done\r\n", end="")
    rep.stop()
    assert console_lines(rep) == [("err", "1000/1000 [####]"), ("out", "done")]


def test_pending_partial_line_is_recorded_on_stop():
    rep = new_reporter().start()
    sys.stdout.write("no newline at the end")
    rep.stop()
    assert console_lines(rep) == [("out", "no newline at the end")]


def test_nothing_is_recorded_after_stop():
    original = sys.stdout
    rep = new_reporter().start()
    rep.stop()
    print("after stop")
    assert sys.stdout is original
    assert console_lines(rep) == []


def test_init_twice_stops_the_first_report_and_restores_stdout():
    original = sys.stdout
    first = html_report.init(autosave=False, run_info=False)
    second = html_report.init(autosave=False, run_info=False)
    assert not first.capturing and second.capturing
    print("only in the second")
    html_report.stop()
    print("in neither")
    assert sys.stdout is original
    assert console_lines(first) == []
    assert console_lines(second) == [("out", "only in the second")]


def test_reports_stopped_out_of_order_keep_working():
    original = sys.stdout
    outer, inner = new_reporter().start(), new_reporter().start()
    print("both")
    outer.stop()
    print("inner only")
    inner.stop()
    assert sys.stdout is original
    assert [t for _, t in console_lines(outer)] == ["both"]
    assert [t for _, t in console_lines(inner)] == ["both", "inner only"]


def test_console_flood_keeps_head_and_tail():
    rep = new_reporter(max_console_lines=10).start()
    for i in range(100):
        print(i)
    rep.stop()
    (block,) = [e for e in rep.entries if e["type"] == "console"]
    assert [t for _, _, t in block["lines"]] == ["0", "1", "2", "3", "4"]
    assert [t for _, _, t in block["tail"]] == ["95", "96", "97", "98", "99"]
    assert block["omitted"] == 90
    assert "90 lines omitted" in rep.generate_html()


class FakeStream:
    encoding = "cp1252"
    errors = "replace"
    buffer = io.BytesIO()

    def __init__(self):
        self.written = []

    def write(self, text):
        self.written.append(text)
        return len(text)

    def flush(self):
        pass

    def fileno(self):
        return 42

    def isatty(self):
        return True

    def reconfigure(self, **kwargs):
        return "reconfigured"


def test_stream_capture_behaves_like_the_stream_it_wraps():
    fake = FakeStream()
    cap = StreamCapture(fake, "out")
    assert cap.encoding == "cp1252" and cap.errors == "replace"
    assert cap.fileno() == 42 and cap.isatty() is True and cap.writable() is True
    assert cap.buffer is FakeStream.buffer
    assert cap.reconfigure(line_buffering=True) == "reconfigured"
    assert cap.write("hi") == 2 and fake.written == ["hi"]
    assert isinstance(cap, io.TextIOBase)
    with pytest.raises(TypeError):
        cap.write(b"bytes")


def test_stream_capture_without_a_console():
    cap = StreamCapture(None, "out")  # pythonw.exe: sys.stdout is None
    assert cap.write("lost") == 4
    assert cap.encoding == "utf-8"
    with pytest.raises(io.UnsupportedOperation):
        cap.fileno()


def test_save_message_is_not_part_of_the_report(tmp_path, capsys):
    rep = new_reporter().start()
    print("work")
    rep.save(tmp_path / "r.html")
    rep.stop()
    assert [t for _, t in console_lines(rep)] == ["work"]
    assert "Report saved to" in capsys.readouterr().out


def test_hooks_are_removed_when_the_last_report_stops():
    import logging
    import warnings

    def hooks():
        return (sys.stdout, sys.stderr, sys.excepthook, warnings.showwarning,
                logging.Logger.callHandlers, list(logging.getLogger().handlers))

    before = hooks()
    rep = new_reporter().start()
    during = hooks()
    assert during[2] is not before[2] and during[4] is not before[4]
    assert during[5] == before[5]  # the user's logging handlers are never touched
    rep.stop()
    assert hooks() == before
    assert capture._finder not in sys.meta_path


def test_a_hook_left_behind_by_another_library_stays_harmless():
    import logging
    import warnings

    html_report.init(autosave=False, run_info=False)
    logging.captureWarnings(True)  # logging wraps our showwarning hook...
    html_report.stop()
    logging.captureWarnings(False)  # ...and later puts the stale hook back
    rep = html_report.init(autosave=False, run_info=False)
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn("once")  # used to recurse forever
    html_report.stop()
    assert [e["message"] for e in rep.entries if e["type"] == "log"] == ["UserWarning: once"]
