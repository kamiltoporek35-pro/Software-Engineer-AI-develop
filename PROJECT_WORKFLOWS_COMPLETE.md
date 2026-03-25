## 📋 JOB APPLICATION EXTRACTOR - END-TO-END WORKFLOW OVERVIEW

---

## 🎯 **PROJECT MISSION**

Extract job postings from any URL → Match with user profile → Store and deduplicate → Present in UI

---

## 🏗️ **ARCHITECTURE LAYERS**

```
┌─────────────────────────────────────────────────────────────────┐
│                    FRONTEND (React 19)                          │
│  - Port 5173, Vite dev server                                  │
│  - TypeScript, Tailwind CSS, Axios HTTP client               │
└─────────────────────────────────────────────────────────────────┘
                              ⬆️⬇️ HTTP/REST
┌─────────────────────────────────────────────────────────────────┐
│                   API LAYER (FastAPI)                           │
│  - Port 8000, Uvicorn server                                   │
│  - Auth, Extraction, Matching, Job Management routes           │
│  - Middleware: CORS, error handling, metrics                   │
└─────────────────────────────────────────────────────────────────┘
                              ⬆️⬇️ API Calls
┌──────────────────────────────────────┬──────────────────────────┐
│    SERVICE LAYER (Business Logic)    │   WORKER (Async Jobs)    │
├──────────────────────────────────────┼──────────────────────────┤
│ - ExtractionService                  │ - extract_job()          │
│ - JobMatchService                    │ - analyze_job_match()    │
│ - AuthService                        │                          │
│ - DeduplicationService               │ Redis Queue: "job_...    │
│ - DuplicationChecker                 │ Timeout: 300s, 3 retries │
│ - AIParser (OpenAI)                  │                          │
│ - HTTPService (HTTPx)                │ Lifespan:                │
│ - URLManager                         │ - init database          │
│ - Validator                          │ - init HTTP client       │
│ - Extractors (5 methods)             │ - init AI parser         │
└──────────────────────────────────────┴──────────────────────────┘
                              ⬆️⬇️ SQL Queries
┌─────────────────────────────────────────────────────────────────┐
│                   DATA LAYER (PostgreSQL)                       │
│  Tables: User, JobExtraction, ValidJob, InvalidJob,             │
│          JobMatchResult, JobMatchInProgress, ApiPatternRegistry│
└─────────────────────────────────────────────────────────────────┘
          ⬆️⬇️ (Redis via ARQ)    ⬆️⬇️ (OpenAI API)
    ┌─────────────────┐      ┌──────────────────┐
    │  Redis Queue    │      │  External APIs   │
    │ (async jobs)    │      │  - OpenAI GPT-4  │
    └─────────────────┘      │  - Ashby API     │
                             │  - Playwright    │
                             │  - HTTPx         │
                             └──────────────────┘
```

---

## 📊 **MAIN WORKFLOWS (5 Core Flows)**

### **WORKFLOW 1: JOB EXTRACTION** ✨ (Most Complex)

