import re
from playwright.sync_api import Playwright, sync_playwright, expect


def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("http://127.0.0.1:8000/")
    page.get_by_role("button", name="WAV-файли").set_input_files("stereo.wav")
    page.get_by_label("Кількість процесів").select_option("1")
    page.get_by_label("Фільтр").select_option("lowpass")
    page.get_by_role("button", name="Почати аналіз ↗").click()
    page.get_by_role("button", name="stereo.wav").click()
    page.get_by_text("Дані спектра").click()
    page.close()

    # ---------------------
    context.close()
    browser.close()


with sync_playwright() as playwright:
    run(playwright)
