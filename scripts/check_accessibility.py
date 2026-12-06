"""Inspect Chromium's accessibility tree and exercise real keyboard navigation.

The checks complement, but do not replace, a human screen-reader evaluation.
Only the disposable local browser application is accepted.
"""
import re
from collections import Counter

from playwright.sync_api import expect, sync_playwright

from scripts.check_workspace_navigation import verify_home_destinations
from scripts.check_browser_emr import URL, TIMEOUT


def ax_nodes(page):
    session = page.context.new_cdp_session(page)
    try:
        nodes = session.send("Accessibility.getFullAXTree")["nodes"]
        # The transport does not guarantee depth-first reading order. Follow
        # ordered child IDs, traversing ignored containers as well.
        by_id = {node["nodeId"]: node for node in nodes}
        ordered = []
        visited = set()

        def visit(node):
            node_id = node["nodeId"]
            if node_id in visited:
                return
            visited.add(node_id)
            if not node.get("ignored"):
                ordered.append(node)
            for child_id in node.get("childIds", []):
                if child_id in by_id:
                    visit(by_id[child_id])

        for node in nodes:
            if node.get("parentId") not in by_id:
                visit(node)
        return ordered
    finally:
        session.detach()


def ax_value(node, field):
    return node.get(field, {}).get("value", "")


def assert_exposed(page, role, name=None):
    nodes = ax_nodes(page)
    matches = [
        node for node in nodes if ax_value(node, "role") == role
        and (name is None or ax_value(node, "name") == name)
    ]
    assert matches, f"Accessibility tree missing {role}: {name}"
    return matches


def inspect_screen(page, label):
    nodes = ax_nodes(page)
    roles = Counter(ax_value(node, "role") for node in nodes)
    assert roles["main"] == 1, f"{label}: expected one main landmark"
    headings = [node for node in nodes if ax_value(node, "role") == "heading"]
    assert headings, f"{label}: no exposed headings"
    first = headings[0]
    properties = {prop["name"]: prop.get("value", {}).get("value")
                  for prop in first.get("properties", [])}
    assert properties.get("level") == 1, (
        f"{label}: first heading must be level one; got "
        f"{ax_value(first, 'name')} (level {properties.get('level')})"
    )
    interactive = {"button", "link", "textbox", "searchbox", "checkbox",
                   "radio", "combobox", "spinbutton", "switch", "DisclosureTriangle"}
    unlabeled = [ax_value(node, "role") for node in nodes
                 if ax_value(node, "role") in interactive
                 and not str(ax_value(node, "name")).strip()]
    assert not unlabeled, f"{label}: unnamed interactive roles {unlabeled}"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
        f"{label}: horizontal overflow"
    )
    print(f"{label}: {roles['main']} main landmark, {len(headings)} headings, "
          f"{sum(roles[r] for r in interactive)} named interactive elements")


def keyboard_click(page, locator):
    locator.focus()
    expect(locator).to_be_focused()
    page.keyboard.press("Enter")


def contrast_ratio(foreground, background):
    def luminance(rgb):
        channels = [value / 255 for value in rgb]
        values = [value / 12.92 if value <= .04045
                  else ((value + .055) / 1.055) ** 2.4 for value in channels]
        return sum(value * weight for value, weight in zip(values, (.2126, .7152, .0722)))

    levels = sorted((luminance(foreground), luminance(background)))
    return (levels[1] + .05) / (levels[0] + .05)


def assert_field_boundary(locator):
    """Check the solid border against the field fill, not the surrounding page."""
    border, fill = locator.evaluate("""el => {
      const style = getComputedStyle(el);
      return [style.borderTopColor, style.backgroundColor];
    }""")
    def rgb(value):
        return [float(channel) for channel in re.findall(r"[\d.]+", value)][:3]

    ratio = contrast_ratio(rgb(border), rgb(fill))
    assert ratio >= 3, f"Control border contrast {ratio:.2f}:1 below 3:1"
    print(f"Computed field boundary contrast: {ratio:.2f}:1")


