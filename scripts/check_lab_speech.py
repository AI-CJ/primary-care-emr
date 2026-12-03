"""Check Orca's spoken output for a synthetic lab row on the local CI build."""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryFile
from time import monotonic, sleep

from playwright.sync_api import expect, sync_playwright

from scripts.check_browser_emr import TIMEOUT, URL


def words(value):
    return " ".join(re.findall(r"\w+", value.casefold()))


def key(name):
    subprocess.run(["xdotool", "key", "--clearmodifiers", name], check=True)


def await_speech(trace, offset, expected, *, timeout=12):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        trace.seek(offset)
        lines = re.findall(r"SPEECH OUTPUT: '(.*?)'(?:\s+\{|$)", trace.read(), re.M)
        spoken = words(" ".join(lines))
        if all(words(phrase) in spoken for phrase in expected):
            return lines
        sleep(0.1)
    raise AssertionError(f"Orca did not announce {expected!r}. Heard {lines!r}")


def read_focused_control(trace, offset, expected):
    # A live-region announcement can interrupt automatic focus speech. Ask Orca
    # to read the same focused control using its desktop "Where Am I" command.
    for _ in range(3):
        try:
            return await_speech(trace, offset, expected, timeout=3)
        except AssertionError:
            key("KP_Enter")
    return await_speech(trace, offset, expected)


def check_row(page, trace):
    row = page.locator(".pending-lab-row").first
    expect(row).to_be_visible()
    patient = row.locator(".schedule-patient-link")
    name = patient.inner_text()
    dob = row.locator(".identity-dob time").inner_text()
    test = row.locator(".pending-lab-title strong").inner_text()
    review = row.get_by_role("button", name=f"Review result: {test} for {name}", exact=True)

    search = page.get_by_role("searchbox", name="Search lab results")
    search.click()
    key("Tab")
    pager = page.get_by_role("navigation", name="Lab review pages")
    expect(pager.get_by_role("button", name="Next")).to_be_focused()
    offset = trace.seek(0, 2)
    key("Tab")
    expect(patient).to_be_focused()
    lines = read_focused_control(trace, offset, [name, dob, test])
    before_action = words(" ".join(lines)).partition("review result")[0]
    assert all(words(value) in before_action for value in (name, dob, test)), lines
    print("Orca reading the first lab row:", " | ".join(lines), flush=True)

    expect(patient).to_be_focused()
    offset = trace.seek(0, 2)
    key("Tab")
    expect(review).to_be_focused()
    lines = read_focused_control(trace, offset, ["Review result", test, name])
    print("Orca on the review control:", " | ".join(lines), flush=True)
    key("Return")
    confirmation = row.get_by_role("checkbox")
    expect(confirmation).to_be_visible()
    expect(confirmation).not_to_be_checked()
    expect(row.get_by_role("button", name=f"Release {test} to {name}'s portal")).to_be_disabled()


def run(log):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False, args=["--force-renderer-accessibility"])
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto(URL)
        expect(page.get_by_text("Workspace ready.", exact=True)).to_be_visible(timeout=TIMEOUT)
        page.get_by_role("button", name="Switch to staff sign-in").click()
        page.get_by_role("button", name="Sign in as Administrator").click()
        page.get_by_role("button", name="Lab results to review", exact=True).click()
        page.bring_to_front()
        # A real speech server must produce audio, even on a runner without speakers.
        with log.open(encoding="utf-8", errors="replace") as trace, TemporaryFile() as audio:
            recorder = subprocess.Popen(
                ["parec", "--device=@DEFAULT_MONITOR@", "--format=s16le", "--rate=16000",
                 "--channels=1", "--raw"], stdout=audio,
            )
            try:
                check_row(page, trace)
            finally:
                recorder.terminate()
                recorder.wait(timeout=10)
            audio.seek(0)
            assert any(audio.read()), "The speech session produced no audio on the output monitor"
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, help="Orca 46 --debug-file on a disposable desktop")
    run(parser.parse_args().log)
