"""Exercise the shared home action across signed-in roles and viewport sizes."""
from playwright.sync_api import expect


def exercise_workspace_navigation(page):
    home = page.get_by_role("button", name="Workspace home", exact=True)

    def return_home(heading):
        home.focus()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name=heading, level=1, exact=True)).to_be_focused()
        expect(page.get_by_role("button", name="Sign out", exact=True)).to_be_visible()

    # The calling workflow is signed into Jordan's portal.
    page.set_viewport_size({"width": 320, "height": 800})
    return_home("Your patient portal")
    portal_nav = page.get_by_role("navigation", name="Patient portal sections")
    sections = [item.inner_text() for item in portal_nav.locator("button strong").all()]
    assert len(sections) == 7, sections
    for label in sections:
        portal_nav.get_by_role("button", name=label, exact=True).click()
        if label == "Settings":
            page.get_by_label("Preferred contact method").select_option("email")
        expect(page.locator(".portal-section-heading h2")).to_be_focused()
        return_home("Your patient portal")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    portal_nav.get_by_role("button", name="Settings", exact=True).click()
    expect(page.get_by_label("Preferred contact method")).to_have_value("email")
    page.get_by_label("Preferred contact method").select_option("portal")
    page.get_by_role("button", name="Sign out", exact=True).click()
    page.get_by_role("button", name="Switch to staff sign-in").click()
    page.get_by_role("button", name="Sign in as Phlebotomist").click()

    ready = page.get_by_role("region", name="Ready for checkout")
    expect(ready.get_by_role("button", name="Check out", exact=True)).to_have_count(2)
    return_home("Laboratory home")
    page.get_by_role("button", name="Checkout queue", exact=False).click()
    expect(page.get_by_role("heading", name="Lab checkout", exact=True)).to_be_focused()
    name = ready.get_by_role("heading", level=3).first.inner_text()
    ready.get_by_role("button", name="Check out", exact=True).first.click()
    expect(ready.get_by_role("heading", name=name, exact=True)).to_have_count(0)
    expect(ready.get_by_role("button", name="Check out", exact=True)).to_have_count(1)
    return_home("Laboratory home")
    page.get_by_role("button", name="Check-in and collection", exact=False).click()
    expect(page.get_by_role("heading", name="Lab desk", exact=True)).to_be_focused()
    expect(ready.get_by_role("button", name="Check out", exact=True)).to_have_count(1)
    expect(page.get_by_role("combobox", name="Staff workspace")).to_have_count(0)
    page.get_by_role("button", name="Sign out", exact=True).click()

    # All role destinations, including the mobile select and each deferred worklist.
    for role, width in (("Administrator", 1280), ("Clinician", 320)):
        page.set_viewport_size({"width": width, "height": 850})
        page.get_by_role("button", name="Sign in as " + role, exact=True).click()
        if width == 320:
            menu = page.get_by_role("combobox", name="Staff workspace")
            options = menu.locator("option").evaluate_all("options => options.map(o => o.value)")
        else:
            menu = page.get_by_role("navigation", name="Staff workspace")
            options = menu.get_by_role("button").all_text_contents()
        for option in options:
            if option.lower() == "dashboard":
                continue
            if width == 320:
                menu.select_option(option)
            else:
                menu.get_by_role("button", name=option, exact=True).click()
            expect(page.locator("main h1")).not_to_have_text("Dashboard")
            expect(page.locator("main h1")).to_be_focused()
            return_home("Dashboard")

        if width != 320:
            menu.get_by_role("button", name="Patients", exact=True).click()
            page.get_by_role("button", name="+ Add Patient", exact=True).click()
            field = page.get_by_label("First name *", exact=True)
            field.fill("Draft")
            page.once("dialog", lambda dialog: dialog.dismiss())
            home.click()
            expect(field).to_have_value("Draft")
            page.once("dialog", lambda dialog: dialog.accept())
            return_home("Dashboard")

            for chart_view in ("Edit Patient", "Preview Patient Portal", "Documents"):
                menu.get_by_role("button", name="Patients", exact=True).click()
                page.get_by_role("searchbox", name="Search patients").fill("Jordan")
                page.get_by_role("button", name="Search", exact=True).click()
                page.get_by_role("button", name="Lee, Jordan", exact=False).click()
                page.get_by_role("button", name=chart_view, exact=True).click()
                expect(page.locator("main h1")).to_be_visible()
                return_home("Dashboard")
        page.get_by_role("button", name="Sign out", exact=True).click()
    print("Workspace home passed across four roles, all staff destinations, chart views, patient sections, lab checkout and unsaved forms.")
