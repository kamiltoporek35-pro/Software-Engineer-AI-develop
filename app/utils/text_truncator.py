"""Text truncation utilities."""

from typing import Optional
import re


class TextTruncator:
    """Centralized text truncation utilities."""

    # Regex for removing HTML and scripts
    SCRIPT_TAG_PATTERN = re.compile(r"<script[^>]*>.*?</script>", re.DOTALL | re.IGNORECASE)

    @staticmethod
    def truncate(
        text: Optional[str],
        max_length: int,
        suffix: str = "...",
    ) -> str:
        """
        Truncate text to max_length, appending suffix if truncated.
        
        Args:
            text: Text to truncate (or None/empty)
            max_length: Maximum length including suffix
            suffix: Suffix to append when truncated (default: "...")
            
        Returns:
            Truncated text
        """
        if not text:
            return ""

        if len(text) <= max_length:
            return text

        # Account for suffix length
        available_length = max_length - len(suffix)
        if available_length <= 0:
            # If max_length is too small for suffix, just return truncated text
            return text[:max_length]

        return text[:available_length] + suffix

    @staticmethod
    def truncate_normalized(
        text: Optional[str],
        max_length: int,
        suffix: str = "...",
    ) -> str:
        """
        Truncate text after normalizing whitespace to single spaces.
        Useful for content that may have newlines or extra spaces.
        
        Args:
            text: Text to normalize and truncate
            max_length: Maximum length including suffix
            suffix: Suffix to append when truncated (default: "...")
            
        Returns:
            Normalized and truncated text
        """
        if not text:
            return ""

        # Normalize whitespace first
        normalized = re.sub(r"\s+", " ", text).strip()
        return TextTruncator.truncate(normalized, max_length, suffix)

    @staticmethod
    def remove_scripts(html: str) -> str:
        """Remove script tags and their content from HTML."""
        return TextTruncator.SCRIPT_TAG_PATTERN.sub("", html)
