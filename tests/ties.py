"""What Qdrant leaves to chance in its answers, taken out so that they can be compared.

Points with equal scores come in any order. If a list was cut off in the middle of them, it's also
chance which of them are in it. The last digit of a sparse vector's score depends on the order in
which Qdrant adds up the products, which changes from run to run.
"""

import itertools
import json

USUAL_LIMIT = 10
# So much the sum of a few products may change with their order, relative to the sum.
ROUNDING = 5e-7


def value_in(body):
    """What decides about the order of the points that answer `body`, as a function of a point."""
    query = body.get("query")
    if "order_by" in body or (isinstance(query, dict) and "order_by" in query):
        return lambda point: point.get("order_value")
    return lambda point: point["score"]


def by_id(items):
    return sorted(items, key=lambda item: json.dumps(item["id"]))


def settled(items, value, limit, skipped=0):
    """`items` in an order that doesn't depend on chance. `skipped`: so many came before the first."""
    runs = [by_id(run) for _, run in itertools.groupby(items, key=value)]
    if runs and len(items) >= limit:
        runs[-1] = [{"any of": value(item)} for item in runs[-1]]
    if runs and skipped:
        runs[0] = [{"any of": value(item)} if "any of" not in item else item for item in runs[0]]
    return [item for run in runs for item in run]


def is_random(body):
    """Whether the points themselves are left to chance."""
    query = body.get("query")
    return isinstance(query, dict) and "sample" in query


def settled_points(points, body):
    if not isinstance(points, list) or not all(isinstance(p, dict) and ("score" in p or "order_value" in p) for p in points):
        return points
    if is_random(body):
        return [sorted(p) for p in points]
    limit = body.get("limit", body.get("top")) or USUAL_LIMIT
    return settled(points, value_in(body), limit, body.get("offset") or 0)


def settled_groups(groups, body):
    """The place of a group is decided by its best point, which is the first one."""
    size = body.get("group_size") or 3
    limit = body.get("limit", USUAL_LIMIT)
    value = value_in(body)
    inside = [{**g, "hits": settled(g["hits"], value, size)} for g in groups]
    places = {json.dumps(g["id"]): value(g["hits"][0]) for g in groups}
    return settled(inside, lambda g: places[json.dumps(g["id"])], limit)


def settled_result(result, body):
    if isinstance(result, dict) and "groups" in result:
        return {**result, "groups": settled_groups(result["groups"], body)}
    if isinstance(result, dict) and "points" in result:
        return {**result, "points": settled_points(result["points"], body)}
    return settled_points(result, body)


def adds_up_by_chance(body):
    """Whether scores of sparse vectors are asked for. They are called `sp` and `idf` in all tests."""
    text = json.dumps(body)
    return any(word in text for word in ('"indices"', '"using": "sp"', '"using": "idf"'))


def is_same(a, b, rounding=0.0):
    if isinstance(a, float) and isinstance(b, float):
        return a == b or abs(a - b) <= rounding * max(abs(a), abs(b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(is_same(a[key], b[key], rounding) for key in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(is_same(x, y, rounding) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def says_the_same(question, want, got):
    """Whether two answers to a question only differ in what Qdrant leaves to chance."""
    _, path, body = question
    rounding = ROUNDING if adds_up_by_chance(body) else 0.0
    return is_same(without_chance(path, body, want), without_chance(path, body, got), rounding)


def without_chance(path, body, answer):
    """The answer to a question, as far as it doesn't depend on chance."""
    content = answer["body"]
    if not isinstance(body, dict) or not isinstance(content, dict) or "result" not in content or "/points/" not in path:
        return answer
    result = content["result"]
    if "/matrix/" in path and "filter" not in body:
        # Random points are compared with each other.
        result = {key: len(value) for key, value in result.items()}
    elif isinstance(result, list) and isinstance(body.get("searches"), list):
        result = [settled_result(one, asked) for one, asked in zip(result, body["searches"], strict=True)]
    else:
        result = settled_result(result, body)
    return {**answer, "body": {**content, "result": result}}
