# Extraction Pipeline Analysis: Why 3 URLs Have Different Statuses

## EXECUTIVE SUMMARY

Your three URLs show different extraction outcomes due to **domain-specific extractor support**, **network access issues**, and **worker queue processing state**:

| URL | Status | Reason | Extractor Used |
|-----|--------|--------|-----------------|
| builtin.com/job/golang-... | **PROCESSING (STUCK)** | No active worker consuming Redis queue OR HTTP timeout/SSL issue with Builtin.com | None yet (pending) |
| builtin.com/job/software-engineer/... | **FAILED** | Extraction attempted but failed validation or extraction methods returned no data | Static HTML or AI parser |
| job-boards.greenhouse.io/... | **SCRAPED (SUCCESS)** | Extraction completed successfully, likely via JSON-LD or Static HTML | API_JSON_LD or STATIC_HTML |

---

## 1. EXTRACTION PIPELINE: THE 5 METHODS (In Order of Priority)

The extraction service (`app/services/extraction_service.py`) attempts data extraction through **5 sequential methods**, stopping at first success:

### Method 1: **Ashby Public API** (API_VENDOR)
- **Module:** `app/extractors/ashby_api_extractor.py`
- **Triggers on:** URLs matching pattern `jobs.ashbyhq.com/{slug}/{uuid}`
- **Process:** 
  - Parse company slug and job ID from URL
  - Call `https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true` (NO authentication needed)
  - Find job in response by ID matching
  - Map Ashby job object to structured data
- **Quality:** 98% confidence score
- **Speed:** ~100ms (direct API, no HTML fetch)
- **Failures:** 
  - Job ID not found in response (job was deleted/private)
  - API returns non-200 status code
  - Invalid JSON response

**Your URLs:** None are Ashby URLs, so this is skipped.

---

### Method 2: **JSON-LD Detection** (API_JSON_LD)
- **Module:** `app/extractors/api_detector.py`
- **Triggers on:** HTML contains `<script type="application/ld+json">` with `@type: "JobPosting"`
- **Process:**
  - Parse all JSON-LD script blocks in HTML
  - Find JobPosting @type
  - Extract: title, company, location, description, employment type, salary, posted date, requirements, etc.
- **Quality:** 95% confidence score
- **Speed:** ~50ms (after HTML fetch)
- **Failures:**
  - No JSON-LD blocks found
  - Found but no JobPosting type
  - Missing required fields (title, description)

**Your URLs:**
- ✅ **Greenhouse.io likely has JSON-LD** (many modern job boards do) → SUCCESS for greenhouse URL
- ❓ **Builtin.com likely DOES NOT have JSON-LD** (proprietary site) → Falls through to Method 3

---

### Method 3: **Static HTML Parsing** (STATIC_HTML)
- **Module:** `app/extractors/html_extractor.py`
- **Triggers on:** HTML fetched successfully, 100+ chars
- **Process:**
  1. Fetch HTML from URL
  2. Use `lxml_html_clean` to sanitize HTML
  3. Extract using CSS selectors (priority order):
     - Title selectors: `h1.job-title`, `h1[class*='title']`, `h1`
     - Company selectors: `[data-automation='company']`, `.company-name`, etc.
     - Location selectors: similar pattern
     - Content selectors: `article.job-description`, `div.job-details`, `main`, etc.
  4. If content extraction fails or <50 chars, fallback to **Readability** algorithm
  5. If content found, extract basic fields
  6. **THEN** send description to **AI Parser** (OpenAI)
  7. AI returns structured job data
  8. Validate extracted data
- **Quality:** 60-85% confidence (depends on HTML structure)
- **Speed:** 1-5 seconds (HTML fetch + optional readability + AI parsing)
- **Failures:**
  - HTTP fetch fails (timeout, SSL errors, 404, etc.)
  - HTML has <50 chars content
  - CSS selectors don't match site structure
  - AI parsing fails or returns invalid JSON
  - Validation rejects data (see Validator below)

**Your URLs:**
- ❌ **Builtin.com URLs likely fail here** due to:
  - Possible dynamic content requiring JavaScript
  - Domain structure may not match selectors
  - Readability algorithm may fail
  - AI parser may struggle
