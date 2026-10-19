"""Version 1 code keeps working: the old module name and function signatures."""
from pathlib import Path


def test_old_module_name_is_the_same_module():
    import html_report
    import html_report_generator

    assert html_report_generator is html_report
    for name in ("init", "report", "get_reporter", "log", "debug", "info", "warning", "error",
                 "table", "plot", "section", "code", "save", "stop", "HTMLReporter", "OutputCapture"):
        assert hasattr(html_report_generator, name), name


def test_version_1_calls_still_work(run_py, tmp_path):
    proc = run_py("""
        import html_report_generator as report
        import matplotlib.pyplot as plt

        rep = report.init("Manual", "dark")                       # positional title, theme
        report.log("Custom log message", level="INFO")
        report.log("Processing file", "INFO", {"filename": "data.csv"})
        report.table({"Name": ["Alice", "Bob"], "Score": [95, 87]}, "Scores")
        report.table([["Name", "Age"], ["Alice", 25]], "People")
        plt.figure(); plt.plot([1, 2, 3])
        report.plot(None, "My plot")
        report.code("x = 1", "python", "Snippet")
        report.section("Done")
        report.stop()
        report.save("manual.html")

        with report.report("CM", "cm.html", "light") as r:        # positional context manager
            print("inside")
        print(type(rep).__name__, type(r).__name__)
    """)
    assert proc.returncode == 0, proc.stderr
    assert "HTMLReporter HTMLReporter" in proc.stdout
    manual = (Path(tmp_path) / "manual.html").read_text(encoding="utf-8")
    for text in ("Custom log message", "data.csv", "Scores", "Alice", "My plot", "Snippet", 'data-theme="dark"'):
        assert text in manual, text
    assert "inside" in (Path(tmp_path) / "cm.html").read_text(encoding="utf-8")
