"""
High-performance PDF Resume Parser - Ultra-fast extraction optimized for speed.
Uses pypdf for 3-5x faster PDF text extraction than pdfplumber.
"""

import re
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

# Pre-compile regex patterns for performance
SECTION_PATTERNS = {
    "profile": re.compile(r"^\s*(professional\s+summary|profile|objective|about|summary)\s*[:\-]?\s*$", re.IGNORECASE | re.MULTILINE),
    "skills": re.compile(r"^\s*(skills|technical\s+skills|competencies)\s*[:\-]?\s*$", re.IGNORECASE | re.MULTILINE),
    "experience": re.compile(r"^\s*(professional\s+experience|work\s+experience|experience)\s*[:\-]?\s*$", re.IGNORECASE | re.MULTILINE),
    "education": re.compile(r"^\s*(education|academic|qualifications)\s*[:\-]?\s*$", re.IGNORECASE | re.MULTILINE),
}

EMAIL_PATTERN = re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')
PHONE_PATTERN = re.compile(r'\+?[\d][\d\s\-().]{6,}\d')
LINKEDIN_PATTERN = re.compile(r'(?:linkedin\.com/in/|linkedin\.com/profile/|www\.linkedin\.com/in/)[\w\-]+/?', re.IGNORECASE)
GITHUB_PATTERN = re.compile(r'(?:github\.com/|www\.github\.com/)[\w\-]+/?', re.IGNORECASE)

