"""Populate the database with demo users, a course and a quiz.  Usage: python seed.py"""
from app import create_app
from app.extensions import db
from app.models import Course, Enrollment, Lesson, Option, Question, Quiz, User


def opts(*pairs):
    return [Option(text=t, is_correct=c) for t, c in pairs]


def seed_java(teacher, student):
    from seed_data import java_course as J

    existing = Course.query.filter_by(title=J.TITLE).first()
    if existing:
        for l in existing.lessons:  # backfill lesson videos on databases seeded by an older version
            if not l.video_url and 1 <= l.position <= len(J.LESSONS):
                l.video_url = f"/static/videos/java-lesson-{l.position}.mp4"
        db.session.commit()
        print("Java course already seeded (lesson videos linked).")
        return
    course = Course(title=J.TITLE, description=J.DESCRIPTION, instructor_id=teacher.id)
    db.session.add(course)
    db.session.commit()
    for i, (title, content) in enumerate(J.LESSONS, start=1):
        db.session.add(Lesson(course_id=course.id, position=i, title=title, content=content,
                              video_url=f"/static/videos/java-lesson-{i}.mp4"))
    quiz = Quiz(course_id=course.id, **J.QUIZ)
    db.session.add(quiz)
    db.session.commit()
    for qtype, diff, pts, text, options, expl in J.QUESTIONS:
        db.session.add(Question(quiz_id=quiz.id, qtype=qtype, difficulty=diff, points=pts, text=text,
                                explanation=expl, options=[Option(text=t, is_correct=c) for t, c in options]))
    db.session.add(Enrollment(user_id=student.id, course_id=course.id))
    db.session.commit()
    print(f"Seeded course: {J.TITLE} ({len(J.LESSONS)} lessons, {len(J.QUESTIONS)} quiz questions)")


def main():
    app = create_app()
    with app.app_context():
        teacher = User.query.filter_by(email="teacher@example.com").first()
        student = User.query.filter_by(email="student@example.com").first()
        if not teacher:
            teacher = User(name="Tina Teacher", email="teacher@example.com", role="instructor")
            teacher.set_password("password123")
            db.session.add(teacher)
        if not student:
            student = User(name="Sam Student", email="student@example.com", role="student")
            student.set_password("password123")
            db.session.add(student)
        db.session.commit()
        seed_java(teacher, student)
        if Course.query.filter_by(title="Python Fundamentals").first():
            print("Python course already seeded.")
            return

        course = Course(
            title="Python Fundamentals",
            description="Learn Python from scratch: syntax, data types, functions and more.",
            instructor_id=teacher.id,
        )
        db.session.add(course)
        db.session.commit()
        db.session.add_all(
            [
                Lesson(course_id=course.id, position=1, title="Variables and types",
                       content="Python is dynamically typed. Common types: int, float, str, bool, list, tuple, dict, set."),
                Lesson(course_id=course.id, position=2, title="Functions",
                       content="Define functions with `def`. Use return to send back a value."),
            ]
        )
        quiz = Quiz(course_id=course.id, title="Python Basics Quiz", description="Check your understanding.",
                    time_limit_min=5, pass_percent=60, max_attempts=3, negative_marking=0.25)
        db.session.add(quiz)
        db.session.commit()
        qs = [
            Question(quiz_id=quiz.id, qtype="single", difficulty="easy", text="Which keyword defines a function?",
                     explanation="`def` starts a function definition.",
                     options=opts(("def", True), ("func", False), ("function", False), ("lambda", False))),
            Question(quiz_id=quiz.id, qtype="multiple", difficulty="medium", points=2,
                     text="Which of these types are mutable?", explanation="Lists, dicts and sets can change in place; tuples cannot.",
                     options=opts(("list", True), ("tuple", False), ("dict", True), ("set", True))),
            Question(quiz_id=quiz.id, qtype="truefalse", difficulty="easy", text="Python is statically typed.",
                     explanation="Python is dynamically typed.", options=opts(("True", False), ("False", True))),
            Question(quiz_id=quiz.id, qtype="short", difficulty="easy", text="Which built-in function prints to the console?",
                     explanation="print()", options=opts(("print", True), ("print()", True))),
            Question(quiz_id=quiz.id, qtype="single", difficulty="hard", points=2,
                     text="What does `len({'a': 1, 'b': 2})` return?", explanation="len() of a dict counts keys.",
                     options=opts(("1", False), ("2", True), ("3", False), ("Error", False))),
        ]
        db.session.add_all(qs)
        db.session.add(Enrollment(user_id=student.id, course_id=course.id))
        db.session.commit()
        print("Seeded. Instructor: teacher@example.com / password123   Student: student@example.com / password123")


if __name__ == "__main__":
    main()
