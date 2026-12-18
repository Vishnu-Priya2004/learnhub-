from flask import Blueprint, current_app, jsonify, request, url_for
from flask_login import current_user, login_required

from .services import chatbot

bp = Blueprint("chat", __name__, url_prefix="/chat")


@bp.route("/api", methods=["POST"])
@login_required
def api():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    if not message:
        return jsonify(error="Type a question first."), 400
    if len(message) > 500:
        return jsonify(error="Please keep your question under 500 characters."), 400
    if chatbot.rate_limited(current_user.id):
        return jsonify(error="You're asking too fast. Please wait a moment."), 429
    history = data.get("history") if isinstance(data.get("history"), list) else []
    to_int = lambda v: int(v) if str(v).isdigit() else None
    result = chatbot.answer(
        current_user, message, history, current_app.config,
        course_id=to_int(data.get("course_id")), lesson_id=to_int(data.get("lesson_id")),
    )
    return jsonify(
        reply=result["reply"], mode=result["mode"],
        sources=[{"title": l.title, "url": url_for("courses.lesson", lesson_id=l.id)} for l in result["sources"]],
    )
