"""Verify the exact published application and its isolated account workflows.

This check only accepts the project's public Pages URL or the disposable CI server.
It never submits real credentials or sends clinical records to an external API.
"""
import argparse
import json
import re
from decimal import Decimal
from datetime import date
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright

from scripts.check_browser_emr import URL as LOCAL_URL, TIMEOUT

from scripts.check_workspace_navigation import open_billing_view, open_portal_destination, open_staff_destination
from scripts.check_patient_communications import verify_patient_communications

PUBLIC_URL = "https://ai-cj.github.io/primary-care-emr/"


def verify_revision(url, revision):
    deadline = monotonic() + 120
    while monotonic() < deadline:
        try:
            request = Request(url + "release.json?revision=" + revision,
                              headers={"Cache-Control": "no-cache"})
            with urlopen(request, timeout=15) as response:
                if response.geturl().split("?")[0] != url + "release.json":
                    raise ValueError("Unexpected release metadata redirect")
                metadata = json.load(response)
            if metadata.get("commit") == revision:
                print(f"Release identity verified: {revision}")
                return
        except (URLError, ValueError, OSError):
            pass
        sleep(5)
    raise RuntimeError("The expected release metadata was not available within 120 seconds")


def verify_notices(url):
    # These are actual distributed files, not license labels in package.json.
    checks = {
        "third-party-notices/README.txt": "Pyodide 314.0.8",
        "third-party-notices/pyodide-314.0.8-LICENSE.txt": "Mozilla Public License Version 2.0",
        "third-party-notices/cpython-3.14.2-LICENSE.txt": "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2",
        "third-party-notices/npm/index.txt": "react-dom ",
    }
    for path, marker in checks.items():
        with urlopen(url + path, timeout=15) as response:
            if response.geturl() != url + path or marker not in response.read().decode("utf-8"):
                raise RuntimeError("Missing or unexpected third-party notice: " + path)
    print("Distributed third-party notices verified.")


CASE_REASON = "Office follow-up for billing verification"


def sign_billing_visit(page):
    page.get_by_role("button", name="Visit notes", exact=True).click()
    page.get_by_role("button", name="+ Add Visit Note").click()
    page.get_by_label("Visit date *").fill(date.today().isoformat())
    page.get_by_label("Reason for visit *").fill(CASE_REASON)
    page.get_by_label("Assessment", exact=True).fill("Stable at follow-up.")
    page.get_by_label("Plan", exact=True).fill("Continue routine follow-up.")
    page.get_by_role("button", name="Save Visit Note").click()
    visit = page.locator(".encounter-row").filter(has_text=CASE_REASON)
    visit.get_by_text("Review and finalize", exact=True).click()
    visit.get_by_role("button", name="Confirm finalization").click()
    expect(visit.get_by_text("Finalized", exact=True)).to_be_visible()


def remit_denied_claim(page):
    original_viewport = page.viewport_size
    open_billing_view(page, "Encounter claims")
    case = page.get_by_role("region", name="Encounter claims")
    case.get_by_label("Patient, chart or visit reason").fill(CASE_REASON)
    case.get_by_role("button", name=re.compile("Jordan Lee")).click()
    case.get_by_label("Reviewed charge ($)").fill("180")
    case.get_by_label("Simulated payer").fill("Demo PPO")
    case.get_by_role("button", name="Submit reviewed claim").click()
    case.get_by_label("Payer response").select_option("denied")
    case.get_by_label("Denial reason").fill("Subscriber identifier missing")
    case.get_by_role("button", name="Record denial").click()
    expect(case.get_by_role("list", name="Claim history")).to_contain_text("Subscriber identifier missing")
    case.get_by_label("Claim status").select_option("denied")
    case.get_by_role("button", name="Open billing account for Jordan Lee").click()
    expect(page.get_by_role("region", name="Billing account")).to_be_visible()
    page.get_by_role("button", name="Back to billing", exact=False).click()
    expect(case.get_by_label("Claim status")).to_have_value("denied")
    expect(case.get_by_label("Patient, chart or visit reason")).to_have_value(CASE_REASON)
    expect(case.get_by_role("list", name="Claim history")).to_contain_text("Subscriber identifier missing")
    case.get_by_label("Claim status").select_option("")
    page.set_viewport_size({"width": 320, "height": 800})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "Claim worklist overflow"
    control = case.get_by_label("Resubmission details")
    control.focus()
    expect(control).to_be_focused()
    page.set_viewport_size(original_viewport)
    case.get_by_label("Resubmission details").fill("Verified subscriber identifier")
    case.get_by_role("button", name="Resubmit claim").click()
    case.get_by_label("Payer payment ($)").fill("95")
    case.get_by_label("Contractual adjustment ($)").fill("45")
    case.get_by_label("Remittance reference").fill("Demo EOB 12")
    case.get_by_role("button", name="Post remittance").click()
    expect(case.get_by_role("list", name="Claim history")).to_contain_text("Patient portion $40.00")
    expect(case.get_by_role("list", name="Claim history")).to_contain_text("admin")


