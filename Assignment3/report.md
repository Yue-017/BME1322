# Blood Glucose Management Agent - Assignment 3

## Overall design

This submission compares two tabular routes using the same 2,000 episodes of uniformly random interaction data (seed 2026). Part A learns a transition distribution and mean reward for every state-action pair, then plans with synchronous value iteration. Part B never constructs a model: it applies one tabular Q-Learning update to every supplied transition, in order. `main.py` is the reproducible experiment entry point and uses only `reset()`, `step()`, and `actions` when interacting with the environment.

Run `python assignment3/main.py` from the directory containing `assignment3/` and `glucose_env.py`. It writes `results.json` and all figures under `figures/`.

## Part A - learn a model, then plan

For each observed `(s,a,s')`, the implementation increments an integer transition count. For each `(s,a)`, it separately accumulates rewards and divides by its visit count. Thus, `P-hat(s'|s,a)=N(s,a,s')/N(s,a)` and `R-hat(s,a)` is the sample reward mean. An unvisited pair receives a uniform distribution over the nine states and reward zero. This makes each model row valid for planning without inventing environment knowledge; it is explicitly unreliable for sparse actions.

Value iteration uses synchronous Bellman-optimality backups with gamma 0.9 until the largest value change is below `1e-4` (or 1,000 iterations). When a learned transition enters B1, its immediate reward is retained but its future-value term is set to zero because the episode terminates immediately. Exact action ties follow the supplied action order.

![State-action visit histogram](figures/visit_counts.png)

Coverage observation: B1 pairs are very sparse (18-29 observations each) because entering B1 ends an episode; B8/B9 are also much less common than central bins. B2-B4 have roughly 1,000-1,350 observations per action, so their estimated models are more reliable.

### Learned policy and values

| State | B1 | B2 | B3 | B4 | B5 | B6 | B7 | B8 | B9 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Policy | g | g | w | i1 | i2 | i2 | i2 | i2 | i2 |
| V-hat | 1.674 | 3.967 | 4.768 | 4.388 | 3.712 | 2.225 | 0.064 | -3.601 | -9.961 |

The B1 row is only shown for interface completeness: entering B1 terminates an evaluation episode. At B4, `i1` is selected because a modest downward adjustment can move slightly high glucose toward B3 without the larger cost and overshoot risk of `i2`. At B5 and above, the stronger intervention becomes worthwhile because high-glucose costs dominate.

### Evaluation and data-budget ablation

Every policy was evaluated on the same 500 independently seeded trajectories. Returns are undiscounted sums of environment rewards.

| Training episodes | Mean return | B3 time fraction | B1 termination rate |
|---:|---:|---:|---:|
| 500 | 89.957 | 0.639 | 0.004 |
| 1000 | 89.957 | 0.639 | 0.004 |
| 2000 | 89.957 | 0.639 | 0.004 |

![Model-based data ablation](figures/model_ablation.png)

With this fixed random dataset, 500 episodes already produced the same greedy policy as the larger prefixes, so the measured metrics coincide. The coverage plot still shows why this stability should not be assumed for B1/B8/B9: their model estimates have much higher sampling uncertainty.

## Part B - offline Q-Learning

The Q table starts at zero. For every transition in the supplied order, the implementation applies `Q(s,a) <- (1-alpha) Q(s,a) + alpha [r + gamma max_a' Q(s',a')]`; when `done=True`, the future term is omitted. `learn()` does no action sampling and retains its `mode` argument only for protocol compatibility.

### Final Q table

| State | w | g | i1 | i2 | Greedy policy |
|---|---:|---:|---:|---:|---|
| B1 | -1.803 | 3.079 | -10.185 | -10.400 | g |
| B2 | 2.847 | 6.317 | -8.404 | -10.329 | g |
| B3 | 7.513 | 5.178 | 7.098 | 1.443 | w |
| B4 | 5.597 | 3.803 | 6.624 | 6.029 | i1 |
| B5 | 2.194 | 1.917 | 4.800 | 6.738 | i2 |
| B6 | 0.576 | -2.488 | 2.806 | 3.099 | i2 |
| B7 | -10.120 | -3.993 | -4.823 | 0.138 | i2 |
| B8 | -5.983 | -18.690 | -4.666 | -3.299 | i2 |
| B9 | -10.491 | -18.230 | -13.604 | -8.217 | i2 |

### Performance comparison

| Method | Mean return | B3 time fraction | B1 termination rate |
|---|---:|---:|---:|
| Model-based + value iteration | 89.957 | 0.639 | 0.004 |
| Offline Q-Learning | 89.957 | 0.639 | 0.004 |

The greedy policies agree in all 8 non-terminal states (100%), so these seeded evaluation figures match exactly. That does not make the estimators identical: model-based learning propagates errors through an estimated probability distribution, while Q-Learning propagates sampled temporal-difference targets. Different finite datasets can therefore reverse an action ranking, especially at sparse pairs.

### Optional online exploration experiment

For five seeds, I trained online for 300 episodes with fixed epsilon 0.3 or epsilon decaying from 0.3 by 0.995 per episode to a 0.05 floor. Curves plot the mean trailing-50 return across the five runs.

![Exploration curves](figures/exploration_curves.png)

Fixed exploration keeps paying a persistent regret cost by selecting random actions after useful values are learned. Decay reduces that long-run cost while retaining early coverage; decaying too quickly would instead risk committing to noisy early estimates. This is the Chapter 9 exploration-versus-regret trade-off.

### Convergence conditions

The environment has gamma less than one and bounded rewards, satisfying two standard conditions. The random batch provides broad but unequal visitation: B1 and high-glucose actions are sparse, so sufficient visitation is weakest there. Alpha is fixed at 0.5 as specified for this finite offline exercise; a formal asymptotic guarantee would normally require a diminishing learning-rate schedule with infinitely many visits.

## Discussion and reflection

The main implementation difficulty was terminal handling: the Q-Learning target must omit its bootstrap term, while every model row must remain a valid distribution. Model learning is attractive when transition structure can be reused for planning and diagnosis, but is vulnerable when coverage is sparse. Direct Q-Learning avoids estimating every next-state probability but can propagate noisy values slowly along long paths. A natural next extension is function approximation, plus uncertainty-aware model estimates and larger repeated-seed evaluations.
