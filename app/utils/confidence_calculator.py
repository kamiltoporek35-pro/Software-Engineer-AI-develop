"""Confidence score calculation utilities."""

from typing import Dict, Any


class ConfidenceCalculator:
    """Centralized confidence score calculation for job data."""

    # Minimum and maximum confidence scores
    MIN_CONFIDENCE = 0.0
    MAX_CONFIDENCE = 1.0

    @staticmethod
    def calculate_extracted_job_confidence(data: Dict[str, Any]) -> float:
        """
        Calculate confidence score for extracted job data.
        Used by HTML and API extractors.
        
        Scoring:
        - Title: 0.30
        - Description (>200 chars): 0.40
        - Company: 0.15
        - Location: 0.15
        Total max: 0.85 (allows for improvement via AI parsing)
        
        Args:
            data: Dictionary with job data (title, description, company, location)
            
        Returns:
            Confidence score 0.0-0.85
        """
        score = 0.0

        if data.get("title"):
            score += 0.30

        if data.get("description") and len(str(data["description"])) > 200:
            score += 0.40

        if data.get("company"):
            score += 0.15

        if data.get("location"):
            score += 0.15

        return min(score, 0.85)

    @staticmethod
    def calculate_ai_parsed_confidence(data: Dict[str, Any]) -> float:
        """
        Calculate confidence score for AI-parsed job data.
        Higher confidence possible than extracted data (up to 1.0).
        
        Scoring:
        - Valid title (not 'Unknown Position'): 0.25
        - Description (>100 chars): 0.25
        - Company: 0.15
        - Location: 0.10
        - Requirements (non-empty): 0.10
        - Responsibilities (non-empty): 0.10
        - Salary/Employment type: 0.05
        Total max: 1.0
        
        Args:
            data: Dictionary with AI-parsed job data
            
        Returns:
            Confidence score 0.0-1.0
        """
        score = 0.0

        # Title validation
        if data.get("title") and data["title"] != "Unknown Position":
            score += 0.25

        # Description length validation
        desc = data.get("description", "")
        if desc and len(str(desc)) > 100:
            score += 0.25

        # Company
        if data.get("company"):
            score += 0.15

        # Location
        if data.get("location"):
            score += 0.10

        # Requirements
        if data.get("requirements") and len(data["requirements"]) > 0:
            score += 0.10

        # Responsibilities
        if data.get("responsibilities") and len(data["responsibilities"]) > 0:
            score += 0.10

        # Salary or employment type
        if data.get("salary_range") or data.get("employment_type"):
            score += 0.05

        return min(score, ConfidenceCalculator.MAX_CONFIDENCE)

    @staticmethod
    def calculate_match_confidence(match_score: float, job_confidence: float) -> float:
        """
        Calculate final confidence for a job match.
        Combines match quality with job data confidence.
        
        Args:
            match_score: Match score (0.0-1.0)
            job_confidence: Job data confidence (0.0-1.0)
            
        Returns:
            Combined confidence score (0.0-1.0)
        """
        # Average the scores (could be weighted if needed)
        combined = (match_score + job_confidence) / 2.0
        return min(combined, ConfidenceCalculator.MAX_CONFIDENCE)
