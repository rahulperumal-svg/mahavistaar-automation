"""Test the thumbnail and click-to-play behavior of Digital Farm Videos."""

from dataclasses import replace

import allure
import pytest

from src.core.playwright_base_test import PlaywrightBaseTest
from src.data.mh_test_suite_loader import get_cases_for_sheet
from src.pages.mahavistaar_page import MahaVistaarPage
from src.utils.mh_case_utils import extract_question
from src.utils.mh_video_playback import check_reply_video


LOCALIZED_PROMPTS = {
    "Hindi query": ("हिंदी", "क्या आप कपास की खेती का डिजिटल फार्म वीडियो दिखा सकते हैं?"),
    "Marathi query": ("मराठी", "कापूस शेतीचा डिजिटल फार्म व्हिडिओ दाखवू शकता का?"),
}


def video_cases():
    for source in get_cases_for_sheet("Digital farm videos "):
        language, question = LOCALIZED_PROMPTS.get(source.title, ("English", extract_question(source)))
        if source.sub_module == "Cotton Video Retrieval" and source.test_case_id in {"7", "8", "9", "12"}:
            question = "Can you share a cotton digital farm video?"
        topic = "Other crop" if source.sub_module == "Negative" else source.sub_module
        case = replace(
            source,
            title=f"Video thumbnail and playback | {topic}",
            expected="The latest reply displays a video thumbnail, and clicking Play starts video playback.",
            automation_question=question,
        )
        yield pytest.param(case, language, id=f"{case.sheet}-{case.test_case_id}")


@pytest.mark.e2e
class TestMahaVistaarVideo(PlaywrightBaseTest):
    @pytest.mark.parametrize("case,language", list(video_cases()))
    def test_video_case(self, case, language):
        allure.dynamic.title(f"{case.test_case_id} | {case.title}")
        self.last_question = case.automation_question
        self.ai_verdict = "N/A"
        self.ai_reason = "Thumbnail and playback are checked in the browser."
        self.tts_affects_result = False
        self.service_status = "Not tested"

        bot = MahaVistaarPage(self.page, self)
        bot.navigate(language=language)
        response = bot.ask_and_get_response(case.automation_question)
        allure.attach(response, "Displayed reply", allure.attachment_type.TEXT)

        self.service_status, self.service_evidence = check_reply_video(self.page)
        allure.attach(self.service_evidence, "Video evidence", allure.attachment_type.TEXT)
        assert self.service_status == "Pass", self.service_evidence
