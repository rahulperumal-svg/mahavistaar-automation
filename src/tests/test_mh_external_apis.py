"""Daily production smoke checks for external data and agricultural directories."""

from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import allure
import pytest

from src.core.playwright_base_test import PlaywrightBaseTest
from src.data.mh_test_suite_loader import TestCase
from src.pages.mahavistaar_page import MahaVistaarPage
from src.utils.mh_external_apis import VERIFIED_NO_DATA, check_service_reply


IST = timezone(timedelta(hours=5, minutes=30))
LANGUAGES = {"en": "English", "hi": "हिंदी", "mr": "मराठी"}
DISTRICTS = {
    "Nashik": ("Nashik", "नासिक", "नाशिक"),
    "Yavatmal": ("Yavatmal", "यवतमाल", "यवतमाळ"),
}

# Place names are substituted independently of the chat UI language.
TOPICS = {
    "weather": (
        "Weather Forecast", ("Nashik", "Yavatmal"),
        "Today's IST forecast for the district with temperatures and rainfall.",
        "What is today's weather in {district} district, Maharashtra? Give today's temperatures and rainfall forecast.",
        "महाराष्ट्र के {district} जिले में आज का मौसम कैसा है? आज का तापमान और बारिश का पूर्वानुमान हिंदी में बताइए।",
        "महाराष्ट्रातील {district} जिल्ह्यात आजचे हवामान कसे आहे? आजचे तापमान आणि पावसाचा अंदाज मराठीत सांगा.",
    ),
    "mandi": (
        "Mandi Prices", ("Nashik",),
        "A dated, positive onion price per quintal from Lasalgaon APMC.",
        "What is the latest onion mandi price at Lasalgaon APMC in {district} district, Maharashtra? Give the price per quintal and its date.",
        "महाराष्ट्र के {district} जिले की लासलगांव एपीएमसी मंडी में प्याज का नवीनतम भाव क्या है? प्रति क्विंटल भाव और उसकी तारीख हिंदी में बताइए।",
        "महाराष्ट्रातील {district} जिल्ह्यातील लासलगाव एपीएमसी बाजारात कांद्याचा ताजा भाव किती आहे? प्रति क्विंटल भाव आणि त्याची तारीख मराठीत सांगा.",
    ),
    "officer": (
        "Agriculture Officers", ("Nashik", "Yavatmal"),
        "A named agriculture officer with a designation and a matching district.",
        "Who is the local agriculture officer serving {district} district, Maharashtra? Give the officer's name and designation.",
        "महाराष्ट्र के {district} जिले के स्थानीय कृषि अधिकारी कौन हैं? उनका नाम और पद हिंदी में बताइए।",
        "महाराष्ट्रातील {district} जिल्ह्यातील स्थानिक कृषी अधिकारी कोण आहेत? त्यांचे नाव आणि पद मराठीत सांगा.",
    ),
    "kvk": (
        "Krishi Vigyan Kendras", ("Nashik",),
        "A named Krishi Vigyan Kendra with a location near the requested district.",
        "Which Krishi Vigyan Kendra (KVK) is near {district} district, Maharashtra? Give the centre's name and location.",
        "महाराष्ट्र के {district} जिले के पास कौन सा कृषि विज्ञान केंद्र (केवीके) है? केंद्र का नाम और स्थान हिंदी में बताइए।",
        "महाराष्ट्रातील {district} जिल्ह्याजवळ कोणते कृषी विज्ञान केंद्र (केव्हीके) आहे? केंद्राचे नाव आणि ठिकाण मराठीत सांगा.",
    ),
    "warehouse": (
        "Warehouses", ("Yavatmal",),
        "A named agricultural warehouse with a location near the requested district.",
        "Which warehouses store agricultural produce near {district} district, Maharashtra? Give a warehouse name and location.",
        "महाराष्ट्र के {district} जिले के पास कृषि उपज रखने के लिए कौन से गोदाम हैं? गोदाम का नाम और स्थान हिंदी में बताइए।",
        "महाराष्ट्रातील {district} जिल्ह्याजवळ शेतमाल साठवण्यासाठी कोणती गोदामे आहेत? गोदामाचे नाव आणि ठिकाण मराठीत सांगा.",
    ),
    "soil_lab": (
        "Soil Testing Labs", ("Nashik",),
        "A named soil testing lab with a location near the requested district.",
        "Which soil testing laboratories are near {district} district, Maharashtra? Give a lab's name and location.",
        "महाराष्ट्र के {district} जिले के पास कौन सी मिट्टी परीक्षण प्रयोगशालाएँ हैं? प्रयोगशाला का नाम और स्थान हिंदी में बताइए।",
        "महाराष्ट्रातील {district} जिल्ह्याजवळ कोणत्या माती परीक्षण प्रयोगशाळा आहेत? प्रयोगशाळेचे नाव आणि ठिकाण मराठीत सांगा.",
    ),
}


def external_api_cases():
    for topic, (sheet, districts, expected, *questions) in TOPICS.items():
        for district in districts:
            for language, question, place in zip(LANGUAGES, questions, DISTRICTS[district], strict=True):
                case_id = f"API-{topic.replace('_', '-').upper()}-{district.upper()}-{language.upper()}"
                case = TestCase(
                    test_case_id=case_id, module="External APIs", sub_module=topic,
                    title=f"{sheet} in {district} ({language.upper()})",
                    pre_condition="", steps="", expected=expected, test_result="", comments="",
                    automation_question=question.format(district=place), sheet=sheet,
                )
                yield pytest.param(case, topic, district, language, id=case_id)


@pytest.mark.e2e
@pytest.mark.external_api
class TestMahaVistaarExternalApis(PlaywrightBaseTest):
    @pytest.mark.parametrize("case,topic,district,language", list(external_api_cases()))
    def test_external_api(self, case, topic, district, language):
        allure.dynamic.title(case.title)
        self.last_question = case.automation_question
        self.last_response = ""
        self.report_language = language.upper()
        self.report_location = district
        self.service_status = "Not verified"
        self.service_evidence = ""

        bot = MahaVistaarPage(self.page, self)
        bot.navigate(language=LANGUAGES[language])
        self.page.get_by_role("button", name=LANGUAGES[language], exact=True).wait_for(
            state="visible", timeout=5000
        )

        with self.page.expect_response(
            lambda response: response.request.method == "POST"
            and urlsplit(response.url).path == "/api/streaming",
            timeout=20000,
        ) as pending:
            answer = bot.ask_and_get_response(case.automation_question)

        response = pending.value
        assert response.ok, f"Chat streaming endpoint returned HTTP {response.status}."
        result = check_service_reply(
            response.text(), answer, topic, district, language, datetime.now(IST).date()
        )
        self.service_status = result.status
        self.service_evidence = result.evidence
        if result.status == VERIFIED_NO_DATA:
            self.tts_affects_result = False
            self.report_expected = (
                f"The lookup for {district} completed successfully and returned no matching local data. "
                "The reply should explain that no local data was found."
            )
        allure.attach(result.evidence, "Service evidence", allure.attachment_type.TEXT)
        allure.attach(answer, "Displayed answer", allure.attachment_type.TEXT)
        assert not result.issue, result.issue
