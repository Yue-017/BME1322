"""Shared, reproducible utilities for Assignment 4 (seed=42)."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score,
                             roc_auc_score, r2_score, mean_absolute_error,
                             mean_squared_error, confusion_matrix)

ROOT = Path(__file__).resolve().parent
DATA = next((p for p in (ROOT.parent / "assignment4-data", ROOT.parent / "assignment4-data" / "assignment4-data")
             if (p / "heart_cleveland.csv").exists()), None)
if DATA is None:
    raise FileNotFoundError("Expected heart_cleveland.csv in ../assignment4-data/ (or its extracted child directory).")
FIG = ROOT / "figures"
SEED = 42

def load_data(drop_invasive=False):
    df = pd.read_csv(DATA / "heart_cleveland.csv")
    features = [c for c in df.columns if c != "num" and (not drop_invasive or c not in ["ca", "thal"])]
    return df, df[features], df.num.to_numpy(float), features

def fixed_cv():
    folds = json.loads((DATA / "splits.json").read_text(encoding="utf-8"))["cleveland"]["folds"]
    all_idx = np.arange(303)
    return [(np.setdiff1d(all_idx, test), np.asarray(test)) for test in folds]

def pipe(model, scale=True):
    steps = [("impute", SimpleImputer(strategy="median"))]
    if scale: steps.append(("scale", StandardScaler()))
    return Pipeline(steps + [("model", model)])

def cls_cv(model, X, scale=True):
    y = load_data()[2] > 0; pred = np.zeros(len(y), int); score = np.zeros(len(y))
    train_auc = []; fold_metrics=[]
    for tr, te in fixed_cv():
        p = pipe(model, scale).fit(X.iloc[tr], y[tr]); pred[te] = p.predict(X.iloc[te])
        score[te] = p.decision_function(X.iloc[te])
        train_auc.append(roc_auc_score(y[tr], p.decision_function(X.iloc[tr])))
        fold_metrics.append({"accuracy":accuracy_score(y[te],pred[te]), "precision":precision_score(y[te],pred[te],zero_division=0),
                             "recall":recall_score(y[te],pred[te],zero_division=0), "f1":f1_score(y[te],pred[te],zero_division=0),
                             "auc":roc_auc_score(y[te],score[te])})
    mean={k:float(np.mean([m[k] for m in fold_metrics])) for k in fold_metrics[0]}
    return {**mean,
            "train_auc":float(np.mean(train_auc)), "cm":confusion_matrix(y,pred).tolist(),
            "pred":pred, "score":score}

def reg_cv(model, X, scale=False, details=False):
    y = load_data()[2]; pred = np.zeros(len(y)); leaves=[]; depths=[]; fold_metrics=[]
    for tr, te in fixed_cv():
        p=pipe(model, scale).fit(X.iloc[tr],y[tr]); pred[te]=p.predict(X.iloc[te])
        fold_metrics.append({"r2":r2_score(y[te],pred[te]),"mae":mean_absolute_error(y[te],pred[te]),"mse":mean_squared_error(y[te],pred[te])})
        m=p.named_steps["model"]
        if hasattr(m,"get_n_leaves"): leaves.append(m.get_n_leaves()); depths.append(m.get_depth())
    out={"r2":float(np.mean([m["r2"] for m in fold_metrics])),"mae":float(np.mean([m["mae"] for m in fold_metrics])),"rmse":float(np.mean([m["mse"] for m in fold_metrics])**.5),"pred":pred}
    if details: out.update(leaves=float(np.mean(leaves)), depth=float(np.mean(depths)))
    return out

def fmt(v): return f"{v:.3f}"
