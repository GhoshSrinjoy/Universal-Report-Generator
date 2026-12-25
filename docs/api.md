# API reference

```python
import html_report as report
```

The module-level functions work on the *current report*, which is the one started by `init()` or by the innermost `report()` block. To manage several reports yourself, use [`HTMLReporter`](#htmlreporter).

- [Starting and stopping](#starting-and-stopping): [`init`](#init), [`report`](#report), [`stop`](#stop), [`save`](#save), [`get_reporter`](#get_reporter)
- [Log messages](#log-messages): `log`, `debug`, `info`, `success`, `warning`, `error`, `exception`
- [Content](#content): [`section`](#section), [`table`](#table), [`plot`](#plot), [`code`](#code)
- [`HTMLReporter`](#htmlreporter)
- [Compatibility](#compatibility)

## Starting and stopping

### `init`

```python
init(title="Execution Report", theme="light", *, filename=None, autosave=None,
     capture_logging=True, run_info=True, partial=None, interactive_plots=True) -> HTMLReporter
```

Starts capturing into a new report and makes it the current report. A report previously started with `init()` is stopped first.

| Parameter | Description |
| --- | --- |
| `title` | Shown at the top of the report and in the browser tab. |
| `theme` | `"light"`, `"dark"` or `"auto"` (follows the viewer's system setting). Viewers can also switch with the button in the report. |
| `filename` | Where the report is written when the program exits. Default `report.html`. |
| `autosave` | Write the report at exit if it was never saved, or if the program crashed. Default: on in scripts, off in Jupyter and the interactive prompt. |
| `capture_logging` | Record `logging` output as structured entries. With `False`, log output printed to the console is kept as plain console lines. |
| `run_info` | Show the command line, Python version, host, working directory and git commit in the header. |
| `partial` | Keep an unfinished copy of the report on disk while the program runs, so that something is left if it is killed. Default: the same as `autosave`. See [If the process is killed](guide.md#if-the-process-is-killed). |
| `interactive_plots` | Show matplotlib figures as interactive charts where possible. With `False`, all of them are pictures. See [Plots](guide.md#plots). |

Returns the new [`HTMLReporter`](#htmlreporter).

Under [`python -m html_report`](cli.md), `init()` joins the command line's report instead of starting another one. It uses `title` if you pass one.

### `report`

```python
report(title="Execution Report", filename="report.html", theme="light", *,
       capture_logging=True, run_info=True, partial=True, interactive_plots=True)
```

A context manager. Everything inside the `with` block is captured into a separate report, which is saved to `filename` when the block ends. The `with` statement gives you that `HTMLReporter`.

```python
with report.report(title="Load step", filename="reports/load.html") as rep:
    load()
```

- If the block finishes, the status is **Succeeded**.
- If the block raises, the exception and its traceback are recorded, the status is **Failed** (**Interrupted** for Ctrl+C), the report is saved, and the exception continues as usual.
- `sys.exit(code)` inside the block sets the status from the exit code.
- If saving fails while an exception is on its way out, you get a warning instead of a second exception, so the original error is never hidden.
- If the process is killed inside the block, the [unfinished copy](guide.md#if-the-process-is-killed) is left.

Inside the block, `report.table()` and the other functions add to this report. After the block, the previous current report becomes current again. Blocks can be nested; an outer report also receives the console output of an inner block.

### `stop`

```python
stop() -> None
```

Stops capturing into the current report, without saving it. It is safe to call more than once, or when no report was started.

### `save`

```python
save(filename=None) -> str
```

Writes the current report and returns its path. `filename` defaults to the `filename` given to `init()`, else `report.html`. Folders are created as needed. The file is written under a temporary name and then renamed, so nobody ever opens a half-written report. You can save as often as you like; each save writes the report so far. It prints `Report saved to <path>`; that message isn't recorded in the report.

### `get_reporter`

```python
get_reporter() -> HTMLReporter
```

Returns the current report. If no report was started, it starts one with the default settings and issues a warning.

## Log messages

```python
log(message, level="INFO", metadata=None)
debug(message, metadata=None)
info(message, metadata=None)
success(message, metadata=None)
warning(message, metadata=None)
error(message, metadata=None, *, exc_info=False)
exception(message="", metadata=None)
```

| Parameter | Description |
| --- | --- |
| `message` | Anything; converted with `str()`. Line breaks are kept. |
| `level` | A level name, `"DEBUG"`, `"INFO"`, `"SUCCESS"`, `"WARNING"`, `"ERROR"` or `"CRITICAL"` (any case), or a `logging` level number such as `logging.WARNING`. |
| `metadata` | A dict shown under the message as `key: value` pairs. Lists and dicts are shown as JSON, and long values are shortened. |
| `exc_info` | With `True`, attaches the traceback of the exception being handled. |

`exception()` is `error()` with the traceback attached; call it inside an `except` block. Without a message, it uses the exception itself (`KeyError: 'id'`).

The header counts errors and warnings, and each section shows its own counts in the side panel.

```python
report.success("Model saved")
report.log("Processing file", metadata={"file": "data.csv", "rows": 10_000})
try:
    upload()
except OSError:
    report.exception("Upload failed")
```

## Content

### `section`

```python
section(title) -> None
```

Starts a new section. Everything recorded after it belongs to it until the next section. Sections can be folded, and they are listed in the side panel with their error and warning counts.

### `table`

```python
table(data, title="Table", *, headers=None, max_rows=500) -> None
```

| `data` | Becomes |
| --- | --- |
| pandas `DataFrame` | Its columns. The index is shown as row headers, unless it is the plain 0, 1, 2... index. |
| pandas `Series` | One column, named after the series, with its index |
| `dict` of single values | A Key / Value table, e.g. `{"accuracy": 0.95, "f1": 0.91}`. Up to 8 short values are shown side by side instead, unless you pass `headers`. |
| `dict` of lists | One column per key, e.g. `{"name": ["Ann", "Bob"], "age": [31, 27]}`; shorter columns are padded |
| `list` of dicts | One row per dict; the columns are every key seen, in order |
| `list` of lists or tuples | Rows. **The first row is the header** unless you pass `headers`. |
| numpy array, 1-D or 2-D | Rows, with numbered columns unless you pass `headers` |
| any other iterable of values | One column called `value` |

| Parameter | Description |
| --- | --- |
| `title` | Shown above the table, with its size. |
| `headers` | Column names, for lists of rows and arrays. |
| `max_rows` | Rows to include (default 500, `None` for all). The report says how many rows there were in total. |

The data is copied when you call `table()`, so later changes to it don't change the report. Numbers are right-aligned, shown compactly (up to 6 significant digits), and sort numerically when a viewer clicks the column header. Any other type of `data` raises `TypeError`.

### `plot`

```python
plot(fig=None, title="Plot", *, close=True, dpi=150) -> None
```

Adds a matplotlib figure: as an [interactive chart](guide.md#interactive-charts) if everything in it can be shown that way, and as a PNG picture otherwise.

| Parameter | Description |
| --- | --- |
| `fig` | The figure. Default: the current figure. If no figure is open, nothing is added and a warning is issued. Any object with a matplotlib-style `savefig()` works, such as seaborn's `FacetGrid`. |
| `title` | Shown above the plot. |
| `close` | Close the figure afterwards (default). Pass `False` to keep using it. |
| `dpi` | Resolution of the picture. It makes no difference to an interactive chart. |

Often you don't need `plot()` at all: while a report is capturing, `plt.show()` adds every open figure on its own. See [Plots](guide.md#plots).

### `code`

```python
code(code, language="python", title="Code") -> None
```

Adds a code listing. Indentation shared by every line, and blank lines at the start and end, are removed. Python is syntax-highlighted; other languages are shown as plain text. Each listing has a Copy button.

## HTMLReporter

```python
HTMLReporter(title="Execution Report", theme="light", *, filename=None, autosave=None,
             capture_logging=True, run_info=True, max_console_lines=10000, partial=None,
             interactive_plots=True)
```

A report you manage yourself. Creating one doesn't start capturing; call `start()`.

```python
from html_report import HTMLReporter

rep = HTMLReporter("Worker 1", filename="reports/worker-1.html")
rep.start()
print("captured")
rep.table({"items": 10}, title="Counts")
rep.stop()
rep.save()
```

| Member | Description |
| --- | --- |
| `start()` | Start capturing. Returns the reporter. |
| `stop()` | Stop capturing. Safe to call more than once. |
| `save(filename=None, *, announce=True)` | Write the report and return its path. `announce=False` skips the "Report saved" message. |
| `generate_html()` | The report as an HTML string. |
| `log()`, `debug()`, `info()`, `success()`, `warning()`, `error()`, `exception()`, `section()`, `table()`, `plot()`, `code()` | The same as the module-level functions, for this report. |
| `status` | `"success"`, `"failed"`, `"interrupted"` or `"completed"`. See [How a run ends](guide.md#how-a-run-ends). |
| `duration` | Seconds from the report's creation until it stopped (or until now). |
| `capturing` | Whether it is capturing right now. |
| `exit_code` | Set it if you know the program's exit code: `0` marks the run as succeeded, anything else as failed. |
| `title`, `theme`, `filename`, `autosave`, `capture_logging` | The settings. You can change them any time before saving. |
| `partial` | Whether an unfinished copy is kept on disk. Change it before `start()`. |
| `interactive_plots` | Whether figures become interactive charts. A change applies to the figures you add from then on. |
| `max_console_lines` | The most lines kept per block of console output. Beyond it, the first and last halves are kept. `None` keeps everything. |
| `entries` | The recorded entries, as a list of dicts. The format may change between versions. |

While several reporters capture at the same time, console output, log records, warnings and uncaught exceptions go to all of them. Content you add goes to the reporter you call it on.

## Compatibility

- `import html_report_generator` gives you the same module as `import html_report`, so version 1 code keeps working.
- `OutputCapture` is another name for `StreamCapture`, the stand-in for `sys.stdout` / `sys.stderr` used while capturing.
- `html_report.__version__` is the package version.
