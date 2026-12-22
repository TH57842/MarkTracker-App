"""Calculation engine for the uni mark tracker.
Rules modelled here:
- The module needs an overall mark of MODULE_PASS_MARK (50%) to pass.
- Every assessment has its own pass mark, chosen by the student from 40 or 50
    (tests/projects are pre-selected as 50, exams as 40).
- An assessment with `must_pass=True` has to reach its own pass mark or
    the module is failed, whatever the overall mark is (exams default to this).
- Failing an exam is an automatic fail (status FAILED_EXAM). The student is
    then asked if they are taking a supplementary exam:
      - yes -> take_supp(): the failed exam is cancelled and replaced by a
               supp exam with the same weight that ALWAYS needs 50%.
      - no  -> decline_supp(): the module is failed (status CANNOT_PASS).
    There is no second supp: failing the supp is final."""

# Tristan Hoskins 2026
from __future__ import annotations

from dataclasses import dataclass, field  # decorator & customise all attributes
# base class for all assessments
from enum import Enum
from typing import Any

# Mark allocations
MODULE_PASS_MARK = 50.0
SUPP_PASS_MARK = 50.0  # supp always needs 50%
DEFAULT_DISTINCTION_MARK = 75.0
PASS_MARK_OPTIONS = (40.0, 50.0)  # these options are shown to the student

# If the average needed on the remaining assessments is above these, the module is flagged.
AT_RISK_ABOVE = 60.0  # needing more than 60% on the remaining assessments is a warning sign
IN_DANGER_ABOVE = 75.0  # needing more than 75% on the remaining assessments is a danger sign


class AssessmentType(str, Enum):
    """clickable options a student picks when adding module information"""
    TEST = "test"
    ASSIGNMENT = "assignment"
    PROJECT = "project"
    PRACTICAL = "practical"
    PRESENTATION = "presentation"
    EXAM = "exam"
    SUPP_EXAM = "supp_exam"  # created by take_supp(), not picked by hand


# pre-selected suggestion for the form: the student can always switch it.
# dict maps a key to a value, in this case the assessment type to the default pass mark
DEFAULT_PASS_MARK_BY_TYPE = {
    AssessmentType.TEST: 50.0,
    AssessmentType.ASSIGNMENT: 50.0,
    AssessmentType.PROJECT: 50.0,
    AssessmentType.PRACTICAL: 50.0,
    AssessmentType.PRESENTATION: 50.0,
    AssessmentType.EXAM: 40.0,
    AssessmentType.SUPP_EXAM: SUPP_PASS_MARK,
}


# defines the function that returns the options (dictionary) for the form
def form_options() -> dict[str, Any]:
    """Everything the 'add assessment' form needs to show as clickable choices."""

    # builds a list of assessment types that are not SUPP_EXAM
    manual = [t for t in AssessmentType if t is not AssessmentType.SUPP_EXAM]
    return {
        # t.value gets the string value of the enum member
        "assessment_types": [t.value for t in manual],

        # list turns the tuple PASS_MARK_OPTIONS into a list for the form
        "pass_mark_options": list(PASS_MARK_OPTIONS),

        # creates a dictionary mapping assessment type to its default pass mark
        "default_pass_mark": {t.value: DEFAULT_PASS_MARK_BY_TYPE[t] for t in manual},

        "module_pass_mark": MODULE_PASS_MARK,
        "supp_pass_mark": SUPP_PASS_MARK,
    }


class Status(str, Enum):
    """Where a module stands. The frontend turns each one into a colour/label."""
    NOT_STARTED = "not_started"
    SECURED_DISTINCTION = "secured_distinction"
    SECURED_PASS = "secured_pass"
    ON_TRACK = "on_track"
    AT_RISK = "at_risk"
    IN_DANGER = "in_danger"
    ON_SUPP = "on_supp"
    FAILED_EXAM = "failed_exam"
    CANNOT_PASS = "cannot_pass"


class TargetStatus(str, Enum):
    """Result of asking "can the student reach this target mark?" """
    SECURED = "secured"
    ACHIEVABLE = "achievable"
    NOT_ACHIEVABLE = "not_achievable"