class FastResumeParser:
    """Ultra-fast resume parser optimized for speed."""

    @staticmethod
    def extract_from_pdf(pdf_path: str) -> Dict[str, Any]:
        """
        Extract resume data from PDF file with maximum speed.
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Dict with extracted resume data
        """
        try:
            pdf_reader = None
            # Prefer pypdf (modern), then PyPDF2, then pdfplumber as a compatibility fallback.
            try:
                from pypdf import PdfReader
                pdf_reader = PdfReader
            except ImportError:
                try:
                    from PyPDF2 import PdfReader
                    pdf_reader = PdfReader
                except ImportError:
                    pdf_reader = None

            full_text = ""
            if pdf_reader is not None:
                try:
                    reader = pdf_reader(pdf_path)
                    num_pages = min(len(reader.pages), 2)
                    for i in range(num_pages):
                        try:
                            page = reader.pages[i]
                            text = page.extract_text()
                            if text:
                                full_text += text + "\n"
                        except Exception:
                            continue
                except Exception as e:
                    logger.error(f"PDF read error with pypdf/PyPDF2: {e}")
                    full_text = ""
            else:
                try:
                    import pdfplumber
                    with pdfplumber.open(pdf_path) as pdf:
                        for i, page in enumerate(pdf.pages):
                            if i >= 2:
                                break
                            try:
                                text = page.extract_text() or ""
                                if text:
                                    full_text += text + "\n"
                            except Exception:
                                continue
                except ImportError:
                    error_msg = "PDF parser not installed. Install 'pypdf', 'PyPDF2', or 'pdfplumber'."
                    logger.error(error_msg)
                    return {
                        "success": False,
                        "error": error_msg,
                        "data": {}
                    }
                except Exception as e:
                    logger.error(f"PDF read error with pdfplumber: {e}")
                    full_text = ""

            if not full_text or len(full_text.strip()) < 10:
                return {
                    "success": False,
                    "error": "No text content found in PDF",
                    "data": {}
                }

            result = FastResumeParser.parse_text(full_text)
            return result

        except Exception as e:
            logger.error(f"PDF extraction failed: {e}")
            return {
                "success": False,
                "error": f"Failed to parse PDF: {str(e)}",
                "data": {}
            }

    @staticmethod
    def parse_text(text: str) -> Dict[str, Any]:
        """Fast parallel extraction of resume fields."""
        
        # Normalize text once
        lines = text.split("\n")
        text_lower = text.lower()
        phone_cc, phone_num = FastResumeParser._extract_phone_components(text)

        # Extract in parallel (all at once, no sequential dependencies)
        return {
            "success": True,
            "data": {
                "name": FastResumeParser._extract_name(lines),
                "email": FastResumeParser._extract_email(text),
                "phone": phone_num,
                "phone_country_code": phone_cc,
                "linkedin_url": FastResumeParser._extract_linkedin(text),
                "github_url": FastResumeParser._extract_github(text),
                "location": FastResumeParser._extract_location(text, lines),
                "profile": FastResumeParser._extract_profile(text_lower, lines),
                "profile_summary": FastResumeParser._extract_profile(text_lower, lines),
                "skills": FastResumeParser._extract_skills(text_lower, lines),
                "experience": [],  # Simplified
                "education": FastResumeParser._extract_education(text_lower, lines),
            }
        }

    @staticmethod
    def _extract_name(lines: list) -> Dict[str, str]:
        """Extract name from first 3 non-empty lines."""
        for line in lines[:3]:
            line = line.strip()
            if line and 5 < len(line) < 80 and line.replace(" ", "").isalpha():
                parts = line.split()
                if len(parts) >= 2:
                    return {
                        "first": parts[0],
                        "middle": " ".join(parts[1:-1]) if len(parts) > 2 else "",
                        "last": parts[-1],
                        "full": line
                    }
        return {"first": "", "middle": "", "last": "", "full": ""}

    @staticmethod
    def _extract_email(text: str) -> str:
        """Extract email - single match only."""
        match = EMAIL_PATTERN.search(text)
        return match.group(0) if match else ""

    @staticmethod
    def _extract_phone(text: str) -> str:
        """Extract phone number - first match only."""
        match = PHONE_PATTERN.search(text)
        if match:
            phone = match.group(0)
            return re.sub(r'[^\d]', '', phone)
        return ""

    @staticmethod
    def _extract_linkedin(text: str) -> str:
        """Extract LinkedIn URL - first match only."""
        match = LINKEDIN_PATTERN.search(text)
        return match.group(0) if match else ""

    @staticmethod
    def _extract_github(text: str) -> str:
        """Extract GitHub URL - first match only."""
        match = GITHUB_PATTERN.search(text)
        return match.group(0) if match else ""

    @staticmethod
    def _extract_location(text: str, lines: list) -> str:
        """Extract location from common patterns."""
        location_keywords = ['city', 'location', 'based', 'address']
        for line in lines[:10]:  # Check first 10 lines
            line_lower = line.lower()
            if any(kw in line_lower for kw in location_keywords):
                # Extract after colon if exists
                if ':' in line:
                    return line.split(':', 1)[1].strip()[:50]
                return line.replace(line.split()[0], "", 1).strip()[:50]
        return ""

    @staticmethod
    def _extract_phone_components(text: str) -> tuple[str, str]:
        """Extract country code + normalized phone from text."""

        def normalize_match(raw_phone: str) -> dict | None:
            cleaned = raw_phone.replace(' ', '').replace('(', '').replace(')', '').replace('.', '')
            if cleaned.startswith('00'):
                cleaned = '+' + cleaned[2:]

            if cleaned.startswith('+'):
                digits = re.sub(r'[^0-9]', '', cleaned)
                known_areas = ['+1', '+44', '+48', '+61', '+91', '+49', '+33', '+34', '+55', '+65']
                for code in sorted(known_areas, key=len, reverse=True):
                    code_digits = re.sub(r'[^0-9]', '', code)
                    if digits.startswith(code_digits):
                        rest = digits[len(code_digits):]
                        return {'country_code': code, 'phone': rest}
                return {'country_code': '', 'phone': re.sub(r'[^0-9]', '', cleaned)}

            digits_only = re.sub(r'[^0-9]', '', cleaned)
            if not digits_only:
                return None

            # Avoid year ranges accidentally captured as phone numbers
            if re.match(r'^\d{4,4}$', digits_only) or re.match(r'^\d{4,4}\d{4,4}$', digits_only):
                return None

            if len(digits_only) == 10:
                return {'country_code': '+1', 'phone': digits_only}
            if len(digits_only) == 9:
                return {'country_code': '+48', 'phone': digits_only}
            if len(digits_only) == 11 and digits_only.startswith('1'):
                return {'country_code': '+1', 'phone': digits_only[1:]}
            if len(digits_only) in (11, 12, 13):
                if digits_only.startswith('44'):
                    return {'country_code': '+44', 'phone': digits_only[2:]}
                if digits_only.startswith('48'):
                    return {'country_code': '+48', 'phone': digits_only[2:]}
                if digits_only.startswith('91'):
                    return {'country_code': '+91', 'phone': digits_only[2:]}

            return {'country_code': '+1', 'phone': digits_only}

        # Prefer explicit phone labels in text
        for line in text.splitlines():
            if re.search(r'\b(phone|mobile|tel|contact|cell|whatsapp)\b', line, re.IGNORECASE):
                candidates = re.findall(r'\+?[\d][\d\s\-().]{6,}\d', line)
                for raw in candidates:
                    n = normalize_match(raw)
                    if n and len(n['phone']) >= 7:
                        return n['country_code'], n['phone']

        # Fallback to generic candidate extraction ignoring date ranges
        candidates = re.findall(r'\+?[\d][\d\s\-().]{6,}\d', text)
        for raw in candidates:
            if re.search(r'\b\d{4}\s*[-–—]\s*\d{4}\b', raw):
                continue
            n = normalize_match(raw)
            if n and len(n['phone']) >= 7:
                return n['country_code'], n['phone']

        return '', ''

    @staticmethod
    def _extract_profile(text_lower: str, lines: list) -> str:
        """Extract professional summary - fast pattern match."""
        # Find profile section header
        for i, line in enumerate(lines):
            if SECTION_PATTERNS["profile"].search(line):
                # If header line contains inline summary content, preserve it
                inline_text = re.sub(
                    r'^(\s*(professional\s+summary|profile|objective|about|summary)\s*[:\-]?\s*)',
                    '',
                    line,
                    flags=re.IGNORECASE,
                ).strip()

                profile_lines = []
                if inline_text:
                    profile_lines.append(inline_text)

                # Accumulate lines until next known section header or empty-line terminator
                for j in range(i + 1, len(lines)):
                    next_line = lines[j].strip()
                    if not next_line:
                        # Keep blank lines for separation but stop if section ends
                        continue
                    if any(pattern.search(next_line) for key, pattern in SECTION_PATTERNS.items() if key != "profile"):
                        break
                    profile_lines.append(next_line)

                profile_text = " ".join(profile_lines).strip()
                return profile_text
        return ""

    @staticmethod
    def _extract_skills(text_lower: str, lines: list) -> Dict[str, list]:
        """Extract skills from resume, section-aware."""
        skills_lines = []
        section_found = False

        # Find skills section by header and collect until next section
        for i, line in enumerate(lines):
            if SECTION_PATTERNS["skills"].search(line):
                section_found = True
                continue
            if section_found:
                if not line.strip():
                    continue
                if any(pattern.search(line) for key, pattern in SECTION_PATTERNS.items() if key != "skills"):
                    break
                skills_lines.append(line.strip())

        # If no explicit section, find lines that mention skills keywords
        if not skills_lines:
            for line in lines:
                if re.search(r'\b(skills|technical\s+skills|competencies)\b', line, re.IGNORECASE):
                    payload = re.sub(r'(?i)\b(skills|technical\s+skills|competencies)\b\s*[:\-]?\s*', '', line).strip()
                    if payload:
                        skills_lines.append(payload)

        def split_skill_items(text: str) -> list:
            """Split skill item string by commas/semicolons while preserving parentheses groups."""
            results = []
            buffer = ""
            depth = 0

            for char in text:
                if char == '(':
                    depth += 1
                elif char == ')' and depth > 0:
                    depth -= 1

                if char == ',' and depth == 0:
                    item = buffer.strip()
                    if item:
                        results.append(item)
                    buffer = ""
                else:
                    buffer += char

            if buffer.strip():
                results.append(buffer.strip())

            # split semicolon boundaries as well
            final_items = []
            for item in results:
                for part in re.split(r';\s*', item):
                    if part.strip():
                        final_items.append(part.strip())
            return final_items

        def split_into_segments(content: str, default_category: str):
            """Split a skills content string into (category, text) pieces using inline uppercase headings."""
            segments = []
            # Inline subcategory boundaries like "Frontend:" or "AI & Data Engineering:" should split into dedicated categories
            parts = re.split(r'(?:(?<=^)|(?<=,))\s*(?=[A-Z][A-Za-z0-9&+()\- ]{2,}:\s*)', content)
            for part in parts:
                segment = part.strip(' ,;\n\t')
                if not segment:
                    continue
                match = re.match(r'^([A-Z][A-Za-z0-9&+()\- ]{2,})\s*:\s*(.*)$', segment)
                if match:
                    segments.append((match.group(1).strip(), match.group(2).strip()))
                else:
                    segments.append((default_category, segment.strip()))
            return segments

        # Parse lines into categories
        skills_map: Dict[str, list] = {}
        for line in skills_lines:
            base_category = "Technical Skills"
            raw_content = line

            if ':' in line:
                base_category, raw_content = line.split(':', 1)
                base_category = base_category.strip() or "Technical Skills"
            elif '-' in line and not re.search(r'\b(\d{4}|to)\b', line, re.IGNORECASE):
                base_category, raw_content = line.split('-', 1)
                base_category = base_category.strip() or "Technical Skills"

            for segment_category, segment_text in split_into_segments(raw_content, base_category):
                segment_category = segment_category.strip() or "Technical Skills"

                # Handle pipe-separated continuation in each subsegment
                if '|' in segment_text:
                    left, right = segment_text.split('|', 1)
                    left_items = split_skill_items(left)
                    right_items = split_skill_items(right)

                    if segment_category not in skills_map:
                        skills_map[segment_category] = []
                    for value in left_items:
                        if value and value not in skills_map[segment_category]:
                            skills_map[segment_category].append(value)
                    for value in right_items:
                        if value and value not in skills_map[segment_category]:
                            skills_map[segment_category].append(value)

                    continue

                parts = split_skill_items(segment_text)
                if not parts:
                    continue

                if segment_category not in skills_map:
                    skills_map[segment_category] = []

                for value in parts:
                    if value and value not in skills_map[segment_category]:
                        skills_map[segment_category].append(value)

        # Fallback to keyword-based if nothing parsed
        if not skills_map:
            common_skills = ['python', 'javascript', 'java', 'sql', 'react', 'fastapi', 'nodejs', 'typescript', 'git', 'docker', 'aws', 'kubernetes', 'mongodb', 'postgresql']
            detected = [skill for skill in common_skills if skill in text_lower]
            if detected:
                skills_map['Technical Skills'] = [skill.capitalize() for skill in detected]

        return skills_map

    @staticmethod
    def _extract_date_range(text: str) -> tuple[str, str]:
        """Extract a start/end education date range."""
        for pattern in [
            r'(?P<start>[A-Za-z]{3,9}\s*\d{4}|\d{4})\s*[-–—]\s*(?P<end>[A-Za-z]{3,9}\s*\d{4}|\d{4}|present|now)',
            r'(?P<start>[A-Za-z]{3,9}\s*\d{4}|\d{4})\s+to\s+(?P<end>[A-Za-z]{3,9}\s*\d{4}|\d{4}|present|now)',
            r'(?P<start>\d{4})\s+(?P<end>\d{4})',
        ]:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                return match.group('start').strip(), match.group('end').strip()
        return "", ""

    @staticmethod
    def _extract_education(text_lower: str, lines: list) -> list:
        """Extract education entries from resume text."""
        education_lines = []
        section_found = False

        for i, line in enumerate(lines):
            if SECTION_PATTERNS['education'].search(line):
                section_found = True
                continue
            if section_found:
                if not line.strip():
                    continue
                if any(pattern.search(line) for key, pattern in SECTION_PATTERNS.items() if key != 'education'):
                    break
                education_lines.append(line.strip())

        if not education_lines:
            for line in lines:
                if re.search(r'\b(university|college|school|bachelor|master|degree|phd|mba|bs|ms|ba|\d{4})\b', line, re.IGNORECASE):
                    education_lines.append(line.strip())

        entries = []
        for line in education_lines:
            clean = re.sub(r'(?i)^\s*(education|academic|qualifications)\s*[:\-]?\s*', '', line).strip()
            start_date, end_date = FastResumeParser._extract_date_range(clean)
            without_dates = clean
            if start_date and end_date:
                without_dates = re.sub(re.escape(start_date), '', without_dates, flags=re.IGNORECASE)
                without_dates = re.sub(re.escape(end_date), '', without_dates, flags=re.IGNORECASE)
                without_dates = re.sub(r'[\-–—]|\bto\b', ' ', without_dates, flags=re.IGNORECASE).strip()

            parts = [p.strip() for p in re.split(r'[;,|]', without_dates) if p.strip()]
            university = ''
            degree = ''
            location = ''
            description_parts = []

            for part in parts:
                low = part.lower()
                if 'university' in low or 'college' in low or 'school' in low:
                    if not university:
                        university = part
                    continue
                if any(token in low for token in ['degree', 'bachelor', 'master', 'mba', 'phd', 'bs', 'ms', 'ba']):
                    if not degree:
                        degree = part
                    continue
                if any(loc in low for loc in ['city', 'state', 'country', 'campus', 'district', 'region', 'uae', 'usa', 'uk', 'canada', 'germany', 'poland', 'france', 'netherlands', 'india', 'dubai', 'singapore', 'vietnam', 'brazil']):
                    if not location:
                        location = part
                    else:
                        description_parts.append(part)
                    continue
                description_parts.append(part)

            # fallback by position rules
            if not university and parts:
                for part in parts:
                    if 'university' in part.lower() or 'college' in part.lower() or 'school' in part.lower():
                        university = part
                        break
            if not degree and parts:
                for part in parts:
                    low = part.lower()
                    if any(token in low for token in ['degree', 'bachelor', 'master', 'mba', 'phd', 'bs', 'ms', 'ba']):
                        degree = part
                        break
            if not location and parts:
                for part in parts[::-1]:
                    if any(loc in part.lower() for loc in ['city', 'state', 'country', 'campus', 'district', 'region', 'dubai', 'singapore', 'uae', 'uk', 'usa']):
                        location = part
                        break
                if not location and parts:
                    # assume last component may be location if not otherwise identified
                    possible_location = parts[-1]
                    if possible_location and possible_location.lower() not in [university.lower(), degree.lower()]:
                        location = possible_location

            description = ' '.join([p for p in description_parts if p and p != university and p != degree and p != location])

            if university or degree or description or start_date or end_date or location:
                entries.append({
                    'university': university,
                    'degree': degree,
                    'location': location,
                    'period_start': start_date,
                    'period_end': end_date,
                    'description': description.strip(),
                })

        return entries
