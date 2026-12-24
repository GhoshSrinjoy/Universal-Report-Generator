*"I told my script to write a report about itself. It hasn't stopped since."*

# 📊 Universal HTML Report Generator

A Python package that automatically turns your logs, prints, debug messages, tables and plots into a clean, shareable HTML report.

No setup hassle. No notebook overhead. Add `report.init()` to a script, or run it unchanged with `python -m html_report`, and everything it prints, logs or plots is captured automatically. If the script crashes, the report says so and shows you where.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/report-dark.png">
  <img alt="A generated report: a run summary with status, duration, Python version, git commit and counts of warnings, sections, tables and plots, followed by collapsible sections with tables, a highlighted code listing and timestamped console output." src="docs/images/report-light.png">
</picture>

---

## Executive Summary

**The Universal HTML Report Generator** makes any Python script self-documenting.
It quietly captures console output, logs, warnings, errors, tables and Matplotlib plots, then stitches them into one polished HTML file that you can open offline or send to anyone.

Perfect for:

- Data analysis pipelines
- ML experiment tracking
- Debug logging
- ETL process reporting
- Teaching, demos and research notes

**In short:** write code as usual, and it does the reporting for you. ⚡

---

## Business Problem

Python projects often scatter results across terminals, notebooks and log files.
That means context gets lost, especially when debugging or sharing work.

**This package fixes that** by creating a single, reproducible report that collects everything your program produces, with no rewrites and no configuration.

It's like having a built-in data diary that keeps perfect notes while you code.

---

## Methodology

**How it works**

- While a report is running, it wraps `stdout`, `stderr`, the `logging` module, warnings and uncaught exceptions, and puts everything back when the report stops. Importing the package changes nothing.
- It captures Matplotlib figures when you call `plt.show()`.
- It formats DataFrames, dicts, lists and arrays into sortable tables.
- It writes text, logs, tables, plots, code and errors into one self-contained HTML file that loads nothing from the internet.
- It writes the report even when the program crashes, with the error at the top.

---

## Features

- **Zero-change mode:** `python -m html_report script.py` reports any script without editing it.
- **Crash-proof:** a failed run still produces its report, marked **Failed**, with the full traceback.
- **Run summary:** status, duration, command, Python version, host, git commit, and error/warning counts that jump to each one.
- **Easy to read:** collapsible sections with a sidebar, search, filters by level, sortable tables, syntax-highlighted code, timestamps, light and dark themes, and print styles.
- **Real logging support:** your `logging` setup keeps working, and records arrive in the report with their level, logger name and traceback.
- **Lightweight:** no required dependencies. Importing takes about 70 ms, and pandas and matplotlib are only loaded when your own code uses them.

## Installation

Requires Python 3.9 or newer and nothing else.

Clone the repository, then from its folder:

```bash
pip install .            # the package
pip install ".[all]"     # the package plus pandas and matplotlib
```

To share a build with someone, run `pip install build` and then `python -m build`. They can install the resulting `dist/html_report-2.0.0-py3-none-any.whl` with `pip install html_report-2.0.0-py3-none-any.whl`.

## Quick start

**1. Report any script, without changing it:**

```bash
python -m html_report train.py --epochs 10      # writes train_report.html
html-report -o reports/run.html --open train.py # the same, as an installed command
```

**2. Report a script from inside it:**

```python
import html_report as report

report.init("Nightly ETL", filename="reports/etl.html")

print("Loading orders...")                       # captured
report.section("Load")
report.table(df.head(), title="Sample rows")     # DataFrames, dicts, lists, arrays
report.success("Loaded 12,000 rows")
# The report is written when the script ends, even if it crashes.
```

**3. Report one block of code:**

```python
with report.report(title="Model training", filename="reports/training.html"):
    for epoch in range(10):
        print(f"epoch {epoch}: loss={train_one_epoch():.4f}")
```

## What gets captured

| Source | In the report |
| --- | --- |
| `print()`, `sys.stdout`, `sys.stderr` | Console blocks with timestamps. Progress bars collapse to their final state. |
| `logging` | Entries with level, message, logger name and traceback |
| `warnings.warn()` | Warning entries with the file and line that raised them |
| `plt.show()` | Every open figure, as an image |
| An uncaught exception | An exception card with the traceback, and a **Failed** status |

Everything still appears in your terminal as usual.

## API at a glance

| Call | Does |
| --- | --- |
| `init(title, theme, filename=...)` | Start a report for the rest of the program |
| `report(title, filename)` | Report one `with` block |
| `section(title)` | Start a collapsible section |
| `debug / info / success / warning / error (message, metadata=...)` | Add a log entry |
| `exception(message)` | Add an error with the current traceback (inside `except`) |
| `table(data, title)` | Add a table from a DataFrame, dict, list or array |
| `plot(fig, title)` | Add a matplotlib figure |
| `code(source, language, title)` | Add a code listing |
| `save(filename)` / `stop()` | Write the report / stop capturing |
| `HTMLReporter(...)` | Manage several reports yourself |

## Examples

Runnable scripts in [examples/](examples/README.md):

| Example | Shows |
| --- | --- |
| [quickstart.py](examples/quickstart.py) | The basics: `init()`, sections, tables, log levels |
| [context_manager.py](examples/context_manager.py) | One report per dataset with `with report.report(...)` |
| [ml_training.py](examples/ml_training.py) | Progress bars, logging, metric tables and a loss curve |
| [etl_pipeline.py](examples/etl_pipeline.py) | A logging-based job with warnings and a handled error |
| [crash_report.py](examples/crash_report.py) | What a crashed run's report looks like |
| [plain_script.py](examples/plain_script.py) | A script with no html_report code, run through the command line |
| [multiple_reports.py](examples/multiple_reports.py) | Several reports at once with `HTMLReporter` |
| [notebook.ipynb](examples/notebook.ipynb) | Using it in Jupyter |

## Documentation

- [User guide](docs/guide.md): how reports are made, what's captured, how runs end, reading a report, logging, plots, Jupyter, privacy, troubleshooting
- [API reference](docs/api.md): every function, parameter and accepted table input
- [Command line](docs/cli.md): options, exit codes, and combining the runner with the API

## Upgrading from version 1

`import html_report_generator` still works and gives you the same module, and every version 1 function keeps its signature. What changed:

- Importing no longer switches matplotlib to the `Agg` backend, and `plt.show()` no longer closes your figures before showing them.
- A script that calls `init()` now writes `report.html` at exit if you never saved, or if it crashed. Turn this off with `init(autosave=False)`.
- stderr output, warnings and log records each get their own style, instead of all being shown as red errors.
- Calling `report.info()` and the like before `init()` still starts a report, but now with a warning.

## Development

```bash
pip install -e ".[dev]"
python -m pytest
```

## License

MIT. See [LICENSE](LICENSE).

---

More of my work: [projects](https://ghoshsrinjoy.github.io/projects/) and [machine learning playgrounds](https://ghoshsrinjoy.github.io/spaces/) that run in your browser.