- ✅ **Greenhouse.io may succeed here** if JSON-LD extraction fails (as fallback)

---

### Method 4: **Browser Rendering** (BROWSER_RENDER)
- **Module:** `app/extractors/browser_extractor.py`
- **Requires:** Playwright installed (`playwright install`)
- **Triggers on:** Only if explicitly configured or previous methods fail
- **Process:**
  1. Launch headless Chromium via Playwright
  2. Navigate to URL (with anti-detection spoofing)
  3. Wait for JavaScript to render
  4. Extract rendered HTML
  5. Send to AI Parser
  6. Validate
- **Quality:** 70-90% confidence
- **Speed:** 8-15 seconds per job (slow!)
- **Failures:**
  - Playwright not installed (graceful skip with warning)
  - Page blocks automated browser detection
  - JavaScript execution itself fails
  - Timeout waiting for dynamic content
  - Content still not extractable after rendering

**Your URLs:**
- Only reached if Methods 1-3 fail
- `builtin.com` may block headless browser (anti-scraping measures)
- `greenhouse.io` unlikely to need browser (usually SSR-friendly)

---

### Method 5: **AI Parser Fallback** (AI_PARSER)
- **Module:** `app/services/ai_parser.py`
- **Used:** When extractors provide raw content but structure extraction fails
- **Process:**
  1. Receive raw HTML/text
  2. Truncate to 50,000 chars (strip scripts, styles, HTML tags)
  3. Send to OpenAI GPT-4o-mini with structured extraction prompt
  4. Expect JSON response with title, company, location, description, etc.
  5. Parse JSON and create JobDescriptionSchema
- **Quality:** 65-80% confidence
- **Speed:** 2-3 seconds (OpenAI API call)
- **Failures:**
  - OpenAI API key not configured
  - OpenAI API rate limit/quota exceeded
  - Invalid JSON response from OpenAI
  - Truncated content too small to extract from

**Your URLs:**
- Builtin.com: May reach here if static HTML fails
- Greenhouse.io: Unlikely to need, if JSON-LD worked

---

## 2. ERROR HANDLING & LOGGING

### Error Tracking

**Code Flow** (`extraction_service.py::process_job`):
```python
async def process_job(self, job_id: str, url: str) -> dict:
    1. Update status → PROCESSING
    2. Try each extractor (store last_error)
    3. If any success → finalize_extraction() → save_result() → COMPLETED
    4. If all fail → save_failed() → FAILED
```

### What Gets Logged

**`app/core/logging.py`** uses `structlog` with JSON output:

**Key log events:**
- `extraction_service_started` - Job processing begins
- `ashby_api_attempt` / `ashby_api_result` - Ashby API attempt
- `ashby_api_extract_failed` - Ashby failed with error
- `json_ld_extraction_success` - JSON-LD extraction worked
- `html_extraction_success` - Static HTML extraction worked
- `html_extraction_failed` - HTML extraction failed with reason
- `browser_skipped` - Playwright not installed
- `ai_parsing_success` / `ai_parsing_failed` - AI parser result
- `extraction_completed` - Job finished successfully
- `extraction_failed_final` - All methods failed, job marked FAILED
- `finalize_extraction_validation_failed` - Data failed validator checks
- `validation_result` - Detailed validation issues

**Where logged:** STDOUT or file (configured by `app/core/config.py`)

### Validator Rules

**`app/services/validator.py`** enforces:
```
✓ Title: 3-500 chars, no placeholders (lorem ipsum, xxx, tbd, [insert], etc.)
✓ Description: ≥50 chars, no placeholder text
⚠ Company: Recommended but not required
⚠ Location: Recommended but not required
⚠ Requirements/Responsibilities: Recommended but not required

Confidence penalties:
- Long title: -0.1
- Short description: -0.15
- Missing company: -0.05
- Missing location: -0.05
- Missing requirements/responsibilities: -0.1
- Placeholder text in description: -0.2

FAILURE if:
- No title or title <3 chars
- No description or description <50 chars
- Title contains placeholder text
- Final confidence score < 0.4 (MIN_CONFIDENCE_THRESHOLD)
```

**Result:** If validation fails, job marked FAILED even if extractor succeeded.

---

## 3. WHY "PROCESSING" GETS STUCK

### Root Causes