@dataclass
class Assessment:
    """One piece of assessed work: a test, project, exam, etc."""
    # Each line below is a FIELD
    # (name, type, weight) must be given when you create an Assessment.
    name: str
    type: AssessmentType
    weight: float
    mark: float | None = None
    pass_mark: float | None = None
    must_pass: bool | None = None
    cancelled: bool = False
    supp_declined: bool = False
    supp_for: str | None = None

    def __post_init__(self) -> None:
        self.type = AssessmentType(self.type)   # accepts "exam" from JSON too
        if not 0 < self.weight <= 100:
            raise ValueError("weight must be between 0 (exclusive) and 100")

        if self.type is AssessmentType.SUPP_EXAM:
            if self.pass_mark not in (None, SUPP_PASS_MARK):
                raise ValueError("A supplementary exam always needs 50% pass mark")
            self.pass_mark = SUPP_PASS_MARK
            self.must_pass = True
        else:
            if self.pass_mark is None:
                self.pass_mark = DEFAULT_PASS_MARK_BY_TYPE[self.type]
            elif self.pass_mark not in PASS_MARK_OPTIONS:
                raise ValueError("pass mark must be 40% or 50%")
            if self.must_pass is None:
                self.must_pass = self.type is AssessmentType.EXAM

        if self.mark is not None:
            _check_mark(self.mark)

    @property
    def points(self) -> float:
        """Weighted marks this assessment contributes (0 until a mark is in)."""
        if self.mark is None:
            return 0.0
        return self.weight * self.mark / 100

    @property
    def passed(self) -> bool | None:
        """True/False once a mark is in, None while still to come."""
        if self.mark is None or self.pass_mark is None:
            return None
        return self.mark >= self.pass_mark


def _check_mark(mark: float) -> None:
    if not 0 <= mark <= 100:
        raise ValueError("mark must be between 0 and 100")


@dataclass
class Module:
    """A university module: a name plus the assessments that make up its mark."""
    name: str
    assessments: list[Assessment] = field(default_factory=list[Assessment])
    distinction_mark: float = DEFAULT_DISTINCTION_MARK

    @property
    def pass_mark(self) -> float:
        """Overall mark needed to pass any module (always 50)."""
        return MODULE_PASS_MARK

    # weights
    @property
    def active(self) -> list[Assessment]:
        """Assessments that count (cancelled exams are kept for history only)."""
        return [a for a in self.assessments if not a.cancelled]

    @property
    def total_weight(self) -> float:
        """Sum of the weights of all active assessments."""
        return sum(a.weight for a in self.active)

    @property
    def weights_valid(self) -> bool:
        """True if the active weights add up to 100."""
        return abs(self.total_weight - 100) < 1e-9

    @property
    def completed(self) -> list[Assessment]:
        """Active assessments that already have a mark."""
        return [a for a in self.active if a.mark is not None]

    @property
    def remaining(self) -> list[Assessment]:
        """Active assessments still waiting for a mark."""
        return [a for a in self.active if a.mark is None]

    @property
    def completed_weight(self) -> float:
        """Total weight of the assessments already marked."""
        return sum(a.weight for a in self.completed)

    @property
    def remaining_weight(self) -> float:
        """Total weight of the assessments still to come."""
        return sum(a.weight for a in self.remaining)

    # marks are %
    @property
    def earned(self) -> float:
        """Marks banked so far, as a % of the whole module."""
        total = self.total_weight
        if total == 0:
            return 0.0
        points = sum(a.points for a in self.completed)
        return points / total * 100

    @property
    def remaining_share(self) -> float:
        """How much of the module is still to be assessed, in %."""
        total = self.total_weight
        return self.remaining_weight / total * 100 if total else 0.0

    @property
    def current_average(self) -> float | None:
        """Average % across completed work only (None if nothing done)."""
        if self.completed_weight == 0:
            return None
        points = sum(a.points for a in self.completed)
        return round(points / self.completed_weight * 100, 1)

    def find(self, name: str) -> Assessment:
        """Return the active assessment with this name (not case-sensitive)."""
        for a in self.active:
            if a.name.lower() == name.lower():
                return a
        raise KeyError(f"No assessment called {name!r} in {self.name}")

    def set_mark(self, name: str, mark: float) -> None:
        """Add or update the mark for an assessment."""
        _check_mark(mark)
        self.find(name).mark = mark


# supplementary exam handling
def failed_exams_awaiting_supp(module: Module) -> list[Assessment]:
    """Failed exams where the student hasn't yet said yes or no to a supp."""
    return [
        a for a in module.completed
        if a.type is AssessmentType.EXAM
        and a.must_pass
        and a.passed is False
        and not a.supp_declined
    ]


