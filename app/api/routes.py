from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Request, Response, status, Cookie
from pydantic import BaseModel, Field
from app.services.auth_service import AuthService
from app.models.schemas import (
    ExtractionRequest,
    ExtractionResponse,
    BatchExtractionRequest,
    BatchExtractionResponse,
    HealthResponse,
    ExtractionStatus,
    JobDescriptionSchema,
    JobSubmissionRequest,
    ValidJobResponse,
    InvalidJobResponse,
    JobSubmissionResponse,
)
from app.models.auth_schemas import SignupRequest, LoginRequest, AuthResponse, UserResponse
from app.storage.database import get_session, check_database_connection
from app.storage.repository import JobExtractionRepository
from app.storage.user_repository import UserRepository
from app.services.url_manager import URLManager
from app.services.deduplication import DeduplicationService
from app.services.duplication_checker import DuplicationChecker
from app.extractors.browser_extractor import get_browser_pool_safe
from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.database import ValidJob, InvalidJob, JobExtraction
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from datetime import datetime

router = APIRouter()
logger = get_logger(__name__)


class JobUrlUpdateRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)


class JobReportRequest(BaseModel):
    duplication_reason: str | None = Field(default=None, max_length=500)
    duplicate_of_job_id: str | None = Field(default=None, max_length=36)


async def get_current_user(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        logger.warning("auth_required_missing_token")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = AuthService.verify_token(token)
    if not payload:
        logger.warning("auth_required_invalid_token")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return payload


@router.post("/auth/signup", response_model=AuthResponse)
async def signup(request: SignupRequest, response: Response) -> AuthResponse:
    """Register a new user with email and password"""
    # Normalize email (lowercase and strip whitespace)
    normalized_email = request.email.lower().strip()
    
    async with get_session() as session:
        user_repo = UserRepository(session)
        
        # Check if user already exists
        existing_user = await user_repo.get_by_email(normalized_email)
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        
        try:
            # Create new user
            user = await user_repo.create(normalized_email, request.password)
            await session.commit()
            
            # Create access token
            access_token = AuthService.create_access_token(data={"sub": user.email, "user_id": user.id})
            response.set_cookie(
                key="access_token",
                value=access_token,
                httponly=True,
                max_age=86400,  # 24 hours
                samesite="lax",
                secure=False  # Set to True in production with HTTPS
            )
            
            logger.info("user_signup_success", email=user.email, user_id=user.id)
            
            return AuthResponse(
                success=True,
                message="Account created successfully",
                email=user.email,
                user_id=user.id
            )
        except IntegrityError:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        except Exception as e:
            await session.rollback()
            logger.error("signup_failed", error=str(e))
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create account"
            )


@router.post("/auth/login", response_model=AuthResponse)
async def login(request: LoginRequest, response: Response) -> AuthResponse:
    """Login with email and password"""
    # Normalize email (lowercase and strip whitespace)
    normalized_email = request.email.lower().strip()
    
    async with get_session() as session:
        user_repo = UserRepository(session)
        
        # Verify credentials
        user = await user_repo.verify_credentials(normalized_email, request.password)
        if not user:
            logger.warning("user_login_failed", email=normalized_email, reason="invalid_credentials")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Create access token
        access_token = AuthService.create_access_token(data={"sub": user.email, "user_id": user.id})
        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            max_age=86400,  # 24 hours
            samesite="lax",
            secure=False  # Set to True in production with HTTPS
        )
        
        logger.info("user_login_success", email=user.email, user_id=user.id)
        
        return AuthResponse(
            success=True,
            message="Logged in successfully",
            email=user.email,
            user_id=user.id
        )


@router.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie(key="access_token")
    logger.info("user_logout")
    return {"message": "Logged out successfully"}


