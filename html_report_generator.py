# html_report.py
"""
Universal HTML Report Generator
Import this module to automatically capture logs, prints, and debug info into an HTML report
"""

import sys
import io
import traceback
import datetime
import json
import base64
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Union
import inspect
import re
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import pandas as pd
from io import BytesIO
import numpy as np


class HTMLReporter:
    """Main reporter class that captures all output and generates HTML reports"""
    
    def __init__(self, title: str = "Execution Report", theme: str = "light"):
        self.title = title
        self.theme = theme
        self.entries: List[Dict[str, Any]] = []
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr
        self.capturing = False
        self.plots: List[str] = []
        self._plot_counter = 0
        
    def start(self):
        """Start capturing output"""
        if not self.capturing:
            sys.stdout = OutputCapture(self, 'stdout')
            sys.stderr = OutputCapture(self, 'stderr')
            self.capturing = True
            self.start_time = datetime.datetime.now()
            
    def stop(self):
        """Stop capturing output"""
        if self.capturing:
            sys.stdout = self.original_stdout
            sys.stderr = self.original_stderr
            self.capturing = False
            
    def log(self, message: str, level: str = "INFO", metadata: Dict = None):
        """Log a message with a specific level"""
        entry = {
            'timestamp': datetime.datetime.now().isoformat(),
            'type': 'log',
            'level': level,
            'message': str(message),
            'metadata': metadata or {}
        }
        self.entries.append(entry)
        
    def debug(self, message: str, metadata: Dict = None):
        """Log a debug message"""
        self.log(message, "DEBUG", metadata)
        
    def info(self, message: str, metadata: Dict = None):
        """Log an info message"""
        self.log(message, "INFO", metadata)
        
    def warning(self, message: str, metadata: Dict = None):
        """Log a warning message"""
        self.log(message, "WARNING", metadata)
        
    def error(self, message: str, metadata: Dict = None):
        """Log an error message"""
        self.log(message, "ERROR", metadata)
        
    def table(self, data: Union[pd.DataFrame, List[List], Dict], title: str = "Table"):
        """Add a table to the report"""
        if isinstance(data, pd.DataFrame):
            html_table = data.to_html(classes='data-table', index=False)
        elif isinstance(data, dict):
            df = pd.DataFrame(data)
            html_table = df.to_html(classes='data-table', index=False)
        else:
            # Assume it's a list of lists
            df = pd.DataFrame(data[1:], columns=data[0] if data else [])
            html_table = df.to_html(classes='data-table', index=False)
            
        entry = {
            'timestamp': datetime.datetime.now().isoformat(),
            'type': 'table',
            'title': title,
            'content': html_table
        }
        self.entries.append(entry)
        
    def plot(self, fig=None, title: str = "Plot"):
        """Add a matplotlib figure to the report"""
        if fig is None:
            fig = plt.gcf()
            
        # Save plot to base64
        buffer = BytesIO()
        fig.savefig(buffer, format='png', dpi=150, bbox_inches='tight')
        buffer.seek(0)
        img_base64 = base64.b64encode(buffer.read()).decode()
        
        entry = {
            'timestamp': datetime.datetime.now().isoformat(),
            'type': 'plot',
            'title': title,
            'content': f'<img src="data:image/png;base64,{img_base64}" class="plot-image">'
        }
        self.entries.append(entry)
        plt.close(fig)
        
    def section(self, title: str):
        """Add a section header"""
        entry = {
            'timestamp': datetime.datetime.now().isoformat(),
            'type': 'section',
            'title': title
        }
        self.entries.append(entry)
        
    def code(self, code: str, language: str = "python", title: str = "Code"):
        """Add a code block to the report"""
        entry = {
            'timestamp': datetime.datetime.now().isoformat(),
            'type': 'code',
            'language': language,
            'title': title,
            'content': code
        }
        self.entries.append(entry)
        
    def generate_html(self) -> str:
        """Generate the final HTML report"""
        html_entries = []
        
        for entry in self.entries:
            if entry['type'] == 'log':
                level_class = f"log-{entry['level'].lower()}"
                html_entries.append(f'''
                    <div class="log-entry {level_class}">
                        <span class="timestamp">{entry['timestamp']}</span>
                        <span class="level">[{entry['level']}]</span>
                        <span class="message">{entry['message']}</span>
                    </div>
                ''')
            elif entry['type'] == 'print':
                html_entries.append(f'''
                    <div class="print-entry">
                        <span class="timestamp">{entry['timestamp']}</span>
                        <pre class="print-content">{entry['content']}</pre>
                    </div>
                ''')
            elif entry['type'] == 'error_trace':
                html_entries.append(f'''
                    <div class="error-entry">
                        <span class="timestamp">{entry['timestamp']}</span>
                        <pre class="error-content">{entry['content']}</pre>
                    </div>
                ''')
            elif entry['type'] == 'table':
                html_entries.append(f'''
                    <div class="table-entry">
                        <h3>{entry['title']}</h3>
                        <span class="timestamp">{entry['timestamp']}</span>
                        {entry['content']}
                    </div>
                ''')
            elif entry['type'] == 'plot':
                html_entries.append(f'''
                    <div class="plot-entry">
                        <h3>{entry['title']}</h3>
                        <span class="timestamp">{entry['timestamp']}</span>
                        {entry['content']}
                    </div>
                ''')
            elif entry['type'] == 'section':
                html_entries.append(f'''
                    <div class="section-header">
                        <h2>{entry['title']}</h2>
                        <span class="timestamp">{entry['timestamp']}</span>
                    </div>
                ''')
            elif entry['type'] == 'code':
                html_entries.append(f'''
                    <div class="code-entry">
                        <h3>{entry['title']}</h3>
                        <span class="timestamp">{entry['timestamp']}</span>
                        <pre><code class="language-{entry['language']}">{entry['content']}</code></pre>
                    </div>
                ''')
        
        theme_css = self._get_theme_css()
        
        html = f'''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>{self.title}</title>
    <style>
        {theme_css}
    </style>
</head>
<body>
    <div class="container">
        <h1>{self.title}</h1>
        <div class="report-info">
            Generated: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        </div>
        <div class="content">
            {''.join(html_entries)}
        </div>
    </div>
</body>
</html>
        '''
        return html
    
    def _get_theme_css(self) -> str:
        """Get CSS for the selected theme"""
        base_css = '''
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            line-height: 1.6;
            margin: 0;
            padding: 0;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }
        h1 {
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
        }
        .report-info {
            color: #666;
            font-style: italic;
            margin-bottom: 20px;
        }
        .timestamp {
            color: #888;
            font-size: 0.9em;
            margin-right: 10px;
        }
        .log-entry {
            padding: 8px;
            margin: 5px 0;
            border-radius: 4px;
            font-family: 'Consolas', 'Monaco', monospace;
        }
        .log-debug { background: #f0f0f0; color: #666; }
        .log-info { background: #e3f2fd; color: #1976d2; }
        .log-warning { background: #fff3cd; color: #856404; }
        .log-error { background: #f8d7da; color: #721c24; }
        .level {
            font-weight: bold;
            margin-right: 10px;
        }
        .print-entry {
            background: #f5f5f5;
            padding: 10px;
            margin: 10px 0;
            border-left: 4px solid #2196f3;
        }
        .error-entry {
            background: #ffebee;
            padding: 10px;
            margin: 10px 0;
            border-left: 4px solid #f44336;
        }
        pre {
            margin: 0;
            white-space: pre-wrap;
            word-wrap: break-word;
        }
        .data-table {
            border-collapse: collapse;
            width: 100%;
            margin: 10px 0;
        }
        .data-table th, .data-table td {
            border: 1px solid #ddd;
            padding: 8px;
            text-align: left;
        }
        .data-table th {
            background-color: #4CAF50;
            color: white;
        }
        .data-table tr:nth-child(even) {
            background-color: #f2f2f2;
        }
        .plot-image {
            max-width: 100%;
            height: auto;
            margin: 10px 0;
        }
        .section-header {
            margin-top: 30px;
            margin-bottom: 20px;
            border-bottom: 2px solid #3498db;
        }
        .table-entry, .plot-entry, .code-entry {
            margin: 20px 0;
            padding: 15px;
            background: #f8f9fa;
            border-radius: 5px;
        }
        code {
            background: #f4f4f4;
            padding: 2px 4px;
            border-radius: 3px;
        }
        '''
        
        if self.theme == "dark":
            base_css += '''
            body {
                background: #1a1a1a;
                color: #e0e0e0;
            }
            .log-debug { background: #2a2a2a; color: #999; }
            .log-info { background: #1e3a5f; color: #64b5f6; }
            .log-warning { background: #5d4e37; color: #ffb74d; }
            .log-error { background: #5d2f31; color: #ef5350; }
            .print-entry { background: #2a2a2a; border-left-color: #64b5f6; }
            .error-entry { background: #3e2723; border-left-color: #ef5350; }
            .data-table th { background-color: #2e7d32; }
            .data-table td { border-color: #444; }
            .table-entry, .plot-entry, .code-entry { background: #2a2a2a; }
            code { background: #333; }
            '''
            
        return base_css
    
    def save(self, filename: str = "report.html"):
        """Save the report to a file"""
        with open(filename, 'w', encoding='utf-8') as f:
            f.write(self.generate_html())
        print(f"Report saved to {filename}")


