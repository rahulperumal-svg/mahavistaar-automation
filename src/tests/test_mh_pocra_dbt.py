"""POCRA DBT conversational flow regression suite."""
import pytest, allure, re
from src.core.playwright_base_test import PlaywrightBaseTest
from src.core.playwright_manager import PlaywrightManager
from src.pages.mahavistaar_page import MahaVistaarPage
from src.data.mh_test_suite_loader import load_test_cases
from src.utils.mh_case_utils import extract_question

SHEET='Pocra DBT'; CASES=[c for c in load_test_cases() if c.sheet==SHEET]

def q_from_case(c):
    qs=re.findall(r'["“](.*?)["”]',c.steps or '')
    return qs[0] if qs else extract_question(c)

@pytest.mark.e2e
class TestPocraDBT(PlaywrightBaseTest):
    @pytest.mark.parametrize('case',CASES,ids=lambda c:str(c.test_case_id))
    def test_dbt_case(self,case):
        browser=self.__class__._class_browser; context=self.__class__._class_context
        if not browser or not context:
            super().setup_method(self.test_dbt_case); context=self.context
        bot=MahaVistaarPage(self.page,self); bot.navigate()
        q=q_from_case(case); response=bot.ask_and_get_response(q)
        allure.dynamic.title(f'{case.test_case_id} | {case.title}')
        allure.attach(response,'Response',allure.attachment_type.TEXT)
        assert response.strip()
        if 'yes' in (case.steps or '').lower() and ('all application' in case.title.lower() or 'affirmative' in case.title.lower()):
            follow=bot.ask_and_get_response('Yes')
            assert follow.strip()
