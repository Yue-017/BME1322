"""Model-based reinforcement-learning agent for Assignment 3.

The agent estimates a tabular transition/reward model only from supplied
experience, then plans in that learned model with synchronous value iteration.
"""


class ModelBasedAgent:
    """Learn P-hat/R-hat from experience and plan with value iteration."""

    def __init__(self, states, actions, gamma=0.9, seed=None):
        self.states = list(states)
        self.actions = list(actions)
        self.gamma = float(gamma)
        self.seed = seed  # Retained for the specified interface; no randomness is needed.
        self._counts = {}
        self._reward_sums = {}
        self._visits = {}
        self._transitions = {}
        self._rewards = {}
        self.values = {state: 0.0 for state in self.states}
        self._reset_model()

    def _reset_model(self):
        uniform = 1.0 / len(self.states) if self.states else 0.0
        for state in self.states:
            for action in self.actions:
                key = (state, action)
                self._counts[key] = {next_state: 0 for next_state in self.states}
                self._reward_sums[key] = 0.0
                self._visits[key] = 0
                self._transitions[key] = {next_state: uniform for next_state in self.states}
                self._rewards[key] = 0.0

    def learn_model(self, episodes):
        """Estimate transition probabilities and mean rewards by counting."""
        self._reset_model()
        for episode in episodes:
            for state, action, reward, next_state, done in episode:
                key = (state, action)
                # The protocol supplies only declared states/actions.  Ignoring an
                # out-of-domain tuple makes the public interface robust to bad data.
                if key not in self._visits or next_state not in self.states:
                    continue
                self._visits[key] += 1
                self._counts[key][next_state] += 1
                self._reward_sums[key] += float(reward)

        for key, count in self._visits.items():
            if count:
                self._transitions[key] = {
                    next_state: self._counts[key][next_state] / count
                    for next_state in self.states
                }
                self._rewards[key] = self._reward_sums[key] / count
        self.values = {state: 0.0 for state in self.states}

    def run_value_iteration(self, theta=1e-4, max_iterations=1000):
        """Run synchronous Bellman-optimality backups in the learned model."""
        for _ in range(max_iterations):
            old_values = self.values
            new_values = {}
            largest_change = 0.0
            for state in self.states:
                action_values = [self._q_from_values(state, action, old_values)
                                 for action in self.actions]
                best = max(action_values) if action_values else 0.0
                new_values[state] = best
                largest_change = max(largest_change, abs(best - old_values[state]))
            self.values = new_values
            if largest_change < theta:
                break

    def _q_from_values(self, state, action, values):
        key = (state, action)
        total = 0.0
        for next_state, prob in self._transitions[key].items():
            # Entering B1 ends the episode.  Its entering reward remains part
            # of the return, but there is no next decision/value to bootstrap.
            future_value = 0.0 if next_state == "B1" else values[next_state]
            total += prob * (self._rewards[key] + self.gamma * future_value)
        return total

    def get_transition(self, state, action):
        """Return a copy so callers cannot mutate the learned model."""
        return dict(self._transitions[(state, action)])

    def get_reward(self, state, action):
        return float(self._rewards[(state, action)])

    def get_value(self, state):
        return float(self.values[state])

    def get_policy(self, state):
        """Greedy action; Python's first-max behavior preserves action order ties."""
        if not self.actions:
            return None
        best_action = self.actions[0]
        best_value = self._q_from_values(state, best_action, self.values)
        for action in self.actions[1:]:
            value = self._q_from_values(state, action, self.values)
            if value > best_value:
                best_action, best_value = action, value
        return best_action

    def get_visit_count(self, state, action):
        """Convenience accessor used by the reproducible experiment script."""
        return self._visits[(state, action)]
