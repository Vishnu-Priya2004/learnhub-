"""Student-facing quiz routes: start / take / autosave / submit / result / leaderboard."""
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for, current_app
from flask_login import current_user, login_required

from .courses import is_enrolled
from .extensions import db
import base64
import binascii
from datetime import timedelta

from .models import Answer, Attempt, ProctorSnapshot, Question, Quiz, utcnow
from .services import quiz_engine as engine

bp = Blueprint("quiz", __name__)


def _own_attempt(attempt_id):
    a = db.get_or_404(Attempt, attempt_id)
    if a.user_id != current_user.id and not current_user.is_instructor:
        abort(403)
    return a


@bp.route("/quizzes/<int:quiz_id>")
@login_required
def intro(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if not quiz.published and not current_user.is_instructor:
        abort(404)
    if not is_enrolled(quiz.course):
        flash("Enroll in the course to take its quizzes.", "info")
        return redirect(url_for("courses.detail", course_id=quiz.course_id))
    active = engine.get_active_attempt(quiz, current_user)
    past = (
        Attempt.query.filter_by(quiz_id=quiz.id, user_id=current_user.id)
        .filter(Attempt.submitted_at.isnot(None))
        .order_by(Attempt.submitted_at.desc())
        .all()
    )
    return render_template(
        "quiz/intro.html",
        quiz=quiz,
        active=active,
        past=past,
        left=quiz.attempts_left(current_user),
        board=engine.leaderboard(quiz),
    )


@bp.route("/quizzes/<int:quiz_id>/start", methods=["POST"])
@login_required
def start(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if not is_enrolled(quiz.course) or (not quiz.published and not current_user.is_instructor):
        abort(403)
    active = engine.get_active_attempt(quiz, current_user)  # resume instead of burning an attempt
    if active:
        return redirect(url_for("quiz.take", attempt_id=active.id))
    try:
        attempt = engine.start_attempt(quiz, current_user)
    except engine.QuizError as e:
        flash(str(e), "danger")
        return redirect(url_for("quiz.intro", quiz_id=quiz.id))
    return redirect(url_for("quiz.take", attempt_id=attempt.id))


@bp.route("/attempts/<int:attempt_id>")
@login_required
def take(attempt_id):
    attempt = _own_attempt(attempt_id)
    if attempt.user_id != current_user.id:
        return redirect(url_for("quiz.result", attempt_id=attempt.id))
    if not attempt.is_submitted and attempt.is_expired:
        engine.finalize_attempt(attempt)
    if attempt.is_submitted:
        return redirect(url_for("quiz.result", attempt_id=attempt.id))

    layout = attempt.layout
    questions = {q.id: q for q in Question.query.filter(Question.id.in_(layout["questions"])).all()}
    answers = {a.question_id: a for a in attempt.answers}
    items = []
    for qid in layout["questions"]:
        q = questions[qid]
        opts = {o.id: o for o in q.options}
        ordered = [opts[i] for i in layout["options"][str(qid)] if i in opts]
        items.append({"q": q, "options": ordered, "ans": answers.get(qid)})
    return render_template("quiz/take.html", attempt=attempt, quiz=attempt.quiz, items=items)


@bp.route("/api/attempts/<int:attempt_id>/answer", methods=["POST"])
@login_required
def autosave(attempt_id):
    attempt = _own_attempt(attempt_id)
    if attempt.user_id != current_user.id:
        abort(403)
    data = request.get_json(silent=True) or {}
    try:
        engine.save_answer(
            attempt,
            int(data.get("question_id", 0)),
            selected=data.get("selected", []),
            text=data.get("text", ""),
            flagged=data.get("flagged"),
            grace=current_app.config["QUIZ_GRACE_SECONDS"],
        )
    except (engine.QuizError, ValueError, TypeError) as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True, seconds_left=attempt.seconds_left)


@bp.route("/api/attempts/<int:attempt_id>/event", methods=["POST"])
@login_required
def event(attempt_id):
    """Anti-cheating signal: client reports the tab/window lost focus."""
    attempt = _own_attempt(attempt_id)
    if attempt.user_id == current_user.id and not attempt.is_submitted:
        attempt.tab_switches = (attempt.tab_switches or 0) + 1
        db.session.commit()
    return jsonify(ok=True, count=attempt.tab_switches)


MAX_SNAPSHOT_BYTES = 150_000
MAX_SNAPSHOTS = 80
MIN_SNAPSHOT_GAP = timedelta(seconds=10)


@bp.route("/api/attempts/<int:attempt_id>/snapshot", methods=["POST"])
@login_required
def snapshot(attempt_id):
    """Store a webcam frame (JPEG data URL) for a proctored attempt. Only the student taking it may upload."""
    attempt = _own_attempt(attempt_id)
    if attempt.user_id != current_user.id:
        abort(403)
    if not attempt.quiz.require_webcam or attempt.is_submitted or attempt.is_expired:
        return jsonify(ok=False, error="Snapshots are not accepted for this attempt."), 400
    data = (request.get_json(silent=True) or {}).get("image", "")
    prefix = "data:image/jpeg;base64,"
    if not isinstance(data, str) or not data.startswith(prefix) or len(data) > MAX_SNAPSHOT_BYTES * 4 // 3 + 100:
        return jsonify(ok=False, error="Invalid image."), 400
    try:
        raw = base64.b64decode(data[len(prefix):], validate=True)
    except (binascii.Error, ValueError):
        return jsonify(ok=False, error="Invalid image."), 400
    if len(raw) > MAX_SNAPSHOT_BYTES or not raw.startswith(b"\xff\xd8\xff"):
        return jsonify(ok=False, error="Invalid image."), 400
    last = ProctorSnapshot.query.filter_by(attempt_id=attempt.id).order_by(ProctorSnapshot.taken_at.desc()).first()
    count = ProctorSnapshot.query.filter_by(attempt_id=attempt.id).count()
    if count >= MAX_SNAPSHOTS or (last and utcnow() - last.taken_at < MIN_SNAPSHOT_GAP):
        return jsonify(ok=True, skipped=True)  # silently rate-limited
    db.session.add(ProctorSnapshot(attempt_id=attempt.id, image=raw))
    db.session.commit()
    return jsonify(ok=True)


@bp.route("/attempts/<int:attempt_id>/submit", methods=["POST"])
@login_required
def submit(attempt_id):
    attempt = _own_attempt(attempt_id)
    if attempt.user_id != current_user.id:
        abort(403)
    engine.finalize_attempt(attempt)
    return redirect(url_for("quiz.result", attempt_id=attempt.id))


@bp.route("/attempts/<int:attempt_id>/result")
@login_required
def result(attempt_id):
    attempt = _own_attempt(attempt_id)
    if not attempt.is_submitted:
        if attempt.is_expired:
            engine.finalize_attempt(attempt)
        else:
            return redirect(url_for("quiz.take", attempt_id=attempt.id))
    quiz = attempt.quiz
    answers = {a.question_id: a for a in attempt.answers}
    rows = []
    for qid in attempt.layout["questions"]:
        q = db.session.get(Question, qid)
        rows.append({"q": q, "ans": answers.get(qid)})
    by_diff = {}
    for r in rows:
        d = by_diff.setdefault(r["q"].difficulty, [0, 0])
        d[1] += 1
        d[0] += 1 if r["ans"] and r["ans"].is_correct else 0
    show = quiz.show_answers or current_user.is_instructor
    return render_template("quiz/result.html", attempt=attempt, quiz=quiz, rows=rows, show=show, by_diff=by_diff)
