import math


def precision_at(ranked: list, rel: set, k: int) -> float:
    return sum(x in rel for x in ranked[:k]) / k


def recall_at(ranked: list, rel: set, k: int) -> float:
    return sum(x in rel for x in ranked[:k]) / len(rel) if rel else 0.0


def mrr(ranked: list, rel: set) -> float:
    return next((1 / (i + 1) for i, x in enumerate(ranked) if x in rel), 0.0)


def ndcg(ranked: list, rel: set, k: int) -> float:
    dcg = sum(1 / math.log2(i + 2) for i, x in enumerate(ranked[:k]) if x in rel)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(len(rel), k)))
    return dcg / ideal if ideal else 0.0


def mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def percentile(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, math.ceil(p * len(xs)) - 1)], 2)