def assert_visible_keyboard_focus(locator):
    locator.focus()
    expect(locator).to_be_focused()
    result = locator.evaluate("""el => {
      const style = getComputedStyle(el);
      return [el.matches(':focus-visible'), style.outlineStyle, parseFloat(style.outlineWidth)];
    }""")
    assert result[0] and result[1] == "solid" and result[2] >= 2, (
        f"Expected visible keyboard outline, got {result}"
    )


def assert_solid_contrast(locator, minimum=4.5):
    # Sample computed solid surfaces, not gradients or composited backgrounds.
    result = locator.evaluate("""el => {
      const color = getComputedStyle(el).color;
      let surface = el;
      while (surface) {
        const style = getComputedStyle(surface);
        if (style.backgroundImage !== 'none') return null;
        const values = style.backgroundColor.match(/[\\d.]+/g)?.map(Number);
        if (values && values.length === 3) return [color, values];
        if (values && values.length === 4 && values[3] === 1)
          return [color, values.slice(0, 3)];
        if (values && values.length === 4 && values[3] !== 0) return null;
        surface = surface.parentElement;
      }
      return null;
    }""")
    assert result is not None, "Expected an opaque solid background"
    foreground = [float(value) for value in re.findall(r"[\d.]+", result[0])][:3]
    background = result[1]

    ratio = contrast_ratio(foreground, background)
    assert ratio >= minimum, f"Computed contrast {ratio:.2f}:1 below {minimum}:1"
    print(f"Computed solid contrast: {ratio:.2f}:1")


def check_lab_review_reading_order(page):
    staff = page.get_by_role("navigation", name="Staff workspace")
    keyboard_click(page, staff.get_by_role("button", name="Lab results to review"))
    row = page.locator(".pending-lab-row").first
    expect(row).to_be_visible()
    patient = row.locator(".schedule-patient-link")
    name = patient.inner_text()
    test = row.locator(".pending-lab-title strong").inner_text()
    review_label = f"Review result: {test} for {name}"
    review = row.get_by_role("button", name=review_label, exact=True)
    dob = row.locator(".identity-dob").inner_text()
    description = f"{dob} {test}"
    expect(patient).to_have_accessible_description(description)

    nodes = ax_nodes(page)
    chart_index = next(index for index, node in enumerate(nodes)
                       if ax_value(node, "role") == "button" and ax_value(node, "name") == name
                       and ax_value(node, "description") == description)
    review_index = next(index for index, node in enumerate(nodes)
                        if ax_value(node, "role") == "button" and ax_value(node, "name") == review_label)
    assert any(ax_value(node, "name") == test for node in nodes[chart_index + 1:review_index])
    patient.focus()
    page.keyboard.press("Tab")
    expect(review).to_be_focused()
    page.keyboard.press("Enter")
    expect(row.get_by_role("checkbox")).to_be_visible()
    expect(row.get_by_role("button", name=f"Release {test} to {name}'s portal")).to_be_disabled()
    keyboard_click(page, staff.get_by_role("button", name="Dashboard", exact=True))
    print("Lab review exposes patient, DOB and test before the review control.")


