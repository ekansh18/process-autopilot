# Decision log

Short notes on why things are the way they are.

## 1. No `langchain-mcp-adapters` (milestone 0)
Its current release (0.3.2) supports only `mcp` 1.x, while FastMCP 4 needs `mcp` 2.x. Installed together, uv fell back to 0.3.1, which crashed on import. We use FastMCP's own client and a small bridge to LangChain tools instead of pinning old versions.

## 2. Approval is its own graph step (milestone 0)
LangGraph re-runs a paused step from its beginning when it resumes. The pause therefore sits alone in one step, and applying the fix is a separate step after it. The spike confirmed that a run survives a restart while paused and applies once.
