"""Task A: SVM kernel comparison and fixed-fold hyperparameter scans."""
from pathlib import Path
import json
import matplotlib.pyplot as plt
import numpy as np
from sklearn.svm import SVC
from experiment_utils import ROOT, FIG, load_data, cls_cv, fmt

CS=[0.1,1,10,100]; GAMMAS=["scale",0.01,0.1,1]
def run():
    FIG.mkdir(exist_ok=True); _,X,_,_=load_data(); rows=[]
    for kernel in ["linear","rbf"]:
        for c in CS:
            if kernel=="linear":
                z=cls_cv(SVC(kernel=kernel,C=c),X); rows.append({"kernel":kernel,"C":c,"gamma":"-",**{k:z[k] for k in ["accuracy","precision","recall","f1","auc","train_auc"]}})
            else:
                for g in GAMMAS:
                    z=cls_cv(SVC(kernel=kernel,C=c,gamma=g),X); rows.append({"kernel":kernel,"C":c,"gamma":str(g),**{k:z[k] for k in ["accuracy","precision","recall","f1","auc","train_auc"]}})
    # Required standardization comparison for RBF C scan.
    no_scale=[]
    for c in CS:
        for g in GAMMAS:
            z=cls_cv(SVC(C=c,gamma=g),X,scale=False); no_scale.append({"C":c,"gamma":str(g),"auc":z["auc"]})
    rbf=[r for r in rows if r["kernel"]=="rbf"]
    heat=np.array([[next(r["auc"] for r in rbf if r["C"]==c and r["gamma"]==str(g)) for g in GAMMAS] for c in CS])
    fig,ax=plt.subplots(figsize=(6,4)); im=ax.imshow(heat,cmap="viridis",vmin=heat.min(),vmax=heat.max())
    ax.set_xticks(range(4),GAMMAS); ax.set_yticks(range(4),CS); ax.set_xlabel("gamma"); ax.set_ylabel("C"); ax.set_title("RBF SVM: 5-fold out-of-fold AUC")
    for i in range(4):
        for j in range(4): ax.text(j,i,f"{heat[i,j]:.3f}",ha="center",va="center",color="white")
    fig.colorbar(im,ax=ax,label="AUC"); fig.tight_layout(); fig.savefig(FIG/"rbf_auc_heatmap.png",dpi=180); plt.close(fig)
    best_linear=max((r for r in rows if r["kernel"]=="linear"),key=lambda x:x["auc"]); best_rbf=max(rbf,key=lambda x:x["auc"])
    # Keep complete classification artifacts for the report, not only scalar scan rows.
    linear_artifact=cls_cv(SVC(kernel="linear",C=1),X)
    rbf_artifact=cls_cv(SVC(kernel="rbf",C=1),X)
    artifacts={}
    for name,z in {"linear_c1":linear_artifact,"rbf_c1_scale":rbf_artifact}.items():
        cm=np.asarray(z["cm"]); tn,fp,fn,tp=cm.ravel()
        artifacts[name]={"confusion_matrix":z["cm"],"class_0":{"precision":tn/(tn+fn),"recall":tn/(tn+fp),"f1":2*tn/(2*tn+fp+fn)},
                         "class_1":{"precision":tp/(tp+fp),"recall":tp/(tp+fn),"f1":2*tp/(2*tp+fp+fn)},
                         "sensitivity":tp/(tp+fn),"specificity":tn/(tn+fp)}
    gamma_summary=[r for r in rows if r["kernel"]=="rbf" and r["C"]==1]
    (ROOT/"classification_results.json").write_text(json.dumps({"rows":rows,"unscaled":no_scale,"best_linear":best_linear,"best_rbf":best_rbf,"artifacts":artifacts,"rbf_c1_gamma_train_vs_cv":gamma_summary},indent=2),encoding="utf-8")
    print("Best linear:",best_linear); print("Best RBF:",best_rbf); return best_linear,best_rbf
if __name__=="__main__": run()
