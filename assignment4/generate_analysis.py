"""Render the single final report from JSON artifacts, preventing stale numbers."""
import json
from pathlib import Path
import numpy as np
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeRegressor
from experiment_utils import ROOT, load_data, fixed_cv, pipe, reg_cv, SEED

def f(x): return f"{x:.3f}"
def table(headers, rows):
    return "|"+"|".join(headers)+"|\n|"+"|".join(["---"]*len(headers))+"|\n"+"\n".join("|"+"|".join(map(str,r))+"|" for r in rows)
def run():
    c=json.loads((ROOT/'classification_results.json').read_text()); r=json.loads((ROOT/'regression_results.json').read_text()); a=json.loads((ROOT/'ablation_results.json').read_text()); v=json.loads((ROOT/'baseline_verification.json').read_text())
    _, X, y, features = load_data()
    dummy_folds=[]
    for tr,te in fixed_cv():
        dy=(y>0).astype(int)
        dummy=DummyClassifier(strategy='most_frequent').fit(X.iloc[tr],dy[tr])
        dp=dummy.predict(X.iloc[te]); ds=dummy.predict_proba(X.iloc[te])[:,1]
        dummy_folds.append(dict(accuracy=accuracy_score(dy[te],dp),precision=precision_score(dy[te],dp,zero_division=0),recall=recall_score(dy[te],dp,zero_division=0),f1=f1_score(dy[te],dp,zero_division=0),auc=roc_auc_score(dy[te],ds)))
    dummy_cls={k:float(np.mean([z[k] for z in dummy_folds])) for k in dummy_folds[0]}
    dummy_reg={k:val for k,val in reg_cv(DummyRegressor(strategy='mean'),X).items() if k!='pred'}
    linear_model=pipe(SVC(kernel='linear',C=c['best_linear']['C']),True).fit(X,y>0)
    svm_coef=linear_model.named_steps['model'].coef_[0]
    ridge_coef=r['ridge_coefficients']['best']
    svm_top=sorted(features,key=lambda k:abs(svm_coef[features.index(k)]),reverse=True)[:5]
    ridge_top=sorted(features,key=lambda k:abs(ridge_coef[k]),reverse=True)[:5]
    overlap=sorted(set(svm_top)&set(ridge_top))
    tree_model=pipe(DecisionTreeRegressor(random_state=SEED,ccp_alpha=r['best_prune']['ccp_alpha']),False).fit(X,y).named_steps['model']
    first_layers=[]
    for node in [0,tree_model.tree_.children_left[0],tree_model.tree_.children_right[0]]:
        if tree_model.tree_.feature[node]>=0:
            first_layers.append(f"{features[tree_model.tree_.feature[node]]} <= {tree_model.tree_.threshold[node]:.3f}")
    supplement={'majority_reference':dummy_cls,'training_mean_reference':dummy_reg,
                'linear_svm_coefficients':dict(zip(features,map(float,svm_coef))),
                'svm_top5':svm_top,'ridge_top5':ridge_top,'top5_overlap':overlap,'tree_first_two_layers':first_layers}
    (ROOT/'report_supplement.json').write_text(json.dumps(supplement,indent=2),encoding='utf-8')
    metrics=['accuracy','precision','recall','f1','auc']
    classification_rows=[]
    for kernel,best in [('linear',c['best_linear']),('rbf',c['best_rbf'])]:
        base=next(x for x in c['rows'] if x['kernel']==kernel and x['C']==1 and (kernel=='linear' or x['gamma']=='scale'))
        for metric in metrics:
            classification_rows.append([kernel,metric,f(base[metric]),f(best[metric]),f(best[metric]-base[metric])])
    for metric in metrics: classification_rows.append(['多数类参考',metric,f(dummy_cls[metric]),f(dummy_cls[metric]),'0.000'])
    cls_summary=table(['模型','指标','基线（固定超参）','我的最优（扫描后）','变化'],classification_rows)
    reg_rows=[]
    for name,base,best in [('回归树',next(x for x in r['tree'] if x['max_depth']==3),r['best_tree']),('Ridge',next(x for x in r['ridge'] if x['alpha']==1),r['best_ridge']),('训练折均值',dummy_reg,dummy_reg)]:
        for metric in ['r2','mae','rmse']: reg_rows.append([name,metric,f(base[metric]),f(best[metric]),f(best[metric]-dummy_reg[metric])])
    reg_summary=table(['模型','指标','基线（固定超参）','我的最优（扫描后）','最优减均值参考'],reg_rows)
    verify=table(["方法","指标","基线","本实现","差值","通过"],[[x['method'].replace('cleveland/',''),x['metric'],f(x['baseline']),f(x['mine']),f(x['difference']),"是" if x['pass'] else "否"] for x in v['rows']])
    lin=[x for x in c['rows'] if x['kernel']=='linear']; tree=table(["max_depth","R²","MAE","RMSE","叶节点","实际深度"],[[x['max_depth'],f(x['r2']),f(x['mae']),f(x['rmse']),f(x['leaves']),f(x['depth'])] for x in r['tree']])
    ridge=table(["alpha","R²","MAE","RMSE"],[[x['alpha'],f(x['r2']),f(x['mae']),f(x['rmse'])] for x in r['ridge']])
    prune=table(["ccp_alpha","R²","叶节点","深度"],[[f(x['ccp_alpha']),f(x['r2']),f(x['leaves']),f(x['depth'])] for x in r['pruning']])
    lasso=table(["alpha","R²","MAE","非零系数"],[[x['alpha'],f(x['r2']),f(x['mae']),x['nonzero']] for x in r['lasso']])
    cm=c['artifacts']['linear_c1']; coeff=table(["特征","Ridge alpha=0.01","Ridge best"],[[k,f(r['ridge_coefficients']['alpha_0.01'][k]),f(r['ridge_coefficients']['best'][k])] for k in r['ridge_coefficients']['best']])
    safe=a['feature_ablation']; scale=table(["标准化","C","AUC","F1"],[[x['scaled'],x['C'],f(x['auc']),f(x['f1'])] for x in a['scaling']])
    content=f'''# Assignment 4：医学数据的分类与回归

> 本文件由 `generate_analysis.py` 从本目录 JSON 结果自动生成。请先运行 `python main.py`；不要手改数值。

## 1. 任务、数据与复现协议

分类任务将 `num>0` 定义为“存在显著狭窄”，对应临床初筛的转诊决定；回归任务保留 `num=0-4`，对应严重度估计。若改成五分类，会将相邻等级也视为完全错误；若只做二分类，则丢失严重度排序。全部 303 例按课程 `splits.json` 固定五折；中位数填补和标准化都置于 `Pipeline` 并在训练折拟合。树模型不标准化，其他模型均固定随机种子 42。

指标口径：分类五项和回归 R²、MAE 均先逐折计算再作不加权平均；RMSE 按课程脚本取“各折 MSE 平均值的平方根”。训练 AUC 同样逐折平均。混淆矩阵、逐类 precision/recall/F1、敏感性和特异性由 303 个折外硬预测汇总计算，故不必严格等于逐折指标均值。回归转分类的 AUC 和阈值指标使用拼接的折外预测，不能与逐折平均 AUC 混为一谈。多数类和均值参考均只用训练折拟合；训练均值对测试折的 R² 可能略小于 0，只有用测试集自身均值作预测时才严格等于 0。扫描最优结果用于课程内比较，同一组五折既用于扫描又用于选优，可能有选择偏差，不能当作独立外部测试性能。

## 2. 基线复现核对

{verify}

结论：`baseline_verification.json` 的 `all_within_0_01` 为 `{v['all_within_0_01']}`。AUC 由连续 `decision_function` 得分计算，不使用硬标签。

## 3. 分类：线性核与 RBF 核

{cls_summary}

我从这张表里读出：线性核与 RBF 核应以连续得分 AUC 及筛查漏诊风险共同比较。线性最优 C={c['best_linear']['C']}；RBF 最优 C={c['best_rbf']['C']}、gamma={c['best_rbf']['gamma']}，其五项指标已全部并列列出。RBF 最优 recall={f(c['best_rbf']['recall'])}，线性最优 recall={f(c['best_linear']['recall'])}；AUC 更高并不自动意味着更适合强调召回率的初筛任务。

{table(["线性 C","accuracy","precision","recall","F1","AUC"],[[x['C'],f(x['accuracy']),f(x['precision']),f(x['recall']),f(x['f1']),f(x['auc'])] for x in lin])}

C 的机制：SVM 最小化 `||w||²/2 + C·Σξᵢ`，对偶约束为 `0≤αᵢ≤C`。增大 C 提高越界样本的损失权重，允许单个样本更强地影响边界，更倾向于降低训练错误；减小 C 则更强调宽间隔，容忍部分训练越界。不能把“C 大”解释成“更容忍越界”。线性核的有限函数形状限制了容量，因此其 C 扫描 AUC 极差为 {f(max(z['auc'] for z in lin)-min(z['auc'] for z in lin))}；RBF 在 gamma=scale 时的 C 扫描极差为 {f(max(z['auc'] for z in c['rows'] if z['kernel']=='rbf' and z['gamma']=='scale')-min(z['auc'] for z in c['rows'] if z['kernel']=='rbf' and z['gamma']=='scale'))}，说明距离核容量和 C 的交互更明显。

![RBF AUC 网格](figures/rbf_auc_heatmap.png)

RBF 的 C=1 下 gamma 扫描（训练 AUC / 五折 AUC）为：{'; '.join(f"gamma={x['gamma']}: {f(x['train_auc'])}/{f(x['auc'])}" for x in c['rbf_c1_gamma_train_vs_cv'])}。gamma=1 的训练分数接近 1 而验证 AUC 明显下降，符合局部核边界过拟合。线性核 C 扫描较平稳；RBF 同时受 C 和 gamma 影响更强。对初筛而言，不只看 AUC：线性 C=1 的 recall={f(c['artifacts']['linear_c1']['sensitivity'])}，应与 RBF 的 precision/recall 权衡一起报告。

线性 C=1 的混淆矩阵为 `{cm['confusion_matrix']}`；正类 precision/recall/F1={f(cm['class_1']['precision'])}/{f(cm['class_1']['recall'])}/{f(cm['class_1']['f1'])}，负类={f(cm['class_0']['precision'])}/{f(cm['class_0']['recall'])}/{f(cm['class_0']['f1'])}；敏感性={f(cm['sensitivity'])}、特异性={f(cm['specificity'])}。

## 4. 回归：树复杂度与正则化

{reg_summary}

我从这张表里读出：模型必须相对训练折均值参考评价；R² 增加、MAE/RMSE 减小才代表改善，三者不能与分类 accuracy 跨任务比较。

{tree}

深度与叶节点机制：每个训练折约 242 例；深度 3 平均 {r['tree'][2]['leaves']:.1f} 个叶，对应粗略每叶约 {242/r['tree'][2]['leaves']:.1f} 例，而不限制深度时平均 {r['tree'][-1]['leaves']:.1f} 个叶，粗略每叶仅 {242/r['tree'][-1]['leaves']:.1f} 例。实际叶大小并不均匀，部分叶更小。叶预测是该叶训练标签的均值，少数样本甚至单例会使均值方差大；继续切分虽降低训练误差，却会在新患者上产生极端等级误差，故验证 R² 降至 {f(r['tree'][-1]['r2'])}。这解释了深树落后于共享全局系数的 Ridge，而非仅给过拟合贴标签。

![剪枝后的回归树结构](figures/pruned_regression_tree.png)

该图用全数据拟合，仅用于解释结构，性能仍来自折内训练。前两层实际分裂为 {', '.join(first_layers)}。根节点 `thal` 将正常灌注编码与固定/可逆缺损分开；其子节点中的 `ca` 区分显影血管数，`oldpeak` 则区分运动诱发 ST 段压低程度。这些分裂与严重度有关但不表示因果；`ca` 来自造影、`thal` 需灌注检查，因此图中高信息特征也可能不适用于低成本初筛。

{prune}

最佳后剪枝 R²={f(r['best_prune']['r2'])}，低于预剪枝 depth=3 的 R²={f(r['best_tree']['r2'])}；因此本数据没有“预剪枝剪早”的证据，预剪枝反而更稳健。

{ridge}

{coeff}

Ridge 以平方误差加 `alpha·||w||²` 收缩标准化空间中的系数，以少量偏差换取较小估计方差。alpha=0.01 近似无正则化解，R²={f(r['ridge'][0]['r2'])}；最优 alpha={r['best_ridge']['alpha']} 的 R²={f(r['best_ridge']['r2'])}，提升仅 {f(r['best_ridge']['r2']-r['ridge'][0]['r2'])}，说明在 13 维、303 例的规模上正则化有帮助但作用有限。不能把 Ridge 的优势全部归因于正则化；其全局线性结构本身也比深树稳定。系数对照表显示收缩并非变量删除；很大的 alpha 会产生欠拟合，故选择强度需看验证曲线。

岭的系数不会精确为 0。补充 Lasso 验证如下；高 alpha 的零系数与负 R²（若出现）是正则化过强的正常退化。

{lasso}

绝对相关系数最大的特征对包括：{'; '.join(f"{x['feature_1']}-{x['feature_2']}={f(x['correlation'])}" for x in r['top_correlations'][:4])}。相关结构支持使用 Ridge 的稳定收缩；Lasso 在相关变量中选择单一变量可能不稳定。

## 5. 消融与对照

移除 `ca`、`thal`：SVM AUC {f(safe['svm_full']['auc'])}->{f(safe['svm_safe']['auc'])}；树 R² {f(safe['tree_full']['r2'])}->{f(safe['tree_safe']['r2'])}；Ridge R² {f(safe['ridge_full']['r2'])}->{f(safe['ridge_safe']['r2'])}。两列来自确诊相关检查，初筛部署应优先考虑移除后的模型。

{scale}

10 次 80/20 单次划分树 R² 的 min/max/std 为 {f(a['single_split_summary']['min'])}/{f(a['single_split_summary']['max'])}/{f(a['single_split_summary']['std'])}，而非一次划分结论。二次多项式 Ridge（{a['polynomial_ridge']['features']} 特征）R²={f(a['polynomial_ridge']['r2'])}，低于普通 Ridge，增加容量在本数据有害。

## 6. 两任务的重要特征与讨论

分类/回归一致性自检采用全数据拟合的标准化线性 SVM 和最佳 Ridge，仅解释系数，不用于评估性能。线性 SVM 绝对系数前五为 {', '.join(svm_top)}；Ridge 前五为 {', '.join(ridge_top)}，交集为 {', '.join(overlap) or '无'}（{len(overlap)}/5）。两任务对应同一 num 的不同目标，因此部分重合合理；不重合也可能源于边界判别与严重等级拟合的目标不同，不能直接据此判定程序错误。

{table(['特征','线性 SVM 标准化系数','Ridge 标准化系数'],[[name,f(svm_coef[i]),f(ridge_coef[name])] for i,name in enumerate(features)])}

Ridge 系数绝对值大的特征与树前层的 `ca`、`thal`、`oldpeak` 有重合，支持分类/回归均捕捉到相近风险信号，但它们的临床可得性需要由特征消融约束。回归 Ridge 分数作为分类分数的 AUC={f(a['regression_as_classifier']['ridge_score_auc'])}，线性 SVM AUC={f(a['regression_as_classifier']['svm_score_auc'])}；但回归的硬阈值会改变 accuracy/F1，因此不能替代按临床成本校准的分类器。

## 7. 实验日志与 AI 声明

1. gamma=1 时训练与验证 AUC 分离，假设为过拟合；训练/交叉验证对照支持该假设。  
2. 删除 `ca/thal` 后树可能改善，假设为局部切分不稳定；以固定五折重跑验证。  
3. 单次划分 R² 波动很大，假设为小样本划分敏感；十个种子验证。  

使用 Codex 协助代码组织、调试及文字润色。所有数字均由 `main.py` 重建；AI 输出通过课程基线和固定折核对。'''
    # Keep the PDF-mandated report.md and the requested analysis.md byte-for-byte aligned.
    (ROOT/'analysis.md').write_text(content,encoding='utf-8')
    (ROOT/'report.md').write_text(content,encoding='utf-8')
if __name__=='__main__': run()
