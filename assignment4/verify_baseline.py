"""Create a complete, machine-checkable comparison with the supplied baseline."""
import json, subprocess, sys
from pathlib import Path
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeRegressor
from sklearn.linear_model import Ridge
from experiment_utils import ROOT, DATA, load_data, cls_cv, reg_cv, SEED

def run():
    _,X,_,_=load_data()
    mine={
        "cleveland/cls/SVM (linear)": {k:cls_cv(SVC(kernel="linear",C=1),X)[k] for k in ["accuracy","precision","recall","f1","auc"]},
        "cleveland/cls/SVM (RBF)": {k:cls_cv(SVC(C=1),X)[k] for k in ["accuracy","precision","recall","f1","auc"]},
        "cleveland/reg/Ridge (alpha=1)": {k:reg_cv(Ridge(alpha=1),X,scale=True)[k] for k in ["r2","mae","rmse"]},
        "cleveland/reg/Regression Tree (d=3)": {k:reg_cv(DecisionTreeRegressor(max_depth=3,random_state=SEED),X)[k] for k in ["r2","mae","rmse"]},
    }
    (ROOT/"mine.json").write_text(json.dumps(mine,indent=2),encoding="utf-8")
    cmd=[sys.executable,"baselines.py","--json"]
    got=subprocess.run(cmd,cwd=DATA,text=True,capture_output=True,check=True).stdout
    # baselines.py prints a Python distribution dict before its final JSON block.
    reference=json.loads(got[got.rfind("\n{")+1:])
    rows=[]
    for key,vals in mine.items():
        for metric,value in vals.items():
            diff=float(value-reference[key][metric]); rows.append({"method":key,"metric":metric,"baseline":reference[key][metric],"mine":value,"difference":diff,"pass":abs(diff)<=.01})
    payload={"mine":mine,"reference":{k:reference[k] for k in mine},"rows":rows,"all_within_0_01":all(r["pass"] for r in rows)}
    (ROOT/"baseline_verification.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
    if not payload["all_within_0_01"]: raise RuntimeError("Baseline verification failed; see baseline_verification.json")
    print("Baseline verification passed: all required metrics within 0.01.")
    return payload
if __name__=="__main__": run()