class OutputCapture(io.TextIOBase):
    """Custom stdout/stderr to capture print statements"""
    
    def __init__(self, reporter: HTMLReporter, stream_type: str):
        self.reporter = reporter
        self.stream_type = stream_type
        self.original = getattr(reporter, f'original_{stream_type}')
        
    def write(self, text):
        if text and text != '\n':
            if self.stream_type == 'stderr':
                entry = {
                    'timestamp': datetime.datetime.now().isoformat(),
                    'type': 'error_trace',
                    'content': text
                }
            else:
                entry = {
                    'timestamp': datetime.datetime.now().isoformat(),
                    'type': 'print',
                    'content': text.rstrip()
                }
            self.reporter.entries.append(entry)
        
        # Also write to original stream
        return self.original.write(text)
    
    def flush(self):
        return self.original.flush()


# Global reporter instance
_reporter = None

def init(title: str = "Execution Report", theme: str = "light") -> HTMLReporter:
    """Initialize the global reporter"""
    global _reporter
    _reporter = HTMLReporter(title, theme)
    _reporter.start()
    return _reporter

def get_reporter() -> HTMLReporter:
    """Get the current reporter instance"""
    global _reporter
    if _reporter is None:
        _reporter = init()
    return _reporter

# Convenience functions that use the global reporter
def log(message: str, level: str = "INFO", metadata: Dict = None):
    get_reporter().log(message, level, metadata)

