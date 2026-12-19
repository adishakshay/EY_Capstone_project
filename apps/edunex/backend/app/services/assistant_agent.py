"""Agent orchestrators for the AI Student & Faculty Assistants.

Two persona orchestrators share one design:

  StudentAgentOrchestrator   - EDUNEX AI Learning & Performance Assistant
  FacultyAgentOrchestrator   - EDUNEX AI Faculty Academic Analytics Assistant

Pipeline per turn (spec order):
  1. Receive the natural-language question.
  2. Resolve the caller's identity FROM THE JWT (student_id / faculty_id).
     A client-supplied id is never trusted, so every question is answered
     strictly inside the caller's own authorization scope.
  3. Classify the question dynamically - Gemini semantic classification
     first, keyword heuristic as fallback, GENERAL as the final fallback
     so a valid question is never rejected for not matching a category.
  4. Retrieve the authorized academic data with faculty/student-scoped,
     parameterized SQL (app.services.assistant_analytics). The existing
     shared-credential Genie space is NOT called directly because it has
     no row-level faculty/student isolation - the backend-controlled
     analytics service is the secured equivalent.
  5. Generate the final answer with the persona Gemini service, grounded
     in the retrieved data and the recent conversation turns.
  6. Persist both turns in the per-user history store (revalidating the
     identity from the token on every turn).

Course-material questions delegate to the EXISTING RAG learning assistant
(app.integrations.rag), which already enforces enrolment/teaching checks and
server-side document filters.
"""

from __future__ import annotations

import json
import logging

from fastapi import HTTPException

from app.core.security import CurrentUser
from app.integrations import rag
from app.services import assistant_analytics as analytics
from app.services import assistant_conversation as conversation
from app.services.assistant_gemini import (
    FacultyGeminiAnalysisService,
    GeminiStudentAnalysisService,
)

log = logging.getLogger("edunex.assistant.agent")

STUDENT_PERSONA = "STUDENT"
FACULTY_PERSONA = "FACULTY"

STUDENT_CATEGORIES = [
    "ACADEMIC_ANALYTICS",
    "ATTENDANCE_ANALYTICS",
    "PERFORMANCE_IMPROVEMENT",
    "STUDY_PLANNING",
    "COURSE_MATERIAL_QUERY",
    "GENERAL_ACADEMIC_QUERY",
]

FACULTY_CATEGORIES = [
    "ATTENDANCE_ANALYSIS",
    "PERFORMANCE_ANALYSIS",
    "STUDENT_PROGRESS",
    "ASSIGNMENT_ANALYSIS",
    "EXAM_ANALYSIS",
    "SUBJECT_COMPARISON",
    "ACADEMIC_RISK",
    "TEACHING_RECOMMENDATIONS",
    "COURSE_MATERIAL_QUERY",
    "GENERAL_ACADEMIC_QUERY",
    "OTHER_DATA_RELATED_QUERY",
]

GENERAL = "GENERAL_ACADEMIC_QUERY"

# Fast keyword fallback for classification. Order matters: material
# questions are routed to RAG before analytics; none of these gates the
# answer - anything unmatched simply takes the general route.
_STUDENT_KEYWORDS = [
    ("COURSE_MATERIAL_QUERY", (
        "material", "document", "notes", "textbook", "chapter", "pdf",
        "slides", "reference book", "course content",
    )),
    ("STUDY_PLANNING", (
        "study plan", "study schedule", "weekly plan", "revision plan",
        "how should i study", "prepare for exam", "exam preparation",
        "study routine", "how to prepare",
    )),
    ("PERFORMANCE_IMPROVEMENT", (
        "improve", "better grade", "improvement plan", "how to raise",
        "boost my", "weak subject", "weakness", "strength", "smarter",
    )),
    ("ATTENDANCE_ANALYTICS", (
        "attendance", "present", "absent", "bunk", "skip class",
        "classes do i need", "how many classes", "can i miss",
    )),
    ("ACADEMIC_ANALYTICS", (
        "cgpa", "grade", "marks", "score", "exam", "result", "progress",
        "assignment", "pending", "semester", "subject", "performance",
        "percentage", "gpa", "rank",
    )),
]

