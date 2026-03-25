import json
import re
from app.core.config import get_settings
from app.core.openai_client import get_openai_client
from app.core.logging import get_logger
from app.core.exceptions import AIParsingError
from app.core.retry_config import AGGRESSIVE_RETRY
from app.models.schemas import JobDescriptionSchema
from app.utils.text_truncator import TextTruncator
from app.utils.confidence_calculator import ConfidenceCalculator

logger = get_logger(__name__)

EXTRACTION_PROMPT = """Extract job posting information from the following content and return a JSON object with these fields:
- title: Job title (required, string)
- company: Company name (string or null)
- location: Job location (string or null)
- employment_type: Full-time, Part-time, Contract, etc. (string or null)
- salary_range: Salary information if mentioned (string or null)
- description: Full job description text (required, string)
- responsibilities: List of job responsibilities (array of strings)
- requirements: List of job requirements/qualifications (array of strings)
- benefits: List of benefits if mentioned (array of strings)
- remote_policy: Remote work policy if mentioned (string or null)
- experience_level: Required experience level (string or null)
- industry: Industry/sector (string or null)

Return ONLY valid JSON without any markdown formatting or explanation.

Content:
{content}"""

MAX_CONTENT_LENGTH = 50000


class AIParser:
    def __init__(self):
        self._settings = get_settings()

    @AGGRESSIVE_RETRY
    async def parse(self, content: str) -> tuple[JobDescriptionSchema, float]:
        client = get_openai_client()
        truncated_content = self._truncate_content(content)

        try:
            response = await client.chat.completions.create(
                model=self._settings.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a job posting parser. Extract structured information from job postings accurately.",
                    },
                    {
                        "role": "user",
                        "content": EXTRACTION_PROMPT.format(content=truncated_content),
                    },
                ],
                temperature=self._settings.openai_temperature,
                max_tokens=self._settings.openai_max_tokens,
                response_format={"type": "json_object"},
            )

            result_text = response.choices[0].message.content
            if not result_text:
                raise AIParsingError("Empty response from AI model")

            parsed_data = json.loads(result_text)
            confidence = self._calculate_confidence(parsed_data)

            job_data = JobDescriptionSchema(
                title=parsed_data.get("title", "Unknown Position"),
                company=parsed_data.get("company"),
                location=parsed_data.get("location"),
                employment_type=parsed_data.get("employment_type"),
                salary_range=parsed_data.get("salary_range"),
                description=parsed_data.get("description", ""),
                responsibilities=parsed_data.get("responsibilities", []),
                requirements=parsed_data.get("requirements", []),
                benefits=parsed_data.get("benefits", []),
                remote_policy=parsed_data.get("remote_policy"),
                experience_level=parsed_data.get("experience_level"),
                industry=parsed_data.get("industry"),
            )

            logger.info(
                "ai_parsing_success",
                title=job_data.title,
                confidence=confidence,
            )

            return job_data, confidence

        except json.JSONDecodeError as e:
            logger.error("ai_parsing_json_error", error=str(e))
            raise AIParsingError(f"Failed to parse AI response: {e}")
        except Exception as e:
            logger.error("ai_parsing_failed", error=str(e))
            raise AIParsingError(str(e))

    def _truncate_content(self, content: str) -> str:
        """Truncate and clean content for AI parsing."""
        # Remove scripts and styles
        content = TextTruncator.remove_scripts(content)
        content = re.sub(r"<style[^>]*>.*?</style>", "", content, flags=re.DOTALL | re.IGNORECASE)
        # Remove HTML tags
        content = re.sub(r"<[^>]+>", " ", content)
        # Normalize whitespace
        content = re.sub(r"\s+", " ", content).strip()

        # Truncate if needed
        if len(content) > MAX_CONTENT_LENGTH:
            logger.debug("ai_parser_content_truncated", original_length=len(content), max_length=MAX_CONTENT_LENGTH)
            content = TextTruncator.truncate(content, MAX_CONTENT_LENGTH)

        return content

    def _calculate_confidence(self, data: dict) -> float:
        """Calculate confidence using centralized calculator."""
        return ConfidenceCalculator.calculate_ai_parsed_confidence(data)


_ai_parser: AIParser | None = None


async def init_ai_parser() -> None:
    global _ai_parser
    _ai_parser = AIParser()
    settings = get_settings()
    if settings.openai_api_key:
        try:
            get_openai_client()
            logger.info("ai_parser_initialized", model=settings.openai_model)
        except AIParsingError:
            logger.warning("ai_parser_skipped", reason="openai_api_key_not_configured")
    else:
        logger.warning("ai_parser_skipped", reason="openai_api_key_not_configured")


def get_ai_parser() -> AIParser:
    if not _ai_parser:
        raise AIParsingError("AI parser not initialized")
    return _ai_parser
