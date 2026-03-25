# Job Application Extractor - Complete Architecture & Workflow Analysis

## Executive Summary

The **Job Application Extractor** is a full-stack web application that:
1. **Extracts job postings** from URLs using multiple intelligent extraction methods
2. **Matches jobs to user profiles** using AI/OpenAI analysis
3. **Deduplicates jobs** across different sources
4. **Manages user authentication** and professional profiles
5. **Uses async background processing** with a Redis-based job queue

### Technology Stack
- **Backend**: FastAPI (Python async), SQLAlchemy ORM, PostgreSQL
- **Frontend**: React 19, TypeScript, Vite, Tailwind CSS, Axios
- **Job Queue**: ARQ (Redis-based async job processing)
- **AI**: OpenAI GPT-4 for job matching and parsing
- **Browser**: Playwright for JavaScript-heavy job sites
- **Database Migrations**: Alembic (SQLAlchemy migrations)

---

## 1. Main Entry Points

### A. **start_server.py** - FastAPI Backend Server
```
Purpose: Starts the main API server on port 8000
- Handles Windows Python 3.13 subprocess event loop setup
- Uses uvicorn with reload disabled on Windows (Playwright compatibility)
- Endpoint: http://localhost:8000
- Docs: http://localhost:8000/docs (Swagger UI in debug mode)
```

**Startup Flow:**
1. Fixes Windows event loop policy
2. Runs `uvicorn` with FastAPI app from `app.main:app`
3. Initializes lifespan context (database, HTTP client, browser pool, Redis)

### B. **run_worker.py** - Background Job Worker
```
Purpose: Processes async jobs from Redis queue
- Runs ARQ worker with two job functions: extract_job, analyze_job_match
- Pool-based initialization of shared resources (database, HTTP client, browser)
- Processes jobs with 300s timeout, max 3 retries
- Queue name: "job_extraction"
```

**Startup Flow:**
1. Fixes Windows event loop policy
2. Initializes shared resources (database, HTTP client, AI parser, browser pool)
3. Waits for jobs on Redis queue
4. Calls job functions and logs results

### C. **app/main.py** - FastAPI Application Factory
```
Purpose: Creates and configures FastAPI app with lifespan management
- Sets Windows event loop policy before any asyncio use
- Defines lifespan context (startup/shutdown handlers)
- Initializes database, HTTP client, AI parser, browser pool
- Sets up CORS middleware for local frontend (port 5173, 3000)
- Registers API routes
```

### D. **frontend** - React Development Server
```
Purpose: Serves React UI on port 5173
- Vite dev server with hot module replacement
- TypeScript with React 19
- Connects to backend API at http://localhost:8000 (via CORS)
```

---

## 2. Project Architecture

### Directory Structure & Organization

```
app/
├── api/
│   ├── routes.py          # All API endpoints (auth, extraction, jobs, matching)
│   ├── middleware.py      # CORS, error handling, metrics middleware
│   └── __init__.py

├── core/
│   ├── config.py          # Settings/configuration (database, OpenAI, browser, etc.)
│   ├── logging.py         # Structured logging setup
│   ├── exceptions.py      # Custom exceptions
│   ├── openai_client.py   # OpenAI client initialization
│   └── retry_config.py    # Retry policies for HTTP requests

├── models/
│   ├── database.py        # SQLAlchemy ORM models (User, JobExtraction, ValidJob, etc.)
│   ├── schemas.py         # Pydantic request/response models
│   ├── auth_schemas.py    # Auth-specific schemas (SignupRequest, LoginRequest, etc.)
│   └── profile_schemas.py # Profile-specific schemas

├── services/
│   ├── extraction_service.py       # Main extraction pipeline orchestrator
│   ├── job_match_service.py        # AI-powered job-profile matching
│   ├── job_match_orchestrator.py   # Job match execution with database persistence
│   ├── auth_service.py             # Password hashing, JWT token management
│   ├── deduplication.py            # URL-based deduplication logic
│   ├── duplication_checker.py      # Content-based duplication detection (multi-tier)
│   ├── url_manager.py              # URL normalization and canonical key extraction
│   ├── http_client.py              # HTTPx client with retry logic
│   ├── ai_parser.py                # OpenAI text parsing and extraction
│   └── validator.py                # Job data validation

├── extractors/
│   ├── base.py                     # BaseExtractor abstract class
│   ├── api_detector.py             # JSON-LD (schema.org) extraction
│   ├── ashby_api_extractor.py      # Ashby public API extraction
│   ├── html_extractor.py           # Readability + lxml HTML parsing
│   └── browser_extractor.py        # Playwright browser-based rendering

├── storage/
│   ├── database.py                 # SQLAlchemy engine, session factory
│   ├── repository.py               # Repository pattern for JobExtraction, ValidJob, etc.
│   └── user_repository.py          # User and profile repository

├── tasks/
│   ├── worker.py                   # ARQ worker configuration and job functions
│   └── __init__.py

├── prompts/
│   ├── job_match_prompt.py         # OpenAI system and user prompts for job matching

├── utils/
│   ├── text_sanitizer.py           # PostgreSQL-safe text cleaning
│   ├── text_normalizer.py          # Text normalization utilities
│   └── text_truncator.py           # Smart text truncation

├── monitoring/
│   ├── metrics.py                  # Prometheus metrics collection

└── main.py                         # FastAPI app initialization with lifespan

alembic/
├── env.py                          # Alembic configuration
├── script.py.mako                  # Migration template
└── versions/                       # Migration history (12 migrations)
    ├── 002_add_users_table.py
    ├── 003_add_valid_jobs_scraped_columns.py
    ├── 004_widen_job_extraction_varchar_columns.py
    ├── 005_add_user_name_column.py
    ├── 006_add_user_profiles_table.py
    ├── 007_extend_user_profiles_detailed.py
    ├── 008_single_profile_merge_into_users.py
    ├── 009_add_profile_openai_cache.py
    ├── 010_add_job_match_results.py
    ├── 011_add_job_match_in_progress.py
    ├── 012_add_valid_job_click_count.py
    └── ea7cdad5f94b_add_valid_jobs_and_invalid_jobs_tables.py

tests/
└── Various test files for services, extractors, and integration tests

frontend/
├── src/
│   ├── components/         # React components
│   ├── api/               # API client functions (axios)
│   ├── types/             # TypeScript interfaces
│   ├── constants/         # Constants and configuration
│   ├── App.tsx            # Main app component
│   └── main.tsx           # React entry point
├── index.html
├── package.json
├── vite.config.ts
└── tailwind.config.js
```