def take_supp(module: Module, exam_name: str) -> Assessment:
    """Student says YES to a supp: cancel the failed exam, add the supp."""
    exam = module.find(exam_name)
    if exam not in failed_exams_awaiting_supp(module):
        raise ValueError("Only a failed exam can be replaced by a supplementary exam")
    exam.cancelled = True
    supp = Assessment(
        name=f"Supp {exam.name}",
        type=AssessmentType.SUPP_EXAM,
        weight=exam.weight,
        supp_for=exam.name,
    )
    module.assessments.insert(module.assessments.index(exam) + 1, supp)
    return supp


def decline_supp(module: Module, exam_name: str) -> None:
    """Student says NO to a supp: the failed exam stands and the module is failed."""
    exam = module.find(exam_name)
    if exam not in failed_exams_awaiting_supp(module):
        raise ValueError("Only a failed exam can be declined for a supplementary exam")
    exam.supp_declined = True


# status and targets
@dataclass(frozen=True)
class TargetResult:
    """Can a target be reached, and what average % is needed to reach it?"""
    status: TargetStatus
    required: float | None  # avg % needed on remaining work


def required_for(module: Module, target: float) -> TargetResult:
    """What average % is needed on the remaining work to reach `target`?"""

    # A remaining must-pass assessment (the exam, or the supp) sets a floor: even
    # if the marks banked already cover the target, that part still has to reach
    # its own pass mark. With several must-pass parts left this is an approximation:
    remaining = module.remaining
    floor = max(
        (a.pass_mark for a in remaining if a.must_pass and a.pass_mark is not None),
        default=0.0,
    )
    needed = target - module.earned

    if needed <= 0 and floor == 0:
        return TargetResult(TargetStatus.SECURED, 0.0)
    if not remaining or module.remaining_share == 0:
        return TargetResult(TargetStatus.NOT_ACHIEVABLE, None)

    required = max(needed / module.remaining_share * 100, floor)
    if required > 100 + 1e-9:
        return TargetResult(TargetStatus.NOT_ACHIEVABLE, None)
    return TargetResult(TargetStatus.ACHIEVABLE, round(required, 1))


# module status is a summary of the module's current state.
# It determines whether the student is on track, at risk, in danger,
# or has secured a pass or distinction.
def module_status(module: Module) -> Status:
    """Work out the module's overall status from its marks and supp state."""
    failed = [a for a in module.completed if a.must_pass and a.passed is False]
    awaiting_ids = {id(a) for a in failed_exams_awaiting_supp(module)}

    if any(id(a) not in awaiting_ids for a in failed):
        return Status.CANNOT_PASS  # failed supp, declined supp, other must-pass
    if awaiting_ids:
        return Status.FAILED_EXAM  # supp decision still to be made

    if not module.completed and not any(a.cancelled for a in module.assessments):
        return Status.NOT_STARTED

    pass_r = required_for(module, module.pass_mark)
    if pass_r.status is TargetStatus.NOT_ACHIEVABLE:
        return Status.CANNOT_PASS
    if required_for(module, module.distinction_mark).status is TargetStatus.SECURED:
        return Status.SECURED_DISTINCTION
    if pass_r.status is TargetStatus.SECURED:
        return Status.SECURED_PASS

    if any(a.type is AssessmentType.SUPP_EXAM for a in module.remaining):
        return Status.ON_SUPP
    required = pass_r.required or 0.0  # always a number at this point
    if required <= AT_RISK_ABOVE:
        return Status.ON_TRACK
    if required <= IN_DANGER_ABOVE:
        return Status.AT_RISK
    return Status.IN_DANGER


# module summary
@dataclass
class ModuleSummary:
    """Everything the frontend needs to display one module."""
    name: str
    status: Status
    current_average: float | None
    earned: float
    remaining_share: float
    pass_target: TargetResult
    distinction_target: TargetResult
    final_stage: bool
    final_assessment: str | None
    weights_valid: bool
    message: str
    warnings: list[str]
    supp_options: list[str]
    emphasis: str | None


# turns a TargetResult into a sentence
def _describe(label: str, result: TargetResult, where: str) -> str:
    if result.status is TargetStatus.SECURED:
        return f"{label.capitalize()} secured."
    if result.status is TargetStatus.NOT_ACHIEVABLE:
        return f"A {label} is out of reach."
    return f"You need {result.required:g}% {where} for a {label}."


