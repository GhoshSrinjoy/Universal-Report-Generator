"""Manage several reports yourself with the HTMLReporter class.

Each worker gets its own report, and a summary report links the results together.
While two reports are capturing, printed output goes into both.

Run:   python examples/multiple_reports.py
Open:  reports/summary.html, reports/worker-1.html, reports/worker-2.html
"""
from html_report import HTMLReporter

summary = HTMLReporter("Batch summary", filename="reports/summary.html")
summary.start()
summary.section("Workers")

results = []
for worker in (1, 2):
    rep = HTMLReporter(f"Worker {worker}", filename=f"reports/worker-{worker}.html")
    rep.start()
    print(f"worker {worker}: processing {10 * worker} items")
    rep.table({"items": 10 * worker, "errors": worker - 1}, title="Counts")
    if worker == 2:
        rep.warning("one item failed validation and was skipped")
    rep.stop()
    rep.save()
    results.append({"worker": worker, "items": 10 * worker, "errors": worker - 1,
                    "report": f"worker-{worker}.html"})

summary.table(results, title="Results")
summary.success("All workers finished")
summary.stop()
summary.save()
