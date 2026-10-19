"""What a crash looks like: the report is still written, marked Failed.

Run:   python examples/crash_report.py     (it stops with a KeyError on purpose)
Open:  reports/crash_report.html
"""
import html_report as report

report.init("Payment reconciliation", filename="reports/crash_report.html")

report.section("Matching")
payments = {"INV-1": 120.0, "INV-2": 75.5, "INV-3": 18.0}
invoices = {"INV-1": 120.0, "INV-2": 75.5}
for invoice, amount in payments.items():
    print(f"matching {invoice} ({amount:.2f})")
    expected = invoices[invoice]  # INV-3 has no invoice, so this raises and ends the run
    print(f"  matched, expected {expected:.2f}")
