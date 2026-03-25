# Code Duplication Analysis Report

## Overview
This report identifies code duplication patterns across the Job Application Extractor codebase. Duplications are grouped by functionality type to help prioritize refactoring efforts.

---

## 1. **HTTP Request Retry Logic** (High Priority)
**Duplication Level:** 3 instances | **~15 lines each**

### Files Affected:
- [app/services/http_client.py](app/services/http_client.py#L115-L130) - `fetch()` method
- [app/services/http_client.py](app/services/http_client.py#L141-L180) - `fetch_json()` method  
- [app/services/ai_parser.py](app/services/ai_parser.py#L86-L91) - `parse()` method
- [app/services/job_match_service.py](app/services/job_match_service.py#L114-L119) - `analyze_job_match()` function

### Description:
All retry decorators use identical parameters with only minor variations:
```python
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),  # or min=2, max=30
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.NetworkError)),
    reraise=True,
)
```

### Why It's Duplicate:
- Same backoff strategy repeated 4 times
- Only difference is min/max wait times (1-10 vs 2-30)
- Configuration should be centralized

### Recommendation:
Create a retry configuration utility or decorator factory to reduce duplication.

---

## 2. **User-Agent and Header Management** (Medium Priority)
**Duplication Level:** 2 instances | **~30 lines**

### Files Affected:
- [app/services/http_client.py](app/services/http_client.py#L11-L35) - `USER_AGENTS` and `ACCEPT_HEADERS`
- [app/extractors/browser_extractor.py](app/extractors/browser_extractor.py#L31-L49) - `_get_random_user_agent()` method

### Description:
Nearly identical User-Agent lists and browser setup logic:

**http_client.py (3 agents):**
```python
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36...",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)...",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:134.0)...",
]
```

**browser_extractor.py (same 3 agents):**
```python
def _get_random_user_agent(self) -> str:
    agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36...",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)...",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:134.0)...",
    ]
    return random.choice(agents)
```

### Why It's Duplicate:
- Exact same User-Agent strings in two files
- Same browser anti-detection strategies
- Could break simultaneously if updates needed

### Recommendation:
Centralize User-Agent management in a shared utility module (e.g., `app/utils/browser_utils.py`).

---

## 3. **Text Cleaning and Normalization** (Medium Priority)
**Duplication Level:** 3 instances | **~10-15 lines each**

### Files Affected:
- [app/extractors/html_extractor.py](app/extractors/html_extractor.py#L171-L180) - `_clean_text()` method
- [app/extractors/api_detector.py](app/extractors/api_detector.py#L120-L125) - `_clean_text()` method
- [app/services/duplication_checker.py](app/services/duplication_checker.py#L33-L62) - `_normalize_job_title()`, `_normalize_company()` functions

### Description:
Repeated regex-based text normalization:

**HTMLExtractor:**
```python
def _clean_text(self, text: str | None) -> str:
    if not text:
        return ""
    text = re.sub(r"[\r\n]+", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)
```

**APIDetectorExtractor:**
```python
def _clean_text(self, text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()
```

**DuplicationChecker:**
```python
def _normalize_job_title(title: str) -> str:
    s = re.sub(r"\s+", " ", title.lower().strip())
    s = TITLE_NORMALIZE_PATTERN.sub("", s)
    s = re.sub(r"[^\w\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()
```

### Why It's Duplicate:
- Similar goal: clean/normalize whitespace
- Three different implementations with slight variations
- Pattern: `re.sub(r"\s+", " ", text)` appears multiple times

### Recommendation:
Create a shared `TextNormalizer` utility class in `app/utils/` with methods for different levels of normalization.

---

## 4. **HTTP Fetch Implementation** (Medium Priority)
**Duplication Level:** 2 instances | **~50+ lines**

### Files Affected:
- [app/services/http_client.py](app/services/http_client.py#L115-L140) - `fetch()` method
- [app/services/http_client.py](app/services/http_client.py#L160-L180) - `fetch_json()` method

### Description:
The `fetch()` and `fetch_json()` methods are nearly identical:
- Both have same retry decorator
- Same rate limiting logic
- Same error handling (429, HTTPStatusError, TimeoutException, NetworkError)
- Same logging patterns
- Only differences: headers (`get_random_headers()` vs `get_json_headers()`, logging event names)

### Why It's Duplicate:
- 95% code overlap between methods
- Would be better implemented as one generic method with a parameter
- Bug fixes/improvements need to be applied twice

### Recommendation:
Refactor `fetch()` and `fetch_json()` into a single `_fetch_impl()` method with `headers_fn` parameter.

---

## 5. **Confidence Score Calculation** (Low Priority)
**Duplication Level:** 2 instances | **~12-15 lines**

### Files Affected:
- [app/extractors/html_extractor.py](app/extractors/html_extractor.py#L183-L191) - `_calculate_confidence()` method
- [app/services/ai_parser.py](app/services/ai_parser.py#L156-L168) - `_calculate_confidence()` method

### Description:
Nearly identical confidence scoring logic:

**HTMLExtractor:**
```python
def _calculate_confidence(self, data: dict) -> float:
    score = 0.0
    if data.get("title"):
        score += 0.3
    if data.get("description") and len(data["description"]) > 200:
        score += 0.4
    if data.get("company"):
        score += 0.15
    if data.get("location"):
        score += 0.15
    return min(score, 0.85)
```

**AIParser:**
```python
def _calculate_confidence(self, data: dict) -> float:
    score = 0.0
    if data.get("title") and data["title"] != "Unknown Position":
        score += 0.25
    if data.get("description") and len(data["description"]) > 100:
        score += 0.25
    if data.get("company"):
        score += 0.15
    if data.get("location"):
        score += 0.1
    if data.get("requirements") and len(data["requirements"]) > 0:
        score += 0.1
    if data.get("responsibilities") and len(data["responsibilities"]) > 0:
        score += 0.1
    if data.get("salary_range") or data.get("employment_type"):
        score += 0.05
    return min(score, 1.0)
```

### Why It's Duplicate:
- Same scoring methodology
- Different weights (minor variation)
- Same capping pattern

### Recommendation:
Create a `ConfidenceCalculator` utility that both extractors can use.

---

## 6. **Text Truncation** (Low Priority)
**Duplication Level:** 2 instances | **~6 lines**

### Files Affected:
- [app/services/ai_parser.py](app/services/ai_parser.py#L141-L147) - `_truncate_content()` method (complex)
- [app/services/job_match_service.py](app/services/job_match_service.py#L50-L54) - `_truncate()` function (simple)

### Description:
Both truncate text with similar approaches:

**AIParser:**
```python
def _truncate_content(self, content: str) -> str:
    content = re.sub(r"<script[^>]*>.*?</script>", "", content, flags=re.DOTALL | re.IGNORECASE)
    # ... more cleanup ...
    if len(content) > MAX_CONTENT_LENGTH:
        content = content[:MAX_CONTENT_LENGTH] + "..."
    return content
```

**JobMatchService:**
```python
def _truncate(text: str, max_len: int, suffix: str = "...") -> str:
    if not text or len(text) <= max_len:
        return text or ""
    text = re.sub(r"\s+", " ", text).strip()
    return text[: max_len - len(suffix)] + suffix if len(text) > max_len else text
```

### Why It's Duplicate:
- Same goal: truncate to max length
- Similar pattern logic

### Recommendation:
Create a single `TextTruncator` utility.

---

## 7. **Extractor Pattern for Selectors** (Medium Priority)
**Duplication Level:** 2 instances | **~20+ lines**

### Files Affected:
- [app/extractors/html_extractor.py](app/extractors/html_extractor.py#L11-L44) - Selector lists + extraction logic
- [app/extractors/api_detector.py](app/extractors/api_detector.py#L115-L135) - Similar extraction patterns

### Description:
Both extractors define lists of selectors/patterns and iterate through them:

**HTMLExtractor selectors:**
```python
CONTENT_SELECTORS = [
    "article.job-description",
    "div.job-description",
    ...
]

TITLE_SELECTORS = [
    "h1.job-title",
    "h1[class*='title']",
    ...
]
```

**Similar iteration pattern:**
```python
def _extract_text(self, tree, selectors: list[str]) -> str | None:
    for selector in selectors:
        try:
            elements = tree.cssselect(selector)
            if elements:
                text = elements[0].text_content()
                cleaned = self._clean_text(text)
                if cleaned:
                    return cleaned
        except Exception:
            continue
    return None
```

### Why It's Duplicate:
- Same selector-based extraction pattern
- Could be a base class method
- Both BaseExtractor subclasses implement similar logic

### Recommendation:
Consider adding helper methods to `BaseExtractor` for common extraction patterns.

---

## 8. **JSON-LD Extraction Logic** (Low Priority)
**Duplication Level:** 2 instances | **~15 lines**

### Files Affected:
- [app/extractors/api_detector.py](app/extractors/api_detector.py#L134-L150) - `_extract_job_posting()` recursive search
- Similar recursive patterns in job data extraction

### Description:
Recursive traversal to find JSON-LD job posting:
```python
def _extract_job_posting(self, data: dict | list) -> dict | None:
    if isinstance(data, list):
        for item in data:
            result = self._extract_job_posting(item)
            if result:
                return result
        return None

    if isinstance(data, dict):
        schema_type = data.get("@type", "")
        if isinstance(schema_type, list):
            schema_type = schema_type[0] if schema_type else ""
        if schema_type in JSON_LD_TYPES or "JobPosting" in str(schema_type):
            return data
        if "@graph" in data:
            return self._extract_job_posting(data["@graph"])
    return None
```

### Why It's Duplicate:
- Similar recursive extraction pattern used elsewhere
- Could be a utility function

---

## 9. **Database Session Management Pattern** (Medium Priority)
**Duplication Level:** Multiple instances | **~5-10 lines each**

### Files Affected:
- [app/api/routes.py](app/api/routes.py) - Multiple route handlers (appears 20+ times)
- [app/services/extraction_service.py](app/services/extraction_service.py) - Multiple places
- [app/services/deduplication.py](app/services/deduplication.py) - Multiple places

### Description:
Repeated pattern of getting session and repositories:
```python
async with get_session() as session:
    repository = JobExtractionRepository(session)
    dedup_service = DeduplicationService(repository)
    # ... business logic ...
```

**Similar pattern appears 20+ times in routes.py alone**

### Why It's Duplicate:
- Boilerplate repeated in nearly every route handler
- Could be abstracted into decorators or base handler classes
- Makes code verbose and error-prone

### Recommendation:
Create a decorator or context manager to handle session + repository initialization.

---

## 10. **URL Normalization Helpers** (Low Priority)
**Duplication Level:** 2 instances | **~10 lines**

### Files Affected:
- [app/services/url_manager.py](app/services/url_manager.py#L60-L90) - `normalize_url()` method
- [app/services/duplication_checker.py](app/services/duplication_checker.py#L70-L75) - `normalize_url()` method (delegation)

### Description:
DuplicationChecker delegates to URLManager:
```python
# In DuplicationChecker
def normalize_url(self, url: str) -> str:
    try:
        return URLManager.normalize_url(url)
    except Exception:
        return url.strip().lower()
```

### Why It's Duplicate:
- DuplicationChecker has wrapper that just calls URLManager
- Unnecessary indirection
- Should use URLManager directly

---

## 11. **Similar Authentication Token Logic** (Low Priority)
**Duplication Level:** 2 instances | **~15 lines**

### Files Affected:
- [app/services/auth_service.py](app/services/auth_service.py#L37-L50) - `create_access_token()` and `verify_token()` 
- Token handling appears in routes as well

### Description:
Token expiration logic:
```python
# In AuthService
if expires_delta:
    expire = datetime.now(timezone.utc) + expires_delta
else:
    expire = datetime.now(timezone.utc) + timedelta(minutes=1440) # 24 hours default

to_encode.update({"exp": expire})
```

### Why It's Duplicate:
- Same default expiration logic repeated
- Hard-coded 24-hour default should be configurable

---

## 12. **Repository Query Patterns** (Medium Priority)
**Duplication Level:** Multiple instances | **~5-8 lines each**

### Files Affected:
- [app/storage/repository.py](app/storage/repository.py) - Multiple repository classes
  - `JobExtractionRepository`
  - `ValidJobRepository`
  - `JobMatchRepository`
  - `JobMatchInProgressRepository`

### Description:
Repeated SQLAlchemy query patterns:
```python
# Pattern 1: Get by ID
result = await self._session.execute(
    select(Model).where(Model.id == some_id)
)
return result.scalar_one_or_none()

# Pattern 2: Update with values
await self._session.execute(
    update(Model).where(Model.id == some_id).values(**values)
)

# Pattern 3: Upsert
existing = await self.get(id)
if existing:
    # update...
else:
    # create...
```

### Why It's Duplicate:
- SQLAlchemy operations are boilerplate
- Each repository reimplements same patterns
- Should be in a base repository class

### Recommendation:
Create a `BaseRepository` class with generic CRUD methods.

---

## Priority Recommendations

### 🔴 **High Priority** (Would Save Most Code)
1. **HTTP Retry Logic** - Extract to centralized configuration (saves ~30 lines)
2. **HTTP fetch methods** - Refactor `fetch()` and `fetch_json()` (saves ~40 lines)
3. **Database Session Pattern** - Create decorator/context manager (saves 100+ lines across routes)

### 🟡 **Medium Priority** (Good Refactoring)
1. **User-Agent Management** - Centralize (saves ~20 lines)
2. **Repository Base Class** - Generic CRUD methods (saves 50+ lines)
3. **Text Cleaning** - Shared utility (saves ~30 lines)
4. **Extractor Base Methods** - Common selector patterns (saves 20+ lines)

### 🟢 **Low Priority** (Nice to Have)
1. **Confidence Calculation** - Utility class (saves ~15 lines)
2. **Text Truncation** - Utility function (saves ~10 lines)
3. **JSON-LD Recursive Search** - Utility function (saves ~10 lines)
4. **URL Normalization** - Remove wrapper (saves ~5 lines)
5. **Token Expiration** - Configurable constant (saves ~5 lines)

---

## Summary Statistics
- **Total Duplication Instances:** 30+
- **Estimated Lines of Duplicated Code:** 350-400 lines
- **Files Most Affected:**
  1. `app/api/routes.py` (20+ session management patterns)
  2. `app/services/http_client.py` (fetch duplication, headers)
  3. `app/extractors/` (text cleaning, extraction patterns)
  4. `app/storage/repository.py` (query patterns)

---

## Implementation Strategy

### Phase 1 (Quick Wins)
- Extract HTTP client retry configuration
- Centralize User-Agent management
- Refactor `fetch()` and `fetch_json()`

### Phase 2 (Medium Effort)
- Create `TextNormalizer` utility
- Create BaseRepository with CRUD methods
- Create session/repository injection decorator

### Phase 3 (Polish)
- Create `ConfidenceCalculator` utility
- Add shared extractor helper methods
- Clean up URL normalization wrappers

