# Examples

Each example is a small, runnable script. Run it from the repository root and its report appears in a `reports/` folder in your current directory. Open the HTML file in any browser.

| Example | What it shows | Run |
| --- | --- | --- |
| [quickstart.py](quickstart.py) | `init()`, sections, tables from lists and dicts, log levels | `python examples/quickstart.py` |
| [context_manager.py](context_manager.py) | Reporting one block of code; one report per dataset | `python examples/context_manager.py` |
| [ml_training.py](ml_training.py) | Progress bars, `logging`, metric tables, a code listing, a loss curve captured from `plt.show()` and shown as an interactive chart (needs matplotlib) | `python examples/ml_training.py` |
| [etl_pipeline.py](etl_pipeline.py) | A logging-based job: warnings, metadata, a handled error with its traceback, data-quality tables | `python examples/etl_pipeline.py` |
| [crash_report.py](crash_report.py) | A script that crashes: the report is still written, marked **Failed**, with the traceback | `python examples/crash_report.py` |
| [plain_script.py](plain_script.py) | A script with no html_report code, reported through the command line | `python -m html_report -o reports/plain_script.html examples/plain_script.py --rows 5` |
| [multiple_reports.py](multiple_reports.py) | The `HTMLReporter` class: several reports at once, plus a summary | `python examples/multiple_reports.py` |
| [notebook.ipynb](notebook.ipynb) | Using it in Jupyter, where you save the report yourself | Open in Jupyter |

`crash_report.py` exits with an error on purpose, so that you can see what a failed run looks like.

## Things to try in a report

- Click **1 error** or **1 warning** in the header to jump to it.
- Type in the search box (press `/` to focus it). Matching lines stay visible, even inside long console output.
- Use the **Console**, **Info** and **Warnings** buttons to hide what you don't need.
- Click a table header to sort by that column.
- Point at the loss curves in the `ml_training.py` report to read their values. Drag across the chart to zoom in, and double-click to zoom out.
- Click a block in the timeline, or a section in the side panel, to go there. **Sections** folds the panel away.
- Collapse sections, switch between light and dark mode, or print the page. Printing expands all sections.
