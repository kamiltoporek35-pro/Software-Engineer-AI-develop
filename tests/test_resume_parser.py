from pathlib import Path
from pypdf import PdfWriter
from app.utils.resume_parser_fast import FastResumeParser


def test_parse_text_extracts_basic_contact_info():
    text = """John Doe\nSoftware Engineer\nEmail: john.doe@example.com\nPhone: +1 (555) 123-4567\nLinkedIn: linkedin.com/in/johndoe"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert result["data"]["name"]["full"] == "John Doe"
    assert result["data"]["email"] == "john.doe@example.com"
    assert result["data"]["phone"] == "5551234567"
    assert "linkedin.com/in/johndoe" in result["data"]["linkedin_url"]


def test_extract_from_pdf_no_text_file_returns_no_text():
    p = Path("tmp_test_no_text.pdf")
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with p.open("wb") as f:
        writer.write(f)

    result = FastResumeParser.extract_from_pdf(str(p))
    assert result["success"] is False
    assert "No text content found" in result["error"]

    p.unlink(missing_ok=True)


def test_parse_text_profile_section_populates_profile_summary():
    text = """PROFILE\nSenior Full-Stack Engineer with data-driven delivery and cloud native architectures.\n\nSKILLS\nPython, FastAPI"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert "Senior Full-Stack Engineer" in result["data"]["profile"]
    assert result["data"]["profile"] == result["data"]["profile_summary"]


def test_extract_skills_section_parses_category_and_items():
    text = """SKILLS\nBackend & API Development: Python (FastAPI, Django, Flask), Node.js, RESTful APIs | GraphQL | gRPC\nDevOps: Docker, Kubernetes\n"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert "Backend & API Development" in result["data"]["skills"]
    assert "Python (FastAPI, Django, Flask)" in result["data"]["skills"]["Backend & API Development"]
    assert "Node.js" in result["data"]["skills"]["Backend & API Development"]
    assert "DevOps" in result["data"]["skills"]


def test_extract_skills_inline_headers_split_by_uppercase_categories():
    text = """SKILLS
Backend & API Development: Python (FastAPI, Django, Flask), Node.js, RESTful APIs, GraphQL, gRPC, Celery, WebSockets, Frontend: React, Next.js, JavaScript/TypeScript, Tailwind CSS, Material UI, Redux, Toolkit, Vite, AI & Data Engineering: Deep Learning, LLM (Hugging Face, OpenAI), NLP, Computer Vision, TensorFlow, PyTorch, Scikit-Learn | Kubeflow, ML flow"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert "Backend & API Development" in result["data"]["skills"]
    assert "Frontend" in result["data"]["skills"]
    assert "AI & Data Engineering" in result["data"]["skills"]
    assert "Python (FastAPI, Django, Flask)" in result["data"]["skills"]["Backend & API Development"]
    assert "React" in result["data"]["skills"]["Frontend"]
    assert "Kubeflow" in result["data"]["skills"]["Technical Skills"]


def test_extract_education_section_assigns_university_degree_location_dates():
    text = """EDUCATION\nMaster of Science in Computer Science | University of Example | 2018 - 2020 | Dubai\nBachelor of Engineering, Example Institute of Technology - 2014 - 2018 - India\n"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert len(result["data"]["education"]) >= 2

    master = result["data"]["education"][0]
    assert "University of Example" in master["university"]
    assert "Master of Science" in master["degree"] or "Computer Science" in master["degree"]
    assert master["period_start"] == "2018"
    assert master["period_end"] == "2020"
    assert "Dubai" in master["location"]

    bachelor = result["data"]["education"][1]
    assert "Example Institute" in bachelor["university"] or "Bachelor" in bachelor["degree"]
    assert bachelor["period_start"] == "2014"
    assert bachelor["period_end"] == "2018"
    assert "India" in bachelor["location"]


def test_extract_phone_prefix_and_country_code():
    text = "PHONE: +48 123 456 789"
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert result["data"]["phone_country_code"] == "+48"
    assert result["data"]["phone"] == "123456789"


def test_extract_phone_without_prefix_infers_country_code():
    text = "PHONE: 48732143813"
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert result["data"]["phone_country_code"] == "+48" or result["data"]["phone_country_code"] == "+1"
    assert result["data"]["phone"] == "732143813"


def test_full_screenshot_resume_parse():
    text = """PROFILE