def check_inline_editors(page):
    """Use real chart controls without losing the keyboard's place on replacement."""
    lifecycle = page.get_by_role("region", name="Active chart", exact=True)
    archive = lifecycle.get_by_role("button", name="Archive chart", exact=True)
    keyboard_click(page, archive)
    cancel = lifecycle.get_by_role("button", name="Cancel", exact=True)
    # Initial confirmation focus is the action that leaves the chart unchanged.
    expect(cancel).to_be_focused()
    assert_exposed(page, "group", "Confirm archive")
    confirmation = page.get_by_role("group", name="Confirm archive")
    expect(confirmation).to_contain_text("Jordan Lee")
    expect(confirmation).to_contain_text("1984-03-12")
    page.keyboard.press("Enter")
    expect(archive).to_be_focused()

    nav = page.get_by_role("navigation", name="Patient chart sections")
    keyboard_click(page, nav.get_by_role("button", name="Health record", exact=True))
    expect(page.locator(".chart-section-heading h2")).to_be_focused()
    cases = (
        ("Problems", "+ Add Problem", "combobox", "Problem *", "Edit problem: "),
        ("Medications", "+ Add Medication", "combobox", "Medication *", "Edit medication: "),
        ("Allergies", "+ Add Allergy", "textbox", "Allergen *", "Edit allergy: "),
    )
    for region, add_name, field_role, field_name, edit_prefix in cases:
        card = page.get_by_role("region", name=region, exact=True)
        add = card.get_by_role("button", name=add_name, exact=True)
        keyboard_click(page, add)
        expect(card.get_by_role(field_role, name=field_name, exact=True)).to_be_focused()
        keyboard_click(page, card.get_by_role("button", name="Cancel", exact=True))
        expect(add).to_be_focused()
        # These records already exist in the fictional seed population.
        if region != "Allergies":
            edit = card.get_by_role("button", name=re.compile("^" + edit_prefix)).first
            expect(edit).to_be_visible()
            label = edit.get_attribute("aria-label")
            assert_exposed(page, "button", label)
            keyboard_click(page, edit)
            expect(card.get_by_role(field_role, name=field_name, exact=True)).to_be_focused()
            keyboard_click(page, card.get_by_role("button", name="Cancel", exact=True))
            expect(card.get_by_role("button", name=label, exact=True)).to_be_focused()

    allergy = page.get_by_role("region", name="Allergies", exact=True)
    keyboard_click(page, allergy.get_by_role("button", name="+ Add Allergy", exact=True))
    page.keyboard.type("Keyboard verification allergen")
    keyboard_click(page, allergy.get_by_role("button", name="Add Allergy", exact=True))
    expect(allergy.get_by_role("heading", name="Allergies", exact=True)).to_be_focused()
    saved = allergy.get_by_text("Allergy saved.", exact=True)
    expect(saved).to_be_visible()
    expect(saved).to_have_attribute("role", "status")
    edit = allergy.get_by_role("button", name="Edit allergy: Keyboard verification allergen", exact=True)
    expect(edit).to_be_visible()
    keyboard_click(page, edit)
    expect(allergy.get_by_role("textbox", name="Allergen *", exact=True)).to_be_focused()
    keyboard_click(page, allergy.get_by_role("button", name="Cancel", exact=True))
    expect(edit).to_be_focused()
    keyboard_click(page, edit)
    reaction = allergy.get_by_role("textbox", name="Reaction", exact=True)
    reaction.focus()
    page.keyboard.type("Fictional keyboard workflow check")
    keyboard_click(page, allergy.get_by_role("button", name="Save Changes", exact=True))
    expect(allergy.get_by_role("heading", name="Allergies", exact=True)).to_be_focused()
    expect(allergy.get_by_text("Reaction: Fictional keyboard workflow check", exact=True)).to_be_visible()
    # Once saved, focus stays put rather than jumping after the list reloads.
    page.keyboard.press("Tab")
    expect(allergy.get_by_role("button", name="+ Add Allergy", exact=True)).to_be_focused()
    inspect_screen(page, "Chart inline editors")
    print("Chart editor entry, cancellation, contextual labels, save and confirmation focus passed.")


def check_forced_colors_navigation(page):
    page.emulate_media(forced_colors="active")
    current = page.get_by_role("navigation", name="Staff workspace").get_by_role(
        "button", name="Dashboard", exact=True)
    expect(current).to_have_attribute("aria-current", "page")
    boundary = current.evaluate("""el => {
      const style = getComputedStyle(el);
      return [style.borderInlineStartStyle, parseFloat(style.borderInlineStartWidth)];
    }""")
    assert boundary[0] == "solid" and boundary[1] >= 2, (
        f"Current workspace needs a visible boundary in forced colors: {boundary}"
    )
    assert_visible_keyboard_focus(current)
    inspect_screen(page, "Staff dashboard in forced colors")
    page.emulate_media(forced_colors="none")


