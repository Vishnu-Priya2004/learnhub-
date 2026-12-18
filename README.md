# MIT Mysore E-Learning — E-Learning Platform with an Advanced Quiz Module

Python full-stack internship project: **Flask + SQLAlchemy + Jinja2 + vanilla JS** (SQLite by default).

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python seed.py          # demo data (optional)
python run.py           # http://127.0.0.1:5000
python -m pytest        # run the test-suite
```

Demo logins (after `seed.py`): `teacher@example.com` / `student@example.com`, password `password123`.

Environment variables: `SECRET_KEY` (set this in production), `DATABASE_URL` (e.g. a PostgreSQL URL).
Docker: `docker build -t learnhub . && docker run -p 8000:8000 learnhub`.

## Features

**Platform:** registration/login with roles (student, instructor, admin), course catalogue with search,
enrolment, lessons with completion tracking, student dashboard with progress bars and a score-trend chart.

**Quiz module**
- 4 question types: single choice, multiple choice, true/false, short answer (several accepted answers)
- Server-enforced **timer** (deadline stored in DB, auto-submit on expiry, late answers rejected, refresh-safe resume)
- **Autosave** of every answer (AJAX), question navigator, "mark for review", keyboard arrows
- **Randomisation:** shuffled questions and options per attempt, plus random subset drawn from a question pool
- **Scoring:** per-question points, partial credit on multiple choice, optional negative marking, pass mark
- **Attempt limits**, attempt history, detailed review with correct answers and explanations (can be hidden)
- **Leaderboard** (best attempt per student, ties broken by time)
- **Integrity signal:** tab/window switches are counted and flagged to the instructor
- **Google Forms import:** run the bundled Apps Script (`app/static/google_forms_exporter.gs`) on a Google Form, download the generated Sheet as CSV and upload it (Quiz -> Import from Google Forms). Choice questions, checkboxes and correct answers carry over; for short-answer questions fill the `Correct` cell by hand (Google's API doesn't expose it)
- **Instructor tools:** question editor, **CSV bulk import** (sample provided), **CSV results export**
  (formula-injection safe), **analytics** (pass rate, score histogram, per-question % correct / skipped)

## Certificates, college login, live quizzes

- **Certificates:** a student who completes every lesson and passes every published quiz in a course can claim a
  certificate (`/verify/<code>`): printable / Save-as-PDF from the browser, with a unique ID. The same URL is a public verification page.
- **College-only sign-up:** set `ALLOWED_EMAIL_DOMAINS=mycollege.edu` (comma-separated, subdomains allowed) and optionally
  `INSTRUCTOR_INVITE_CODE=...` so only staff can register as instructors. `INSTITUTION_NAME` (default "MIT Mysore") is the site name in the header/footer and on certificates.
  Limitation: this checks the email *domain* only. Without email verification (SMTP) or Google/Microsoft SSO it
  does not prove the person owns that mailbox.
- **Live quiz (Kahoot-style):** instructor opens a quiz -> **Host live quiz**; students use **Join live quiz** and the 6-letter code.
  Host controls the pace; points = up to 1000 scaled by speed (partial credit on multiple choice); live leaderboard.
  Clients poll once a second and state is in the DB, so it needs no WebSocket server. Correct answers are never sent to players before the reveal.

## Lesson videos and study chatbot
- **Lesson videos:** each lesson can show a video. Instructors set a YouTube link, any https .mp4 link, or upload an .mp4/.webm file
  (Manage course -> Lessons). The Java course ships with 5 narrated, captioned videos in `app/static/videos/`
  (the voice is synthetic text-to-speech). Older databases are upgraded automatically on start-up.
- **Chatbot:** a floating "Ask" button for logged-in users. By default it answers offline by searching the lesson notes of the
  student's own courses (it knows which lesson is open, can summarise it and list topics) and never uses quiz questions.
  Set `ANTHROPIC_API_KEY` (and optionally `CHATBOT_MODEL`) to let Claude write the answers, grounded in the same notes;
  if the API is unreachable it falls back to the offline mode. 20 questions per minute per user.

## Sample course: Java Programming for Beginners
`python seed.py` also creates this course (5 lessons: fundamentals, OOP, exception handling, collections, problem solving)
with an 18-question quiz. `seed_data/java_quiz_import.csv` holds the same questions for the Google Forms / CSV importer.
It is safe to re-run `seed.py` on an existing database; it only adds what is missing.

## Email notifications
When a student claims a certificate they get an email with the certificate ID and a link (sent once, in the background; a
mail failure never blocks the certificate). Configure SMTP with environment variables, for example Gmail with an app password:

```
SMTP_HOST=smtp.gmail.com  SMTP_PORT=587  SMTP_USER=you@gmail.com  SMTP_PASSWORD=<app password>  MAIL_FROM="MIT Mysore <you@gmail.com>"
```
(Windows: use `set NAME=value` for each.) Use `SMTP_SSL=1` with port 465 for implicit TLS. With no `SMTP_HOST` the email is only
written to the console log, which is handy for development. For correct links in emails, open the site by its real address.

## Webcam proctoring
Tick **Require webcam** in a quiz's settings. Students must allow camera access; their live camera preview stays visible beside
the timer, a snapshot (small JPEG) is saved every 30 s, and the instructor sees them under Analytics -> Attempts -> *n snapshots*
(only the instructor who owns the course can open them; they are deleted with the attempt). Camera access works only on
`https://` or `http://localhost` / `127.0.0.1`; a plain `http://192.168.x.x` address is blocked by the browser, so deploy behind HTTPS
for real exams. Tell students about it beforehand: it records images of them (check your college's privacy policy).

## Live quiz: student cameras (WebRTC)
When hosting a live quiz, tick **📷 student cameras**. Each student must allow camera access; their camera then appears as a
tile (with their name) on the host's screen. Video goes browser-to-browser via WebRTC; the Flask app only relays the
connection handshake (`app/live.py`, `static/js/live_cam.js`). Nothing is recorded, and students do not see each other.
- Needs `https://` or `http://localhost` (browser rule for cameras), same as quiz proctoring.
- The default STUN server is Google's public one. On networks that block peer-to-peer traffic (some college Wi-Fi), add a TURN
  server: `RTC_ICE_SERVERS='[{"urls":"stun:stun.l.google.com:19302"},{"urls":"turn:turn.example.com:3478","username":"u","credential":"p"}]'`
- The host's browser receives every video, so keep it to roughly 30 students per session.

## Project layout

```
run.py  seed.py  config.py
app/
  __init__.py        app factory
  models.py          SQLAlchemy models
  auth.py courses.py quiz.py instructor.py     blueprints
  services/quiz_engine.py                      grading, attempts, analytics (all business logic)
  templates/  static/
tests/               pytest: engine unit tests + HTTP/permission tests
```

## Security notes
CSRF protection on all forms and AJAX (Flask-WTF), hashed passwords, ownership checks on every
instructor/attempt route, open-redirect protection on login, answer options validated server-side.

## Ideas to extend (good internship tasks)
- Flask-Migrate (Alembic) migrations; REST/JWT API; email verification and password reset
- Question categories/tags and per-student adaptive difficulty; image questions
- Real SSO (Google/Microsoft OAuth) and email verification; WebSocket upgrade for live quizzes; server-side PDF certificates
- Manual grading for essay questions; proctoring with webcam snapshots
- Known limitation: editing a question's options after attempts exist replaces the option rows, so old
  attempt reviews for that question lose their option labels.