### Core Modules & Responsibilities

#### **1. API Layer (routes.py)**
Handles all HTTP endpoints:
- **Authentication**: `/auth/signup`, `/auth/login`, `/auth/logout`, `/auth/me`
- **User Profile**: `/profile` (GET, PUT), `/auth/profile` (PATCH)
- **Job Extraction**: `/extract` (single), `/extract/batch` (multiple)
- **Job Status**: `/extract/{job_id}` (GET)
- **Job Submission**: `/jobs/submit` (POST)
- **Valid Jobs**: `/jobs/valid` (list with filters), `/jobs/valid/{id}` (details, click tracking, rescrape)
- **Invalid Jobs**: `/jobs/invalid` (list), `/jobs/invalid/{id}` (details)
- **Job Matching**: `/jobs/valid/{id}/match` (GET cached, POST to trigger async)
- **Health**: `/health` (system status)

#### **2. Database Models (database.py)**
Seven core tables:
- **`users`**: User accounts with integrated profile fields (name, email, phone, LinkedIn, skills, work experience, education, OpenAI cache)
- **`job_extractions`**: Raw extraction data, URL tracking, status, extraction method, confidence score
- **`valid_jobs`**: Deduplicated, approved jobs ready for matching
- **`invalid_jobs`**: Rejected/duplicate jobs with duplication tracking
- **`job_match_results`**: Cached AI job-profile match scores and analysis
- **`job_match_in_progress`**: Real-time tracking for UI status updates during async matching
- **`api_pattern_registry`**: Domain patterns for smart extractor routing

#### **3. Authentication (auth_service.py)**
- Password hashing: PBKDF2-SHA256 (with bcrypt fallback)
- JWT token creation/verification: HS256 algorithm, 24-hour expiry
- Password truncation to 72 bytes (bcrypt compatibility)
- Cookie-based session storage (HTTPOnly, secure in production)

#### **4. Services Layer**
- **ExtractionService**: Orchestrates 5-method extraction pipeline
- **JobMatchService**: Sends job+profile to OpenAI, returns structured match data
- **JobMatchOrchestrator**: Coordinates extraction→match workflow with persistence
- **DeduplicationService**: URL normalization and recent extraction lookup
- **DuplicationChecker**: Multi-tier content comparison (5 strategies)
- **HTTPService**: HTTPx client with exponential backoff retry
- **AIParser**: OpenAI text parsing for job data extraction

#### **5. Extractors (extractors/ folder)**
Implements intelligent multi-tier extraction:
1. **AshbyApiExtractor**: Call Ashby's public API (no HTML fetch needed)
2. **APIDetectorExtractor**: Parse JSON-LD schema.org JobPosting
3. **HTMLExtractor**: Readability + lxml parsing
4. **BrowserExtractor**: Playwright rendering (for JavaScript-heavy sites)
5. **Fallback**: All fail → error recorded

#### **6. Repository Pattern (storage/)**
Data access layer abstractions:
- JobExtractionRepository
- ValidJobRepository
- InvalidJobRepository
- JobMatchRepository
- JobMatchInProgressRepository
- UserRepository
- ProfileRepository