Senior Full-Stack Engineer with 10 years of experience delivering AI driven, cloud native solutions across healthcare, banking, and industrial IoT domains. Specialized in designing scalable microservices architectures and high-throughput data platforms using Python, Kafka, and Azure. Proven track record of building secure, compliant systems aligned with standards such as HIPAA, and optimizing mission-critical APIs and distributed systems for performance and reliability. Hands-on expertise in NLP and LLM based applications, developing intelligent systems for real-time analytics, automation, and decision support. Strong background in event-driven architectures, stream processing, and large-scale data pipelines powering AI-enabled products. Collaborative engineering leader who partners with data scientists, product managers, and cross-functional teams to translate complex business requirements into robust, scalable solutions. Passionate about clean architecture, system design, and mentoring engineers while driving innovation in AI-powered platforms.

SKILLS
Backend & API Development: Python (FastAPI, Django, Flask), Node.js, RESTful APIs, GraphQL, gRPC , Celery, WebSockets
Frontend: React, Next.js, JavaScript/TypeScript, Tailwind CSS, Material UI, Redux, Toolkit, Vite
AI & Data Engineering: Deep Learning, LLM (Hugging Face, OpenAI), NLP, Computer Vision, TensorFlow, PyTorch, Scikit-Learn | Kubeflow, ML flow
Database & Storage: PostgreSQL, MySQL, MongoDB, Redis, DynamoDB, Elasticsearch, TimescaleDB, ETL Pipelines
Cloud & DevOps: AWS (Lambda, S3, ECS, EKS, API Gateway, RDS), GCP, Docker, Kubernetes, Terraform, CI/CD (GitHub Actions, GitLab CI/CD, Jenkins), Kafka, Airflow, OAuth2, JWT, mTLS

EDUCATION
Master of Science in Computer Science | University of Example | 2018 - 2020 | Dubai
Bachelor of Engineering, Example Institute of Technology - 2014 - 2018 - India
"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert "Senior Full-Stack Engineer" in result["data"]["profile_summary"]
    assert "Backend & API Development" in result["data"]["skills"]
    assert "AI & Data Engineering" in result["data"]["skills"]
    assert len(result["data"]["education"]) >= 2

    # Must not truncate profile summary
    assert "mentoring engineers while driving innovation" in result["data"]["profile_summary"]


def test_extract_skills_long_first_category_splits_to_secondary():
    text = """SKILLS
Backend & API Development: Python (FastAPI, Django, Flask), Node.js, RESTful APIs, GraphQL, gRPC, Celery, WebSockets"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert "Backend & API Development" in result["data"]["skills"]
    assert "Technical Skills" in result["data"]["skills"]
    assert "Python (FastAPI, Django, Flask)" in result["data"]["skills"]["Backend & API Development"]
    assert "Celery" in result["data"]["skills"]["Technical Skills"]
    assert "WebSockets" in result["data"]["skills"]["Technical Skills"]


def test_extract_skills_pipe_with_overflow_splits_category_later():
    text = """SKILLS
AI & Data Engineering: Deep Learning, LLM (Hugging Face, OpenAI), NLP, Computer Vision, TensorFlow, PyTorch, Scikit-Learn | Kubeflow, ML flow"""
    result = FastResumeParser.parse_text(text)

    assert result["success"] is True
    assert "AI & Data Engineering" in result["data"]["skills"]
    assert "PyTorch" in result["data"]["skills"]["AI & Data Engineering"]
    assert "Kubeflow" in result["data"]["skills"]["Technical Skills"]
    assert "ML flow" in result["data"]["skills"]["Technical Skills"]
