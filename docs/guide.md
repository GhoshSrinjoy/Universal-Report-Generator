# User guide

This guide explains how reports are made, what ends up in them, and how to get the most out of them. For every function and option, see the [API reference](api.md). For the command-line runner, see [Command line](cli.md). Runnable code is in [examples](../examples/README.md).

- [Three ways to start a report](#three-ways-to-start-a-report)
- [What gets captured](#what-gets-captured)
- [Adding your own content](#adding-your-own-content)
- [How a run ends](#how-a-run-ends)
- [Reading a report](#reading-a-report)
- [Logging and warnings](#logging-and-warnings)
- [Plots](#plots)
- [Jupyter notebooks](#jupyter-notebooks)
- [Several reports at once](#several-reports-at-once)
- [Sharing reports safely](#sharing-reports-safely)
- [Limits](#limits)
- [Troubleshooting](#troubleshooting)

## Three ways to start a report

| You want to... | Use | The report is written |
| --- | --- | --- |
| Report a script without touching its code | `python -m html_report script.py` | When the script ends |
| Report a whole script you're writing | `report.init()` at the top | When the script ends, including on a crash |
| Report one part of a program, or one report per item | `with report.report(...):` | When the block ends |

```python
import html_report as report

# 1. The whole script
report.init("Nightly ETL", filename="reports/etl.html")

# 2. One block
with report.report(title="Load step", filename="reports/load.html"):
    load()
```

```bash
# 3. No code changes at all
python -m html_report etl.py --date 2026-10-19
```

Importing `html_report` on its own changes nothing. Capturing starts with `init()`, a `with report.report()` block or the command line, and stops when the report stops.

## What gets captured

While a report is running:

| Source | In the report |
| --- | --- |
| `print()` and anything written to `sys.stdout` / `sys.stderr` | Console blocks: whole lines with timestamps, stderr lines in a different colour |
| Progress bars (text redrawn with `\r`, as tqdm does) | Only the final state of each line |
| `logging` records | Log entries with level, message, logger name and traceback |
| `warnings.warn()` | Warning entries with the category and the file and line that raised them |
| `plt.show()` | Every open figure, as an image |
| An uncaught exception | An exception card with the full traceback, and a **Failed** status |
| An exception in a thread | An exception card naming the thread (the run isn't marked failed) |

Everything still appears in your terminal exactly as before. The report gets a copy.

A `print()` call with several arguments, or several prints that build one line (`end=""`), becomes a single line. Colour codes (ANSI escapes) are removed.

## Adding your own content

The capture above happens on its own. These calls add structure:

```python
report.section("Training")                     # starts a collapsible section
report.info("Starting epoch 1")                # also debug, success, warning, error
report.log("Loaded file", metadata={"rows": 10_000, "file": "train.csv"})
report.table(df.describe(), title="Summary")   # DataFrames, dicts, lists, arrays
report.plot(fig, title="Loss")                 # a matplotlib figure
report.code(sql, language="sql", title="Query")

try:
    upload()
except OSError:
    report.exception("Upload failed")          # an ERROR with the traceback
```

Sections are listed in the sidebar with their own error and warning counts, which makes a long run easy to navigate. See the [API reference](api.md#table) for every shape `table()` accepts.

## How a run ends

The header shows one of four statuses:

| Status | Meaning |
| --- | --- |
| **Succeeded** | The `with` block or the script ended normally (exit code 0). |
| **Completed** | The program ended without an uncaught exception, but its exit code isn't known. This is the normal result for `init()`, because a script that ends with `sys.exit(2)` can't be told apart from one that ends normally. |
| **Failed** | An uncaught exception, or a non-zero exit code. The header shows the error and links to the traceback. |
| **Interrupted** | Stopped with Ctrl+C. |

When the report file is written:

- **`with report.report(...)`** saves when the block ends, whether it finishes or raises. If saving fails while an exception is on its way out, you get a warning, and the original exception still comes through.
- **`python -m html_report`** saves when the script ends, however it ends.
- **`report.init()`** saves when you call `report.save()`. When the program exits, it also saves automatically if the report was never saved, or if the program crashed after the last save. It saves to the file you last saved to, else the `filename` you gave `init()`, else `report.html`. Turn this off with `init(autosave=False)`. It is off by default in Jupyter and in the interactive prompt.

A process that is killed (`kill -9`, the out-of-memory killer, `os._exit()`) gets no chance to write anything.

## Reading a report

A report is one HTML file. It needs no internet connection or server, and it opens in any browser.

- **Header:** the title, the status, and the error that ended the run (if any). Below that come when it started, how long it took, the Python version, host, git branch and commit (noting uncommitted changes), working directory and command line. Chips count errors, warnings, sections, tables, plots and lines of output. The error and warning chips jump to the first one.
- **Sidebar:** every section, with its error and warning counts. The section you're reading is highlighted. On narrow screens the sidebar is hidden.
- **Search:** type in the box (press `/` to jump to it, Esc to clear). Entries that don't match are hidden, and inside long console blocks only the matching lines stay.
- **Filters:** the **Console**, **Debug**, **Info**, **Success**, **Warnings** and **Errors** buttons hide or show each kind of entry.
- **Timestamps:** times are shown relative to the start of the run (`+1:05.3`). Hover over one to see the exact time.
- **Tables:** click a column header to sort, and click again to reverse. With the keyboard, use Tab and Enter.
- **Code:** each listing has a Copy button.
- **Folding and theme:** **Collapse all** / **Expand all**, and **Dark mode** / **Light mode**.
- **Printing:** sections expand, and the toolbar and sidebar are left out.

With JavaScript turned off, everything is still visible; only search, filters, sorting and the buttons are missing.

## Logging and warnings

Log records are captured at the point where a logger hands them to its handlers. This means:

- Your logging setup is left alone. Handlers, formats and files keep working, and `logging.basicConfig()` works before or after `init()`.
- Every record that passes your loggers' levels is captured, including records from loggers that don't propagate to the root logger.
- The console copy your handlers print isn't recorded a second time.

Python's root logger only lets WARNING and above through until you configure it. To capture INFO messages, configure logging as you normally would:

```python
logging.basicConfig(level=logging.INFO)
```

`logger.exception(...)` and `exc_info=True` include the traceback, and `stack_info=True` includes the stack.

With `init(capture_logging=False)` (or `--no-logging` on the command line), records aren't turned into entries. Whatever your handlers print to the console is kept as plain console output instead.

Warnings from `warnings.warn()` become WARNING entries showing the category, the message, and the file and line that raised them. They are still printed as usual. Python's warning filters decide which warnings appear (by default each one appears once per location). If you call `logging.captureWarnings(True)`, warnings arrive as log records instead.

## Plots

While a report is running, `plt.show()` adds every open figure to it before showing them as usual:

- Figures are added in figure-number order. A figure that hasn't changed since it was last added is skipped, so calling `plt.show()` repeatedly doesn't create duplicates.
- The title comes from the figure's `suptitle`, else from its first axes title, else it is "Figure N".
- Your figures stay open. With a desktop backend, `show()` opens windows and waits as it always does. In headless environments matplotlib picks a non-interactive backend and prints a warning, which is recorded like any other warning.

`report.plot(fig)` adds a figure explicitly and then closes it (pass `close=False` to keep it). Use the `dpi` argument to trade sharpness for file size. Plots are embedded as PNG images, typically 30 to 150 KB each.

## Jupyter notebooks

```python
import html_report as report
report.init("Notebook analysis", filename="reports/notebook.html")
# ...cells you run from now on are captured...
report.save()
```

- Reports aren't written automatically in a notebook, so call `report.save()`. You can call it as often as you like, and each call writes the report so far.
- Figures are captured when you call `plt.show()`. The automatic display at the end of a cell isn't captured.
- Re-running the cell with `init()` stops the old report and starts a fresh one.

See [examples/notebook.ipynb](../examples/notebook.ipynb).

## Several reports at once

- Calling `init()` again stops the previous `init()` report and starts a new one.
- `with report.report(...)` blocks can be nested. Inside a block, `report.table()` and the other functions go to that block's report. Afterwards the previous report is current again.
- For full control, create `HTMLReporter` objects yourself and call methods on them (see [examples/multiple_reports.py](../examples/multiple_reports.py)).

While several reports are capturing at the same time, console output, log records, warnings and uncaught exceptions go to all of them. Content you add with `table()`, `section()` and the other calls goes only to the report you call it on.

## Sharing reports safely

A report contains whatever your program printed, logged and plotted. Look through it before sending it to someone else.

The header also shows the command line, Python version and path, host name, platform, working directory and git commit. In the command line, the values of flags that look secret are replaced with `***`: names containing password, passwd, pwd, secret, token, api-key, access-key or credential (such as `--api-key VALUE` or `--password=VALUE`). To leave the whole block out, pass `run_info=False`.

The file is static. It loads nothing from the internet and sends nothing anywhere.

## Limits

- **Not captured:** output written directly to the operating system's file descriptors (by subprocesses or C extensions), bytes written to `sys.stdout.buffer`, and output from `multiprocessing` child processes.
- **Long console output:** each block of console output keeps its first and last 5,000 lines (`max_console_lines`, default 10,000) and says how many lines in between were left out.
- **Very long lines:** a line that still has no newline after 64 KB is recorded at that point anyway.
- **Tables** show 500 rows by default (`max_rows`) and say how many there were in total.

## Troubleshooting

**My INFO and DEBUG messages are missing.** Python's root logger only passes WARNING and above until you configure it. Call `logging.basicConfig(level=logging.INFO)` or set the level on your logger.

**No report file appeared.**

- Did `init()` actually run?
- Is `autosave=False`, or are you in Jupyter, where you need `report.save()`?
- The file name is relative to the working directory the program ran in.
- Watch the output for `Report saved to ...`.

**`plt.show()` opens a window and waits.** That is matplotlib's normal behaviour with a desktop backend. Use `report.plot()` instead, or set the environment variable `MPLBACKEND=Agg` for headless runs.

**Output from a subprocess is missing.** It goes straight to the terminal. Capture it and print it: `print(subprocess.run(cmd, capture_output=True, text=True).stdout)`.

**The report file is large.** Usually it's the plots. Use fewer or smaller ones (`dpi=100`), lower `max_rows`, or lower `max_console_lines`.