```
USER SUBMITS URL
    ↓
┌─────────────────────────────────────────────────────┐
│ STEP 1: DEDUPE CHECK                                │
│ - Normalize URL                                      │
│ - Check if extracted in last 24 hours                │
│ - If found and not forced refresh: RETURN CACHED    │
└─────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────┐
│ STEP 2: CREATE RECORD & ENQUEUE                     │
│ - Create JobExtraction (status: PENDING)            │
│ - Return job_id immediately to user                 │
│ - Queue async job to Redis                          │
└─────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────┐
│ STEP 3: WORKER PROCESSES (5-TIER EXTRACTION)        │
│                                                      │
│ TIER 1: Ashby API Detection                         │
│ └─ If domain = ashby → Call API                     │
│                                                      │
│ TIER 2: JSON-LD Extraction                          │
│ └─ Parse <script type="application/ld+json">        │
│ └─ Extract JobPosting schema.org                    │
│                                                      │
│ TIER 3: HTML Extraction                             │
│ └─ Fetch HTML (HTTPx with retries)                  │
│ └─ Readability content parsing                      │
│ └─ lxml DOM selector-based extraction               │
│                                                      │
│ TIER 4: OpenAI Parsing                              │
│ └─ Send extracted HTML to OpenAI                    │
│ └─ Parse structured job data                        │
│ └─ Validate confidence > 70%                        │
│                                                      │
│ TIER 5: Browser Extraction (JS-heavy sites)         │
│ └─ Playwright: render page, wait for JS             │
│ └─ Extract content, send to OpenAI                  │
│                                                      │
│ Stop at first success, retry all on failure         │
└─────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────┐
│ STEP 4: DEDUPLICATION (5-Tier Strategy)            │
│ - Exact URL match?                                  │
│ - Canonical board + job ID match?                   │
│ - Same domain URL similarity (> 88%)?               │
│ - Same company + title + description similarity?    │
│ - Cross-company high description similarity (>92%)? │
└─────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────┐
│ STEP 5: SAVE JOB                                    │
│ If DUPLICATE:                                       │
│   → Create InvalidJob record                        │
│   → Link to original ValidJob                       │
│ If NEW:                                             │
│   → Create ValidJob record                          │
│   → Ready for matching                              │
└─────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────┐
│ STEP 6: QUEUE JOB MATCHING (if user_id)            │
│ - Create JobMatchInProgress (UI sees spinner)       │
│ - Enqueue analyze_job_match() async job             │
└─────────────────────────────────────────────────────┘
    ↓
RETURN: { job_id, status: COMPLETED, extracted_data }
```

**Key Points:**
- Extraction method tried in order, stops at first success
- Confidence scoring for quality assurance
- Two-level deduplication (URL-level + content-level)
- Automatically triggers matching if user provided

---

### **WORKFLOW 2: USER AUTHENTICATION & PROFILE**

```
SIGNUP:
  Email + Password
      ↓
  Validate email format
      ↓
  Hash password (PBKDF2-SHA256)
      ↓
  Create User record
      ↓
  Generate JWT token (24 hour expiry)
      ↓
  Set HTTPOnly secure cookie
      ↓
  Return success

LOGIN:
  Email + Password
      ↓
  Find User by email
      ↓
  Verify password hash
      ↓
  Generate JWT token
      ↓
  Set HTTPOnly cookie
      ↓
  Return success

PROFILE MANAGEMENT:
  GET /profile → Return all fields (name, skills, experience, education, etc.)
  
  PUT /profile → Update fields
      ↓
  Normalize all text fields
      ↓
  Update User record (profile is merged into users table)
      ↓
  Generate AI-ready profile text:
      "John Doe, Senior Engineer
       Technical Skills: Python, JavaScript
       Work: Senior @ Company1 (5 years)
       Education: BS CS Stanford
       ..."
      ↓
  Cache this text in profile_openai_cache
      ↓
  Return updated profile

AUTHENTICATION FLOW (per request):
  Request includes HTTPOnly cookie with JWT
      ↓
  Middleware validates JWT signature
      ↓
  Extract user_id from token claims
      ↓
  Query User database
      ↓
  Inject User object into request context
      ↓
  Route handler uses authenticated User
```

**Key Points:**
- Password security: minimum 8 characters, hashed with PBKDF2
- JWT valid for 24 hours
- Profile cached as AI-ready text (avoids re-generating)
- All endpoints protected require valid JWT token

---

### **WORKFLOW 3: JOB-PROFILE MATCHING (AI-Powered)**

