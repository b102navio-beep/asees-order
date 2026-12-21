"""End-to-end tests for the ASEES order form (index.html).

Run:  python3 -m pytest -q tests/            (from the repo root)
Live: ASEES_URL=https://order.aseesfoodsllc.com python3 -m pytest -q tests/

The order log (Apps Script) and WhatsApp are stubbed, so no real order is created.
Each test runs on three screens: iPhone, Android phone and desktop (Chromium engine).
"""
import json
import os
import pathlib
from urllib.parse import unquote, urlparse, parse_qs

import pytest
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = os.environ.get("ASEES_URL") or (ROOT / "index.html").as_uri()

DEVICES = {
    "iphone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=3,
                   user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 WhatsApp/2.24"),
    "android": dict(viewport={"width": 393, "height": 851}, is_mobile=True, has_touch=True, device_scale_factor=2.75),
    "desktop": dict(viewport={"width": 1280, "height": 800}),
}

NIMBU, SARDI, HARI = "0|8 oz", "1|12 oz", "2|8 oz"


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


class Form:
    """Page object for the order form, with the order log and WhatsApp stubbed."""

    def __init__(self, browser, device, log_status=200):
        self.ctx = browser.new_context(**DEVICES[device])
        self.page = self.ctx.new_page()
        self.mobile = DEVICES[device].get("has_touch", False)
        self.posts, self.whatsapp, self.errors = [], [], []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

        def log(route):
            self.posts.append(json.loads(route.request.post_data))
            if log_status == 0:
                route.abort()
            else:
                route.fulfill(status=log_status, body="ok")

        self.page.route("**/macros/**", log)
        self.ctx.route("https://wa.me/**", lambda r: (self.whatsapp.append(r.request.url), r.fulfill(status=200, body="wa")))
        self.page.goto(URL)
        self.page.wait_for_load_state("networkidle")

    def tap(self, sel):
        (self.page.tap if self.mobile else self.page.click)(sel)
        self.page.wait_for_timeout(150)

    def add(self, key, n=1):
        for _ in range(n):
            self.tap(f'button[data-k="{key}"][data-d="1"]')

    def remove(self, key):
        self.tap(f'button[data-k="{key}"][data-d="-1"]')

    def details(self, name="Test Customer", phone="(914) 555-0100", how="Pickup", address="", pay="Zelle", zelle_name="", notes=""):
        p = self.page
        p.fill("#nm", name); p.fill("#ph", phone); p.select_option("#how", how)
        if address: p.fill("#ad", address)
        p.select_option("#pay", pay)
        if zelle_name: p.fill("#zn", zelle_name)
        if notes: p.fill("#nt", notes)

    def send(self):
        self.tap("#go"); self.page.wait_for_timeout(300)

    def wa_message(self, i=-1):
        return unquote(self.whatsapp[i].split("text=", 1)[1])

    def bar(self):
        return self.page.inner_text("#tot"), self.page.inner_text("#cnt")

    def in_view(self, sel):
        return self.page.evaluate(f"""(()=>{{const r=document.querySelector('{sel}').getBoundingClientRect();
            return r.height>0 && r.top>=0 && r.bottom<=innerHeight}})()""")

    def close(self):
        self.ctx.close()


@pytest.fixture(params=list(DEVICES))
def form(request, browser):
    f = Form(browser, request.param)
    yield f
    assert f.errors == [], f"page errors: {f.errors}"
    f.close()


# ---------- page ----------

