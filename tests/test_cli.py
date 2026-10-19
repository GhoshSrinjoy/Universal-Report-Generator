"""python -m html_report: run scripts unchanged and keep their exit codes."""
from pathlib import Path

from html_report.cli import _split

from .conftest import status_of


def report_text(tmp_path, name="script_report.html"):
    return (Path(tmp_path) / name).read_text(encoding="utf-8")


def test_split_stops_at_the_script():
    assert _split(["-o", "x.html", "--open", "s.py", "-o", "theirs"]) == (
        ["-o", "x.html", "--open"], ("script", "s.py"), ["-o", "theirs"])
    assert _split(["--theme=dark", "-m", "pkg.mod", "--flag"]) == (
        ["--theme=dark"], ("module", "pkg.mod"), ["--flag"])
    assert _split(["--open"]) == (["--open"], None, [])


def test_runs_a_script_and_passes_output_through(run_py, tmp_path):
    proc = run_py("""
        import sys
        print("args:", sys.argv[1:])
        print("name:", __name__)
    """, "--epochs", "3", "--api-key", "SECRET123", cli=[])
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == ["args: ['--epochs', '3', '--api-key', 'SECRET123']", "name: __main__"]
    assert "report saved to script_report.html" in proc.stderr
    page = report_text(tmp_path)
    assert status_of(page) == "success" and "--epochs 3" in page
    assert "SECRET123" not in page.split("<main")[1].split('class="content"')[0]  # masked in the header


def test_failing_script_keeps_exit_code_and_clean_traceback(run_py, tmp_path):
    proc = run_py("""
        def main():
            raise KeyError("missing")
        main()
    """, cli=[])
    assert proc.returncode == 1
    assert "runpy" not in proc.stderr and "html_report" not in proc.stderr.split("html_report: report saved")[0]
    assert 'line 3, in main' in proc.stderr
    page = report_text(tmp_path)
    assert status_of(page) == "failed" and "KeyError" in page


def test_sys_exit_code_is_preserved(run_py, tmp_path):
    proc = run_py("import sys; print('partial'); sys.exit(3)", cli=[])
    assert proc.returncode == 3
    page = report_text(tmp_path)
    assert status_of(page) == "failed" and "Exited with code 3" in page


def test_options_and_scripts_that_use_the_api(run_py, tmp_path):
    proc = run_py("""
        import html_report as report
        report.init("Title from script")      # joins the CLI's report instead of starting another
        report.section("Results")
        report.table({"accuracy": 0.9})
    """, cli=["-o", "out/custom.html", "--theme", "dark"])
    assert proc.returncode == 0, proc.stderr
    assert sorted(p.name for p in Path(tmp_path).rglob("*.html")) == ["custom.html"]
    page = report_text(tmp_path, "out/custom.html")
    assert "<title>Title from script</title>" in page and 'data-theme="dark"' in page and "accuracy" in page


def test_module_mode(run_py, tmp_path):
    pkg = Path(tmp_path) / "mypkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "job.py").write_text("import sys\nprint('job args', sys.argv[1:])\n")
    proc = run_py("", cli=["-m", "mypkg.job", "a"])  # the generated script.py becomes an argument
    assert proc.returncode == 0, proc.stderr
    assert "job args" in proc.stdout
    assert "job args" in report_text(tmp_path, "job_report.html")


def test_missing_script_is_a_usage_error(run_py, tmp_path):
    proc = run_py("", cli=["does_not_exist.py"])
    # run_py appends script.py after the CLI args; the missing file comes first.
    assert proc.returncode == 2 and "can't open file" in proc.stderr