def expand_account_filters(worklist):
    if not worklist.get_by_label("Balance filter").is_visible():
        worklist.locator(".secondary-account-filters summary").click()


def verify_installments(page, account):
    open_billing_view(page, "Account worklist")
    account_list = page.get_by_role("region", name="Patient accounts worklist")
    account_list.get_by_label("Patient name or chart number").fill("Jordan Lee")
    account_list.get_by_role("button", name="Find accounts").click()
    account_list.get_by_role("button", name="Open billing for Jordan Lee").click()
    balance = account.locator(".bill-balance strong")
    expect(balance).to_have_text("$60.00")
    selector = account.get_by_label("Open charge")
    cid = selector.locator("option").filter(has_text=CASE_REASON).get_attribute("value")
    selector.select_option(cid)
    account.get_by_role("combobox", name="Payment or plan action", exact=True).select_option("plan")
    account.get_by_role("button", name="Create installment plan").click()
    plans = account.get_by_role("region", name="Installment plans")
    expect(plans.locator("summary")).to_contain_text("$40.00 remaining")

    def pay(amount, description, after):
        selector.select_option(cid)
        account.get_by_label("Applied amount ($)").fill(amount)
        account.get_by_label("Payment description").fill(description)
        account.get_by_role("button", name="Apply payment").click()
        expect(balance).to_have_text(after)

    pay("15", "First installment, original posting", "$45.00")
    entry = account.locator(".bill-postings li").filter(has_text="First installment, original posting")
    entry.locator("summary").click()
    entry.get_by_label("Reason for reversal").fill("Incorrect amount entered")
    entry.get_by_role("button", name="Reverse posting").click()
    expect(balance).to_have_text("$60.00")
    pay("20", "First installment, corrected posting", "$40.00")
    pay("20", "Second installment", "$20.00")
    expect(plans.locator("summary")).to_contain_text("Paid in full")
    page.get_by_role("button", name="Back to billing", exact=False).click()
    open_billing_view(page, "Reconciliation")


