"""Instructor area: course / lesson / quiz / question management, CSV import/export, analytics."""
import csv
import io
import os
import secrets

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from .auth import instructor_required
from .extensions import db
from .models import QTYPES, ProctorSnapshot, Attempt, Course, Lesson, Option, Question, Quiz
from .services import gforms_import
from .services.media import clean_video_url
from .services.quiz_engine import quiz_analytics

bp = Blueprint("instructor", __name__, url_prefix="/manage")


def _own(obj_course):
    if obj_course.instructor_id != current_user.id and current_user.role != "admin":
        abort(403)


def _course(course_id):
    c = db.get_or_404(Course, course_id)
    _own(c)
    return c


def _quiz(quiz_id):
    q = db.get_or_404(Quiz, quiz_id)
    _own(q.course)
    return q


def _int(v, default=0, lo=0, hi=10_000):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _float(v, default=0.0, lo=0.0, hi=1000.0):
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------------ courses
@bp.route("/courses/new", methods=["GET", "POST"])
@instructor_required
def course_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        if not title:
            flash("Title is required.", "danger")
        else:
            c = Course(
                title=title,
                description=request.form.get("description", ""),
                instructor_id=current_user.id,
                published=bool(request.form.get("published")),
            )
            db.session.add(c)
            db.session.commit()
            return redirect(url_for("instructor.course_manage", course_id=c.id))
    return render_template("instructor/course_form.html", course=None)


@bp.route("/courses/<int:course_id>", methods=["GET", "POST"])
@instructor_required
def course_manage(course_id):
    c = _course(course_id)
    if request.method == "POST":
        c.title = request.form.get("title", c.title).strip() or c.title
        c.description = request.form.get("description", "")
        c.published = bool(request.form.get("published"))
        db.session.commit()
        flash("Course saved.", "success")
    return render_template("instructor/course_manage.html", course=c)


@bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@instructor_required
def course_delete(course_id):
    c = _course(course_id)
    db.session.delete(c)
    db.session.commit()
    flash("Course deleted.", "info")
    return redirect(url_for("courses.dashboard"))


def _video_from_request():
    """Uploaded .mp4/.webm file wins over the URL field. Returns (url, error)."""
    f = request.files.get("video_file")
    if f and f.filename:
        ext = os.path.splitext(f.filename.lower())[1]
        if ext not in (".mp4", ".webm"):
            return "", "Video must be .mp4 or .webm."
        os.makedirs(current_app.config["UPLOAD_DIR"], exist_ok=True)
        name = secrets.token_hex(8) + ext
        f.save(os.path.join(current_app.config["UPLOAD_DIR"], name))
        return "/static/uploads/" + name, None
    url = request.form.get("video_url", "").strip()
    if url and not clean_video_url(url):
        return "", "Video link must start with https:// (YouTube links work too)."
    return clean_video_url(url), None


@bp.route("/courses/<int:course_id>/lessons", methods=["POST"])
@instructor_required
def lesson_add(course_id):
    c = _course(course_id)
    title = request.form.get("title", "").strip()
    video, err = _video_from_request()
    if err:
        flash(err, "danger")
    elif title:
        db.session.add(
            Lesson(course_id=c.id, title=title, content=request.form.get("content", ""),
                   position=len(c.lessons) + 1, video_url=video)
        )
        db.session.commit()
    return redirect(url_for("instructor.course_manage", course_id=c.id))


@bp.route("/lessons/<int:lesson_id>/video", methods=["POST"])
@instructor_required
def lesson_video(lesson_id):
    l = db.get_or_404(Lesson, lesson_id)
    _own(l.course)
    video, err = _video_from_request()
    if err:
        flash(err, "danger")
    else:
        l.video_url = video
        db.session.commit()
        flash("Lesson video updated." if video else "Lesson video removed.", "success")
    return redirect(url_for("instructor.course_manage", course_id=l.course_id))


@bp.route("/lessons/<int:lesson_id>/delete", methods=["POST"])
@instructor_required
def lesson_delete(lesson_id):
    l = db.get_or_404(Lesson, lesson_id)
    _own(l.course)
    cid = l.course_id
    db.session.delete(l)
    db.session.commit()
    return redirect(url_for("instructor.course_manage", course_id=cid))


