from pypdf import PdfWriter
from app.utils.resume_parser_fast import FastResumeParser
from pathlib import Path

p = Path('tmp_res_test_blank.pdf')
writer = PdfWriter()
writer.add_blank_page(width=72, height=72)
with p.open('wb') as f:
    writer.write(f)

print('created', p.exists())
print(FastResumeParser.extract_from_pdf(str(p)))
