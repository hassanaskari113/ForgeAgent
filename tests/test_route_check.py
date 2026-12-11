import graph


def test_route_check():
    assert graph.route_check({"last_error": ""}) == "ok"
    assert graph.route_check({"last_error": "x", "attempt": 2}) == "retry"
    assert graph.route_check({"last_error": "x", "attempt": 3}) == "give_up"