# ------------------------------------------------------------------ quizzes
def _apply_quiz_form(quiz):
    f = request.form
    quiz.title = f.get("title", "").strip() or quiz.title or "Untitled quiz"
    quiz.description = f.get("description", "")
    quiz.time_limit_min = _int(f.get("time_limit_min"), 0, 0, 600)
    quiz.pass_percent = _int(f.get("pass_percent"), 50, 0, 100)
    quiz.max_attempts = _int(f.get("max_attempts"), 0, 0, 100)
    quiz.questions_per_attempt = _int(f.get("questions_per_attempt"), 0, 0, 1000)
    quiz.negative_marking = _float(f.get("negative_marking"), 0.0, 0.0, 1.0)
    quiz.shuffle_questions = bool(f.get("shuffle_questions"))
    quiz.shuffle_options = bool(f.get("shuffle_options"))
    quiz.show_answers = bool(f.get("show_answers"))
    quiz.require_webcam = bool(f.get("require_webcam"))
    quiz.published = bool(f.get("published"))


@bp.route("/courses/<int:course_id>/quizzes/new", methods=["GET", "POST"])
@instructor_required
def quiz_new(course_id):
    c = _course(course_id)
    if request.method == "POST":
        q = Quiz(course_id=c.id, title="")
        _apply_quiz_form(q)
        db.session.add(q)
        db.session.commit()
        return redirect(url_for("instructor.quiz_manage", quiz_id=q.id))
    return render_template("instructor/quiz_form.html", course=c, quiz=None)


@bp.route("/quizzes/<int:quiz_id>", methods=["GET", "POST"])
@instructor_required
def quiz_manage(quiz_id):
    q = _quiz(quiz_id)
    if request.method == "POST":
        _apply_quiz_form(q)
        db.session.commit()
        flash("Quiz settings saved.", "success")
    return render_template("instructor/quiz_manage.html", quiz=q, qtypes=QTYPES)


@bp.route("/quizzes/<int:quiz_id>/delete", methods=["POST"])
@instructor_required
def quiz_delete(quiz_id):
    q = _quiz(quiz_id)
    cid = q.course_id
    db.session.delete(q)
    db.session.commit()
    return redirect(url_for("instructor.course_manage", course_id=cid))


@bp.route("/quizzes/<int:quiz_id>/analytics")
@instructor_required
def quiz_analytics_view(quiz_id):
    q = _quiz(quiz_id)
    attempts = sorted((a for a in q.attempts if a.is_submitted), key=lambda a: a.submitted_at, reverse=True)
    counts = {a.id: ProctorSnapshot.query.filter_by(attempt_id=a.id).count() for a in attempts}
    return render_template("instructor/analytics.html", quiz=q, s=quiz_analytics(q), attempts=attempts, snap_counts=counts)


@bp.route("/quizzes/<int:quiz_id>/export.csv")
@instructor_required
def quiz_export(quiz_id):
    q = _quiz(quiz_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["student", "email", "score", "max_score", "percent", "passed", "seconds", "tab_switches", "submitted_at"])
    for a in q.attempts:
        if a.is_submitted:
            w.writerow(
                [_csv_safe(a.user.name), a.user.email, a.score, a.max_score, a.percent,
                 "yes" if a.passed else "no", a.duration_seconds, a.tab_switches, a.submitted_at.isoformat()]
            )
    return Response(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=quiz_{q.id}_results.csv"},
    )


def _csv_safe(v):
    """Neutralise spreadsheet formula injection in exported cells."""
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


