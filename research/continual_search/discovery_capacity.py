"""Refuse a root augmentation atomically if its complete actions cannot fit."""
from research.continual_search.discovery_reporting import Session as Parent


class DiscoveryCapacityExceeded(Exception):
    pass


class Session(Parent):
    def reconsider(self, fens, view, legal, evaluator, rules, *, iterations):
        # Every compatible current root has exactly the private legal action set.
        # Reserve its node and all children before copying or modifying anything.
        self.check()
        required = len(fens) * (1 + len(legal))
        if self.state is not None:
            used = self.state.engine.memory_stats()['n_nodes']
            if used + required > self.node_limit:
                raise DiscoveryCapacityExceeded(
                    f'Complete augmentation needs {required} nodes; {used}/{self.node_limit} used')
        return super().reconsider(fens, view, legal, evaluator, rules, iterations=iterations)