```
USER REQUESTS MATCH for a job:
  POST /api/v1/jobs/valid/{job_id}/match
      ↓
┌─────────────────────────────────────────────────────┐
│ CHECK CACHE                                         │
│ - Look for JobMatchResult                           │
│   (where valid_job_id = X AND user_id = Y)         │
│ - If found: RETURN immediately ✓                    │
│ - If not: continue                                  │
└─────────────────────────────────────────────────────┘
      ↓
┌─────────────────────────────────────────────────────┐
│ CREATE IN-PROGRESS MARKER                           │
│ - Create JobMatchInProgress record                  │
│ - Frontend sees spinner/loading state               │
│ - Enqueue async job to Redis                        │
│ - Return 202 Accepted (not yet complete)            │
└─────────────────────────────────────────────────────┘
      ↓
┌─────────────────────────────────────────────────────┐
│ WORKER: ANALYZE_JOB_MATCH (async)                   │
│ 1. Fetch ValidJob data                              │
│    - title, company, description, requirements,     │
│      responsibilities                               │
│                                                      │
│ 2. Build job text (truncated to 15000 chars)        │
│    "Senior Software Engineer                         │
│     Company: TechCorp                                │
│     Description: ...                                │
│     Requirements: ...                                │
│     Responsibilities: ..."                           │
│                                                      │
│ 3. Fetch User profile (use cached ai_text)          │
│    "John Doe                                         │
│     Senior Engineer                                  │
│     Skills: Python, JavaScript                      │
│     Experience: ..."                                │
│                                                      │
│ 4. Truncate profile to 8000 chars                   │
│                                                      │
│ 5. Send to OpenAI GPT-4:                            │
│                                                      │
│    System Prompt:                                   │
│    "You are an expert recruiter analyzing job       │
│     fit. Provide structured JSON analysis."         │
│                                                      │
│    User Prompt:                                     │
│    "Job: {job_text}                                 │
│     Candidate Profile: {profile_text}               │
│     Analyze fit across these dimensions:            │
│     1. Role fit (0-100)                             │
│     2. Skills match (0-100)                         │
│     3. Experience level (0-100)                     │
│     4. Education/certifications (0-100)             │
│     5. Location/work style (0-100)                  │
│                                                      │
│     Return JSON: {                                  │
│       overall_score,                                │
│       dimension_scores: {...},                      │
│       summary,                                      │
│       strengths: [..],                              │
│       gaps: [..],                                   │
│       recommendation                                │
│     }"                                              │
│                                                      │
│ 6. Parse JSON response                              │
│                                                      │
│ 7. Store in JobMatchResult:                         │
│    - valid_job_id, user_id, timestamp               │
│    - overall_score, dimension_scores                │
│    - summary, strengths, gaps, recommendation       │
│                                                      │
│ 8. Delete JobMatchInProgress (UI spinner stops)     │
└─────────────────────────────────────────────────────┘
      ↓
FRONTEND POLLING:
  Detects JobMatchInProgress removed
      ↓
  GET /api/v1/jobs/valid/{job_id}/match
      ↓
  Returns cached JobMatchResult
      ↓
  Displays match score and analysis to user
```

**Key Points:**
- Results cached to avoid duplicate OpenAI calls
- Combines job data extraction with user profile
- 5-dimensional scoring for holistic analysis
- Async execution doesn't block user request
- OpenAI configured for consistency (low temperature)

---

### **WORKFLOW 4: JOB DEDUPLICATION (Content-Based)**