def test_page_loads_with_menu_prices_images(form):
    p = form.page
    assert p.locator(".item").count() == 3
    txt = p.inner_text("#menu")
    for want in ("Nimbu Mirch", "8 oz · $12", "Sardi ka Magic", "12 oz · $16", "Hari Mirch"):
        assert want in txt
    assert "OG Masala" not in txt and "10 oz" not in txt
    p.evaluate("document.querySelectorAll('img').forEach(i=>i.loading='eager')")
    p.wait_for_timeout(800)
    broken = p.evaluate("[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.src)")
    assert broken == []
    assert p.locator("#pay option").all_inner_texts() == ["Zelle", "Venmo"]
    # Zelle is the default and its QR shows before Send; hidden when Venmo is picked
    assert p.locator("#pay").input_value() == "Zelle"
    assert p.locator("#zPre").is_visible() and p.locator("#zPre img").is_visible()
    p.select_option("#pay", "Venmo"); assert not p.locator("#zPre").is_visible()
    p.select_option("#pay", "Zelle"); assert p.locator("#zPre").is_visible()
    assert "preferred" not in p.content().lower()
    assert form.bar() == ("$0", "No jars yet")


# ---------- cart ----------

def test_cart_totals_and_items_in_bar(form):
    form.add(NIMBU, 2); form.add(SARDI); form.add(HARI)
    assert form.bar() == ("$52", "2 x Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz, 1 x Hari Mirch 8 oz")
    form.remove(NIMBU); form.remove(HARI); form.remove(HARI)  # cannot go below zero
    assert form.bar() == ("$28", "1 x Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz")


@pytest.mark.parametrize("key,label,price", [(NIMBU, "1 x Nimbu Mirch 8 oz", "$12"),
                                             (SARDI, "1 x Sardi ka Magic 12 oz", "$16"),
                                             (HARI, "1 x Hari Mirch 8 oz", "$12")])
def test_each_plus_button_adds_its_own_product(form, key, label, price):
    form.add(key)
    assert form.bar() == (price, label)


# ---------- validation ----------

@pytest.mark.parametrize("case,expect_err,field", [
    ("no_jars", "Add at least one jar.", "menu"),
    ("no_name", "Enter your name.", "nm"),
    ("short_phone", "Enter your WhatsApp number with area code.", "ph"),
    ("no_address", "Enter your delivery address.", "ad"),
])
def test_missing_info_is_shown_in_the_bar_and_nothing_is_sent(form, case, expect_err, field):
    if case != "no_jars":
        form.add(SARDI)
    if case == "no_name":
        form.details(name="")
    elif case == "short_phone":
        form.details(phone="201555")
    elif case == "no_address":
        form.details(how="Local delivery")
    form.send()
    assert form.page.inner_text("#err2") == expect_err
    assert form.in_view("#err2"), "error must be visible next to the Send button"
    if field != "menu":
        assert form.page.evaluate("document.activeElement.id") == field
    assert form.posts == [] and form.whatsapp == []


@pytest.mark.parametrize("phone", ["(201) 446-2837", "+1 201 446 2837", "2014462837", "201-446-2837"])
def test_common_phone_formats_accepted(form, phone):
    form.add(NIMBU); form.details(phone=phone); form.send()
    assert len(form.posts) == 1 and form.posts[0]["phone"] == phone


# ---------- orders ----------

def test_zelle_pickup_order(form):
    form.add(NIMBU, 2); form.add(SARDI)
    form.details(name="Asha Rao", pay="Zelle", zelle_name="ASHA R", notes="Ring bell")
    form.send()
    assert len(form.posts) == 1 and len(form.whatsapp) == 1
    d = form.posts[0]
    assert d["oid"].startswith("AS-") and len(d["oid"]) == 12
    assert (d["items"], d["jars"], d["total"], d["due"]) == ("2 x Nimbu Mirch 8 oz; 1 x Sardi ka Magic 12 oz", 3, 40, "40")
    assert (d["pay"], d["zelleName"], d["how"], d["notes"]) == ("Zelle", "ASHA R", "Pickup", "Ring bell")
    msg = form.wa_message()
    assert form.whatsapp[0].startswith("https://wa.me/12018035576?text=")
    for want in (f"New ASEES order {d['oid']}", "- 2 x Nimbu Mirch 8 oz = $24", "- 1 x Sardi ka Magic 12 oz = $16",
                 "Total: $40", "Name: Asha Rao", "Pickup", "Paying by: Zelle", "Notes: Ring bell"):
        assert want in msg
    p = form.page
    assert p.is_visible("#done") and p.inner_text("#dtot") == "$40" and p.inner_text("#oid") == d["oid"]
    assert p.is_visible("#zelleBox") and not p.is_visible("#venmoBox")
    assert "aseesfoods" in p.inner_text("#zelleBox") and "ASEES FOODS LLC" in p.inner_text("#zelleBox")
    assert p.evaluate("(()=>{const i=document.querySelector('#zelleBox img');return !!i && i.naturalWidth>0})()")
    assert p.is_visible("#walink") and p.get_attribute("#walink", "href") == form.whatsapp[0]


