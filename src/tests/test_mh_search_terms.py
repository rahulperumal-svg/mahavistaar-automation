"""Glossary/search_terms regression tests."""
import pytest, allure
from src.core.playwright_base_test import PlaywrightBaseTest
from src.core.playwright_manager import PlaywrightManager
from src.pages.mahavistaar_page import MahaVistaarPage
from src.data.mh_test_suite_loader import load_test_cases
from src.utils.mh_case_utils import extract_question

CASES=[c for c in load_test_cases() if 'Glosaary' in c.sheet]
@pytest.mark.e2e
class TestSearchTerms(PlaywrightBaseTest):
    @pytest.mark.parametrize('case',CASES,ids=lambda c:c.test_case_id)
    def test_search_terms(self,case):
        browser=self.__class__._class_browser; context=self.__class__._class_context
        if not browser or not context:
            super().setup_method(self.test_search_terms); context=self.context
        bot=MahaVistaarPage(self.page,self); bot.navigate()
        q=extract_question(case); response=bot.ask_and_get_response(q)
        trace=bot.network.contains('search_terms','search-terms','glossary')
        allure.attach(response,'Response',allure.attachment_type.TEXT)
        allure.attach(str(bot.network.dump()),'Trace',allure.attachment_type.TEXT)
        # A successful glossary response should either expose the tool trace or explain the requested term.
        assert trace or q.lower() in response.lower() or any(w.lower() in response.lower() for w in q.split() if len(w)>5), f'No search_terms trace or term-specific response for {case.test_case_id}'