def check_reference_enter(page):
    """An unselected autocomplete suggestion must not submit a clinical form."""
    card = page.get_by_role("region", name="Medications", exact=True)
    keyboard_click(page, card.get_by_role("button", name="+ Add Medication", exact=True))
    picker = card.get_by_role("combobox", name="Medication *", exact=True)
    expect(picker).to_be_focused()
    page.keyboard.type("lisinopril")
    options = card.get_by_role("listbox", name="Medication matches", exact=True)
    expect(options.get_by_role("option").first).to_be_visible(timeout=TIMEOUT)
    assert picker.get_attribute("aria-activedescendant") is None
    page.keyboard.press("Enter")
    expect(picker).to_be_enabled()
    expect(picker).to_be_focused()
    expect(options).to_be_visible()
    expect(card.locator(".diagnosis-selected")).to_have_count(0)
    # Dismissing suggestions still permits an intentional uncoded text entry.
    page.keyboard.press("Escape")
    expect(options).to_be_hidden()
    page.keyboard.press("Enter")
    expect(card.get_by_text("Medication saved.", exact=True)).to_be_visible()
    record = card.locator(".medication-row").filter(
        has=page.get_by_role("button", name="Edit medication: lisinopril", exact=True))
    expect(record).to_contain_text("No RxNorm code recorded")
    print("Unselected reference Enter and explicit free-text submission checks passed.")


def check_additional_chart_editors(page):
    nav = page.get_by_role("navigation", name="Patient chart sections")
    vitals = page.get_by_role("region", name="Vitals", exact=True)
    add = vitals.get_by_role("button", name="+ Record Vitals", exact=True)
    keyboard_click(page, add)
    expect(vitals.get_by_label("Recorded on *", exact=True)).to_be_focused()
    keyboard_click(page, vitals.get_by_role("button", name="Cancel", exact=True))
    expect(add).to_be_focused()
    edit = vitals.get_by_role("button", name=re.compile("^Edit vitals from ")).first
    label = edit.get_attribute("aria-label")
    keyboard_click(page, edit)
    expect(vitals.get_by_label("Recorded on *", exact=True)).to_be_focused()
    keyboard_click(page, vitals.get_by_role("button", name="Cancel", exact=True))
    expect(vitals.get_by_role("button", name=label, exact=True).first).to_be_focused()

    keyboard_click(page, nav.get_by_role("button", name="Immunizations", exact=True))
    vaccines = page.get_by_role("region", name="Vaccination history", exact=True)
    add = vaccines.get_by_role("button", name="+ Record vaccination", exact=True)
    keyboard_click(page, add)
    expect(vaccines.get_by_role("combobox", name="Vaccine *", exact=True)).to_be_focused()
    keyboard_click(page, vaccines.get_by_role("button", name="Cancel", exact=True))
    expect(add).to_be_focused()
    keyboard_click(page, vaccines.locator("li:not(.immunization-voided) summary").first)
    correct = vaccines.get_by_role("button", name=re.compile("^Mark entered in error: ")).first
    expect(correct).to_be_visible()
    label = correct.get_attribute("aria-label")
    keyboard_click(page, correct)
    expect(vaccines.get_by_role("textbox", name="Correction reason *", exact=True)).to_be_focused()
    keyboard_click(page, vaccines.get_by_role("button", name="Cancel", exact=True))
    expect(vaccines.get_by_role("button", name=label, exact=True)).to_be_focused()

    keyboard_click(page, nav.get_by_role("button", name="Appointments", exact=True))
    appointments = page.get_by_role("region", name="Appointments", exact=True)
    add = appointments.get_by_role("button", name="+ Schedule Appointment", exact=True)
    keyboard_click(page, add)
    expect(appointments.get_by_label("Appointment date *", exact=True)).to_be_focused()
    keyboard_click(page, appointments.get_by_role("button", name="Cancel", exact=True))
    expect(add).to_be_focused()
    edit = appointments.get_by_role("button", name=re.compile("^Edit appointment on ")).first
    expect(edit).to_be_visible()
    label = edit.get_attribute("aria-label")
    keyboard_click(page, edit)
    expect(appointments.get_by_label("Appointment date *", exact=True)).to_be_focused()
    keyboard_click(page, appointments.get_by_role("button", name="Cancel", exact=True))
    expect(appointments.get_by_role("button", name=label, exact=True)).to_be_focused()

    keyboard_click(page, nav.get_by_role("button", name="Visit notes", exact=True))
    notes = page.get_by_role("region", name="Visit notes", exact=True)
    add = notes.get_by_role("button", name="+ Add Visit Note", exact=True)
    keyboard_click(page, add)
    expect(notes.locator("form :focus")).to_have_count(1)
    keyboard_click(page, notes.get_by_role("button", name="Cancel", exact=True))
    expect(add).to_be_focused()
    keyboard_click(page, add)
    notes.get_by_label("Visit date *", exact=True).fill("2026-01-15")
    notes.get_by_role("textbox", name="Reason for visit *", exact=True).fill("Keyboard draft check")
    notes.get_by_role("textbox", name="Subjective", exact=True).fill("Fictional keyboard workflow check")
    keyboard_click(page, notes.get_by_role("button", name="Save Visit Note", exact=True))
    expect(notes.get_by_role("heading", name="Visit notes", exact=True)).to_be_focused()
    edit = notes.get_by_role("button", name="Edit visit note from 2026-01-15: Keyboard draft check", exact=True)
    expect(edit).to_be_visible()
    keyboard_click(page, edit)
    expect(notes.get_by_label("Visit date *", exact=True)).to_be_focused()
    keyboard_click(page, notes.get_by_role("button", name="Cancel", exact=True))
    expect(edit).to_be_focused()
    print("Vitals, vaccination, appointment and visit-note keyboard editor checks passed.")


