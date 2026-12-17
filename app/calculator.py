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

#Tristan Hoskins 2026
from __future__ import annotations

from dataclasses import dataclass, field #decorator & customise all atrributes
#base class for all assessments
from enum import Enum

#Mark allocations
MODULE_PASS_MARK = 50.0
SUPP_PASS_MARK = 50.0 #supp always needs 50%
DEFAULT_DISTINCTION_MARK = 75.0
PASS_MARK_OPTIONS = (40.0, 50.0)  #these options are shown to the student

# If the average needed on the remaining assessments is above these,the module is flagged.
AT_RISK_ABOVE = 60.0 #needing more than 60% on the remaining assessments is a warning sign
IN_DANGER_ABOVE = 75.0 #needing more than 75% on the remaining assessments is a danger sign


class AssessmentType(str, Enum):
    """clickable options a student picks when adding module information"""
    TEST = "test"
    ASSIGNMENT = "assignment"
    PROJECT = "project"
    PRACTICAL = "practical"
    PRESENTATION = "presentation"
    EXAM = "exam"
    SUPP_EXAM = "supp_exam" # created by take_supp(), not picked by hand


# pre-selected suggestion for the form: the student can always switch it.
#dict maps a key to a value, in this case the assessment type to the default pass mark
DEFAULT_PASS_MARK_BY_TYPE = {
    AssessmentType.TEST: 50.0,
    AssessmentType.ASSIGNMENT: 50.0,
    AssessmentType.PROJECT: 50.0,
    AssessmentType.PRACTICAL: 50.0,
    AssessmentType.PRESENTATION: 50.0,
    AssessmentType.EXAM: 40.0,
    AssessmentType.SUPP_EXAM: SUPP_PASS_MARK,
}

#defines the function that returns the options(dictionary) for the form
def form_options() -> dict:
    """Everything the 'add assessment' form needs to show as clickable choices."""

    #builds a list of assessment types that are not SUPP_EXAM
    manual = [t for t in AssessmentType if t is not AssessmentType.SUPP_EXAM]
    return {
        #t.value gets the string value of the enum member
        "assessment_types": [t.value for t in manual],

        #list turns the tuple PASS_MARK_OPTIONS into a list for the form
        "pass_mark_options": list(PASS_MARK_OPTIONS),

        #creates a dictionary mapping assessment type to its default pass mark
        "default_pass_mark": {t.value: DEFAULT_PASS_MARK_BY_TYPE[t] for t in manual},

        "module_pass_mark": MODULE_PASS_MARK,
        "supp_pass_mark": SUPP_PASS_MARK,
    }

class Status(str, Enum):
    #The frontend turns each one into a colour/label.
    NOT_STARTED = "not started"
    SECURED_DISTINCTION = "secured distinction"
    SECURED_PASS = "secured pass"
    ON_TRACK = "on track"
    AT_RISK = "at risk"
    IN_DANGER = "in danger"
    ON_SUPP = "on supp"
    FAILED_EXAM = "failed_exam"
    CANNOT_PASS = "cannot_pass"

class TargetStatus(str, Enum):
    # Result of asking "can the student reach this target mark?"
    SECURED = "secured"
    ACHIEVABLE = "achievable"
    NOT_ACHIEVABLE = "not_achievable"

@dataclass
class Assessment:
    # One piece of assessed work: a test, project, exam, etc.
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
def passed(self) -> bool | None:
        """True/False once a mark is in, None while still to come."""
        if self.mark is None:
            return None
        return self.mark >= self.pass_mark

def _check_mark(mark: float) -> None:
    if not 0 <= mark <= 100:
        raise ValueError("mark must be between 0 and 100")


