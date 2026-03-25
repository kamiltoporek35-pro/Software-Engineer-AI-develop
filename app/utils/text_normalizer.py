"""Text normalization and cleaning utilities."""

import re
from typing import Optional


class TextNormalizer:
    """Centralized text normalization and cleaning utilities."""

    # Regex patterns for normalization
    MULTIPLE_NEWLINES_PATTERN = re.compile(r"[\r\n]+")
    MULTIPLE_SPACES_PATTERN = re.compile(r"[ \t]+")
    MULTIPLE_WHITESPACE_PATTERN = re.compile(r"\s+")
    NON_WORD_PATTERN = re.compile(r"[^\w\s]")

    TITLE_NORMALIZE_PATTERN = re.compile(r"[^\w\s-]")

    @staticmethod
    def clean_whitespace(text: Optional[str]) -> str:
        """
        Clean excessive whitespace from text.
        Handles multiple newlines, tabs, and consecutive spaces.
        """
        if not text:
            return ""

        # Normalize newlines
        text = TextNormalizer.MULTIPLE_NEWLINES_PATTERN.sub("\n", text)
        # Normalize spaces/tabs on each line
        text = TextNormalizer.MULTIPLE_SPACES_PATTERN.sub(" ", text)
        # Strip each line but preserve line structure
        lines = [line.strip() for line in text.split("\n")]
        # Remove empty lines
        lines = [line for line in lines if line]
        return "\n".join(lines)

    @staticmethod
    def normalize_to_single_line(text: Optional[str]) -> str:
        """
        Normalize text to single line with normalized whitespace.
        Useful for titles, company names, etc.
        """
        if not text:
            return ""
        # Replace all whitespace with single space
        text = TextNormalizer.MULTIPLE_WHITESPACE_PATTERN.sub(" ", text)
        return text.strip()

    @staticmethod
    def normalize_job_title(title: str) -> str:
        """
        Normalize job title by lowercasing, removing special chars, and normalizing whitespace.
        Used for job title deduplication.
        """
        s = title.lower().strip()
        # Remove special characters but keep hyphens
        s = TextNormalizer.TITLE_NORMALIZE_PATTERN.sub("", s)
        # Remove remaining non-word characters except spaces
        s = TextNormalizer.NON_WORD_PATTERN.sub("", s)
        # Normalize whitespace
        s = TextNormalizer.MULTIPLE_WHITESPACE_PATTERN.sub(" ", s)
        return s.strip()

    @staticmethod
    def normalize_company_name(company: str) -> str:
        """
        Normalize company name for deduplication.
        Similar to job title normalization.
        """
        return TextNormalizer.normalize_job_title(company)

    @staticmethod
    def remove_extra_whitespace(text: Optional[str]) -> str:
        """Simple whitespace normalization to single spaces."""
        if not text:
            return ""
        return TextNormalizer.MULTIPLE_WHITESPACE_PATTERN.sub(" ", text).strip()
