import pytest

from app import create_app
from app.extensions import db
from app.models import Course, Enrollment, Option, Question, Quiz, User
from config import TestConfig


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def mk_user(email, role="student"):
    u = User(name=email.split("@")[0].title(), email=email, role=role)
    u.set_password("password123")
    db.session.add(u)
    db.session.commit()
    return u


@pytest.fixture()
def world(app):
    """teacher, student, course (student enrolled) and a quiz with one question of each type."""
    t, s = mk_user("teacher@x.com", "instructor"), mk_user("student@x.com")
    c = Course(title="C", instructor_id=t.id)
    db.session.add(c)
    db.session.commit()
    db.session.add(Enrollment(user_id=s.id, course_id=c.id))
    quiz = Quiz(course_id=c.id, title="Q", time_limit_min=10, pass_percent=50, shuffle_questions=False)
    db.session.add(quiz)
    db.session.commit()

    def add(qtype, text, opts, points=1.0):
        q = Question(quiz_id=quiz.id, qtype=qtype, text=text, points=points,
                     options=[Option(text=t, is_correct=ok) for t, ok in opts])
        db.session.add(q)
        db.session.commit()
        return q

    qs = {
        "single": add("single", "s", [("a", True), ("b", False)]),
        "multi": add("multiple", "m", [("a", True), ("b", True), ("c", False), ("d", False)], points=2),
        "tf": add("truefalse", "t", [("True", True), ("False", False)]),
        "short": add("short", "x", [("Print", True), ("print()", True)]),
    }
    return dict(teacher=t, student=s, course=c, quiz=quiz, q=qs)


def login(client, email):
    return client.post("/login", data={"email": email, "password": "password123"}, follow_redirects=True)
