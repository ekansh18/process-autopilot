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

## 7. Two locks on every fix (milestone 3)
The agent loop pauses for a person, and the ERP separately refuses any change without an approval carrying that change's exact fingerprint. A bug in the loop alone can't get a fix applied.

## 8. Claims are checked by code first, then by a critic (milestone 3)
Code checks that every number an agent states appears in the answer it cites, and that a comparison shows exactly the group it blames. This proves a number exists in that answer, not that it describes the right group, so a second agent reviews the meaning.

## 9. A lasting disagreement goes to the person (milestone 3)
The critic can send a finding back once. If it still disagrees, the run continues and the person sees the objection next to the proposal, instead of two agents arguing on a limited daily quota.

## 10. A baseline without AI (milestone 4)
Fixed rules that compare every pair of dimensions and pick the most unusual group get 8 of 8 development scenarios right. So on these scenarios a language model can match simple rules at finding the cause, but not beat them. We report this baseline next to the agents, and do not adjust scenarios to make the AI look better.

## 11. Held-back scenarios (milestone 4)
Twelve scenarios are only for the published score. Tests check that each has one right answer, but no system has been run on them. Once agents have run on them, prompts and limits stay as they are.

## 12. RWTH's KI:connect instead of OpenRouter (milestone 4)
The design named OpenRouter. We use KI:connect, which speaks the same OpenAI-style format, through a small client built on `httpx` (already installed). The key can only be sent to addresses fixed in the code, so a typo in `.env` can't leak it to another service.
