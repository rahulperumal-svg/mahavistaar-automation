"""
MahaVistaar Chatbot Regression Tests

Flow:

Excel Test Case
      ↓
Question
      ↓
Expected Answer
      ↓
Playwright
      ↓
MahaVistaar Chatbot
      ↓
Actual Chatbot Response
      ↓
AI Judge
      ↓
PASS / FAIL
"""

import pytest
import allure
from loguru import logger

from src.core.playwright_base_test import PlaywrightBaseTest
from src.pages.mahavistaar_page import MahaVistaarPage

from src.data.mh_test_suite_loader import load_test_cases
from src.utils.mh_case_utils import extract_question
from src.utils.mh_assertions import response_is_valid
from src.utils.ai_judge import evaluate


# ============================================================
# LOAD ALL EXCEL TEST CASES
# ============================================================

CASES = load_test_cases()


# ============================================================
# CHATBOT TEST SHEETS
# ============================================================

FAQ_SHEETS = {
    "FAQ Questions",
    "FAQ Video",
}


# ============================================================
# SELECT CHATBOT TEST CASES
# ============================================================

CHAT_CASES = [
    case
    for case in CASES
    if case.sheet in FAQ_SHEETS
]


# ============================================================
# DEBUG INFORMATION
# ============================================================

logger.info(
    f"Total Excel cases loaded: {len(CASES)}"
)

logger.info(
    f"Chatbot cases selected: {len(CHAT_CASES)}"
)


# ============================================================
# TEST CLASS
# ============================================================

