"""Unit tests for the calculation engine."""
# pylint: disable=missing-function-docstring
from typing import Any

import pytest

from app.calculator import (
    Assessment, AssessmentType as T, Module, Status, TargetStatus,
    decline_supp, form_options, projected_final, rank_modules, required_for,
    summarise, take_supp,
)


def make(name: str, *parts: tuple[Any, ...], **kwargs: Any) -> Module:
    """parts are (name, type, weight, mark, pass_mark, must_pass) tuples."""
    return Module(name, [Assessment(*p) for p in parts], **kwargs)


# --- defaults and validation ---------------------------------------------
def test_default_pass_marks_and_must_pass_by_type():
    test = Assessment("Test 1", T.TEST, 10)
    exam = Assessment("Exam", T.EXAM, 50)
    assert (test.pass_mark, test.must_pass) == (50.0, False)
    assert (exam.pass_mark, exam.must_pass) == (40.0, True)


def test_pass_mark_can_be_switched_between_40_and_50():
    assert Assessment("Exam", T.EXAM, 50, pass_mark=50).pass_mark == 50.0
    assert Assessment("Test", T.TEST, 10, pass_mark=40).pass_mark == 40.0
    with pytest.raises(ValueError):
        Assessment("Test", T.TEST, 10, pass_mark=45)


def test_type_accepts_string_from_json():
    assert Assessment("Exam", "exam", 50).type is T.EXAM  # type: ignore


def test_invalid_assessment_rejected():
    with pytest.raises(ValueError):
        Assessment("Bad", T.TEST, 0)
    with pytest.raises(ValueError):
        Assessment("Bad", T.TEST, 20, 101)


def test_module_pass_mark_is_always_50():
    assert make("X", ("Test", T.TEST, 100)).pass_mark == 50.0


# --- the maths ------------------------------------------------------------
def test_required_when_nothing_forces_a_floor():
    m = make("Prog", ("Test", T.TEST, 20, 70), ("Project", T.PROJECT, 30, 60),
             ("Exam", T.EXAM, 50, None, 50, False))   # exam not enforced
    # earned = 14 + 18 = 32
    assert required_for(m, 50).required == 36.0
    assert required_for(m, 75).required == 86.0


def test_exam_pass_mark_is_a_floor_on_the_required_mark():
    m = make("Prog", ("Test", T.TEST, 20, 70), ("Project", T.PROJECT, 30, 60),
             ("Exam", T.EXAM, 50))
    # marks alone say 36%, but the exam must reach its own 40% pass mark
    assert required_for(m, 50).required == 40.0
    s = summarise(m)
    assert s.final_stage and s.final_assessment == "Exam"
    assert "40% in the Exam for a pass" in s.message
    assert "86% in the Exam for a distinction" in s.message


def test_exam_pass_mark_of_40_changes_the_floor():
    m = make("Law", ("Test", T.TEST, 50, 90), ("Exam", T.EXAM, 50, None, 40))
    assert required_for(m, 50).required == 40.0   # needed 5/50 = 10%, floor 40
    m2 = make("Law", ("Test", T.TEST, 50, 90), ("Exam", T.EXAM, 50, None, 50))
    assert required_for(m2, 50).required == 50.0


def test_custom_distinction_mark():
    m = make("Eng", ("Test", T.TEST, 50, 60), ("Project", T.PROJECT, 50),
             distinction_mark=70)
    assert required_for(m, m.distinction_mark).required == 80.0


def test_weights_not_summing_to_100_are_normalised():
    m = make("Odd", ("Test", T.TEST, 20, 50), ("Project", T.PROJECT, 20))
    assert not m.weights_valid
    assert required_for(m, 50).required == 50.0


# --- statuses -------------------------------------------------------------
def test_on_track():
    m = make("Prog", ("Test", T.TEST, 20, 70), ("Project", T.PROJECT, 30, 60),
             ("Exam", T.EXAM, 50))
    assert summarise(m).status is Status.ON_TRACK


def test_at_risk_and_test_warning():
    m = make("Maths", ("Test", T.TEST, 30, 30), ("Project", T.PROJECT, 20, 40),
             ("Exam", T.EXAM, 50))
    s = summarise(m)
    assert s.pass_target.required == 66.0
    assert s.status is Status.AT_RISK
    assert s.distinction_target.status is TargetStatus.NOT_ACHIEVABLE
    # test 30% is below its 50% pass mark: a warning, but not a module fail
    assert any("Test" in w and "below its 50%" in w for w in s.warnings)


