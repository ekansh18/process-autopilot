"""What a person counts as a problem in their own log, turned into one yes or no per case."""

from typing import Annotated, Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from autopilot.mining.logs import ACTIVITY, CASE, TIME

Step = Annotated[str, Field(min_length=1, max_length=300)]


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StepCheck(_Strict):
    """About one step: it never happens, it happens at all, or it happens more than once."""

    kind: Literal["missing", "present", "repeated"]
    step: Step

    def title(self) -> str:
        what = {
            "missing": "never happened",
            "present": "happened",
            "repeated": "happened more than once",
        }
        return f"“{self.step}” {what[self.kind]}"

    def steps(self) -> tuple[str, ...]:
        return (self.step,)


class OrderCheck(_Strict):
    """`step` happened although `needs` had not happened before it. Some steps can be done by one
    of two people, so `or_needs` can name a second step that is just as good."""

    kind: Literal["skipped"]
    step: Step
    needs: Step
    or_needs: Step | None = None

    def title(self) -> str:
        other = f" or “{self.or_needs}”" if self.or_needs else ""
        return f"“{self.step}” without “{self.needs}”{other} before it"

    def steps(self) -> tuple[str, ...]:
        return (self.step, self.needs, *([self.or_needs] if self.or_needs else []))


class WaitCheck(_Strict):
    """From the first `start` to the first `end` after it. Cases that never get there don't count."""

    kind: Literal["slow"]
    start: Step
    end: Step
    days: float = Field(gt=0, le=36_500, allow_inf_nan=False)

    def title(self) -> str:
        unit = "day" if self.days == 1 else "days"
        return f"More than {self.days:g} {unit} from “{self.start}” to “{self.end}”"

    def steps(self) -> tuple[str, ...]:
        return self.start, self.end


Check = Annotated[StepCheck | OrderCheck | WaitCheck, Field(discriminator="kind")]


def affected(events: pd.DataFrame, check: Check) -> set[str]:
    """The cases that have the problem. Events are sorted by case and time; steps at the same
    moment keep the order they have in the file."""
    known = set(events[ACTIVITY])
    for step in check.steps():
        if step not in known:
            raise ValueError(f"There is no step called {step!r} in this log.")
    if len(set(check.steps())) < len(check.steps()):
        raise ValueError("Choose different steps.")

    def of(step: str) -> pd.DataFrame:
        return events[events[ACTIVITY] == step]

    if isinstance(check, StepCheck):
        cases = of(check.step)[CASE]
        if check.kind == "missing":
            return set(events[CASE]) - set(cases)
        return set(cases[cases.duplicated()] if check.kind == "repeated" else cases)

    position = pd.Series(range(len(events)), index=events.index)
    if isinstance(check, OrderCheck):
        first = position[of(check.step).index].groupby(of(check.step)[CASE]).first()
        enough = events[events[ACTIVITY].isin(check.steps()[1:])]
        needed = position[enough.index].groupby(enough[CASE]).first()
        before = needed.reindex(first.index)
        return set(first.index[~(before < first)])

    begun = of(check.start).drop_duplicates(CASE)
    begun = pd.DataFrame({"begun_at": position[begun.index], "from": begun[TIME]}).set_axis(begun[CASE])
    ends = of(check.end)
    ends = ends.assign(at=position[ends.index]).join(begun, on=CASE)
    reached = ends[ends["at"] > ends["begun_at"]].drop_duplicates(CASE)
    waited = reached[TIME] - reached["from"]
    return set(reached.loc[waited > pd.Timedelta(days=check.days), CASE])
