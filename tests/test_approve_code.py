import graph


def test_route_approve_code():
    assert graph.route_approve_code({"code_approved": True}) == "yes"
    assert graph.route_approve_code({"code_approved": False}) == "no"
    assert graph.route_approve_code({"code_approved": None, "attempt": 1}) == "note"
    assert graph.route_approve_code({"code_approved": None, "attempt": 3}) == "no"
