"""Extractor specialized for builtin.com job listings."""

from lxml import html as lxml_html
from lxml_html_clean import Cleaner
from readability import Document
from app.extractors.base import BaseExtractor, ExtractionResult
from app.models.schemas import ExtractionMethod
from app.core.logging import get_logger
from app.utils.text_normalizer import TextNormalizer
from app.utils.confidence_calculator import ConfidenceCalculator


logger = get_logger(__name__)


class BuiltinExtractor(BaseExtractor):
    """
    Specialized extractor for builtin.com job postings.
    Handles builtin.com-specific HTML structure and selectors.
    """

    def __init__(self):
        self._cleaner = Cleaner(
            scripts=True,
            javascript=True,
            comments=True,
            style=True,
            inline_style=True,
            links=False,
            meta=True,
            page_structure=False,
            processing_instructions=True,
            remove_unknown_tags=False,
            safe_attrs_only=False,
            forms=True,
        )

    @property
    def method(self) -> ExtractionMethod:
        return ExtractionMethod.STATIC_HTML

    async def can_extract(self, url: str, html: str | None = None) -> bool:
        """Check if this is a builtin.com URL."""
        return url and "builtin.com" in url.lower() and html is not None and len(html) > 100

    async def extract(self, url: str, html: str | None = None) -> ExtractionResult:
        if not html:
            return ExtractionResult(
                success=False,
                method=self.method,
                error="No HTML content",
            )

        try:
            tree = lxml_html.fromstring(html)
            cleaned_tree = self._cleaner.clean_html(tree)

            # Builtin.com specific extraction logic
            title = self._extract_title(cleaned_tree)
            company = self._extract_company(cleaned_tree)
            location = self._extract_location(cleaned_tree)
            content = self._extract_description(cleaned_tree)

            # Fallback to readability if extraction sparse
            if not content or len(content) < 100:
                content = self._extract_with_readability(html)

            # Validate extraction
            if not title or len(title) < 5:
                logger.warning("builtin_extraction_no_title", url=url)
                return ExtractionResult(
                    success=False,
                    method=self.method,
                    error="Could not extract job title",
                )

            if not content or len(content) < 50:
                logger.warning("builtin_extraction_insufficient_content", url=url, content_len=len(content) if content else 0)
                return ExtractionResult(
                    success=False,
                    method=self.method,
                    error="Could not extract job description",
                )

            structured_data = {
                "title": title,
                "company": company or "",
                "location": location or "",
                "description": content,
            }

            confidence = ConfidenceCalculator.calculate_extracted_job_confidence(structured_data)

            logger.info(
                "builtin_extraction_success",
                url=url,
                title=title[:50],
                content_length=len(content),
            )

            return ExtractionResult(
                success=True,
                method=self.method,
                raw_content=html,
                structured_data=structured_data,
                confidence=confidence,
            )

        except Exception as e:
            logger.error("builtin_extraction_exception", url=url, error=str(e), error_type=type(e).__name__)
            return ExtractionResult(
                success=False,
                method=self.method,
                error=f"Extraction failed: {str(e)[:100]}",
            )

    def _extract_title(self, tree) -> str | None:
        """Extract job title from builtin.com page."""
        selectors = [
            "h1.position-title",
            "h1.job-title",
            "h1[class*='position']",
            "h1[class*='title']",
            ".position-header h1",
            "main h1",
            "h1",
        ]
        for selector in selectors:
            try:
                elements = tree.cssselect(selector)
                if elements:
                    text = elements[0].text_content().strip()
                    if text and len(text) > 3:
                        return TextNormalizer.clean_whitespace(text)
            except Exception:
                pass
        return None

    def _extract_company(self, tree) -> str | None:
        """Extract company name from builtin.com page."""
        selectors = [
            "span.company-name",
            "[data-test='company-name']",
            "a[href*='/company/']",
            "[class*='company'][class*='name']",
        ]
        for selector in selectors:
            try:
                elements = tree.cssselect(selector)
                if elements:
                    text = elements[0].text_content().strip()
                    if text:
                        return TextNormalizer.clean_whitespace(text)
            except Exception:
                pass
        return None

    def _extract_location(self, tree) -> str | None:
        """Extract location from builtin.com page."""
        selectors = [
            "span.location",
            "[data-test='job-location']",
            "[class*='location']",
        ]
        for selector in selectors:
            try:
                elements = tree.cssselect(selector)
                if elements:
                    text = elements[0].text_content().strip()
                    if text:
                        return TextNormalizer.clean_whitespace(text)
            except Exception:
                pass
        return None

    def _extract_description(self, tree) -> str | None:
        """Extract job description from builtin.com page."""
        selectors = [
            "div.position-description",
            "div.job-description",
            "section.job-details",
            "main > section",
            "[data-test='job-description']",
            "article",
            "main",
        ]

        for selector in selectors:
            try:
                elements = tree.cssselect(selector)
                if elements:
                    # Extract text content
                    text = elements[0].text_content()
                    cleaned = TextNormalizer.clean_whitespace(text)
                    # Check if we got substantial content
                    if cleaned and len(cleaned) > 80:
                        return cleaned
            except Exception:
                pass

        return None

    def _extract_with_readability(self, html: str) -> str:
        """Fallback: use readability library to extract main content."""
        try:
            doc = Document(html)
            summary = doc.summary()
            text = lxml_html.fromstring(summary).text_content()
            return TextNormalizer.clean_whitespace(text)
        except Exception as e:
            logger.warning("builtin_readability_failed", error=str(e))
            return ""
