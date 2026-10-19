"""Quick start: two lines turn a script's output into an HTML report.

Run:   python examples/quickstart.py
Open:  reports/quickstart.html
"""
import html_report as report

report.init("Quick start", filename="reports/quickstart.html")

print("Everything printed from here on is captured.")

report.section("Inputs")
report.info("Reading the customer list")
customers = [
    {"name": "Asha", "plan": "pro", "seats": 12},
    {"name": "Ben", "plan": "free", "seats": 1},
    {"name": "Chen", "plan": "team", "seats": 5},
]
report.table(customers, title="Customers")

report.section("Results")
seats = sum(c["seats"] for c in customers)
paying = sum(c["plan"] != "free" for c in customers)
print(f"Total seats: {seats}")
report.table({"customers": len(customers), "paying": paying, "seats": seats}, title="Summary")
report.success("Done")

# No save() needed: the report is written when the script exits, even if it crashes.