```
AFTER EXTRACTION, before saving to ValidJob:
  Candidate job: { URL, title, company, description, ... }
      ↓
┌─────────────────────────────────────────────────────────┐
│ TIER 1: EXACT NORMALIZED URL MATCH                      │
│ - Normalize both URLs (remove fragment, params, etc.)   │
│ - If identical in database: DUPLICATE ✗                │
└─────────────────────────────────────────────────────────┘
      ↓ (no match, continue)
┌─────────────────────────────────────────────────────────┐
│ TIER 2: CANONICAL JOB KEY (for known job boards)        │
│ - Extract (board_domain, job_id) from URL              │
│ - For Ashby: extract unique job ID                     │
│ - For Greenhouse: extract job ID                       │
│ - If (board, job_id) exists: DUPLICATE ✗              │
└─────────────────────────────────────────────────────────┘
      ↓ (no match, continue)
┌─────────────────────────────────────────────────────────┐
│ TIER 3: SAME-DOMAIN URL SIMILARITY                      │
│ - Both from same company domain?                        │
│ - Compare URL paths: Cosine Similarity > 0.88?         │
│ - If similar: DUPLICATE ✗ (same job, different link)  │
└─────────────────────────────────────────────────────────┘
      ↓ (no match, continue)
┌─────────────────────────────────────────────────────────┐
│ TIER 4: SAME-COMPANY CONTENT MATCHING                   │
│ - Same company (after normalization)?                   │
│ - Title fuzzy match with token-set Jaccard > 0.82?    │
│ - Description SequenceMatcher similarity > 0.82?       │
│ - If both match: DUPLICATE ✗ (company repost)         │
└─────────────────────────────────────────────────────────┘
      ↓ (no match, continue)
┌─────────────────────────────────────────────────────────┐
│ TIER 5: CROSS-COMPANY HIGH SIMILARITY                   │
│ - Description similarity > 0.92?                        │
│ - Indicates staffing agency reposting same job         │
│ - If yes: DUPLICATE ✗ (repost by agency)              │
└─────────────────────────────────────────────────────────┘
      ↓ (no match)
  
  ==> NEW JOB ✓
  Create ValidJob record, ready for matching
```

**Key Points:**
- 5-layer strategy catches most duplicates
- Prevents users from seeing same job multiple times
- Deduplicates across different sources (Ashby, HTML, JSON-LD, etc.)
- Stores reason and similarity score in InvalidJob record

---

### **WORKFLOW 5: URL-LEVEL DEDUPLICATION (Speed)**

```
USER SUBMITS URL AGAIN within 24 hours:
  
  DeduplicationService.check_and_create(url, force_refresh=False)
      ↓
  Normalize URL
      ↓
┌─────────────────────────────────────────┐
│ Check if recent extraction exists       │
│ (within 24 hours by default)            │
│                                         │
│ If found AND force_refresh=False:       │
│   → RETURN existing JobExtraction       │
│   → Skip re-processing (save time)      │
│                                         │
│ If force_refresh=True:                  │
│   → Reset existing to PENDING           │
│   → Clear cached results                │
│   → Re-process                          │
└─────────────────────────────────────────┘

Result: Fast response for repeated URLs
```

**Key Points:**
- Prevents redundant extraction of same URL
- User can force refresh if needed
- Configurable window (default 24 hours)
- Fast lookup by normalized URL

---

## 📊 **DATABASE SCHEMA (7 Tables)**

