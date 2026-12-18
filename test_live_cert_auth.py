from app.extensions import db
from app.models import Attempt, Certificate, LessonProgress, Lesson, LiveSession
from app.services import certificates as certs
from app.services import live_engine as live
from app.services import quiz_engine as eng
from conftest import login, mk_user


# ------------------------------------------------------------ college login
def test_domain_restriction_and_invite_code(client, app):
    app.config["ALLOWED_EMAIL_DOMAINS"] = ["college.edu"]
    app.config["INSTRUCTOR_INVITE_CODE"] = "SECRET1"
    d = {"name": "A", "password": "password123", "role": "student"}
    assert b"college email" in client.post("/register", data={**d, "email": "a@gmail.com"}).data
    assert b"college email" in client.post("/register", data={**d, "email": "a@evilcollege.edu"}).data
    assert client.post("/register", data={**d, "email": "a@cs.college.edu"}).status_code == 302
    client.post("/logout")
    t = {**d, "role": "instructor", "email": "t@college.edu"}
    assert b"invite code" in client.post("/register", data={**t, "invite": "nope"}).data
    assert client.post("/register", data={**t, "invite": "SECRET1"}).status_code == 302


# ------------------------------------------------------------- certificates
def test_certificate_requires_lessons_and_passed_quiz(client, world):
    s, c, quiz, q = world["student"], world["course"], world["quiz"], world["q"]
    l = Lesson(course_id=c.id, title="L1", position=1)
    db.session.add(l); db.session.commit()
    ok, missing = certs.eligibility(s, c)
    assert not ok and len(missing) == 2
    assert certs.issue(s, c) is None
    db.session.add(LessonProgress(user_id=s.id, lesson_id=l.id)); db.session.commit()
    a = eng.start_attempt(quiz, s)
    for key in ("single", "multi", "tf"):
        eng.save_answer(a, q[key].id, selected=[o.id for o in q[key].options if o.is_correct])
    eng.save_answer(a, q["short"].id, text="print")
    eng.finalize_attempt(a)
    cert = certs.issue(s, c)
    assert cert and certs.issue(s, c).id == cert.id  # idempotent
    assert client.get(f"/verify/{cert.code}").status_code == 200   # public verification
    assert b"Print" not in client.get(f"/verify/{cert.code}").data  # only the owner sees print button
    assert client.get("/verify/NOPE").status_code == 404


def test_claim_route_blocked_when_ineligible(client, world):
    login(client, "student@x.com")
    r = client.post(f"/courses/{world['course'].id}/certificate", follow_redirects=True)
    assert b"requirements" in r.data


# ---------------------------------------------------------------- live quiz
def test_live_engine_scoring_and_flow(world):
    quiz, teacher, student, q = world["quiz"], world["teacher"], world["student"], world["q"]
    s = live.create_session(quiz, teacher, 20)
    p = live.join(s, student)
    live.host_action(s, "start")
    assert s.state == "question"
    qid = s.question_ids[0]
    question = next(x for x in quiz.questions if x.id == qid)
    right = [o.id for o in question.options if o.is_correct]
    ok, pts = live.submit_answer(s, p, right, "print" if question.qtype == "short" else "")
    assert ok and 500 <= pts <= 1000
    try:
        live.submit_answer(s, p, right, "")
        assert False
    except live.LiveError:
        pass
    assert s.state == "reveal"          # everyone answered -> auto reveal
    for _ in range(len(s.question_ids) * 2):
        if s.state == "finished":
            break
        live.host_action(s, "reveal" if s.state == "question" else "next")
    assert s.state == "finished"


def test_live_http_hides_answers_and_enforces_roles(client, world):
    quiz = world["quiz"]
    login(client, "teacher@x.com")
    code = client.post(f"/live/create/{quiz.id}", data={"seconds": 20}).headers["Location"].split("/")[-1]
    client.post("/logout")
    login(client, "student@x.com")
    assert client.post("/live/join", data={"code": code}).status_code == 302
    assert client.post(f"/live/api/{code}/host", json={"action": "start"}).status_code == 403
    client.post("/logout")
    login(client, "teacher@x.com")
    assert client.post(f"/live/api/{code}/host", json={"action": "start"}).get_json()["ok"]
    client.post("/logout")
    login(client, "student@x.com")
    st = client.get(f"/live/api/{code}/state").get_json()
    assert st["state"] == "question" and "correct_ids" not in st["question"] and "correct_text" not in st["question"]
    assert "is_correct" not in str(st["question"])
    client.post("/logout")
    mk_user("stranger@x.com"); login(client, "stranger@x.com")
    assert client.get(f"/live/api/{code}/state").status_code == 403


