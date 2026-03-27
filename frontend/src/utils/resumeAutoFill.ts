/**
 * Auto-fill logic for profile form from resume extraction
 */

import { ResumeExtraction } from '../types/resume';
import { COUNTRY_CODES } from '../constants/countryCodes';
import type { ProfileFormData, TechnicalSkillBlock, WorkExperienceBlock, EducationBlock } from '../types/profile';

/**
 * Normalize explicit country / location string to a valid country code
 */
function normalizeCountryCode(code: string | undefined): string | null {
  if (!code) return null;

  let cleaned = code.trim();
  if (!cleaned) return null;

  if (cleaned.startsWith('00')) {
    cleaned = '+' + cleaned.slice(2);
  }
  if (!cleaned.startsWith('+')) {
    cleaned = '+' + cleaned;
  }

  // Allow only digits and +
  cleaned = cleaned.replace(/[^+\d]/g, '');

  // Exact match to known codes
  const exact = COUNTRY_CODES.find((c) => c.code === cleaned);
  if (exact) return exact.code;

  // If cleaned is variable length but starts with +
  if (/^\+\d{1,4}$/.test(cleaned)) {
    return cleaned;
  }
  return null;
}

/**
 * Map country name/location to country code
 */
function locationToCountryCode(location: string): string {
  const normalized = location.toLowerCase().trim();
  
  const countryMap: Record<string, string> = {
    'usa': '+1',
    'united states': '+1',
    'uk': '+44',
    'united kingdom': '+44',
    'poland': '+48',
    'germany': '+49',
    'france': '+33',
    'netherlands': '+31',
    'spain': '+34',
    'italy': '+39',
    'canada': '+1',
    'australia': '+61',
    'india': '+91',
    'japan': '+81',
    'singapore': '+65',
    'dubai': '+971',
    'uae': '+971',
  };
  
  for (const [key, code] of Object.entries(countryMap)) {
    if (normalized.includes(key)) {
      return code;
    }
  }
  
  return ''; // no default; keep existing selected value if nothing found
}

/**
 * Auto-fill profile form with extracted resume data
 */
