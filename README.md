# Universal HTML Report Generator

Turn any Python run into **one self-contained HTML file** you can open offline or send to someone: everything it printed and logged, its warnings, tables and plots, and, if it crashed, the full traceback.

- **Nothing to set up.** Run a script unchanged with `python -m html_report script.py`, or add `init()` to it.
- **Crash-proof.** The report is written even when the script fails. It shows what went wrong and where.
- **Readable.** A run summary sits at the top: status, duration, Python, host, git commit, and error/warning counts that link to each one. Below it come sections with a sidebar, search, level filters, sortable tables, light and dark themes, and print styles.
- **Lightweight.** No required dependencies. Importing it takes about 70 ms and changes nothing until you start a report. pandas and matplotlib are used only if you use them.

## Install

```bash
pip install -e .            # from a clone of this repository (Python 3.8+)
pip install -e ".[all]"     # also installs pandas + matplotlib, for table() and plot()
```

You can also copy the `html_report/` folder into your project.

## Quick start

### 1. Run any script unchanged

```bash
python -m html_report train.py --epochs 10          # writes train_report.html
python -m html_report -o reports/run.html --open train.py
python -m html_report -m mypackage.job              # like `python -m mypackage.job`
```

Your script's output and exit code stay the same. The report's path is printed to stderr when the run finishes. Options: `-o/--output`, `-t/--title`, `--theme light|dark|auto`, `--open`, `--no-logging`.

### 2. Start a report from your code

```python
import html_report as report

report.init("Nightly ETL")   # from here on, everything below is captured

print("Loading data...")
report.section("Load")
report.table(df.head(), title="Sample rows")
report.success("Loaded 12,000 rows")
```

The report is saved to `report.html` when the program ends, **including when it crashes**. Use `init(filename=...)` to choose the file, or call `report.save("path.html")` yourself.

### 3. Report one block of code

```python
with report.report(title="Model training", filename="training.html"):
    for epoch in range(10):
        print(f"epoch {epoch}: loss={loss:.4f}")
```

If the block raises, the exception is recorded, the report is still saved, and the exception propagates as usual.

## What gets captured

| Source | Shows up as |
| --- | --- |
| `print()` and other writes to stdout/stderr | Console blocks with timestamps. stderr lines are tinted. Progress bars (`\r` updates) collapse to their final state. |
| `logging` | Log entries with level, logger name and traceback. Your logging setup (handlers, `basicConfig`, levels) is left untouched. |
| `warnings.warn()` | Warning entries with the file and line that raised them |
| `plt.show()` | Every open figure becomes an image. Unchanged figures aren't added twice, and your figures are not closed. |
| Uncaught exceptions | An exception card with the traceback, and a **Failed** (or **Interrupted**) status in the header |
| Exceptions in threads | An exception card (the run itself isn't marked failed) |

Everything is still printed to your terminal as usual.

## Adding structure

```python
report.section("Evaluation")                       # collapsible section, listed in the sidebar
report.debug("..."); report.info("..."); report.success("...")
report.warning("..."); report.error("...")
report.log("Processing file", level="INFO", metadata={"file": "data.csv", "rows": 10000})

try:
    risky()
except Exception:
    report.exception("risky() failed")             # logs an ERROR with the full traceback

report.table(df)                                   # pandas DataFrame or Series (meaningful index kept)
report.table({"accuracy": 0.95, "f1": 0.91})       # dict of values -> key/value table
report.table({"name": ["Ann", "Bob"], "score": [9, 7]})          # dict of columns
report.table([{"id": 1, "ok": True}, {"id": 2, "ok": False}])    # list of records
report.table([["Name", "Age"], ["Ann", 31]])                     # list of rows; first row is the header
report.table(rows, headers=["Name", "Age"])                      # ...or pass headers explicitly
report.table(big_df, max_rows=100)                 # default 500; the report notes how many rows exist

report.plot()                                      # the current matplotlib figure (then closes it)
report.plot(fig, title="Loss", close=False, dpi=200)
report.code(source, language="python", title="Model config")    # Python is syntax-highlighted
```

Tables are copied when you add them, so changing your data later doesn't change the report.

## `init()` options

```python
report.init(
    title="Execution Report",
    theme="light",          # "light", "dark" or "auto" (follows the viewer's system setting)
    filename=None,          # where the report is saved at exit (default "report.html")
    autosave=None,          # save at exit if never saved or if the program crashed;
                            # on by default in scripts, off in Jupyter and the interactive prompt
    capture_logging=True,   # record logging output as structured entries
    run_info=True,          # show command, Python, host, directory and git commit in the header
)
```

Calling `init()` again stops the previous report first. `report.stop()` stops capturing, `report.save(path)` writes the file, and `report.get_reporter()` returns the current `HTMLReporter`. You can use `HTMLReporter` directly to manage several reports yourself.

## Good to know

- **Logging levels apply.** A record is captured if your loggers let it through. Python's default level is WARNING, so call `logging.basicConfig(level=logging.INFO)` (before or after `init()`) to capture INFO.
- **Jupyter.** Call `report.save()` when you're done, because reports aren't autosaved in notebooks. Plots are captured when you call `plt.show()`.
- **Privacy.** The header shows the command line, host name, working directory and git commit. Values of secret-looking flags such as `--api-key` and `--password` are masked. Pass `run_info=False` to leave all of this out. Everything your program prints ends up in the report, so read it before sharing.
- **Not captured:** output written straight to the OS file descriptors (subprocesses, C extensions), bytes written to `sys.stdout.buffer`, and child processes from `multiprocessing`.
- **Big outputs stay bounded.** A long stream of console output keeps its first and last 5,000 lines and notes how many were skipped (`max_console_lines` on `HTMLReporter`).

## Upgrading from `html_report_generator`

`import html_report_generator` still works and gives you the same module, and every v1 function keeps its signature. What changed:

- Importing no longer switches matplotlib to the `Agg` backend, and `plt.show()` no longer closes your figures before showing them. `report.plot()` still closes the figure by default; pass `close=False` to keep it.
- stderr output, warnings and log records are no longer all shown as red "errors". Each gets its own style.
- Calling `report.info()` and similar before `init()` still starts a report, but now with a warning.
- `reporter.entries` uses a new internal format: console output is grouped into blocks, and tables are stored as cells.

## Development

```bash
pip install -e ".[dev]"
python -m pytest
```

`example_usage.py` and `example.ipynb` show more examples.
