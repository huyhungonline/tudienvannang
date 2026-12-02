from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator

import db
from routes.admin import require_admin

router = APIRouter(prefix='/api/mock-exams', tags=['mock-exam-registrations'])

Cert = Literal['it-passport', 'qc-kentei-3']
CERTS: dict[str, str] = {'it-passport': 'IT Passport', 'qc-kentei-3': 'QC検定 3級'}


def mock_exam_confirmation(full_name: str, cert_name: str, exam_at: datetime) -> tuple[str, str]:
    return (f'Xác nhận đăng kí thi thử {cert_name} – Táo Giáo Dục',
            f'Chào {full_name},\n\n'
            f'Bạn đã đăng kí thành công thi thử {cert_name}.\n\n'
            f'Ngày giờ thi: {exam_at.strftime("%d/%m/%Y %H:%M")}\n\n'
            'Link thi thử sẽ được gửi đến email này trước giờ thi.\n\n'
            'Hẹn gặp bạn!\nTáo Giáo Dục')


def _iso(value):
    return value.isoformat(timespec='minutes') if value else None


@router.get('/schedules')
async def list_schedules():
    rows = await db.query('SELECT cert, exam_at FROM mock_exam_schedules')
    by_cert = {r['cert']: _iso(r['exam_at']) for r in rows}
    return {'schedules': [{'cert': c, 'name': n, 'examAt': by_cert.get(c)} for c, n in CERTS.items()]}


class ScheduleUpdate(BaseModel):
    exam_at: datetime | None = None

    @field_validator('exam_at', mode='before')
    @classmethod
    def empty_to_none(cls, value):
        return None if value == '' else value


@router.put('/schedules/{cert}')
async def update_schedule(cert: Cert, body: ScheduleUpdate, _: str = Depends(require_admin)):
    if body.exam_at is None:
        await db.execute('DELETE FROM mock_exam_schedules WHERE cert = $1', cert)
        return {'cert': cert, 'examAt': None}
    # Stored as a wall-clock time with no timezone conversion.
    exam_at = body.exam_at.replace(tzinfo=None)
    await db.execute('''INSERT INTO mock_exam_schedules (cert, exam_at) VALUES ($1,$2)
        ON CONFLICT (cert) DO UPDATE SET exam_at = EXCLUDED.exam_at, updated_at = NOW()''', cert, exam_at)
    return {'cert': cert, 'examAt': _iso(exam_at)}


class MockExamRegistration(BaseModel):
    request_id: UUID
    cert: Cert
    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    occupation: str = Field(min_length=1, max_length=200)

    @field_validator('full_name', 'occupation', mode='before')
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value


@router.post('/registrations', status_code=201)
async def register(body: MockExamRegistration):
    sched = await db.query_one('SELECT exam_at FROM mock_exam_schedules WHERE cert = $1', body.cert)
    if not sched:
        raise HTTPException(status_code=409, detail='Chưa có lịch thi thử')
    pool = await db.get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            inserted = await conn.fetchrow('''INSERT INTO mock_exam_registrations (id,cert,exam_at,full_name,email,occupation)
                VALUES ($1,$2,$3,$4,$5,$6) ON CONFLICT (id) DO NOTHING RETURNING id''',
                body.request_id, body.cert, sched['exam_at'], body.full_name, str(body.email), body.occupation)
            # Retried requests (same request_id) must not send a second mail.
            if inserted:
                subject, content = mock_exam_confirmation(body.full_name, CERTS[body.cert], sched['exam_at'])
                job_id = uuid4()
                await conn.execute('INSERT INTO mail_jobs (id,subject,content) VALUES ($1,$2,$3)', job_id, subject, content)
                await conn.execute('INSERT INTO mail_job_recipients (job_id,email) VALUES ($1,$2)', job_id, str(body.email))
    return {'registrationId': str(body.request_id), 'message': 'Registration saved'}


@router.get('/registrations')
async def list_registrations(cert: Cert | None = None, limit: int = Query(100, ge=1, le=200),
                             offset: int = Query(0, ge=0), _: str = Depends(require_admin)):
    rows = await db.query('''SELECT id,cert,exam_at,full_name,email,occupation,created_at
        FROM mock_exam_registrations WHERE ($3::text IS NULL OR cert = $3)
        ORDER BY created_at DESC,id LIMIT $1 OFFSET $2''', limit, offset, cert)
    return {'registrations': rows}