def check_reduced_motion_navigation(page):
    page.evaluate("""() => {
      window.__emrScrollCalls = [];
      window.__emrOriginalScroll = Element.prototype.scrollIntoView;
      Element.prototype.scrollIntoView = function(options) {
        window.__emrScrollCalls.push(options?.behavior ?? 'auto');
        return window.__emrOriginalScroll.call(this, options);
      };
    }""")
    staff = page.get_by_role("navigation", name="Staff workspace")
    keyboard_click(page, staff.get_by_role("button", name="Clinic schedule", exact=True))
    keyboard_click(page, page.get_by_role("button", name="Jordan Lee", exact=True))
    expect(page.locator(".appointment-row-review .appointment-title")).to_be_focused()
    expect(page.locator(".appointment-row-review .linked-record-source")).to_have_text("From clinic schedule")
    keyboard_click(page, page.get_by_role("button", name=re.compile("^View signed note #")).first)
    expect(page.locator(".encounter-row-review .encounter-details > summary")).to_be_focused()
    calls = page.evaluate("window.__emrScrollCalls")
    assert len(calls) >= 2 and "smooth" not in calls, (
        f"Reduced-motion navigation requested animated scrolling: {calls}"
    )
    page.evaluate("() => { Element.prototype.scrollIntoView = window.__emrOriginalScroll; }")
    print("Routed appointment and visit-note scrolling respects reduced motion.")


