"""Required four ablations/controls for Assignment 4."""
import json
import numpy as np
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import PolynomialFeatures
from sklearn.metrics import r2_score, roc_auc_score, accuracy_score, f1_score
from experiment_utils import ROOT, load_data, cls_cv, reg_cv, pipe, SEED

def run():
    _,X,y,_=load_data(); _,X_safe,_,_=load_data(drop_invasive=True)
    # 1: clinical availability of features
    invasive={"svm_full":cls_cv(SVC(kernel="linear",C=1),X),"svm_safe":cls_cv(SVC(kernel="linear",C=1),X_safe),
              "tree_full":reg_cv(DecisionTreeRegressor(max_depth=3,random_state=SEED),X,details=True),"tree_safe":reg_cv(DecisionTreeRegressor(max_depth=3,random_state=SEED),X_safe,details=True),
              "ridge_full":reg_cv(Ridge(alpha=10),X,scale=True),"ridge_safe":reg_cv(Ridge(alpha=10),X_safe,scale=True)}
    # 2: scaling (best C separately selected from fixed grid)
    scale=[]
    for scaled in [True,False]:
        for c in [0.1,1,10,100]:
            z=cls_cv(SVC(kernel="linear",C=c),X,scale=scaled); scale.append({"scaled":scaled,"C":c,"auc":z["auc"],"f1":z["f1"]})
    # 3: repeated 80/20 holds (tree exactly depth 3)
    single=[]
    for seed in range(10):
        tr,te=train_test_split(np.arange(len(y)),test_size=.2,random_state=seed,stratify=(y>0))
        p=pipe(DecisionTreeRegressor(max_depth=3,random_state=SEED),False).fit(X.iloc[tr],y[tr]); single.append(float(r2_score(y[te],p.predict(X.iloc[te]))))
    # 4: polynomial ridge, fitting transformations inside every fold
    pred=np.zeros(len(y))
    for tr,te in __import__('experiment_utils').fixed_cv():
        p=pipe(Ridge(alpha=100),True); poly=PolynomialFeatures(2,include_bias=False)
        xtr=poly.fit_transform(X.iloc[tr].fillna(X.iloc[tr].median())); xte=poly.transform(X.iloc[te].fillna(X.iloc[tr].median()))
        pred[te]=p.fit(xtr,y[tr]).predict(xte)
    poly={"alpha":100,"r2":float(r2_score(y,pred)),"mae":float(np.abs(y-pred).mean()),"rmse":float(np.mean((y-pred)**2)**.5),"features":104}
    # Discussion 4.6(3): an ordinal regression target can rank positives, but needs an explicit threshold.
    rp=reg_cv(Ridge(alpha=10),X,scale=True)["pred"]; sp=cls_cv(SVC(kernel="linear",C=1),X)["score"]; binary=(y>0).astype(int)
    regression_as_classifier={"ridge_score_auc":float(roc_auc_score(binary,rp)),"svm_score_auc":float(roc_auc_score(binary,sp)),"thresholds":[]}
    for t in [.3,.5,.7,1.0]:
        q=(rp>=t).astype(int); regression_as_classifier["thresholds"].append({"threshold":t,"accuracy":float(accuracy_score(binary,q)),"f1":float(f1_score(binary,q))})
    out={"feature_ablation":invasive,"scaling":scale,"single_split_tree_r2":single,"single_split_summary":{"min":min(single),"max":max(single),"std":float(np.std(single))},"polynomial_ridge":poly,"regression_as_classifier":regression_as_classifier}
    # Remove arrays not useful for the concise machine-readable artifact.
    for v in invasive.values(): v.pop("pred",None); v.pop("score",None); v.pop("cm",None)
    (ROOT/"ablation_results.json").write_text(json.dumps(out,indent=2),encoding="utf-8"); print(json.dumps(out,indent=2)); return out
if __name__=="__main__": run()
