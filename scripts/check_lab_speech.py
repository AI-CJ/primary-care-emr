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


def tab_to_first_patient(page, trace, patient, name):
    # Enter the loaded queue as a keyboard user. Let Orca catch up with the
    # page transition at the pager before measuring speech for the first row.
    search = page.get_by_role("searchbox", name="Search lab results")
    next_page = page.get_by_role("navigation", name="Lab review pages").get_by_role("button", name="Next")
    search.click()
    expect(search).to_be_focused()
    offset = trace.seek(0, 2)
    key("Tab")
    expect(next_page).to_be_focused()
    await_speech(trace, offset, ["Next"])
    offset = trace.seek(0, 2)
    key("Tab")
    expect(patient).to_be_focused()
    await_speech(trace, offset, [name])
    return offset


def check_row(page, trace):
    row = page.locator(".pending-lab-row").first
    expect(row).to_be_visible()
    patient = row.locator(".schedule-patient-link")
    name = patient.inner_text()
    dob = row.locator(".identity-dob time").inner_text()
    test = row.locator(".pending-lab-title strong").inner_text()
    review = row.get_by_role("button", name=f"Review result: {test} for {name}", exact=True)

    offset = tab_to_first_patient(page, trace, patient, name)
    for _ in range(8):
        try:
            lines = await_speech(trace, offset, [name, dob, test], timeout=1)
            break
        except AssertionError:
            key("Down")
    else:
        lines = await_speech(trace, offset, [name, dob, test])
    before_action = words(" ".join(lines)).partition("review result")[0]
    assert all(words(value) in before_action for value in (name, dob, test)), lines
    print("Orca reading the first lab row:", " | ".join(lines), flush=True)

    # Return to the chart control so Tab takes the documented path to review.
    tab_to_first_patient(page, trace, patient, name)
    offset = trace.seek(0, 2)
    key("Tab")
    expect(review).to_be_focused()
    lines = await_speech(trace, offset, ["Review result", test, name])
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
