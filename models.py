import json
import secrets
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, login_manager

QTYPES = {
    "single": "Single choice",
    "multiple": "Multiple choice",
    "truefalse": "True / False",
    "short": "Short answer",
}


def utcnow():
    # naive UTC (SQLite-friendly) without the deprecated utcnow()
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="student", nullable=False)  # student|instructor|admin
    created_at = db.Column(db.DateTime, default=utcnow)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    @property
    def is_instructor(self):
        return self.role in ("instructor", "admin")


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, default="")
    instructor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    published = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    instructor = db.relationship("User", backref="courses")
    lessons = db.relationship(
        "Lesson", backref="course", cascade="all, delete-orphan", order_by="Lesson.position"
    )
    quizzes = db.relationship("Quiz", backref="course", cascade="all, delete-orphan")

    def progress_for(self, user):
        total = len(self.lessons)
        if not total:
            return 0
        lesson_ids = [l.id for l in self.lessons]
        done = LessonProgress.query.filter(
            LessonProgress.user_id == user.id, LessonProgress.lesson_id.in_(lesson_ids)
        ).count()
        return round(done * 100 / total)


class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    content = db.Column(db.Text, default="")
    position = db.Column(db.Integer, default=0)
    video_url = db.Column(db.String(500), default="")  # https URL, YouTube link, or /static/... path


class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    __table_args__ = (db.UniqueConstraint("user_id", "course_id"),)

    user = db.relationship("User")
    course = db.relationship("Course")


class LessonProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"), nullable=False)
    __table_args__ = (db.UniqueConstraint("user_id", "lesson_id"),)


class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, default="")
    time_limit_min = db.Column(db.Integer, default=0)  # 0 = untimed
    pass_percent = db.Column(db.Integer, default=50)
    max_attempts = db.Column(db.Integer, default=0)  # 0 = unlimited
    shuffle_questions = db.Column(db.Boolean, default=True)
    shuffle_options = db.Column(db.Boolean, default=True)
    negative_marking = db.Column(db.Float, default=0.0)  # fraction of points, e.g. 0.25
    require_webcam = db.Column(db.Boolean, default=False)  # proctoring: live camera preview + periodic snapshots
    show_answers = db.Column(db.Boolean, default=True)  # reveal answers + explanations after submit
    questions_per_attempt = db.Column(db.Integer, default=0)  # 0 = all (draw random subset from pool)
    published = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    questions = db.relationship(
        "Question", backref="quiz", cascade="all, delete-orphan", order_by="Question.id"
    )
    attempts = db.relationship("Attempt", backref="quiz", cascade="all, delete-orphan")

    def attempts_used(self, user):
        return Attempt.query.filter_by(quiz_id=self.id, user_id=user.id).count()

    def attempts_left(self, user):
        if not self.max_attempts:
            return None
        return max(0, self.max_attempts - self.attempts_used(user))


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)
    qtype = db.Column(db.String(20), default="single", nullable=False)
    text = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, default="")
    difficulty = db.Column(db.String(10), default="medium")  # easy|medium|hard
    points = db.Column(db.Float, default=1.0)

    options = db.relationship(
        "Option", backref="question", cascade="all, delete-orphan", order_by="Option.id"
    )

    @property
    def correct_option_ids(self):
        return {o.id for o in self.options if o.is_correct}


class Option(db.Model):
    """For choice questions: an answer choice. For short-answer: an accepted answer (is_correct=True)."""

    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    text = db.Column(db.String(500), nullable=False)
    is_correct = db.Column(db.Boolean, default=False)


class Attempt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    started_at = db.Column(db.DateTime, default=utcnow)
    deadline = db.Column(db.DateTime, nullable=True)
    submitted_at = db.Column(db.DateTime, nullable=True)
    score = db.Column(db.Float, default=0.0)
    max_score = db.Column(db.Float, default=0.0)
    percent = db.Column(db.Float, default=0.0)
    passed = db.Column(db.Boolean, default=False)
    layout_json = db.Column(db.Text, default="{}")  # per-attempt question/option order
    tab_switches = db.Column(db.Integer, default=0)

    user = db.relationship("User")
    answers = db.relationship("Answer", backref="attempt", cascade="all, delete-orphan")
    snapshots = db.relationship("ProctorSnapshot", backref="attempt", cascade="all, delete-orphan",
                                order_by="ProctorSnapshot.taken_at")

    @property
    def layout(self):
        return json.loads(self.layout_json or "{}")

    @property
    def is_submitted(self):
        return self.submitted_at is not None

    @property
    def is_expired(self):
        return bool(self.deadline and utcnow() > self.deadline)

    @property
    def seconds_left(self):
        if not self.deadline:
            return None
        return max(0, int((self.deadline - utcnow()).total_seconds()))

    @property
    def duration_seconds(self):
        if not self.submitted_at:
            return None
        return int((self.submitted_at - self.started_at).total_seconds())