```
┌─ USERS ────────────────────────────────────┐
│ id (PK)                                    │
│ email (unique)                             │
│ password_hash                              │
│ created_at                                 │
│ updated_at                                 │
│ Profile fields (merged into this table):   │
│ ├─ name_first, name_last                   │
│ ├─ profile_title                           │
│ ├─ phone                                   │
│ ├─ linkedin_url                            │
│ ├─ technical_skills (JSON)                 │
│ ├─ work_experience (JSON)                  │
│ ├─ education (JSON)                        │
│ ├─ profile_openai_cache (cached AI text)   │
│ └─ resume_url                              │
└────────────────────────────────────────────┘

┌─ JOB_EXTRACTIONS ──────────────────────────────┐
│ id (PK)                                        │
│ user_id (FK → users)                            │
│ source_url                                     │
│ normalized_url                                 │
│ status (PENDING, PROCESSING, COMPLETED, FAILED)│
│ extraction_method (ASHBY_API, JSON_LD, etc.)  │
│ title, company, location                      │
│ description, requirements, responsibilities   │
│ salary_range, employment_type, remote_policy │
│ confidence_score (0-1)                        │
│ extracted_at, completed_at                    │
│ error_message (if failed)                     │
│ click_count (tracking)                        │
└────────────────────────────────────────────────┘

┌─ VALID_JOBS ──────────────────────────────────────────┐
│ id (PK)                                                │
│ extraction_id (FK → job_extractions)                   │
│ user_id (FK → users, who submitted)                    │
│ title, company, location                              │
│ description, requirements, responsibilities           │
│ salary_range, employment_type, remote_policy          │
│ skills_required (JSON)                                │
│ extracted_at, created_at                              │
│ content_hash                                          │
│ valid_jobs_scraped (external scrape reference)        │
│ click_count (UI tracking for job detail views)        │
└──────────────────────────────────────────────────────┘

┌─ INVALID_JOBS ────────────────────────────────────┐
│ id (PK)                                           │
│ extraction_id (FK → job_extractions)              │
│ duplicate_of_job_id (FK → valid_jobs)             │
│ duplication_reason (text explanation)             │
│ similarity_score (0-1)                            │
│ similarity_hash                                   │
│ created_at                                        │
└───────────────────────────────────────────────────┘

┌─ JOB_MATCH_RESULTS ────────────────────────────────┐
│ id (PK)                                            │
│ valid_job_id (FK → valid_jobs)                     │
│ user_id (FK → users)                               │
│ unique(valid_job_id, user_id) constraint           │
│ overall_score (0-100)                              │
│ role_fit, skills_match, experience_level (0-100)  │
│ education_certs, location_work_style (0-100)     │
│ summary (text)                                     │
│ strengths (JSON array)                             │
│ gaps (JSON array)                                  │
│ recommendation (enum: excellent, good, moderate..) │
│ analyzed_at, created_at                            │
└────────────────────────────────────────────────────┘

┌─ JOB_MATCH_IN_PROGRESS ────────────────────────────┐
│ id (PK)                                            │
│ valid_job_id (FK → valid_jobs)                     │
│ user_id (FK → users)                               │
│ unique(valid_job_id, user_id) constraint           │
│ created_at                                         │
│ Deleted when match completes                      │
└────────────────────────────────────────────────────┘

┌─ API_PATTERN_REGISTRY ─────────────────────────────┐
│ id (PK)                                            │
│ domain (e.g., "ashby.com")                         │
│ api_endpoint (if applicable)                       │
│ extraction_method (ASHBY_API, DIRECT, etc.)       │
│ created_at                                         │
│ updated_at                                         │
└────────────────────────────────────────────────────┘
```

---

## 🔌 **EXTERNAL INTEGRATIONS**

| System | Purpose | When Used |
|--------|---------|-----------|
| **Ashby API** | Direct job extraction | If domain detected as Ashby-hosted |
| **OpenAI GPT-4** | Parse job data + match jobs to profiles | HTML extraction insufficient OR user requests match |
| **Playwright** | Browser rendering for JS-heavy sites | JSON-LD and HTML extraction fail |
| **HTTPx** | Fetch raw HTML | First step in extraction pipeline |
| **Redis/ARQ** | Async job queue | All extraction and matching work runs here |
| **PostgreSQL** | Data persistence | All records stored here |

---

## 🚀 **ENTRY POINTS & EXECUTION**

| File | Purpose | Command |
|------|---------|---------|
| `start_server.py` | Main API server | `python start_server.py` (Port 8000) |
| `run_worker.py` | Background job processor | `python run_worker.py` (processes Redis queue) |
| `frontend/` | React UI | `npm run dev` (Port 5173) |
| `alembic/` | Database migrations | `alembic upgrade head` |

---

## 🔄 **REQUEST/RESPONSE LIFECYCLE (Example)**

