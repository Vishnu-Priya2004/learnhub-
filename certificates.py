from flask import Blueprint, abort, current_app, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from .extensions import db
from .models import Certificate, Course
from .services import certificates as svc
from .services import notifications

bp = Blueprint("certificates", __name__)


@bp.route("/courses/<int:course_id>/certificate", methods=["POST"])
@login_required
def claim(course_id):
    course = db.get_or_404(Course, course_id)
    existed = Certificate.query.filter_by(user_id=current_user.id, course_id=course.id).first() is not None
    cert = svc.issue(current_user, course)
    if cert and not existed:  # email only the first time it is issued
        notifications.certificate_issued(
            current_app._get_current_object(), cert, url_for("certificates.view", code=cert.code, _external=True)
        )
        flash("Certificate issued! We've emailed you a link to it.", "success")
    if not cert:
        flash("You haven't met all the requirements for this certificate yet.", "danger")
        return redirect(url_for("courses.detail", course_id=course.id))
    return redirect(url_for("certificates.view", code=cert.code))


@bp.route("/verify/<code>")
def view(code):
    """Public page: anyone holding the code can verify the certificate (printable to PDF from the browser)."""
    cert = Certificate.query.filter_by(code=code.upper()).first()
    if not cert:
        abort(404)
    return render_template(
        "certificates/view.html", cert=cert, institution=current_app.config["INSTITUTION_NAME"],
        is_owner=current_user.is_authenticated and current_user.id == cert.user_id,
    )
