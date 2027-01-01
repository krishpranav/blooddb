"""Made-up vectors and texts for the questions in tests/twin, the same ones in every run."""

import random

WORDS = "red green blue dark light warm cold old new small large round flat".split()


class Data:
    def __init__(self, seed):
        self.random = random.Random(seed)

    def vec(self, n, digits=3):
        return [round(self.random.uniform(-1, 1), digits) for _ in range(n)]

    def sparse(self, n=4):
        return {"indices": sorted(self.random.sample(range(12), n)), "values": [round(self.random.uniform(0.1, 2), 3) for _ in range(n)]}

    def text(self, most=9):
        return " ".join(self.random.choices(WORDS, k=self.random.randint(1, most)))
