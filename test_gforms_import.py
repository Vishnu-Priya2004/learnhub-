import io

from app.models import Question
from app.services.gforms_import import parse_csv
from conftest import login

CSV = (
    "Question,Type,Option 1,Option 2,Option 3,Option 4,Correct,Points,Feedback\n"
    "Capital of France?,MULTIPLE_CHOICE,Paris,Rome,Berlin,,Paris,2,Paris is the capital\n"
    "Pick primes,CHECKBOX,2,3,4,9,2 | 3,1,\n"
    "Sky is green,MULTIPLE_CHOICE,True,False,,,False,1,\n"
    "Name a language,SHORT_ANSWER,,,,,Python | python3,1,\n"
    "Letter style,,x,y,z,,B,1,\n"
    "Grid thing,MULTIPLE_CHOICE_GRID,a,b,,,a,1,\n"
    "Bad match,MULTIPLE_CHOICE,a,b,,,zzz,1,\n"
    "Short no answer,SHORT_ANSWER,,,,,,1,\n"
)


def test_parse_mixed_types():
    qs, errs = parse_csv(CSV)
    by = {q["text"]: q for q in qs}
    assert len(qs) == 5 and len(errs) == 3
    assert by["Capital of France?"]["points"] == 2 and by["Capital of France?"]["explanation"] == "Paris is the capital"
    assert by["Pick primes"]["qtype"] == "multiple"
    assert [t for t, c in by["Pick primes"]["options"] if c] == ["2", "3"]
    assert by["Sky is green"]["qtype"] == "truefalse" and by["Sky is green"]["options"][1] == ("False", True)
    assert by["Name a language"]["qtype"] == "short" and len(by["Name a language"]["options"]) == 2
    assert [t for t, c in by["Letter style"]["options"] if c] == ["y"]  # letter B -> option 2
    assert any("unsupported" in e for e in errs)


def test_missing_question_column_and_empty():
    assert parse_csv("foo,bar\n1,2\n")[1]
    assert parse_csv("")[1]


def test_upload_route(client, world):
    login(client, "teacher@x.com")
    r = client.post(
        f"/manage/quizzes/{world['quiz'].id}/import-google",
        data={"file": (io.BytesIO(CSV.encode()), "form.csv")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 200 and b"5</b> question(s) imported" in r.data
    assert Question.query.filter_by(text="Pick primes").count() == 1


def test_route_blocked_for_students(client, world):
    login(client, "student@x.com")
    assert client.get(f"/manage/quizzes/{world['quiz'].id}/import-google").status_code == 403