export function autoFillProfileForm(
  extraction: ResumeExtraction,
  currentForm: ProfileFormData
): Partial<ProfileFormData> {
  if (!extraction.success || !extraction.data) {
    return {};
  }

  const data = extraction.data;
  const updates: Partial<ProfileFormData> = {};

  // helper: preserve existing value when already available
  const preferExisting = (currentValue: string | undefined, newValue: string | undefined) => {
    if (currentValue && currentValue.trim()) return currentValue;
    if (newValue && newValue.trim()) return newValue;
    return undefined;
  };

  // Auto-fill Name
  if (data.name) {
    const first = preferExisting(currentForm.name_first, data.name.first);
    if (first !== undefined) updates.name_first = first;

    const middle = preferExisting(currentForm.name_middle, data.name.middle);
    if (middle !== undefined) updates.name_middle = middle;

    const last = preferExisting(currentForm.name_last, data.name.last);
    if (last !== undefined) updates.name_last = last;
  }

  // Auto-fill Title & Contact
  const email = preferExisting(currentForm.email, data.email);
  if (email !== undefined) updates.email = email;
  
  // Use extracted country code (strict). If no explicit country code in the resume number,
  // do not force +1 from default value.
  const normalizedCodeFromPhone = normalizeCountryCode(data.phone_country_code || '');
  const normalizedCodeFromLocation = data.location ? locationToCountryCode(data.location) : '';
  const currentPhoneCountryCode = currentForm.phone_country_code?.trim();

  if (normalizedCodeFromPhone) {
    updates.phone_country_code = normalizedCodeFromPhone;
  } else if (normalizedCodeFromLocation && !currentPhoneCountryCode) {
    updates.phone_country_code = normalizedCodeFromLocation;
  } else if (!normalizedCodeFromPhone && currentPhoneCountryCode === '+1') {
    // Phone extracted did not include country and default +1 is current hint; clear out so user is not forced to US
    updates.phone_country_code = '';
  }

  const phoneNumber = preferExisting(currentForm.phone_number, data.phone);
  if (phoneNumber !== undefined) updates.phone_number = phoneNumber;

  // Auto-fill LinkedIn and GitHub URLs
  const linkedin = preferExisting(currentForm.linkedin_url, data.linkedin_url);
  if (linkedin !== undefined) updates.linkedin_url = linkedin;

  const github = preferExisting(currentForm.github_url, data.github_url);
  if (github !== undefined) updates.github_url = github;

  // Auto-fill Profile Summary (preserve existing profile text when present)
  const extractedProfileSummary = (data as any).profile_summary as string | undefined;
  const profileSummaryText = extractedProfileSummary && extractedProfileSummary.trim()
    ? extractedProfileSummary
    : (data.profile && data.profile.trim()) ? data.profile : '';

  if (profileSummaryText) {
    updates.profile_summary = currentForm.profile_summary && currentForm.profile_summary.trim()
      ? currentForm.profile_summary
      : profileSummaryText;
  }

  // Auto-fill Profile Image (from uploaded PDF/image)
  if (data.profile_image) {
    updates.profile_image = data.profile_image;
  }

  // Auto-fill Technical Skills (merge extracted skills into existing form skill blocks)
  if (data.skills && Object.keys(data.skills).length > 0) {
    const skillMap: Record<string, Set<string>> = {};

    // start with current form data to preserve user values
    for (const block of currentForm.technical_skills) {
      const category = block.category?.trim();
      const skills = block.skills?.trim();
      if (!category) continue;
      if (!skillMap[category]) skillMap[category] = new Set();
      if (skills) {
        skills.split(',').map((s) => s.trim()).filter(Boolean).forEach((s) => skillMap[category].add(s));
      }
    }

    // merge extracted skill categories
    for (const [category, skills] of Object.entries(data.skills)) {
      const categoryClean = category.trim();
      if (!categoryClean) continue;
      if (!skillMap[categoryClean]) skillMap[categoryClean] = new Set();
      const skillList = Array.isArray(skills) ? skills : String(skills).split(',');
      skillList.map((s) => String(s).trim()).filter(Boolean).forEach((s) => skillMap[categoryClean].add(s));
    }

    const technicalSkills: TechnicalSkillBlock[] = Object.entries(skillMap).map(([category, skillsSet]) => ({
      category,
      skills: Array.from(skillsSet).join(', '),
    }));

    // Ensure at least one blank block exists for UI convenience
    updates.technical_skills = technicalSkills.length > 0 ? technicalSkills : currentForm.technical_skills;
  }

  // Auto-fill Work Experience
  if (data.experience && data.experience.length > 0) {
    updates.work_experience = data.experience.map((exp) => ({
      company_name: exp.company || '',
      job_title: exp.title || '',
      period_start: '',
      period_end: '',
      location: '',
      job_type: '',
      description: exp.description || '',
    })) as WorkExperienceBlock[];
  }

  // Auto-fill Education (merge and preserve existing entries)
  if (data.education && data.education.length > 0) {
    const existingEducation = currentForm.education.filter((edu) =>
      (edu.university_name?.trim() || edu.degree?.trim() || edu.period_start?.trim() || edu.period_end?.trim())
    );

    const DATE_RANGE_RE = /([A-Za-z]{3,9}\s*\d{4}|\d{4})\s*[-–—]\s*([A-Za-z]{3,9}\s*\d{4}|\d{4}|present|now)/i;
    const extractedEducation = data.education.map((edu) => {
      let parsedStart = edu.period_start?.trim() || '';
      let parsedEnd = edu.period_end?.trim() || '';

      if (!parsedStart && !parsedEnd) {
        const combinedText = `${edu.university || ''} ${edu.degree || ''} ${edu.description || ''}`;
        const match = combinedText.match(DATE_RANGE_RE);
        if (match) {
          parsedStart = match[1].trim();
          parsedEnd = match[2].trim();
        }
      }

      return {
        university_name: edu.university || '',
        degree: edu.degree || '',
        mark: '',
        period_start: parsedStart,
        period_end: parsedEnd,
        location: '',
        description: edu.description || '',
      } as EducationBlock;
    });

    const mergedEducation = [...existingEducation];

    for (const ext of extractedEducation) {
      const duplicate = mergedEducation.some((e) =>
        e.university_name.trim().toLowerCase() === ext.university_name.trim().toLowerCase() &&
        e.degree.trim().toLowerCase() === ext.degree.trim().toLowerCase()
      );
      if (!duplicate) {
        mergedEducation.push(ext);
      }
    }

    updates.education = mergedEducation.length > 0 ? mergedEducation : currentForm.education;
  }

  return updates;
}

/**
 * Merge auto-filled data with current form state
 */
export function mergeAutoFilledData(
  currentForm: ProfileFormData,
  autoFilledData: Partial<ProfileFormData>
): ProfileFormData {
  return {
    ...currentForm,
    ...autoFilledData,
  };
}
