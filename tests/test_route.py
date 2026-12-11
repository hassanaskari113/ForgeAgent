from langchain_core.messages import AIMessage
from graph import route_agent


def _msg(name):
    return {
        "messages": [
            AIMessage(content="", tool_calls=[{"name": name, "args": {}, "id": "1"}])
        ]
    }


def test_routes():
    assert route_agent(_msg("request_new_tool")) == "forge"
    assert route_agent(_msg("list_files")) == "tools"
    assert route_agent({"messages": [AIMessage(content="hi")]}) == "end"
