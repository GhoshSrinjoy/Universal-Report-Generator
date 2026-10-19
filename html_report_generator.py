"""Compatibility alias: ``import html_report_generator`` gives you the ``html_report`` package."""
import sys

import html_report

sys.modules[__name__] = html_report
