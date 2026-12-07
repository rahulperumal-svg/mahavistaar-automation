"""Check that every visible suggestion follows from the chatbot reply it accompanies."""

import json

import allure
import pytest

from src.core.playwright_base_test import PlaywrightBaseTest
from src.data.mh_test_suite_loader import TestCase
from src.pages.mahavistaar_page import MahaVistaarPage
from src.utils.ai_judge import evaluate_suggestion


LANGUAGES = {"EN": "English", "HI": "हिंदी", "MR": "मराठी"}
TOPICS = {
    "DRIP": (
        "Drip irrigation filter maintenance",
        "How should I clean the filter in a drip irrigation system?",
        "टपक सिंचाई प्रणाली का फ़िल्टर कैसे साफ़ करें?",
        "ठिबक सिंचनात फिल्टर कसा स्वच्छ करावा?",
    ),
    "SOIL": (
        "Soil sampling",
        "How should I collect a field soil sample for testing?",
        "मिट्टी की जाँच के लिए खेत से नमूना कैसे लें?",
        "माती परीक्षणासाठी शेतातून नमुना कसा घ्यावा?",
    ),
    "STORAGE": (
        "Onion storage",
        "How should I store harvested onions to reduce rotting?",
        "कटाई के बाद प्याज को सड़ने से बचाने के लिए कैसे रखें?",
        "काढणी केलेला कांदा सडू नये म्हणून कसा साठवावा?",
    ),
    "PEST": (
        "Aphid symptoms on okra",
        "What are the early signs of aphids on okra plants?",
        "भिंडी के पौधों पर माहू लगने के शुरुआती लक्षण क्या हैं?",
        "भेंडीच्या झाडावर मावा लागल्याची सुरुवातीची लक्षणे कोणती?",
    ),
    "COMPOST": (
        "Compost readiness",
        "How can I tell if farm compost is ready to apply?",
        "खेत में डालने के लिए कम्पोस्ट तैयार है या नहीं, कैसे पहचानें?",
        "कंपोस्ट खत शेतात वापरण्यास तयार आहे हे कसे ओळखावे?",
    ),
    "SOWING": (
        "Soybean seedbed preparation",
        "How should I prepare a field before sowing soybean?",
        "सोयाबीन की बुवाई से पहले खेत कैसे तैयार करें?",
        "सोयाबीन पेरणीपूर्वी शेताची तयारी कशी करावी?",
    ),
}
TOPIC_CHANGE = ("Changing the topic. ", "अब एक अलग विषय। ", "आता वेगळा विषय. ")
EXPECTED = "Each reply has at least one visible suggestion, and every card is relevant to the reply it follows."
VERDICT_ORDER = ("Fail", "Not Evaluated", "Review", "Pass")


def suggestion_cases():
    scenarios = [
        (topic, title, questions, ("", "", ""))
        for topic, (title, *questions) in TOPICS.items()
    ]
    scenarios.append((
        "TOPIC-SWITCH",
        "Switch from drip irrigation to soil sampling",
        [prefix + prompt for prefix, prompt in zip(TOPIC_CHANGE, TOPICS["SOIL"][1:], strict=True)],
        TOPICS["DRIP"][1:],
    ))
    for scenario, title, questions, first_turns in scenarios:
        for language, question, first_turn in zip(LANGUAGES, questions, first_turns, strict=True):
            case_id = f"SUG-{scenario}-{language}"
            case = TestCase(
                test_case_id=case_id, module="Suggestions", sub_module=scenario,
                title=f"{title} ({language})", pre_condition="", steps="",
                expected=EXPECTED, test_result="", comments="",
                automation_question=question, sheet="Suggestions",
            )
            yield pytest.param(case, language, first_turn, id=case_id)


@pytest.mark.e2e
class TestSuggestions(PlaywrightBaseTest):
    @pytest.mark.parametrize("case,language,first_turn", list(suggestion_cases()))
    def test_suggestions(self, case, language, first_turn):
        allure.dynamic.title(case.title)
        self.report_language = language
        self.last_question = first_turn or case.automation_question
        self.ai_verdict = "Not Evaluated"
        self.ai_reason = "No reply reached suggestion evaluation."
        self.ai_model = ""

        bot = MahaVistaarPage(self.page, self)
        bot.navigate(language=LANGUAGES[language])
        self.page.get_by_role("button", name=LANGUAGES[language], exact=True).wait_for(
            state="visible", timeout=5000
        )

        prompts = (first_turn, case.automation_question) if first_turn else (case.automation_question,)
        judgments = []
        detail = []
        for turn, prompt in enumerate(prompts, start=1):
            self.last_question = prompt
            self.last_response = ""
            if self.ai_verdict != "Fail":
                self.ai_verdict = "Not Evaluated"
            self.ai_reason = "\n".join([*detail, f"Reply {turn}: Suggestion evaluation did not complete."])
            reply = bot.ask_and_get_response(prompt)
            cards = bot.wait_for_reply_suggestions()
            displayed_replies = bot.assistant_texts()
            if displayed_replies:
                reply = displayed_replies[-1]
                self.last_response = reply
            card_results = [{"card": card, **evaluate_suggestion(reply, card)} for card in cards]
            if not card_results:
                card_results = [{
                    "card": "", "verdict": "Not Evaluated", "model": "",
                    "reason": "No visible suggestion cards appeared after this reply.",
                }]

            allure.attach(
                json.dumps({"question": prompt, "reply": reply, "cards": card_results}, ensure_ascii=False, indent=2),
                f"Suggestion relevance after reply {turn}", allure.attachment_type.JSON,
            )
            judgments.extend(card_results)
            for index, result in enumerate(card_results, start=1):
                label = f"Reply {turn}, card {index}" if result["card"] else f"Reply {turn}"
                heading = f'{label} [{result["verdict"]}] {result["card"]}'.rstrip()
                detail.append(f'{heading}\n{result["reason"]}')

            self.ai_verdict = min((result["verdict"] for result in judgments), key=VERDICT_ORDER.index)
            self.ai_reason = "\n".join(detail)
            self.ai_model = ", ".join(dict.fromkeys(result["model"] for result in judgments if result.get("model")))

        assert self.ai_verdict == "Pass", self.ai_reason
