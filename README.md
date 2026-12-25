<div align="center">

# 📊 Universal HTML Report Generator

*"I told my script to write a report about itself. It hasn't stopped since."*

[![Tests](https://github.com/GhoshSrinjoy/Universal-Report-Generator/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/GhoshSrinjoy/Universal-Report-Generator/actions/workflows/tests.yml)
[![PyPI version](https://img.shields.io/pypi/v/universal-html-report?label=PyPI&color=1b64be)](https://pypi.org/project/universal-html-report/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab?logo=python&logoColor=white)](#installation)
[![Tested on Windows and Linux](https://img.shields.io/badge/tested%20on-Windows%20%7C%20Linux-1b64be)](#development)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-0b8a24)](#installation)
[![Types: included](https://img.shields.io/badge/types-included-1b64be)](html_report/py.typed)
[![License: MIT](https://img.shields.io/badge/license-MIT-0b8a24)](LICENSE)

</div>

Run a Python script and get **one HTML file with everything it did**: what it printed and logged, its tables and plots, and where it crashed. The file opens in any browser, works offline, and can be sent to anyone.

```bash
python -m html_report train.py    # train.py needs no changes
```

<div align="center">

[Installation](#installation) · [Quick start](#quick-start) · [What gets captured](#what-gets-captured) · [What's in a report](#whats-in-a-report) · [Crashes](#when-a-run-crashes-or-is-killed) · [Examples](#examples) · [Documentation](#documentation)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/report-dark.png">
  <img alt="A report of a training run: its status and duration, a timeline of its sections with a warning marked on it, Python version, host and git commit, and below that the settings, a code listing and the console output with timestamps." src="docs/images/report-light.png">
</picture>

## Why use it

The results of a script tend to end up all over the place: in the terminal, in a log file, in a plot window you have already closed. This package collects them in one report while you write code as usual.

- **Nothing to rewrite.** Run any script with `python -m html_report`, or add `report.init()` to it.
- **Crashes don't cost you the report.** A failed run gets one too, with the error at the top. Even a run that is killed leaves behind what it had recorded.
- **Plots you can explore.** Matplotlib figures become charts with values under the pointer and zoom, typically 2 to 10 KB each and without a plotting library in the page.
- **Errors you can read.** Tracebacks show your code around each step and fold the steps inside libraries.
- **Light.** No dependencies, and importing takes about 50 ms. A report loads nothing from the internet.

It suits data pipelines, ML experiments, ETL jobs, debugging, teaching and research notes.

## Installation

You need Python 3.9 or newer:

```bash
pip install universal-html-report
```

In your code, you import it as `html_report`. It has no dependencies, and uses pandas and matplotlib if you have them. To install those too, run `pip install "universal-html-report[all]"`.

## Quick start

### 1. Report any script, without changing it

```bash
python -m html_report train.py --epochs 10      # writes train_report.html
html-report -o reports/run.html --open train.py # the same, as an installed command
```

### 2. Report a script from inside it

```python
import html_report as report

report.init("Nightly ETL", filename="reports/etl.html")

print("Loading orders...")                       # captured
report.section("Load")
report.table(df.head(), title="Sample rows")     # DataFrames, dicts, lists, arrays
report.success("Loaded 12,000 rows")
# The report is written when the script ends, even if it crashes.
```

### 3. Report one block of code

```python
with report.report(title="Model training", filename="reports/training.html"):
    for epoch in range(10):
        print(f"epoch {epoch}: loss={train_one_epoch():.4f}")
```

## What gets captured

| Source | In the report |
| --- | --- |
| `print()`, `sys.stdout`, `sys.stderr` | Console output with timestamps. Progress bars collapse to their final state. |
| `logging` | Entries with level, message, logger name and traceback |
| `warnings.warn()` | Warnings with the line of code that raised them |
| `plt.show()` | Every open figure, as an interactive chart or a picture |
| An uncaught exception | The error with the code around each step, and a **Failed** status |

Everything still appears in your terminal as usual. While a report is running, the package wraps these sources, and it puts them back when the report stops. Importing it changes nothing.

Output that subprocesses and C extensions write straight to the terminal isn't captured. See [Limits](docs/guide.md#limits).

## What's in a report

- **Summary:** status, duration, command, Python version, host and git commit, and links to the first error and the first warning
- **Timeline and side panel:** how long each section took, and where the warnings and errors are. The panel folds away.
- **Search and filters:** find one line in a long log, or hide what you don't need
- **Tables** that sort when you click a column, and **code** with syntax highlighting
- **Charts** made from your matplotlib figures, as below
- **Light and dark themes,** and a layout for printing

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/chart-dark.png">
  <img alt="A chart of loss and accuracy over eight epochs. The pointer is at epoch 5, and a small box shows both values there: loss 0.1324, accuracy 0.9055." src="docs/images/chart-light.png">
</picture>

Point at a chart to read its values, drag across it to zoom in, click a name in the legend to hide it, or open the numbers as a table. Figures that need more than that, such as heat maps, stay pictures. The guide lists [what becomes a chart](docs/guide.md#interactive-charts) and how to turn this off.

## When a run crashes or is killed

| The run | You get |
| --- | --- |
| ends normally | The report, marked **Succeeded** or **Completed** |
| crashes, or you press Ctrl+C | The report, marked **Failed** or **Interrupted**, with the error at the top |
| is killed, for example because it runs out of memory | `<name>.partial.html`, with everything recorded until then |

The last one is an unfinished copy of the report that is kept up to date while the program runs. You can open it at any time to see how a long run is doing. Once the report itself is written, the copy is deleted.

This is how the report shows an error, here one that was caused by another:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/error-dark.png">
  <img alt="An uncaught RuntimeError in a report. Two steps of the program are shown with the lines of code around them, and the lines that failed are marked. Below follows the JSON error that caused it, with three steps in the standard library folded." src="docs/images/error-light.png">
</picture>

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

All parameters are in the [API reference](docs/api.md).

## Examples

Runnable scripts in [examples/](examples/README.md). Clone the repository to try them:

| Example | Shows |
| --- | --- |
| [quickstart.py](examples/quickstart.py) | The basics: `init()`, sections, tables, log levels |
| [context_manager.py](examples/context_manager.py) | One report per dataset with `with report.report(...)` |
| [ml_training.py](examples/ml_training.py) | Progress bars, logging, metric tables and an interactive loss curve |
| [etl_pipeline.py](examples/etl_pipeline.py) | A logging-based job with warnings and a handled error |
| [crash_report.py](examples/crash_report.py) | What a crashed run's report looks like |
| [plain_script.py](examples/plain_script.py) | A script with no html_report code, run through the command line |
| [multiple_reports.py](examples/multiple_reports.py) | Several reports at once with `HTMLReporter` |
| [notebook.ipynb](examples/notebook.ipynb) | Using it in Jupyter |

## Documentation

- [User guide](docs/guide.md): what's captured, how runs end, reading a report, logging, plots, Jupyter, sharing reports safely, limits, troubleshooting
- [API reference](docs/api.md): every function, parameter and accepted table input
- [Command line](docs/cli.md): options, exit codes, and combining the runner with the API

## Upgrading

**From 2.0.** The package has a new name, `universal-html-report`. Run `pip uninstall html-report` before you install it, because both contain the same files. Three things also look different, and two of them can be turned off:

- Matplotlib figures become interactive charts where possible. For pictures, pass `interactive_plots=False` or use `--picture-plots`.
- While a program runs, there is a `<name>.partial.html` file next to its report. To do without it, pass `partial=False` or use `--no-partial`.
- A dict with a few single values is shown side by side instead of as a table.

**From version 1.** `import html_report_generator` still works and gives you the same module, and every version 1 function keeps its signature. What changed:

- Importing no longer switches matplotlib to the `Agg` backend, and `plt.show()` no longer closes your figures before showing them.
- A script that calls `init()` now writes `report.html` at exit if you never saved, or if it crashed. Turn this off with `init(autosave=False)`.
- stderr output, warnings and log records each get their own style, instead of all being shown as red errors.
- Calling `report.info()` and the like before `init()` still starts a report, but now with a warning.

## Development

```bash
pip install -e ".[dev]"
python -m pytest
python -m build    # writes the package files to dist/
```

The tests also run on Windows and Linux, with Python 3.9, 3.12 and 3.15, for every pull request and every push to `main`.

To publish a new version, raise it in `html_report/_version.py`, push that, and create a release whose tag is `v` plus the version, such as `v2.1.0`. [A workflow](.github/workflows/publish.yml) then runs the tests again and uploads the package to PyPI.

## License

MIT. See [LICENSE](LICENSE).

---

More of my work: [projects](https://ghoshsrinjoy.github.io/projects/) and [machine learning playgrounds](https://ghoshsrinjoy.github.io/spaces/) that run in your browser.
