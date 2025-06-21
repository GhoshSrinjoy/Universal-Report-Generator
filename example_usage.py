# example_usage.py
"""
Example usage of the HTML report generator
Shows how to use it in different scenarios
"""

import html_report_generator as report
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# Example 1: Using context manager (recommended)
def example_with_context_manager():
    with report.report(title="My Analysis Report", filename="analysis.html"):
        # All prints, logs, and plots will be captured automatically
        print("Starting analysis...")
        
        report.section("Data Processing")
        
        # Regular logs
        report.info("Loading data")
        report.debug("Debug information here")
        
        # Create some sample data
        data = {
            'Name': ['Alice', 'Bob', 'Charlie', 'David'],
            'Score': [85, 92, 78, 95],
            'Grade': ['B', 'A', 'C', 'A']
        }
        df = pd.DataFrame(data)
        
        # Add a table
        report.table(df, title="Student Scores")
        
        # Create a plot
        report.section("Visualizations")
        plt.figure(figsize=(8, 6))
        plt.bar(df['Name'], df['Score'])
        plt.title('Student Scores')
        plt.xlabel('Student')
        plt.ylabel('Score')
        report.plot(title="Score Distribution")
        
        # Some calculations
        print(f"Average score: {df['Score'].mean():.2f}")
        print(f"Highest score: {df['Score'].max()}")
        
        # Simulate an error (will be captured)
        try:
            x = 1 / 0
        except Exception as e:
            report.error(f"An error occurred: {str(e)}")
        
        report.section("Summary")
        report.info("Analysis completed successfully")


# Example 2: Manual control
def example_manual_control():
    # Initialize reporter
    report.init(title="Manual Control Example")
    
    # Your code here
    print("This will be captured")
    
    report.log("Custom log message", level="INFO")
    
    # Create multiple plots
    for i in range(3):
        plt.figure()
        x = np.linspace(0, 10, 100)
        y = np.sin(x + i)
        plt.plot(x, y)
        plt.title(f"Wave {i+1}")
        report.plot(title=f"Sine Wave {i+1}")
    
    # Add code snippet
    report.code("""
def fibonacci(n):
    if n <= 1:
        return n
    return fibonacci(n-1) + fibonacci(n-2)
    """, title="Fibonacci Implementation")
    
    # Stop capturing and save
    report.stop()
    report.save("manual_report.html")


# Example 3: Integration with existing code
def data_analysis_pipeline():
    """Example of integrating with existing analysis code"""
    
    # Just add this line at the start
    report.init(title="Data Analysis Pipeline", theme="dark")
    
    # Rest of your existing code works as-is
    print("Loading dataset...")
    
    # Simulate data processing
    report.section("Data Loading")
    data = np.random.randn(1000, 4)
    df = pd.DataFrame(data, columns=['A', 'B', 'C', 'D'])
    
    report.info(f"Loaded {len(df)} records")
    print(df.describe())
    
    # Statistical analysis
    report.section("Statistical Analysis")
    correlations = df.corr()
    report.table(correlations, title="Correlation Matrix")
    
    # Visualization
    plt.figure(figsize=(10, 8))
    plt.subplot(2, 2, 1)
    plt.hist(df['A'], bins=30)
    plt.title('Distribution of A')
    
    plt.subplot(2, 2, 2)
    plt.scatter(df['A'], df['B'], alpha=0.5)
    plt.title('A vs B')
    
    plt.subplot(2, 2, 3)
    plt.boxplot([df['A'], df['B'], df['C'], df['D']])
    plt.title('Box Plot')
    
    plt.subplot(2, 2, 4)
    df.cumsum().plot()
    plt.title('Cumulative Sum')
    
    plt.tight_layout()
    report.plot(title="Data Exploration")
    
    # Save report
    report.save("pipeline_report.html")
    report.stop()


# Example 4: Class integration
class MLExperiment:
    def __init__(self, name):
        self.name = name
        self.reporter = report.init(title=f"ML Experiment: {name}")
        
    def train(self, X, y):
        report.section("Training")
        report.info(f"Training on {len(X)} samples")
        
        # Simulate training
        for epoch in range(5):
            loss = np.random.random()
            accuracy = np.random.random()
            print(f"Epoch {epoch+1}: Loss={loss:.4f}, Accuracy={accuracy:.4f}")
            
        report.success("Training completed")
        
    def evaluate(self, X_test, y_test):
        report.section("Evaluation")
        
        # Simulate evaluation
        results = {
            'Metric': ['Accuracy', 'Precision', 'Recall', 'F1-Score'],
            'Value': [0.92, 0.89, 0.94, 0.91]
        }
        report.table(results, title="Model Performance")
        
    def save_report(self):
        self.reporter.save(f"{self.name}_report.html")
        self.reporter.stop()


if __name__ == "__main__":
    # Run examples
    print("Running Example 1: Context Manager")
    example_with_context_manager()
    
    print("\nRunning Example 2: Manual Control")
    example_manual_control()
    
    print("\nRunning Example 3: Pipeline Integration")
    data_analysis_pipeline()
