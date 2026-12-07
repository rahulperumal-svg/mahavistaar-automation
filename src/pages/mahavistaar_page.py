from __future__ import annotations

import os
import time
import re

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from src.core.playwright_base_page import PlaywrightBasePage
from src.data.constants import authenticated_chat_url, RESPONSE_TIMEOUT_MS
from src.pages.mahavistaar_selectors import (
    INPUTS,
    SEND,
    ASSISTANT,
    USER,
    SUGGESTIONS,
    LANGUAGE,
    THEME,
    MIC,
    VIDEO,
)
from src.utils.mh_network_monitor import NetworkMonitor
from src.utils.mh_tts import PLAYBACK_PROBE


CHAT_LANGUAGES = re.compile(r"^(English|मराठी|हिंदी|भीली)$")


class MahaVistaarPage(PlaywrightBasePage):

    def __init__(self, page=None, test_instance=None):
        super().__init__(page)
        self.test_instance = test_instance
        self.network = NetworkMonitor(self.page)

    def first(self, selectors, timeout=2500, visible=True):
        last = None

        for selector in selectors:
            try:
                loc = self.page.locator(selector).first

                if visible:
                    loc.wait_for(
                        state="visible",
                        timeout=timeout
                    )
                else:
                    loc.wait_for(
                        state="attached",
                        timeout=timeout
                    )

                return loc

            except Exception as e:
                last = e

        raise last or AssertionError(
            f"No matching selector: {selectors}"
        )

    def all_text(self, selectors):
        for selector in selectors:
            try:
                loc = self.page.locator(selector)
                count = loc.count()

                if count:
                    results = []

                    for i in range(count):
                        text = loc.nth(i).inner_text().strip()

                        if text:
                            results.append(text)

                    if results:
                        return results

            except Exception:
                pass

        return []

    def navigate(self, language="English"):
        """Open MahaVistaar in the requested chat language."""

        if os.getenv("MH_CHECK_TTS") == "1":
            self.page.add_init_script(PLAYBACK_PROBE)
        if self.test_instance is not None:
            self.test_instance.report_language = {"English": "EN", "हिंदी": "HI", "मराठी": "MR"}.get(language, "")

        self.navigate_to(
            authenticated_chat_url(),
            wait_until="domcontentloaded",
            timeout=45000
        )

        question_input = self.page.locator("textarea:visible").first
        initial_option = self.page.get_by_text(language, exact=True).filter(visible=True).last
        question_input.or_(initial_option).first.wait_for(state="visible", timeout=15000)

        language_button = self.page.get_by_role("button", name=CHAT_LANGUAGES).first
        if language_button.is_visible():
            if language_button.inner_text().strip() != language:
                self.choose_language(language)
        elif not question_input.is_visible():
            initial_option.click(timeout=5000)

        self.input()

    def input(self):
        """Return the chatbot question input."""

        return self.first(
            INPUTS,
            timeout=10000
        )

    def send(self):
        """Return the Send button."""

        return self.first(
            SEND,
            timeout=3000
        )

    def suggestions(self):
        """Return visible suggestion texts."""

        return self.all_text(
            SUGGESTIONS
        )

    def wait_for_reply_suggestions(self, timeout_ms=15000) -> list[str]:
        """Read the visible suggestion cards immediately after the latest assistant reply."""
        assistant_item = self.page.locator(
            "[data-slot='message-scroller-item']:has(> [data-slot='message'][data-align='start'])"
        ).last
        suggestion_rows = assistant_item.locator(
            "xpath=following-sibling::*[@data-slot='message-scroller-item' and not(*[@data-slot='message'])]"
        )
        cards = suggestion_rows.get_by_role("button").filter(visible=True)
        try:
            cards.first.wait_for(state="visible", timeout=timeout_ms)
        except PlaywrightTimeoutError:
            return []
        return [text.strip() for text in cards.all_inner_texts() if text.strip()]

    def assistant_texts(self):
        """Return assistant response texts."""

        return self.all_text(
            ASSISTANT
        )

    def user_texts(self):
        """Return user message texts."""

        return self.all_text(
            USER
        )

    def videos(self):
        """Return available video elements."""

        for selector in VIDEO:
            try:
                loc = self.page.locator(selector)

                if loc.count():
                    return loc

            except Exception:
                pass

        return self.page.locator("video")

    def ask(self, q):
        """
        Enter a question into the chatbot and submit it.

        Returns the number of assistant messages before
        submitting the question.
        """

        self.network.reset()

        before = len(
            self.assistant_texts()
        )

        inp = self.input()

        # Enter question.
        inp.fill(q)

        # Try Send button first.
        try:
            self.send().click(
                timeout=3000
            )

        # If Send button cannot be found,
        # submit using Enter.
        except Exception:
            inp.press("Enter")

        return before

    def wait_response(
        self,
        before,
        timeout_ms=RESPONSE_TIMEOUT_MS
    ):
        """
        Wait for a new assistant response.

        The response must remain unchanged for
        two consecutive checks before it is considered complete.
        """

        deadline = (
            time.monotonic()
            + timeout_ms / 1000
        )

        last = ""
        stable = 0

        while time.monotonic() < deadline:

            texts = self.assistant_texts()

            if len(texts) > before:

                current = texts[-1]

                if current == last:
                    stable += 1
                else:
                    stable = 0
                    last = current

                if current and stable >= 2:
                    return current

            self.page.wait_for_timeout(400)

        if last:
            return last

        raise AssertionError(
            f"No assistant response within "
            f"{timeout_ms} ms"
        )

    def ask_and_get_response(
        self,
        q,
        timeout_ms=RESPONSE_TIMEOUT_MS
    ):
        """
        Ask a question and wait for the chatbot response.

        Stores the question and response on the test instance
        for reporting.
        """

        started = time.monotonic()
        response = self.wait_response(
            self.ask(q),
            timeout_ms
        )

        if self.test_instance is not None:
            self.test_instance.last_question = q
            self.test_instance.last_response = response
            self.test_instance.response_latency_sec = round(time.monotonic() - started, 2)

        return response

    def has_language_control(self):
        """Check whether language control is available."""

        try:
            self.first(
                LANGUAGE,
                timeout=2000
            )

            return True

        except Exception:
            return False

    def has_theme_control(self):
        """Check whether theme control is available."""

        try:
            self.first(
                THEME,
                timeout=1500
            )

            return True

        except Exception:
            return False

    def has_mic_control(self):
        """Check whether microphone control is available."""

        try:
            self.first(
                MIC,
                timeout=1500
            )

            return True

        except Exception:
            return False

    def choose_language(self, name):
        """Select a language from the language control."""

        language_button = self.page.get_by_role("button", name=CHAT_LANGUAGES).first
        if not language_button.is_visible():
            language_button = self.first(LANGUAGE, timeout=5000)
        language_button.click(timeout=5000)

        option_name = re.compile(re.escape(name), re.I)
        radio = self.page.locator("[data-slot='dropdown-menu-radio-item']").filter(has_text=option_name)
        option = self.page.get_by_role("option", name=option_name)
        radio.or_(option).first.click(timeout=5000)

    def click_suggestion(self, index=0):
        """Click a chatbot suggestion by index."""

        for selector in SUGGESTIONS:

            loc = self.page.locator(selector)

            if loc.count():

                loc.nth(
                    min(
                        index,
                        loc.count() - 1
                    )
                ).click()

                return

        raise AssertionError(
            "No suggestion control found"
        )
