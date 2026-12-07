"""Core MahaVistaar UI smoke checks."""
import pytest
from src.core.playwright_base_test import PlaywrightBaseTest
from src.core.playwright_manager import PlaywrightManager
from src.pages.mahavistaar_page import MahaVistaarPage

@pytest.mark.smoke
class TestMahaVistaarSmoke(PlaywrightBaseTest):
    def test_application_loads(self):
        browser = self.__class__._class_browser
        context = self.__class__._class_context
        if not browser or not context:
            super().setup_method(self.test_application_loads)
            context = self.context
        page = self.page
        bot = MahaVistaarPage(page, self)
        bot.navigate()
        assert page.title() is not None
        bot.input().wait_for(state="visible", timeout=15000)

    def test_valid_url_does_not_redirect_to_error(self):
        browser = self.__class__._class_browser
        context = self.__class__._class_context
        if not browser or not context:
            super().setup_method(self.test_valid_url_does_not_redirect_to_error)
            context = self.context
        page = self.page
        bot = MahaVistaarPage(page, self)
        bot.navigate()
        assert "error" not in page.url.lower()
