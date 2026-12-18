from datetime import timedelta

import pytest

from app.extensions import db
from app.models import utcnow
from app.services import quiz_engine as eng


def ids(q, *texts):
    return [o.id for o in q.options if o.text in texts]


def correct_ids(q):
    return [o.id for o in q.options if o.is_correct]


def test_grading_single_multi_tf_short(world):
    q = world["q"]
    assert eng.grade_answer(q["single"], correct_ids(q["single"]), "") == (True, 1.0)
    assert eng.grade_answer(q["single"], ids(q["single"], "b"), "") == (False, 0.0)
    # multiple: full, partial, wrong-pick penalty, none
    assert eng.grade_answer(q["multi"], correct_ids(q["multi"]), "") == (True, 2.0)
    assert eng.grade_answer(q["multi"], ids(q["multi"], "a"), "") == (False, 1.0)
    assert eng.grade_answer(q["multi"], ids(q["multi"], "a", "c"), "") == (False, 0.0)
    assert eng.grade_answer(q["tf"], correct_ids(q["tf"]), "")[0] is True
    assert eng.grade_answer(q["short"], [], "  PRINT ")[0] is True
    assert eng.grade_answer(q["short"], [], "echo")[0] is False


def test_negative_marking_only_when_answered(world):
    q = world["q"]
    assert eng.grade_answer(q["single"], ids(q["single"], "b"), "", 0.25) == (False, -0.25)
    assert eng.grade_answer(q["single"], [], "", 0.25) == (False, 0.0)  # skipping is free


def test_full_attempt_flow_and_score_floor(world):
    quiz, student, q = world["quiz"], world["student"], world["q"]
    quiz.negative_marking = 1.0
    db.session.commit()
    a = eng.start_attempt(quiz, student)
    assert a.max_score == 5.0 and a.deadline is not None
    eng.save_answer(a, q["single"].id, selected=ids(q["single"], "b"))   # -1
    eng.save_answer(a, q["tf"].id, selected=ids(q["tf"], "False"))       # -1
    eng.finalize_attempt(a)
    assert a.score == 0.0 and a.percent == 0.0 and a.passed is False     # floored at zero


def test_perfect_attempt_passes(world):
    quiz, student, q = world["quiz"], world["student"], world["q"]
    a = eng.start_attempt(quiz, student)
    eng.save_answer(a, q["single"].id, selected=correct_ids(q["single"]))
    eng.save_answer(a, q["multi"].id, selected=correct_ids(q["multi"]))
    eng.save_answer(a, q["tf"].id, selected=correct_ids(q["tf"]))
    eng.save_answer(a, q["short"].id, text="print()")
    eng.finalize_attempt(a)
    assert a.percent == 100.0 and a.passed


def test_attempt_limit(world):
    quiz, student = world["quiz"], world["student"]
    quiz.max_attempts = 1
    db.session.commit()
    a = eng.start_attempt(quiz, student)
    eng.finalize_attempt(a)
    with pytest.raises(eng.QuizError):
        eng.start_attempt(quiz, student)


def test_random_subset_from_pool(world):
    quiz = world["quiz"]
    quiz.questions_per_attempt = 2
    db.session.commit()
    a = eng.start_attempt(quiz, world["student"])
    assert len(a.layout["questions"]) == 2 and a.max_score > 0


def test_cannot_answer_after_deadline_or_submit(world):
    quiz, student, q = world["quiz"], world["student"], world["q"]
    a = eng.start_attempt(quiz, student)
    a.deadline = utcnow() - timedelta(seconds=60)
    db.session.commit()
    with pytest.raises(eng.QuizError):
        eng.save_answer(a, q["single"].id, selected=correct_ids(q["single"]))
    assert eng.get_active_attempt(quiz, student) is None  # expired attempt is auto-finalised
    assert a.is_submitted
    with pytest.raises(eng.QuizError):
        eng.save_answer(a, q["single"].id, selected=[])


def test_rejects_foreign_option_ids(world):
    quiz, student, q = world["quiz"], world["student"], world["q"]
    a = eng.start_attempt(quiz, student)
    eng.save_answer(a, q["single"].id, selected=[999999])
    eng.finalize_attempt(a)
    assert a.score == 0


def test_analytics_and_leaderboard(world):
    quiz, student, q = world["quiz"], world["student"], world["q"]
    a = eng.start_attempt(quiz, student)
    eng.save_answer(a, q["single"].id, selected=correct_ids(q["single"]))
    eng.finalize_attempt(a)
    s = eng.quiz_analytics(quiz)
    assert s["attempts"] == 1 and s["students"] == 1
    row = next(r for r in s["questions"] if r["question"].id == q["single"].id)
    assert row["correct_pct"] == 100
    assert eng.leaderboard(quiz)[0].user_id == student.id
