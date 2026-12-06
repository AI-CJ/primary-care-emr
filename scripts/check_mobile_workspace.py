"""Walk each role's real phone navigation and verify the six patient identities."""
import argparse
import json
import re
from pathlib import Path
from datetime import date, timedelta

from playwright.sync_api import expect, sync_playwright

from scripts.check_browser_emr import run as verify_clinical_workspace
from scripts.check_published_workspace import LOCAL_URL, PUBLIC_URL, verify_revision, verify_workspace
from scripts.check_workspace_navigation import PATIENT_HOME_SECTIONS, open_billing_view


def exercise_chart_transactions(page, capture):
    chart = page.get_by_role("navigation", name="Patient chart sections")

    def tap(name, scope=page):
        scope.get_by_role("button", name=name, exact=True).tap()

    chart.get_by_role("combobox", name="Chart section", exact=True).select_option(label="Appointments")
    appointments = page.get_by_role("region", name="Appointments", exact=True)
    tap("+ Schedule Appointment", appointments)
    reason = "Mobile scheduling follow-up"
    future = date.today() + timedelta(days=45)
    appointments.get_by_label("Appointment date *").fill(future.isoformat())
    appointments.get_by_label("Start time (clinic local) *").fill("10:15")
    appointments.get_by_label("Reason for visit *").fill(reason)
    capture("Schedule appointment form", appointments.locator("form"))
    tap("Schedule Appointment", appointments)
    visit = appointments.locator(".appointment-row").filter(has_text=reason)
    visit.get_by_role("button", name=re.compile("^Edit appointment")).tap()
    appointments.get_by_label("Start time (clinic local) *").fill("10:45")
    tap("Save Changes", appointments)
    expect(visit).to_contain_text("10:45")
    page.once("dialog", lambda dialog: dialog.accept())
    visit.get_by_role("button", name=re.compile("^Cancel appointment")).tap()
    expect(visit).to_contain_text("Cancelled", ignore_case=True)
    today = appointments.locator(".appointment-row").filter(has_text="Blood pressure follow-up")
    page.once("dialog", lambda dialog: dialog.accept())
    today.get_by_role("button", name=re.compile("^Check in appointment")).tap()
    expect(today).to_contain_text("Checked in", ignore_case=True)
    page.once("dialog", lambda dialog: dialog.accept())
    today.get_by_role("button", name=re.compile("^Complete appointment")).tap()
    expect(today).to_contain_text("Completed", ignore_case=True)
    tap("View status history", today)
    expect(today).to_contain_text("Checked in", ignore_case=True)

    chart.get_by_role("combobox", name="Chart section", exact=True).select_option(label="Care plan")
    title = "Bring the home readings to the follow-up"
    tap("+ Add Goal")
    page.get_by_label("Goal *", exact=True).fill(title)
    tap("Save Goal")
    goal = page.locator(".care-goal-row").filter(has_text=title)
    tap("View Progress", goal)
    goal.get_by_label("New progress note *").fill("Patient brought the written readings.")
    tap("Add Progress Update", goal)
    expect(goal.get_by_text("Patient brought the written readings.", exact=True)).to_be_visible()
    expect(goal.get_by_label("New progress note *")).to_have_value("")
    chart.get_by_role("combobox", name="Chart section", exact=True).select_option(label="Visit notes")
    expect(page.locator(".chart-section-heading h2")).to_have_text("Visit notes")
    chart.get_by_role("combobox", name="Chart section", exact=True).select_option(label="Care plan")
    task_name = "Review the home log"
    tap("+ Add Task")
    page.get_by_label("Task *", exact=True).fill(task_name)
    page.get_by_label("Care goal (optional)").select_option(label=title)
    tap("Save Task")
    task = page.locator(".follow-up-task-row").filter(has_text=task_name)
    tap("Change due date for task: " + task_name, task)
    task.get_by_label("New due date (optional)").fill(future.isoformat())
    task.get_by_label("Reason for change *").fill("Moved to the next scheduled review.")
    tap("Save Due Date", task)
    expect(task).to_contain_text(future.isoformat())
    tap("Complete task: " + task_name, task)
    task.get_by_label("Completion note *").fill("Reviewed the readings with the patient.")
    tap("Complete Task", task)
    expect(task).to_contain_text("Reviewed the readings with the patient.")
    tap("Complete goal: " + title, goal)
    goal.get_by_label("Outcome *").fill("Readings reviewed at follow-up.")
    tap("Complete Goal", goal)
    expect(goal.locator(".care-goal-status")).to_have_text("Completed")
    expect(goal.locator(".care-goal-notes")).to_contain_text("Readings reviewed at follow-up.")

    chart.get_by_role("combobox", name="Chart section", exact=True).select_option(label="Visit notes")
    note = page.locator(".encounter-row").filter(has_text="Annual physical").first
    note.get_by_text("View note", exact=True).tap()
    referrals = note.get_by_role("region", name="Visit referrals")
    referral = referrals.locator(".encounter-referral-row").filter(has_text="Nutrition counseling")
    tap("Record Follow-up", referral)
    day = referral.get_by_label("Date specialist was seen *")
    day.fill(day.get_attribute("max"))
    referral.get_by_label("Specialist follow-up summary *").fill("Consultation letter reviewed with the patient.")
    page.once("dialog", lambda dialog: dialog.accept())
    tap("Save Follow-up", referral)
    expect(referral.locator(".encounter-meta").first).to_contain_text("Completed")
    expect(referral).to_contain_text("Consultation letter reviewed with the patient.")
    print("Phone chart transactions passed for appointments, linked care tasks, goal progress and specialist follow-up.", flush=True)