def verify_billing(page):
    original_viewport = page.viewport_size
    account = page.get_by_role("region", name="Billing account")
    open_portal_destination(page, "Billing")
    balance = account.locator(".bill-balance strong")
    expect(balance).to_have_text("$35.00")
    categories = account.get_by_label("Document type")
    categories.select_option("Billing statement")
    statement = account.locator(".bill-document").first
    statement.locator("summary").click()
    statement_rows = statement.get_by_role("table", name="Statement transactions")
    expect(statement_rows.get_by_role("columnheader")).to_have_text(["Posted", "Service", "Amount"])
    expect(statement_rows).to_contain_text("Health plan payment")
    expect(statement).to_contain_text("Closing balance")
    expect(statement).to_contain_text("Jordan Lee · DOB 1984-03-12 · Chart #1")
    categories.select_option("Itemized receipt")
    receipt = account.locator(".bill-document").first
    receipt.locator("summary").click()
    expect(receipt).to_contain_text("Service date")
    expect(receipt).to_contain_text("$20.00")
    categories.select_option("Annual payment summary")
    annual = account.locator(".bill-document").first
    annual.locator("summary").click()
    expect(annual).to_contain_text("Total patient payments")
    with page.expect_download() as downloaded:
        annual.get_by_role("button", name="Download text copy").click()
    content = downloaded.value.path().read_text()
    assert "Jordan Lee · DOB 1984-03-12 · Chart #1" in content and "Total patient payments: $20.00" in content
    # Inspect the print tree without opening an OS print dialog in headless CI.
    page.evaluate("window.print = () => { window.printedAccount = document.querySelector('.billing-printout')?.innerText }")
    annual.get_by_role("button", name="Print or save PDF").click()
    page.wait_for_function("window.printedAccount?.includes('Jordan Lee')")
    page.emulate_media(media="print")
    expect(page.locator(".billing-printout")).to_contain_text("Jordan Lee · DOB 1984-03-12 · Chart #1")
    expect(page.locator(".billing-printout")).to_contain_text("Total patient payments")
    expect(page.locator("#root")).to_be_hidden()
    page.emulate_media(media="screen")
    page.evaluate("window.dispatchEvent(new Event('afterprint'))")
    account.get_by_role("button", name="Update insurance").click()
    account.get_by_label("Member ID", exact=True).fill("DEMO-JORDAN-104")
    open_portal_destination(page, "Home")
    open_portal_destination(page, "Billing")
    expect(account.get_by_label("Member ID", exact=True)).to_have_value("DEMO-JORDAN-104")
    account.get_by_role("button", name="Save insurance").click()
    expect(account.get_by_text("DEMO-JORDAN-104", exact=True)).to_be_visible()
    account.get_by_role("button", name="Apply for assistance").click()
    account.get_by_label("People in household").fill("2")
    account.get_by_label("Annual household income", exact=False).fill("30000")
    account.get_by_role("button", name="Submit application").click()
    expect(account.get_by_text("Awaiting review", exact=True)).to_be_visible()

    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to staff sign-in").click()
    page.get_by_role("button", name="Sign in as Administrator").click()
    open_staff_destination(page, "Billing")
    page.get_by_role("main").get_by_role("button", name="Jordan Lee", exact=True).click()
    expect(account.get_by_text("DEMO-JORDAN-104", exact=True)).to_be_visible()
    account.get_by_text("Request information", exact=True).click()
    account.get_by_label("Message", exact=True).fill("Please confirm the household size on file.")
    account.get_by_role("button", name="Send message").click()
    expect(account.get_by_text("Please confirm the household size on file.")).to_be_visible()
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to patient sign-in").click()
    page.get_by_role("button", name="Sign in as Jordan Lee").click()
    open_portal_destination(page, "Billing")
    account.get_by_text("Reply to patient accounts", exact=True).click()
    account.get_by_label("Message", exact=True).fill("There are two people in my household.")
    account.get_by_role("button", name="Send message").click()
    expect(account.get_by_text("There are two people in my household.")).to_be_visible()
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to staff sign-in").click()
    page.get_by_role("button", name="Sign in as Administrator").click()
    open_staff_destination(page, "Billing")
    queue = page.get_by_role("region", name="Assistance review").locator(".bill-queue-row").filter(has_text="Jordan Lee")
    expect(queue).to_contain_text("Patient replied")
    queue.get_by_role("button", name="Jordan Lee").click()
    application = account.locator(".bill-application").filter(has_text="Jordan Lee")
    expect(application.get_by_role("heading")).to_be_focused()
    application.get_by_role("combobox", name="Decision", exact=True).select_option("approved")
    account.get_by_label("Credit amount ($)").fill("15")
    account.get_by_label("Explanation for patient").fill("Partial assistance approved for this visit.")
    account.get_by_role("button", name="Record decision").click()
    expect(balance).to_have_text("$20.00")
    page.get_by_role("button", name="Back to billing", exact=False).click()
    expect(page.get_by_role("heading", name="Assistance applications")).to_be_visible()
    expect(page.get_by_role("button", name="Jordan Lee", exact=True)).to_have_count(0)
    worklist = page.get_by_role("region", name="Patient accounts worklist")
    worklist.get_by_label("Patient name or chart number").fill("Lee, Jordan")
    worklist.get_by_role("button", name="Find accounts").click()
    expect(worklist.get_by_role("status")).to_contain_text("1 matching account")
    expect(worklist.get_by_text("$20.00 balance", exact=True)).to_be_visible()
    aging = worklist.get_by_role("table", name="Patient account aging")
    buckets = aging.locator("tbody .aging-bucket").all_text_contents()
    assert len(buckets) == 4 and sum(int(value.replace("$", "").replace(".", "")) for value in buckets) == 2000
    page.set_viewport_size({"width": 390, "height": 844})
    breakdown = aging.locator("details")
    breakdown.locator("summary").focus()
    page.keyboard.press("Enter")
    expect(breakdown.locator("dd")).to_have_text(buckets)
    page.set_viewport_size(original_viewport)
    expand_account_filters(worklist)
    worklist.get_by_label("Balance filter").select_option("all")
    worklist.get_by_role("button", name="Find accounts").click()
    worklist.get_by_role("button", name="Open billing for Jordan Lee").click()
    expect(account.get_by_text("Current amount owed", exact=True)).to_be_visible()
    page.get_by_role("button", name="Back to billing", exact=False).click()
    expect(worklist.get_by_label("Balance filter")).to_have_value("all")
    expect(worklist.get_by_label("Patient name or chart number")).to_have_value("Lee, Jordan")
    expect(worklist.get_by_role("status")).to_contain_text("1 matching account")
    open_billing_view(page, "Reconciliation")
    report = page.get_by_role("region", name="Billing reconciliation")
    expect(report.get_by_text("Closing net balance", exact=True)).to_be_visible()
    expect(report.get_by_text("Outstanding receivables", exact=True)).to_be_visible()
    closing = report.locator("dl > div").filter(has_text="Closing net balance").locator("dd")
    before = closing.inner_text()
    remit_denied_claim(page)
    verify_installments(page, account)
    expect(closing).to_have_text(before)
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to patient sign-in").click()
    page.get_by_role("button", name="Sign in as Jordan Lee").click()
    open_portal_destination(page, "Billing")
    expect(balance).to_have_text("$20.00")
    expect(account.get_by_text("Approved · $15.00 credited", exact=True)).to_be_visible()
    categories.select_option("Annual payment summary")
    annual.locator("summary").click()
    expect(annual.get_by_text("$60.00", exact=True)).to_be_visible()
    plans = account.get_by_role("region", name="Installment plans")
    plans.locator("summary").click()
    expect(plans.get_by_text("Paid", exact=True)).to_have_count(2)
    categories.select_option("Billing statement")
    statement = account.locator(".bill-document").first
    statement.locator("summary").click()
    expect(statement.locator("dl > div").filter(has_text="Closing balance")).to_contain_text("$20.00")
    categories.select_option("Itemized receipt")
    receipt = account.locator(".bill-document").filter(has_text="Second installment")
    receipt.locator("summary").click()
    expect(receipt).to_contain_text("$20.00")
    print("Signed visit verified: $180 charge, denial, resubmission, $95 payer remittance, $45 adjustment, "
          "two $20 installments and a $15 reversal. Statement $20, annual patient payments $60, practice closing balance reconciled.")
    print("Billing verified: statements, receipts, annual summary, document export, insurance edit, assistance review and resulting balance.")


