# Assignment 2: Handwritten Digit Classification

This directory contains two from-scratch probabilistic classifiers for MNIST:

- `naive_bayes.py`: Bernoulli Naive Bayes over 784 thresholded pixels.
- `bayes_net.py`: a manual eight-feature discrete Bayesian network.

No `sklearn`, `pgmpy`, `bnlearn`, or pre-built Naive Bayes/Bayesian-network implementation is used.

Run the full experiment from this directory:

```powershell
python main.py --data-dir ..\assignment2-data\mnist
```

`main.py` writes `results.json` and figures to `figures/`.  The MNIST data are deliberately not included in this directory and should not be committed to the course repository.