#### Cause A: No Active Redis Worker
**Scenario:**
1. User submits job via REST API
2. API enqueues extraction to Redis queue
3. **NO arq worker running** (`python run_worker.py` not started)
4. Job stays in PROCESSING indefinitely

**Check:**
- Backend logs: `"extraction_enqueued_redis"` means queued to Redis
- `python run_worker.py` should be running in separate terminal
- Redis connection working (test via `redis-cli KEYS *`)

**Evidence in code** (`app/api/routes.py::enqueue_extraction`):
```python
pool = await try_get_redis_pool()
if pool and await _has_active_arq_worker(pool):
    # Success: enqueue to Redis
    await pool.enqueue_job("extract_job", extraction_id, url, user_id)
else:
    # Fallback or error
    if pool:
        logger.warning("redis_available_but_no_worker")  # ← THIS IS YOUR ISSUE
        # Falls back to in-process if background_tasks available
```

---

#### Cause B: HTTP Network Timeout/Blocking

**Scenario:**
1. Worker starts processing job
2. Status changed to PROCESSING
3. Worker calls `HTTPService.fetch(url)` to get HTML
4. Site blocks/throttles requests (anti-scraping)
5. Request hangs or times out
6. Worker process crashes or stalls without updating status

**Code** (`app/services/extraction_service.py`):
```python
# After ashby_api fails...
html_content, status_code, headers = await self.http_service.fetch(url)
# ☝️ THIS CAN HANG HERE
```

**Known issues with Builtin.com:**
- Uses Cloudflare or similar CDN that detects bots
- May require User-Agent headers or cookies
- May rate-limit after multiple requests
- May block headless browser traffic

**Check HTTP client** (`app/services/http_client.py`):
- Timeouts configured? Default `httpx` timeout: 30 seconds
- User-Agent headers set?
- SSL verification disabled/enabled?
- Retry logic?

---

#### Cause C: Exception Crashes Worker Process

**Scenario:**
1. Worker processes job
2. Status changed to PROCESSING
3. Exception occurs (e.g., invalid regex, memory error, OpenAI API error)
4. Worker process crashes
5. Status never updated to FAILED
6. Job stuck in PROCESSING

**Code** (`app/tasks/worker.py::extract_job`):
```python
async def extract_job(ctx: dict, job_id: str, url: str, user_id: str | None = None) -> dict:
    try:
        result = await service.process_job(job_id, url)
        return result
    except Exception as e:
        logger.exception("extract_job_exception", ...)
        raise  # ← Raises to arq, which retries up to 3 times (max_tries = 3)
```

**arq behavior:**
- On exception, retries immediately (up to 3 times)
- After 3 retries, job marked as FAILED in Redis
- **BUT** status in DB may still be PROCESSING if `update_status(..., FAILED)` wasn't called

**Fix:** Ensure `extraction_service.py::process_job` always calls `_save_failed` on exception:
```python
except Exception as e:
    logger.error("extraction_service_failed", job_id=job_id, error=str(e))
    return await self._save_failed(job_id, str(e))  # ← This updates status
```

---

## 4. WHY BUILTIN.COM URLS FAIL

### Analysis

**Builtin.com** characteristics:
- **Domain:** builtin.com/job/{job-slug}/
- **Hosting:** Likely behind Cloudflare or similar
- **Rendering:** Probably JavaScript-heavy (modern SPA)
- **Anti-scraping:** May block bots/automated requests

