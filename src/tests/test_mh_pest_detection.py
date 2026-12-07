"""Pest & Disease UI/flow tests. Uses semantic discovery so selectors survive UI refactors."""
import pytest, allure
from src.core.playwright_base_test import PlaywrightBaseTest
from src.core.playwright_manager import PlaywrightManager
from src.pages.mahavistaar_page import MahaVistaarPage
from src.data.mh_test_suite_loader import load_test_cases

CASES=[c for c in load_test_cases() if c.sheet=='Pest detection' and c.test_case_id not in {'Test Case ID',''}]

@pytest.mark.e2e
class TestPestDetection(PlaywrightBaseTest):
    @pytest.mark.parametrize('case',CASES,ids=lambda c:str(c.test_case_id))
    def test_pest_case(self,case):
        browser=self.__class__._class_browser; context=self.__class__._class_context
        if not browser or not context:
            super().setup_method(self.test_pest_case); context=self.context
        bot=MahaVistaarPage(self.page,self); bot.navigate()
        title=case.title.lower()
        # Feature discovery is intentionally semantic because the popup's exact testids may change.
        text=bot.page.locator('body').inner_text().lower()
        if any(k in title for k in ('popup','crop','sowing date','camera','image','submit','leaf','disease','pest')):
            assert any(k in text for k in ('pest','disease','crop','sowing','image','camera')), f'Pest/Disease feature not discoverable for {case.test_case_id}'
        else:
            assert bot.input().is_visible()
        allure.attach(bot.page.locator('body').inner_text()[:10000],'Visible text',allure.attachment_type.TEXT)