def verify_account_controls(page, worklist):
    original_viewport = page.viewport_size
    table = worklist.get_by_role("table", name="Patient account aging")
    rows = table.locator("tbody tr")
    pager = worklist.get_by_role("navigation", name="Billing accounts pages")
    expect(worklist.get_by_role("status")).to_contain_text("Patient last name, A to Z")
    names = rows.locator("th button").all_text_contents()
    pager.get_by_role("button", name="Next").click()
    expect(pager).to_contain_text("Page 2 of")
    names += rows.locator("th button").all_text_contents()
    assert len(names) == 20 and names == sorted(names, key=str.casefold)
    sorter = worklist.get_by_label("Sort accounts by")
    if sorter.is_visible():
        sorter.select_option("balance")
        expect(worklist.get_by_role("status")).to_contain_text("Balance, Highest first")
    else:
        table.get_by_role("button", name="Sort by balance", exact=True).click()
        expect(table.get_by_role("columnheader", name="Sort by balance")).to_have_attribute("aria-sort", "descending")
    expect(pager).to_contain_text("Page 1 of")
    amounts = [Decimal(value.split()[0].replace("$", "").replace(",", ""))
               for value in rows.locator(".account-total strong").all_text_contents()]
    assert amounts == sorted(amounts, reverse=True)
    prior_count = worklist.get_by_role("status").inner_text().split(" matching ")[0]
    expand_account_filters(worklist)
    worklist.get_by_label("Aging bucket").select_option("91+")
    worklist.get_by_label("Chart status").select_option("active")
    worklist.get_by_role("button", name="Find accounts").click()
    expect(worklist.get_by_role("status")).not_to_have_text(re.compile(r"^" + prior_count + r" matching "))
    expect(rows.first).to_be_visible()
    for row in rows.all():
        assert row.locator("td.aging-bucket").last.inner_text() != "$0.00"
        expect(row).not_to_contain_text("Archived")
    first = rows.first.locator("th button").inner_text()
    rows.first.locator("th button").click()
    expect(page.get_by_role("region", name="Billing account")).to_be_visible()
    page.get_by_role("button", name="Back to billing", exact=False).click()
    expect(worklist.get_by_label("Aging bucket")).to_have_value("91+")
    expect(worklist.get_by_label("Chart status")).to_have_value("active")
    expect(worklist.get_by_role("status")).to_contain_text("Balance, Highest first")
    expect(rows.first.locator("th button")).to_have_text(first)
    page.set_viewport_size({"width": 320, "height": 800})
    worklist.get_by_label("Sort accounts by").select_option("oldest")
    expect(worklist.get_by_role("status")).to_contain_text("Oldest open charge, Oldest first")
    reverse = worklist.get_by_role("button", name="Reverse sort order", exact=False)
    reverse.focus()
    page.keyboard.press("Enter")
    expect(worklist.get_by_role("status")).to_contain_text("Oldest open charge, Newest first")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Account worklist overflow"
    expand_account_filters(worklist)
    worklist.get_by_label("Balance filter").select_option("unposted")
    worklist.get_by_role("button", name="Find accounts").click()
    expect(worklist.get_by_text("No accounts match these filters.")).to_be_visible()
    worklist.get_by_role("button", name="Reset view").click()
    expect(worklist.get_by_label("Aging bucket")).to_have_value("all")
    expect(worklist.get_by_label("Balance filter")).to_have_value("owed")
    expect(worklist.get_by_role("status")).to_contain_text("Patient last name, A to Z")
    page.set_viewport_size(original_viewport)