def tour(url, width, screenshots=None, *, engine="chromium"):
    patients = json.loads((Path(__file__).resolve().parents[1] / "backend/data/demo-patients.json").read_text())
    if screenshots:
        screenshots.mkdir(parents=True, exist_ok=True)
    seen = []
    with sync_playwright() as playwright:
        browser = getattr(playwright, engine).launch()
        page = browser.new_page(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
        page.set_default_timeout(15_000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url, wait_until="domcontentloaded")
        expect(page.get_by_text("Workspace ready.", exact=True)).to_be_visible(timeout=120_000)

        def button(name, scope=page):
            return scope.get_by_role("button", name=name, exact=True)

        def capture(label, anchor=None):
            expect(page.locator("main:visible")).to_have_count(1)
            loading = page.locator("main:visible").get_by_text(re.compile(r"^(?:Loading|Searching|Calculating)(?:\s[^\n]*|…|\.\.\.)$"))
            expect(loading.filter(visible=True)).to_have_count(0, timeout=30_000)
            expect(page.locator('main [role="alert"]:visible')).to_have_count(0)
            # On mobile innerWidth can grow when content overflows the layout.
            size = page.evaluate("document.documentElement.scrollWidth")
            assert size <= width + 1, f"{label}: page is {size}px wide on a {width}px phone"
            if screenshots:
                if anchor is not None:
                    anchor.first.evaluate("e => e.scrollIntoView({block:'start'})")
                else:
                    page.evaluate("window.scrollTo(0,0)")
                filename = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
                page.screenshot(path=screenshots / (filename + ".png"), animations="disabled")
            seen.append(label)

        choices = page.get_by_role("group", name="Available accounts")
        expect(choices.get_by_role("button")).to_have_count(6)
        capture("Patient sign in")
        for patient in patients:
            choice = button("Sign in as " + patient["name"], choices)
            expect(choice).to_have_accessible_description(f"DOB {patient['date_of_birth']} · Chart #{patient['chart']}")
            assert choice.bounding_box()["height"] >= 44
            choice.tap()
            expect(page.locator(".session-account strong")).to_have_text(patient["name"])
            dob = page.locator(".session-account time").get_attribute("datetime")
            assert dob == patient["date_of_birth"]
            expect(page.locator(".session-account time")).to_have_count(1)
            if patient == patients[0]:
                page.evaluate("scrollTo(0, 0)")
                expect(page.locator(".portal-next-visit time").first).to_be_in_viewport(ratio=1)
                expect(page.locator(".next-visit-action")).to_be_in_viewport(ratio=1)
                capture("Patient home")
                home = page.get_by_role("navigation", name="Patient portal sections")
                for section in PATIENT_HOME_SECTIONS:
                    button(section, home).tap()
                    heading = page.locator(".patient-workspace .portal-page-title h1")
                    expect(heading).to_have_text(section)
                    capture("Patient " + section, heading)
                    home.get_by_label("Portal section").select_option(label="Home")
                    expect(page.get_by_role("heading", name="Your patient portal", exact=True)).to_be_visible()
            button("Billing", page.get_by_role("navigation", name="Patient portal sections")).tap()
            balance = page.locator(".bill-balance")
            expect(balance).to_be_visible()
            identity = page.locator(".session-account")
            expect(identity).to_contain_text(patient["name"])
            expect(identity.locator("time")).to_have_attribute("datetime", dob)
            expect(balance.locator("time")).to_have_count(0)
            button("Sign out").tap()
            expect(choices.get_by_role("button")).to_have_count(6)
            expect(page.locator(".session-account time")).to_have_count(0)
        button("Switch to staff sign-in").tap()
        capture("Staff sign in")
        for role, queues in (("Administrator", 15), ("Clinician", 11)):
            button("Sign in as " + role).tap()
            menu = page.get_by_role("combobox", name="Staff workspace")
            expect(menu).to_be_visible()
            destinations = menu.locator("option").all_text_contents()
            assert len(destinations) == queues, destinations
            for name in destinations:
                menu.select_option(label=name)
                title = page.locator("main h1")
                expect(title).to_be_visible()
                expect(menu.locator("option:checked")).to_have_text(name)
                capture(role + " " + name, title)
                if name == "Audit activity":
                    event = page.get_by_role("table", name="Audit events").locator("tbody tr").first
                    expect(event.get_by_role("cell")).to_have_count(3)
                    event.get_by_role("button", name=re.compile("Show details")).tap()
                    expect(event.get_by_role("cell")).to_have_count(6)
                    capture("Mobile audit event detail", event)
                if name == "Billing":
                    billing_menu = page.get_by_role("combobox", name="Billing view", exact=True)
                    for label in ("Account worklist", "Reconciliation", "Encounter claims", "Installments"):
                        open_billing_view(page, label)
                        expect(billing_menu.locator("option:checked")).to_have_text(label)
                        capture("Billing " + label, billing_menu)
                        if label == "Account worklist":
                            page.evaluate("scrollTo(0, 0)")
                            expect(page.get_by_label("Balance filter")).to_be_hidden()
                            first_account = page.get_by_role("table", name="Patient account aging").locator("tbody tr").first
                            expect(first_account).to_be_in_viewport(ratio=1)
                            expect(first_account.get_by_role("button").first).to_be_in_viewport(ratio=1)
                            expect(first_account.locator("time").first).to_be_in_viewport(ratio=1)
                            field = page.get_by_label("Sort accounts by")
                            field.select_option("oldest")
                            expect(page.get_by_role("status").filter(has_text="Oldest open charge")).to_be_visible()
                            capture("Billing filters and sort", page.locator(".account-filters"))
                        if label == "Reconciliation":
                            report = page.get_by_role("region", name="Billing reconciliation")
                            button("Run report", report).tap()
                            expect(report.get_by_text("Closing net balance", exact=True)).to_be_visible()
                if name == "Patients":
                    search = page.get_by_role("searchbox", name="Name or chart number")
                    search.fill("Jordan Lee")
                    button("Search").tap()
                    page.get_by_role("button", name=re.compile("Lee, Jordan")).tap()
                    chart = page.get_by_role("navigation", name="Patient chart sections")
                    expect(chart).to_be_visible()
                    page.evaluate("scrollTo(0, 0)")
                    first_condition = page.get_by_role("region", name="Active conditions").locator("li strong").first
                    expect(first_condition).to_be_in_viewport(ratio=1)
                    sections = chart.get_by_role("combobox", name="Chart section", exact=True)
                    tabs = sections.locator("option").all_text_contents()
                    assert len(tabs) == (9 if role == "Administrator" else 8), tabs
                    for tab in tabs:
                        sections.select_option(label=tab)
                        expect(sections.locator("option:checked")).to_have_text(tab)
                        capture(role + " chart " + tab, page.locator(".chart-section-heading"))
                    if role == "Clinician":
                        exercise_chart_transactions(page, capture)
                    page.get_by_text("Chart actions", exact=True).tap()
                    button("Preview Patient Portal").tap()
                    preview = page.get_by_role("navigation", name="Patient portal preview sections")
                    expect(preview).to_be_visible()
                    expect(preview.locator("button strong").first).to_be_visible()
                    preview_sections = preview.locator("button strong").all_text_contents()
                    assert len(preview_sections) == 6, preview_sections
                    for label in preview_sections:
                        button(label, preview).tap()
                        expect(page.locator(".portal-section-heading")).to_have_text(label)
                        capture(role + " preview " + label, page.locator(".portal-section-heading"))
                        preview.get_by_label("Preview section").select_option(label="Home")
                    button("Workspace home").tap()
            button("Sign out").tap()
        assert not errors, errors
        browser.close()
    print(f"{engine} {width}px touch walkthrough: six patient sessions and {len(seen)} views passed", flush=True)
    if screenshots:
        (screenshots / "views.json").write_text(json.dumps(seen, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--workflows", action="store_true", help="Also run the clinical and billing handoffs in mobile Chromium")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--browser", choices=("chromium", "webkit"), default="chromium")
    args = parser.parse_args()
    url = LOCAL_URL if args.local else PUBLIC_URL
    verify_revision(url, args.revision)
    if args.workflows:
        phone = {"width": 390, "height": 844}
        verify_clinical_workspace(url, phone=phone)
        verify_workspace(url, args.revision, phone=phone)
    for width in (320, 430):
        tour(url, width, args.screenshots / str(width) if args.screenshots else None, engine=args.browser)