_FACULTY_KEYWORDS = [
    ("COURSE_MATERIAL_QUERY", (
        "material", "document", "notes", "textbook", "chapter", "pdf",
        "slides", "course content",
    )),
    ("ACADEMIC_RISK", (
        "at risk", "at-risk", "risk students", "need attention",
        "need support", "struggling", "failing", "about to fail",
    )),
    ("TEACHING_RECOMMENDATIONS", (
        "recommend", "suggestion", "how can i improve my class",
        "teaching plan", "what should i do", "advice", "strategy",
    )),
    ("SUBJECT_COMPARISON", (
        "compare subject", "subject comparison", "compare courses",
        "which subject", "which course is", "across subjects",
        "across courses",
    )),
    ("ASSIGNMENT_ANALYSIS", (
        "assignment", "submission", "homework", "pending work",
    )),
    ("EXAM_ANALYSIS", (
        "exam", "test score", "marks of students", "grades of students",
    )),
    ("ATTENDANCE_ANALYSIS", (
        "attendance", "absent", "present", "bunk", "low attendance",
    )),
    ("STUDENT_PROGRESS", (
        "progress", "improved", "improvement", "trend", "semester",
        "who performed", "top student", "best student", "lowest",
    )),
    ("PERFORMANCE_ANALYSIS", (
        "performance", "average", "score", "result", "cgpa", "gpa",
    )),
]


def _keyword_category(question: str, table: list) -> str:
    q = question.lower()
    for category, words in table:
        if any(w in q for w in words):
            return category
    return GENERAL


def _render(data) -> str:
    """Serialize retrieved data into the Gemini context block."""
    return json.dumps(data, indent=2, default=str)


def _history(user: CurrentUser, persona: str) -> list:
    """Recent conversation turns (per-user scoped by the store)."""
    try:
        return conversation.recent_context(user.user_id, persona)
    except Exception:
        log.warning("History read failed; continuing without context", exc_info=True)
        return []


def _remember(user: CurrentUser, persona: str, question: str, answer: str) -> None:
    """Persist both turns (identity re-resolved from the token)."""
    try:
        conversation.append_turn(user.user_id, persona, "user", question)
        conversation.append_turn(user.user_id, persona, "assistant", answer)
    except Exception:
        log.warning("History write failed; answer still returned", exc_info=True)


class StudentAgentOrchestrator:
    """Routes a student's question across the authorized data sources.

    The student identity is ALWAYS taken from the JWT (user.student_id);
    a frontend-supplied student id is never accepted, so every SQL query
    is row-scoped to that one student by construction.
    """

    persona = STUDENT_PERSONA
    _gemini = GeminiStudentAnalysisService

    @staticmethod
    def _resolve_student(user: CurrentUser) -> str:
        if not user.student_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to a student record.",
            )
        return user.student_id

    @classmethod
    def _classify(cls, question: str) -> str:
        semantic = cls._gemini.classify_question(question, STUDENT_CATEGORIES, GENERAL)
        if semantic:
            return semantic
        return _keyword_category(question, _STUDENT_KEYWORDS)

    @classmethod
    def chat(cls, user: CurrentUser, question: str, course_id: str | None = None) -> dict:
        student_id = cls._resolve_student(user)
        category = cls._classify(question)
        history = _history(user, cls.persona)

        if category == "COURSE_MATERIAL_QUERY":
            # Delegate to the EXISTING RAG learning assistant (it re-checks
            # enrolment server-side and applies the approved-document filter).
            if not course_id:
                answer = (
                    "For course-content questions, please pick one of your "
                    "enrolled courses in the selector above, then ask again - "
                    "answers are grounded in that course's approved materials."
                )
                _remember(user, cls.persona, question, answer)
                return {"answer": answer, "category": category, "sources": []}
            result = rag.ask(question, course_id, user)
            _remember(user, cls.persona, question, result["answer"])
            return {
                "answer": result["answer"],
                "category": category,
                "sources": result["sources"],
            }

        if category == "ATTENDANCE_ANALYTICS":
            data = analytics.attendance_summary(student_id)
        elif category == "ACADEMIC_ANALYTICS":
            data = analytics.performance_summary(student_id)
        else:
            # PERFORMANCE_IMPROVEMENT / STUDY_PLANNING / GENERAL all work
            # from the full authorized snapshot so recommendations and
            # follow-ups always have the complete picture.
            data = analytics.full_snapshot(student_id)

        answer = cls._gemini.analyze(question, _render(data), history)
        _remember(user, cls.persona, question, answer)
        return {
            "answer": answer,
            "category": category,
            "data": analytics.sanitize(data),
        }

    @classmethod
    def study_plan(cls, user: CurrentUser, focus: str | None = None) -> dict:
        """POST /assistant/study-plan: backend data + Gemini planning.

        Exam dates and deadlines come only from the academic calendar /
        assignment tables; if none are on record the plan says so instead
        of inventing dates.
        """
        student_id = cls._resolve_student(user)
        data = analytics.full_snapshot(student_id)
        question = (
            "Create a practical weekly study plan for me."
            + (f" Focus on: {focus}." if focus else "")
        )
        answer = cls._gemini.analyze(question, _render(data), _history(user, cls.persona))
        _remember(user, cls.persona, question, answer)
        return {
            "answer": answer,
            "category": "STUDY_PLANNING",
            "data": analytics.sanitize(data),
        }


