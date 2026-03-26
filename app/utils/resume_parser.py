"""PDF Resume Parser - High-performance extraction."""

# Import the fast parser
from app.utils.resume_parser_fast import FastResumeParser

class ResumeParser:
    """Resume parser wrapper for backward compatibility."""
    
    @staticmethod
    def extract_from_pdf(pdf_path: str):
        """Extract resume data from PDF using fast parser."""
        return FastResumeParser.extract_from_pdf(pdf_path)
    
    @staticmethod
    def parse_text(text: str):
        """Parse resume text using fast parser."""
        return FastResumeParser.parse_text(text)
        
        # Extract email, phone, and URLs
        email = ResumeParser._extract_email(text)
        phone_data = ResumeParser._extract_phone_and_country(text)
        linkedin_url = ResumeParser._extract_linkedin_url(text)
        github_url = ResumeParser._extract_github_url(text)
        location = ResumeParser._extract_location(text)
        
        # Split into sections
        sections = ResumeParser._split_by_sections(text)
        
        # Parse each section
        profile_section = sections.get("profile", "").strip()
        # If profile section exists, use it. Otherwise, parse the full text
        profile = ResumeParser._parse_profile(profile_section or text, text)
        skills = ResumeParser._parse_skills(sections.get("skills", ""))
        experience = ResumeParser._parse_experience(sections.get("experience", ""))
        education = ResumeParser._parse_education(sections.get("education", ""))
        
        return {
            "success": True,
            "data": {
                "name": name,
                "email": email,
                "phone": phone_data["phone"],
                "phone_country_code": phone_data["country_code"],
                "linkedin_url": linkedin_url,
                "github_url": github_url,
                "location": location,
                "profile": profile,
                "skills": skills,
                "experience": experience,
                "education": education,
            }
        }

    @staticmethod
    def _extract_name(text: str) -> Dict[str, str]:
        """Extract name from resume."""
        lines = text.split("\n")
        
        # Usually name is in first few lines
        for line in lines[:5]:
            line_clean = line.strip()
            if line_clean and len(line_clean) < 100 and not any(c.isdigit() for c in line_clean):
                # Parse name components
                parts = line_clean.split()
                if len(parts) >= 2:
                    first_name = parts[0]
                    last_name = parts[-1]
                    middle_name = " ".join(parts[1:-1]) if len(parts) > 2 else ""
                    
                    # Validate looks like a name
                    if first_name.isalpha() and last_name.isalpha():
                        return {
                            "first": first_name,
                            "middle": middle_name,
                            "last": last_name,
                            "full": line_clean
                        }
        
        return {"first": "", "middle": "", "last": "", "full": ""}

    @staticmethod
    def _extract_email(text: str) -> str:
        """Extract email address from resume."""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        matches = re.findall(email_pattern, text)
        return matches[0] if matches else ""

    @staticmethod
    def _extract_phone_and_country(text: str) -> Dict[str, str]:
        """Extract phone number and country code from resume."""

        # Normalize unicode spaces and weird dash characters
        normalized_text = text.replace('\xa0', ' ').replace('\u200b', '').replace('\u2011', '-').strip()

        def normalize_match(raw_phone: str) -> Dict[str, str] | None:
            cleaned = re.sub(r'[^\d+]', '', raw_phone)
            digits_only = re.sub(r'[^\d]', '', cleaned)
            if not digits_only or len(digits_only) < 7:
                return None

            country_code = ""
            phone_number = digits_only

            if cleaned.startswith('+') or cleaned.startswith('00'):
                if cleaned.startswith('00'):
                    cleaned = '+' + cleaned[2:]

                valid_codes = [
                    '+971', '+972', '+966', '+963', '+962', '+61', '+65', '+64', '+63', '+62', '+60',
                    '+55', '+54', '+52', '+49', '+48', '+47', '+46', '+45', '+44', '+43', '+42', '+41',
                    '+40', '+39', '+38', '+34', '+33', '+32', '+31', '+30', '+27', '+20', '+7', '+1',
                    '+91', '+81', '+86', '+90', '+94', '+98', '+92', '+88', '+380', '+852', '+886', '+351', '+353', '+420', '+36', '+358'
                ]
                valid_codes = sorted(valid_codes, key=len, reverse=True)

                for candidate in valid_codes:
                    candidate_digits = re.sub(r'[^\d]', '', candidate)
                    if digits_only.startswith(candidate_digits):
                        country_code = candidate
                        phone_number = digits_only[len(candidate_digits):]
                        break

                if not country_code:
                    # fallback: keep full number; no explicit country recognized
                    phone_number = digits_only

            return {"phone": phone_number, "country_code": country_code}

        # 1) Search for explicit phone lines first (phone/mobile/tel/contact)
        for line in normalized_text.splitlines():
            if re.search(r'\b(phone|mobile|tel|contact|phone no|phone number)\b', line, re.IGNORECASE):
                line_matches = re.findall(r'\+?[\d][\d\s\-().]{6,}\d', line)
                for raw in line_matches:
                    normalized = normalize_match(raw)
                    if normalized:
                        return normalized

        # 2) Fallback to any candidate in entire text
        generic_candidates = re.findall(r'\+?[\d][\d\s\-().]{6,}\d', normalized_text)
        for raw in generic_candidates:
            normalized = normalize_match(raw)
            if normalized:
                return normalized

        # 3) If nothing found, return empty phone and empty country so UI can fallback
        return {"phone": "", "country_code": ""}

    @staticmethod
    def _extract_linkedin_url(text: str) -> str:
        """Extract LinkedIn URL from resume."""
        linkedin_pattern = r'(?:https?://)?(?:www\.)?linkedin\.com/in/[^\s]+'
        matches = re.findall(linkedin_pattern, text, re.IGNORECASE)
        if not matches:
            # allow text only containing linkedin.com/in/ without scheme
            matches = re.findall(r'linkedin\.com/in/[^\s]+', text, re.IGNORECASE)
        return matches[0] if matches else ""

    @staticmethod
    def _extract_github_url(text: str) -> str:
        """Extract GitHub URL from resume."""
        github_pattern = r'https?://(?:www\.)?github\.com/[^\s]+'
        matches = re.findall(github_pattern, text, re.IGNORECASE)
        return matches[0] if matches else ""

    @staticmethod
    def _extract_location(text: str) -> str:
        """Extract location/country from resume."""
        # Look for common location patterns near phone/email section
        location_pattern = r'(London|New York|San Francisco|Dubai|Berlin|Warsaw|USA|UK|Poland|Germany|France|Netherlands)'
        matches = re.findall(location_pattern, text, re.IGNORECASE)
        return matches[0] if matches else ""

    @staticmethod
    def _split_by_sections(text: str) -> Dict[str, str]:
        """Split resume text into sections by headers."""
        sections = {
            "profile": "",
            "skills": "",
            "experience": "",
            "education": "",
            "certificates": ""
        }
        
        lines = text.split("\n")
        current_section = None
        section_content = []
        
        for line in lines:
            # Check if this line is a section header
            matched_section = None
            for section_key, pattern in ResumeParser.SECTION_HEADERS.items():
                if re.search(pattern, line, re.IGNORECASE):
                    # Save previous section
                    if current_section and section_content:
                        sections[current_section] = "\n".join(section_content)
                    
                    current_section = section_key
                    section_content = []
                    matched_section = section_key
                    break
            
            # If not a header, add to current section
            if not matched_section and current_section:
                section_content.append(line)
        
        # Save last section
        if current_section and section_content:
            sections[current_section] = "\n".join(section_content)
        
        return sections

    @staticmethod
    def _parse_profile(text: str, full_text: Optional[str] = None) -> str:
        """Parse profile/summary section (preserve full profile text)."""
        if not text:
            return ""

        normalized = text.replace("\xa0", " ").replace("\u200b", "").replace("\u2011", "-").strip()
        lines = [l.rstrip() for l in normalized.split("\n") if l.strip()]
        if not lines:
            return ""

        # Remove a leading profile headline if present
        headline_regex = re.compile(r'^(PROFESSIONAL\s+SUMMARY|PROFILE|OBJECTIVE|ABOUT|SUMMARY)\s*[:\-]?\s*$', re.IGNORECASE)
        if headline_regex.match(lines[0].strip()):
            lines = lines[1:]

        # Stop at next known section header
        section_header_regex = re.compile(
            r'^(SKILLS|TECHNICAL\s+SKILLS|COMPETENCIES|EXPERIENCE|WORK\s+EXPERIENCE|EDUCATION|ACADEMIC|QUALIFICATIONS|CERTIFICATIONS|CERTIFICATES|CREDENTIALS)\s*[:\-]?$',
            re.IGNORECASE
        )

        profile_lines: list[str] = []
        for line in lines:
            if section_header_regex.match(line.strip()):
                break
            profile_lines.append(line)

        if not profile_lines:
            profile_lines = lines

        profile_text = "\n".join(profile_lines).strip()

        # If extracted profile is too short, attempt a better fallback from full text
        if full_text and (len(profile_text) < 40 or len(profile_text.split()) < 5):
            fallback = ResumeParser._infer_profile_from_full_text(full_text)
            if fallback:
                return fallback

        return profile_text

    @staticmethod
    def _infer_profile_from_full_text(full_text: str) -> str:
        """Infer profile/summary from entire text as a fallback when section text is too short."""
        if not full_text:
            return ""

        lines = [l.strip() for l in full_text.splitlines() if l.strip()]

        # 1. Look for explicit profile header with inline content or following lines
        header_pattern = re.compile(
            r'^(PROFESSIONAL\s+SUMMARY|PROFILE|OBJECTIVE|ABOUT|SUMMARY)\s*[:\-]?\s*(.*)$',
            re.IGNORECASE
        )

        section_header_regex = re.compile(
            r'^(SKILLS|TECHNICAL\s+SKILLS|COMPETENCIES|EXPERIENCE|WORK\s+EXPERIENCE|EDUCATION|ACADEMIC|QUALIFICATIONS|CERTIFICATIONS|CERTIFICATES|CREDENTIALS)\s*[:\-]?$',
            re.IGNORECASE
        )

        for idx, line in enumerate(lines):
            header_match = header_pattern.match(line)
            if header_match:
                after_header = header_match.group(2).strip()
                profile_lines = []
                if after_header:
                    profile_lines.append(after_header)

                for next_line in lines[idx+1:]:
                    if section_header_regex.match(next_line):
                        break
                    profile_lines.append(next_line)

                joined = " ".join(profile_lines).strip()
                if joined and len(joined) > 20:
                    return joined

        # 2. No explicit header, take the first 3 non-header, non-contact lines up to first section marker
        candidate_lines = []
        for line in lines:
            if section_header_regex.match(line):
                break
            if re.search(r'\b(phone|mobile|tel|contact|email|linkedin|github)\b', line, re.IGNORECASE):
                continue
            candidate_lines.append(line)
            if len(candidate_lines) >= 3:
                break

        if candidate_lines:
            candidate_text = " ".join(candidate_lines).strip()
            if candidate_text:
                return candidate_text

        return ""


    @staticmethod
    def _parse_skills(text: str) -> Dict[str, List[str]]:
        """
        Parse skills section.
        Split content by ':', first part is category, remaining content is skills.
        Returns: {category: [skill1, skill2, ...]}
        """
        skills_dict = {}
        
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        
        if not lines:
            return skills_dict
        
        for line in lines:
            # Look for content that includes "Skills" or similar
            if ":" in line:
                # Split by ':' - first part is category, rest is skills
                parts = line.split(":", 1)
                if len(parts) == 2:
                    category = parts[0].strip()
                    skills_content = parts[1].strip()
                    
                    # Split skills by comma and clean
                    skills_list = []
                    for skill in skills_content.split(","):
                        skill_clean = skill.strip()
                        if skill_clean and len(skill_clean) < 100:
                            skills_list.append(skill_clean)
                    
                    if category and skills_list:
                        skills_dict[category] = skills_list
        
        # If no ':' found, try to find lines with skills keywords
        if not skills_dict:
            skills_keywords = ["skills", "technical skills", "competencies"]
            for line in lines:
                if any(keyword in line.lower() for keyword in skills_keywords):
                    # If found, treat the rest of the line as skills
                    for keyword in skills_keywords:
                        if keyword in line.lower():
                            parts = re.split(r'\b' + re.escape(keyword) + r'\b', line, flags=re.IGNORECASE)
                            if len(parts) > 1:
                                skills_content = parts[1].strip()
                                skills_list = [s.strip() for s in skills_content.split(",") if s.strip()]
                                if skills_list:
                                    skills_dict["Technical Skills"] = skills_list
                                break
                    if skills_dict:
                        break
        
        return skills_dict

    @staticmethod
    def _parse_experience(text: str) -> List[Dict[str, str]]:
        """Parse work experience section."""
        experiences = []
        
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        
        current_job = None
        
        for line in lines:
            # Job titles usually have company and position
            # Pattern: "Company Name | Position Title" or "Position Title at Company Name"
            
            if " at " in line or " | " in line:
                # New job entry
                if current_job:
                    experiences.append(current_job)
                
                # Parse job line
                if " at " in line:
                    position, company = line.split(" at ", 1)
                elif " | " in line:
                    company, position = line.split(" | ", 1)
                
                current_job = {
                    "company": company.strip(),
                    "title": position.strip(),
                    "description": ""
                }
            elif current_job:
                # Add to description
                if current_job["description"]:
                    current_job["description"] += " " + line
                else:
                    current_job["description"] = line
        
        if current_job:
            experiences.append(current_job)
        
        return experiences

    @staticmethod
    def _extract_date_range(text: str) -> tuple[str, str]:
        """Extract an education date range (start/end) from text."""
        match = re.search(r"(?P<start>[A-Za-z]{3,9}\s*\d{4}|\d{4})\s*[-–—]\s*(?P<end>[A-Za-z]{3,9}\s*\d{4}|\d{4}|present|now)", text, flags=re.IGNORECASE)
        if match:
            return match.group('start').strip(), match.group('end').strip()

        match = re.search(r"(?P<start>[A-Za-z]{3,9}\s*\d{4}|\d{4})\s+to\s+(?P<end>[A-Za-z]{3,9}\s*\d{4}|\d{4}|present|now)", text, flags=re.IGNORECASE)
        if match:
            return match.group('start').strip(), match.group('end').strip()

        match = re.search(r"(?P<start>\d{4})\s+(?P<end>\d{4})", text)
        if match:
            return match.group('start').strip(), match.group('end').strip()

        return "", ""

    @staticmethod
    def _parse_education(text: str) -> List[Dict[str, str]]:
        """Parse education section."""
        education_list = []
        
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        
        for line in lines:
            # Look for content that includes "Education" or similar, or just parse education-like content
            education_keywords = ["education", "academic", "qualifications"]
            has_education_keyword = any(keyword in line.lower() for keyword in education_keywords)
            
            # Check if this line looks like education content (contains university/degree keywords or dates)
            education_indicators = ["university", "college", "school", "bachelor", "master", "phd", "degree", "mba", "bs", "ms", "ba"]
            has_education_content = (
                any(indicator in line.lower() for indicator in education_indicators) or
                re.search(r'\b\d{4}\b', line)  # Contains years
            )
            
            if has_education_keyword or has_education_content:
                # If it has education keyword, remove it
                if has_education_keyword:
                    for keyword in education_keywords:
                        if keyword in line.lower():
                            line = re.sub(r'\b' + re.escape(keyword) + r'\b\s*:?\s*', '', line, flags=re.IGNORECASE)
                            break
                
                # Extract date range from the line first
                start_date, end_date = ResumeParser._extract_date_range(line)
                if start_date and end_date:
                    line = re.sub(re.escape(start_date), '', line, flags=re.IGNORECASE)
                    line = re.sub(re.escape(end_date), '', line, flags=re.IGNORECASE)
                    line = re.sub(r'[-–—]', ' ', line)

                parts = [p.strip() for p in re.split(r'[,;]', line) if p.strip()]

                university = ""
                degree = ""
                description = ""

                for part in parts:
                    part_clean = part.strip()
                    low_part = part_clean.lower()

                    if "university" in low_part or "college" in low_part or "school" in low_part:
                        if not university:
                            university = part_clean
                        continue

                    if any(deg in part_clean.upper() for deg in ["BACHELOR", "MASTER", "PHD", "MBA", "BS", "MS", "BA", "DEGREE"]):
                        if not degree:
                            degree = part_clean
                        continue

                    if not (start_date and end_date) and re.search(r'\d{4}', part_clean):
                        s, e = ResumeParser._extract_date_range(part_clean)
                        if s and e:
                            start_date, end_date = s, e
                            continue

                    if description:
                        description += " " + part_clean
                    else:
                        description = part_clean

                if not university and not degree and parts:
                    if len(parts) >= 1 and any(w in parts[0].lower() for w in ['university', 'college', 'school']):
                        university = parts[0]
                        if len(parts) > 1:
                            degree = degree or parts[1]
                        if len(parts) > 2:
                            description = parts[2:].join(' ')

                if university or degree or description:
                    education_list.append({
                        "university": university,
                        "degree": degree,
                        "period_start": start_date,
                        "period_end": end_date,
                        "description": description,
                    })
        
        # Fallback: if no structured parsing worked, try the old method
        if not education_list:
            current_edu = None
            
            for line in lines:
                # Look for degree keywords
                if any(deg in line.upper() for deg in ["BACHELOR", "MASTER", "PHD", "MBA", "BS", "MS", "BA", "DEGREE"]):
                    # New education entry
                    if current_edu:
                        education_list.append(current_edu)
                    
                    current_edu = {
                        "degree": line.strip(),
                        "university": "",
                        "period_start": "",
                        "period_end": "",
                        "description": ""
                    }
                elif current_edu and not current_edu["university"]:
                    # Next line likely university
                    current_edu["university"] = line.strip()
                elif current_edu:
                    # Add to description
                    if current_edu["description"]:
                        current_edu["description"] += " " + line
                    else:
                        current_edu["description"] = line
            
            if current_edu:
                education_list.append(current_edu)
        
        return education_list