---

## 3. Key Workflows

### Workflow 1: Job Extraction (URL → Extracted Job Data)

**Entry Point**: POST `/api/v1/extract` or `/api/v1/extract/batch`

**Step-by-Step Flow:**

```
1. User submits URL (with optional force_refresh flag)
   ↓
2. DeduplicationService checks:
   - Normalized URL already exists?
   - Recent extraction within dedup window (24 hours)?
   - If found and not force_refresh → return cached
   - If force_refresh → reset status to PENDING
   ↓
3. If new or refreshing:
   - Create JobExtraction record (status: PENDING)
   - Return job_id to user immediately
   ↓
4. Queue job to Redis for async processing:
   - Job name: "extract_job"
   - Parameters: job_id, url, user_id
   ↓
5. Worker picks up job: extract_job(job_id, url, user_id)
   - Update status: PROCESSING
   
   EXTRACTION PIPELINE (5 methods, tried in order):
   ┌─────────────────────────────────────────┐
   │ 1. Try Ashby API (direct API call)     │
   │    - Check if domain is Ashby          │
   │    - Call Ashby public API             │
   │    Success? → Finalize & save          │
   └─────────────────────────────────────────┘
              ↓ (fail or not Ashby)
   ┌─────────────────────────────────────────┐
   │ 2. Fetch HTML from URL (HTTPx)         │
   │    - Retry with backoff                │
   │    - Follow redirects                  │
   └─────────────────────────────────────────┘
              ↓
   ┌─────────────────────────────────────────┐
   │ 3. Try JSON-LD Extraction              │
   │    - Parse <script type=...ld+json">   │
   │    - Extract JobPosting schema.org     │
   │    Success? → Finalize & save          │
   └─────────────────────────────────────────┘
              ↓ (fail)
   ┌─────────────────────────────────────────┐
   │ 4. Try HTML Extraction                 │
   │    - Readability parsing               │
   │    - lxml DOM extraction               │
   │    Success? → Send to OpenAI for parse │
   │    - Validate extracted data           │
   │    Valid? → Save                       │
   └─────────────────────────────────────────┘
              ↓ (fail)
   ┌─────────────────────────────────────────┐
   │ 5. Try Browser Extraction (Playwright) │
   │    - Render with browser               │
   │    - Wait for JS execution             │
   │    - Send to OpenAI                    │
   │    Valid? → Save                       │
   └─────────────────────────────────────────┘
              ↓ (all fail)
   
   Update status: FAILED with error message
   
   ↓ (any success)
   
6. Create ValidJob record (deduplicated)
   - Check if job content already exists (DuplicationChecker)
   - If duplicate: create InvalidJob with reason
   - If new: create ValidJob with extracted data
   ↓
7. If user_id provided:
   - Queue async job match: analyze_job_match(valid_job_id, user_id)
   ↓
8. Update extraction status: COMPLETED
   - Set completed_at timestamp
   - Store extraction method, confidence score
```

**Data Stored:**
- JobExtraction: Full extraction details, method, confidence, status
- ValidJob or InvalidJob: Deduplicated job record
- JobMatchInProgress: Track if match is in progress (for UI)

---

### Workflow 2: User Authentication & Profile

**Signup Flow:**
```
POST /api/v1/auth/signup
{
  "email": "user@example.com",
  "password": "secure_password_8chars_min"
}
  ↓
1. Validate email format
2. Normalize: lowercase, strip whitespace
3. Check if email already registered
4. Hash password (PBKDF2-SHA256)
5. Create User record
6. Create JWT token: {sub: email, user_id: uuid}
7. Set HTTPOnly cookie
8. Return success
```

**Login Flow:**
```
POST /api/v1/auth/login
{
  "email": "user@example.com",
  "password": "password"
}
  ↓
1. Normalize email
2. Fetch user by email
3. Verify password hash
   - If mismatch: return 401
4. Create JWT token
5. Set HTTPOnly cookie
6. Return success
```

**Profile Management:**
```
GET /api/v1/profile
  ↓ Get current user's profile (all fields)

PUT /api/v1/profile
{
  "name_first": "John",
  "name_last": "Doe",
  "profile_title": "Senior Engineer",
  "technical_skills": ["Python", "JavaScript"],
  "work_experience": [...],
  "education": [...],
  ...
}
  ↓
1. Update User record (merged profile fields)
2. Generate OpenAI-ready text from profile
3. Cache text in profile_openai_cache field
4. Return updated profile
```

---

### Workflow 3: Job Matching (AI Job-Profile Match)

**Trigger**: Can be:
- Automatic after extraction (if user_id provided)
- Manual: POST `/api/v1/jobs/valid/{job_id}/match`

**Flow:**

