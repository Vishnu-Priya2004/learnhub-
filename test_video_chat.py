import io

from app.extensions import db
from app.models import Lesson
from app.services import chatbot
from app.services.media import clean_video_url, video_info
from conftest import login, mk_user


def test_video_url_validation_and_embed():
    assert clean_video_url("javascript:alert(1)") == ""
    assert clean_video_url("data:text/html,x") == ""
    assert clean_video_url("/static/../secret") == ""
    assert clean_video_url("/static/videos/a.mp4") == "/static/videos/a.mp4"
    assert video_info("https://youtu.be/dQw4w9WgXcQ")["kind"] == "youtube"
    assert video_info("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=5")["src"].endswith("/embed/dQw4w9WgXcQ")
    assert video_info("https://www.youtube.com/watch?v=\"><script>")["kind"] == "file"  # bad id is not embedded as YouTube
    assert video_info("https://cdn.example.com/v.mp4")["kind"] == "file"


def _lesson(world, content, title="Encapsulation"):
    l = Lesson(course_id=world["course"].id, title=title, content=content, position=1)
    db.session.add(l); db.session.commit()
    return l


def test_lesson_page_shows_video_and_instructor_can_set_it(client, world):
    l = _lesson(world, "Hide state behind private fields and use getters.")
    login(client, "teacher@x.com")
    bad = client.post(f"/manage/lessons/{l.id}/video", data={"video_url": "javascript:alert(1)"}, follow_redirects=True)
    assert b"must start with https" in bad.data
    client.post(f"/manage/lessons/{l.id}/video", data={"video_url": "https://youtu.be/dQw4w9WgXcQ"})
    client.post("/logout"); login(client, "student@x.com")
    html = client.get(f"/lessons/{l.id}").data
    assert b"youtube-nocookie.com/embed/dQw4w9WgXcQ" in html and b"chatbot" in html


def test_video_upload_rejects_wrong_type(client, world):
    l = _lesson(world, "x" * 40)
    login(client, "teacher@x.com")
    r = client.post(f"/manage/lessons/{l.id}/video", data={"video_file": (io.BytesIO(b"hi"), "evil.html")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert b".mp4 or .webm" in r.data


def test_students_cannot_set_videos(client, world):
    l = _lesson(world, "x" * 40)
    login(client, "student@x.com")
    assert client.post(f"/manage/lessons/{l.id}/video", data={"video_url": "https://a.com/v.mp4"}).status_code == 403


def test_chatbot_answers_from_notes_and_hides_quiz(client, world):
    _lesson(world, "Encapsulation means hiding the internal state of an object behind private fields.\n\n"
                   "Inheritance lets one class reuse another class using the extends keyword.")
    login(client, "student@x.com")
    r = client.post("/chat/api", json={"message": "What is encapsulation?"}).get_json()
    assert "private fields" in r["reply"] and r["mode"] == "notes" and r["sources"]
    # quiz content (question text 's', 'm' etc.) never leaks into context
    chunks = chatbot.build_chunks(chatbot.visible_courses(world["student"]))
    assert all("correct" not in c["text"].lower() for c in chunks)
    miss = client.post("/chat/api", json={"message": "quantum chromodynamics"}).get_json()
    assert "couldn't find" in miss["reply"]


def test_chatbot_limits_auth_and_enrolment(client, world):
    assert client.post("/chat/api", json={"message": "hi"}).status_code == 302  # login required
    _lesson(world, "Encapsulation means hiding the internal state of an object.")
    mk_user("outsider@x.com"); login(client, "outsider@x.com")  # not enrolled: no access to course notes
    r = client.post("/chat/api", json={"message": "What is encapsulation?"}).get_json()
    assert "couldn't find" in r["reply"] or "not enrolled" in r["reply"]
    assert client.post("/chat/api", json={"message": ""}).status_code == 400
    assert client.post("/chat/api", json={"message": "x" * 501}).status_code == 400
    chatbot._hits.clear()
    codes = [client.post("/chat/api", json={"message": "encapsulation"}).status_code for _ in range(22)]
    assert codes[-1] == 429
    chatbot._hits.clear()


def test_chatbot_falls_back_when_claude_unavailable(client, world, app, monkeypatch):
    _lesson(world, "Encapsulation means hiding the internal state of an object behind private fields.")
    app.config["ANTHROPIC_API_KEY"] = "sk-test"
    def boom(*a, **k): raise TimeoutError()
    monkeypatch.setattr(chatbot, "ask_claude", boom)
    login(client, "student@x.com")
    r = client.post("/chat/api", json={"message": "explain encapsulation"}).get_json()
    assert r["mode"] == "notes" and "private fields" in r["reply"]
    monkeypatch.setattr(chatbot, "ask_claude", lambda *a, **k: "Claude says hi")
    assert client.post("/chat/api", json={"message": "explain encapsulation"}).get_json()["mode"] == "claude"
    chatbot._hits.clear()
