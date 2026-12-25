"""A model training run: progress bars, logging, metric tables and a loss curve.

Needs matplotlib:  pip install matplotlib
Run:   python examples/ml_training.py
Open:  reports/ml_training.html

With a desktop matplotlib backend, plt.show() opens a window as usual; close it
to let the script finish. The figure is added to the report either way.
"""
import logging
import math
import random
import sys
import time

import matplotlib.pyplot as plt

import html_report as report

report.init("Model training", filename="reports/ml_training.html")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("trainer")
random.seed(7)

report.section("Configuration")
config = {"model": "logistic regression", "epochs": 8, "learning_rate": 0.05, "batch_size": 32}
report.table(config, title="Hyperparameters")
report.code("""
    def predict(weights, features):
        z = sum(w * x for w, x in zip(weights, features))
        return 1 / (1 + math.exp(-z))  # sigmoid
""", title="Model")

report.section("Training")
log.info("training on %d samples", 4800)
history = []
for epoch in range(1, config["epochs"] + 1):
    for step in range(1, 21):  # a progress bar, drawn the way tqdm draws one
        sys.stderr.write(f"\repoch {epoch} [{'#' * (step // 2):<10}] {step}/20")
        time.sleep(0.01)
    sys.stderr.write("\n")
    loss = 0.7 * math.exp(-0.35 * epoch) + random.uniform(0, 0.02)
    accuracy = 1 - loss / 1.4
    history.append({"epoch": epoch, "loss": round(loss, 4), "accuracy": round(accuracy, 4)})
    print(f"epoch {epoch}: loss={loss:.4f} accuracy={accuracy:.3f}")
    if epoch == 5:
        log.warning("loss is flattening out; consider lowering the learning rate")

report.table(history, title="Metrics per epoch")

plt.figure(figsize=(6, 3.5))
plt.plot([h["epoch"] for h in history], [h["loss"] for h in history], marker="o", label="loss")
plt.plot([h["epoch"] for h in history], [h["accuracy"] for h in history], marker="s", label="accuracy")
plt.title("Training curves")
plt.xlabel("epoch")
plt.legend()
plt.show()  # added to the report automatically

report.section("Evaluation")
time.sleep(0.4)  # stands in for running the model on the test set
report.table({"accuracy": 0.912, "precision": 0.894, "recall": 0.931, "f1": 0.912}, title="Test set")
report.success("Model saved to model.pkl")
