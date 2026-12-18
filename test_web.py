import io
import json

from app.extensions import db
from app.models import Attempt, Question
from conftest import login, mk_user


def test_register_login_and_redirect_safety(client):
    r = client.post("/register", data={"name": "A B", "email": "a@b.com", "password": "password123"}, follow_redirects=True)
    assert r.status_code == 200
    client.post("/logout")
    r = client.post("/login?next=//evil.com", data={"email": "a@b.com", "password": "password123"})
    assert r.status_code == 302 and "evil.com" not in r.headers["Location"]


def test_quiz_requires_login_and_enrollment(client, world):
    assert client.get(f"/quizzes/{world['quiz'].id}").status_code == 302
    mk_user("other@x.com")
    login(client, "other@x.com")
    r = client.get(f"/quizzes/{world['quiz'].id}")
    assert r.status_code == 302 and "/courses/" in r.headers["Location"]


def test_student_takes_quiz_via_http(client, world):
    quiz, q = world["quiz"], world["q"]
    login(client, "student@x.com")
    r = client.post(f"/quizzes/{quiz.id}/start")
    assert r.status_code == 302
    aid = int(r.headers["Location"].rstrip("/").split("/")[-1])
    assert client.get(f"/attempts/{aid}").status_code == 200
    right = [o.id for o in q["single"].options if o.is_correct]
    j = client.post(f"/api/attempts/{aid}/answer", json={"question_id": q["single"].id, "selected": right})
    assert j.get_json()["ok"]
    assert client.post(f"/api/attempts/{aid}/event").get_json()["count"] == 1
    r = client.post(f"/attempts/{aid}/submit", follow_redirects=True)
    assert b"Review" in r.data
    a = db.session.get(Attempt, aid)
    assert a.is_submitted and a.score == 1.0 and a.tab_switches == 1
    # starting again resumes nothing (submitted) and creates a new attempt
    assert client.post(f"/quizzes/{quiz.id}/start").status_code == 302


def test_cannot_view_or_answer_someone_elses_attempt(client, world):
    quiz = world["quiz"]
    login(client, "student@x.com")
    aid = int(client.post(f"/quizzes/{quiz.id}/start").headers["Location"].split("/")[-1])
    client.post("/logout")
    mk_user("evil@x.com")
    login(client, "evil@x.com")
    assert client.get(f"/attempts/{aid}/result").status_code == 403
    assert client.post(f"/api/attempts/{aid}/answer", json={"question_id": 1}).status_code == 403
    assert client.post(f"/attempts/{aid}/submit").status_code == 403


def test_students_cannot_use_instructor_area(client, world):
    login(client, "student@x.com")
    assert client.get(f"/manage/quizzes/{world['quiz'].id}").status_code == 403
    assert client.get(f"/manage/quizzes/{world['quiz'].id}/export.csv").status_code == 403


def test_other_instructor_cannot_manage_foreign_quiz(client, world):
    mk_user("t2@x.com", "instructor")
    login(client, "t2@x.com")
    assert client.get(f"/manage/quizzes/{world['quiz'].id}").status_code == 403


def test_instructor_adds_question_and_validation(client, world):
    login(client, "teacher@x.com")
    url = f"/manage/quizzes/{world['quiz'].id}/questions/new"
    bad = client.post(url, data={"qtype": "single", "text": "Q?", "option_text": ["a", "b"], "option_correct": ["0", "1"]})
    assert b"exactly one correct" in bad.data
    ok = client.post(url, data={"qtype": "single", "text": "Q?", "option_text": ["a", "b"], "option_correct": ["1"]})
    assert ok.status_code == 302
    q = Question.query.filter_by(text="Q?").one()
    assert [o.text for o in q.options if o.is_correct] == ["b"]


def test_csv_import_export_and_analytics(client, world):
    login(client, "teacher@x.com")
    csv_data = (
        "type,question,options,correct,difficulty,points,explanation\n"
        "single,2+2?,3|4|5,2,easy,1,math\n"
        "truefalse,Sky is green,,false,easy,1,\n"
        "single,broken,only one,1,easy,1,\n"
    )
    r = client.post(f"/manage/quizzes/{world['quiz'].id}/import",
                    data={"file": (io.BytesIO(csv_data.encode()), "q.csv")}, content_type="multipart/form-data",
                    follow_redirects=True)
    assert b"Imported 2 question" in r.data
    assert client.get(f"/manage/quizzes/{world['quiz'].id}/analytics").status_code == 200
    assert client.get(f"/manage/quizzes/{world['quiz'].id}/export.csv").mimetype == "text/csv"
