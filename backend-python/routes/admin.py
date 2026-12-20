import uuid
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Query
from pydantic import BaseModel
from typing import Optional

import db
from middleware.auth import get_current_user
from services.auth_service import validate_email, validate_password
from services.email_service import send_pro_upgrade_email
from services import market_overview_service, vocab_quiz_service

router = APIRouter(prefix="/api/admin")


async def require_admin(user_id: str = Depends(get_current_user)) -> str:
    """Check that the current user is an admin."""
    uid = uuid.UUID(user_id)
    row = await db.query_one("SELECT is_admin FROM users WHERE id = $1", uid)
    if not row or not row.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user_id


class CreateUserRequest(BaseModel):
    email: str
    password: str
    isAdmin: Optional[bool] = False


class UpdateUserRequest(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    isAdmin: Optional[bool] = None
    isVip: Optional[bool] = None


@router.get("/qc-quiz-results")
async def qc_quiz_results(_: str = Depends(require_admin)):
    """Vocabulary quiz scores of every QC3 learner (full test and per chapter)."""
    return await vocab_quiz_service.admin_results("qc3")


@router.get("/users")
async def list_users(_: str = Depends(require_admin)):
    rows = await db.query(
        "SELECT id, email, is_admin, is_vip, created_at FROM users ORDER BY created_at DESC"
    )
    return [
        {
            "id": str(r["id"]),
            "email": r["email"],
            "isAdmin": r["is_admin"],
            "isVip": r["is_vip"],
            "createdAt": r["created_at"].isoformat(),
        }
        for r in rows
    ]


@router.post("/users", status_code=201)
async def create_user(body: CreateUserRequest, _: str = Depends(require_admin)):
    if not validate_email(body.email):
        raise HTTPException(status_code=400, detail="Invalid email format")
    if not validate_password(body.password):
        raise HTTPException(status_code=400, detail="Password must be at least 8 chars with 1 uppercase, 1 lowercase, 1 digit")

    existing = await db.query_one("SELECT id FROM users WHERE email = $1", body.email)
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    import bcrypt
    password_hash = bcrypt.hashpw(body.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    row = await db.query_one(
        "INSERT INTO users (email, password_hash, is_admin) VALUES ($1, $2, $3) RETURNING id, email, is_admin, created_at",
        body.email, password_hash, body.isAdmin or False,
    )
    return {
        "id": str(row["id"]),
        "email": row["email"],
        "isAdmin": row["is_admin"],
        "createdAt": row["created_at"].isoformat(),
    }


@router.put("/users/{user_id}")
async def update_user(user_id: str, body: UpdateUserRequest, background_tasks: BackgroundTasks, _: str = Depends(require_admin)):
    uid = uuid.UUID(user_id)
    existing = await db.query_one("SELECT id FROM users WHERE id = $1", uid)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")

    if body.email is not None:
        if not validate_email(body.email):
            raise HTTPException(status_code=400, detail="Invalid email format")
        dup = await db.query_one("SELECT id FROM users WHERE email = $1 AND id != $2", body.email, uid)
        if dup:
            raise HTTPException(status_code=400, detail="Email already in use")
        await db.execute("UPDATE users SET email = $1 WHERE id = $2", body.email, uid)

    if body.password is not None:
        if not validate_password(body.password):
            raise HTTPException(status_code=400, detail="Password must be at least 8 chars with 1 uppercase, 1 lowercase, 1 digit")
        import bcrypt
        password_hash = bcrypt.hashpw(body.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        await db.execute("UPDATE users SET password_hash = $1 WHERE id = $2", password_hash, uid)

    if body.isAdmin is not None:
        await db.execute("UPDATE users SET is_admin = $1 WHERE id = $2", body.isAdmin, uid)

    if body.isVip is True:
        # Only one request can perform this transition, avoiding duplicate mail.
        upgraded = await db.query_one(
            "UPDATE users SET is_vip = TRUE WHERE id = $1 AND is_vip IS DISTINCT FROM TRUE RETURNING email",
            uid,
        )
        if upgraded:
            background_tasks.add_task(send_pro_upgrade_email, upgraded["email"])
    elif body.isVip is not None:
        await db.execute("UPDATE users SET is_vip = $1 WHERE id = $2", body.isVip, uid)

    return {"message": "User updated"}


@router.delete("/users/{user_id}")
async def delete_user(user_id: str, admin_id: str = Depends(require_admin)):
    uid = uuid.UUID(user_id)
    if user_id == admin_id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    existing = await db.query_one("SELECT id FROM users WHERE id = $1", uid)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    await db.execute("DELETE FROM users WHERE id = $1", uid)
    return {"message": "User deleted"}


# === Classroom Questions ===

class CreateQuestionRequest(BaseModel):
    question: str


class UpdateQuestionRequest(BaseModel):
    question: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("/questions")
async def list_questions(_: str = Depends(require_admin)):
    rows = await db.query(
        "SELECT id, question, is_active, created_at FROM classroom_questions ORDER BY created_at DESC"
    )
    return [
        {
            "id": r["id"],
            "question": r["question"],
            "is_active": r["is_active"],
            "createdAt": r["created_at"].isoformat(),
        }
        for r in rows
    ]


@router.post("/questions", status_code=201)
async def create_question(body: CreateQuestionRequest, _: str = Depends(require_admin)):
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    row = await db.query_one(
        "INSERT INTO classroom_questions (question) VALUES ($1) RETURNING id, question, is_active, created_at",
        body.question.strip(),
    )
    return {
        "id": row["id"],
        "question": row["question"],
        "is_active": row["is_active"],
        "createdAt": row["created_at"].isoformat(),
    }


@router.delete("/questions/{question_id}")
async def delete_question(question_id: int, _: str = Depends(require_admin)):
    existing = await db.query_one("SELECT id FROM classroom_questions WHERE id = $1", question_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Question not found")
    await db.execute("DELETE FROM classroom_questions WHERE id = $1", question_id)
    return {"message": "Question deleted"}


@router.put("/questions/{question_id}")
async def update_question(question_id: int, body: UpdateQuestionRequest, _: str = Depends(require_admin)):
    existing = await db.query_one("SELECT id FROM classroom_questions WHERE id = $1", question_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Question not found")
    if body.question is not None:
        await db.execute("UPDATE classroom_questions SET question = $1 WHERE id = $2", body.question.strip(), question_id)
    if body.is_active is not None:
        await db.execute("UPDATE classroom_questions SET is_active = $1 WHERE id = $2", body.is_active, question_id)
    return {"message": "Question updated"}


@router.get("/market-overview")
async def market_overview(refresh: bool = Query(default=False), _: str = Depends(require_admin)):
    """Gold, silver, DXY, oil and US Treasury yields for the admin dashboard.

    `refresh=true` skips the 60s cache (the "latest data" button).
    """
    return await market_overview_service.get_overview(force=refresh)