```
1. User requests match for valid_job_id (and current user implicit from auth)
   ↓
2. Check if match already cached:
   - Query JobMatchResult table
   - If found: return cached result immediately
   ↓
3. If not cached or requested fresh:
   - Create JobMatchInProgress record (for UI status)
   - Queue async job: analyze_job_match(valid_job_id, user_id)
   - Return 202 Accepted with in-progress marker
   ↓
4. Worker executes: analyze_job_match(valid_job_id, user_id)
   - Fetch valid_job + extraction data
   - Fetch user profile
   - Build job text: title + company + description + requirements + responsibilities
   - Build profile text: from profile_openai_cache
   - Truncate to safe sizes (job: 15000 chars, profile: 8000 chars)
   
   ↓ Send to OpenAI:
   
   System Prompt: "You are an expert recruiter. Analyze job-profile fit..."
   User Prompt: "Job: {job_text}\n\nCandidate Profile: {profile_text}"
   Response Format: JSON with:
     - overall_score: 0-100
     - dimension_scores: {
         role_fit: 0-100,
         skills_match: 0-100,
         experience_level: 0-100,
         education_certifications: 0-100,
         location_work_style: 0-100
       }
     - summary: text
     - strengths: list
     - gaps: list
     - recommendation: "excellent_match" | "good_match" | "moderate_match" | "poor_match"
   
   ↓
5. Store result in JobMatchResult table
6. Remove from JobMatchInProgress (UI clears spinner)
7. Return result
```

**Caching:**
- Results cached in JobMatchResult with unique(valid_job_id, user_id) constraint
- New match overwrites old if profile updated
- Query includes extraction.description validation

---

### Workflow 4: Deduplication (Job Duplicate Detection)

**Multi-Tier Strategy:**

```
INPUT: New job (source_url, title, company, description)

TIER 1: Exact Normalized URL Match
├─ Normalize both URLs (scheme, fragment removal, parameterization)
├─ If exact match in database → DUPLICATE
└─ Otherwise continue

TIER 2: Canonical Job Key (for known job boards)
├─ Extract (board_domain, job_id) from URL
│  - Ashby: extract unique job ID from URL
│  - Greenhouse: extract job ID
│  - Other boards: similar logic
├─ Query: does same board_domain + job_id exist?
├─ If yes → DUPLICATE (same job, different URL)
└─ Otherwise continue

TIER 3: Same-Domain URL Similarity
├─ Both URLs from same company domain?
├─ Compare URL paths for similarity (cosineSimilarity > 0.88)
├─ If similar → likely same job → DUPLICATE
└─ Otherwise continue

TIER 4: Same-Company Content Matching
├─ Same company name (after normalization)?
├─ Calculate title similarity (token-set Jaccard)
├─ Calculate description similarity (SequenceMatcher)
├─ If both > 0.82 threshold → DUPLICATE (repost by same company)
└─ Otherwise continue

TIER 5: Cross-Company Content Matching
├─ Very high description similarity (> 0.92)?
├─ Indicates staffing agency reposting
├─ If yes → DUPLICATE
└─ Otherwise → NEW JOB

OUTPUT: valid_job_id OR invalid_job_id (if duplicate)
```

**Storage:**
- ValidJob: deduplicated, ready for matching
- InvalidJob: duplicate record with:
  - duplicate_of_job_id: which valid job it duplicates
  - duplication_reason: reason string
  - similarity_score: content similarity %
  - similarity_hash: content hash

---

### Workflow 5: Deduplication Service (URL-Level)

**On Extraction Start:**

```
DeduplicationService.check_and_create(source_url, force_refresh=False)
  ↓
1. Normalize URL using URLManager
2. Extract domain

3. If NOT force_refresh:
   - Look for recent extraction (within dedup_window_hours, default 24h)
   - If found: return it (DUPLICATE at URL level)
   
4. If force_refresh AND extraction exists:
   - If extraction status is PENDING/PROCESSING: lock existing
   - Otherwise: reset status to PENDING, clear results
   
5. Otherwise:
   - Create new JobExtraction record (if not exists)
   - Return new record

OUTPUT: (JobExtraction, is_duplicate: bool)
```

**Result:**
- Prevents redundant extraction of same URL within 24 hours
- Allows forced refresh if needed
- Faster response for cached URLs

---

## 4. Data Flow

### End-to-End Data Journey

