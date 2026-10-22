"""A small, manually structured Bayesian network for MNIST classification."""

from __future__ import annotations

import numpy as np


def _as_images(X):
    X = np.asarray(X)
    if X.ndim != 2 or X.shape[1] != 784:
        raise ValueError("X must have shape (n_samples, 784)")
    return X.reshape(-1, 28, 28).astype(np.float64) / 255.0


def _three_levels(values, low, high):
    """Map a continuous measurement to low / medium / high (0 / 1 / 2)."""
    return np.digitize(values, [low, high]).astype(np.int64)


def extract_features(X):
    """Extract twelve discrete, interpretable features from flattened MNIST images.

    Columns are: overall ink, top ink, bottom ink, left ink, right ink, centre
    ink, horizontal symmetry, vertical symmetry, and the four quadrant ink
    densities (top-left, top-right, bottom-left, bottom-right). Density
    features have values low/medium/high. Symmetry features are also ordered as
    low/medium/high similarity, so every feature has three states.
    """
    images = _as_images(X)
    ink = (images > 0.25).astype(np.float64)
    total = ink.mean(axis=(1, 2))
    top = ink[:, :14, :].mean(axis=(1, 2))
    bottom = ink[:, 14:, :].mean(axis=(1, 2))
    left = ink[:, :, :14].mean(axis=(1, 2))
    right = ink[:, :, 14:].mean(axis=(1, 2))
    centre = ink[:, 7:21, 7:21].mean(axis=(1, 2))
    top_left = ink[:, :14, :14].mean(axis=(1, 2))
    top_right = ink[:, :14, 14:].mean(axis=(1, 2))
    bottom_left = ink[:, 14:, :14].mean(axis=(1, 2))
    bottom_right = ink[:, 14:, 14:].mean(axis=(1, 2))

    # A small mean absolute difference means stronger mirror symmetry.
    h_difference = np.abs(ink - ink[:, :, ::-1]).mean(axis=(1, 2))
    v_difference = np.abs(ink - ink[:, ::-1, :]).mean(axis=(1, 2))
    h_symmetry = 2 - _three_levels(h_difference, 0.10, 0.23)
    v_symmetry = 2 - _three_levels(v_difference, 0.10, 0.23)

    return np.column_stack((
        _three_levels(total, 0.09, 0.19),
        _three_levels(top, 0.06, 0.18),
        _three_levels(bottom, 0.06, 0.18),
        _three_levels(left, 0.06, 0.18),
        _three_levels(right, 0.06, 0.18),
        _three_levels(centre, 0.10, 0.30),
        h_symmetry,
        v_symmetry,
        _three_levels(top_left, 0.05, 0.19),
        _three_levels(top_right, 0.05, 0.19),
        _three_levels(bottom_left, 0.05, 0.19),
        _three_levels(bottom_right, 0.05, 0.19),
    ))


class BayesNetClassifier:
    """Manually designed discrete Bayesian network with learned CPTs.

    Network edges are Y->all features; F0->F1..F5, F8..F11; F3->F6; F1->F7.
    Thus the density variables depend on overall ink, horizontal symmetry
    depends on left-ink level, and vertical symmetry depends on top ink level.
    Each feature has at most two parents, including Y.
    """

    def __init__(self, alpha: float = 1.0):
        if alpha <= 0:
            raise ValueError("alpha must be positive")
        self.alpha = float(alpha)
        self.n_states_ = 3
        # Each tuple lists feature-column parents; Y is always also a parent.
        self.feature_parents_ = ((), (0,), (0,), (0,), (0,), (0,), (3,), (1,),
                                 (0,), (0,), (0,), (0,))

    def fit(self, X, y):
        features = extract_features(X)
        y = np.asarray(y, dtype=np.int64)
        if y.ndim != 1 or len(y) != len(features):
            raise ValueError("y must be a one-dimensional array matching X")
        if np.any((y < 0) | (y > 9)):
            raise ValueError("labels must be integers from 0 to 9")

        class_counts = np.bincount(y, minlength=10).astype(np.float64)
        self.log_prior_ = np.log((class_counts + self.alpha) /
                                  (len(y) + 10 * self.alpha))
        self.log_cpts_ = []
        for feature_index, parents in enumerate(self.feature_parents_):
            parent_shape = (self.n_states_,) * len(parents)
            counts = np.zeros((10,) + parent_shape + (self.n_states_,), dtype=np.float64)
            for row, label in enumerate(y):
                index = (label,) + tuple(features[row, parent] for parent in parents) + (features[row, feature_index],)
                counts[index] += 1.0
            # Normalise only over the child state.  Laplace smoothing makes
            # every CPT row valid even for an unseen parent configuration.
            denominator = counts.sum(axis=-1, keepdims=True) + self.alpha * self.n_states_
            self.log_cpts_.append(np.log((counts + self.alpha) / denominator))
        return self

    def _log_scores(self, X):
        if not hasattr(self, "log_cpts_"):
            raise RuntimeError("fit must be called before prediction")
        features = extract_features(X)
        scores = np.tile(self.log_prior_, (len(features), 1))
        for feature_index, parents in enumerate(self.feature_parents_):
            cpt = self.log_cpts_[feature_index]
            for label in range(10):
                index = (label,) + tuple(features[:, parent] for parent in parents) + (features[:, feature_index],)
                scores[:, label] += cpt[index]
        return scores

    def predict(self, X):
        return np.argmax(self._log_scores(X), axis=1).astype(np.int64)

    def predict_proba(self, X):
        scores = self._log_scores(X)
        scores -= scores.max(axis=1, keepdims=True)
        probabilities = np.exp(scores)
        return probabilities / probabilities.sum(axis=1, keepdims=True)
