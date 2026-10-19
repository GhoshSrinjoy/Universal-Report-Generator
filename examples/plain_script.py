"""A plain script with no html_report code in it.

Run it through the command-line runner to get a report anyway:

    python -m html_report -o reports/plain_script.html examples/plain_script.py --rows 5

or, once the package is installed:

    html-report -o reports/plain_script.html examples/plain_script.py --rows 5
"""
import argparse
import logging
import statistics

parser = argparse.ArgumentParser(description="Print some squares and their statistics.")
parser.add_argument("--rows", type=int, default=5)
args = parser.parse_args()

logging.basicConfig(level=logging.INFO)
logging.info("generating %d rows", args.rows)

values = [i * i for i in range(1, args.rows + 1)]
for i, value in enumerate(values, 1):
    print(f"row {i}: {value}")
print(f"mean={statistics.mean(values):.2f} median={statistics.median(values)}")

if args.rows < 10:
    logging.warning("fewer than 10 rows; the statistics may not mean much")
