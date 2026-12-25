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
| `plt.show()` | Every open figure, as an [interactive chart](#plots) where possible and as a picture otherwise |
| An uncaught exception | An exception card with the code around each step, and a **Failed** status |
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

Sections are listed in the side panel with their own error and warning counts, which makes a long run easy to navigate. See the [API reference](api.md#table) for every shape `table()` accepts.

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

### If the process is killed

A process that is killed (`kill -9`, the out-of-memory killer, `os._exit()`, a crash in native code) gets no chance to save its report. What it recorded isn't lost, though. While a program runs, an unfinished copy of its report is kept where the report will be, under the name `<name>.partial.html`.

- **It's a complete page,** marked **Unfinished**. You can also open it while the program is still running, and reload it to see what's new.
- **It's up to date.** Everything is written to the file before the call that recorded it returns. Only in a flood of output, or on a very slow disk, does the file lag behind, by about half a second.
- **It goes away on its own** when the report is saved or the program ends normally. A copy that is left behind belongs to a run that was killed, and the next run that writes the same report replaces it.
- **It's your backup if saving fails,** for example because the disk is full. The copy is then kept, and the error message says where it is.

The copy is kept wherever reports are saved automatically: in scripts, in `with` blocks and on the command line. In Jupyter you can ask for one with `partial=True`. To do without it, pass `partial=False`, or `--no-partial` on the command line. It costs about 0.01 ms per recorded line.

When several programs write the same report at the same time, the other copies are named `<name>.partial-2.html` and so on. If the report's folder doesn't exist yet, the copy starts out in the closest folder that does.

## Reading a report

A report is one HTML file. It needs no internet connection or server, and it opens in any browser.

- **Header:** the title, the status with the time the run took, and the command line. If an error ended the run, it comes next, with a link to its traceback. Below are the numbers of errors, warnings, sections, tables, plots and lines of output; click the errors or warnings to jump to the first one. Then come the start time, Python version, host, git branch and commit (noting uncommitted changes) and working directory.
- **Timeline:** where the time went, if the run took a second or more and has more than one section. Each section is a block as wide as its share of the run, with the warnings and errors marked above it. Point at a block or a mark for details, or click it to go there.
- **Side panel:** every section, with the time it took and its error and warning counts. The section you're reading is highlighted. Click **Sections** to fold the panel away; the browser remembers your choice. On narrow screens the panel is hidden.
- **Search:** type in the box (press `/` to jump to it, Esc to clear). Entries that don't match are hidden, and inside long console blocks only the matching lines stay.
- **Filters:** the **Console**, **Debug**, **Info**, **Success**, **Warnings** and **Errors** buttons hide or show each kind of entry.
- **Timestamps:** times are shown relative to the start of the run (`+1:05.3`). Hover over one to see the exact time.
- **Tables:** click a column header to sort, and click again to reverse. With the keyboard, use Tab and Enter.
- **Charts:** point at a chart to read its values, drag across it to zoom in, and double-click to zoom out again. Click a name in the legend to hide or show it. **Table** lists the numbers. With the keyboard, press Tab to get to a chart, then use the arrow keys, Home and End.
- **Errors:** a traceback shows each step with the code around it, and marks the line that failed. Steps in the standard library and in installed packages are folded, so that your own code stands out. **As plain text** shows the traceback the way Python prints it, and **Copy** copies that.
- **Code:** each listing has a Copy button.
- **Folding and theme:** **Collapse all** / **Expand all**, and **Dark mode** / **Light mode**.
- **Printing:** sections and tracebacks expand, the toolbar and side panel are left out, and a dark report prints in light colours.

With JavaScript turned off, everything is still visible, charts included; only search, filters, sorting, the values in charts and the buttons are missing.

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

Warnings from `warnings.warn()` become WARNING entries showing the category, the message, and the line of code that raised them. They are still printed as usual. Python's warning filters decide which warnings appear (by default each one appears once per location). If you call `logging.captureWarnings(True)`, warnings arrive as log records instead.

## Plots

While a report is running, `plt.show()` adds every open figure to it before showing them as usual:

- Figures are added in figure-number order. A figure that hasn't changed since it was last added is skipped, so calling `plt.show()` repeatedly doesn't create duplicates.
- The title comes from the figure's `suptitle`, else from its first axes title, else it is "Figure N".
- Your figures stay open. With a desktop backend, `show()` opens windows and waits as it always does. In headless environments matplotlib picks a non-interactive backend and warns in the terminal that it can't show the figure. The report leaves that warning out, because the figure is in it.

`report.plot(fig)` adds a figure explicitly and then closes it (pass `close=False` to keep it).

### Interactive charts

Where it can, the report turns a figure into a chart that you can explore: read values, zoom in, hide lines, or see the numbers as a table. You don't have to do anything for it, and there is no plotting library in the page. A chart is plain HTML and SVG, typically 2 to 10 KB (up to about 40 KB for a very long line), where a picture takes 30 to 150 KB. Charts also follow the report's light and dark themes.

| Becomes a chart | Stays a picture |
| --- | --- |
| Lines, steps, stems, bars, histograms and scatter plots, with error bars, and with shaded areas around or below lines | Heat maps and other images, pie charts, box plots, contours, areas without a line, 3D and polar plots |
| Axes with numbers, dates, names, percentages or logarithms | Two y axes in one plot, dots coloured by a colour map, arrows |
| Figures with up to 16 subplots | Figures with something drawn outside the axes |

This includes many of the plots that pandas and seaborn draw. A figure only becomes a chart if everything in it can be shown that way; if anything can't, you get the picture that matplotlib draws.

Some things differ from the picture:

- **Colours:** matplotlib's default colours become the report's own. Colours you chose yourself stay.
- **Long lines** are drawn from at most about 1,500 points, or fewer if there are many of them. The points are chosen so that peaks and gaps are kept, and a note below the chart says how many there are.
- **Stacked bars,** and stacked areas as pandas draws them, show the value of each part, not the running total.
- **The values are in the file,** because the chart shows them. For a long line, that means the points it is drawn from.

If you prefer pictures, for example to save them from the report, pass `interactive_plots=False` to `init()` or `report()`, or use `--picture-plots` on the command line. For pictures, the `dpi` argument of `report.plot()` trades sharpness for file size.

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

A report contains whatever your program printed, logged and plotted. Look through it before sending it to someone else. Two things are easy to miss:

- An interactive chart contains the values it was drawn from, not just the drawing.
- A traceback shows the lines of code around each step. It never shows the values of variables, except where they are part of the error message.

The header also shows the command line, Python version and path, host name, platform, working directory and git commit. In the command line, the values of flags that look secret are replaced with `***`: names containing password, passwd, pwd, secret, token, api-key, access-key or credential (such as `--api-key VALUE` or `--password=VALUE`). To leave the whole block out, pass `run_info=False`.

The file is static. It loads nothing from the internet and sends nothing anywhere.

## Limits

- **Not captured:** output written directly to the operating system's file descriptors (by subprocesses or C extensions), bytes written to `sys.stdout.buffer`, and output from `multiprocessing` child processes. A report covers the process that started it. To report on a worker process as well, use `with report.report(...)` inside the function it runs, with a file name of its own.
- **Long console output:** each block of console output keeps its first and last 5,000 lines (`max_console_lines`, default 10,000) and says how many lines in between were left out.
- **Very long lines:** a line that still has no newline after 64 KB is recorded at that point anyway.
- **Tables** show 500 rows by default (`max_rows`) and say how many there were in total.
- **Interactive charts** hold up to 20 lines or groups per subplot, with up to 3,000 dots in a group and 400 bars in all. Anything bigger stays a picture. Lines can be as long as you like.
- **On Windows,** the folder with the unfinished copy can't be renamed while the program runs. Pass `partial=False` if your program needs to do that.

## Troubleshooting

**My INFO and DEBUG messages are missing.** Python's root logger only passes WARNING and above until you configure it. Call `logging.basicConfig(level=logging.INFO)` or set the level on your logger.

**No report file appeared.**

- Did `init()` actually run?
- Is `autosave=False`, or are you in Jupyter, where you need `report.save()`?
- The file name is relative to the working directory the program ran in.
- Watch the output for `Report saved to ...`.
- Was the process killed? Then look for `<name>.partial.html`.

**There is a `.partial.html` file next to my report.** It belongs to a run that is still going, or to one that was killed. It has everything that run recorded, so read it and then delete it. The next run that writes the same report replaces it anyway.

**My plot is a picture, not a chart.** Something in it can't be shown as a chart yet. See [Interactive charts](#interactive-charts).

**I want the plot exactly as matplotlib draws it.** Pass `interactive_plots=False` to `init()`, or use `--picture-plots`.

**`plt.show()` opens a window and waits.** That is matplotlib's normal behaviour with a desktop backend. Use `report.plot()` instead, or set the environment variable `MPLBACKEND=Agg` for headless runs.

**Output from a subprocess is missing.** It goes straight to the terminal. Capture it and print it: `print(subprocess.run(cmd, capture_output=True, text=True).stdout)`.

**The report file is large.** Usually it's plots that are pictures. Use fewer or smaller ones (`dpi=100`), lower `max_rows`, or lower `max_console_lines`.
