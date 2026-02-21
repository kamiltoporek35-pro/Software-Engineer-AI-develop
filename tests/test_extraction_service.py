import pytest
import uuid
import sys
from unittest.mock import AsyncMock, patch
from app.services.extraction_service import ExtractionService
from app.models.schemas import ExtractionMethod, JobDescriptionSchema
from app.storage.database import init_database, close_database, get_session
from app.storage.repository import JobExtractionRepository

@pytest.fixture(autouse=True)
async def setup_db():
    await init_database()
    yield
    await close_database()

@pytest.mark.asyncio
async def test_extraction_service_success_mock_ai():
    # Setup
    service = ExtractionService()
    url = "https://example.com/job"
    
    # Create job in DB
    async with get_session() as session:
        repo = JobExtractionRepository(session)
        job = await repo.create(url, url, "example.com")
        job_id = job.id

    # Mock HTTP Service to return content
    mock_http = AsyncMock()
    mock_http.fetch.return_value = (
        "<html><body><h1>Job Title</h1><div class='job-description'>"
        "We need a developer. Requirements: Python. Responsibilities: Coding. "
        "We need a developer. Requirements: Python. Responsibilities: Coding. "
        "We need a developer. Requirements: Python. Responsibilities: Coding. "
        "</div></body></html>",
        200,
        {},
    )
    service.http_service = mock_http

    # Mock AI Parser to return valid job data
    mock_parser = AsyncMock()
    mock_parser.parse.return_value = (
        JobDescriptionSchema(
            title="Software Engineer",
            company="Tech Corp",
            location="Remote",
            description="We need a developer. Requirements: Python. Responsibilities: Coding.",
            requirements=["Python"],
            responsibilities=["Coding"],
            employment_type="Full-time",
            salary_range="$100k-$150k"
        ),
        0.95
    )

    # Patch get_ai_parser used in the service
    with patch("app.services.extraction_service.get_ai_parser", return_value=mock_parser):
        # Patch extractors to ensure they don't actually run complex logic if we want to control flow
        # But letting them run on simple HTML is fine if AI mock handles the "parsing"
        
        result = await service.process_job(job_id, url)

    # Verify
    assert result["status"] == "completed"
    assert result["job_id"] == job_id
    
    # Check DB
    async with get_session() as session:
        repo = JobExtractionRepository(session)
        updated_job = await repo.get_by_id(job_id)
        assert updated_job.status.value == "completed"
        assert updated_job.title == "Software Engineer"
        assert updated_job.company == "Tech Corp"

@pytest.mark.asyncio
async def test_extraction_service_failure():
    # Setup
    service = ExtractionService()
    url = "https://example.com/fail"
    
    # Create job in DB
    async with get_session() as session:
        repo = JobExtractionRepository(session)
        job = await repo.create(url, url, "example.com")
        job_id = job.id

    # Mock HTTP Service to raise exception
    mock_http = AsyncMock()
    mock_http.fetch.side_effect = Exception("Network Error")
    service.http_service = mock_http

    result = await service.process_job(job_id, url)

    # Verify
    assert result["status"] == "failed"
    assert "Network Error" in result["error"]

    # Check DB
    async with get_session() as session:
        repo = JobExtractionRepository(session)
        updated_job = await repo.get_by_id(job_id)
        assert updated_job.status.value == "failed"
        assert updated_job.retry_count == 1