@pytest.mark.e2e
@pytest.mark.regression
class TestMahaVistaarChatbot(PlaywrightBaseTest):

    # ========================================================
    # CHATBOT TEST
    # ========================================================

    @pytest.mark.parametrize(
        "case",
        CHAT_CASES,
        ids=lambda case: (
            f"{case.sheet}-{case.test_case_id}"
        )
    )
    def test_chatbot_case(self, case):

        # ====================================================
        # ALLURE TEST INFORMATION
        # ====================================================

        allure.dynamic.title(
            f"{case.test_case_id} | {case.title}"
        )

        allure.dynamic.feature(
            case.module or case.sheet
        )

        # ====================================================
        # GET QUESTION FROM EXCEL
        # ====================================================

        question = extract_question(case)

        if not question:

            pytest.fail(
                f"No question found for "
                f"{case.test_case_id}"
            )

        question = str(question).strip()

        # ====================================================
        # GET EXPECTED ANSWER FROM EXCEL
        # ====================================================

        expected = ""

        if case.expected:

            expected = str(
                case.expected
            ).strip()

        if not expected:

            pytest.fail(
                f"Expected answer is missing for "
                f"{case.test_case_id}"
            )

        # ====================================================
        # PRINT TEST DETAILS
        # ====================================================

        print(
            "\n"
            + "=" * 90
            + "\n"
            + f"TEST CASE : {case.test_case_id}\n"
            + f"SHEET     : {case.sheet}\n"
            + f"TITLE     : {case.title}\n"
            + f"QUESTION  : {question}\n"
            + f"EXPECTED  : {expected}\n"
            + "=" * 90,
            flush=True
        )

        # ====================================================
        # VERIFY PLAYWRIGHT PAGE
        #
        # PlaywrightBaseTest.setup_method() is responsible
        # for creating self.page.
        # ====================================================

        if not hasattr(self, "page"):

            pytest.fail(
                "Playwright page was not created by "
                "PlaywrightBaseTest.setup_method()."
            )

        if self.page is None:

            pytest.fail(
                "Playwright page is None."
            )

        # ====================================================
        # CREATE MAHAVISTAAR PAGE OBJECT
        # ====================================================

        bot = MahaVistaarPage(
            self.page,
            self
        )

        # ====================================================
        # OPEN MAHAVISTAAR
        # ====================================================

        with allure.step(
            "Open MahaVistaar chatbot"
        ):

            print(
                "\nOpening MahaVistaar...",
                flush=True
            )

            bot.navigate()

        # ====================================================
        # SEND QUESTION
        # ====================================================

        with allure.step(
            f"Send question: {question}"
        ):

            print(
                "\n"
                + "-" * 90
                + "\n"
                + "QUESTION SENT:"
                + "\n"
                + question
                + "\n"
                + "-" * 90,
                flush=True
            )

            response = bot.ask_and_get_response(
                question
            )

        # ====================================================
        # VALIDATE RESPONSE EXISTS
        # ====================================================

        if response is None:

            pytest.fail(
                f"No chatbot response received for "
                f"{case.test_case_id}"
            )

        response = str(
            response
        ).strip()

        if not response:

            pytest.fail(
                f"Empty chatbot response received for "
                f"{case.test_case_id}"
            )

        # ====================================================
        # PRINT ACTUAL RESPONSE
        # ====================================================

        print(
            "\n"
            + "=" * 90
            + "\n"
            + "ACTUAL CHATBOT RESPONSE:"
            + "\n"
            + response
            + "\n"
            + "=" * 90,
            flush=True
        )

        # ====================================================
        # ATTACH RESPONSE TO ALLURE
        # ====================================================

        allure.attach(
            response,
            "Chatbot Response",
            allure.attachment_type.TEXT
        )

        # ====================================================
        # BASIC RESPONSE VALIDATION
        # ====================================================

        response_is_valid(
            question,
            response
        )

        # ====================================================
        # AI JUDGE
        # ====================================================

        print(
            "\n"
            + "=" * 90
            + "\n"
            + "AI JUDGE"
            + "\n"
            + "Evaluating:"
            + "\n"
            + "QUESTION"
            + "\n"
            + "EXPECTED ANSWER"
            + "\n"
            + "ACTUAL CHATBOT RESPONSE"
            + "\n"
            + "=" * 90,
            flush=True
        )

        with allure.step(
            "Evaluate chatbot response using the configured judge"
        ):

            judge = evaluate(
                question=question,
                response=response,
                expected=expected
            )

        # ====================================================
        # GET AI VERDICT
        # ====================================================

        verdict = str(
            judge.get(
                "verdict",
                "Not Evaluated"
            )
        ).strip()

        reason = str(
            judge.get(
                "reason",
                "No reason returned."
            )
        ).strip()
        model = judge.get("model") or "Unavailable"
        self.ai_verdict = verdict
        self.ai_reason = reason
        self.ai_model = model

        # ====================================================
        # PRINT AI RESULT
        # ====================================================

        print(
            "\n"
            + "=" * 90
            + "\n"
            + "AI JUDGE RESULT"
            + "\n"
            + f"MODEL   : {model}"
            + "\n"
            + f"VERDICT : {verdict}"
            + "\n"
            + f"REASON  : {reason}"
            + "\n"
            + "=" * 90,
            flush=True
        )

        # ====================================================
        # ATTACH AI RESULT TO ALLURE
        # ====================================================

        allure.attach(
            (
                f"QUESTION:\n"
                f"{question}\n\n"
                f"EXPECTED ANSWER:\n"
                f"{expected}\n\n"
                f"ACTUAL RESPONSE:\n"
                f"{response}\n\n"
                f"AI MODEL:\n"
                f"{model}\n\n"
                f"AI VERDICT:\n"
                f"{verdict}\n\n"
                f"AI REASON:\n"
                f"{reason}"
            ),
            "AI Judge Evaluation",
            allure.attachment_type.TEXT
        )

        # ====================================================
        # ONLY "Pass" IS A SUCCESS
        #
        # Fail / Review / Not Evaluated
        # must fail the test.
        # ====================================================

        if verdict != "Pass":

            pytest.fail(
                "\n"
                "AI JUDGE FAILED\n\n"
                f"Test Case : {case.test_case_id}\n"
                f"Question  : {question}\n"
                f"Expected  : {expected}\n"
                f"Response  : {response}\n"
                f"Model     : {model}\n"
                f"Verdict   : {verdict}\n"
                f"Reason    : {reason}"
            )

        # ====================================================
        # SUCCESS
        # ====================================================

        print(
            "\n"
            + "=" * 90
            + "\n"
            + f"PASS: {case.test_case_id}"
            + "\n"
            + "The chatbot response was accepted by "
              "the QA judge."
            + "\n"
            + "=" * 90,
            flush=True
        )
