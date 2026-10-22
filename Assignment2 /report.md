# Assignment 2 - Handwritten Digits Classification

## 1. Experimental setup

The supplied MNIST IDX files were loaded with `mnist_loader.py`: 60,000 training images and 10,000 test images, each an 28 x 28 greyscale image with labels 0--9. The experiment was run on the complete test split using `python main.py --data-dir ..\\assignment2-data\\mnist`.

All model probabilities, conditional probability tables (CPTs), smoothing and predictions are implemented in this repository with NumPy. No implementation from `sklearn.naive_bayes`, `pgmpy`, `bnlearn`, or another Bayesian-network/Naive-Bayes library was used. The smoothing coefficient is `alpha=1.0` throughout.

## 2. Naive Bayes

`NaiveBayesClassifier` first turns every pixel into a Bernoulli feature: a value greater than 128 is ink (1), otherwise background (0). For class `c` and pixel `j`, it estimates

`P(x_j=1 | y=c) = (count(x_j=1,y=c)+alpha)/(count(y=c)+2 alpha)`.

Class priors are Laplace-smoothed in the same way. The model assumes all 784 pixels are conditionally independent once the digit class is known. To avoid underflow, prediction evaluates the log score

`log P(y=c) + sum_j [x_j log P(x_j=1|c) + (1-x_j) log P(x_j=0|c)]`

and selects the class with the largest score. Laplace smoothing prevents a zero likelihood for an unseen pixel/class event.

## 3. Small Bayesian network

`BayesNetClassifier` extracts twelve three-state (low/medium/high) discrete features: total ink density; top, bottom, left, right and centre densities; horizontal and vertical mirror symmetry; and the four quadrant densities (top-left, top-right, bottom-left, bottom-right). Ink means a pixel whose normalised intensity is above 0.25. Density thresholds are fixed, interpretable thresholds chosen before fitting; symmetry states use the mean absolute difference from the reflected image, where a smaller difference means greater symmetry.

![Manually designed Bayesian-network DAG](figures/bayes_net_structure.png)

`Y` is the root digit node and is a parent of every feature. `F0` (total ink) is also a parent of all other density features, because a globally thick or thin stroke changes their expected regional density. `F3` (left ink) is a parent of horizontal symmetry (`F6`), and `F1` (top ink) is a parent of vertical symmetry (`F7`). These are the feature-to-feature edges required by the specification; every feature has at most two parents in total: `Y` plus at most one feature parent.

For each node, the code counts the observed `(Y, parent-feature states, child state)` configurations and applies additive smoothing to every child state of each CPT row. Since all feature values are observed at test time, it computes the log joint probability directly:

`log P(Y) + sum_i log P(F_i | parents(F_i))`.

This differs from Naive Bayes by retaining a small number of explicit feature dependencies, rather than making every feature independent given the class.

## 4. Results

| Model | Accuracy | Macro precision | Macro recall | Macro F1 |
|---|---:|---:|---:|---:|
| Bernoulli Naive Bayes | 0.8433 | 0.8441 | 0.8409 | 0.8416 |
| Small Bayesian network | 0.4008 | 0.3967 | 0.3911 | 0.3780 |

![Naive Bayes confusion matrix](figures/naive_bayes_confusion_matrix.png)

![Small Bayesian network confusion matrix](figures/bayes_net_confusion_matrix.png)

The Naive Bayes classifier most often confuses 4 with 9 (138 samples), 5 with 3 (103), and 8 with 3 (67). These pairs can share substantial stroke pixels, so the independent-pixel model sometimes favours the competing class. The Bayesian network has a much lower score because twelve coarse global features discard detailed local stroke geometry. For example, it frequently maps 4 to 9 (369), 7 to 9 (359), and 8 to 0 (260): their regional ink densities and symmetry summaries overlap.

The following figures show six actual incorrect predictions for each model, including more than the required three examples.

![Naive Bayes error examples](figures/naive_bayes_mistakes.png)

![Bayesian-network error examples](figures/bayes_net_mistakes.png)

## 5. Discussion

Naive Bayes benefits from retaining every pixel and is therefore much more accurate, but its independence assumption is visibly unrealistic for neighbouring image pixels. The small network makes selected dependencies explicit and has interpretable CPTs, but feature engineering becomes the bottleneck: a small set of coarse statistics cannot encode loops, endpoints, or exact stroke placement. A future version could replace some density features with explicitly discretised shape features (connected-component count, hole count, or local stroke transitions) while keeping the network within the 6--12 feature limit and manually selecting its DAG.
