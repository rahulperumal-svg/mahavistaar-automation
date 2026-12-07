"""Observe audio playback after using the latest reply's Listen control."""

import re

from playwright.sync_api import Error, Page


PLAYBACK_PROBE = """
(() => {
    let observing = false;
    let started = "";
    const buffers = [];
    const media = [];

    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function (...args) {
        if (observing) media.push(this);
        return play.apply(this, args);
    };

    const start = AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start = function (when = 0, ...args) {
        const output = start.call(this, when, ...args);
        if (observing && this.buffer?.duration > 0) {
            buffers.push([this.context, Math.max(when, this.context.currentTime)]);
        }
        return output;
    };

    if (window.speechSynthesis) {
        const speak = window.speechSynthesis.speak;
        window.speechSynthesis.speak = function (utterance) {
            if (observing) {
                utterance.addEventListener("start", () => { started = "Speech synthesis started"; }, {once: true});
            }
            return speak.call(this, utterance);
        };
    }

    window.mahavistaarTtsCheck = {
        begin() {
            started = "";
            buffers.length = 0;
            media.length = 0;
            observing = true;
        },
        result() {
            if (media.some(item => item.currentTime > 0)) return "Audio playhead advanced";
            if (buffers.some(([context, timestamp]) =>
                context.state === "running" && context.currentTime > timestamp + 0.04
            )) return "Web Audio played a nonempty speech buffer";
            return started;
        },
    };
})()
"""


def check_tts(page: Page) -> tuple[str, str]:
    """Click the most recent reply's Listen button and confirm media starts."""
    reply = page.locator("[data-slot='message'][data-align='start']").last
    listen = reply.get_by_role("button", name=re.compile(r"^(Listen|सुनें|ऐका)$", re.I))
    try:
        if not listen.is_visible():
            return "Fail", "The reply had no visible Listen control."
        page.evaluate("() => window.mahavistaarTtsCheck.begin()")
        listen.click(timeout=4000)
        playback = page.wait_for_function("() => window.mahavistaarTtsCheck.result()", timeout=10000).json_value()
        return "Pass", playback
    except Error:
        return "Fail", "Listen did not produce observable audio playback within 10 seconds."