# ------------------------------------------------------------ certificate emails
def _earn_everything(world):
    from app.models import Lesson, LessonProgress
    s, c, quiz, q = world["student"], world["course"], world["quiz"], world["q"]
    l = Lesson(course_id=c.id, title="L1", position=1)
    db.session.add(l); db.session.commit()
    db.session.add(LessonProgress(user_id=s.id, lesson_id=l.id)); db.session.commit()
    a = eng.start_attempt(quiz, s)
    for key in ("single", "multi", "tf"):
        eng.save_answer(a, q[key].id, selected=[o.id for o in q[key].options if o.is_correct])
    eng.save_answer(a, q["short"].id, text="print")
    eng.finalize_attempt(a)


def test_certificate_email_sent_once(client, world):
    from app.services import mailer
    mailer.outbox.clear()
    _earn_everything(world)
    login(client, "student@x.com")
    cid = world["course"].id
    assert client.post(f"/courses/{cid}/certificate").status_code == 302
    assert len(mailer.outbox) == 1
    m = mailer.outbox[0]
    assert m["To"] == "student@x.com" and "Your certificate" in m["Subject"]
    code = Certificate.query.one().code
    assert code in m.get_body(("plain",)).get_content() and f"/verify/{code}" in m.get_body(("plain",)).get_content()
    client.post(f"/courses/{cid}/certificate")  # claiming again must not email again
    assert len(mailer.outbox) == 1


def test_no_email_when_not_eligible(client, world):
    from app.services import mailer
    mailer.outbox.clear()
    login(client, "student@x.com")
    client.post(f"/courses/{world['course'].id}/certificate")
    assert mailer.outbox == []


def test_mail_headers_cannot_be_injected():
    from app.services import mailer
    m = mailer.build_message({}, "a@b.com", "Hi\r\nBcc: evil@x.com", "body")
    assert "\n" not in m["Subject"] and m["Bcc"] is None


# --------------------------------------------------------------- webcam proctoring
import base64

JPEG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 200).decode()


def _start(client, world):
    login(client, "student@x.com")
    r = client.post(f"/quizzes/{world['quiz'].id}/start")
    return int(r.headers["Location"].rstrip("/").split("/")[-1])


def test_webcam_quiz_page_and_snapshot_flow(client, world):
    from app.models import ProctorSnapshot
    world["quiz"].require_webcam = True
    db.session.commit()
    aid = _start(client, world)
    page = client.get(f"/attempts/{aid}").data
    assert b'id="cam"' in page and b'data-webcam="1"' in page
    ok = client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:image/jpeg;base64," + JPEG})
    assert ok.get_json()["ok"] and ProctorSnapshot.query.count() == 1
    again = client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:image/jpeg;base64," + JPEG}).get_json()
    assert again.get("skipped") and ProctorSnapshot.query.count() == 1  # rate limited (10 s gap)
    bad = base64.b64encode(b"<script>alert(1)</script>").decode()
    assert client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:image/jpeg;base64," + bad}).status_code == 400
    assert client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:text/html;base64," + JPEG}).status_code == 400


def test_snapshots_rejected_when_not_required_or_foreign(client, world):
    aid = _start(client, world)  # quiz has no webcam requirement
    assert client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:image/jpeg;base64," + JPEG}).status_code == 400
    world["quiz"].require_webcam = True
    db.session.commit()
    client.post("/logout")
    mk_user("other2@x.com"); login(client, "other2@x.com")
    assert client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:image/jpeg;base64," + JPEG}).status_code == 403


def test_only_owning_instructor_sees_snapshots(client, world):
    from app.models import ProctorSnapshot
    world["quiz"].require_webcam = True
    db.session.commit()
    aid = _start(client, world)
    client.post(f"/api/attempts/{aid}/snapshot", json={"image": "data:image/jpeg;base64," + JPEG})
    sid = ProctorSnapshot.query.one().id
    assert client.get(f"/manage/snapshots/{sid}.jpg").status_code == 403          # the student cannot
    client.post("/logout"); mk_user("t3@x.com", "instructor"); login(client, "t3@x.com")
    assert client.get(f"/manage/snapshots/{sid}.jpg").status_code == 403          # nor another instructor
    assert client.get(f"/manage/attempts/{aid}/proctor").status_code == 403
    client.post("/logout"); login(client, "teacher@x.com")
    r = client.get(f"/manage/snapshots/{sid}.jpg")
    assert r.status_code == 200 and r.mimetype == "image/jpeg"
    assert client.get(f"/manage/attempts/{aid}/proctor").status_code == 200
    assert client.get(f"/manage/quizzes/{world['quiz'].id}/analytics").status_code == 200


