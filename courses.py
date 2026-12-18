from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .extensions import db
from .models import Attempt, Certificate, Course, Enrollment, Lesson, LessonProgress
from .services import certificates as cert_svc

bp = Blueprint("courses", __name__)


def is_enrolled(course):
    return current_user.is_authenticated and (
        Enrollment.query.filter_by(user_id=current_user.id, course_id=course.id).first() is not None
        or current_user.id == course.instructor_id
        or current_user.role == "admin"
    )


@bp.route("/")
def index():
    q = request.args.get("q", "").strip()
    query = Course.query.filter_by(published=True)
    if q:
        query = query.filter(Course.title.ilike(f"%{q}%"))
    return render_template("courses/index.html", courses=query.order_by(Course.created_at.desc()).all(), q=q)


@bp.route("/dashboard")
@login_required
def dashboard():
    if current_user.is_instructor:
        mine = Course.query.filter_by(instructor_id=current_user.id).all()
        return render_template("instructor/dashboard.html", courses=mine)
    enrollments = Enrollment.query.filter_by(user_id=current_user.id).all()
    certs = {c.course_id: c for c in Certificate.query.filter_by(user_id=current_user.id)}
    rows = [(e.course, e.course.progress_for(current_user), certs.get(e.course_id)) for e in enrollments]
    attempts = (
        Attempt.query.filter(Attempt.user_id == current_user.id, Attempt.submitted_at.isnot(None))
        .order_by(Attempt.submitted_at)
        .all()
    )
    chart = {
        "labels": [a.submitted_at.strftime("%d %b") + " · " + a.quiz.title[:14] for a in attempts[-10:]],
        "values": [a.percent for a in attempts[-10:]],
    }
    return render_template("courses/dashboard.html", rows=rows, attempts=attempts[::-1][:8], chart=chart)


@bp.route("/courses/<int:course_id>")
def detail(course_id):
    course = db.get_or_404(Course, course_id)
    if not course.published and not (current_user.is_authenticated and current_user.is_instructor):
        abort(404)
    enrolled = is_enrolled(course)
    done = set()
    if enrolled and current_user.is_authenticated:
        done = {p.lesson_id for p in LessonProgress.query.filter_by(user_id=current_user.id)}
    quizzes = [q for q in course.quizzes if q.published or (current_user.is_authenticated and current_user.is_instructor)]
    cert, eligible, missing = None, False, []
    if enrolled and current_user.is_authenticated and not current_user.is_instructor:
        cert = Certificate.query.filter_by(user_id=current_user.id, course_id=course.id).first()
        eligible, missing = cert_svc.eligibility(current_user, course)
    return render_template(
        "courses/detail.html", course=course, enrolled=enrolled, done=done, quizzes=quizzes,
        cert=cert, eligible=eligible, missing=missing,
    )


@bp.route("/courses/<int:course_id>/enroll", methods=["POST"])
@login_required
def enroll(course_id):
    course = db.get_or_404(Course, course_id)
    if not Enrollment.query.filter_by(user_id=current_user.id, course_id=course.id).first():
        db.session.add(Enrollment(user_id=current_user.id, course_id=course.id))
        db.session.commit()
        flash(f"Enrolled in {course.title}.", "success")
    return redirect(url_for("courses.detail", course_id=course.id))


@bp.route("/lessons/<int:lesson_id>")
@login_required
def lesson(lesson_id):
    lesson = db.get_or_404(Lesson, lesson_id)
    if not is_enrolled(lesson.course):
        flash("Enroll in the course to view lessons.", "info")
        return redirect(url_for("courses.detail", course_id=lesson.course_id))
    done = LessonProgress.query.filter_by(user_id=current_user.id, lesson_id=lesson.id).first() is not None
    return render_template("courses/lesson.html", lesson=lesson, done=done, chat_lesson_id=lesson.id)


@bp.route("/lessons/<int:lesson_id>/complete", methods=["POST"])
@login_required
def complete(lesson_id):
    lesson = db.get_or_404(Lesson, lesson_id)
    if not is_enrolled(lesson.course):
        abort(403)
    if not LessonProgress.query.filter_by(user_id=current_user.id, lesson_id=lesson.id).first():
        db.session.add(LessonProgress(user_id=current_user.id, lesson_id=lesson.id))
        db.session.commit()
    return redirect(url_for("courses.detail", course_id=lesson.course_id))
