"""An ETL job that reports through the standard logging module.

Shows logging levels, warnings, metadata, a handled error with its traceback,
and data-quality tables. Uses only the standard library.

Run:   python examples/etl_pipeline.py
Open:  reports/etl_pipeline.html
"""
import csv
import io
import logging
import warnings

import html_report as report

RAW_CSV = """order_id,customer,amount,currency
1001,Asha,120.50,EUR
1002,Ben,,EUR
1003,Chen,89.99,USD
1004,Dana,abc,EUR
1005,Eli,42.00,EUR
"""

report.init("Nightly orders ETL", filename="reports/etl_pipeline.html")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("etl")

report.section("Extract")
rows = list(csv.DictReader(io.StringIO(RAW_CSV)))
log.info("read %d rows from orders.csv", len(rows))
report.table(rows, title="Raw rows")

report.section("Transform")
clean, rejected = [], []
for row in rows:
    try:
        amount = float(row["amount"])
    except ValueError:
        reason = "amount is not a number" if row["amount"] else "amount is missing"
        rejected.append({**row, "reason": reason})
        continue
    if row["currency"] != "EUR":
        warnings.warn(f"order {row['order_id']}: converting {row['currency']} to EUR at a fixed rate")
        amount = round(amount * 0.92, 2)
    clean.append({"order_id": row["order_id"], "customer": row["customer"], "amount_eur": amount})

log.warning("rejected %d of %d rows", len(rejected), len(rows))
report.table(rejected, title="Rejected rows")

report.section("Load")
try:
    raise ConnectionError("warehouse unreachable (timeout after 30 s)")
except ConnectionError:
    log.exception("loading into the warehouse failed; using the local fallback")

report.info("Loaded orders into the fallback store", metadata={"rows": len(clean), "path": "fallback/orders.csv"})
report.table({"read": len(rows), "loaded": len(clean), "rejected": len(rejected)}, title="Run summary")
report.success("ETL finished using the fallback store")
