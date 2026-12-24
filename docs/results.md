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

Every answer is in [`results/`](results). The scored code is the commit "feat: rule out luck, look inside groups, and allow several citations per claim".
