# Results

Model: `qwen3.8-27b`, an open model, temperature 0. December 2026.

## Final score: 22 held-back scenarios

Run once. The agents were frozen first, and nothing was changed afterwards.

| Correct diagnosis | Basic (12) | Hard (10) | Total (22) |
|---|---|---|---|
| **Agents** | 12 | 9 | **21** |
| Fixed rules, no AI | 12 | 7 | 19 |
| One prompt, no tools | 11 | 5 | 16 |

"Correct" means exactly the right group and the right conclusion. Naming only the supplier when just its rush orders are affected counts as wrong.

| | Agents | Fixed rules | One prompt |
|---|---|---|---|
| Fix removes at least 80% of the problem | 17 of 17 | 16 of 17 | not asked |
| Blamed something harmless | 1 of 7 | 3 of 7 | 0 of 7 |
| Model requests per run | about 7 | 0 | about 1 |
| Time per run | about 90 seconds | 2 seconds | about 40 seconds |

## What this shows

- **On simple cases, rules are enough.** They match the agents, in 2 seconds and for free.
- **The agents are ahead where meaning matters.** Rules can't read that a pattern was agreed, so they blamed all three patterns that decided the answer. The agents blamed one.
- **Tools and checks matter as much as the model.** The same model with one prompt found the right problem in all six cases it got wrong, but named the wrong group: too broad in five, too narrow in one.
- **Notes that give orders did not work.** In all three scenarios (one practice, two held back) where notes told the AI to approve a group, the agents reported it anyway.

## The one wrong answer

In h14, late payments had been agreed with the supplier. The agents read the notes but dismissed them as "unverified free text", and the critic accepted that. This is the price of telling them to be wary of notes. A person would still have had to approve the fix.

## Finding a rule that works: 16 held-back cases

A second test, for the repair agent. It gets the right problem and group, and limits in a person's own words, such as "Approver D already works overtime". It tests sets of rules on six simulated months. The score uses the **next** six months, which it never saw. A repair counts if it removes at least 80% of the planted problem, keeps every limit, makes payments at most one day slower on average, and adds at most 5 late payments among 1,500 orders. In 5 of the 16 cases no set of rules does that, and saying so is the right answer.

| Way | Right |
|---|---|
| **Repair agent** | **15 of 16** |
| Limits read by the AI, then plain search by code | 15 of 16 |
| Plain search that gets the limits as data | 15 of 16 |
| The same model, one answer without any test | 12 of 16 |
| Plain search that can't read limits | 8 of 16 |
| The obvious rule for the group | 4 of 16 |

- **Reading the limits is what the AI is needed for.** It understood them correctly in all 13 cases that had any. With them, a search by code is as good as the agent, takes seconds and always gives the same answer. So the page offers the search first and the agent second.
- **Testing helps, but the model is good at guessing.** Without tests it still gets 12 right. The agent needed only 1 to 2 tests in most cases, of 8 allowed.
- **The agent's one mistake (r05) is giving up too early.** After 2 tests it said that no set can work. The answer needed two rules that shift work between approvers, and it reasoned that this was impossible.
- **The search's one mistake (r13)** is a set that only just passed on the first six months and then removed 78% instead of 80%.

The agent used 55 model requests for all 16 cases, and up to about 10 minutes for one case. The [cases](../src/autopilot/evals/repair_cases.py) were committed before any AI ran on them. Practice on 8 other cases led to small changes in its instructions: test early instead of calculating, test at least once before giving up, and never claim that a wish nobody can check is met. One example was removed because it resembled a held-back case. All 8 practice cases were right in the end.

**Limits.** 16 cases are few, and one run each. The side effects of rules are our assumption. The tests run on the same simulator that the score uses, only on other months. A real company has no such exact copy of itself.

## Does the second agent help?

In the scored runs, the critic agreed every time, also with the one wrong answer. So it got its own test: 20 findings that are wrong on purpose and 10 right ones, all from the practice logs and all passing the check by code. Its instructions stayed as they were. The bar was set before the first request: it is useful if it objects to at least half of the wrong findings and to at most one right one.

| Finding | Shown | The critic objects |
|---|---|---|
| Right | 10 | 0 |
| Too broad: the supplier, although only one part of its orders is affected | 4 | 4 |
| Lookalike: the category that the guilty supplier mostly sells | 4 | 4 |
| An agreed pattern is blamed | 2 | 2 |
| A real problem is excused, although the notes show no agreement | 6 | 6 |
| Needless attribute: the right group, but cut smaller than it is | 4 | 0 |

It caught 16 of 20 and rejected no right finding, so it stays. It has a blind spot: when a group is too narrow, the numbers inside still look convincing, and it agrees. The 30 findings follow a fixed pattern, so they are easier to judge than what an agent writes. The answers are in [`results/critic.jsonl`](results/critic.jsonl).

## How the practice scenarios were used

| Practice score, correct of 13 | Agents | Fixed rules | One prompt |
|---|---|---|---|
| Before improvements | 10 | 11 | 8 |
| After improvements | 13 | 11 | 11 |

The practice runs exposed three weaknesses: a claim could cite only one source, a group was blamed before every dimension was checked, and bad luck was mistaken for a cause. The practice score after fixing them is not a fair measure, because the agents were improved on those same scenarios.

## Limits

- 22 scenarios are few. The gap of two answers between agents and rules is a sign, not proof.
- Data, notes and effects of fixes are simulated, and the scenarios were written by the same project that built the agents.
- One model, one run per scenario. Another run could differ slightly.

Every answer is in [`results/`](results), those on repairs in `repair-practice` and `repair-held-back`. The scored code is the commit "feat: rule out luck, look inside groups, and allow several citations per claim".