# ---------------------------------------------------------------- questions
def _parse_question_form(q):
    f = request.form
    qtype = f.get("qtype", "single")
    if qtype not in QTYPES:
        raise ValueError("Unknown question type.")
    text = f.get("text", "").strip()
    if not text:
        raise ValueError("Question text is required.")
    q.qtype, q.text = qtype, text
    q.explanation = f.get("explanation", "")
    q.difficulty = f.get("difficulty") if f.get("difficulty") in ("easy", "medium", "hard") else "medium"
    q.points = _float(f.get("points"), 1.0, 0.0, 100.0) or 1.0

    opts = []  # (text, is_correct)
    if qtype == "truefalse":
        right = f.get("tf_correct", "true")
        opts = [("True", right == "true"), ("False", right == "false")]
    elif qtype == "short":
        accepted = [l.strip() for l in f.get("accepted", "").splitlines() if l.strip()]
        if not accepted:
            raise ValueError("Add at least one accepted answer.")
        opts = [(a, True) for a in accepted]
    else:
        texts = f.getlist("option_text")
        correct = set(f.getlist("option_correct"))
        for i, t in enumerate(texts):
            if t.strip():
                opts.append((t.strip(), str(i) in correct))
        if len(opts) < 2:
            raise ValueError("Provide at least two options.")
        n_correct = sum(1 for _, c in opts if c)
        if n_correct == 0:
            raise ValueError("Mark at least one correct option.")
        if qtype == "single" and n_correct != 1:
            raise ValueError("Single choice needs exactly one correct option.")
    q.options[:] = [Option(text=t, is_correct=c) for t, c in opts]  # delete-orphan cleans old ones


@bp.route("/quizzes/<int:quiz_id>/questions/new", methods=["GET", "POST"])
@instructor_required
def question_new(quiz_id):
    quiz = _quiz(quiz_id)
    q = Question(quiz_id=quiz.id, text="")
    if request.method == "POST":
        try:
            _parse_question_form(q)
        except ValueError as e:
            flash(str(e), "danger")
        else:
            db.session.add(q)
            db.session.commit()
            flash("Question added.", "success")
            return redirect(url_for("instructor.quiz_manage", quiz_id=quiz.id))
    return render_template("instructor/question_form.html", quiz=quiz, q=None, qtypes=QTYPES)


@bp.route("/questions/<int:question_id>/edit", methods=["GET", "POST"])
@instructor_required
def question_edit(question_id):
    q = db.get_or_404(Question, question_id)
    _own(q.quiz.course)
    if request.method == "POST":
        try:
            _parse_question_form(q)
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
        else:
            db.session.commit()
            flash("Question updated.", "success")
            return redirect(url_for("instructor.quiz_manage", quiz_id=q.quiz_id))
    return render_template("instructor/question_form.html", quiz=q.quiz, q=q, qtypes=QTYPES)


@bp.route("/questions/<int:question_id>/delete", methods=["POST"])
@instructor_required
def question_delete(question_id):
    q = db.get_or_404(Question, question_id)
    _own(q.quiz.course)
    qid = q.quiz_id
    db.session.delete(q)
    db.session.commit()
    return redirect(url_for("instructor.quiz_manage", quiz_id=qid))