def verify_credit_balance(page):
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to staff sign-in").click()
    page.get_by_role("button", name="Sign in as Administrator").click()
    open_staff_destination(page, "Billing")
    worklist = page.get_by_role("region", name="Patient accounts worklist")
    verify_account_controls(page, worklist)
    worklist.get_by_label("Patient name or chart number").fill("Jordan Lee")
    worklist.get_by_role("button", name="Find accounts").click()
    chart_link = worklist.get_by_role("button", name="Open billing for Jordan Lee")
    expect(chart_link).to_have_accessible_description("DOB 1984-03-12")
    chart_link.click()
    account = page.get_by_role("region", name="Billing account")
    expect(account.locator(".bill-balance time")).to_have_attribute("datetime", "1984-03-12")
    expect(account.locator(".bill-balance strong")).to_have_text("$35.00")
    entry = account.locator("details").filter(has=page.get_by_text("Post an account transaction", exact=True))
    entry.locator("summary").click()
    entry.get_by_label("Transaction type").select_option("payment")
    entry.get_by_label("Item or service").fill("Demo overpayment")
    entry.get_by_label("Amount ($)").fill("40.00")
    # A draft stays guarded. After the payment posts, the same navigation must proceed.
    prompts = []
    def keep_draft(dialog):
        prompts.append(dialog.message)
        dialog.dismiss()
    page.once("dialog", keep_draft)
    back = page.get_by_role("button", name="Back to billing", exact=False)
    back.click()
    assert len(prompts) == 1 and "Unsaved" in prompts[0]
    entry.get_by_role("button", name="Post transaction").click()
    expect(account.get_by_role("heading", name="Account credit")).to_be_visible()
    back.click()
    expand_account_filters(worklist)
    worklist.get_by_label("Balance filter").select_option("credit")
    worklist.get_by_role("button", name="Find accounts").click()
    row = worklist.get_by_role("row").filter(has=page.get_by_role("button", name="Open billing for Jordan Lee"))
    expect(row).to_contain_text("$5.00 credit")
    expect(row.locator(".aging-bucket")).to_have_text(["$0.00"] * 4)
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to patient sign-in").click()
    page.get_by_role("button", name="Sign in as Jordan Lee").click()
    page.get_by_role("button", name="Open Billing", exact=True).click()
    expect(account.get_by_role("heading", name="Account credit")).to_be_visible()
    expect(account.locator(".bill-balance strong")).to_have_text("$5.00")
    print("Credit balance verified in the staff worklist and the patient portal.")


