import hmac
from functools import wraps
from urllib.parse import urlparse

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from .extensions import db
from .models import User

bp = Blueprint("auth", __name__)


def instructor_required(f):
    @wraps(f)
    @login_required
    def wrapper(*a, **kw):
        if not current_user.is_instructor:
            abort(403)
        return f(*a, **kw)

    return wrapper


def _safe_next(target):
    """Only allow relative redirects (prevents open-redirect)."""
    if target and not urlparse(target).netloc and target.startswith("/"):
        return target
    return url_for("courses.dashboard")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = "instructor" if request.form.get("role") == "instructor" else "student"
        domains = current_app.config["ALLOWED_EMAIL_DOMAINS"]
        invite = current_app.config["INSTRUCTOR_INVITE_CODE"]
        domain = email.rsplit("@", 1)[-1]
        if not name or "@" not in email or len(password) < 8:
            flash("Enter a name, a valid email and a password of at least 8 characters.", "danger")
        elif domains and not any(domain == d or domain.endswith("." + d) for d in domains):
            flash("Please sign up with your college email (@" + ", @".join(domains) + ").", "danger")
        elif role == "instructor" and invite and not hmac.compare_digest(
            request.form.get("invite", "").encode(), invite.encode()
        ):
            flash("Invalid instructor invite code.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("That email is already registered.", "danger")
        else:
            u = User(name=name, email=email, role=role)
            u.set_password(password)
            db.session.add(u)
            db.session.commit()
            login_user(u)
            return redirect(url_for("courses.dashboard"))
    return render_template(
        "auth/register.html",
        domains=current_app.config["ALLOWED_EMAIL_DOMAINS"],
        need_invite=bool(current_app.config["INSTRUCTOR_INVITE_CODE"]),
    )


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and u.check_password(request.form.get("password", "")):
            login_user(u)
            return redirect(_safe_next(request.args.get("next")))
        flash("Invalid email or password.", "danger")
    return render_template("auth/login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("courses.index"))