@dataclass
class Module:
    name: str
    assessments: list[Assessment] = field(default_factory=list)
    distinction_mark: float = DEFAULT_DISTINCTION_MARK

    @property
    def pass_mark(self) -> float:
        return MODULE_PASS_MARK

    #weights
    @property
    def active(self) -> list[Assessment]:
        """Assessments that count (cancelled exams are kept for history only)."""
        return [a for a in self.assessments if not a.cancelled]

    @property
    def total_weight(self) -> float:
        return sum(a.weight for a in self.active)

    @property
    def weights_valid(self) -> bool:
        return abs(self.total_weight - 100) < 1e-9

    @property
    def completed(self) -> list[Assessment]:
        return [a for a in self.active if a.mark is not None]

    @property
    def remaining(self) -> list[Assessment]:
        return [a for a in self.active if a.mark is None]

    @property
    def completed_weight(self) -> float:
        return sum(a.weight for a in self.completed)

    @property
    def remaining_weight(self) -> float:
        return sum(a.weight for a in self.remaining)

    #marks are %
    @property
    def earned(self) -> float:
        """Marks banked so far, as a % of the whole module."""
        total = self.total_weight
        if total == 0:
            return 0.0
        points = sum(a.weight * a.mark / 100 for a in self.completed)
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
        points = sum(a.weight * a.mark / 100 for a in self.completed)
        return round(points / self.completed_weight * 100, 1)

    def _find(self, name: str) -> Assessment:
        for a in self.active:
            if a.name.lower() == name.lower():
                return a
        raise KeyError(f"No assessment called {name!r} in {self.name}")

    def set_mark(self, name: str, mark: float) -> None:
        """Add or update the mark for an assessment."""
        _check_mark(mark)
        self._find(name).mark = mark


#supplementary exam handling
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
    exam = module._find(exam_name)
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
    exam = module._find(exam_name)
    if exam not in failed_exams_awaiting_supp(module):
        raise ValueError("Only a failed exam can be declined for a supplementary exam")
    exam.supp_declined = True

#status and targets
dataclass(frozen=True)
class TargetResult:
    status: TargetStatus
    required: float | None  # avg % needed on remaining work


def required_for(module: Module, target: float) -> TargetResult:
    """What average % is needed on the remaining work to reach `target`?"""

    #A remaining must-pass assessment (the exam, or the supp) sets a floor: even
    #if the marks banked already cover the target, that part still has to reach
    #its own pass mark. With several must-pass parts left this is an approximation.
    
    remaining = module.remaining
    floor = max((a.pass_mark for a in remaining if a.must_pass), default=0.0)
    needed = target - module.earned

    if needed <= 0 and floor == 0:
        return TargetResult(TargetStatus.SECURED, 0.0)
    if not remaining or module.remaining_share == 0:
        return TargetResult(TargetStatus.NOT_ACHIEVABLE, None)

    required = max(needed / module.remaining_share * 100, floor)
    if required > 100 + 1e-9:
        return TargetResult(TargetStatus.NOT_ACHIEVABLE, None)
    return TargetResult(TargetStatus.ACHIEVABLE, round(required, 1))


def module_status(module: Module) -> Status:
    failed = [a for a in module.completed if a.must_pass and a.passed is False]
    awaiting_ids = {id(a) for a in failed_exams_awaiting_supp(module)}

    if any(id(a) not in awaiting_ids for a in failed):
        return Status.CANNOT_PASS # failed supp, declined supp, other must-pass
    if awaiting_ids:
        return Status.FAILED_EXAM # supp decision still to be made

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
    if pass_r.required <= AT_RISK_ABOVE:
        return Status.ON_TRACK
    if pass_r.required <= IN_DANGER_ABOVE:
        return Status.AT_RISK
    return Status.IN_DANGER


@dataclass
class ModuleSummary:
    name: str
    status: Status
    current_average: float | None
    earned: float                    # % of module banked
    remaining_share: float           # % of module still to come
    pass_target: TargetResult
    distinction_target: TargetResult
    final_stage: bool                # exactly one assessment left (e.g. exam)
    final_assessment: str | None
    weights_valid: bool
    message: str
    warnings: list[str]
    supp_options: list[str]          # failed exams to ask "taking a supp?" about
    emphasis: str | None             # bold call-out for the UI (supp: get 50%)
