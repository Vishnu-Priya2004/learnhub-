"""Live quiz routes: host a session, join with a code, poll state, answer."""
import json
import re
from datetime import timedelta

from flask import Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .auth import instructor_required
from .extensions import db
from .models import LivePlayer, LiveSession, LiveSignal, Quiz, utcnow
from .services import live_engine as engine

bp = Blueprint("live", __name__, url_prefix="/live")


def _session(code):
    s = LiveSession.query.filter_by(code=code.upper()).first()
    if not s:
        abort(404)
    return s


@bp.route("/create/<int:quiz_id>", methods=["POST"])
@instructor_required
def create(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if quiz.course.instructor_id != current_user.id and current_user.role != "admin":
        abort(403)
    try:
        seconds = int(request.form.get("seconds", 20))
    except ValueError:
        seconds = 20
    try:
        s = engine.create_session(quiz, current_user, seconds, webcam=bool(request.form.get("webcam")))
    except engine.LiveError as e:
        flash(str(e), "danger")
        return redirect(url_for("instructor.quiz_manage", quiz_id=quiz.id))
    return redirect(url_for("live.host", code=s.code))


@bp.route("/host/<code>")
@instructor_required
def host(code):
    s = _session(code)
    if s.host_id != current_user.id:
        abort(403)
    return render_template("live/host.html", s=s, ice=_ice())


@bp.route("/join", methods=["GET", "POST"])
@login_required
def join():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        s = LiveSession.query.filter_by(code=code).first()
        if not s:
            flash("No live quiz with that code.", "danger")
        else:
            try:
                if s.host_id != current_user.id:
                    engine.join(s, current_user)
            except engine.LiveError as e:
                flash(str(e), "danger")
            else:
                dest = "live.host" if s.host_id == current_user.id else "live.play"
                return redirect(url_for(dest, code=s.code))
    return render_template("live/join.html")


@bp.route("/play/<code>")
@login_required
def play(code):
    s = _session(code)
    if s.host_id == current_user.id:
        return redirect(url_for("live.host", code=s.code))
    if not LivePlayer.query.filter_by(session_id=s.id, user_id=current_user.id).first():
        return redirect(url_for("live.join"))
    return render_template("live/play.html", s=s, ice=_ice())


@bp.route("/api/<code>/state")
@login_required
def state(code):
    s = _session(code)
    is_player = LivePlayer.query.filter_by(session_id=s.id, user_id=current_user.id).first() is not None
    if s.host_id != current_user.id and not is_player:
        abort(403)
    return jsonify(engine.state_for(s, current_user))


@bp.route("/api/<code>/answer", methods=["POST"])
@login_required
def answer(code):
    s = _session(code)
    p = LivePlayer.query.filter_by(session_id=s.id, user_id=current_user.id).first()
    if not p:
        abort(403)
    data = request.get_json(silent=True) or {}
    try:
        ok, points = engine.submit_answer(s, p, data.get("selected", []), data.get("text", ""))
    except (engine.LiveError, ValueError, TypeError) as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True)  # correctness is withheld until the reveal


@bp.route("/api/<code>/host", methods=["POST"])
@instructor_required
def host_action(code):
    s = _session(code)
    if s.host_id != current_user.id:
        abort(403)
    try:
        engine.host_action(s, (request.get_json(silent=True) or {}).get("action", ""))
    except engine.LiveError as e:
        return jsonify(ok=False, error=str(e)), 400
    return jsonify(ok=True)


# ------------------------------------------------- WebRTC signalling (student camera -> host)
MAX_SIGNAL_BYTES = 16_000
MAX_SIGNALS_PER_SESSION = 6000
CONN_RE = re.compile(r"^[A-Za-z0-9]{6,32}$")


def _ice():
    try:
        servers = json.loads(current_app.config.get("RTC_ICE_SERVERS") or "[]")
        return json.dumps(servers if isinstance(servers, list) else [])
    except ValueError:
        return "[]"


def _member(s):
    """'host' | 'player' for session members; anyone else gets 403."""
    if s.host_id == current_user.id:
        return "host"
    if LivePlayer.query.filter_by(session_id=s.id, user_id=current_user.id).first():
        return "player"
    abort(403)


@bp.route("/api/<code>/signal", methods=["POST"])
@login_required
def signal_send(code):
    s = _session(code)
    role = _member(s)
    if not s.webcam:
        return jsonify(ok=False, error="Cameras are not enabled for this session."), 400
    d = request.get_json(silent=True) or {}
    kind, conn, payload = d.get("kind"), str(d.get("conn", "")), d.get("payload")
    if kind not in ("offer", "answer", "ice") or not CONN_RE.match(conn) or not isinstance(payload, (dict, type(None))):
        return jsonify(ok=False, error="Bad signal."), 400
    # players talk only to the host; the host talks only to players of this session
    if role == "player":
        recipient = s.host_id
        if kind == "answer":
            return jsonify(ok=False, error="Players send offers and ICE only."), 400
    else:
        try:
            recipient = int(d.get("to"))
        except (TypeError, ValueError):
            return jsonify(ok=False, error="Missing recipient."), 400
        if not LivePlayer.query.filter_by(session_id=s.id, user_id=recipient).first() or kind == "offer":
            return jsonify(ok=False, error="Bad recipient."), 400
    raw = json.dumps(payload)
    if len(raw) > MAX_SIGNAL_BYTES:
        return jsonify(ok=False, error="Signal too large."), 400
    LiveSignal.query.filter(LiveSignal.session_id == s.id, LiveSignal.created_at < utcnow() - timedelta(minutes=10)).delete()
    if LiveSignal.query.filter_by(session_id=s.id).count() >= MAX_SIGNALS_PER_SESSION:
        return jsonify(ok=False, error="Too many signals."), 429
    db.session.add(LiveSignal(session_id=s.id, sender_id=current_user.id, recipient_id=recipient, kind=kind, conn=conn, payload=raw))
    db.session.commit()
    return jsonify(ok=True)


@bp.route("/api/<code>/signals")
@login_required
def signal_poll(code):
    s = _session(code)
    _member(s)
    try:
        after = int(request.args.get("after", 0))
    except ValueError:
        after = 0
    rows = (LiveSignal.query.filter(LiveSignal.session_id == s.id, LiveSignal.recipient_id == current_user.id, LiveSignal.id > after)
            .order_by(LiveSignal.id).limit(200).all())
    return jsonify(signals=[{"id": r.id, "from": r.sender_id, "name": r.sender.name, "kind": r.kind, "conn": r.conn,
                             "payload": json.loads(r.payload)} for r in rows])
