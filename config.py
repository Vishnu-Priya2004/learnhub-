import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-change-me-in-production")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "elearn.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # College-only sign-up: comma separated, e.g. "mycollege.edu,students.mycollege.edu" (empty = anyone)
    ALLOWED_EMAIL_DOMAINS = [
        d.strip().lower().lstrip("@") for d in os.environ.get("ALLOWED_EMAIL_DOMAINS", "").split(",") if d.strip()
    ]
    # If set, people registering as instructors must enter this code
    INSTRUCTOR_INVITE_CODE = os.environ.get("INSTRUCTOR_INVITE_CODE", "")
    INSTITUTION_NAME = os.environ.get("INSTITUTION_NAME", "MIT Mysore")
    MAX_CONTENT_LENGTH = 120 * 1024 * 1024  # lesson video uploads
    UPLOAD_DIR = os.path.join(BASE_DIR, "app", "static", "uploads")
    # Email (certificate notifications). Leave SMTP_HOST empty to just log emails to the console.
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_SSL = os.environ.get("SMTP_SSL", "") in ("1", "true", "True")  # implicit TLS (port 465)
    MAIL_FROM = os.environ.get("MAIL_FROM", "")
    # WebRTC ICE servers for live-quiz cameras (JSON list). Add a TURN server for restrictive college networks.
    RTC_ICE_SERVERS = os.environ.get("RTC_ICE_SERVERS", '[{"urls":"stun:stun.l.google.com:19302"}]')
    # Chatbot: set ANTHROPIC_API_KEY to enable Claude answers; otherwise it answers from lesson notes offline
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    CHATBOT_MODEL = os.environ.get("CHATBOT_MODEL", "claude-sonnet-5-5")
    # Seconds of grace after the quiz deadline before an answer is rejected
    QUIZ_GRACE_SECONDS = 5


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    ALLOWED_EMAIL_DOMAINS = []
    INSTRUCTOR_INVITE_CODE = ""
    ANTHROPIC_API_KEY = ""
    UPLOAD_DIR = os.path.join(BASE_DIR, "instance_test_uploads")
    SECRET_KEY = "test"
