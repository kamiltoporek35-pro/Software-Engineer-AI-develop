/**
 * Types for resume PDF extraction
 */

export interface ResumeName {
  first: string;
  middle: string;
  last: string;
  full: string;
}

export interface ResumeSkills {
  [category: string]: string[];  // e.g., {"Backend & API Development": ["Python", "Docker"]}
}

export interface ResumeExperience {
  company: string;
  title: string;
  description?: string;
}

export interface ResumeEducation {
  degree: string;
  university: string;
  period_start?: string;
  period_end?: string;
  description?: string;
}

export interface ResumeExtraction {
  success: boolean;
  error?: string;
  data?: {
    name: ResumeName;
    email: string;
    phone: string;
    phone_country_code: string;
    linkedin_url: string;
    github_url: string;
    location: string;
    profile: string;
    profile_summary?: string;
    skills: ResumeSkills;
    experience: ResumeExperience[];
    education: ResumeEducation[];
    profile_image?: string;
  };
}