```
┌─────────────────────────────────────────────────────────────────┐
│ USER SUBMITS URL via Frontend                                   │
│ POST /api/v1/extract?url=https://example.com/jobs/123           │
└─────────────────────────────────────────────────────────────────┘
                            ↓
    ┌───────────────────────────────────────┐
    │ API Route Handler: enqueue_extraction │
    │ - Get current user from token         │
    │ - Normalize URL                       │
    │ - Check for duplicates                │
    │ - Create JobExtraction record         │
    │ - Enqueue to Redis                    │
    └───────────────────────────────────────┘
                            ↓
        ┌─────────────────────────────────────┐
        │ Redis Queue: job_extraction         │
        │ Job: extract_job                    │
        │ Parameters: job_id, url, user_id    │
        └─────────────────────────────────────┘
                            ↓
            ┌─────────────────────────────────────┐
            │ Worker: run_worker.py               │
            │ - extract_job() function            │
            │ - ExtractionService.process_job()  │
            └─────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────────┐
        │ EXTRACTION PIPELINE (5 methods)           │
        │ → Fetch HTML if needed (HTTPx)           │
        │ → Try Ashby API, JSON-LD, HTML, Browser  │
        │ → Parse structured data                  │
        │ → Validate with OpenAI if needed         │
        └───────────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────┐
        │ UPDATE DATABASE                       │
        │ JobExtraction row:                    │
        │ - status: COMPLETED                  │
        │ - extraction_method: method_used     │
        │ - title, company, description, etc.  │
        │ - confidence_score                   │
        │ - completed_at: timestamp            │
        └───────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────┐
        │ DEDUPLICATION CHECK                   │
        │ - Generate content hash              │
        │ - Compare with ValidJob/InvalidJob   │
        │ - Multi-tier similarity check        │
        └───────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────┐
        │ SAVE JOB                              │
        │ IF duplicate:                         │
        │   → Create InvalidJob record          │
        │   → Mark as duplicate_of: valid_id   │
        │ IF new:                               │
        │   → Create ValidJob record            │
        │   → Ready for matching                │
        └───────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────┐
        │ QUEUE JOB MATCHING (if user_id)       │
        │ - Create JobMatchInProgress record    │
        │ - Enqueue: analyze_job_match()        │
        │ - Signal to UI (match in progress)    │
        └───────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────┐
        │ Worker: analyze_job_match()           │
        │ - Fetch valid_job details            │
        │ - Fetch user profile + cache         │
        │ - Send to OpenAI               │
        │ - Parse JSON response                │
        │ - Store JobMatchResult               │
        │ - Remove JobMatchInProgress          │
        └───────────────────────────────────────┘
                            ↓
        ┌───────────────────────────────────────┐
        │ Frontend Polling                      │
        │ GET /api/v1/extract/{job_id}         │
        │ - Status: COMPLETED                  │
        │ - GET /api/v1/jobs/valid/{job_id}    │
        │ - Fetch match result                 │
        │ - Display job + match score          │
        └───────────────────────────────────────┘
```

### Database Interactions

**Read Operations:**
- `GET /api/v1/extract/{job_id}` → Query JobExtraction by ID
- `GET /api/v1/jobs/valid` → List ValidJobs (with filters/pagination)
- `GET /api/v1/jobs/valid/{id}/match` → Query JobMatchResult by valid_job_id + user_id
- `GET /api/v1/profile` → Query User profile fields

**Write Operations:**
- `POST /extract` → Create JobExtraction (dedup check first)
- Worker processes → Update JobExtraction status
- Worker processes → Create ValidJob or InvalidJob
- `POST /jobs/valid/{id}/match` → Create JobMatchInProgress, later JobMatchResult
- `PUT /profile` → Update User profile fields, generate cache

**Key Tables and Relationships:**
```
User (1:1)
├─ Profile fields (name, skills, experience, education)
├─ profile_openai_cache (cached AI-ready text)
└─ One-to-many: JobMatchResult

JobExtraction (1:1 to URL)
├─ extracted_at
├─ status: PENDING → PROCESSING → COMPLETED/FAILED
└─ One-to-many: ValidJob/InvalidJob

JobExtraction (1:1)
└─→ ValidJob
     ├─ extraction_id (FK)
     └─ One-to-many: JobMatchResult

ValidJob (1:1)
└─→ InvalidJob (if duplicate)
     └─ duplicate_of_job_id (FK, self-referential)

JobMatchResult (composite key: valid_job_id + user_id)
├─ Foreign Key: valid_job_id → ValidJob
├─ Foreign Key: user_id → User
└─ Unique constraint prevents duplicates
```

---

## 5. External Integrations

### A. Ashby Public API
- **Purpose**: Extract jobs directly from Ashby-hosted career pages
- **Method**: HTTP GET to Ashby's public API endpoint
- **Data**: Returns JSON with job details (title, description, location, etc.)
- **Advantage**: No HTML parsing needed, structured data guaranteed
- **Detection**: DuplicationChecker recognizes Ashby URLs, routes to AshbyApiExtractor
- **Fallback**: If API fails, falls back to HTML extraction

### B. OpenAI API (GPT-4)
- **Purpose 1**: Parse job descriptions (if HTML extraction insufficient)
  - Send raw HTML to OpenAI
  - Get structured job data back (title, requirements, etc.)
  - Store confidence score
  
