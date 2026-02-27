import hashlib
import re
from difflib import SequenceMatcher
from urllib.parse import urlparse, urlunparse
from typing import List, Tuple, Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from app.models.database import ValidJob, InvalidJob
from app.services.url_manager import URLManager
from app.core.logging import get_logger
import tldextract

logger = get_logger(__name__)


class DuplicationChecker:
    def __init__(self, db_session: AsyncSession):
        self.db_session = db_session
        self.similarity_threshold = 0.85
        self.url_similarity_threshold = 0.9

    def normalize_url(self, url: str) -> str:
        """Normalize URL for comparison"""
        try:
            return URLManager.normalize_url(url)
        except Exception:
            return url.strip().lower()

    def extract_domain(self, url: str) -> str:
        """Extract domain from URL"""
        try:
            extracted = tldextract.extract(url)
            return f"{extracted.domain}.{extracted.suffix}".lower()
        except Exception:
            return urlparse(url).netloc.lower()

    def generate_content_hash(
        self,
        title: str = "",
        company: str = "",
        description: str = "",
    ) -> Optional[str]:
        """Generate similarity hash for content comparison.

        Returns None when there is no meaningful content to hash.
        """
        content = f"{title or ''} {company or ''} {description or ''}".lower()
        content = re.sub(r'\s+', ' ', content)
        content = re.sub(r'[^\w\s]', '', content).strip()

        if not content:
            return None

        return hashlib.sha256(content.encode()).hexdigest()

    def calculate_text_similarity(self, text1: str, text2: str) -> float:
        """Calculate similarity between two text strings"""
        if not text1 or not text2:
            return 0.0
        
        # Normalize texts
        text1 = re.sub(r'\s+', ' ', text1.lower().strip())
        text2 = re.sub(r'\s+', ' ', text2.lower().strip())
        
        return SequenceMatcher(None, text1, text2).ratio()

    def calculate_url_similarity(self, url1: str, url2: str) -> float:
        """Calculate similarity between two URLs"""
        norm1 = self.normalize_url(url1)
        norm2 = self.normalize_url(url2)
        
        if norm1 == norm2:
            return 1.0
        
        return SequenceMatcher(None, norm1, norm2).ratio()

    async def check_exact_url_duplicate(self, url: str, company: str = None) -> Tuple[bool, Optional[str]]:
        """Check for exact URL duplicates"""
        normalized_url = self.normalize_url(url)
        
        # Check in valid jobs
        stmt = select(ValidJob).where(ValidJob.normalized_url == normalized_url)
        if company:
            stmt = stmt.where(ValidJob.company.ilike(f"%{company}%"))
        
        result = await self.db_session.execute(stmt)
        valid_job = result.scalar_one_or_none()
        if valid_job:
            logger.debug("duplicate_check_exact_url", match_type="valid_job", job_id=valid_job.id, url=url)
            return True, valid_job.id
        
        # Check in invalid jobs
        stmt = select(InvalidJob).where(InvalidJob.normalized_url == normalized_url)
        if company:
            stmt = stmt.where(InvalidJob.company.ilike(f"%{company}%"))
        
        result = await self.db_session.execute(stmt)
        invalid_job = result.scalar_one_or_none()
        if invalid_job:
            logger.debug("duplicate_check_exact_url", match_type="invalid_job", job_id=invalid_job.id, url=url)
            return True, invalid_job.id

        # Fallback: re-normalize stored source_url values.
        # This catches cases where older rows were stored with a different normalizer
        # (e.g. tracking params like ?src=LinkedIn were not stripped).
        canonical = normalized_url
        canonical_prefix = canonical.split('?', 1)[0]
        domain = self.extract_domain(url)

        valid_stmt = select(ValidJob).where(
            and_(
                ValidJob.domain == domain,
                or_(
                    ValidJob.source_url.ilike(f"{canonical_prefix}%"),
                    ValidJob.normalized_url.ilike(f"{canonical_prefix}%"),
                ),
            )
        )
        if company:
            valid_stmt = valid_stmt.where(ValidJob.company.ilike(f"%{company}%"))

        valid_result = await self.db_session.execute(valid_stmt)
        for job in valid_result.scalars().all():
            if self.normalize_url(job.source_url) == canonical:
                return True, job.id

        invalid_stmt = select(InvalidJob).where(
            and_(
                InvalidJob.domain == domain,
                or_(
                    InvalidJob.source_url.ilike(f"{canonical_prefix}%"),
                    InvalidJob.normalized_url.ilike(f"{canonical_prefix}%"),
                ),
            )
        )
        if company:
            invalid_stmt = invalid_stmt.where(InvalidJob.company.ilike(f"%{company}%"))

        invalid_result = await self.db_session.execute(invalid_stmt)
        for job in invalid_result.scalars().all():
            if self.normalize_url(job.source_url) == canonical:
                return True, job.id
        
        return False, None

    async def check_company_duplicates(self, url: str, title: str = "", company: str = "", 
                                      description: str = "") -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Check for duplicates from the same company using advanced algorithms"""
        if not company:
            return False, None
        
        domain = self.extract_domain(url)
        content_hash = self.generate_content_hash(title, company, description)
        
        # Check valid jobs for same company
        stmt = select(ValidJob).where(
            and_(
                ValidJob.company.ilike(f"%{company}%"),
                ValidJob.domain == domain
            )
        )
        
        result = await self.db_session.execute(stmt)
        valid_jobs = result.scalars().all()
        
        best_match = None
        best_score = 0.0
        
        for job in valid_jobs:
            # URL similarity
            url_sim = self.calculate_url_similarity(url, job.source_url)
            
            # Content similarity
            title_sim = self.calculate_text_similarity(title, job.title or "")
            desc_sim = self.calculate_text_similarity(description, job.description or "")
            content_sim = max(title_sim, desc_sim)
            
            # Hash similarity (exact content match)
            hash_match = (content_hash is not None and content_hash == job.similarity_hash)
            
            # Combined similarity score
            combined_score = (url_sim * 0.4 + content_sim * 0.6)
            
            if hash_match:
                combined_score = 1.0
            
            if combined_score > best_score and combined_score >= self.similarity_threshold:
                best_score = combined_score
                best_match = {
                    "job_id": job.id,
                    "similarity_score": combined_score,
                    "url_similarity": url_sim,
                    "content_similarity": content_sim,
                    "hash_match": hash_match,
                    "match_type": "valid_job"
                }
        
        # Check invalid jobs for same company
        stmt = select(InvalidJob).where(
            and_(
                InvalidJob.company.ilike(f"%{company}%"),
                InvalidJob.domain == domain
            )
        )
        
        result = await self.db_session.execute(stmt)
        invalid_jobs = result.scalars().all()
        
        for job in invalid_jobs:
            url_sim = self.calculate_url_similarity(url, job.source_url)
            title_sim = self.calculate_text_similarity(title, job.title or "")
            desc_sim = self.calculate_text_similarity(description, job.description or "")
            content_sim = max(title_sim, desc_sim)
            hash_match = (content_hash is not None and content_hash == job.similarity_hash)
            
            combined_score = (url_sim * 0.4 + content_sim * 0.6)
            
            if hash_match:
                combined_score = 1.0
            
            if combined_score > best_score and combined_score >= self.similarity_threshold:
                best_score = combined_score
                best_match = {
                    "job_id": job.id,
                    "similarity_score": combined_score,
                    "url_similarity": url_sim,
                    "content_similarity": content_sim,
                    "hash_match": hash_match,
                    "match_type": "invalid_job"
                }
        
        return best_match is not None, best_match

    async def check_cross_company_duplicates(self, url: str, title: str = "", company: str = "", 
                                           description: str = "") -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Check for duplicates across different companies (potential reposts)"""
        content_hash = self.generate_content_hash(title, company, description)

        # If the user didn't provide meaningful content (common for URL-only submits),
        # do not attempt content-hash based matching.
        if content_hash is None:
            return False, None
        
        # Check for exact content hash matches across all companies
        stmt = select(ValidJob).where(ValidJob.similarity_hash == content_hash)
        result = await self.db_session.execute(stmt)
        hash_matches = result.scalars().all()
        
        if hash_matches:
            # Found exact content match
            job = hash_matches[0]
            return True, {
                "job_id": job.id,
                "similarity_score": 1.0,
                "url_similarity": 0.0,
                "content_similarity": 1.0,
                "hash_match": True,
                "match_type": "cross_company_valid",
                "original_company": job.company
            }
        
        # Check for high similarity content
        stmt = select(ValidJob).where(
            and_(
                ValidJob.company != company,
                ValidJob.title.isnot(None),
                ValidJob.description.isnot(None)
            )
        )
        
        result = await self.db_session.execute(stmt)
        all_jobs = result.scalars().all()
        
        best_match = None
        best_score = 0.0
        
        for job in all_jobs:
            title_sim = self.calculate_text_similarity(title, job.title or "")
            desc_sim = self.calculate_text_similarity(description, job.description or "")
            content_sim = max(title_sim, desc_sim)
            
            # For cross-company, we need higher content similarity
            if content_sim >= 0.95:  # Very high threshold for cross-company
                combined_score = content_sim
                
                if combined_score > best_score:
                    best_score = combined_score
                    best_match = {
                        "job_id": job.id,
                        "similarity_score": combined_score,
                        "url_similarity": 0.0,
                        "content_similarity": content_sim,
                        "hash_match": False,
                        "match_type": "cross_company_valid",
                        "original_company": job.company
                    }
        
        return best_match is not None, best_match

    async def comprehensive_duplicate_check(self, url: str, title: str = "", company: str = "", 
                                          description: str = "") -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Comprehensive duplicate check using all algorithms"""
        
        # 1. Check exact URL duplicates
        is_exact_dup, exact_dup_id = await self.check_exact_url_duplicate(url, company)
        if is_exact_dup:
            logger.info("comprehensive_duplicate_check_match", match_type="exact_url", job_id=exact_dup_id, url=url)
            return True, {
                "job_id": exact_dup_id,
                "similarity_score": 1.0,
                "url_similarity": 1.0,
                "content_similarity": 1.0,
                "hash_match": True,
                "match_type": "exact_url",
                "duplication_reason": "Exact URL match"
            }
        
        # 2. Check company duplicates
        is_company_dup, company_match = await self.check_company_duplicates(url, title, company, description)
        if is_company_dup:
            company_match["duplication_reason"] = "Similar job from same company"
            logger.info("comprehensive_duplicate_check_match", match_type="company", job_id=company_match.get("job_id"), url=url, score=company_match.get("similarity_score"))
            return True, company_match
        
        # 3. Check cross-company duplicates
        is_cross_dup, cross_match = await self.check_cross_company_duplicates(url, title, company, description)
        if is_cross_dup:
            cross_match["duplication_reason"] = "Similar job posted by different company"
            logger.info("comprehensive_duplicate_check_match", match_type="cross_company", job_id=cross_match.get("job_id"), url=url)
            return True, cross_match
        
        logger.debug("comprehensive_duplicate_check_no_match", url=url)
        return False, None
