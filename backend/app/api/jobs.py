from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.services.jobs import JobCatalog

router = APIRouter(prefix="/api/jobs", tags=["jobs"])
catalog = JobCatalog()


@router.get("")
async def search_jobs(
    q: str = Query("", max_length=100),
    location: str = Query("", max_length=60),
    source: Literal["", "liepin", "nowcoder", "tencent", "ashby"] = "",
    paid: bool = False,
    employment: Literal["all", "intern", "fulltime"] = "all",
    title_only: bool = Query(False, alias="titleOnly"),
    offset: int = Query(0, ge=0, le=10000),
    limit: int = Query(20, ge=1, le=50),
) -> dict:
    await catalog.refresh(source)
    return catalog.search(q, location, source, paid, offset, limit, employment, title_only=title_only)


@router.get("/{source}/{job_id}")
async def job_detail(source: Literal["liepin", "nowcoder", "tencent", "ashby"], job_id: str) -> dict:
    await catalog.refresh(source)
    job = catalog.rows().get((source, job_id))
    if job is None:
        raise HTTPException(404, "该岗位已不在当前列表中，请前往原站确认")
    return await catalog.detail(job)