class FacultyAgentOrchestrator:
    """Routes a faculty member's question across their authorized classes.

    The faculty identity is ALWAYS taken from the JWT (user.faculty_id);
    every SQL query joins through the enrollment rows they teach, so a
    faculty member can only ever see students of their own classes.
    """

    persona = FACULTY_PERSONA
    _gemini = FacultyGeminiAnalysisService

    @staticmethod
    def _resolve_faculty(user: CurrentUser) -> str:
        if not user.faculty_id:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to a faculty record.",
            )
        return user.faculty_id

    @classmethod
    def _classify(cls, question: str) -> str:
        semantic = cls._gemini.classify_question(question, FACULTY_CATEGORIES, GENERAL)
        if semantic:
            return semantic
        return _keyword_category(question, _FACULTY_KEYWORDS)

    @classmethod
    def chat(cls, user: CurrentUser, question: str, course_id: str | None = None) -> dict:
        faculty_id = cls._resolve_faculty(user)
        category = cls._classify(question)
        history = _history(user, cls.persona)

        if category == "COURSE_MATERIAL_QUERY":
            if not course_id:
                answer = (
                    "For course-content questions, please pick one of the "
                    "courses you teach in the selector above, then ask again - "
                    "answers are grounded in that course's approved materials."
                )
                _remember(user, cls.persona, question, answer)
                return {"answer": answer, "category": category, "sources": []}
            result = rag.ask(question, course_id, user)
            _remember(user, cls.persona, question, result["answer"])
            return {
                "answer": result["answer"],
                "category": category,
                "sources": result["sources"],
            }

        if category == "ATTENDANCE_ANALYSIS":
            data = analytics.class_attendance(faculty_id, course_id)
        elif category in ("PERFORMANCE_ANALYSIS", "EXAM_ANALYSIS", "STUDENT_PROGRESS"):
            data = analytics.class_performance(faculty_id, course_id)
        elif category == "ASSIGNMENT_ANALYSIS":
            data = analytics.class_assignments(faculty_id, course_id)
        elif category == "SUBJECT_COMPARISON":
            data = analytics.subject_comparison(faculty_id)
        elif category == "ACADEMIC_RISK":
            data = analytics.at_risk_students(faculty_id, course_id)
        else:
            # TEACHING_RECOMMENDATIONS / GENERAL / OTHER_DATA_RELATED_QUERY
            # all work from the full class snapshot, which lets Gemini answer
            # arbitrary data questions and ground recommendations in evidence.
            data = analytics.class_snapshot(faculty_id, course_id=course_id)

        answer = cls._gemini.analyze(question, _render(data), history)
        _remember(user, cls.persona, question, answer)
        return {
            "answer": answer,
            "category": category,
            "data": analytics.sanitize(data),
        }

    @classmethod
    def report(cls, user: CurrentUser, course_id: str | None = None) -> dict:
        """POST /assistant/report: shareable class report content."""
        faculty_id = cls._resolve_faculty(user)
        data = analytics.class_snapshot(faculty_id, course_id=course_id)
        question = (
            "Generate a structured class report I can share with the "
            "department: overview, attendance, performance, students needing "
            "support, and recommended actions."
        )
        answer = cls._gemini.analyze(question, _render(data), _history(user, cls.persona))
        _remember(user, cls.persona, question, answer)
        return {
            "answer": answer,
            "category": "CLASS_REPORT",
            "data": analytics.sanitize(data),
        }