# summarise a module into a ModuleSummary object, which contains all the information
# the frontend needs to display the module's status and targets.
def summarise(module: Module) -> ModuleSummary:
    """Turn a Module into a ModuleSummary ready for the frontend."""
    status = module_status(module)
    pass_r = required_for(module, module.pass_mark)
    dist_r = required_for(module, module.distinction_mark)

    remaining = module.remaining
    final_stage = len(remaining) == 1
    final_name = remaining[0].name if final_stage else None
    where = f"in the {final_name}" if final_stage else "on average on the remaining work"

    awaiting = failed_exams_awaiting_supp(module)
    emphasis = None

    if status is Status.NOT_STARTED:
        message = "No marks added yet."
    elif status is Status.FAILED_EXAM:
        exam = awaiting[0]
        message = (
            f"You failed the {exam.name} ({exam.mark:g}%, pass mark "
            f"{exam.pass_mark:g}%). Are you taking a supplementary exam?"
        )
        emphasis = f"A supplementary exam always needs at least {SUPP_PASS_MARK:g}% to pass."
    elif status is Status.CANNOT_PASS:
        failed_supps = [
            a for a in module.completed
            if a.type is AssessmentType.SUPP_EXAM and a.passed is False
        ]
        declined = [a for a in module.completed if a.supp_declined and a.passed is False]
        if failed_supps:
            message = (
                f"You did not reach {SUPP_PASS_MARK:g}% in the {failed_supps[0].name}, "
                "so you have failed this module. Speak to your lecturer about your options."
            )
        elif declined:
            message = (
                "You are not taking the supplementary exam, so you have failed this module."
            )
        else:
            message = (
                "You can no longer pass this module. "
                "Speak to your lecturer about your options."
            )
    elif status is Status.SECURED_DISTINCTION:
        message = "Distinction secured."
    else:
        # normal case
        message = f"{_describe('pass', pass_r, where)} {_describe('distinction', dist_r, where)}"
        if status is Status.ON_SUPP:
            supp = next(a for a in remaining if a.type is AssessmentType.SUPP_EXAM)
            if final_stage:
                emphasis = (
                    f"You need at least {pass_r.required:g}% in the {supp.name} to pass "
                    f"this module. Below {SUPP_PASS_MARK:g}% is an automatic fail."
                )
            else:
                emphasis = (
                    f"You must score at least {SUPP_PASS_MARK:g}% in the {supp.name}, "
                    f"whatever your other marks. Below {SUPP_PASS_MARK:g}% is an automatic fail."
                )

    # empty list to hold any warnings about assessments that were completed but not passed
    warnings: list[str] = []
    for a in module.completed:  # checks marked assessments
        if a.passed is False:
            extra = " You must pass this to pass the module." if a.must_pass else ""
            warnings.append(  # adds to end of list
                f"{a.name}: {a.mark:g}% is below its {a.pass_mark:g}% pass mark.{extra}"
            )

    # builds and returns summary object with all the calculated values and messages
    return ModuleSummary(
        name=module.name,
        status=status,
        current_average=module.current_average,
        earned=round(module.earned, 1),
        remaining_share=round(module.remaining_share, 1),
        pass_target=pass_r,
        distinction_target=dist_r,
        final_stage=final_stage,
        final_assessment=final_name,
        weights_valid=module.weights_valid,
        message=message,
        warnings=warnings,
        supp_options=[a.name for a in awaiting],
        emphasis=emphasis,
    )


# Lower number = needs your attention sooner.
_PRIORITY = {
    Status.CANNOT_PASS: 0,
    Status.FAILED_EXAM: 1,
    Status.ON_SUPP: 2,
    Status.IN_DANGER: 3,
    Status.AT_RISK: 4,
    Status.ON_TRACK: 5,
    Status.NOT_STARTED: 6,
    Status.SECURED_PASS: 7,
    Status.SECURED_DISTINCTION: 8,
}


# sorted() orders by the `key`. `lambda s: ...` is a tiny one-line function
# that receives each summary `s`. It returns a pair (priority, -required):
# lowest priority number first; ties broken by the HIGHEST required mark first
# (the minus flips the order). `or 0.0` swaps None for 0 so the minus works.
def rank_modules(modules: list[Module]) -> list[ModuleSummary]:
    """Order modules by how urgently the student should focus on them."""
    summaries = [summarise(m) for m in modules]
    return sorted(
        summaries,
        key=lambda s: (_PRIORITY[s.status], -(s.pass_target.required or 0.0)),
    )


def projected_final(module: Module, remaining_mark: float) -> float:
    """What-if: final module mark if all remaining work scores `remaining_mark`%."""
    _check_mark(remaining_mark)

    # Final = marks already banked + (share still to come x the hypothetical mark).
    return round(module.earned + module.remaining_share * remaining_mark / 100, 1)
