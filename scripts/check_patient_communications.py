"""Exercise the patient handoff using only the fictional in-browser accounts."""
from pathlib import Path

from playwright.sync_api import expect


from scripts.check_workspace_navigation import open_portal_destination, open_staff_destination


def verify_patient_communications(page):
    original_viewport = page.viewport_size
    conversation = page.get_by_role("article", name="Open conversation")
    subjects = {"provider": "Follow-up visit question", "billing": "Question about my last receipt"}
    replies = {"provider": "Please bring your readings to your next visit.",
               "billing": "Your itemized receipt is available under Billing."}
    title = "Outside therapy record for review"
    review_note = "Your therapy summary has been added to your chart."
    pdf = (Path(__file__).resolve().parents[1] / "backend/data/demo-therapy-summary.pdf").read_bytes()

    def click(label, within=page):
        within.get_by_role("button", name=label, exact=True).click()

    def check_phone_layout():
        page.set_viewport_size({"width": 320, "height": 800})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.set_viewport_size(original_viewport)

    open_portal_destination(page, "Messages")
    contacts = page.get_by_role("region", name="Practice contact information")
    for address in ["admin@primarycare.example", "billing@primarycare.example"]:
        expect(contacts.get_by_role("link", name=address)).to_have_attribute("href", "mailto:" + address)
    for label, number in [("(828) 555-0142", "+18285550142"), ("(828) 555-0168", "+18285550168")]:
        expect(contacts.get_by_role("link", name=label)).to_have_attribute("href", "tel:" + number)
    for team, subject in subjects.items():
        click("New message")
        expect(page.get_by_label("Send to")).to_be_focused()
        page.get_by_label("Send to").select_option(team)
        page.get_by_label("Subject", exact=True).fill(subject)
        page.get_by_label("Your message").fill(subject + " from Jordan.")
        click("Send message")
        expect(conversation.get_by_role("heading", name=subject)).to_be_focused()
        expect(conversation.get_by_text(subject + " from Jordan.")).to_be_visible()
        check_phone_layout()
    open_portal_destination(page, "Documents")
    click("Upload a record")
    page.get_by_label("Record title").fill(title)
    page.get_by_label("Previous provider or facility").fill("Fictional therapy practice")
    page.get_by_label("Fictional file").set_input_files({"name": "verification.pdf", "mimeType": "application/pdf", "buffer": pdf})
    open_portal_destination(page, "Messages")
    open_portal_destination(page, "Documents")
    expect(page.get_by_label("Record title")).to_have_value(title)
    expect(page.get_by_label("Fictional file")).to_have_value("C:\\fakepath\\verification.pdf")
    check_phone_layout()
    click("Submit record")
    record = page.locator(".document-list li").filter(has_text=title)
    expect(record.locator("summary")).to_contain_text("Awaiting review")

    click("Sign out")
    click("Switch to staff sign-in")
    for team, role in [("provider", "Clinician"), ("billing", "Administrator")]:
        click("Sign in as " + role)
        open_staff_destination(page, "Patient messages")
        if team == "billing":
            page.get_by_label("Mailbox").select_option("billing")
        rows = page.locator(".comm-list button")
        rows.filter(has_text=subjects[team]).click()
        expect(conversation.get_by_text(subjects[team] + " from Jordan.")).to_be_visible()
        page.get_by_label("Your reply").fill(replies[team])
        click("Send reply")
        expect(conversation.get_by_text(replies[team])).to_be_visible()
        expect(page.get_by_text("Reply sent.", exact=True)).to_be_focused()
        if team == "provider":
            click("Sign out")

    open_staff_destination(page, "Submitted records")
    row = page.locator(".intake-row").filter(has_text=title)
    row.locator("summary").click()
    with page.expect_download() as receipt:
        click("Download original file", row)
    assert receipt.value.suggested_filename == "verification.pdf"
    assert receipt.value.path().read_bytes() == pdf
    row.get_by_role("button", name="Open chart documents for Jordan Lee").click()
    filed_record = page.locator(".document-list details[open]").filter(has_text=title)
    expect(filed_record.locator("summary")).to_be_focused()
    filed_record.get_by_label("Note to patient").fill(review_note)
    click("Save review", filed_record)
    expect(page.get_by_text("Review saved.", exact=True)).to_be_visible()
    open_staff_destination(page, "Submitted records")
    expect(row).to_have_count(0)
    click("Sign out")
    click("Switch to patient sign-in")
    click("Sign in as Jordan Lee")
    open_portal_destination(page, "Messages")
    for team, subject in subjects.items():
        page.locator(".comm-list button").filter(has_text=subject).click()
        expect(conversation.get_by_text(replies[team])).to_be_visible()
        click("← Back to conversations")
        expect(page.locator(".comm-list button").filter(has_text=subject)).to_be_focused()
    open_portal_destination(page, "Documents")
    page.get_by_role("searchbox", name="Search documents").fill(title)
    expect(record.locator("summary")).to_contain_text("Filed in chart")
    record.locator("summary").click()
    expect(record.get_by_text(review_note)).to_be_visible()
    print("Patient contacts, routed replies, original file download and filing decision verified.")
