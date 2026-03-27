from app.utils.resume_parser_fast import FastResumeParser
text = '''SKILLS
Backend & API Development: Python (FastAPI, Django, Flask), Node.js, RESTful APIs, GraphQL, gRPC, Celery, WebSockets'''
res = FastResumeParser.parse_text(text)
print(res['data']['skills'])
