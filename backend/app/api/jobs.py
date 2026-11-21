from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.db.session import get_db
from app.models.job import Job
from app.models.job_event import JobEvent
from app.schemas.job import JobResponse
from typing import Optional, List
from datetime import datetime, timezone

router = APIRouter(prefix="/jobs", tags=["jobs"])

@router.get("", response_model=List[JobResponse])
async def list_jobs(
    status: Optional[str] = Query(None),
    channel_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db)
):
    query = select(Job).options(selectinload(Job.events))
    if status:
        query = query.where(Job.status == status)
    if channel_id:
        query = query.where(Job.channel_id == channel_id)
        
    query = query.order_by(Job.created_at.desc())
    res = await db.execute(query)
    jobs = res.scalars().all()
    return jobs

@router.get("/{job_id}", response_model=JobResponse)
async def get_job(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Job).options(selectinload(Job.events)).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")
    return job

@router.post("/{job_id}/retry")
async def retry_job(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")

    job.status = "PENDING"
    job.next_run_at_utc = datetime.now(timezone.utc)
    job.last_error_code = None
    job.last_error_detail = None
    
    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="RETRY_REQUESTED",
        message_redacted="Người dùng yêu cầu thử lại tác vụ upload"
    )
    db.add(event)
    await db.commit()
    return {"message": "Đã đặt lại trạng thái chờ thực thi cho job", "job_id": job.id}

@router.post("/{job_id}/cancel")
async def cancel_job(job_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Job).where(Job.id == job_id))
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")

    if job.status == "RUNNING":
        raise HTTPException(status_code=400, detail="Không thể hủy tác vụ đang trong quá trình upload")

    job.status = "CANCELLED"
    event = JobEvent(
        job_id=job.id,
        level="info",
        event_type="CANCELLED",
        message_redacted="Người dùng đã hủy tác vụ"
    )
    db.add(event)
    await db.commit()
    return {"message": "Đã hủy tác vụ thành công", "job_id": job.id}