def debug(message: str, metadata: Dict = None):
    get_reporter().debug(message, metadata)

def info(message: str, metadata: Dict = None):
    get_reporter().info(message, metadata)

def warning(message: str, metadata: Dict = None):
    get_reporter().warning(message, metadata)

def error(message: str, metadata: Dict = None):
    get_reporter().error(message, metadata)

def table(data, title: str = "Table"):
    get_reporter().table(data, title)

def plot(fig=None, title: str = "Plot"):
    get_reporter().plot(fig, title)

def section(title: str):
    get_reporter().section(title)

def code(code: str, language: str = "python", title: str = "Code"):
    get_reporter().code(code, language, title)

def save(filename: str = "report.html"):
    get_reporter().save(filename)

def stop():
    get_reporter().stop()

# Context manager for automatic start/stop
@contextmanager
def report(title: str = "Execution Report", filename: str = "report.html", theme: str = "light"):
    """Context manager for automatic report generation"""
    reporter = init(title, theme)
    try:
        yield reporter
    finally:
        reporter.stop()
        reporter.save(filename)


# Auto-capture matplotlib plots
_original_plt_show = plt.show

def _patched_plt_show(*args, **kwargs):
    """Patched plt.show() to auto-capture plots"""
    if _reporter and _reporter.capturing:
        _reporter.plot(title="Matplotlib Plot")
    _original_plt_show(*args, **kwargs)

plt.show = _patched_plt_show
