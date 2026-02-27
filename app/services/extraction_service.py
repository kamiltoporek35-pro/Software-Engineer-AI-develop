import logging
from app.models.schemas import ExtractionMethod, ExtractionStatus, JobDescriptionSchema
from app.storage.database import get_session
from app.storage.repository import JobExtractionRepository, ValidJobRepository
from app.services.http_client import HTTPService
from app.services.ai_parser import get_ai_parser
from app.services.validator import validate_job_data
from app.extractors.api_detector import APIDetectorExtractor
from app.extractors.html_extractor import HTMLExtractor
from app.extractors.browser_extractor import BrowserExtractor
from app.core.logging import get_logger

logger = get_logger(__name__)

class ExtractionService:
    def __init__(self):
        self.http_service = HTTPService()
        self.api_extractor = APIDetectorExtractor()
        self.html_extractor = HTMLExtractor()
        self.browser_extractor = BrowserExtractor()

    async def process_job(self, job_id: str, url: str) -> dict:
        """
        Process a job extraction request through the full pipeline.
        Returns a dictionary with the result status and metadata.
        """
        logger.info("extraction_service_started", job_id=job_id, url=url)

        # Update status to PROCESSING
        async with get_session() as session:
            repository = JobExtractionRepository(session)
            await repository.update_status(job_id, ExtractionStatus.PROCESSING)

        last_error: str | None = None
        try:
            # 1. Fetch content
            html_content, status_code, headers = await self.http_service.fetch(url)

            # 2. Try API/JSON-LD Extraction
            if await self.api_extractor.can_extract(url, html_content):
                result = await self.api_extractor.extract(url, html_content)
                if result.success and result.structured_data:
                    return await self._finalize_extraction(
                        job_id,
                        result.structured_data,
                        result.method,
                        result.confidence,
                        html_content
                    )
                if result.error:
                    last_error = result.error

            # 3. Try HTML Extraction
            result = await self.html_extractor.extract(url, html_content)
            if result.success and result.structured_data:
                ai_parser = get_ai_parser()
                description = result.structured_data.get("description", html_content)
                job_data, confidence = await ai_parser.parse(description)
                self._merge_job_data(job_data, result.structured_data)
                validation = validate_job_data(job_data, confidence)
                if validation.is_valid:
                    return await self._save_result(
                        job_id,
                        job_data,
                        ExtractionMethod.STATIC_HTML,
                        validation.adjusted_confidence,
                        html_content
                    )
                last_error = f"Validation failed: {', '.join(validation.errors)}"
            elif result.error:
                last_error = result.error

            # 4. Try Browser Extraction (if enabled/available)
            browser_result = await self.browser_extractor.extract(url)
            if browser_result.success and browser_result.raw_content:
                ai_parser = get_ai_parser()
                job_data, confidence = await ai_parser.parse(browser_result.raw_content)
                validation = validate_job_data(job_data, confidence)
                if validation.is_valid:
                    return await self._save_result(
                        job_id,
                        job_data,
                        ExtractionMethod.BROWSER_RENDER,
                        validation.adjusted_confidence,
                        browser_result.raw_content
                    )
                return await self._save_failed(
                    job_id,
                    f"Validation failed: {', '.join(validation.errors)}"
                )
            if browser_result.error:
                last_error = browser_result.error

            final_message = "All extraction methods failed"
            if last_error:
                final_message = f"{final_message}: {last_error}"
            return await self._save_failed(job_id, final_message)

        except Exception as e:
            logger.error("extraction_service_failed", job_id=job_id, error=str(e))
            return await self._save_failed(job_id, str(e))

    def _merge_job_data(self, job_data: JobDescriptionSchema, structured_data: dict):
        """Merge structured data into job_data if fields are missing."""
        if not job_data.title and structured_data.get("title"):
            job_data.title = structured_data["title"]
        if not job_data.company and structured_data.get("company"):
            job_data.company = structured_data["company"]
        if not job_data.location and structured_data.get("location"):
            job_data.location = structured_data["location"]

    async def _finalize_extraction(
        self,
        job_id: str,
        structured_data: dict,
        method: ExtractionMethod,
        confidence: float,
        raw_html: str,
    ) -> dict:
        ai_parser = get_ai_parser()

        if "description" in structured_data and structured_data.get("title"):
            # If we have enough data, construct schema directly
            job_data = JobDescriptionSchema(
                title=structured_data.get("title", ""),
                company=structured_data.get("company"),
                location=structured_data.get("location"),
                employment_type=structured_data.get("employment_type"),
                salary_range=structured_data.get("salary_range"),
                description=structured_data.get("description", ""),
                responsibilities=structured_data.get("responsibilities", []),
                requirements=structured_data.get("requirements", []),
                benefits=structured_data.get("benefits", []),
                posted_date=None,
                remote_policy=structured_data.get("remote_policy"),
                experience_level=structured_data.get("experience_level"),
                industry=structured_data.get("industry"),
                raw_metadata=structured_data.get("raw_metadata", {}),
            )
        else:
            # Otherwise use AI to parse the structured data structure itself
            job_data, confidence = await ai_parser.parse(str(structured_data))

        validation = validate_job_data(job_data, confidence)

        if validation.is_valid:
            return await self._save_result(job_id, job_data, method, validation.adjusted_confidence, raw_html)
        else:
            return await self._save_failed(job_id, f"Validation failed: {', '.join(validation.errors)}")

    async def _save_result(
        self,
        job_id: str,
        job_data: JobDescriptionSchema,
        method: ExtractionMethod,
        confidence: float,
        raw_html: str,
    ) -> dict:
        async with get_session() as session:
            repository = JobExtractionRepository(session)
            await repository.update_extraction_result(
                job_id,
                job_data,
                method,
                confidence,
                raw_html,
            )
            valid_repo = ValidJobRepository(session)
            await valid_repo.mark_scraped_by_extraction_id(job_id)

        logger.info(
            "extraction_completed",
            job_id=job_id,
            method=method.value,
            confidence=confidence,
        )

        return {"job_id": job_id, "status": "completed", "method": method.value}

    async def _save_failed(self, job_id: str, error: str) -> dict:
        async with get_session() as session:
            repository = JobExtractionRepository(session)
            await repository.update_status(job_id, ExtractionStatus.FAILED, error)
            await repository.increment_retry(job_id)

        logger.error(
            "extraction_failed_final",
            job_id=job_id,
            error=error,
        )

        return {"job_id": job_id, "status": "failed", "error": error}