- **Purpose 2**: Analyze job-profile matching
  - Input: job description + user profile
  - Output: match scores, strengths, gaps, recommendation
  - Configuration: gpt-4.1 model, temperature=0.2 (low variability)

- **Rate Limiting**: Uses aggressive retry config with exponential backoff
- **Caching**: Results cached in database to avoid duplicate calls

### C. Playwright Browser Automation
- **Purpose**: Render JavaScript-heavy job sites
- **Method**: Launch headless Chrome/Chromium, navigate to URL, wait for content, extract
- **Pool**: Browser pool (configurable size, default 5) to manage resource usage
- **Timeout**: 30 seconds per page render
- **Fallback**: Used only if HTML extraction fails and API fails
- **Installation**: `playwright install` (requires download of browser binaries)

### D. HTTPx HTTP Client
- **Purpose**: Fetch raw HTML from job URLs
- **Features**:
  - Connection pooling
  - Follow redirects (up to 5)
  - Timeout: 30 seconds (configurable)
  - Retry with exponential backoff (up to 3 retries)
  - User-Agent spoofing
  - Cookie/session support
- **Status Codes**: Validates 200-299 as success

### E. Redis Queue (ARQ)
- **Purpose**: Async job processing
- **Jobs**:
  1. `extract_job(job_id, url, user_id)` - main extraction worker
  2. `analyze_job_match(valid_job_id, user_id)` - AI matching worker