def test_old_database_gets_webcam_column(tmp_path):
    import sqlite3
    from app import create_app
    from config import Config
    dbfile = tmp_path / "old.db"
    con = sqlite3.connect(dbfile)
    con.execute("CREATE TABLE quiz (id INTEGER PRIMARY KEY, course_id INT, title TEXT)")
    con.execute("CREATE TABLE lesson (id INTEGER PRIMARY KEY, course_id INT, title TEXT, content TEXT, position INT)")
    con.commit(); con.close()
    class C(Config):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{dbfile}"
        TESTING = True
    create_app(C)
    cols = [r[1] for r in sqlite3.connect(dbfile).execute("PRAGMA table_info(quiz)")]
    assert "require_webcam" in cols


# ------------------------------------------------------- live quiz cameras (WebRTC signalling)
def _live_cam_session(client, world, webcam=True):
    login(client, "teacher@x.com")
    data = {"seconds": 20}
    if webcam:
        data["webcam"] = "on"
    code = client.post(f"/live/create/{world['quiz'].id}", data=data).headers["Location"].split("/")[-1]
    client.post("/logout"); login(client, "student@x.com")
    client.post("/live/join", data={"code": code})
    return code


def test_live_camera_pages_and_signalling_roundtrip(client, world):
    code = _live_cam_session(client, world)
    assert b'data-webcam="1"' in client.get(f"/live/play/{code}").data and b"live_cam.js" in client.get(f"/live/play/{code}").data
    offer = {"kind": "offer", "conn": "abc123def456", "payload": {"type": "offer", "sdp": "v=0"}}
    assert client.post(f"/live/api/{code}/signal", json=offer).get_json()["ok"]
    assert client.post(f"/live/api/{code}/signal", json={**offer, "kind": "answer"}).status_code == 400   # players can't answer
    client.post("/logout"); login(client, "teacher@x.com")
    sigs = client.get(f"/live/api/{code}/signals?after=0").get_json()["signals"]
    assert len(sigs) == 1 and sigs[0]["name"] == "Student" and sigs[0]["kind"] == "offer"
    sid = sigs[0]["from"]
    ans = {"kind": "answer", "conn": "abc123def456", "payload": {"type": "answer", "sdp": "v=0"}, "to": sid}
    assert client.post(f"/live/api/{code}/signal", json=ans).get_json()["ok"]
    assert client.post(f"/live/api/{code}/signal", json={**ans, "to": 99999}).status_code == 400            # not a player
    assert client.get(f"/live/api/{code}/signals?after={sigs[0]['id']}").get_json()["signals"] == []        # host got no new mail
    client.post("/logout"); login(client, "student@x.com")
    mine = client.get(f"/live/api/{code}/signals?after=0").get_json()["signals"]
    assert [m["kind"] for m in mine] == ["answer"]                                                           # student sees only its own


def test_live_signalling_requires_webcam_session_and_membership(client, world):
    code = _live_cam_session(client, world, webcam=False)
    r = client.post(f"/live/api/{code}/signal", json={"kind": "offer", "conn": "abc123def456", "payload": {}})
    assert r.status_code == 400
    assert b"live_cam.js" not in client.get(f"/live/play/{code}").data
    client.post("/logout")
    mk_user("nobody@x.com"); login(client, "nobody@x.com")
    assert client.post(f"/live/api/{code}/signal", json={"kind": "offer", "conn": "abc123def456", "payload": {}}).status_code == 403
    assert client.get(f"/live/api/{code}/signals?after=0").status_code == 403


def test_live_signal_validation(client, world):
    code = _live_cam_session(client, world)
    bad = [{"kind": "evil", "conn": "abc123def456", "payload": {}}, {"kind": "offer", "conn": "x", "payload": {}},
           {"kind": "offer", "conn": "abc123def456", "payload": {"sdp": "A" * 20000}}]
    assert [client.post(f"/live/api/{code}/signal", json=b).status_code for b in bad] == [400, 400, 400]
