"""Verify the visible thumbnail and playback in the latest chatbot reply."""

from playwright.sync_api import Error, Page


EMBEDDED_VIDEO = "iframe:is([src*='youtube.com/embed/'], [src*='youtube-nocookie.com/embed/'])"
THUMBNAIL = ".ytmVideoCoverThumbnail, .ytp-cued-thumbnail-overlay-image"
PLAY_BUTTON = ".ytmCuedOverlayPlayButton, .ytp-large-play-button"
THUMBNAIL_SOURCE = """
selector => {
    for (const cover of document.querySelectorAll(selector)) {
        const style = getComputedStyle(cover);
        const {width, height} = cover.getBoundingClientRect();
        if (width > 0 && height > 0 && style.visibility === 'visible'
            && style.backgroundImage.startsWith('url(')) {
            return style.backgroundImage.slice(4, -1).replace(/^["']|["']$/g, '');
        }
    }
}
"""
IMAGE_LOADED = """
async url => {
    const image = new Image();
    image.src = url;
    return Promise.race([
        image.decode().then(() => image.naturalWidth > 0, () => false),
        new Promise(resolve => setTimeout(() => resolve(false), 5000)),
    ]);
}
"""
ADVANCED_PLAYBACK = """
start => {
    const video = document.querySelector('video');
    const elapsed = video ? video.currentTime - start : 0;
    if (elapsed > 0.25 && !video.paused && !video.seeking && video.videoWidth > 0 && video.readyState >= 2) {
        video.pause();
        return elapsed;
    }
}
"""


def check_reply_video(page: Page) -> tuple[str, str]:
    """Click the thumbnail's Play control and require moving video playback."""
    reply = page.locator("[data-slot='message'][data-align='start']").last
    iframe = reply.locator(EMBEDDED_VIDEO).filter(visible=True).first
    failure = "The latest reply did not contain a visible embedded video."
    try:
        iframe.wait_for(state="visible", timeout=12000)
        failure = "The embedded player did not display a usable thumbnail and Play control."
        frame = iframe.element_handle().content_frame()
        if frame is None:
            return "Fail", failure
        play = frame.locator(PLAY_BUTTON).filter(visible=True).first
        play.wait_for(state="visible", timeout=15000)
        source = frame.wait_for_function(THUMBNAIL_SOURCE, arg=THUMBNAIL, timeout=8000).json_value()
        if not frame.evaluate(IMAGE_LOADED, source):
            return "Fail", "The video thumbnail image did not load."

        start = frame.evaluate("() => document.querySelector('video')?.currentTime || 0")
        failure = "Clicking Play on the thumbnail did not advance the video within 20 seconds."
        play.click(timeout=5000)
        progress = frame.wait_for_function(ADVANCED_PLAYBACK, arg=start, timeout=20000).json_value()
    except Error:
        return "Fail", failure

    return "Pass", f"Visible thumbnail loaded and the video advanced {progress:.2f} seconds after clicking Play."
