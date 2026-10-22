"""Train and evaluate the two Assignment 2 classifiers without ML libraries."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from bayes_net import BayesNetClassifier
from naive_bayes import NaiveBayesClassifier


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "assignment2-data" / "mnist"))
from mnist_loader import load_mnist  # noqa: E402


def classification_metrics(y_true, y_pred):
    confusion = np.zeros((10, 10), dtype=int)
    np.add.at(confusion, (y_true, y_pred), 1)
    true_count = confusion.sum(axis=1)
    predicted_count = confusion.sum(axis=0)
    precision = np.divide(np.diag(confusion), predicted_count,
                          out=np.zeros(10, dtype=float), where=predicted_count != 0)
    recall = np.divide(np.diag(confusion), true_count,
                       out=np.zeros(10, dtype=float), where=true_count != 0)
    f1 = np.divide(2 * precision * recall, precision + recall,
                   out=np.zeros(10, dtype=float), where=(precision + recall) != 0)
    return {
        "accuracy": float(np.trace(confusion) / confusion.sum()),
        "macro_precision": float(precision.mean()),
        "macro_recall": float(recall.mean()),
        "macro_f1": float(f1.mean()),
        "confusion_matrix": confusion.tolist(),
    }


def save_confusion_matrix(matrix, title, output_path):
    fig, ax = plt.subplots(figsize=(7, 6))
    image = ax.imshow(matrix, cmap="Blues")
    fig.colorbar(image, ax=ax, shrink=0.8)
    ax.set(title=title, xlabel="Predicted digit", ylabel="True digit",
           xticks=range(10), yticks=range(10))
    for row in range(10):
        for col in range(10):
            ax.text(col, row, str(matrix[row][col]), ha="center", va="center",
                    color="white" if matrix[row][col] > max(map(max, matrix)) * .55 else "black", fontsize=7)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)


def save_errors(images, y_true, y_pred, title, output_path):
    mistakes = np.flatnonzero(y_true != y_pred)[:6]
    fig, axes = plt.subplots(2, 3, figsize=(7, 4.6))
    for ax, index in zip(axes.flat, mistakes):
        ax.imshow(images[index], cmap="gray")
        ax.set_title(f"true={y_true[index]}, predicted={y_pred[index]}")
        ax.axis("off")
    for ax in axes.flat[len(mistakes):]:
        ax.axis("off")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)


def save_network_diagram(output_path):
    """Render the manually selected DAG without a Bayesian-network package."""
    nodes = ["Y: digit", "F0: total", "F1: top", "F2: bottom", "F3: left",
             "F4: right", "F5: centre", "F6: H symmetry", "F7: V symmetry",
             "F8: TL", "F9: TR", "F10: BL", "F11: BR"]
    positions = [(0, 3.0), (0, 1.8), (-4.0, .65), (-2.0, .65), (0, .65),
                 (2.0, .65), (4.0, .65), (0, -.55), (-4.0, -.55),
                 (-2.0, -.55), (2.0, -.55), (4.0, -.55), (0, -1.55)]
    edges = [(0, i) for i in range(1, 13)] + [(1, i) for i in (2, 3, 4, 5, 6, 9, 10, 11, 12)] + [(4, 7), (2, 8)]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    for source, target in edges:
        ax.annotate("", xy=positions[target], xytext=positions[source],
                    arrowprops={"arrowstyle": "->", "color": "#718096", "lw": .9,
                               "shrinkA": 18, "shrinkB": 18})
    for index, (label, position) in enumerate(zip(nodes, positions)):
        color = "#f6ad55" if index == 0 else "#90cdf4"
        ax.text(*position, label, ha="center", va="center", fontsize=9,
                bbox={"boxstyle": "round,pad=.45", "fc": color, "ec": "#2d3748"})
    ax.set(xlim=(-5, 5), ylim=(-2.1, 3.55))
    ax.axis("off")
    fig.tight_layout()
    fig.savefig(output_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=ROOT.parent / "assignment2-data" / "mnist")
    parser.add_argument("--max-train", type=int, default=None, help="Optional quick-run training cap")
    args = parser.parse_args()
    X_train, y_train, X_test, y_test = load_mnist(args.data_dir)
    X_train = X_train.reshape(len(X_train), -1)
    X_test_flat = X_test.reshape(len(X_test), -1)
    if args.max_train is not None:
        X_train, y_train = X_train[:args.max_train], y_train[:args.max_train]

    figures = ROOT / "figures"
    figures.mkdir(exist_ok=True)
    save_network_diagram(figures / "bayes_net_structure.png")
    results = {}
    for name, model in (("naive_bayes", NaiveBayesClassifier()),
                        ("bayes_net", BayesNetClassifier())):
        model.fit(X_train, y_train)
        prediction = model.predict(X_test_flat)
        metrics = classification_metrics(y_test, prediction)
        results[name] = metrics
        save_confusion_matrix(metrics["confusion_matrix"], name.replace("_", " ").title(),
                              figures / f"{name}_confusion_matrix.png")
        save_errors(X_test, y_test, prediction, name.replace("_", " ").title() + " mistakes",
                    figures / f"{name}_mistakes.png")
        print(f"{name}: accuracy={metrics['accuracy']:.4f}, macro F1={metrics['macro_f1']:.4f}")
    with open(ROOT / "results.json", "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)


if __name__ == "__main__":
    main()