@bp.route("/quizzes/<int:quiz_id>/import", methods=["POST"])
@instructor_required
def question_import(quiz_id):
    """CSV columns: type,question,options,correct,difficulty,points,explanation
    options and correct are '|' separated; correct = 1-based option numbers
    (single/multiple), 'true'/'false' (truefalse) or accepted answers (short)."""
    quiz = _quiz(quiz_id)
    file = request.files.get("file")
    if not file or not file.filename.lower().endswith(".csv"):
        flash("Upload a .csv file.", "danger")
        return redirect(url_for("instructor.quiz_manage", quiz_id=quiz.id))
    try:
        rows = list(csv.DictReader(io.StringIO(file.read(1_000_000).decode("utf-8-sig"))))
    except UnicodeDecodeError:
        flash("File must be UTF-8 encoded.", "danger")
        return redirect(url_for("instructor.quiz_manage", quiz_id=quiz.id))
    added, errors = 0, []
    for n, r in enumerate(rows, start=2):
        try:
            qtype = (r.get("type") or "single").strip().lower()
            if qtype not in QTYPES:
                raise ValueError("bad type")
            text = (r.get("question") or "").strip()
            if not text:
                raise ValueError("empty question")
            parts = [p.strip() for p in (r.get("options") or "").split("|") if p.strip()]
            corr = [p.strip() for p in (r.get("correct") or "").split("|") if p.strip()]
            if qtype == "truefalse":
                opts = [("True", corr[:1] == ["true"]), ("False", corr[:1] == ["false"])]
                if not any(c for _, c in opts):
                    raise ValueError("correct must be true/false")
            elif qtype == "short":
                if not corr:
                    raise ValueError("no accepted answers")
                opts = [(c, True) for c in corr]
            else:
                idx = {int(c) - 1 for c in corr}
                if len(parts) < 2 or not idx or any(i < 0 or i >= len(parts) for i in idx):
                    raise ValueError("bad options/correct")
                if qtype == "single" and len(idx) != 1:
                    raise ValueError("single needs one correct")
                opts = [(t, i in idx) for i, t in enumerate(parts)]
            diff = (r.get("difficulty") or "medium").strip().lower()
            q = Question(
                quiz_id=quiz.id, qtype=qtype, text=text, explanation=r.get("explanation") or "",
                difficulty=diff if diff in ("easy", "medium", "hard") else "medium",
                points=_float(r.get("points"), 1.0, 0.0, 100.0) or 1.0,
                options=[Option(text=t, is_correct=c) for t, c in opts],
            )
            db.session.add(q)
            added += 1
        except (ValueError, TypeError) as e:
            errors.append(f"row {n}: {e}")
    db.session.commit()
    flash(f"Imported {added} question(s)." + (f" Skipped: {'; '.join(errors[:5])}" if errors else ""),
          "success" if added else "danger")
    return redirect(url_for("instructor.quiz_manage", quiz_id=quiz.id))


@bp.route("/sample-questions.csv")
@instructor_required
def sample_csv():
    body = (
        "type,question,options,correct,difficulty,points,explanation\n"
        'single,Which keyword defines a function in Python?,def|func|function|lambda,1,easy,1,`def` starts a function definition.\n'
        'multiple,Which are mutable types?,list|tuple|dict|set,1|3|4,medium,2,Lists dicts and sets are mutable.\n'
        'truefalse,Python is statically typed.,,false,easy,1,Python is dynamically typed.\n'
        'short,What function prints to the console?,,print,easy,1,\n'
    )
    return Response(body, mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=sample_questions.csv"})


@bp.route("/quizzes/<int:quiz_id>/import-google", methods=["GET", "POST"])
@instructor_required
def question_import_google(quiz_id):
    """Import questions from a CSV downloaded from a Google Sheet (see services/gforms_import.py)."""
    quiz = _quiz(quiz_id)
    result = None
    if request.method == "POST":
        file = request.files.get("file")
        if not file or not file.filename.lower().endswith(".csv"):
            flash("Upload a .csv file.", "danger")
        else:
            try:
                text = file.read(1_000_000).decode("utf-8-sig")
            except UnicodeDecodeError:
                flash("File must be UTF-8 encoded (download as CSV from Google Sheets).", "danger")
            else:
                questions, errors = gforms_import.parse_csv(text)
                for d in questions:
                    db.session.add(
                        Question(
                            quiz_id=quiz.id, qtype=d["qtype"], text=d["text"], points=d["points"],
                            explanation=d["explanation"], difficulty=d["difficulty"],
                            options=[Option(text=t, is_correct=c) for t, c in d["options"]],
                        )
                    )
                db.session.commit()
                result = {"added": len(questions), "errors": errors}
                flash(f"Imported {len(questions)} question(s).", "success" if questions else "danger")
    return render_template("instructor/import_google.html", quiz=quiz, result=result)


# ---------------------------------------------------------------- proctoring
@bp.route("/attempts/<int:attempt_id>/proctor")
@instructor_required
def attempt_proctor(attempt_id):
    a = db.get_or_404(Attempt, attempt_id)
    _own(a.quiz.course)
    snaps = [(sn.id, sn.taken_at) for sn in a.snapshots]
    return render_template("instructor/proctor.html", attempt=a, snaps=snaps)


@bp.route("/snapshots/<int:snap_id>.jpg")
@instructor_required
def snapshot_image(snap_id):
    sn = db.get_or_404(ProctorSnapshot, snap_id)
    _own(sn.attempt.quiz.course)
    return Response(sn.image, mimetype="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})
