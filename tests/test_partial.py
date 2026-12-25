"""The unfinished copy (<name>.partial.html): what a killed run leaves behind, and that nothing else does."""
import multiprocessing
import os
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from html_report import partial
from html_report.reporter import HTMLReporter

from .conftest import REPO, assert_well_formed, status_of


def new_reporter(path, **kwargs):
    kwargs.setdefault("run_info", False)
    kwargs.setdefault("partial", True)
    return HTMLReporter(filename=str(path), autosave=False, **kwargs)


def files(folder):
    """Every report below *folder*, finished or not."""
    return sorted(p.relative_to(folder).as_posix() for p in Path(folder).rglob("*.html"))


def read(path):
    return Path(path).read_text(encoding="utf-8")


@pytest.fixture
def start_py(tmp_path):
    """Start Python source in a fresh interpreter and wait until it has created the file ``ready-<name>``."""
    started = []

    def start(source, name="script", cli=None):
        script = tmp_path / f"{name}.py"
        script.write_text(textwrap.dedent(source), encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(REPO), os.environ.get("PYTHONPATH")])),
                   PYTHONIOENCODING="utf-8", MPLBACKEND="Agg", READY=f"ready-{name}")
        cmd = [sys.executable] + (["-m", "html_report", *cli] if cli is not None else []) + [str(script)]
        proc = subprocess.Popen(cmd, cwd=tmp_path, env=env, stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        started.append(proc)
        deadline = time.monotonic() + 60
        while not (tmp_path / f"ready-{name}").exists():
            assert proc.poll() is None, proc.stderr.read().decode()
            assert time.monotonic() < deadline, "the script never got ready"
            time.sleep(0.02)
        return proc

    yield start
    for proc in started:
        proc.kill()
        proc.communicate()


# Says it is ready, then waits until it is killed or told to go on.
WAIT = """
import os, sys
open(os.environ["READY"], "w").close()
sys.stdin.readline()
"""


# -- killed runs ---------------------------------------------------------------

def test_a_killed_run_leaves_everything_it_recorded(start_py, tmp_path):
    proc = start_py("""
        import logging, sys
        import html_report as report
        report.init("Nightly job", filename="job.html")
        print("first line")
        report.section("Load")
        report.table({"Name": ["Alice"], "Score": [95]}, title="Scores")
        logging.warning("disk almost full")
        report.section("Train")
        report.code("x = 1")
        print("last words")
        print("no newline yet", end="", flush=True)
        sys.stderr.write("\\r 12%|#   |")
        sys.stderr.write("\\r 57%|##  |")
    """ + textwrap.indent(WAIT, " " * 8))
    proc.kill()
    proc.wait()
    assert files(tmp_path) == ["job.partial.html"]
    page = read(tmp_path / "job.partial.html")
    assert_well_formed(page)
    assert status_of(page) == "unfinished"
    content = page.split('class="content"')[1]
    for text in ("first line", "Load", "Alice", "disk almost full", "Train", "last words", "no newline yet", "57%"):
        assert content.count(text) == 1, text
    assert "12%" not in content  # already overwritten in the terminal too
    assert "Succeeded" not in page and "Completed" not in page.split("</script>")[1]


def test_a_process_that_exits_without_cleanup_loses_nothing(run_py, tmp_path):
    proc = run_py("""
        import os
        import html_report as report
        with report.report("Block", "out/block.html"):
            for i in range(300):
                print("line", i)
            os._exit(7)       # what a crash in native code looks like: no cleanup of any kind
    """)
    assert proc.returncode == 7
    # out/ doesn't exist, and creating it early could surprise the program, so the copy is one folder up.
    assert files(tmp_path) == ["block.partial.html"]
    page = read(tmp_path / "block.partial.html")
    assert_well_formed(page)
    assert all(f"line {i}</span>" in page for i in range(300))


def test_a_script_killed_under_the_runner_leaves_its_report(start_py, tmp_path):
    proc = start_py("print('working')" + WAIT, cli=["-o", "run.html"])
    proc.kill()
    proc.wait()
    assert files(tmp_path) == ["run.partial.html"]
    assert "working" in read(tmp_path / "run.partial.html")


def test_the_next_run_replaces_what_a_killed_run_left(run_py, tmp_path):
    (tmp_path / "r.partial.html").write_text("left by a killed run " * 5000, encoding="utf-8")
    proc = run_py("""
        import os, sys
        import html_report as report
        report.init(filename="r.html")
        print("second run")
        if sys.argv[1:]:
            os._exit(1)
    """, "die")
    assert proc.returncode == 1
    page = read(tmp_path / "r.partial.html")
    assert "second run" in page and "left by a killed run" not in page
    assert_well_formed(page)


# -- normal endings ------------------------------------------------------------

@pytest.mark.parametrize("ending, left", [
    ("pass", ["r.html"]),
    ("raise ValueError('boom')", ["r.html"]),
    ("sys.exit(3)", ["r.html"]),
    ("report.stop()", []),  # stopped and never saved: there is no report, as always
    ("report.save('other.html'); print('more')", ["other.html"]),
    ("report.save(); sys.stdout.flush(); os._exit(0)", ["r.html"]),  # nothing unsaved is left to lose
    ("report.init(filename='second.html')", ["second.html"]),
])
def test_a_normal_ending_leaves_no_unfinished_copy(run_py, tmp_path, ending, left):
    proc = run_py(f"""
        import os, sys
        import html_report as report
        report.init(filename="r.html")
        print("work")
        assert os.path.exists("r.partial.html")
        {ending}
    """)
    assert "AssertionError" not in proc.stderr
    assert files(tmp_path) == left


def test_there_is_no_copy_when_it_is_turned_off(run_py, tmp_path):
    source = """
        import os
        import html_report as report
        report.init(filename="r.html"{})
        print("work")
        os._exit(0)
    """
    run_py(source.format(", autosave=False"))
    run_py(source.format(", partial=False"))
    run_py("import os; print('work'); os._exit(0)", cli=["--no-partial"])
    assert files(tmp_path) == []


def test_saving_removes_the_copy_and_new_output_brings_it_back(tmp_path):
    rep = new_reporter(tmp_path / "r.html").start()
    rep.info("one")
    assert files(tmp_path) == ["r.partial.html"]
    rep.save(announce=False)
    assert files(tmp_path) == ["r.html"]
    rep.info("two")
    page = read(tmp_path / "r.partial.html")
    assert "one" in page and "two" in page
    rep.stop()
    rep.save(announce=False)
    assert files(tmp_path) == ["r.html"]


def test_a_failed_save_keeps_the_copy_and_says_where_it_is(run_py, tmp_path):
    (tmp_path / "taken.html").mkdir()
    proc = run_py("""
        import html_report as report
        report.init(filename="taken.html")   # a folder: saving will fail
        print("precious result")
    """)
    copy = tmp_path / "taken.partial.html"
    assert "could not save the report" in proc.stderr and str(copy) in proc.stderr
    assert "precious result" in read(copy)


def test_a_report_nobody_uses_any_more_is_let_go(tmp_path):
    rep = new_reporter(tmp_path / "r.html").start()
    rep.info("x")
    rep.stop()
    assert files(tmp_path) == ["r.partial.html"]
    del rep
    assert files(tmp_path) == []


# -- the file while the program runs -------------------------------------------

def test_the_copy_is_a_whole_page_after_every_step(tmp_path):
    rep = new_reporter(tmp_path / "r.html").start()
    path = tmp_path / "r.partial.html"
    steps = [lambda: print("a line"), lambda: print("half a line", end="", flush=True), lambda: print(" and the rest"),
             lambda: rep.info("a message", metadata={"rows": 3}), lambda: rep.section("One"), lambda: print("inside"),
             lambda: rep.section("Two"), lambda: rep.table([["a"], [1]]), lambda: rep.warning("careful"),
             lambda: rep.code("def f(): pass")]
    for step in steps:
        step()
        page = read(path)
        assert_well_formed(page)
        assert status_of(page) == "unfinished"
    rep.stop()
    assert page.count("half a line") == 1 and "half a line and the rest" in page

    # The same entries as in the finished report, rendered the same way. Only that one knows how long sections took.
    def entries(text):
        content = text.split('<div class="content">\n')[1].split("<footer>")[0]
        return re.sub('<span class="dur".*?</span>', "", content)
    assert entries(page) == entries(rep.generate_html())


def test_a_flood_of_output_keeps_its_first_and_last_lines(tmp_path):
    rep = new_reporter(tmp_path / "r.html", max_console_lines=100).start()
    for i in range(5000):
        print("flood", i)
    page = read(tmp_path / "r.partial.html")
    rep.stop()
    assert_well_formed(page)
    shown = [int(part.split("</span>")[0]) for part in page.split("flood ")[1:]]
    assert shown[:50] == list(range(50)) and shown[50:] == list(range(shown[50], 5000))
    assert len(shown) <= 50 + 2 * 50  # the file doesn't grow with the flood
    assert f"{shown[50] - 50:,} lines omitted" in page


def test_a_slow_disk_is_written_to_in_batches(tmp_path, monkeypatch):
    rep = new_reporter(tmp_path / "r.html").start()
    path = tmp_path / "r.partial.html"
    rep.info("written at once")
    assert "written at once" in read(path)
    rep._copy._spent = 1000.0  # as if writing had taken this long so far
    rep.info("written later")
    assert "written later" not in read(path)
    deadline = time.monotonic() + 60
    while "written later" not in read(path):
        assert time.monotonic() < deadline
        time.sleep(0.05)
    rep.info("never written: the report is saved first")
    rep.stop()
    rep.save(announce=False)
    time.sleep(partial._BATCH_SECONDS + 0.2)
    assert files(tmp_path) == ["r.html"]


def test_changes_to_the_title_show_up(tmp_path):
    rep = new_reporter(tmp_path / "r.html", title="Old name").start()
    rep.info("kept")
    rep.title = "New name"
    rep.info("new")
    page = read(tmp_path / "r.partial.html")
    rep.stop()
    assert "Old name" not in page and "<h1>New name</h1>" in page and "kept" in page and "new" in page


# -- staying out of the program's way ------------------------------------------

def test_the_program_can_create_or_clear_its_output_folder(run_py, tmp_path):
    proc = run_py("""
        import os, shutil, sys, time
        import html_report as report
        report.init(filename="out/r.html")
        print("one")
        os.mkdir("out")            # would fail if the report had created it already
        time.sleep(1.1)
        print("two")
        print(sorted(os.listdir("out")), os.path.exists("r.partial.html"))
        shutil.rmtree("out")       # would fail on Windows if the open copy couldn't be deleted
        os.mkdir("out")
        time.sleep(1.1)
        print("three")
        print(sorted(os.listdir("out")))
        sys.stdout.flush()
        os._exit(0)
    """)
    assert proc.stdout.splitlines() == ["one", "two", "['r.partial.html'] False", "three", "['r.partial.html']"], proc.stderr
    page = read(tmp_path / "out" / "r.partial.html")
    assert_well_formed(page)
    assert "one" in page and "two" in page and "three" in page


def test_a_folder_that_cannot_be_written_to_is_not_the_programs_problem(tmp_path, monkeypatch):
    def denied(path):
        raise OSError("read-only file system")
    monkeypatch.setattr(partial, "_claim", denied)
    rep = new_reporter(tmp_path / "r.html").start()
    print("still works")
    rep.info("this too")
    rep.stop()
    assert files(tmp_path) == []
    rep.save(announce=False)
    assert "still works" in read(tmp_path / "r.html")


def test_two_programs_with_the_same_report_name(start_py, tmp_path):
    source = """
        import html_report as report
        report.init(filename="same.html")
        print("this is {}")
    """ + textwrap.indent(WAIT, " " * 8)
    first = start_py(source.format("the first"), "first")
    second = start_py(source.format("the second"), "second")
    assert files(tmp_path) == ["same.partial-2.html", "same.partial.html"]
    second.communicate(b"\n", timeout=60)  # ends normally: deletes its own copy and saves
    assert files(tmp_path) == ["same.html", "same.partial.html"]
    first.kill()
    first.wait()
    page = read(tmp_path / "same.partial.html")
    assert "this is the first" in page and "this is the second" not in page


@pytest.mark.parametrize("ending", ["killed", "finished"])
@pytest.mark.parametrize("method", multiprocessing.get_all_start_methods())
def test_pool_workers_leave_the_report_alone(run_py, tmp_path, method, ending):
    proc = run_py("""
        import multiprocessing, os, sys
        import html_report as report
        report.init(filename="pool.html")          # at the top level: workers run this too, unless they are forked

        def work(n):
            print("in a worker")
            return n * n, sorted(f for f in os.listdir(".") if f.endswith(".html"))

        if __name__ == "__main__":
            method, ending = sys.argv[1:]
            print("in the parent")
            with multiprocessing.get_context(method).Pool(2) as pool:  # kills the workers that are left at its end
                results = pool.map(work, range(4))
                if ending == "finished":
                    pool.close()
                    pool.join()
            print("squares", [r[0] for r in results])
            assert all(r[1] == ["pool.partial.html"] for r in results), results
            print("after the pool")
            sys.stdout.flush()
            os._exit(0)
    """, method, ending)
    assert proc.returncode == 0, proc.stderr
    assert files(tmp_path) == ["pool.partial.html"]
    page = read(tmp_path / "pool.partial.html")
    assert_well_formed(page)
    assert "in the parent" in page and "squares [0, 1, 4, 9]" in page and "after the pool" in page
    assert "in a worker" not in page


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
def test_forking_while_another_thread_prints_does_not_hang(run_py):
    proc = run_py("""
        import os, threading
        import html_report as report
        report.init(filename="r.html")
        stop = threading.Event()

        def chatter():
            while not stop.is_set():
                print("chatter")

        thread = threading.Thread(target=chatter)
        thread.start()
        for _ in range(60):
            pid = os.fork()
            if pid == 0:
                print("child")          # deadlocks if the child inherited a locked lock
                os._exit(0)
            os.waitpid(pid, 0)
        stop.set()
        thread.join()
    """, timeout=30)
    assert proc.returncode == 0, proc.stderr
