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
Twelve scenarios are only for the published score. Tests check that each has one right answer. The agents were frozen before their single run on them, and ten harder ones were added first. See `results.md`.

## 12. RWTH's KI:connect instead of OpenRouter (milestone 4)
The design named OpenRouter. We use KI:connect, which speaks the same OpenAI-style format, through a small client built on `httpx` (already installed). The key can only be sent to addresses fixed in the code, so a typo in `.env` can't leak it to another service.

## 13. Why harder scenarios (milestone 4)
Fixed rules solved every basic scenario, so those alone can't justify a language model. The 15 harder ones (5 practice, 10 held back) test what an analyst does beyond statistics: tell a rule that was broken from an exception that was agreed, not be fooled by excuses or by notes that give orders, and not chase the loudest number. They were committed before any AI had run on them (commit "feat: add 15 harder scenarios with invoice notes, before any AI run on them"). The full list is in `scenarios.md`.

## 14. The baseline without AI was made stronger, not weaker (milestone 4)
The rules used to look only at the most frequent problem. They now check all three, because an obvious improvement should go into the baseline before comparing against it. On the practice set they get 8 of 8 basic and 3 of 5 hard. Both misses are agreed patterns, which can only be recognised by reading notes.

## 15. Notes must be read before blaming or excusing anyone (milestone 4)
Code refuses a conclusion about a group until the notes of exactly that group have been read. "Allowed" is only accepted if it cites notes. Whether a note really shows an agreement is a question of meaning, so that part is left to the investigator and the critic.

## 16. The scored agents are locked by fingerprints (milestone 5)
Uploaded logs needed changes to the tools and prompts the agents use. A test compares every request sent to the model with the version that was scored, so the published result still describes this code. Uploaded logs get their own wording.

## 17. Agents explain uploaded logs, but change nothing (milestone 5)
A fix is only worth proposing if it can be tested first. The simulator can test one, a file can't. So a run on an uploaded log ends with the explanation.

## 18. The dashboard replays recorded runs (milestone 6)
A visitor should not need a key or have to wait. The page shows the real runs from the final evaluation and stops at the approval. What happens after it is computed by the ERP code and stored with the recording. The run with the wrong answer is one of the five listed first.

## 19. No login, but closed to other websites (milestone 5)
The server listens only on the user's own computer. Without more, any website open in the same browser could still send it requests, for example to start runs that use up the AI quota. It therefore refuses requests that come from another website or use another host name.

## 20. Other AI services need a switch (milestone 5)
By default the key can only be sent to two addresses, both free. To use another service, which may cost money, a user has to allow it with a second setting. A mistyped address alone can't send the key away.

## 21. Rules cost something (milestone 7)
A rule used to have no drawback in the simulator, so the broadest rule always won and there was nothing to weigh up. Now some receipts are entered late, some correct invoices are held for a check, and an approver with over 25% more work falls behind. The effects appear only when a person or the repair agent tests rules. A test compares all 35 logs with fingerprints taken before the change, so the scored runs still describe this code.

## 22. Rules are applied in one place (milestone 7)
The agents' suggestion used to have its own approval box, next to nothing to compare it with. It now opens "Test a rule", where it stands beside the user's own tests and the same approval applies to both.

## 23. A second step can be named in a check (milestone 7)
On the travel expense logs, a check that knew only one of two possible approvers blamed the wrong trips. "B never happens before A" now accepts a second step that is just as good.

## 24. Names with digits are not figures (milestone 7)
The number check refused correct findings about "project 426" or the year 2018. Names from the log, and limits in a person's own check, are now left out before numbers are compared. The recorded findings give the same result as before.

## 25. Rare values are grouped (milestone 7)
Real logs have attributes with hundreds of values, most of them seen a few times. Those are put together as "(rare values)", so that larger groups stay comparable.

## 26. The repair agent is a separate loop (milestone 7)
The scored agents had to stay as they were, so finding rules got its own graph, instructions and tool. Its 16 held-back cases were committed before any AI ran on them, and fingerprints lock the version that was scored.

## 27. Search first, agent second (milestone 7)
With the limits understood, plain search was as good as the repair agent: 15 of 16 each. It takes seconds and always gives the same answer, so it is the first button. The agent stays for its explanation and for people who want to argue with a proposal by comment.

## 28. The critic stays (milestone 7)
It had agreed in every scored run, so its use was in doubt. Shown 20 wrong findings on purpose, it objected to 16, and to none of 10 right ones. The bar was at least 10 and at most 1.
