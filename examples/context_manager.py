"""Report just one block of code, and write one report per dataset.

Run:   python examples/context_manager.py
Open:  reports/dataset-a.html and reports/dataset-b.html
"""
import html_report as report

DATASETS = {
    "dataset-a": [3, 1, 4, 1, 5, 9, 2, 6],
    "dataset-b": [2, 7, 1, 8, 2, 8],
}

for name, values in DATASETS.items():
    # Everything inside the with block goes into this dataset's report, which is
    # saved when the block ends (also if it raises).
    with report.report(title=f"Analysis of {name}", filename=f"reports/{name}.html"):
        print(f"Analysing {len(values)} values")
        report.section("Statistics")
        mean = sum(values) / len(values)
        report.table({"count": len(values), "min": min(values), "max": max(values), "mean": round(mean, 3)},
                     title="Summary statistics")
        if max(values) > 8:
            report.warning("Values above 8 found; check for outliers")
        report.success("Analysis finished")

print("This line runs after both reports were saved, so it is in neither of them.")
