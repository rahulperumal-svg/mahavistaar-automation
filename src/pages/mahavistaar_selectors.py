"""Selectors for MahaVistaar. Prefer accessibility attributes/text over CSS classes."""
INPUTS = [
    "textarea[placeholder*='question' i], textarea[placeholder*='प्रश्न']",
    "textarea",
]
SEND = [
    "button[aria-label*='send' i], button[aria-label='पाठवा'], button[aria-label='भेजें']",
    "button[data-testid*='send' i]",
    "button[type='submit']", "button:has-text('Send')",
]
ASSISTANT = [
    "[data-slot='message'][data-align='start']:has(button:is([aria-label='Copy'], [aria-label='कॉपी'])) [data-slot='message-content']",
    "[data-testid*='assistant' i]", "[data-role='assistant-message']",
    "[data-message-role='assistant']", "article:has-text('Listen')",
    "div[class*='assistant' i]",
]
USER = [
    "[data-slot='message'][data-align='end'] [data-slot='message-content']",
    "[data-testid*='user' i]", "[data-role='user-message']", "[data-message-role='user']",
]
SUGGESTIONS = [
    "[data-testid*='suggest' i]", "button:has-text('What is')", "button:has-text('How')",
    "button:has-text('Can I')", "[class*='suggestion' i]", "[class*='suggested' i]"
]
LANGUAGE = ["button:has-text('English')", "[aria-label*='language' i]", "[data-testid*='language' i]"]
THEME = ["[aria-label*='theme' i]", "button[data-testid*='theme' i]", "button:has-text('Dark')", "button:has-text('Light')"]
MIC = ["[aria-label*='microphone' i]", "[aria-label*='voice' i]", "button[data-testid*='mic' i]"]
VIDEO = ["video", "iframe[src*='youtube' i]", "a[href*='youtube' i]", "a[href*='youtu.be' i]"]