@router.get("/auth/me", response_model=UserResponse)
async def read_users_me(current_user: dict = Depends(get_current_user)) -> UserResponse:
    """Get current user profile"""
    user_id = current_user.get("user_id")
    email = current_user.get("sub")
    
    async with get_session() as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_id(user_id)
        
        if not user:
            logger.warning("auth_me_user_not_found", user_id=user_id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        logger.debug("auth_me_success", user_id=user_id)
        return UserResponse(
            id=user.id,
            email=user.email,
            is_active=user.is_active,
            created_at=user.created_at
        )


async def try_get_redis_pool():
    try:
        from app.tasks.worker import get_redis_pool
        pool = await get_redis_pool()
        await pool.ping()
        return pool
    except Exception:
        return None


async def enqueue_extraction(
    extraction_id: str,
    url: str,
    *,
    background_tasks: BackgroundTasks | None = None,
) -> None:
    pool = await try_get_redis_pool()
    if pool:
        await pool.enqueue_job("extract_job", extraction_id, url)
        await pool.close()
        logger.info("extraction_enqueued_redis", extraction_id=extraction_id, url=url)
    elif background_tasks:
        background_tasks.add_task(process_extraction_sync, extraction_id, url)
        logger.info("extraction_enqueued_sync", extraction_id=extraction_id, url=url)


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    settings = get_settings()
    db_connected = await check_database_connection()

    redis_connected = False
    try:
        pool = await try_get_redis_pool()
        if pool:
            redis_connected = True
            await pool.close()
    except Exception:
        pass

    browser_available = 0
    try:
        browser_pool = get_browser_pool_safe()
        if browser_pool:
            browser_available = browser_pool.available_slots
    except Exception:
        pass

    status = "healthy" if db_connected else "unhealthy"
    if db_connected and not redis_connected:
        status = "degraded"

    logger.info(
        "health_check",
        status=status,
        database_connected=db_connected,
        redis_connected=redis_connected,
        browser_available=browser_available,
    )
    return HealthResponse(
        status=status,
        version=settings.app_version,
        database_connected=db_connected,
        redis_connected=redis_connected,
        browser_pool_available=browser_available,
    )


async def process_extraction_sync(job_id: str, url: str) -> None:
    from app.services.extraction_service import ExtractionService

    try:
        service = ExtractionService()
        await service.process_job(job_id, url)
    except Exception as e:
        logger.error("sync_extraction_failed", job_id=job_id, error=str(e))


@router.post("/extract", response_model=ExtractionResponse, dependencies=[Depends(get_current_user)])
async def extract_job(request: ExtractionRequest, background_tasks: BackgroundTasks) -> ExtractionResponse:
    url = str(request.url)

    is_valid, error = URLManager.validate_url(url)
    if not is_valid:
        logger.warning("extract_job_invalid_url", url=url, error=error)
        raise HTTPException(status_code=400, detail=error)

    async with get_session() as session:
        repository = JobExtractionRepository(session)
        dedup_service = DeduplicationService(repository)

        extraction, is_duplicate = await dedup_service.check_and_create(
            url,
            request.force_refresh,
        )

        if is_duplicate and extraction.status == ExtractionStatus.COMPLETED:
            return _build_response(extraction)

        if is_duplicate and extraction.status in (ExtractionStatus.PENDING, ExtractionStatus.PROCESSING):
            return _build_response(extraction)

        if extraction.status == ExtractionStatus.PENDING:
            await enqueue_extraction(extraction.id, url, background_tasks=background_tasks)
            logger.info("extract_job_created", job_id=extraction.id, url=url, is_duplicate=is_duplicate)
        else:
            logger.debug("extract_job_existing", job_id=extraction.id, status=extraction.status.value)

        return _build_response(extraction)


@router.post("/extract/batch", response_model=BatchExtractionResponse, dependencies=[Depends(get_current_user)])
async def extract_batch(request: BatchExtractionRequest, background_tasks: BackgroundTasks) -> BatchExtractionResponse:
    job_ids = []
    duplicate_count = 0
    seen_normalized: set[str] = set()

    async with get_session() as session:
        repository = JobExtractionRepository(session)
        dedup_service = DeduplicationService(repository)

        for url in request.urls:
            url_str = str(url)

            is_valid, _ = URLManager.validate_url(url_str)
            if not is_valid:
                continue

            normalized_url = URLManager.normalize_url(url_str)
            if normalized_url in seen_normalized:
                duplicate_count += 1
                continue
            seen_normalized.add(normalized_url)

            extraction, is_duplicate = await dedup_service.check_and_create(
                url_str,
                request.force_refresh,
            )

            job_ids.append(extraction.id)

            if is_duplicate:
                duplicate_count += 1
            elif extraction.status == ExtractionStatus.PENDING:
                await enqueue_extraction(extraction.id, url_str, background_tasks=background_tasks)

    logger.info(
        "extract_batch_completed",
        total_urls=len(request.urls),
        accepted_urls=len(job_ids),
        duplicate_urls=duplicate_count,
        job_ids=job_ids,
    )
    return BatchExtractionResponse(
        batch_id=f"batch_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        total_urls=len(request.urls),
        accepted_urls=len(job_ids),
        duplicate_urls=duplicate_count,
        job_ids=job_ids,
    )


@router.get("/extract/{job_id}", response_model=ExtractionResponse, dependencies=[Depends(get_current_user)])
async def get_extraction(job_id: str) -> ExtractionResponse:
    async with get_session() as session:
        repository = JobExtractionRepository(session)
        extraction = await repository.get_by_id(job_id)

        if not extraction:
            logger.warning("get_extraction_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Job not found")

        return _build_response(extraction)


def _build_response(extraction) -> ExtractionResponse:
    job_data = None
    if extraction.status == ExtractionStatus.COMPLETED and extraction.title:
        job_data = JobDescriptionSchema(
            title=extraction.title,
            company=extraction.company,
            location=extraction.location,
            employment_type=extraction.employment_type,
            salary_range=extraction.salary_range,
            description=extraction.description or "",
            responsibilities=extraction.responsibilities or [],
            requirements=extraction.requirements or [],
            benefits=extraction.benefits or [],
            posted_date=extraction.posted_date,
            application_deadline=extraction.application_deadline,
            remote_policy=extraction.remote_policy,
            experience_level=extraction.experience_level,
            industry=extraction.industry,
            raw_metadata=extraction.raw_metadata or {},
        )

    return ExtractionResponse(
        job_id=extraction.id,
        status=extraction.status,
        source_url=extraction.source_url,
        normalized_url=extraction.normalized_url,
        extraction_method=extraction.extraction_method,
        job_data=job_data,
        created_at=extraction.created_at,
        completed_at=extraction.completed_at,
        error_message=extraction.error_message,
        confidence_score=extraction.confidence_score,
    )


@router.post("/jobs/submit", response_model=JobSubmissionResponse, dependencies=[Depends(get_current_user)])
async def submit_job(request: JobSubmissionRequest) -> JobSubmissionResponse:
    """Submit a job link for duplication checking"""
    
    # Validate URL
    is_valid, error = URLManager.validate_url(request.url)
    if not is_valid:
        logger.warning("jobs_submit_invalid_url", url=request.url, error=error)
        return JobSubmissionResponse(
            success=False,
            job_id=None,
            is_duplicate=False,
            duplicate_job_id=None,
            message=f"Invalid URL: {error}"
        )
    
    async with get_session() as session:
        duplication_checker = DuplicationChecker(session)

        normalized_url = duplication_checker.normalize_url(request.url)

        # Idempotency / safety: if the URL is already stored, return the existing row instead
        # of attempting to insert again (normalized_url is unique).
        existing_invalid_stmt = select(InvalidJob).where(InvalidJob.normalized_url == normalized_url)
        existing_invalid_result = await session.execute(existing_invalid_stmt)
        existing_invalid = existing_invalid_result.scalar_one_or_none()
        if existing_invalid:
            logger.info("jobs_submit_duplicate_invalid", job_id=existing_invalid.id, url=request.url)
            return JobSubmissionResponse(
                success=True,
                job_id=existing_invalid.id,
                is_duplicate=True,
                duplicate_job_id=existing_invalid.duplicate_of_job_id,
                message=f"Duplicate job detected: {existing_invalid.duplication_reason or 'Exact URL match'}",
            )

        existing_valid_stmt = select(ValidJob).where(ValidJob.normalized_url == normalized_url)
        existing_valid_result = await session.execute(existing_valid_stmt)
        existing_valid = existing_valid_result.scalar_one_or_none()
        if existing_valid:
            # If the URL is already in the valid table, treat this submission as a duplicate.
            invalid_job = InvalidJob(
                source_url=request.url,
                normalized_url=normalized_url,
                domain=duplication_checker.extract_domain(request.url),
                title=request.title or existing_valid.title,
                company=(request.company or existing_valid.company) or "Unknown",
                location=request.location or existing_valid.location,
                description=request.description or existing_valid.description,
                posted_date=request.posted_date or existing_valid.posted_date,
                experience_level=request.experience_level or existing_valid.experience_level,
                industry=request.industry or existing_valid.industry,
                duplicate_of_job_id=existing_valid.id,
                duplication_reason="Exact URL match",
                similarity_score=1.0,
                similarity_hash=duplication_checker.generate_content_hash(
                    request.title or existing_valid.title or "",
                    request.company or existing_valid.company or "",
                    request.description or existing_valid.description or "",
                ),
                raw_metadata={
                    "submitted_data": {
                        "title": request.title,
                        "company": request.company,
                        "location": request.location,
                        "description": request.description,
                        "posted_date": request.posted_date.isoformat() if request.posted_date else None,
                        "experience_level": request.experience_level,
                        "industry": request.industry,
                    }
                },
            )

            session.add(invalid_job)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing_invalid_result = await session.execute(
                    select(InvalidJob).where(InvalidJob.normalized_url == normalized_url)
                )
                existing_invalid = existing_invalid_result.scalar_one_or_none()
                if existing_invalid:
                    return JobSubmissionResponse(
                        success=True,
                        job_id=existing_invalid.id,
                        is_duplicate=True,
                        duplicate_job_id=existing_invalid.duplicate_of_job_id,
                        message=f"Duplicate job detected: {existing_invalid.duplication_reason or 'Exact URL match'}",
                    )
                raise

            logger.info("jobs_submit_duplicate_valid_url", valid_job_id=existing_valid.id, invalid_job_id=invalid_job.id, url=request.url)
            return JobSubmissionResponse(
                success=True,
                job_id=invalid_job.id,
                is_duplicate=True,
                duplicate_job_id=existing_valid.id,
                message="Duplicate job detected: Exact URL match",
            )
        
        # Check for duplicates
        is_duplicate, duplicate_info = await duplication_checker.comprehensive_duplicate_check(
            url=request.url,
            title=request.title or "",
            company=request.company or "",
            description=request.description or ""
        )
        
        if is_duplicate and duplicate_info:
            # If the duplication checker matched an existing invalid row (exact URL), do not insert another.
            if duplicate_info.get("match_type") == "exact_url" and duplicate_info.get("job_id"):
                existing_invalid_by_id_result = await session.execute(
                    select(InvalidJob).where(InvalidJob.id == duplicate_info.get("job_id"))
                )
                existing_invalid_by_id = existing_invalid_by_id_result.scalar_one_or_none()
                if existing_invalid_by_id:
                    return JobSubmissionResponse(
                        success=True,
                        job_id=existing_invalid_by_id.id,
                        is_duplicate=True,
                        duplicate_job_id=existing_invalid_by_id.duplicate_of_job_id,
                        message=f"Duplicate job detected: {existing_invalid_by_id.duplication_reason or 'Exact URL match'}",
                    )

            # Save to invalid jobs table
            invalid_job = InvalidJob(
                source_url=request.url,
                normalized_url=normalized_url,
                domain=duplication_checker.extract_domain(request.url),
                title=request.title,
                company=request.company or "Unknown",
                location=request.location,
                description=request.description,
                posted_date=request.posted_date,
                experience_level=request.experience_level,
                industry=request.industry,
                duplicate_of_job_id=duplicate_info.get("job_id"),
                duplication_reason=duplicate_info.get("duplication_reason"),
                similarity_score=duplicate_info.get("similarity_score"),
                similarity_hash=duplication_checker.generate_content_hash(
                    request.title or "", request.company or "", request.description or ""
                ),
                raw_metadata={
                    "submitted_data": {
                        "title": request.title,
                        "company": request.company,
                        "location": request.location,
                        "description": request.description,
                        "posted_date": request.posted_date.isoformat() if request.posted_date else None,
                        "experience_level": request.experience_level,
                        "industry": request.industry
                    }
                }
            )
            
            session.add(invalid_job)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                # Another request inserted the same normalized_url (or it already exists).
                existing_invalid_result = await session.execute(
                    select(InvalidJob).where(InvalidJob.normalized_url == normalized_url)
                )
                existing_invalid = existing_invalid_result.scalar_one_or_none()
                if existing_invalid:
                    return JobSubmissionResponse(
                        success=True,
                        job_id=existing_invalid.id,
                        is_duplicate=True,
                        duplicate_job_id=existing_invalid.duplicate_of_job_id,
                        message=f"Duplicate job detected: {existing_invalid.duplication_reason or 'Exact URL match'}",
                    )
                raise
            
            logger.info(
                "jobs_submit_duplicate_detected",
                job_id=invalid_job.id,
                duplicate_of=duplicate_info.get("job_id"),
                reason=duplicate_info.get("duplication_reason"),
                url=request.url,
            )
            return JobSubmissionResponse(
                success=True,
                job_id=invalid_job.id,
                is_duplicate=True,
                duplicate_job_id=duplicate_info.get("job_id"),
                message=f"Duplicate job detected: {duplicate_info.get('duplication_reason')}"
            )
        else:
            # Save to valid jobs table
            valid_job = ValidJob(
                source_url=request.url,
                normalized_url=normalized_url,
                domain=duplication_checker.extract_domain(request.url),
                title=request.title,
                company=request.company or "Unknown",
                location=request.location,
                description=request.description,
                posted_date=request.posted_date,
                experience_level=request.experience_level,
                industry=request.industry,
                similarity_hash=duplication_checker.generate_content_hash(
                    request.title or "", request.company or "", request.description or ""
                ),
                raw_metadata={
                    "submitted_data": {
                        "title": request.title,
                        "company": request.company,
                        "location": request.location,
                        "description": request.description,
                        "posted_date": request.posted_date.isoformat() if request.posted_date else None,
                        "experience_level": request.experience_level,
                        "industry": request.industry
                    }
                }
            )
            
            session.add(valid_job)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing_valid_result = await session.execute(
                    select(ValidJob).where(ValidJob.normalized_url == normalized_url)
                )
                existing_valid = existing_valid_result.scalar_one_or_none()
                if existing_valid:
                    return JobSubmissionResponse(
                        success=True,
                        job_id=existing_valid.id,
                        is_duplicate=False,
                        duplicate_job_id=None,
                        message="Job submitted successfully",
                    )
                raise

            extraction_repo = JobExtractionRepository(session)
            extraction, created = await extraction_repo.get_or_create(
                source_url=request.url,
                normalized_url=normalized_url,
                domain=duplication_checker.extract_domain(request.url),
            )
            valid_job.extraction_id = extraction.id
            if extraction.status == ExtractionStatus.COMPLETED and extraction.completed_at:
                valid_job.scraped_at = extraction.completed_at
            await session.commit()

            if extraction.status != ExtractionStatus.COMPLETED and created:
                await enqueue_extraction(extraction.id, request.url)

            logger.info("jobs_submit_valid_created", job_id=valid_job.id, url=request.url, extraction_id=extraction.id)
            return JobSubmissionResponse(
                success=True,
                job_id=valid_job.id,
                is_duplicate=False,
                duplicate_job_id=None,
                message="Job submitted successfully"
            )


@router.get("/jobs/valid", response_model=list[ValidJobResponse], dependencies=[Depends(get_current_user)])
async def get_valid_jobs(limit: int = 50, offset: int = 0) -> list[ValidJobResponse]:
    """Get valid jobs (todo-jobs)"""
    logger.debug("get_valid_jobs", limit=limit, offset=offset)
    async with get_session() as session:
        stmt = (
            select(ValidJob, JobExtraction.status, JobExtraction.error_message)
            .select_from(ValidJob)
            .outerjoin(JobExtraction, ValidJob.extraction_id == JobExtraction.id)
            .where(ValidJob.is_active == True)
            .order_by(ValidJob.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await session.execute(stmt)
        rows = result.all()
        return [
            ValidJobResponse(
                id=job.id,
                source_url=job.source_url,
                normalized_url=job.normalized_url,
                domain=job.domain,
                title=job.title,
                company=job.company,
                location=job.location,
                description=job.description,
                posted_date=job.posted_date,
                experience_level=job.experience_level,
                industry=job.industry,
                similarity_hash=job.similarity_hash,
                scraped_at=job.scraped_at,
                extraction_status=ext_status.value if ext_status else None,
                extraction_error=ext_error,
                is_active=job.is_active,
                created_at=job.created_at,
                updated_at=job.updated_at,
            )
            for job, ext_status, ext_error in rows
        ]


@router.get("/jobs/valid/{job_id}", response_model=ValidJobResponse, dependencies=[Depends(get_current_user)])
async def get_valid_job(job_id: str) -> ValidJobResponse:
    async with get_session() as session:
        stmt = (
            select(ValidJob, JobExtraction.status, JobExtraction.error_message)
            .select_from(ValidJob)
            .outerjoin(JobExtraction, ValidJob.extraction_id == JobExtraction.id)
            .where(ValidJob.id == job_id)
        )
        result = await session.execute(stmt)
        row = result.one_or_none()
        if not row:
            logger.warning("get_valid_job_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Valid job not found")
        job, ext_status, ext_error = row
        return ValidJobResponse(
            id=job.id,
            source_url=job.source_url,
            normalized_url=job.normalized_url,
            domain=job.domain,
            title=job.title,
            company=job.company,
            location=job.location,
            description=job.description,
            posted_date=job.posted_date,
            experience_level=job.experience_level,
            industry=job.industry,
            similarity_hash=job.similarity_hash,
            scraped_at=job.scraped_at,
            extraction_status=ext_status.value if ext_status else None,
            extraction_error=ext_error,
            is_active=job.is_active,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )


@router.get("/jobs/invalid", response_model=list[InvalidJobResponse], dependencies=[Depends(get_current_user)])
async def get_invalid_jobs(limit: int = 50, offset: int = 0) -> list[InvalidJobResponse]:
    """Get invalid jobs (check-required jobs)"""
    logger.debug("get_invalid_jobs", limit=limit, offset=offset)
    async with get_session() as session:
        stmt = select(InvalidJob).where(InvalidJob.is_active == True).order_by(
            InvalidJob.created_at.desc()
        ).limit(limit).offset(offset)
        
        result = await session.execute(stmt)
        jobs = result.scalars().all()
        
        return [
            InvalidJobResponse(
                id=job.id,
                source_url=job.source_url,
                normalized_url=job.normalized_url,
                domain=job.domain,
                title=job.title,
                company=job.company,
                location=job.location,
                description=job.description,
                posted_date=job.posted_date,
                experience_level=job.experience_level,
                industry=job.industry,
                duplicate_of_job_id=job.duplicate_of_job_id,
                duplication_reason=job.duplication_reason,
                similarity_score=job.similarity_score,
                similarity_hash=job.similarity_hash,
                is_active=job.is_active,
                created_at=job.created_at,
                updated_at=job.updated_at
            )
            for job in jobs
        ]


@router.get("/jobs/invalid/{job_id}", response_model=InvalidJobResponse, dependencies=[Depends(get_current_user)])
async def get_invalid_job(job_id: str) -> InvalidJobResponse:
    async with get_session() as session:
        stmt = select(InvalidJob).where(InvalidJob.id == job_id)
        result = await session.execute(stmt)
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("get_invalid_job_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Invalid job not found")

        return InvalidJobResponse(
            id=job.id,
            source_url=job.source_url,
            normalized_url=job.normalized_url,
            domain=job.domain,
            title=job.title,
            company=job.company,
            location=job.location,
            description=job.description,
            posted_date=job.posted_date,
            experience_level=job.experience_level,
            industry=job.industry,
            duplicate_of_job_id=job.duplicate_of_job_id,
            duplication_reason=job.duplication_reason,
            similarity_score=job.similarity_score,
            similarity_hash=job.similarity_hash,
            is_active=job.is_active,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )


@router.get("/jobs/stats", dependencies=[Depends(get_current_user)])
async def get_job_stats() -> dict:
    """Get statistics about valid and invalid jobs"""
    
    async with get_session() as session:
        # Count valid jobs
        valid_stmt = select(ValidJob).where(ValidJob.is_active == True)
        valid_result = await session.execute(valid_stmt)
        valid_count = len(valid_result.scalars().all())
        
        # Count invalid jobs
        invalid_stmt = select(InvalidJob).where(InvalidJob.is_active == True)
        invalid_result = await session.execute(invalid_stmt)
        invalid_count = len(invalid_result.scalars().all())
        
        logger.debug("get_job_stats", valid_count=valid_count, invalid_count=invalid_count)
        return {
            "valid_jobs_count": valid_count,
            "invalid_jobs_count": invalid_count,
            "total_jobs": valid_count + invalid_count
        }


@router.patch("/jobs/valid/{job_id}/url", dependencies=[Depends(get_current_user)])
async def update_valid_job_url(job_id: str, request: JobUrlUpdateRequest) -> dict:
    is_valid, error = URLManager.validate_url(request.url)
    if not is_valid:
        logger.warning("update_valid_job_url_invalid", job_id=job_id, error=error)
        raise HTTPException(status_code=400, detail=f"Invalid URL: {error}")

    async with get_session() as session:
        result = await session.execute(select(ValidJob).where(ValidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("update_valid_job_url_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Valid job not found")

        duplication_checker = DuplicationChecker(session)
        job.source_url = request.url
        job.normalized_url = duplication_checker.normalize_url(request.url)
        job.domain = duplication_checker.extract_domain(request.url)
        job.extraction_id = None
        job.scraped_at = None
        job.updated_at = datetime.utcnow()

        try:
            await session.commit()
            logger.info("update_valid_job_url_success", job_id=job_id, url=request.url)
        except IntegrityError:
            await session.rollback()
            logger.warning("update_valid_job_url_conflict", job_id=job_id, url=request.url)
            raise HTTPException(status_code=409, detail="URL already exists")

        return {"success": True}


@router.patch("/jobs/invalid/{job_id}/url", dependencies=[Depends(get_current_user)])
async def update_invalid_job_url(job_id: str, request: JobUrlUpdateRequest) -> dict:
    is_valid, error = URLManager.validate_url(request.url)
    if not is_valid:
        logger.warning("update_invalid_job_url_invalid", job_id=job_id, error=error)
        raise HTTPException(status_code=400, detail=f"Invalid URL: {error}")

    async with get_session() as session:
        result = await session.execute(select(InvalidJob).where(InvalidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("update_invalid_job_url_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Invalid job not found")

        duplication_checker = DuplicationChecker(session)
        job.source_url = request.url
        job.normalized_url = duplication_checker.normalize_url(request.url)
        job.domain = duplication_checker.extract_domain(request.url)
        job.updated_at = datetime.utcnow()

        try:
            await session.commit()
            logger.info("update_invalid_job_url_success", job_id=job_id, url=request.url)
        except IntegrityError:
            await session.rollback()
            logger.warning("update_invalid_job_url_conflict", job_id=job_id, url=request.url)
            raise HTTPException(status_code=409, detail="URL already exists")

        return {"success": True}


@router.post("/jobs/valid/{job_id}/report-invalid", dependencies=[Depends(get_current_user)])
async def report_valid_as_invalid(job_id: str, request: JobReportRequest) -> dict:
    async with get_session() as session:
        result = await session.execute(select(ValidJob).where(ValidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("report_valid_as_invalid_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Valid job not found")

        invalid_job = InvalidJob(
            source_url=job.source_url,
            normalized_url=job.normalized_url,
            domain=job.domain,
            title=job.title,
            company=job.company,
            location=job.location,
            description=job.description,
            posted_date=job.posted_date,
            experience_level=job.experience_level,
            industry=job.industry,
            duplicate_of_job_id=None,
            duplication_reason=request.duplication_reason or "Manually reported as invalid job",
            similarity_score=None,
            similarity_hash=job.similarity_hash,
            raw_metadata=job.raw_metadata or {},
            is_active=True,
        )

        job.is_active = False
        job.updated_at = datetime.utcnow()

        session.add(invalid_job)
        try:
            await session.commit()
            logger.info("report_valid_as_invalid_success", job_id=job_id, invalid_job_id=invalid_job.id)
        except IntegrityError:
            await session.rollback()
            logger.warning("report_valid_as_invalid_conflict", job_id=job_id)
            raise HTTPException(status_code=409, detail="Job already exists in invalid jobs")

        return {"success": True, "invalid_job_id": invalid_job.id}


@router.post("/jobs/valid/{job_id}/report-duplicate", dependencies=[Depends(get_current_user)])
async def report_valid_as_duplicate(job_id: str, request: JobReportRequest) -> dict:
    async with get_session() as session:
        result = await session.execute(select(ValidJob).where(ValidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("report_valid_as_duplicate_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Valid job not found")

        invalid_job = InvalidJob(
            source_url=job.source_url,
            normalized_url=job.normalized_url,
            domain=job.domain,
            title=job.title,
            company=job.company,
            location=job.location,
            description=job.description,
            posted_date=job.posted_date,
            experience_level=job.experience_level,
            industry=job.industry,
            duplicate_of_job_id=request.duplicate_of_job_id,
            duplication_reason=request.duplication_reason or "Manually reported as duplicated job",
            similarity_score=None,
            similarity_hash=job.similarity_hash,
            raw_metadata=job.raw_metadata or {},
            is_active=True,
        )

        job.is_active = False
        job.updated_at = datetime.utcnow()

        session.add(invalid_job)
        try:
            await session.commit()
            logger.info("report_valid_as_duplicate_success", job_id=job_id, invalid_job_id=invalid_job.id, duplicate_of=request.duplicate_of_job_id)
        except IntegrityError:
            await session.rollback()
            logger.warning("report_valid_as_duplicate_conflict", job_id=job_id)
            raise HTTPException(status_code=409, detail="Job already exists in invalid jobs")

        return {"success": True, "invalid_job_id": invalid_job.id}


@router.post("/jobs/invalid/{job_id}/report-invalid", dependencies=[Depends(get_current_user)])
async def report_invalid_as_invalid(job_id: str, request: JobReportRequest) -> dict:
    async with get_session() as session:
        result = await session.execute(select(InvalidJob).where(InvalidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("report_invalid_as_invalid_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Invalid job not found")

        job.duplicate_of_job_id = None
        job.duplication_reason = request.duplication_reason or "Manually reported as invalid job"
        job.updated_at = datetime.utcnow()
        await session.commit()
        logger.info("report_invalid_as_invalid_success", job_id=job_id)
        return {"success": True}


@router.post("/jobs/invalid/{job_id}/report-duplicate", dependencies=[Depends(get_current_user)])
async def report_invalid_as_duplicate(job_id: str, request: JobReportRequest) -> dict:
    async with get_session() as session:
        result = await session.execute(select(InvalidJob).where(InvalidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("report_invalid_as_duplicate_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Invalid job not found")

        job.duplicate_of_job_id = request.duplicate_of_job_id
        job.duplication_reason = request.duplication_reason or "Manually reported as duplicated job"
        job.updated_at = datetime.utcnow()
        await session.commit()
        logger.info("report_invalid_as_duplicate_success", job_id=job_id, duplicate_of=request.duplicate_of_job_id)
        return {"success": True}


@router.delete("/jobs/valid/{job_id}", dependencies=[Depends(get_current_user)])
async def delete_valid_job(job_id: str) -> dict:
    async with get_session() as session:
        result = await session.execute(select(ValidJob).where(ValidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("delete_valid_job_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Valid job not found")

        await session.delete(job)
        await session.commit()
        logger.info("delete_valid_job_success", job_id=job_id)
        return {"success": True}


@router.delete("/jobs/invalid/{job_id}", dependencies=[Depends(get_current_user)])
async def delete_invalid_job(job_id: str) -> dict:
    async with get_session() as session:
        result = await session.execute(select(InvalidJob).where(InvalidJob.id == job_id))
        job = result.scalar_one_or_none()
        if not job:
            logger.warning("delete_invalid_job_not_found", job_id=job_id)
            raise HTTPException(status_code=404, detail="Invalid job not found")

        await session.delete(job)
        await session.commit()
        logger.info("delete_invalid_job_success", job_id=job_id)
        return {"success": True}