def test_venmo_delivery_order(form):
    form.add(HARI)
    form.details(how="Local delivery", address="5 Test Lane, Tarrytown", pay="Venmo")
    assert not form.page.is_visible("#zn"), "Zelle name box only for Zelle"
    form.send()
    d = form.posts[0]
    assert (d["total"], d["pay"], d["zelleName"], d["how"], d["address"]) == (12, "Venmo", "", "Local delivery", "5 Test Lane, Tarrytown")
    assert "Delivery: 5 Test Lane, Tarrytown" in form.wa_message()
    v = urlparse(form.page.get_attribute("#vlink", "href")); q = parse_qs(v.query)
    assert v.netloc == "venmo.com" and v.path == "/u/Geetu-A"
    assert q == {"txn": ["pay"], "amount": ["12"], "note": [f"ASEES order {d['oid']}"]}
    assert form.page.is_visible("#venmoBox") and not form.page.is_visible("#zelleBox")


def test_special_characters_survive(form):
    form.add(SARDI)
    form.details(name="Rhea D'Souza & Co", notes='Gate code #12 "back" 🙏')
    form.send()
    assert form.posts[0]["name"] == "Rhea D'Souza & Co"
    msg = form.wa_message()
    assert "Name: Rhea D'Souza & Co" in msg and 'Notes: Gate code #12 "back" 🙏' in msg


# ---------- the problems seen in real use ----------

def test_tapping_send_again_never_creates_a_second_order(form):
    """Geeta: WhatsApp did not open, customer taps again."""
    form.add(SARDI); form.details(); form.send()
    assert form.page.inner_text("#go") == "Open WhatsApp again"
    form.send(); form.send()
    form.tap("#walink")
    assert len(form.posts) == 1, "only one order logged"
    assert len(form.whatsapp) >= 3 and len(set(form.whatsapp)) == 1, "same WhatsApp message each time"


def test_next_order_starts_with_empty_cart(form):
    """Amit: second order (Sardi) went in as the leftover Nimbu cart."""
    form.add(NIMBU); form.details(name="Amit Test", phone="(201) 555-0100"); form.send()
    assert form.bar() == ("$0", "No jars yet")
    form.page.fill("#ph", "12015550100"); form.send()
    assert len(form.posts) == 1, "editing details alone must not create an order"
    form.add(SARDI)
    assert form.page.inner_text("#go") == "Send order on WhatsApp"
    assert form.bar() == ("$16", "1 x Sardi ka Magic 12 oz")
    form.send()
    assert len(form.posts) == 2
    assert form.posts[1]["items"] == "1 x Sardi ka Magic 12 oz" and form.posts[1]["total"] == 16
    assert form.posts[1]["oid"] != form.posts[0]["oid"]
    assert "Nimbu" not in form.wa_message(-1)


def test_same_order_after_reload_asks_before_logging_again(form):
    """Shalini: the same 3 jars reached the sheet twice. A resend after a reload must ask first."""
    form.add(NIMBU); form.add(SARDI); form.details(name="Shalini Test", phone="(201) 555-0111"); form.send()
    first = form.posts[0]["oid"]
    form.page.reload(); form.page.wait_for_load_state("networkidle")
    form.add(SARDI); form.add(NIMBU); form.details(name="Shalini Test", phone="201-555-0111"); form.send()
    assert len(form.posts) == 1, "a repeat of the same jars must not be logged on the first tap"
    assert first in form.page.inner_text("#err2") and form.page.is_visible("#err2")
    form.send()
    assert len(form.posts) == 2, "second tap places it as a new order"
    assert form.posts[1]["oid"] != first


