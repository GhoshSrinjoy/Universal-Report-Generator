# Command line

Run any Python script unchanged and get a report of the run:

```bash
python -m html_report [options] script.py [script arguments ...]
python -m html_report [options] -m package.module [module arguments ...]
```

Once the package is installed, the `html-report` command does the same thing as `python -m html_report`.

Options go **before** the script name. Everything after the script name is passed to your script untouched, so your script can have its own `-o` or `--title` flags.

## Options

| Option | Default | Description |
| --- | --- | --- |
| `-o FILE`, `--output FILE` | `<script name>_report.html` in the current directory | Where to write the report. Folders are created as needed. |
| `-t TEXT`, `--title TEXT` | The script's file name, or `python -m <module>` | The report title. |
| `--theme {light,dark,auto}` | `auto` | Colour theme. `auto` follows the viewer's system setting. |
| `--open` | off | Open the report in your web browser when the run ends. |
| `--no-logging` | off | Don't record `logging` output as structured entries. Anything your handlers print still appears as console output. |
| `--no-partial` | off | Don't keep an unfinished copy of the report on disk while the script runs. |
| `--picture-plots` | off | Add plots as pictures instead of [interactive charts](guide.md#interactive-charts). |
| `-h`, `--help` | | Show the help text. |

## What happens

- Your script runs as `__main__`, the same as with `python script.py`. It gets the same `sys.argv`, the same `sys.path[0]` (the script's folder) and the same output in your terminal. With `-m`, the module runs as with `python -m`.
- Everything it prints, logs, warns about or shows with `plt.show()` is recorded, plus the traceback if it crashes.
- While it runs, an unfinished copy of the report is kept next to it as `<name>.partial.html`. That is what remains if the process is killed. See [If the process is killed](guide.md#if-the-process-is-killed).
- When it ends, the report is written, the unfinished copy is deleted, and `html_report: report saved to <file>` is printed to **stderr**, so the script's own stdout stays clean if you pipe it somewhere.

## Exit codes

The runner exits with your script's exit code:

| The run ended with | Exit code | Report status |
| --- | --- | --- |
| The end of the script | `0` | Succeeded |
| `sys.exit(n)` | `n` (`1` for `sys.exit("message")`) | Succeeded if `n` is 0, otherwise Failed |
| An uncaught exception | `1` | Failed, with the traceback |
| Ctrl+C | `130` | Interrupted |
| Being killed | Whatever the system reports | Unfinished, in `<name>.partial.html` |
| A bad option or a missing script | `2` | No report |

The traceback printed in your terminal starts in your script; the runner's own frames are left out.

## Scripts that use html_report themselves

You can combine the runner with the Python API:

- `report.init()` joins the runner's report instead of starting another one, and uses its title if you pass one.
- `report.section()`, `report.table()` and the other functions add to the runner's report.
- `with report.report(...)` blocks still write their own files. Their console output also appears in the runner's report.
- `report.save(path)` writes an extra copy of the report at that point.
- `report.stop()` stops recording for the rest of the run.

## Examples

```bash
python -m html_report train.py --epochs 10                    # writes train_report.html
python -m html_report -o reports/nightly.html -t "Nightly ETL" etl.py --date 2026-10-19
python -m html_report --open -m mypackage.cli sync --dry-run
html-report --theme dark analysis.py
```