def test_in_danger():
    m = make("Stats", ("Test", T.TEST, 50, 20), ("Exam", T.EXAM, 50))
    assert summarise(m).status is Status.IN_DANGER


def test_cannot_pass_when_target_out_of_reach():
    m = make("Physics", ("Test", T.TEST, 80, 10), ("Exam", T.EXAM, 20))
    s = summarise(m)
    assert s.status is Status.CANNOT_PASS
    assert s.pass_target.status is TargetStatus.NOT_ACHIEVABLE


def test_failing_the_exam_pass_mark_fails_module_even_with_high_overall():
    m = make("Law", ("Test", T.TEST, 50, 90), ("Exam", T.EXAM, 50, 35))
    assert m.earned == 62.5
    s = summarise(m)
    assert s.status is Status.FAILED_EXAM      # automatic fail, supp decision pending
    assert any("must pass" in w for w in s.warnings)


def test_failing_a_test_does_not_fail_the_module():
    m = make("Prog", ("Test", T.TEST, 30, 30), ("Exam", T.EXAM, 70))
    s = summarise(m)
    assert s.status is not Status.CANNOT_PASS
    assert s.pass_target.required == 58.6     # 41 / 70
    assert s.warnings


def test_pass_secured_with_distinction_still_possible():
    m = make("Web", ("Test", T.TEST, 60, 100), ("Project", T.PROJECT, 40))
    s = summarise(m)
    assert s.status is Status.SECURED_PASS
    assert s.distinction_target.required == 37.5


def test_exam_remaining_means_nothing_is_secured_yet():
    m = make("Web", ("Test", T.TEST, 80, 100), ("Exam", T.EXAM, 20))
    s = summarise(m)
    assert s.status is Status.ON_TRACK
    assert s.pass_target.required == 40.0


def test_everything_done_pass_and_distinction():
    done = make("A", ("Test", T.TEST, 60, 80), ("Exam", T.EXAM, 40, 60))
    assert done.earned == 72.0
    assert summarise(done).status is Status.SECURED_PASS
    top = make("B", ("Test", T.TEST, 60, 90), ("Exam", T.EXAM, 40, 80))
    assert summarise(top).status is Status.SECURED_DISTINCTION


def test_not_started():
    m = make("New", ("Test", T.TEST, 40), ("Exam", T.EXAM, 60))
    assert summarise(m).status is Status.NOT_STARTED


# --- updating marks, ranking, what-if -------------------------------------
def test_set_mark_updates_and_validates():
    m = make("Prog", ("Test", T.TEST, 40), ("Exam", T.EXAM, 60))
    m.set_mark("test", 80)
    assert m.earned == 32.0
    with pytest.raises(ValueError):
        m.set_mark("Test", 120)
    with pytest.raises(KeyError):
        m.set_mark("Quiz", 50)


def test_current_average():
    m = make("Prog", ("Test", T.TEST, 20, 70), ("Project", T.PROJECT, 30, 60),
             ("Exam", T.EXAM, 50))
    assert m.current_average == 64.0


def test_rank_modules_puts_danger_first():
    safe = make("Safe", ("Test", T.TEST, 80, 100), ("Project", T.PROJECT, 20))
    ok = make("Ok", ("Test", T.TEST, 20, 70), ("Exam", T.EXAM, 80))
    danger = make("Danger", ("Test", T.TEST, 50, 20), ("Exam", T.EXAM, 50))
    order = [s.name for s in rank_modules([safe, ok, danger])]
    assert order == ["Danger", "Ok", "Safe"]


def test_projected_final():
    m = make("Prog", ("Test", T.TEST, 40, 50), ("Exam", T.EXAM, 60))
    assert projected_final(m, 60) == 56.0   # 20 + 36


def test_form_options_feed_the_clickable_choices():
    opts = form_options()
    assert opts["pass_mark_options"] == [40.0, 50.0]
    assert opts["default_pass_mark"]["test"] == 50.0
    assert opts["default_pass_mark"]["project"] == 50.0
    assert opts["default_pass_mark"]["exam"] == 40.0
    assert opts["module_pass_mark"] == 50.0
    assert "exam" in opts["assessment_types"]