class Answer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("attempt.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    selected_json = db.Column(db.Text, default="[]")  # list of option ids
    text_answer = db.Column(db.String(500), default="")
    is_correct = db.Column(db.Boolean, default=False)
    points_awarded = db.Column(db.Float, default=0.0)
    flagged = db.Column(db.Boolean, default=False)  # "mark for review"
    __table_args__ = (db.UniqueConstraint("attempt_id", "question_id"),)

    question = db.relationship("Question")

    @property
    def selected(self):
        return json.loads(self.selected_json or "[]")

    @property
    def answered(self):
        return bool(self.selected) or bool((self.text_answer or "").strip())


class Certificate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    code = db.Column(db.String(16), unique=True, nullable=False, index=True)
    issued_at = db.Column(db.DateTime, default=utcnow)
    __table_args__ = (db.UniqueConstraint("user_id", "course_id"),)

    user = db.relationship("User")
    course = db.relationship("Course")

    @staticmethod
    def new_code():
        return secrets.token_hex(6).upper()  # 48 bits, unguessable


# ------------------------------------------------------------------ live quiz
class LiveSession(db.Model):
    """Kahoot-style session: host drives the questions, players answer in real time (clients poll)."""

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)
    host_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    code = db.Column(db.String(8), unique=True, nullable=False, index=True)
    state = db.Column(db.String(10), default="lobby")  # lobby | question | reveal | finished
    current_index = db.Column(db.Integer, default=-1)
    question_started_at = db.Column(db.DateTime, nullable=True)
    seconds_per_question = db.Column(db.Integer, default=20)
    webcam = db.Column(db.Boolean, default=False)  # students must share their camera with the host (WebRTC)
    question_ids_json = db.Column(db.Text, default="[]")
    created_at = db.Column(db.DateTime, default=utcnow)

    quiz = db.relationship("Quiz")
    host = db.relationship("User")
    players = db.relationship("LivePlayer", backref="session", cascade="all, delete-orphan")
    answers = db.relationship("LiveAnswer", backref="session", cascade="all, delete-orphan")
    signals = db.relationship("LiveSignal", backref="session", cascade="all, delete-orphan")

    @property
    def question_ids(self):
        return json.loads(self.question_ids_json or "[]")


class LivePlayer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("live_session.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    score = db.Column(db.Integer, default=0)
    __table_args__ = (db.UniqueConstraint("session_id", "user_id"),)
    user = db.relationship("User")


class LiveAnswer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("live_session.id"), nullable=False)
    player_id = db.Column(db.Integer, db.ForeignKey("live_player.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    selected_json = db.Column(db.Text, default="[]")
    text_answer = db.Column(db.String(500), default="")
    is_correct = db.Column(db.Boolean, default=False)
    points = db.Column(db.Integer, default=0)
    __table_args__ = (db.UniqueConstraint("player_id", "question_id"),)


class ProctorSnapshot(db.Model):
    """Small JPEG webcam frame captured during a proctored attempt (stored in the DB so it is deleted with the attempt)."""

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("attempt.id"), nullable=False, index=True)
    taken_at = db.Column(db.DateTime, default=utcnow)
    image = db.Column(db.LargeBinary, nullable=False)


class LiveSignal(db.Model):
    """WebRTC signalling messages (offer / answer / ICE) relayed between a player and the host."""

    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("live_session.id"), nullable=False, index=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    kind = db.Column(db.String(10), nullable=False)  # offer | answer | ice
    conn = db.Column(db.String(32), nullable=False)  # random id of one peer connection
    payload = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    sender = db.relationship("User", foreign_keys=[sender_id])
