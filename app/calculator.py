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

def form_options() -> dict:
    """Everything the 'add assessment' form needs to show as clickable choices."""
    manual = [t for t in AssessmentType if t is not AssessmentType.SUPP_EXAM]
    return {
        "assessment_types": [t.value for t in manual],
        "pass_mark_options": list(PASS_MARK_OPTIONS),
        "default_pass_mark": {t.value: DEFAULT_PASS_MARK_BY_TYPE[t] for t in manual},
        "module_pass_mark": MODULE_PASS_MARK,
        "supp_pass_mark": SUPP_PASS_MARK,
    }