# --- supplementary exams --------------------------------------------------
def failed_exam_module():
    # Test 80% -> 40 banked; Exam 35% is below its 40% pass mark
    return make("Law", ("Test", T.TEST, 50, 80), ("Exam", T.EXAM, 50, 35))


def test_failed_exam_is_flagged_and_asks_about_a_supp():
    s = summarise(failed_exam_module())
    assert s.status is Status.FAILED_EXAM
    assert s.supp_options == ["Exam"]
    assert "supplementary exam" in s.message
    assert "50%" in (s.emphasis or "")


def test_taking_a_supp_cancels_the_exam_and_adds_a_50_percent_supp():
    m = failed_exam_module()
    supp = take_supp(m, "Exam")

    assert supp.type is T.SUPP_EXAM
    assert (supp.weight, supp.pass_mark, supp.must_pass) == (50, 50.0, True)
    assert supp.supp_for == "Exam" and supp.mark is None

    exam = m.assessments[1]
    assert exam.cancelled and exam.mark == 35        # kept for history
    assert len(m.assessments) == 3 and len(m.active) == 2
    assert m.weights_valid and m.earned == 40.0

    s = summarise(m)
    assert s.status is Status.ON_SUPP
    assert s.final_stage and s.final_assessment == "Supp Exam"
    assert s.pass_target.required == 50.0            # needed 20%, supp floor 50%
    assert "at least 50%" in (s.emphasis or "") and "Supp Exam" in (s.emphasis or "")
    assert not s.supp_options

    with pytest.raises(KeyError):                    # cancelled exam can't be edited
        m.set_mark("Exam", 70)


def test_supp_requirement_can_be_higher_than_50():
    m = make("Law", ("Test", T.TEST, 50, 40), ("Exam", T.EXAM, 50, 30))
    take_supp(m, "Exam")
    s = summarise(m)
    assert s.pass_target.required == 60.0            # 30 still needed out of 50
    assert "at least 60%" in (s.emphasis or "")


def test_passing_the_supp_secures_the_module():
    m = failed_exam_module()
    take_supp(m, "Exam")
    m.set_mark("Supp Exam", 55)
    assert m.earned == 67.5
    assert summarise(m).status is Status.SECURED_PASS


def test_failing_the_supp_is_final():
    m = failed_exam_module()
    take_supp(m, "Exam")
    m.set_mark("Supp Exam", 45)
    s = summarise(m)
    assert s.status is Status.CANNOT_PASS
    assert "Supp Exam" in s.message and "50%" in s.message
    assert not s.supp_options                      # no second supp


def test_declining_the_supp_fails_the_module():
    m = failed_exam_module()
    decline_supp(m, "Exam")
    s = summarise(m)
    assert s.status is Status.CANNOT_PASS
    assert "not taking the supplementary exam" in s.message
    assert not s.supp_options


def test_supp_only_available_for_a_failed_exam():
    passed = make("X", ("Test", T.TEST, 50, 80), ("Exam", T.EXAM, 50, 60))
    with pytest.raises(ValueError):
        take_supp(passed, "Exam")
    with pytest.raises(ValueError):
        take_supp(failed_exam_module(), "Test")
    m = failed_exam_module()
    take_supp(m, "Exam")
    with pytest.raises(KeyError):                    # can't take a second supp
        take_supp(m, "Exam")


def test_supp_always_needs_50_percent():
    with pytest.raises(ValueError):
        Assessment("Supp", T.SUPP_EXAM, 50, pass_mark=40)
    supp = Assessment("Supp", T.SUPP_EXAM, 50)
    assert (supp.pass_mark, supp.must_pass) == (50.0, True)


def test_failed_exam_and_supp_modules_rank_above_in_danger():
    danger = make("Danger", ("Test", T.TEST, 50, 20), ("Exam", T.EXAM, 50))
    failed = failed_exam_module()
    failed.name = "Failed"
    on_supp = failed_exam_module()
    on_supp.name = "OnSupp"
    take_supp(on_supp, "Exam")
    order = [s.name for s in rank_modules([danger, on_supp, failed])]
    assert order == ["Failed", "OnSupp", "Danger"]


def test_form_options_hide_supp_type_but_expose_its_pass_mark():
    opts = form_options()
    assert "supp_exam" not in opts["assessment_types"]
    assert opts["supp_pass_mark"] == 50.0