def test_repeat_customer_with_different_jars_is_not_asked(form):
    """Amit: repeat customers can order again; only an identical resend is questioned."""
    form.add(NIMBU); form.details(phone="(201) 555-0122"); form.send()
    form.page.reload(); form.page.wait_for_load_state("networkidle")
    form.add(HARI); form.details(phone="(201) 555-0122"); form.send()
    assert len(form.posts) == 2
    assert form.page.is_hidden("#err2")


def test_changing_the_cart_after_the_question_asks_again(form):
    form.add(SARDI); form.details(phone="(201) 555-0133"); form.send()
    form.page.reload(); form.page.wait_for_load_state("networkidle")
    form.add(SARDI); form.details(phone="(201) 555-0133"); form.send()
    assert len(form.posts) == 1
    form.add(SARDI); form.remove(SARDI)   # touched the cart: confirmation resets
    form.send()
    assert len(form.posts) == 1, "still the same jars, so it asks again"


def test_taps_on_plus_buttons_never_hit_another_product(form):
    """Wherever a + button sits on screen, a tap there adds that product or lands on the red bar, never another product."""
    if not form.mobile:
        pytest.skip("phone layout only")
    p = form.page
    vh = p.evaluate("innerHeight")
    for key in (NIMBU, SARDI, HARI):
        for y in range(int(vh * 0.25), vh - 5, 50):
            p.evaluate(f"""(()=>{{const b=document.querySelector('button[data-k="{key}"][data-d="1"]');
                const r=b.getBoundingClientRect(); scrollBy(0, r.top + r.height/2 - {y});}})()""")
            hit = p.evaluate(f"""(()=>{{const b=document.querySelector('button[data-k="{key}"][data-d="1"]').getBoundingClientRect();
                const e=document.elementFromPoint(b.left+b.width/2, b.top+b.height/2); if(!e) return 'none';
                const k=e.closest('button[data-k]'); if(k) return k.dataset.k; return e.closest('.total') ? 'bar' : 'other'}})()""")
            assert hit in (key, "bar"), f"+ for {key} at y={y} hits {hit}"
    assert form.posts == []


def test_order_log_down_still_sends_whatsapp(browser):
    """If Google Sheets is unreachable, the customer can still send the order on WhatsApp."""
    for status in (500, 0):
        f = Form(browser, "iphone", log_status=status)
        f.add(SARDI); f.details(); f.send()
        assert len(f.whatsapp) == 1 and f.page.is_visible("#done") and f.page.is_visible("#walink")
        f.close()


def test_copy_buttons(browser):
    f = Form(browser, "desktop")
    f.ctx.grant_permissions(["clipboard-read", "clipboard-write"])
    f.add(SARDI); f.details(pay="Zelle"); f.send()
    f.tap("#cz"); assert f.page.evaluate("navigator.clipboard.readText()") == "aseesfoods"
    f.tap("#ca"); assert f.page.evaluate("navigator.clipboard.readText()") == "16"
    f.close()


def test_old_error_clears_when_field_is_filled(form):
    """Amit: 'Enter your name.' stayed on screen after autofill filled the name."""
    form.add(HARI); form.details(name="", pay="Venmo"); form.send()
    assert form.page.inner_text("#err2") == "Enter your name."
    form.page.fill("#nm", "Amit Test")          # typing or autofill fires input/change
    assert form.page.is_hidden("#err2") and form.page.inner_text("#err") == ""
    form.send()
    assert len(form.posts) == 1 and form.posts[0]["name"] == "Amit Test"