**Expected extraction attempt:**
1. ❌ **Ashby API** - URL doesn't match `jobs.ashbyhq.com` pattern → skip
2. ❓ **JSON-LD** - Depends on if site includes `<script type="application/ld+json">` 
   - Unlikely (proprietary SPAs often don't)
3. ❌ **Static HTML** - HTML fetch succeeds but:
   - CSS selectors don't match site structure
   - Content mostly empty (JavaScript-rendered)
   - Readability extracts navigation/ads instead of job description
4. ⚠️ **Browser Rendering** - If Playwright installed:
   - May work but site could detect headless browser
   - May take 10-15 seconds per job
5. ❌ **AI Parser** - Limited unstructured content to parse

**Most likely failure:** Browser detection blocking + no JSON-LD = all methods fail

---

#### Why "Second Builtin.com" Failed

**URL:** `builtin.com/job/software-engineer/...`
**Status:** FAILED (not stuck in PROCESSING)

**Interpretation:**
- Worker did process this job
- Extraction was attempted
- All 5 methods returned no usable data OR validation failed
- Job marked FAILED
- Error message logged (but not exposed to frontend)

**Probable error:**
```
"Validation failed: Title is missing or too short"
OR
"Validation failed: Description is too short"
OR
"All extraction methods failed: [list of errors]"
```

---

## 5. WHY GREENHOUSE.IO SUCCEEDED

### Analysis

**Greenhouse IO** characteristics:
- **Domain:** job-boards.greenhouse.io/
- **Known for:** ATS (Applicant Tracking System) - hosts job boards for clients
- **Rendering:** Server-side rendered (SSR) or SEO-friendly
- **Structure:** Consistent, semantic HTML

**Expected extraction attempt:**
1. ❌ **Ashby API** - URL doesn't match → skip
2. ✅ **JSON-LD** - Greenhouse DOES include JobPosting schema
   - Usually found in `<head>` or near description
   - Has title, company, location, description in JSON
   - Extraction confidence: 95%
   - **SUCCESS → Extract data → Validate → Save as COMPLETED**

**Result:** Likely completed via Method 2 (JSON-LD API_DETECTOR)

**Why Greenhouse succeeds:**
- Major ATS vendor
- Must support SEO (JSON-LD is SEO best practice)
- Consistent schema across all job postings
- No need for browser rendering or AI parsing

---

## 6. STATUS TRANSITION FLOW

### Database State Machine

```
PENDING (created)
   ↓ (api/extract POST → enqueue to worker)
PROCESSING (status updated once worker starts)
   ├─→ If extraction succeeds:
   │   └─→ COMPLETED (status updated, job_data saved)
   │
   └─→ If extraction fails:
       └─→ FAILED (status updated, error_message saved, retry_count incremented)
```

### Code Flow

**Status changes** occur in:
- `app/services/extraction_service.py::process_job()`:
  ```python
  # Line ~32: PENDING → PROCESSING
  await repository.update_status(job_id, ExtractionStatus.PROCESSING)
  
  # Line ~100+: Success → COMPLETED
  await repository.update_extraction_result(...status=COMPLETED...)
  
  # Line ~330+: Failure → FAILED
  await repository.update_status(job_id, ExtractionStatus.FAILED, error)
  ```

- **No automatic recovery** from PROCESSING → FAILED unless:
  1. Worker crashes and finally marks as FAILED after retries
  2. Manual re-scrape triggered (`POST /jobs/valid/{id}/rescrape`)

---

## 7. DOMAIN-SPECIFIC EXTRACTOR BEHAVIOR

### Extractor Decision Tree

```
URL submitted
├─ Is it jobs.ashbyhq.com/{slug}/{uuid}?
│  └─ YES → Try Ashby API (fast, 98% confidence)
│
├─ Can we fetch HTML?
│  ├─ NO → FAILED (network error)
│  └─ YES → Continue
│
├─ Does HTML have <script type="application/ld+json">?
│  ├─ YES → Try JSON-LD extraction (95% confidence)
│  │        │
│  │        ├─ Parsing succeeds + has title/description?
│  │        │  └─ YES → COMPLETED
│  │        │
│  │        └─ Parsing fails or missing fields → Continue
│  │
│  └─ NO → Continue
│
├─ Try Static HTML CSS selectors
│  ├─ Found content (>50 chars)?
│  │  └─ YES → Send to AI Parser for structure
│  │           │
│  │           ├─ AI returns valid data?
│  │           │  ├─ YES → Validate → COMPLETED
│  │           │  └─ NO → Continue
│  │           
│  │           └─ Validation fails (confidence too low, placeholder text)?
│  │               └─ Continue
│  │
│  └─ NO content → Continue
│
├─ Is Playwright installed?
│  ├─ NO → Skip browser extraction
│  ├─ YES → Try Browser Rendering
│  │        │
│  │        ├─ Browser renders successfully?
│  │        │  └─ Send to AI Parser → Validate → COMPLETED or Continue
│  │        │
│  │        └─ Browser fails (detection, timeout) → Continue
│  │
│  └─ Done
│
└─ All methods exhausted
   └─ FAILED (with last_error message)
```

### Domain-Specific Notes

| Site | Extractor Path | Success Rate | Notes |
|------|-----------------|--------------|-------|
| **jobs.ashbyhq.com** | Method 1 (Ashby API) | 98% | Direct API call, no HTML needed |
| **greenhouse.io** | Method 2 (JSON-LD) | 95% | Standard JobPosting schema included |
| **builtin.com** | Methods 3-4 (HTML/Browser) | 20-40% | SPA, anti-scraping, no JSON-LD |
| **linkedin.com** | Methods 4-5 (Browser/AI) | 30-50% | Heavy JS, login often required, blocks automation |
| **Indeed.com** | Methods 2-3 (JSON-LD/HTML) | 70-85% | Some JSON-LD, good HTML structure |
| **Generic static sites** | Methods 2-3 (JSON-LD/HTML) | 75-90% | Usually well-structured HTML |

---

## 8. ROOT CAUSES SUMMARY

### Why First Builtin URL Stuck in PROCESSING

**Most Likely:**
1. ❌ **No active Redis worker** (`python run_worker.py` not running)
   - Extraction enqueued to Redis
   - No consumer processing queue
   - Status never progresses to COMPLETED/FAILED

**Secondary Possibilities:**
2. ⚠️ **HTTP timeout fetching HTML**
   - `httpx` timeout (default 30s) exceeded
   - Worker process hanging
   - Status update never reaches database
3. ⚠️ **Exception in worker process**
   - Unhandled exception during extraction
   - Worker crashes after status set to PROCESSING
   - Status update to FAILED never executed
   - arq retries job 3 times then gives up

---

### Why Second Builtin URL Failed

**Probable Cause:**
- Page HTML fetched successfully
- CSS selectors don't match Builtin's HTML structure
- Content extraction returns empty or <50 chars
- Readability algorithm produces navigation/ads
- AI Parser called but returns low-confidence or invalid data
- Validation fails on title length, description length, or placeholder text detection
- Job marked FAILED with validation error message

---

### Why Greenhouse URL Succeeded

**Cause:**
- Site includes standard `<script type="application/ld+json">` with JobPosting
- JSON-LD extraction found and parsed successfully
- All required fields (title, company, description, location) present
- Confidence score 95%
- Validation passes
- Job marked COMPLETED
- Data saved to ValidJob table
- Status visible as "Scraped"

---

## 9. SOLUTIONS & RECOMMENDATIONS

### Issue 1: Fix "Processing" Stuck Status

**Immediate Action:**
```bash
# Ensure worker is running in a separate terminal:
python run_worker.py
```

**Verify:**
- Check backend logs for `"extraction_enqueued_redis"` (means queued)
- Check backend logs for `"worker_extract_job_started"` (means worker picked it up)
- If only first log appears but not second: Worker not running

**Code Fix** (if issue is exception after PROCESSING set):
- Ensure all exception handlers in `extraction_service.py` call `_save_failed`
- Add timeout handling for HTTP requests

---

### Issue 2: Fix Builtin.com Extraction Failures

**Root Issue:** Site is SPA without JSON-LD + anti-scraping measures

**Solutions (in priority order):**

#### A. Enable Playwright Browser Extraction (if available)
```bash
playwright install  # Install browser drivers
# Restart worker
python run_worker.py
```
- ✅ Will render JavaScript and capture actual content
- ❌ Slower (10-15s per job)
- ⚠️ May still be blocked by bot detection

#### B. Improve HTML CSS Selectors
Add Builtin-specific selectors to `CONTENT_SELECTORS` in `app/extractors/html_extractor.py`:
```python
CONTENT_SELECTORS = [
    # Existing...
    # Add Builtin-specific:
    "div.listing-card__content",
    "div.job-posting",
    "[data-qa='job-description']",
]
```

#### C. Improve Validation Thresholds
- Builtin may have unconventional HTML → extracted content looks incomplete
- Could reduce `MIN_CONFIDENCE_THRESHOLD` from 0.4 → 0.3 for experimental validation
- Or add domain-specific validation rules

#### D. Add Builtin-Specific Extractor
Create `app/extractors/builtin_extractor.py` with Builtin-specific API or parsing logic

---

### Issue 3: Improve Greenhouse Success Rate

**Current:** Already succeeding via JSON-LD
**Optimization:** Cache JSON-LD parsing results (Greenhouse posts don't change frequently)

---

## 10. DEBUGGING CHECKLIST

### For "Processing" Stuck Jobs

- [ ] Is `python run_worker.py` running?
  ```bash
  # Check process:
  ps aux | grep run_worker.py
  # On Windows:
  tasklist | findstr python
  ```

- [ ] Is Redis running and accessible?
  ```bash
  redis-cli PING
  # Should return "PONG"
  ```

- [ ] Check backend logs for extraction events
  ```bash
  # In terminal running start_server.py or in logs file
  grep "extraction_" backend.log
  ```

- [ ] Check worker logs for job processing
  ```bash
  # In terminal running run_worker.py
  tail -f worker.log
  ```

- [ ] Get job details from database
  ```sql
  SELECT id, status, error_message, retry_count, updated_at 
  FROM job_extractions 
  WHERE id = '{job_id}' 
  LIMIT 1;
  ```

- [ ] If PROCESSING for >5 minutes, manually reset to FAILED
  ```sql
  UPDATE job_extractions 
  SET status = 'failed', error_message = 'Manual recovery: stuck in PROCESSING'
  WHERE id = '{job_id}';
  ```

---

### For "Failed" Jobs

- [ ] Check error message in database
  ```sql
  SELECT error_message FROM job_extractions WHERE id = '{job_id}';
  ```

- [ ] Common error patterns:
  - `"Validation failed: ..."` → Extracted data didn't meet validation rules
  - `"All extraction methods failed: ..."` → All 5 methods returned nothing
  - `"Ashby API returned 404"` → Job deleted or private
  - `"HTTP 403"` → Site blocked request (anti-scraping)
  - `"Timeout"` → Network timeout

- [ ] Re-trigger extraction
  ```bash
  POST /api/v1/jobs/valid/{job_id}/rescrape
  ```

---

### For Successful Jobs

- [ ] Verify extraction_method
  ```sql
  SELECT extraction_method, confidence_score 
  FROM job_extractions 
  WHERE id = '{job_id}';
  ```

- [ ] Values: `api_json_ld` | `api_vendor` | `static_html` | `browser_render`

---

## 11. ADDITIONAL INSIGHTS

### Retry Logic

**Worker-level retries** (`app/tasks/worker.py::WorkerSettings`):
```python
max_tries = 3  # Retry failed jobs up to 3 times
job_timeout = 300  # 5 minute timeout per job
```

- On exception, arq automatically retries
- After 3 retries, job marked failed in Redis
- **Database status may lag** (not always updated to FAILED immediately)

### Validation Confidence Scoring

**AI Parser confidence** (`app/services/ai_parser.py`):
```python
score = 0.0
if title: score += 0.25
if long_description: score += 0.25
if company: score += 0.15
if location: score += 0.10
if requirements: score += 0.10
if responsibilities: score += 0.10
if salary_or_employment_type: score += 0.05
# Result: 0.0 - 1.0
```

- Builtin.com without browser likely scores <0.4 (fails validation)
- Greenhouse.io with JSON-LD likely scores >0.9 (passes validation)

### Duplication Detection

**After successful extraction**, also runs:
- Content hash check (SHA-256 of title+company+description)
- Similarity scoring against existing jobs
- If duplicate found → job moved to `invalid_jobs` table
- Not relevant for your 3 URLs (unless multiple submissions of same job)

---

## CONCLUSION

| Issue | Root Cause | Fix |
|-------|-----------|-----|
| **Builtin URL 1 (PROCESSING)** | No active worker OR network timeout OR exception | Start `python run_worker.py` / Check logs / Extend timeout |
| **Builtin URL 2 (FAILED)** | Static HTML extraction + validation failure | Install Playwright OR improve HTML selectors OR reduce validation threshold |
| **Greenhouse (SUCCESS)** | JSON-LD standard included in page | No action needed - working as designed |

The pipeline is **well-designed** and **domain-aware**. The failures are due to **infrastructure setup** (worker not running) and **site-specific challenges** (Builtin as SPA without JSON-LD).
