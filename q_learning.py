"""Tabular, offline Q-Learning agent for Assignment 3."""


class QLearningAgent:
    """Directly learn action values from an ordered batch of transitions."""

    def __init__(self, states, actions, gamma=0.9, alpha=0.5,
                 epsilon=0.3, epsilon_decay=0.995, epsilon_min=0.05, seed=None):
        self.states = list(states)
        self.actions = list(actions)
        self.gamma = float(gamma)
        self.alpha = float(alpha)
        # Kept for the online extension; learn() deliberately does not sample.
        self.epsilon = float(epsilon)
        self.epsilon_decay = float(epsilon_decay)
        self.epsilon_min = float(epsilon_min)
        self.seed = seed
        self.q_values = {(state, action): 0.0
                         for state in self.states for action in self.actions}

    def learn(self, episodes, mode="fixed"):
        """Process the supplied batch once, in its given order, without sampling."""
        for episode in episodes:
            for state, action, reward, next_state, done in episode:
                self.update(state, action, reward, next_state, done)

    def update(self, state, action, reward, next_state, done):
        """Apply the standard one-step off-policy Q-Learning update."""
        target = float(reward)
        if not done:
            target += self.gamma * max(self.q_values[(next_state, candidate)]
                                       for candidate in self.actions)
        key = (state, action)
        self.q_values[key] = ((1.0 - self.alpha) * self.q_values[key]
                              + self.alpha * target)

    def get_q_value(self, state, action):
        return float(self.q_values[(state, action)])

    def get_policy(self, state):
        """Greedy action, breaking ties by the given course action order."""
        if not self.actions:
            return None
        best_action = self.actions[0]
        best_value = self.q_values[(state, best_action)]
        for action in self.actions[1:]:
            value = self.q_values[(state, action)]
            if value > best_value:
                best_action, best_value = action, value
        return best_action
