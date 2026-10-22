"""A from-scratch Bernoulli Naive Bayes classifier for 28 x 28 MNIST images."""

from __future__ import annotations

import numpy as np


class NaiveBayesClassifier:
    """Bernoulli Naive Bayes with Laplace smoothing and log-space inference.

    Pixels brighter than ``threshold`` are treated as ink.  The implementation
    deliberately uses only NumPy array operations; it does not wrap a machine
    learning library model.
    """

    def __init__(self, alpha: float = 1.0):
        if alpha <= 0:
            raise ValueError("alpha must be positive")
        self.alpha = float(alpha)
        self.threshold = 128

    def _binarize(self, X):
        X = np.asarray(X)
        if X.ndim != 2 or X.shape[1] != 784:
            raise ValueError("X must have shape (n_samples, 784)")
        return (X > self.threshold).astype(np.float64)

    def fit(self, X, y):
        X_bin = self._binarize(X)
        y = np.asarray(y, dtype=np.int64)
        if y.ndim != 1 or y.shape[0] != X_bin.shape[0]:
            raise ValueError("y must be a one-dimensional array matching X")
        if np.any((y < 0) | (y > 9)):
            raise ValueError("labels must be integers from 0 to 9")

        self.classes_ = np.arange(10)
        class_counts = np.bincount(y, minlength=10).astype(np.float64)
        self.log_prior_ = np.log((class_counts + self.alpha) /
                                  (len(y) + 10 * self.alpha))

        # P(pixel=1 | class).  There are two Bernoulli outcomes per pixel.
        ink_counts = np.zeros((10, X_bin.shape[1]), dtype=np.float64)
        for label in self.classes_:
            ink_counts[label] = X_bin[y == label].sum(axis=0)
        self.feature_prob_ = ((ink_counts + self.alpha) /
                              (class_counts[:, None] + 2 * self.alpha))
        self.log_feature_prob_ = np.log(self.feature_prob_)
        self.log_not_feature_prob_ = np.log1p(-self.feature_prob_)
        return self

    def _log_scores(self, X):
        if not hasattr(self, "log_prior_"):
            raise RuntimeError("fit must be called before prediction")
        X_bin = self._binarize(X)
        return (X_bin @ self.log_feature_prob_.T +
                (1.0 - X_bin) @ self.log_not_feature_prob_.T +
                self.log_prior_)

    def predict(self, X):
        return np.argmax(self._log_scores(X), axis=1).astype(np.int64)

    def predict_proba(self, X):
        scores = self._log_scores(X)
        scores -= scores.max(axis=1, keepdims=True)
        probabilities = np.exp(scores)
        return probabilities / probabilities.sum(axis=1, keepdims=True)
