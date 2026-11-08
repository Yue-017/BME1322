"""Reproduce all Assignment 3 experiments and write figures/results to disk.

Run from the directory containing both ``assignment3`` and ``glucose_env.py``:
``python assignment3/main.py``.
"""

import json
import os
import random
import sys

import matplotlib.pyplot as plt

# Let this file run both as ``python assignment3/main.py`` and as a module.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from glucose_env import ACTION_NAMES, STATE_NAMES, GlucoseEnv, collect_random_episodes
from assignment3.model_based import ModelBasedAgent
from assignment3.q_learning import QLearningAgent


OUT_DIR = os.path.join(os.path.dirname(__file__), "figures")
RESULTS_FILE = os.path.join(os.path.dirname(__file__), "results.json")


def evaluate(policy, n_episodes=500, seed_base=9000):
    """Evaluate only via reset/step; return assignment-specified metrics."""
    returns, target_steps, all_steps, b1_terminations = [], 0, 0, 0
    for index in range(n_episodes):
        env = GlucoseEnv(seed=seed_base + index)
        state, done, total = env.reset(), False, 0.0
        while not done:
            state, reward, done, _ = env.step(policy(state))
            total += reward
            target_steps += (state == "B3")
            all_steps += 1
        returns.append(total)
        b1_terminations += (state == "B1")
    return {"mean_return": sum(returns) / len(returns),
            "b3_time_fraction": target_steps / all_steps,
            "b1_termination_rate": b1_terminations / n_episodes}


def train_model(episodes):
    agent = ModelBasedAgent(STATE_NAMES, ACTION_NAMES)
    agent.learn_model(episodes)
    agent.run_value_iteration()
    return agent


def train_q(episodes):
    agent = QLearningAgent(STATE_NAMES, ACTION_NAMES, alpha=0.5)
    agent.learn(episodes)
    return agent


def online_learning_curve(seed, decaying):
    """One online run for the optional epsilon experiment, using public API only."""
    rng = random.Random(seed)
    agent = QLearningAgent(STATE_NAMES, ACTION_NAMES, alpha=0.5, seed=seed)
    epsilon, returns = 0.3, []
    for episode_index in range(300):
        env = GlucoseEnv(seed=30000 + seed * 1000 + episode_index)
        state, done, total = env.reset(), False, 0.0
        while not done:
            if rng.random() < epsilon:
                action = rng.choice(ACTION_NAMES)
            else:
                action = agent.get_policy(state)
            next_state, reward, done, _ = env.step(action)
            agent.update(state, action, reward, next_state, done)
            state, total = next_state, total + reward
        returns.append(total)
        if decaying:
            epsilon = max(agent.epsilon_min, epsilon * agent.epsilon_decay)
    return returns


def rolling_mean(values, width=50):
    return [sum(values[max(0, i - width + 1):i + 1]) / min(i + 1, width)
            for i in range(len(values))]


def plot_visit_counts(agent):
    labels = [f"{s}/{a}" for s in STATE_NAMES for a in ACTION_NAMES]
    counts = [agent.get_visit_count(s, a) for s in STATE_NAMES for a in ACTION_NAMES]
    plt.figure(figsize=(13, 4))
    plt.bar(range(len(labels)), counts, color="#377eb8")
    plt.xticks(range(len(labels)), labels, rotation=60, ha="right")
    plt.ylabel("Visit count")
    plt.title("Random-data coverage of state-action pairs")
    plt.tight_layout()
    plt.savefig(os.path.join(OUT_DIR, "visit_counts.png"), dpi=160)
    plt.close()


def plot_ablation(ablation):
    sizes = [500, 1000, 2000]
    names = [("mean_return", "Mean undiscounted return"),
             ("b3_time_fraction", "B3 time fraction"),
             ("b1_termination_rate", "B1 termination rate")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.5))
    for axis, (key, label) in zip(axes, names):
        axis.plot(sizes, [ablation[str(size)][key] for size in sizes], marker="o")
        axis.set_xlabel("Training episodes")
        axis.set_ylabel(label)
        axis.grid(alpha=0.25)
    fig.suptitle("Model-based data-budget ablation")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, "model_ablation.png"), dpi=160)
    plt.close(fig)


def plot_exploration(fixed_runs, decay_runs):
    fixed = [rolling_mean(run) for run in fixed_runs]
    decay = [rolling_mean(run) for run in decay_runs]
    x = list(range(1, len(fixed[0]) + 1))
    means = [sum(run[i] for run in fixed) / len(fixed) for i in range(len(x))]
    means_decay = [sum(run[i] for run in decay) / len(decay) for i in range(len(x))]
    plt.figure(figsize=(8, 4))
    plt.plot(x, means, label="fixed epsilon=0.3")
    plt.plot(x, means_decay, label="decay 0.3 -> 0.05")
    plt.xlabel("Training episode")
    plt.ylabel("Return (trailing window 50; mean of 5 seeds)")
    plt.title("Online Q-Learning exploration experiment")
    plt.legend()
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(os.path.join(OUT_DIR, "exploration_curves.png"), dpi=160)
    plt.close()


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    data = collect_random_episodes(n_episodes=2000, seed=2026)
    model_agent, q_agent = train_model(data), train_q(data)
    plot_visit_counts(model_agent)

    model_metrics = evaluate(model_agent.get_policy)
    q_metrics = evaluate(q_agent.get_policy)
    ablation = {}
    for size in (500, 1000, 2000):
        ablation[str(size)] = evaluate(train_model(data[:size]).get_policy)
    plot_ablation(ablation)

    fixed_runs = [online_learning_curve(seed, False) for seed in range(5)]
    decay_runs = [online_learning_curve(seed, True) for seed in range(5)]
    plot_exploration(fixed_runs, decay_runs)

    model_policy = {state: model_agent.get_policy(state) for state in STATE_NAMES}
    q_policy = {state: q_agent.get_policy(state) for state in STATE_NAMES}
    agreement = sum(model_policy[s] == q_policy[s] for s in STATE_NAMES if s != "B1") / 8
    result = {"model_based": {"metrics": model_metrics,
                               "policy": model_policy,
                               "values": {s: model_agent.get_value(s) for s in STATE_NAMES},
                               "visit_counts": {f"{s}/{a}": model_agent.get_visit_count(s, a)
                                                for s in STATE_NAMES for a in ACTION_NAMES}},
              "q_learning": {"metrics": q_metrics, "policy": q_policy,
                             "q_values": {s: {a: q_agent.get_q_value(s, a) for a in ACTION_NAMES}
                                          for s in STATE_NAMES}},
              "model_ablation": ablation, "policy_agreement_nonterminal": agreement}
    with open(RESULTS_FILE, "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
