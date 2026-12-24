# Decision log

Short notes on why things are the way they are.

## 1. No `langchain-mcp-adapters` (milestone 0)
Its current release (0.3.2) supports only `mcp` 1.x, while FastMCP 4 needs `mcp` 2.x. Installed together, uv fell back to 0.3.1, which crashed on import. We use FastMCP's own client and a small bridge to LangChain tools instead of pinning old versions.

## 2. Approval is its own graph step (milestone 0)
LangGraph re-runs a paused step from its beginning when it resumes. The pause therefore sits alone in one step, and applying the fix is a separate step after it. The spike confirmed that a run survives a restart while paused and applies once.

## 3. Every order has its own luck (milestone 1)
Each random draw is tied to the seed, period, order and purpose. Changing a rule can't shift the luck of unrelated orders, so a before/after difference comes only from the fix. The cost: approvers have no shared queue, so moving work to someone does not slow them down. Fix effects are therefore a best case, and the README must say so.

## 4. Mining reads only the event log (milestone 2)
The mining code gets the same object-centric log any real system could export, never the simulator's internals. A test fails if agent-facing code imports the planted problems.

## 5. Small groups are marked, not hidden (milestone 2)
In a clean log, a 2-of-20 group shows a 10% rate against an average of 1%. Groups under 20 orders are flagged and ranked last. Slightly larger ones can still mislead, which is what the clean scenarios test.

## 6. A planted cause must have one right answer (milestone 2)
Scenario s03 first blamed "Approver D on high-value orders", but D only handles high-value orders, so "Approver D" alone was equally right. A test now checks that every part of a cause is needed.
