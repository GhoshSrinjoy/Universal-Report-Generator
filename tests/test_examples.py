"""Every example in examples/ runs and produces the report its docstring promises."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from .conftest import REPO, body, status_of

EXAMPLES = REPO / "examples"


def run_example(tmp_path, *args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(REPO), os.environ.get("PYTHONPATH")])),
               PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
    return subprocess.run([sys.executable, *map(str, args)], cwd=tmp_path, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=120)


def report(tmp_path, name):
    return (Path(tmp_path) / "reports" / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("script, reports, status", [
    ("quickstart.py", ["quickstart.html"], "completed"),
    ("context_manager.py", ["dataset-a.html", "dataset-b.html"], "success"),
    ("etl_pipeline.py", ["etl_pipeline.html"], "completed"),
    ("multiple_reports.py", ["summary.html", "worker-1.html", "worker-2.html"], "completed"),
])
def test_example_runs(tmp_path, script, reports, status):
    proc = run_example(tmp_path, EXAMPLES / script)
    assert proc.returncode == 0, proc.stderr
    for name in reports:
        assert status_of(report(tmp_path, name)) == status


def test_etl_example_records_logging_and_the_handled_error(tmp_path):
    run_example(tmp_path, EXAMPLES / "etl_pipeline.py")
    page = body(report(tmp_path, "etl_pipeline.html"))
    assert "read 5 rows from orders.csv" in page
    assert "converting USD to EUR" in page and "rejected 2 of 5 rows" in page
    assert "warehouse unreachable" in page and "Traceback (most recent call last)" in page


def test_crash_example_fails_but_still_writes_its_report(tmp_path):
    proc = run_example(tmp_path, EXAMPLES / "crash_report.py")
    assert proc.returncode == 1 and "KeyError: 'INV-3'" in proc.stderr
    page = report(tmp_path, "crash_report.html")
    assert status_of(page) == "failed" and "matching INV-3" in page


def test_plain_script_through_the_command_line(tmp_path):
    proc = run_example(tmp_path, "-m", "html_report", "-o", "reports/plain_script.html",
                       EXAMPLES / "plain_script.py", "--rows", "5")
    assert proc.returncode == 0, proc.stderr
    page = report(tmp_path, "plain_script.html")
    assert status_of(page) == "success" and "row 5: 25" in page and "fewer than 10 rows" in page


def test_ml_training_example(tmp_path):
    pytest.importorskip("matplotlib")
    proc = run_example(tmp_path, EXAMPLES / "ml_training.py")
    assert proc.returncode == 0, proc.stderr
    page = body(report(tmp_path, "ml_training.html"))
    assert page.count("entry block plot") == 1 and page.count("entry block table") == 3
    assert "epoch 8 [##########] 20/20" in page  # the progress bar kept only its final state


def test_notebook_example_cells_run(tmp_path):
    pytest.importorskip("matplotlib")
    notebook = json.loads((EXAMPLES / "notebook.ipynb").read_text(encoding="utf-8"))
    assert all(not cell.get("outputs") for cell in notebook["cells"])  # committed without outputs
    source = "\n".join("".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code")
    script = Path(tmp_path) / "notebook_cells.py"
    script.write_text(source, encoding="utf-8")
    proc = run_example(tmp_path, script)
    assert proc.returncode == 0, proc.stderr
    assert "Temperatures" in report(tmp_path, "notebook.html")
