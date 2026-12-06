"""Exercise the shared home action across signed-in roles and viewport sizes."""
from playwright.sync_api import expect


PATIENT_HOME_SECTIONS = ("Appointments & visits", "Test results & referrals", "My health", "Messages",
                         "Documents", "Vaccinations", "Care plan", "Billing", "Settings")


def open_staff_destination(page, label):
    expect(page.locator(".workspace-sidebar")).to_be_visible(timeout=120_000)
    menu = page.get_by_role("combobox", name="Staff workspace")
    if menu.is_visible():
        menu.select_option(label=label)
    else:
        page.get_by_role("navigation", name="Staff workspace").get_by_role("button", name=label, exact=True).click()


def open_chart_section(page, label):
    nav = page.get_by_role("navigation", name="Patient chart sections")
    expect(nav).to_be_visible()
    menu = nav.get_by_role("combobox", name="Chart section", exact=True)
    if menu.is_visible():
        menu.select_option(label=label)
    else:
        nav.get_by_role("button", name=label, exact=True).click()


def expect_chart_section(page, label):
    nav = page.get_by_role("navigation", name="Patient chart sections")
    expect(nav).to_be_visible()
    menu = nav.get_by_role("combobox", name="Chart section", exact=True)
    if menu.is_visible():
        expect(menu.locator("option:checked")).to_have_text(label)
    else:
        expect(nav.get_by_role("button", name=label, exact=True)).to_have_attribute("aria-current", "page")


def open_billing_view(page, label):
    menu = page.get_by_role("combobox", name="Billing view", exact=True)
    tabs = page.get_by_role("group", name="Billing views")
    expect(menu.or_(tabs).first).to_be_visible()
    if menu.is_visible():
        menu.select_option(label=label)
    else:
        tabs.get_by_role("button", name=label, exact=True).click()


def open_portal_destination(page, label):
    nav = page.get_by_role("navigation", name="Patient portal sections")
    expect(nav).to_be_visible(timeout=120_000)
    menu = nav.get_by_label("Portal section")
    if menu.is_visible():
        menu.select_option(label=label)
    else:
        nav.get_by_role("button", name=label, exact=True).click()


def verify_home_destinations(nav):
    expect(nav.get_by_role("button")).to_have_count(len(PATIENT_HOME_SECTIONS))
    for name in PATIENT_HOME_SECTIONS:
        expect(nav.get_by_role("button", name=name, exact=True)).to_be_visible()


def check_portal_history(page):
    page.get_by_role("button", name="Workspace home", exact=True).click()
    open_portal_destination(page, "Messages")
    new_message = page.get_by_role("button", name="New message", exact=True)
    new_message.click()
    page.go_back()
    expect(new_message).to_be_focused()
    page.go_forward()
    body = page.get_by_label("Your message")
    position = page.evaluate("history.state.position")
    body.fill("Keep this unsent question.")
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.go_back()
    expect(body).to_have_value("Keep this unsent question.")
    # Wait for the cancelled traversal to return to the composer entry.
    page.wait_for_function("expected => history.state?.position === expected", arg=position)
    page.once("dialog", lambda dialog: dialog.accept())
    page.go_back()
    expect(new_message).to_be_focused()
    page.go_back()
    expect(page.get_by_role("heading", name="Your patient portal", level=1)).to_be_focused()
    page.go_forward()
    expect(new_message).to_be_visible()
    assert set(page.evaluate("Object.keys(history.state)")) == {"emrSession", "position"}


