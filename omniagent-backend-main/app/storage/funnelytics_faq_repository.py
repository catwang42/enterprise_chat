import logging
from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import and_, desc, func, or_
from sqlalchemy.orm import Session

from app.storage.models import FunnelyticsFaqAnswer, FunnelyticsFaqQuestion

logger = logging.getLogger(__name__)


class FunnelyticsFaqRepository:
    """Repository for managing Funnelytics FAQ questions and answers."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_questions(
        self,
        search_term: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[FunnelyticsFaqQuestion], int]:
        """
        List FAQ questions, pinned first then by recency.
        Returns (questions, total_count).
        """
        query = self.session.query(FunnelyticsFaqQuestion)

        if search_term:
            like_term = f"%{search_term}%"
            query = query.filter(
                or_(
                    FunnelyticsFaqQuestion.title.ilike(like_term),
                    FunnelyticsFaqQuestion.body.ilike(like_term),
                )
            )

        total_count = query.count()

        questions = (
            query.order_by(
                desc(FunnelyticsFaqQuestion.is_pinned),
                desc(FunnelyticsFaqQuestion.created_at),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )

        return questions, total_count

    def get_question(self, question_id: int) -> Optional[FunnelyticsFaqQuestion]:
        """Get a question by ID with its answers."""
        return (
            self.session.query(FunnelyticsFaqQuestion)
            .filter(FunnelyticsFaqQuestion.id == question_id)
            .first()
        )

    def get_answers_for_question(self, question_id: int) -> List[FunnelyticsFaqAnswer]:
        """Get all answers for a question, accepted first then by date."""
        return (
            self.session.query(FunnelyticsFaqAnswer)
            .filter(FunnelyticsFaqAnswer.question_id == question_id)
            .order_by(
                desc(FunnelyticsFaqAnswer.is_accepted),
                FunnelyticsFaqAnswer.created_at,
            )
            .all()
        )

    def create_question(self, title: str, body: str, asked_by: str) -> FunnelyticsFaqQuestion:
        """Create a new FAQ question."""
        question = FunnelyticsFaqQuestion(
            title=title,
            body=body,
            asked_by=asked_by,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        try:
            self.session.add(question)
            self.session.commit()
            self.session.refresh(question)
            return question
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to create question: {e!s}") from e

    def create_answer(self, question_id: int, body: str, answered_by: str) -> FunnelyticsFaqAnswer:
        """Create an answer for a question and increment the answer count."""
        question = self.get_question(question_id)
        if not question:
            raise ValueError(f"Question {question_id} not found")

        answer = FunnelyticsFaqAnswer(
            question_id=question_id,
            body=body,
            answered_by=answered_by,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        try:
            self.session.add(answer)
            question.answer_count = (question.answer_count or 0) + 1
            question.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(answer)
            return answer
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to create answer: {e!s}") from e

    def toggle_pin(self, question_id: int) -> bool:
        """Toggle the pinned status of a question. Returns new pinned state."""
        question = self.get_question(question_id)
        if not question:
            raise ValueError(f"Question {question_id} not found")

        try:
            question.is_pinned = not question.is_pinned
            question.updated_at = datetime.utcnow()
            self.session.commit()
            return question.is_pinned
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to toggle pin: {e!s}") from e

    def mark_resolved(self, question_id: int, user_id: str) -> bool:
        """Mark a question as resolved. Only the question author can do this."""
        question = self.get_question(question_id)
        if not question:
            raise ValueError(f"Question {question_id} not found")
        if question.asked_by != user_id:
            raise PermissionError("Only the question author can mark it as resolved")

        try:
            question.is_resolved = not question.is_resolved
            question.updated_at = datetime.utcnow()
            self.session.commit()
            return question.is_resolved
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to mark resolved: {e!s}") from e

    def delete_question(self, question_id: int, user_id: str) -> bool:
        """Delete a question. Only the author can delete."""
        question = self.get_question(question_id)
        if not question:
            return False
        if question.asked_by != user_id:
            raise PermissionError("Only the question author can delete it")

        try:
            self.session.delete(question)
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to delete question: {e!s}") from e

    def delete_answer(self, answer_id: int, user_id: str) -> bool:
        """Delete an answer. Only the author can delete."""
        answer = (
            self.session.query(FunnelyticsFaqAnswer)
            .filter(FunnelyticsFaqAnswer.id == answer_id)
            .first()
        )
        if not answer:
            return False
        if answer.answered_by != user_id:
            raise PermissionError("Only the answer author can delete it")

        try:
            question = self.get_question(answer.question_id)
            self.session.delete(answer)
            if question and question.answer_count and question.answer_count > 0:
                question.answer_count -= 1
            self.session.commit()
            return True
        except Exception as e:
            self.session.rollback()
            raise ValueError(f"Failed to delete answer: {e!s}") from e
