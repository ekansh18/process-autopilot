# Test on real data: BPI Challenge 2020

Everything else in this project runs on simulated data. This page is about what happened when the app met real event logs for the first time: what it found, what it got wrong, and what had to be repaired.

Real data has no known right answers. So this shows whether the app is useful, not how accurate it is.

## The data

Travel expenses of a Dutch university (TU/e), 2017 and 2018, published for the BPI Challenge 2020. Five logs, 33,000 cases, 270,000 events. 2017 was a pilot year with two departments and a slightly different process.

The logs are not part of this repository. To repeat the test, download them from [4TU.ResearchData](https://doi.org/10.4121/uuid:52fb97d4-4588-43c9-9d04-3604d4613b51).

> van Dongen, Boudewijn (2020): BPI Challenge 2020. Version 1. 4TU.ResearchData. Collection. https://doi.org/10.4121/uuid:52fb97d4-4588-43c9-9d04-3604d4613b51. Licence of the logs: [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).

## How the test was done

1. Read only the challenge's description of the process.
2. Drew two BPMN models from that description, not from the data: [domestic](real-data/domestic.bpmn) and [international](real-data/international.bpmn) declarations.
3. Set checks that follow from the description, for example "no trip without an approved permit".
4. Let the fixed rules search for groups that stand out, and ran the AI agents three times.
5. **Wrote down and committed the findings below before reading any published analysis of these logs.**

## Findings

| Question | Answer | Where it is concentrated |
|---|---|---|
| Do trips start before the permit has its final approval? | 1,578 of 6,449 international trips (24%). 1,130 of them were approved afterwards, 448 never | Budget 425 in unit 65454: 98%, against 19% elsewhere |
| Are there declarations without any permit? | 438 of 6,449 (7%) | All of them on project 426 in unit 65454 |
| Is anything paid without final approval? | International declarations: none. Domestic: 2 of 10,500. Requests for payment: 40 of 6,886 | - |
| Does it take more than 14 days from first submission to payment? | Domestic 19%, international 33%, requests for payment 24% | International: amounts over 820 in 2018, 45% against 29% elsewhere |
| How many are rejected by the administration? | Domestic 8%, international 20%, requests for payment 11% | Requests without a project in 2018: 86%, against 6% elsewhere |
| Is a request for payment never paid? | 579 of 6,886 (8%) | All 496 requests without a project |
| Is a trip declared later than two months after it ended? | 309 of 6,449 (5%) | Unit 65458 in 2017: 11%, against 4% elsewhere |
| Does the process follow the description? | Domestic 2018: 88% of cases. 2017: almost none | 2017 had no approval step by the administration |

Trip dates are estimates that employees entered with the permit. The log doesn't hold the real dates, so "before the trip" means before the planned start.

**What an analyst could take to a meeting**

- **A missing project is the best sign that a request for payment will fail.** None of the 496 requests without a project was paid. A required field in the form could prevent most of these.
- **Budget 425 and project 426 look like placeholders for "no permit".** That would explain why nearly all trips there started without approval. Someone who knows the system has to confirm it.
- **A rejection is expensive.** International declarations with a rejection take a median of 16 days until payment, those without 9.

## Compared with published reports

Read only after the findings above were committed: the reports by [DFKI and Saarland University](https://icpmconference.org/2020/wp-content/uploads/sites/4/2020/10/ICPM_2020_paper_99.pdf) (A), [Pontificia Universidad Católica de Chile](https://icpmconference.org/2020/wp-content/uploads/sites/4/2020/10/ICPM_2020_paper_142.pdf) (B) and [Sberbank](https://icpmconference.org/2020/wp-content/uploads/sites/4/2020/10/ICPM_2020_paper_100.pdf) (C). I looked up the parts on the same questions. The [winning report](https://icpmconference.org/2020/awards/) could not be found online.

| Topic | This test | Reports |
|---|---|---|
| Domestic declarations paid without approval | 2 | 2 (A) |
| Declared more than two months after the trip | 309 | 308 (A) |
| Trips without a permit | 448 never approved, nearly all in unit 65454 | Unit 65454 skipped the permit 448 times (B). 449 share one permit that "could be a dummy" (A) |
| 2017 and 2018 differ | No approval by the administration in 2017 | A pre-approver did that step in 2017 (A) |
| What slows declarations down | Higher amounts and rejections | The same (A, B) |

**Missed by this test**

- **Automatic approvals.** In 696 cases the administration approved within 5 seconds of submission, probably by the system (A).
- **Claims that may have been filed twice.** 62 requests for payment have the same amount as a travel declaration and were paid within five days of it (A). The app can't compare across logs.
- **The cost of an extra approver.** Domestic declarations that also go to the budget owner need 67 hours on average for approval instead of 21 (C).
- **Small groups.** Unit 65480 declares late most often: 5 of 9 cases. The app ignores groups below 20 cases on purpose, because they can look bad by chance.

**Not found in the parts I read:** that requests without a project are never paid, and that small trips start before approval most often.

The reports don't always agree either. C reports double payments, A finds no solid evidence for any.

## A first answer that was wrong

My first check asked for the supervisor's final approval before a trip. The app then pointed at expensive trips in two units: 60% and 51% "without approval".

But permits can also get their final approval from the director. The check could not say "one or the other". With both allowed, the picture turns around: in the permit log, trips with a **small** budget in 2018 start early most often (31%, against 14% elsewhere).

The search did its job. The question was wrong, and the numbers looked convincing anyway. A check now accepts two steps that are equally good.

## The AI agents

| Question | Agents | Fixed rules |
|---|---|---|
| Trip before approval | Project 426: 450 of 464 cases | Budget 425 in unit 65454, nearly the same cases |
| Rejected requests for payment | No project, 2018: 374 of 433 | The same group |
| More than 14 days until payment | No single cause | Three groups, each only moderately worse |

On these logs the agents found **nothing the rules had not found**. The logs have no notes to read, which is where the agents helped on simulated data.

Two of the three runs ended without a result, because the number check wrongly refused them (see below). Their findings pass the repaired check. The runs were not repeated.

## What broke, and was repaired

| Problem | Why simulated data never showed it |
|---|---|
| **The number check refused correct answers.** It read "project 426" or "2018" as invented figures | Names in the simulated company have no digits |
| A group was listed as standing out although all other cases were worse | One cause per problem, so groups never overlapped |
| Several columns with the same amounts used up most of the places for comparison | No repeated columns |
| Budgets and projects were left out because they have more than 50 values. Rare values are now put together | At most 8 values |
| Years could not be compared | The simulated log covers six months |
| A check could name only one approver | One approver per step |
| Two zipped logs in the same folder could be mixed up. The server was not affected | Only one log at a time |

The repaired number check gives the same result as before on every recorded finding from the simulated company, so the published score does not change.

## What the app could not answer

- **Double payments across cases.** The app looks at one case at a time. No case in the four logs of single requests was paid twice.
- **Who submitted a declaration**, the traveller or someone else. The log only names roles.
- **How long each step takes.** The process map shows median waits, but there is no overview of typical durations by group.
- **Automatic forwarding after 7 days.** The log does not mark it.