def exercise_workspace_navigation(page, *, phone=None):
    home = page.get_by_role("button", name="Workspace home", exact=True)

    def return_home(heading):
        home.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name=heading, level=1, exact=True)).to_be_focused()
        expect(page.get_by_role("button", name="Sign out", exact=True)).to_be_visible()

    # The calling workflow is signed into Jordan's portal.
    check_portal_history(page)
    page.set_viewport_size({"width": 320, "height": 800})
    return_home("Your patient portal")
    portal_nav = page.get_by_role("navigation", name="Patient portal sections")
    verify_home_destinations(portal_nav)
    for label in PATIENT_HOME_SECTIONS:
        portal_nav.get_by_role("button", name=label, exact=True).click()
        if label == "Settings":
            page.get_by_label("Preferred contact method").select_option("email")
        expect(page.locator(".patient-workspace .portal-page-title h1")).to_be_focused()
        return_home("Your patient portal")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    portal_nav.get_by_role("button", name="Settings", exact=True).click()
    expect(page.get_by_label("Preferred contact method")).to_have_value("email")
    page.get_by_label("Preferred contact method").select_option("portal")
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to staff sign-in").click()
    expect(page.get_by_role("button", name="Sign in as Phlebotomist")).to_have_count(0)
    page.get_by_role("button", name="Sign in as Administrator").click()
    checkout = page.locator(".dashboard-queue").filter(has_text="Lab checkout")
    expect(checkout.locator("strong")).to_have_text("2")
    checkout.click()
    expect(page.get_by_role("heading", name="Lab checkout", exact=True)).to_be_focused()

    ready = page.get_by_role("region", name="Ready for checkout")
    expect(ready.get_by_role("button", name="Check out", exact=True)).to_have_count(2)
    names = ready.get_by_role("heading", level=3).all_text_contents()
    assert len(set(names)) == 2, names
    print("Patients ready for lab checkout:", ", ".join(names))
    first = ready.locator(".draw-patient").first
    name = first.get_by_role("heading", level=3).inner_text()
    first.get_by_role("button", name="Open chart", exact=True).click()
    open_chart_section(page, "Documents")
    expect(page.get_by_role("region", name="Chart documents")).to_be_visible()
    page.get_by_role("button", name="Back to lab checkout", exact=False).click()
    first.get_by_role("button", name="Check out", exact=True).click()
    expect(ready.get_by_role("heading", name=name, exact=True)).to_have_count(0)
    return_home("Dashboard")
    expect(checkout.locator("strong")).to_have_text("1")
    page.get_by_role("button", name="Lab check-in and collection", exact=False).click()
    expect(page.get_by_role("heading", name="Lab desk", exact=True)).to_be_focused()
    expect(ready.get_by_role("button", name="Check out", exact=True)).to_have_count(1)
    return_home("Dashboard")
    page.get_by_role("button", name="Open clinic schedule", exact=False).click()
    expect(page.get_by_role("heading", name="Clinic schedule", exact=True)).to_be_focused()
    page.get_by_role("button", name="Sign out", exact=True).click()

    # All role destinations, including the mobile select and each deferred worklist.
    for role, width in (("Administrator", phone["width"] if phone else 1280), ("Clinician", 320)):
        page.set_viewport_size({"width": width, "height": 850})
        page.get_by_role("button", name="Sign in as " + role, exact=True).click()
        if width < 600:
            menu = page.get_by_role("combobox", name="Staff workspace")
            options = menu.locator("option").evaluate_all("options => options.map(o => o.value)")
        else:
            menu = page.get_by_role("navigation", name="Staff workspace")
            options = menu.get_by_role("button").all_text_contents()
        for option in options:
            if option.lower() == "dashboard":
                continue
            if width < 600:
                menu.select_option(option)
            else:
                menu.get_by_role("button", name=option, exact=True).click()
            expect(page.locator("main h1")).not_to_have_text("Dashboard")
            expect(page.locator("main h1")).to_be_focused()
            return_home("Dashboard")

        if role == "Administrator":
            open_staff_destination(page, "Patients")
            page.get_by_role("button", name="+ Add Patient", exact=True).click()
            field = page.get_by_label("First name *", exact=True)
            field.fill("Draft")
            page.once("dialog", lambda dialog: dialog.dismiss())
            home.click()
            expect(field).to_have_value("Draft")
            page.once("dialog", lambda dialog: dialog.accept())
            return_home("Dashboard")

            for chart_view in ("Edit Patient", "Preview Patient Portal", "Documents"):
                open_staff_destination(page, "Patients")
                page.get_by_role("searchbox", name="Name or chart number").fill("Jordan")
                page.get_by_role("button", name="Search", exact=True).click()
                page.get_by_role("button", name="Lee, Jordan", exact=False).click()
                if chart_view == "Documents":
                    open_chart_section(page, chart_view)
                else:
                    page.get_by_text("Chart actions", exact=True).click()
                    page.get_by_role("button", name=chart_view, exact=True).click()
                expect(page.locator("main h1")).to_be_visible()
                if chart_view in ("Edit Patient", "Preview Patient Portal"):
                    page.go_back()
                    expect(page.locator(".chart-section-heading h2")).to_be_focused()
                    page.go_forward()
                    expect(page.locator("main h1")).to_be_focused()
                return_home("Dashboard")
        page.get_by_role("button", name="Sign out", exact=True).click()
    print("Workspace home passed across all three workspaces, all staff destinations, chart views, patient sections, lab checkout and unsaved forms.")
