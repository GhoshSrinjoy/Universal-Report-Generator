*“I told my script to write a report about itself , it hasn’t stopped since.”*  

# 📊 Universal HTML Report Generator  

A Python package that automatically turns your logs, prints, debug messages, tables, and plots into a clean, shareable HTML report.  

No setup hassle. No notebook overhead. Just `import html_report` , and everything you print, log, or plot is captured automatically.  

🔗 **Repo:** https://github.com/GhoshSrinjoy/Universal-Report-Generator  

---

## Executive Summary  

**The Universal HTML Report Generator** makes any Python script self-documenting.  
It quietly captures console output, logs, errors, tables, and even Matplotlib plots , then stitches them into a polished HTML report.  

Perfect for:  
- Data analysis pipelines  
- ML experiment tracking  
- Debug logging  
- ETL process reporting  
- Teaching, demos, or research notes  

**In short:** write code as usual , it does the reporting for you. ⚡  

---

## Business Problem  

Python projects often scatter results across terminals, notebooks, and log files.  
That means context gets lost, especially when debugging or sharing work.  

**This package fixes that** by creating a single, reproducible report that automatically collects everything your program produces , no rewrites, no configuration.  

It’s like having a built-in data diary that keeps perfect notes while you code.  

---

## Methodology  

**How it works**  
- Wraps stdout, stderr, and the logging module  
- Captures Matplotlib plots on `plt.show()`  
- Formats data frames and dictionaries into tables  
- Writes all content (text, logs, plots, code, errors) to an HTML report  


## Installation

### Option 1: As a package
Create a `setup.py`:

```python
from setuptools import setup

setup(
    name="html-report",
    version="1.0.0",
    py_modules=["html_report"],
    install_requires=[
        "matplotlib",
        "pandas",
        "numpy"
    ]
)
```

Then install:
```bash
pip install -e .
```

### Option 2: Direct use
Just copy `html_report.py` to your project and install dependencies:
```bash
pip install matplotlib pandas numpy
```

## Quick Start

### 1. Basic Usage with Context Manager (Recommended)

```python
import html_report as report

with report.report(title="My Report", filename="output.html"):
    print("This will be captured!")
    
    # All your existing code works as-is
    for i in range(5):
        print(f"Processing item {i}")
    
    # Add structured logs
    report.info("Starting analysis")
    report.warning("Low memory")
    report.error("Failed to load file")
    
    # The report is automatically saved when the context exits
```

### 2. Manual Control

```python
import html_report as report

# Start capturing
report.init(title="My Analysis")

# Your existing code - all prints are captured
print("Hello World")

# Add logs
report.debug("Debug info")
report.info("Processing started")

# Add sections
report.section("Results")

# Save and stop
report.save("my_report.html")
report.stop()
```

### 3. Integration with Existing Code

No need to change your existing code! Just add one line:

```python
import html_report as report
report.init()  # Start capturing

# All your existing prints, logs, etc. are now captured
import logging
logging.info("This is captured too!")

print("Regular prints work")

# Even matplotlib plots are auto-captured
import matplotlib.pyplot as plt
plt.plot([1, 2, 3], [1, 4, 9])
plt.show()  # Automatically added to report

# Save when done
report.save()
```

## Features

### 1. Automatic Capture
- All `print()` statements
- All `stderr` output (errors, tracebacks)
- Matplotlib plots (when using `plt.show()`)
- Standard logging module output

### 2. Structured Logging
```python
report.debug("Debug message")
report.info("Information")
report.warning("Warning message")
report.error("Error message")
```

### 3. Tables
```python
# From pandas DataFrame
import pandas as pd
df = pd.DataFrame({'A': [1, 2, 3], 'B': [4, 5, 6]})
report.table(df, title="My Data")

# From dictionary
data = {'Name': ['Alice', 'Bob'], 'Score': [95, 87]}
report.table(data, title="Scores")

# From list of lists
data = [['Name', 'Age'], ['Alice', 25], ['Bob', 30]]
report.table(data, title="People")
```

### 4. Plots
```python
# Automatic capture
plt.plot([1, 2, 3], [1, 4, 9])
plt.show()  # Automatically added to report

# Manual capture
fig, ax = plt.subplots()
ax.plot([1, 2, 3], [1, 4, 9])
report.plot(fig, title="My Plot")
```

### 5. Sections
```python
report.section("Data Analysis")
# Your analysis code here

report.section("Results")
# Results here
```

### 6. Code Blocks
```python
report.code("""
def hello():
    return "World"
""", language="python", title="Example Function")
```

## Advanced Usage

### Custom Themes
```python
# Light theme (default)
report.init(theme="light")

# Dark theme
report.init(theme="dark")
```

### Multiple Reports
```python
# First analysis
with report.report(title="Analysis 1", filename="report1.html"):
    print("First analysis")

# Second analysis  
with report.report(title="Analysis 2", filename="report2.html"):
    print("Second analysis")
```

### Class Integration
```python
class MyAnalysis:
    def __init__(self):
        self.reporter = report.init(title="Class Analysis")
        
    def run(self):
        print("Running analysis...")
        # Your code here
        
    def finish(self):
        self.reporter.save("class_report.html")
```

## Use Cases

1. **Data Science/ML Experiments**: Capture all prints, plots, and metrics
2. **Debugging**: Automatic error capture with timestamps
3. **ETL Pipelines**: Log all transformations and data samples
4. **Testing**: Generate test execution reports
5. **Teaching**: Create interactive notebooks from Python scripts

## Examples

### Data Analysis Report
```python
import html_report as report
import pandas as pd
import matplotlib.pyplot as plt

with report.report(title="Sales Analysis", theme="light"):
    report.section("Data Loading")
    print("Loading sales data...")
    
    # Simulate data
    df = pd.DataFrame({
        'Month': ['Jan', 'Feb', 'Mar', 'Apr'],
        'Sales': [100, 150, 200, 175]
    })
    
    report.table(df, title="Monthly Sales")
    
    report.section("Visualization")
    plt.figure(figsize=(8, 6))
    plt.bar(df['Month'], df['Sales'])
    plt.title('Monthly Sales Trend')
    report.plot()
    
    print(f"Total sales: ${df['Sales'].sum()}")
    report.info("Analysis complete!")
```

### Machine Learning Experiment
```python
with report.report(title="Model Training"):
    report.section("Training")
    
    for epoch in range(10):
        loss = 1.0 / (epoch + 1)
        print(f"Epoch {epoch}: Loss = {loss:.4f}")
        
    report.section("Evaluation")
    results = {
        'Metric': ['Accuracy', 'Precision', 'Recall'],
        'Value': [0.95, 0.94, 0.96]
    }
    report.table(results, title="Model Performance")
```

## Tips

1. **Minimal Changes**: Just import and init - all existing prints work
2. **Auto-save**: Use context manager for automatic saving
3. **Plots**: All matplotlib plots are captured automatically
4. **Performance**: Minimal overhead, suitable for production
5. **Debugging**: Errors and tracebacks are highlighted in red

## Output

The generated HTML reports include:
- Timestamp for each entry
- Syntax highlighting for code
- Responsive design
- Sortable tables
- Full-resolution plots
- Print/export friendly

Perfect for sharing results, debugging, or creating documentation!
