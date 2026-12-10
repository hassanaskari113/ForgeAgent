from fastmcp import FastMCP

mcp = FastMCP("forgeagent")


@mcp.tool()
def ping(text: str = "hello") -> dict:
    """Echo the text back. Only used to test the plumbing."""
    return {"echo": text}


if __name__ == "__main__":
    mcp.run()  # stdio is the default transport