def verify_workspace(url, revision, *, phone=None):
    verify_revision(url, revision)
    verify_notices(url)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        original_viewport = phone or {"width": 1280, "height": 900}
        page = browser.new_page(viewport=original_viewport, has_touch=bool(phone), is_mobile=bool(phone))
        page.set_default_timeout(30_000)
        errors = []
        external = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def guard(route):
            if route.request.url.startswith(url):
                route.continue_()
            else:
                external.append(route.request.resource_type)
                route.abort()

        page.route("**/*", guard)
        page.on("console", lambda message: print(message.text)
                if message.text.startswith("EMR startup ") else None)
        startup = monotonic()
        page.goto(url + "?revision=" + revision, wait_until="domcontentloaded")
        expect(page.get_by_role("note", name="Legal notice")).to_contain_text(
            "All provided patient records are fictional."
        )
        expect(page.get_by_text("Workspace ready.", exact=True)).to_be_visible(timeout=TIMEOUT)
        print(f"Workspace preparation: {monotonic() - startup:.2f}s ({url})")
        expect(page.get_by_role("heading", name="Patient sign in", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Sign in as Jordan Lee")).to_be_visible()
        page.get_by_role("button", name="Switch to staff sign-in").click()
        page.get_by_role("button", name="Sign in as Administrator").click()
        expect(page.get_by_role("heading", name="Dashboard", exact=True)).to_be_visible(timeout=TIMEOUT)
        retired = re.compile(r"Lab order tracking|Pending labs|Pending lab requests|Urgent labs", re.I)
        expect(page.get_by_role("button", name=retired)).to_have_count(0)
        expect(page.locator(".workspace-mobile-nav option[value=labs]")).to_have_count(0)
        roster = page.get_by_role("table", name="Today's appointments")
        filters = page.get_by_role("group", name="Appointment status", exact=True)
        filters.get_by_role("button", name="Checked in", exact=True).click()
        expect(filters.get_by_role("button", name="Checked in")).to_have_attribute("aria-pressed", "true")
        expect(roster.get_by_text("Scheduled", exact=True)).to_have_count(0)
        filters.get_by_role("button", name="All visits").click()
        roster_link = roster.get_by_role("button", name="Jordan Lee")
        expect(roster_link).to_have_accessible_description("DOB 1984-03-12")
        roster_link.click()
        context = page.get_by_role("complementary", name="Patient identification and allergies")
        expect(context.get_by_role("heading", name="Jordan Lee")).to_be_visible()
        expect(page.get_by_role("navigation", name="Patient chart sections")
               .get_by_role("button", name="Appointments", exact=True)).to_have_attribute("aria-current", "page")
        page.get_by_role("button", name="Back to dashboard", exact=False).click()
        requests = page.locator(".dashboard-queue").filter(has_text="Appointment requests")
        expect(requests.locator("strong")).to_have_text("4")
        requests.click()
        worklist = page.get_by_role("region", name="Appointment change requests")
        expect(worklist.get_by_text("Cancellation request", exact=True)).to_have_count(2)
        expect(worklist.get_by_text("Rescheduling request", exact=True)).to_have_count(2)
        page.once("dialog", lambda dialog: dialog.accept())
        worklist.get_by_role("button", name="Mark reviewed").first.click()
        expect(worklist.get_by_text("3 pending requests", exact=True)).to_be_visible()
        page.get_by_role("button", name="Workspace home", exact=True).click()
        expect(requests.locator("strong")).to_have_text("3")
        front_desk = page.get_by_role("region", name="Front desk", exact=True)
        checkout = front_desk.get_by_role("button", name=re.compile("Lab checkout"))
        expect(checkout.locator("strong")).to_have_text("2")
        handoff = checkout.locator(".checkout-identities > span").all_inner_texts()
        checkout.click()
        ready = page.get_by_role("region", name="Ready for checkout")
        expect(ready.get_by_role("button", name="Check out", exact=True)).to_have_count(2)
        for patient_row in ready.get_by_role("article").all():
            name = patient_row.get_by_role("heading", level=3).inner_text()
            dob = patient_row.locator("header time").get_attribute("datetime")
            assert f"{name} DOB {dob}" in handoff, f"Checkout handoff identity mismatch for {name}"
        page.get_by_role("button", name="Sign out", exact=True).click()
        signin = monotonic()
        page.get_by_role("button", name="Sign in as Clinician").click()
        expect(page.get_by_role("heading", name="Dashboard", exact=True)).to_be_visible(timeout=TIMEOUT)
        print(f"Prepared clinician sign-in: {monotonic() - signin:.2f}s ({url})")
        expect(page.get_by_role("button", name="Audit activity", exact=True)).to_have_count(0)
        page.get_by_role("button", name=re.compile("Find a patient")).click()
        expect(page.get_by_text("400 patients found", exact=False)).to_be_visible(timeout=TIMEOUT)
        page.get_by_role("searchbox", name="Name or chart number").fill("Jordan")
        page.get_by_role("button", name="Search", exact=True).click()
        page.get_by_role("button", name=re.compile("Lee, Jordan")).click()
        expect(page.get_by_role("heading", name="Jordan Lee", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Billing", exact=True)).to_have_count(0)
        expect(page.get_by_role("region", name="Active conditions")).to_contain_text(
            "Essential hypertension"
        )
        page.get_by_role("button", name="Health record", exact=True).click()
        expect(page.get_by_role("region", name="Patient background")).to_contain_text("Remote wrist fracture")
        vitals = page.get_by_role("region", name="Vitals", exact=True)
        vitals.get_by_role("button", name="+ Record Vitals").click()
        vitals.get_by_label("Height (inches)").fill("70.25")
        vitals.get_by_label("Weight (pounds)").fill("185.5")
        vitals.get_by_role("button", name="Save Vitals", exact=True).click()
        reading = vitals.locator(".vital-row").filter(has_text="Height 70.25 in")
        expect(reading).to_contain_text("Weight 185.5 lb")
        reading.get_by_role("button", name=re.compile("^Edit vitals")).click()
        expect(vitals.get_by_label("Height (inches)")).to_have_value("70.25")
        expect(vitals.get_by_label("Weight (pounds)")).to_have_value("185.5")
        vitals.get_by_role("button", name="Cancel", exact=True).click()
        page.get_by_role("button", name="Labs & referrals", exact=True).click()
        expect(page.get_by_role("region", name="Prior imaging reports")).to_contain_text("Wrist radiographs")
        page.get_by_role("button", name="Immunizations", exact=True).click()
        expect(page.get_by_role("region", name="Vaccination history")).to_contain_text("influenza virus vaccine", ignore_case=True)
        sign_billing_visit(page)
        # An urgent order stays in the chart until its result is ready for review.
        page.get_by_role("button", name="Labs & referrals", exact=True).click()
        panel = page.locator(".patient-lab-row").filter(has_text="Basic metabolic panel")
        panel.get_by_role("button", name="Flag urgent", exact=True).click()
        expect(panel.get_by_role("button", name="Set routine", exact=True)).to_be_visible()
        staff_nav = page.get_by_role("navigation", name="Staff workspace")
        open_staff_destination(page, "Dashboard")
        expect(page.locator(".dashboard-queue")).to_have_count(7)
        expect(page.get_by_role("button", name=retired)).to_have_count(0)
        expect(staff_nav.get_by_role("button", name=re.compile("Pending labs|Urgent labs|Lab order tracking|Lab desk", re.I))).to_have_count(0)
        expect(page.locator(".workspace-mobile-nav option:is([value=labs], [value=desk])")).to_have_count(0)
        results = page.locator(".dashboard-queue").filter(has_text="Lab results to review")
        results.click()
        inbox = page.get_by_role("region", name="Lab results to review")
        expect(inbox.get_by_text(re.compile(r"results? awaiting release"))).to_be_visible()
        returned = inbox.locator("li").filter(has_text="Basic metabolic panel").filter(has_text="Jordan Lee")
        expect(returned).to_have_count(0)

        open_staff_destination(page, "Patients")
        page.get_by_role("searchbox", name="Name or chart number").fill("Jordan")
        page.get_by_role("button", name="Search", exact=True).click()
        page.get_by_role("button", name=re.compile("Lee, Jordan")).click()
        page.get_by_role("button", name="Labs & referrals", exact=True).click()
        panel.get_by_role("button", name="Record result", exact=True).click()
        collected_on = panel.get_by_label("Collection date *")
        collected_on.fill(collected_on.get_attribute("max"))
        panel.get_by_label("Result details *").fill("Sodium 139 mmol/L. Potassium 4.1 mmol/L.")
        panel.get_by_role("checkbox").check()
        panel.get_by_role("button", name="Save result", exact=True).click()
        expect(panel.get_by_text("Resulted", exact=True)).to_be_visible()
        open_staff_destination(page, "Lab results to review")
        inbox.get_by_label("Order urgency").select_option("urgent")
        inbox.get_by_role("searchbox", name="Search lab results").fill("Jordan Lee Basic metabolic panel")
        expect(returned.get_by_text("Urgent", exact=True)).to_be_visible()
        returned.get_by_role("button", name="Review result: Basic metabolic panel for Jordan Lee", exact=True).click()
        expect(returned.get_by_text("Sodium 139 mmol/L.", exact=False)).to_be_visible()
        returned.get_by_role("checkbox").check()
        page.once("dialog", lambda dialog: dialog.accept())
        returned.get_by_role("button", name="Release Basic metabolic panel to Jordan Lee's portal", exact=True).click()
        expect(returned).to_have_count(0)
        expect(inbox.get_by_text("Basic metabolic panel released to the patient portal for Jordan Lee.")).to_be_visible()
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.get_by_role("button", name="Switch to patient sign-in").click()
        page.get_by_role("button", name="Sign in as Jordan Lee").click()
        expect(page.get_by_role("heading", name="Your patient portal", exact=True)).to_be_visible(
            timeout=TIMEOUT
        )
        nav = page.get_by_role("navigation", name="Patient portal sections")
        page.set_viewport_size({"width": 360, "height": 740})
        shortcuts = page.get_by_role("navigation", name="Patient shortcuts")
        for title in ("Messages", "Documents", "Billing"):
            button = shortcuts.get_by_role("button", name="Open " + title, exact=True)
            button.click()
            expect(page.get_by_role("heading", name=title, exact=True).first).to_be_visible()
            nav.get_by_label("Portal section").select_option("home")
        page.set_viewport_size(original_viewport)
        shared = page.get_by_role("region", name="Latest shared result")
        expect(shared.get_by_role("heading", name="Basic metabolic panel")).to_be_visible()
        shared.get_by_role("button", name="View this result").click()
        expect(page.get_by_role("heading", name="Shared lab report")).to_be_visible()
        expect(page.get_by_role("button", name="Ask about this result")).to_be_visible()
        page.get_by_role("button", name="View all lab results").click()
        expect(page.get_by_role("heading", name="My lab requests and results")).to_be_visible()
        open_portal_destination(page, "My health")
        expect(page.get_by_text("Height: 70.25 in", exact=True)).to_be_visible()
        expect(page.get_by_text("Weight: 185.5 lb", exact=True)).to_be_visible()
        open_portal_destination(page, "Appointments & visits")
        history = page.locator(".portal-change-history li")
        expect(history).to_have_count(1)
        expect(history).to_contain_text("Rescheduling request - Blood pressure follow-up")
        expect(history).to_contain_text("Reviewed by staff")
        open_portal_destination(page, "Test results & referrals")
        expect(page.get_by_text("Lipid panel", exact=True)).to_be_visible()
        expect(page.get_by_text("Sodium 139 mmol/L. Potassium 4.1 mmol/L.", exact=True)).to_be_visible()
        expect(page.get_by_role("region", name="My shared imaging reports")).to_contain_text("Wrist radiographs")
        open_portal_destination(page, "Vaccinations")
        expect(page.get_by_role("region", name="My vaccination history")).to_contain_text("influenza virus vaccine", ignore_case=True)
        verify_billing(page)
        verify_patient_communications(page)
        open_portal_destination(page, "Settings")
        channel = page.get_by_label("Preferred contact method")
        expect(channel).to_have_value("portal")
        channel.select_option("email")
        page.get_by_role("button", name="Save preferences", exact=True).click()
        expect(page.get_by_text("Your communication preferences were saved.")).to_be_visible()
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("button", name="Demo reset").click()
        expect(page.get_by_role("heading", name="Patient sign in", exact=True)).to_be_visible(timeout=TIMEOUT)
        page.get_by_role("button", name="Sign in as Jordan Lee").click()
        open_portal_destination(page, "Settings")
        expect(page.get_by_label("Preferred contact method")).to_have_value("portal")
        expect(page.locator(".session-account time")).to_have_attribute("datetime", "1984-03-12")
        # The long-tenure patient can trace earlier transactions and retrieve a prior year's records.
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.get_by_role("button", name="Sign in as Maria Thompson").click()
        expect(page.locator(".session-account time")).to_have_attribute("datetime", "1957-08-24")
        open_portal_destination(page, "Billing")
        account = page.get_by_role("region", name="Billing account")
        activity = account.get_by_role("region", name="Account activity")
        entries = activity.get_by_role("listitem")
        expect(entries).to_have_count(6)
        activity.get_by_role("button", name="Show older transactions").click()
        expect(entries).to_have_count(12)
        year = activity.get_by_label("Posting year").locator("option").last.inner_text()
        activity.get_by_label("Posting year").select_option(year)
        expect(entries.first).to_contain_text(year)
        account.get_by_label("Document year").select_option(year)
        account.get_by_label("Document type").select_option("Billing statement")
        statement = account.locator(".bill-document").first
        statement.locator("summary").click()
        expect(statement).to_contain_text(year)
        expect(statement).to_contain_text("Closing balance")
        expect(statement).to_contain_text("Maria Thompson · DOB 1957-08-24 · Chart #2")
        verify_credit_balance(page)
        assert not errors, f"Browser errors: {len(errors)}"
        assert not external, f"Unexpected external requests: {external}"
        browser.close()
    verify_revision(url, revision)
    print(f"Verified {url}: release identity, notices, retired tracking page absent for both staff roles, administrative checkout, clinician and patient access, urgent order, returned result review and patient release, preferences and reset.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", action="store_true", help="Exercise the entire acceptance case in a touch-enabled phone viewport")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--local", action="store_true",
                        help="Use the disposable local CI build rather than Pages")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
        parser.error("Expected a full Git commit SHA")
    verify_workspace(LOCAL_URL if args.local else PUBLIC_URL, args.revision,
                     phone={"width": 390, "height": 844} if args.phone else None)


if __name__ == "__main__":
    main()