def run():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900},
                                reduced_motion="reduce")
        page.set_default_timeout(30_000)
        page.route("**/*", lambda route: route.continue_()
                   if route.request.url.startswith("http://127.0.0.1:4174/")
                   else route.abort())
        page.goto(URL)
        expect(page.get_by_text("Workspace ready.", exact=True)).to_be_visible(timeout=TIMEOUT)
        expect(page.locator("html")).to_have_attribute("lang", "en")
        # The bypass is the first tab stop and moves focus past shared controls.
        page.keyboard.press("Tab")
        skip = page.get_by_role("link", name="Skip to main content", exact=True)
        expect(skip).to_be_focused()
        page.keyboard.press("Enter")
        expect(page.get_by_role("heading", name="Patient sign in", exact=True)).to_be_focused()
        assert_exposed(page, "button", "Sign in as Jordan Lee")
        keyboard_click(page, page.get_by_role("button", name="Switch to staff sign-in"))
        staff_heading = page.get_by_role("heading", name="Staff sign in", exact=True)
        expect(staff_heading).to_be_focused()
        expect(staff_heading).to_have_css("outline-style", "solid")
        inspect_screen(page, "Staff sign-in")
        assert_exposed(page, "group", "Available accounts")
        admin = assert_exposed(page, "button", "Sign in as Administrator")[0]
        assert "patient accounts" in ax_value(admin, "description")
        assert "blood draws" in ax_value(admin, "description")
        expect(page.get_by_role("button", name="Sign in as Phlebotomist")).to_have_count(0)
        assert_exposed(page, "textbox", "Username")
        assert_exposed(page, "status")
        assert_solid_contrast(page.get_by_role("button", name="Sign in", exact=True))
        username = page.get_by_role("textbox", name="Username")
        assert_field_boundary(username)
        assert_visible_keyboard_focus(username)
        # Verify the sign-in page reflows without hiding the legal notice.
        for width in (360, 320):
            page.set_viewport_size({"width": width, "height": 800})
            inspect_screen(page, f"Staff sign-in at {width}px")
            assert page.get_by_role("button", name="Sign in as Administrator").bounding_box()["height"] >= 44
        page.set_viewport_size({"width": 1280, "height": 900})
        keyboard_click(page, page.get_by_role("button", name="Sign in as Administrator"))
        expect(page.get_by_role("heading", name="Dashboard", exact=True)).to_be_focused(timeout=TIMEOUT)
        inspect_screen(page, "Staff dashboard")
        check_lab_review_reading_order(page)
        assert_exposed(page, "navigation", "Staff workspace")
        check_forced_colors_navigation(page)
        assert_solid_contrast(page.get_by_role("navigation", name="Staff workspace")
                              .get_by_role("button", name="Dashboard", exact=True))
        keyboard_click(page, page.get_by_role("button", name=re.compile("Find a patient")))
        expect(page.get_by_role("heading", name="Patient Search", exact=True)).to_be_focused()
        search = page.get_by_role("searchbox", name="Name or chart number")
        assert_field_boundary(search)
        assert_visible_keyboard_focus(search)
        search.fill("Jordan")
        keyboard_click(page, page.get_by_role("button", name="Search", exact=True))
        keyboard_click(page, page.get_by_role("button", name=re.compile("Lee, Jordan")))
        expect(page.get_by_role("heading", name="Jordan Lee", exact=True)).to_be_focused()
        inspect_screen(page, "Staff chart")
        assert_exposed(page, "region", "Chart allergy status")
        assert_exposed(page, "navigation", "Patient chart sections")
        check_inline_editors(page)
        check_reference_enter(page)
        check_additional_chart_editors(page)
        check_reduced_motion_navigation(page)
        keyboard_click(page, page.get_by_role("button", name="Sign out", exact=True))
        expect(page.get_by_role("heading", name="Staff sign in", exact=True)).to_be_focused()
        keyboard_click(page, page.get_by_role("button", name="Switch to patient sign-in"))
        expect(page.get_by_role("heading", name="Patient sign in", exact=True)).to_be_focused()
        inspect_screen(page, "Patient sign-in")
        assert_exposed(page, "button", "Sign in as Jordan Lee")
        page.get_by_role("button", name="Sign in as Jordan Lee").click()
        portal_heading = page.get_by_role("heading", name="Your patient portal", exact=True)
        expect(portal_heading).to_be_focused(timeout=TIMEOUT)
        expect(portal_heading).to_have_css("outline-style", "none")
        inspect_screen(page, "Patient home")
        assert_exposed(page, "navigation", "Patient portal sections")
        assert_solid_contrast(page.get_by_role("navigation", name="Patient portal sections")
                              .get_by_role("button", name="My health", exact=True))
        nav = page.get_by_role("navigation", name="Patient portal sections")
        verify_home_destinations(nav)
        health = assert_exposed(page, "button", "My health")[0]
        assert "Medications, conditions" in ax_value(health, "description")
        nav.get_by_role("button", name="Documents", exact=True).click()
        section_heading = page.locator(".portal-section-heading h2")
        expect(section_heading).to_be_focused()
        expect(section_heading).to_have_css("outline-style", "none")
        docs = page.get_by_role("region", name="My documents", exact=True)
        expect(docs.get_by_role("searchbox", name="Search documents")).to_be_visible()
        docs.get_by_role("combobox", name="Document type").select_option("Vitals")
        detail = docs.locator("details").first
        keyboard_click(page, detail.locator("summary"))
        expect(detail).to_have_attribute("open", "")
        expect(detail.get_by_text("Pulse (bpm)", exact=True)).to_be_visible()
        inspect_screen(page, "Patient documents")
        keyboard_click(page, nav.get_by_role("button", name="Settings", exact=True))
        expect(section_heading).to_be_focused()
        expect(section_heading).to_have_css("outline-style", "solid")
        channel = page.get_by_role("combobox", name="Preferred contact method")
        expect(channel).to_have_value("portal")
        assert_field_boundary(channel)
        assert_visible_keyboard_focus(channel)
        inspect_screen(page, "Patient settings")
        assert_exposed(page, "form", "Communication preferences")
        assert_exposed(page, "group", "Types of updates")
        assert_exposed(page, "checkbox", "Appointment reminders")
        channel.select_option("email")
        expect(page.get_by_text("You have unsaved changes.", exact=True)).to_be_visible()
        assert_exposed(page, "status")
        keyboard_click(page, nav.get_by_role("button", name="My health", exact=True))
        assert not any(ax_value(node, "name") == "Preferred contact method"
                       for node in ax_nodes(page)), "Hidden form exposed to assistive technology"
        keyboard_click(page, nav.get_by_role("button", name="Settings", exact=True))
        expect(channel).to_have_value("email")
        keyboard_click(page, page.get_by_role("button", name="Save preferences", exact=True))
        expect(page.get_by_text("Your communication preferences were saved.")).to_be_visible()
        assert_exposed(page, "status")
        # Narrow CSS viewport tests reflow; not a claim of actual browser zoom.
        for width in (768, 360, 320):
            page.set_viewport_size({"width": width, "height": 800})
            for section in ("Home", "Appointments & visits", "Vaccinations", "Test results & referrals",
                            "My health", "Documents", "Messages", "Billing", "Care plan", "Settings"):
                picker = nav.get_by_role("combobox", name="Portal section")
                if picker.is_visible():
                    assert picker.bounding_box()["height"] >= 44
                    assert nav.bounding_box()["height"] < 90
                    picker.focus()
                    if section == "Home":
                        picker.press("Home")
                    else:
                        picker.select_option(label=section)
                else:
                    keyboard_click(page, nav.get_by_role("button", name=section, exact=True))
                expect(page.locator("main h1" if section == "Home" else ".portal-section-heading h2")).to_be_focused()
                inspect_screen(page, f"Patient {section} at {width}px")
                for button in nav.get_by_role("button").all():
                    assert button.bounding_box()["height"] >= 44, "Navigation target below 44 CSS px"
        keyboard_click(page, page.get_by_role("button", name="Sign out", exact=True))
        expect(page.get_by_role("heading", name="Patient sign in", exact=True)).to_be_focused()
        browser.close()
    print("Accessibility tree, keyboard transitions, sampled contrast and reflow checks passed.")


if __name__ == "__main__":
    run()
