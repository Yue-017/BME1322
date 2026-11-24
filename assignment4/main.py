"""One-command reproduction. Python 3.10; numpy 2.3.5, pandas 2.3.3, scikit-learn 1.7.2, matplotlib 3.10.6."""
from classify import run as classification
from regress import run as regression
from ablations import run as ablations
from verify_baseline import run as verify
from generate_analysis import run as analysis
if __name__=="__main__":
    classification(); regression(); ablations(); verify(); analysis()
    print("\nDone. Results, baseline verification, figures, and final analysis.md regenerated.")