- **Configuration**:
  - Queue name: "job_extraction"
  - Job timeout: 300 seconds
  - Max retries: 3
  - Redis URL: configurable (default: redis://localhost:6379/0)
- **Fallback**: If Redis unavailable, extraction happens synchronously (slower)

---

## 6. Services & Utilities

### Core Services

| Service | Module | Purpose |
|---------|--------|---------|
| **ExtractionService** | `services/extraction_service.py` | Orchestrates 5-method extraction pipeline, chooses best method, validates results |
| **JobMatchService** | `services/job_match_service.py` | Sends job+profile to OpenAI, parses JSON, validates scores |
| **JobMatchOrchestrator** | `services/job_match_orchestrator.py` | Coordinates extraction→match workflow, persists results |
| **AuthService** | `services/auth_service.py` | Password hashing (PBKDF2), JWT token creation/verification |
| **DeduplicationService** | `services/deduplication.py` | URL normalization, recent extraction lookup, prevents redundant work |
| **DuplicationChecker** | `services/duplication_checker.py` | Multi-tier content comparison (5 strategies), generates similarity hashes |
| **HTTPService** | `services/http_client.py` | HTTPx client pool, retry logic, rate limiting |
| **AIParser** | `services/ai_parser.py` | Sends text to OpenAI, extracts structured job data |
| **URLManager** | `services/url_manager.py` | Normalizes URLs, extracts canonical keys, handles domain extraction |
| **Validator** | `services/validator.py` | Validates extracted job data against schema |

### Utilities

| Utility | Module | Purpose |
|---------|--------|---------|
| **TextSanitizer** | `utils/text_sanitizer.py` | Removes characters that break PostgreSQL text columns |
| **TextNormalizer** | `utils/text_normalizer.py` | Removes extra whitespace, normalizes unicode, cleans text |
| **TextTruncator** | `utils/text_truncator.py` | Truncates text to max length while preserving word boundaries |

### Storage Layer (Repository Pattern)

| Repository | Purpose |
|------------|---------|
| **JobExtractionRepository** | CRUD for JobExtraction, status updates, dedup lookup |
| **ValidJobRepository** | CRUD for ValidJob, filtering, search |
| **InvalidJobRepository** | CRUD for InvalidJob, duplication tracking |
| **JobMatchRepository** | CRUD for JobMatchResult, upsert logic |
| **JobMatchInProgressRepository** | Track in-progress matches for UI status |
| **UserRepository** | CRUD for User, auth, profile persistence |

---

## 7. Background Tasks & Worker Pattern

### Job Queue Architecture

**Primary Queue: "job_extraction" (Redis)**

```
Queue Name: job_extraction
Functions Available:
  1. extract_job(job_id, url, user_id)
     - Processes job URL through extraction pipeline
     - Creates ValidJob or InvalidJob record
     - Returns status dict
     
  2. analyze_job_match(valid_job_id, user_id)
     - Runs job-profile matching
     - Stores result in JobMatchResult
     - Returns match dict
```

**Worker Configuration (WorkerSettings):**
- Job timeout: 300 seconds (5 min) per job
- Max retries: 3 (failed job retried 3 times before permanent failure)
- Handlers: on_startup (resource init), on_shutdown (resource cleanup)

**Resource Initialization (run_worker.py):**
```python
async def startup(ctx):
    - init_database()          # PostgreSQL connection
    - init_http_client()       # HTTPx pool
    - init_ai_parser()         # OpenAI client
    - init_browser_pool()      # Playwright browsers
```

**Resource Cleanup (on shutdown):**
```python
async def shutdown(ctx):
    - close_browser_pool()
    - close_http_client()
    - close_database()
```

### Async Job Flow

**Timeline:**
```
T0: User POST /api/v1/extract
    → JobExtraction created (PENDING status)
    → Job enqueued to Redis
    → Immediate response to user: { job_id, status: PENDING }

T1: Worker begins processing (after picking from queue)
    → Update status: PROCESSING
    → Run extraction pipeline
    
T2-T5: Extraction pipeline (0-5 attempts, varies by URL complexity)
    → Try Ashby API, JSON-LD, HTML, Browser
    → Parse with OpenAI if needed
    → Validate results

T6: Create ValidJob or InvalidJob
    → If user_id: enqueue job match
    → Update status: COMPLETED

T7-T9: If job match queued, worker runs analyze_job_match
    → Fetch job + profile
    → Send to OpenAI
    → Store JobMatchResult
    → Update UI tracking

T10+: User polls GET /api/v1/extract/{job_id}
    → Returns COMPLETED status + extracted data
    → User polls GET /api/v1/jobs/valid/{id}/match
    → Returns match result if ready
```

### Synchronous Fallback

If Redis unavailable:
- Extraction still runs but synchronously in same request
- Response time increases but functionality preserved
- Backend logs Redis connection failure
- Health check reports redis_connected: false

---

## 8. Frontend Integration

### Frontend Structure

```
frontend/src/
├── api/
│   └── client.ts              # Axios instance, API calls
├── components/
│   ├── JobExtractor.tsx       # Job submission UI
│   ├── JobList.tsx            # Valid jobs list
│   ├── JobMatch.tsx           # Job-profile match display
│   ├── Auth.tsx               # Login/signup forms
│   └── Profile.tsx            # User profile editor
├── types/
│   └── types.ts               # TypeScript interfaces
├── constants/
│   └── config.ts              # API endpoints, constants
├── App.tsx                    # Main app component
└── main.tsx                   # React entry point
```

### API Communication Pattern

**Base Configuration:**
```typescript
// client.ts
const apiClient = axios.create({
  baseURL: "http://localhost:8000/api/v1",
  withCredentials: true,  // Include cookies in requests
  timeout: 30000          // 30 second timeout
});

// Interceptors for token refresh, error handling
apiClient.interceptors.response.use(...)
```

**Example Endpoints:**

```typescript
// Authentication
POST /auth/signup          → { email, password }
POST /auth/login           → { email, password }
POST /auth/logout          → {}
GET /auth/me               → void (get current user)

// Extraction
POST /extract              → { url, force_refresh? }
POST /extract/batch        → { urls[], force_refresh? }
GET /extract/{job_id}      → void (poll for status)

// Job Management
POST /jobs/submit          → { url, title?, company?, ... }
GET /jobs/valid            → void (list user's jobs)
GET /jobs/valid/{id}       → void (detail)
POST /jobs/valid/{id}/click → void (track UI click)
POST /jobs/valid/{id}/match → void (trigger match analysis)
GET /jobs/valid/{id}/match → void (fetch cached match)

// Profile
GET /profile               → void (fetch)
PUT /profile               → { profile data }
```

**Request/Response Flow:**

```
User Action (e.g., submit URL)
    ↓
Frontend Component calls API client
    ↓
Axios includes credentials=true
    ↓ (HTTPOnly cookie auto-included)
Backend receives request with JWT token
    ↓
API validates token
    ↓ (if invalid: 401 Unauthorized)
Process request, return response
    ↓
Frontend receives response
    ↓
Update state, re-render components
```

### Frontend State Management

- React hooks (useState, useEffect) for local state
- Axios for HTTP calls
- Real-time polling for async job status:
  ```typescript
  // Poll every 1-2 seconds until completed
  const pollExtraction = async (jobId) => {
    const response = await apiClient.get(`/extract/${jobId}`);
    if (response.data.status === 'COMPLETED') {
      clearInterval(pollInterval);
      setJob(response.data);
    }
  };
  ```

### Frontend Styling

- **Tailwind CSS v4** for utility-first styling
- **Tailwind UI components** from @headlessui/react
- **Hero Icons** for SVG icons
- **Lucide React** for additional icons

---

## 9. Configuration & Environment

### Environment Variables (`.env`)

```bash
# Database (required, PostgreSQL only)
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/job_scraper

# Redis (for async queue)
REDIS_URL=redis://localhost:6379/0

# OpenAI (for parsing & matching)
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4.1
OPENAI_MAX_TOKENS=4096
OPENAI_TEMPERATURE=0.1

# Browser automation (playwright)
BROWSER_POOL_SIZE=5
BROWSER_TIMEOUT_MS=30000
BROWSER_HEADLESS=true

# HTTP settings
HTTP_TIMEOUT_SECONDS=30.0
HTTP_MAX_RETRIES=3
HTTP_RETRY_DELAY_SECONDS=1.0

# Deduplication window
DEDUP_WINDOW_HOURS=24

# Authentication
AUTH_SECRET_KEY=your-secret-key-change-me
AUTH_PASSWORD=qwe123

# Rate limiting
RATE_LIMIT_REQUESTS_PER_SECOND=2.0
RATE_LIMIT_BURST=5
```

### Database Migrations

**Alembic manages schema evolution:**

```bash
alembic upgrade head        # Apply all migrations
alembic downgrade -1        # Revert last migration
alembic revision --autogenerate  # Generate new migration
```

**Migration History:**
- Base: valid_jobs, invalid_jobs, api_pattern_registry tables
- 002: users table
- 003: job scraped/click tracking
- 004: widen varchar columns
- 005: user display name
- 006-008: user profiles table (created, extended, merged into users)
- 009: profile OpenAI cache
- 010-011: job match results, in-progress tracking
- 012: click_count on valid_jobs

---

## 10. Summary: How Parts Connect

### The Complete Loop

```
FRONTEND (React on 5173)
         ↓ (HTTPS/CORS)
API GATEWAY (FastAPI on 8000)
         ↓
   Authentication (JWT in cookies)
         ↓
   Route Handlers (routes.py)
         ↓
   Domain Logic (services/)
         ↓
   Data Access (repositories/)
         ↓
DATABASE (PostgreSQL)
    ↓
Redis Queue
    ↓
WORKER (background process)
    ↓
Worker Tasks:
   - extract_job (extraction pipeline, OpenAI, APIs)
   - analyze_job_match (OpenAI matching)
    ↓
Results stored → DATABASE
    ↓
FRONTEND polls for updates
    ↓ 
Displays results (jobs, match scores)
```

### Critical Integration Points

| From | To | Mechanism | Purpose |
|------|-----|-----------|---------|
| Frontend | API | REST + CORS + HTTPOnly cookies | User requests |
| API | Database | SQLAlchemy async ORM | Data persistence |
| API | Redis Queue | ARQ job enqueue | Async task dispatch |
| Worker | OpenAI | HTTP + exponential backoff | AI parsing & matching |
| Worker | Browser Pool | Playwright context | JS rendering |
| Worker | HTTPx Client | Connection pooling | HTML fetching |
| Frontend | API | Polling (1-2s interval) | Job status updates |
| Database | Alembic | Schema migrations | Version control |

### Performance Considerations

1. **Extraction**: 5-second to 30-second latency (varies by URL complexity)
2. **Job Matching**: 1-5 second latency (OpenAI API dependent)
3. **Database**: Indexed queries on status, domain, created_at, valid_job_id
4. **Browser Pool**: Shared across workers (prevents resource exhaustion)
5. **HTTP Client**: Connection pooling + keep-alive (default 50 connections)
6. **Frontend**: Polling interval = project performance requirement vs latency

### Reliability Features

- **Retries**: 3 retries for failed jobs, exponential backoff for HTTP
- **Deduplication**: 2-tier (URL + content) prevents redundant work
- **Worker Isolation**: Crashes don't affect API server
- **Status Tracking**: All workflows can be inspected in database
- **Error Messages**: Stored with extraction for debugging
- **Transaction Safety**: Async context managers ensure proper cleanup

---

## Summary Table: Key Statistics

| Aspect | Detail |
|--------|--------|
| **Tables** | 7 (users, job_extractions, valid_jobs, invalid_jobs, job_match_results, job_match_in_progress, api_pattern_registry) |
| **API Endpoints** | 20+ (auth, extraction, jobs, matching, profile, health) |
| **Extractors** | 5 methods (Ashby API, JSON-LD, HTML, Browser, OpenAI fallback) |
| **Worker Jobs** | 2 queued tasks (extract_job, analyze_job_match) |
| **Dedup Strategies** | 5 tiers (URL, canonical key, domain similarity, same-company, cross-company) |
| **External APIs** | 3 (Ashby, OpenAI, Playwright/Browser APIs) |
| **Async Layers** | 3 (FastAPI, ARQ worker, browser rendering) |
| **Auth Scheme** | JWT in HTTPOnly cookies, 24h expiry |
| **Password Algorithm** | PBKDF2-SHA256 (bcrypt fallback) |
| **Frontend Framework** | React 19 + TypeScript + Vite |
| **Database** | PostgreSQL with async driver (asyncpg) |
| **Job Queue** | Redis (ARQ) |

---

This comprehensive analysis covers the entire Job Application Extractor ecosystem from user request to AI-powered job matching across 3 running processes (API server, worker, frontend dev server) coordinated through Redis and PostgreSQL.
