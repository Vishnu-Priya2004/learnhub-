from flask import Flask, render_template

from config import Config

from .extensions import csrf, db, login_manager


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .auth import bp as auth_bp
    from .certificates import bp as cert_bp
    from .live import bp as live_bp
    from .chat import bp as chat_bp
    from .courses import bp as courses_bp
    from .instructor import bp as instructor_bp
    from .quiz import bp as quiz_bp

    for bp in (auth_bp, courses_bp, quiz_bp, instructor_bp, cert_bp, live_bp, chat_bp):
        app.register_blueprint(bp)

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("error.html", code=403, msg="You don't have access to this page."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("error.html", code=404, msg="Page not found."), 404

    @app.context_processor
    def brand():
        name = app.config["INSTITUTION_NAME"]
        head, _, tail = name.rpartition(" ")
        return {"institution": name, "brand_head": (head + " ") if head else "", "brand_tail": tail}

    @app.template_filter("mmss")
    def mmss(seconds):
        seconds = int(seconds or 0)
        return f"{seconds // 60}:{seconds % 60:02d}"

    from .services.media import video_info

    app.jinja_env.filters["video_info"] = video_info

    with app.app_context():
        db.create_all()
        _ensure_columns()
    return app


def _ensure_columns():
    """Tiny auto-migration so databases created by an older version gain new columns."""
    from sqlalchemy import inspect, text

    cols = {c["name"] for c in inspect(db.engine).get_columns("lesson")}
    if "video_url" not in cols:
        db.session.execute(text("ALTER TABLE lesson ADD COLUMN video_url VARCHAR(500) DEFAULT ''"))
        db.session.commit()
    lcols = {c["name"] for c in inspect(db.engine).get_columns("live_session")}
    if "webcam" not in lcols:
        db.session.execute(text("ALTER TABLE live_session ADD COLUMN webcam BOOLEAN DEFAULT 0"))
        db.session.commit()
    qcols = {c["name"] for c in inspect(db.engine).get_columns("quiz")}
    if "require_webcam" not in qcols:
        db.session.execute(text("ALTER TABLE quiz ADD COLUMN require_webcam BOOLEAN DEFAULT 0"))
        db.session.commit()
