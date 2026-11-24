"""Task B: regression-tree complexity control and ridge regularisation."""
import json
import matplotlib.pyplot as plt
import numpy as np
from sklearn.tree import DecisionTreeRegressor, plot_tree
from sklearn.linear_model import Ridge, Lasso
from experiment_utils import ROOT, FIG, load_data, fixed_cv, pipe, reg_cv, SEED

DEPTHS=[1,2,3,4,5,6,None]; ALPHAS=[0.01,0.1,1,10,100]
def run():
    FIG.mkdir(exist_ok=True); _,X,y,features=load_data(); tree=[]; ridge=[]
    for d in DEPTHS:
        z=reg_cv(DecisionTreeRegressor(max_depth=d,random_state=SEED),X,details=True); tree.append({"max_depth":d,**{k:z[k] for k in ["r2","mae","rmse","leaves","depth"]}})
    for a in ALPHAS:
        z=reg_cv(Ridge(alpha=a),X,scale=True); ridge.append({"alpha":a,**{k:z[k] for k in ["r2","mae","rmse"]}})
    full=pipe(DecisionTreeRegressor(random_state=SEED)).fit(X,y); path=full.named_steps["model"].cost_complexity_pruning_path(full[:-1].transform(X),y)
    candidates=np.unique(np.quantile(path.ccp_alphas,[0,.25,.5,.75,.9,.98]))
    prune=[]
    for a in candidates:
        z=reg_cv(DecisionTreeRegressor(random_state=SEED,ccp_alpha=float(a)),X,details=True); prune.append({"ccp_alpha":float(a),**{k:z[k] for k in ["r2","leaves","depth"]}})
    best_tree=max(tree,key=lambda r:r["r2"]); best_ridge=max(ridge,key=lambda r:r["r2"]); best_prune=max(prune,key=lambda r:r["r2"])
    model=DecisionTreeRegressor(random_state=SEED,ccp_alpha=best_prune["ccp_alpha"]).fit(pipe(DecisionTreeRegressor()).fit_transform(X),y) if False else DecisionTreeRegressor(random_state=SEED,ccp_alpha=best_prune["ccp_alpha"]).fit(X.fillna(X.median()),y)
    fig,ax=plt.subplots(figsize=(15,7)); plot_tree(model,feature_names=features,filled=True,rounded=True,fontsize=7,ax=ax); ax.set_title("Pruned regression tree (full data illustration)"); fig.tight_layout(); fig.savefig(FIG/"pruned_regression_tree.png",dpi=180); plt.close(fig)
    # Coefficients at near-OLS and strongest selected ridge fit, with pipeline scaling.
    coefs={}
    for a in [0.01,best_ridge["alpha"]]: coefs[str(a)]=pipe(Ridge(alpha=a),True).fit(X,y).named_steps["model"].coef_.tolist()
    lasso=[]
    for a in [0.001,0.01,0.1,1,10]:
        z=reg_cv(Lasso(alpha=a,max_iter=20000),X,scale=True)
        fitted=pipe(Lasso(alpha=a,max_iter=20000),True).fit(X,y).named_steps["model"]
        lasso.append({"alpha":a,"r2":z["r2"],"mae":z["mae"],"rmse":z["rmse"],"nonzero":int(np.count_nonzero(fitted.coef_)),"coefficients":dict(zip(features,fitted.coef_.tolist()))})
    corr=X.corr(numeric_only=True); pairs=[]
    for i in range(len(features)):
        for j in range(i+1,len(features)):
            pairs.append({"feature_1":features[i],"feature_2":features[j],"correlation":float(corr.iloc[i,j])})
    pairs.sort(key=lambda d:abs(d["correlation"]),reverse=True)
    result={"tree":tree,"ridge":ridge,"pruning":prune,"best_tree":best_tree,"best_ridge":best_ridge,"best_prune":best_prune,
            "ridge_coefficients":{"alpha_0.01":dict(zip(features,coefs["0.01"])),"alpha_best":best_ridge["alpha"],"best":dict(zip(features,coefs[str(best_ridge['alpha'])]))},
            "lasso":lasso,"top_correlations":pairs[:10]}
    (ROOT/"regression_results.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print("Best tree:",best_tree); print("Best ridge:",best_ridge); return best_tree,best_ridge,best_prune
if __name__=="__main__": run()
