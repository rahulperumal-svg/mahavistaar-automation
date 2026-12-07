import re
from src.data.mh_test_suite_loader import TestCase

def extract_quotes(text):
    return [x.strip() for x in re.findall(r'["“](.*?)["”]', text or '') if x.strip()]

def extract_question(case:TestCase):
    q=extract_quotes(case.steps)
    if q: return q[0]
    m=re.search(r'(?:ask|enter|query|question)\s*[:\-]?\s*["“]?(.+?)["”]?\.?(?:\n|$)',case.steps or '',re.I)
    return m.group(1).strip() if m else case.title

def case_id(case): return f'{case.sheet}:{case.test_case_id}'