```
1. USER → Frontend: "Extract this job URL"
   POST /api/v1/extract?url=https://example.com/jobs/123

2. Frontend → Backend API:
   Axios POST with HTTPOnly cookie (JWT)

3. Backend API Route Handler:
   ├─ Validate JWT token
   ├─ Check deduplication
   ├─ Create JobExtraction record
   ├─ Enqueue to Redis
   └─ Response: { job_id: "abc123", status: "PENDING" }

4. Frontend receives response:
   ├─ Store job_id
   ├─ Start polling: GET /api/v1/extract/abc123
   └─ Show "Extracting..." spinner

5. Worker picks up Redis job:
   ├─ Run extraction pipeline
   ├─ Save results to database
   ├─ Create ValidJob or InvalidJob
   ├─ Update JobExtraction status: COMPLETED
   └─ If user_id: queue matching

6. Frontend polling detects COMPLETED:
   ├─ Stop spinner
   ├─ Show extracted job data
   ├─ If match in progress: show match spinner
   └─ Poll for match result

7. Worker processes match (if queued):
   ├─ Fetch job + profile
   ├─ Send to OpenAI
   ├─ Save JobMatchResult
   └─ Delete JobMatchInProgress

8. Frontend detects match result:
   ├─ Remove match spinner
   └─ Display full job + match score

TOTAL TIME: 2-10 seconds for extraction + matching
```

---

## 📈 **SYSTEM HEALTH & MONITORING**

- **Health Check Endpoint**: `GET /api/v1/health`  
  Returns: Database connected, Redis connected, Extraction queue status

- **Logging**: Structured JSON logging with debug, info, warning, error levels

- **Metrics**: Prometheus metrics collected (requests, latencies, errors)

- **Database**: All operations wrapped in transactions for consistency

- **Error Handling**: Comprehensive try-catch, user-friendly error messages

---

## ✅ **KEY FEATURES SUMMARY**

✓ **Multi-tier Job Extraction** (5 methods)  
✓ **Intelligent Deduplication** (5-tier strategy)  
✓ **AI-Powered Job Matching** (OpenAI GPT-4)  
✓ **Async Background Processing** (Redis queue)  
✓ **User Authentication** (JWT + HTTPOnly cookies)  
✓ **Profile Management** (AI-cached text)  
✓ **Real-time UI Updates** (Polling)  
✓ **Production-Ready** (Retries, error handling, transactions)  
✓ **Database Migrations** (Alembic versioning)  
✓ **No Duplicated Code** (Centralized utilities after refactoring)  

---

## 🎓 **DEPENDENCIES & TECH STACK**

**Backend:**
- FastAPI (async web framework)
- SQLAlchemy + asyncpg (PostgreSQL ORM)
- OpenAI API (GPT-4 models)
- ARQ & Redis (async job queue)
- Playwright (browser automation)
- HTTPx (async HTTP client)
- Tenacity (retry decorator library)
- Pydantic (data validation)

**Frontend:**
- React 19 (UI framework)
- TypeScript (type-safe JavaScript)
- Vite (build tool)
- Axios (HTTP client)
- Tailwind CSS (utility-first styling)

**Infrastructure:**
- PostgreSQL 13+ (database)
- Redis 6+ (queue broker)
- Python 3.10+ (backend runtime)
- Node.js 18+ (frontend build)

---

## 📝 **CONFIGURATION CHECKLIST**

Before running:

- [ ] `.env` file with `DATABASE_URL`, `REDIS_URL`, `OPENAI_API_KEY`
- [ ] PostgreSQL database created and running
- [ ] Redis server running on localhost:6379
- [ ] `alembic upgrade head` (run migrations)
- [ ] `pip install -r requirements.txt` (install dependencies)
- [ ] `npm install` in frontend/ (install JS dependencies)
- [ ] `playwright install` (download browser binaries)

To run all three components:

```bash
# Terminal 1: API Server
python start_server.py

# Terminal 2: Background Worker
python run_worker.py

# Terminal 3: Frontend Dev Server
cd frontend && npm run dev
```

Then visit: http://localhost:5173

---

**COMPLETE! This is the entire end-to-end workflow of your Job Application Extractor project.** 🎉
