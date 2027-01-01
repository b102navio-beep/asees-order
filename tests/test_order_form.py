"""End-to-end tests for the ASEES order form (index.html).

Run:  python3 -m pytest -q tests/            (from the repo root)
Live: ASEES_URL=https://order.aseesfoodsllc.com python3 -m pytest -q tests/

The order log (Apps Script) and WhatsApp are stubbed, so no real order is created.
Each test runs on three screens: iPhone, Android phone and desktop (Chromium engine).
"""
import contextlib
import json
import os
import pathlib
import re
from urllib.parse import unquote

import pytest
from playwright.sync_api import Error as PlaywrightError

ROOT = pathlib.Path(__file__).resolve().parent.parent
URL = os.environ.get("ASEES_URL") or (ROOT / "index.html").as_uri()

DEVICES = {
    "iphone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=3,
                   user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 WhatsApp/2.24"),
    "android": dict(viewport={"width": 393, "height": 851}, is_mobile=True, has_touch=True, device_scale_factor=2.75),
    "desktop": dict(viewport={"width": 1280, "height": 800}),
}

NIMBU, SARDI, HARI = "0|8 oz", "1|12 oz", "2|8 oz"
OG_SET, OG_12 = "3|6 oz (set of 2)", "3|12 oz"
BT_SET, BT_12 = "4|6 oz (set of 2)", "4|12 oz"


def set_sold_out(ctx, names):
    """Which jars are sold out changes from week to week, so each test sets its own list instead of using the live one."""
    def page(route):
        if route.request.resource_type != "document":
            return route.fallback()
        body = (ROOT / "index.html").read_text() if URL.startswith("file:") else route.fetch().text()
        body = re.sub(r"const SOLD_OUT = \[.*?\];", "const SOLD_OUT = " + json.dumps(names) + ";", body)
        route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
    ctx.route(re.compile("^" + re.escape(URL) + r"/?(\?.*)?$"), page)


class Form:
    """Page object for the order form, with the order log and WhatsApp stubbed."""

    def __init__(self, browser, device, log_status=200, query="", sold_out=()):
        self.ctx = browser.new_context(**DEVICES[device])
        self.page = self.ctx.new_page()
        self.mobile = DEVICES[device].get("has_touch", False)
        self.posts, self.visits, self.whatsapp, self.errors = [], [], [], []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))

        def log(route):
            body = json.loads(route.request.post_data)
            if body.get("action") == "visit":
                self.visits.append(body)
                return route.fulfill(status=200, body="ok")
            self.posts.append(body)
            if log_status == 0:
                route.abort()
            else:
                route.fulfill(status=log_status, body="ok")

        self.page.route("**/macros/**", log)
        set_sold_out(self.ctx, list(sold_out))
        self.ctx.route("https://wa.me/**", lambda r: (self.whatsapp.append(r.request.url), r.fulfill(status=200, body="wa")))
        self.page.goto(URL + query)
        self.page.wait_for_load_state("networkidle")

    def tap(self, sel):
        (self.page.tap if self.mobile else self.page.click)(sel)
        self.page.wait_for_timeout(150)

    def add(self, key, n=1):
        for _ in range(n):
            self.tap(f'button[data-k="{key}"][data-d="1"]')

    def remove(self, key):
        self.tap(f'button[data-k="{key}"][data-d="-1"]')

    def details(self, name="Test Customer", phone="(914) 555-0100", how="Pickup", address="", zip_="07401", pay="Zelle", zelle_name="", notes=""):
        p = self.page
        p.fill("#nm", name); p.fill("#ph", phone); p.select_option("#how", how); p.fill("#sz", zip_)
        if address: p.fill("#ad", address)
        p.check(f'input[name="way"][value="{pay}"]')
        if zelle_name: p.fill("#zn", zelle_name)
        if notes: p.fill("#nt", notes)

    def send(self):
        self.tap("#go")
        self.page.wait_for_timeout(300)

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
    assert p.locator(".item").count() == 5
    txt = p.inner_text("#menu")
    for want in ("Nimbu Mirch", "8 oz\n$12.99 Zelle · $13.69 card", "Sardi ka Magic", "12 oz\n$18.99 Zelle · $19.87 card", "Hari Mirch",
                 "OG Masala", "6 oz (set of 2)\n$16.99 Zelle · $17.81 card", "12 oz\n$15.99 Zelle · $16.78 card", "Butter Tomato", "Contains milk"):
        assert want in txt
    assert "10 oz" not in txt and "6 oz\n" not in txt, "6 oz is sold only as a set of two"
    p.evaluate("document.querySelectorAll('img').forEach(i=>i.loading='eager')")
    p.wait_for_timeout(800)
    broken = p.evaluate("[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.src)")
    assert broken == []
    assert p.locator("#pay option").all_text_contents() == ["Zelle", "Credit or debit card"] and "venmo" not in p.content().lower()
    # The Zelle QR waits until the order is sent
    assert p.locator("#pay").input_value() == "Zelle"
    assert not any(i.is_visible() for i in p.locator('img[src="zelle.png"]').all())
    assert "preferred" not in p.content().lower()
    assert form.bar() == ("$0", "No jars yet")


# ---------- cart ----------

def test_cart_totals_and_items_in_bar(form):
    form.add(NIMBU, 2); form.add(SARDI); form.add(HARI)
    assert form.bar() == ("$57.96", "2 x Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz, 1 x Hari Mirch 8 oz")
    form.remove(NIMBU); form.remove(HARI); form.remove(HARI)  # cannot go below zero
    assert form.bar() == ("$31.98", "1 x Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz")


@pytest.mark.parametrize("key,label,price", [(NIMBU, "1 x Nimbu Mirch 8 oz", "$12.99"),
                                             (SARDI, "1 x Sardi ka Magic 12 oz", "$18.99"),
                                             (HARI, "1 x Hari Mirch 8 oz", "$12.99"),
                                             (OG_SET, "1 x OG Masala 6 oz (set of 2)", "$16.99"),
                                             (OG_12, "1 x OG Masala 12 oz", "$15.99"),
                                             (BT_SET, "1 x Butter Tomato 6 oz (set of 2)", "$16.99"),
                                             (BT_12, "1 x Butter Tomato 12 oz", "$15.99")])
def test_each_plus_button_adds_its_own_product(form, key, label, price):
    form.add(key)
    assert form.bar() == (price, label)


# ---------- validation ----------

@pytest.mark.parametrize("case,expect_err,field", [
    ("no_jars", "Add at least one jar.", "menu"),
    ("no_name", "Enter your name.", "nm"),
    ("short_phone", "Enter your WhatsApp number with area code.", "ph"),
    ("no_address", "Enter your delivery address.", "ad"),
    ("no_zip", "Enter a 5-digit ZIP code.", "sz"),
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
    elif case == "no_zip":
        form.details(zip_="")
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
    assert (d["items"], d["jars"], d["total"], d["due"]) == ("2 x Nimbu Mirch 8 oz; 1 x Sardi ka Magic 12 oz", 3, 44.97, "44.97")
    assert (d["pay"], d["zelleName"], d["how"], d["notes"]) == ("Zelle", "ASHA R", "Pickup", "Ring bell")
    msg = form.wa_message()
    assert form.whatsapp[0].startswith("https://wa.me/15512976601?text=")
    for want in (f"New ASEES order {d['oid']}", "- 2 x Nimbu Mirch 8 oz = $25.98", "- 1 x Sardi ka Magic 12 oz = $18.99",
                 "Total: $44.97", "Name: Asha Rao", "Pickup", "Paying by: Zelle", "Notes: Ring bell", "Jars total: $44.97", "Pickup: Free"):
        assert want in msg
    p = form.page
    assert p.is_visible("#done") and p.inner_text("#dtot") == "$44.97" and p.inner_text("#oid") == d["oid"]
    assert p.is_visible("#zelleBox")
    assert "aseesfoods" in p.inner_text("#zelleBox") and "ASEES FOODS LLC" in p.inner_text("#zelleBox")
    assert p.evaluate("(()=>{const i=document.querySelector('#zelleBox img');return !!i && i.naturalWidth>0})()")
    assert p.is_visible("#walink") and p.get_attribute("#walink", "href") == form.whatsapp[0]


def test_local_delivery_order(form):
    form.add(HARI)
    form.details(how="Local delivery", address="5 Test Lane, Allendale")
    form.send()
    d = form.posts[0]
    assert (d["total"], d["pay"], d["zelleName"], d["how"], d["address"]) == (19.99, "Zelle", "", "Local delivery", "5 Test Lane, Allendale, NJ 07401")
    for want in ("Jars total: $12.99", "Delivery charge: $7", "Total: $19.99", "Delivery: 5 Test Lane, Allendale, NJ 07401"):
        assert want in form.wa_message()
    assert form.page.inner_text("#dtot") == "$19.99" and form.page.is_visible("#zelleBox")


def test_special_characters_survive(form):
    form.add(SARDI)
    form.details(name="Rhea D'Souza & Co", notes='Gate code #12 "back" 🙏')
    form.send()
    assert form.posts[0]["name"] == "Rhea D'Souza & Co"
    msg = form.wa_message()
    assert "Name: Rhea D'Souza & Co" in msg and 'Notes: Gate code #12 "back" 🙏' in msg


def test_prices_in_cents_never_show_stray_digits(form):
    """Three of 16.99 is 50.97, not 50.96999999999999, on every button, line and total."""
    for k in (NIMBU, SARDI, HARI, OG_SET, OG_12, BT_SET, BT_12):
        form.add(k, 3)
    p = form.page
    assert p.evaluate(r"(document.body.innerText.match(/\$\d+\.\d+/g)||[]).filter(x=>!/^\$\d+\.\d\d$/.test(x))") == []
    assert ["3 x Butter Tomato 6 oz (set of 2)", "$50.97"] in rows(form, "#sum")
    form.details(); form.send()
    d = form.posts[0]
    assert d["total"] == 332.79 and d["due"] == "332.79" and d["jars"] == 27
    assert "- 3 x Butter Tomato 6 oz (set of 2) = $50.97" in form.wa_message()


def test_og_masala_set_is_one_price_and_two_jars(form):
    form.add(OG_SET, 2); form.add(OG_12); form.details(); form.send()
    d = form.posts[0]
    assert (d["items"], d["jars"], d["total"]) == ("2 x OG Masala 6 oz (set of 2); 1 x OG Masala 12 oz", 5, 49.97)
    assert "- 2 x OG Masala 6 oz (set of 2) = $33.98" in form.wa_message()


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
    assert form.bar() == ("$18.99", "1 x Sardi ka Magic 12 oz")
    form.send()
    assert len(form.posts) == 2
    assert form.posts[1]["items"] == "1 x Sardi ka Magic 12 oz" and form.posts[1]["total"] == 18.99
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
    for key in (NIMBU, SARDI, HARI, OG_SET, OG_12):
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
    f.tap("#ca"); assert f.page.evaluate("navigator.clipboard.readText()") == "18.99"
    assert "Send exactly $18.99." in f.page.inner_text("#zelleBox") and f.page.is_hidden("#ce")
    f.page.click("#zelleBox summary")
    f.tap("#ce"); assert f.page.evaluate("navigator.clipboard.readText()") == "orders@aseesfoodsllc.com"
    f.close()


def test_old_error_clears_when_field_is_filled(form):
    """Amit: 'Enter your name.' stayed on screen after autofill filled the name."""
    form.add(HARI); form.details(name=""); form.send()
    assert form.page.inner_text("#err2") == "Enter your name."
    form.page.fill("#nm", "Amit Test")          # typing or autofill fires input/change
    assert form.page.is_hidden("#err2") and form.page.inner_text("#err") == ""
    form.send()
    assert len(form.posts) == 1 and form.posts[0]["name"] == "Amit Test"


# ---------- pickup, local delivery, drop-off ----------

def test_ways_to_get_the_jars(form):
    p = form.page
    assert p.locator("#how option").all_inner_texts() == ["Ship to me", "Pickup", "Local delivery", "Drop-off (NY and CT)"]
    form.add(NIMBU)
    assert form.bar() == ("$12.99", "1 x Nimbu Mirch 8 oz")
    p.select_option("#how", "Local delivery")
    assert form.bar() == ("$19.99", "1 x Nimbu Mirch 8 oz")
    assert "within 5 miles of Allendale" in p.inner_text("#howMsg") and p.is_visible("#sz")
    p.select_option("#how", "Drop-off (NY and CT)")
    assert form.bar() == ("$12.99", "1 x Nimbu Mirch 8 oz") and not p.is_visible("#ad")
    assert "Free drop-off for customers in New York and Connecticut" in p.inner_text("#howMsg")


def test_drop_off_order(form):
    form.add(SARDI); form.details(how="Drop-off (NY and CT)"); form.send()
    d = form.posts[0]
    assert (d["how"], d["address"], d["total"]) == ("Drop-off (NY and CT)", "07401", 18.99)
    assert "Drop-off (NY and CT), ZIP 07401" in form.wa_message()


@pytest.mark.parametrize("zip_,ok", [("07458", True), ("07446-1234", True), ("10580", False), ("0740", False)])
def test_local_delivery_only_within_five_miles(form, zip_, ok):
    form.add(HARI); form.details(how="Local delivery", address="5 Test Lane", zip_=zip_); form.send()
    assert len(form.posts) == (1 if ok else 0)
    if not ok:
        assert ("more than 5 miles" if len(zip_) >= 5 else "5-digit ZIP") in form.page.inner_text("#err2")


# ---------- shipping ----------

class ShipForm(Form):
    """The form with shipping showing and the price service stubbed. Replies are used in order; the last one repeats."""

    def __init__(self, browser, device, replies):
        self.quotes, self.replies = [], list(replies)
        super().__init__(browser, device)
        self.page.unroute("**/macros/**")

        def log(route):
            body = json.loads(route.request.post_data)
            if body.get("action") == "visit":
                return route.fulfill(status=200, body="ok")
            if body.get("action") != "shipQuote":
                self.posts.append(body)
                return route.fulfill(status=200, body="ok")
            self.quotes.append(body)
            reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
            if reply is None:
                return route.abort()
            route.fulfill(status=200, content_type="application/json", body=json.dumps(reply),
                          headers={"Access-Control-Allow-Origin": "*"})

        self.page.route("**/macros/**", log)
        self.page.goto(URL)
        self.page.wait_for_load_state("networkidle")

    def ship_to(self, street="1 Main St", city="Rye", state="NY", zip_="10580", **kw):
        self.details(how="Ship to me", **kw)
        p = self.page
        p.fill("#sa", street); p.fill("#sc", city); p.select_option("#ss", state); p.fill("#sz", zip_)
        p.wait_for_timeout(1000)


USPS = {"ok": True, "price": 10.83, "service": "USPS Ground Advantage"}


@pytest.fixture(params=list(DEVICES))
def ship(request, browser):
    made = []

    def make(*replies):
        f = ShipForm(browser, request.param, replies or (USPS,))
        made.append(f)
        return f
    yield make
    for f in made:
        assert f.errors == [], f"page errors: {f.errors}"
        f.close()


def test_shipped_order_adds_the_live_price(ship):
    f = ship()
    f.add(NIMBU, 2); f.add(SARDI); f.ship_to(name="Asha Rao")
    assert f.bar() == ("$55.80", "2 x Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz")
    assert f.quotes == [{"action": "shipQuote", "items": "2 x Nimbu Mirch 8 oz; 1 x Sardi ka Magic 12 oz",
                         "state": "NY", "zip": "10580"}], "one request, with no name, phone, street or city"
    f.send()
    d = f.posts[0]
    assert (d["total"], d["due"], d["how"], d["address"]) == (55.8, "55.80", "Ship to me", "1 Main St, Rye, NY 10580")
    for want in ("Shipping (USPS Ground Advantage): $10.83", "Total: $55.80", "Ship to: 1 Main St, Rye, NY 10580"):
        assert want in f.wa_message()
    assert f.page.inner_text("#dtot") == "$55.80"


def test_changing_jars_or_zip_gets_a_new_price(ship):
    f = ship(USPS, dict(USPS, price=11.16), dict(USPS, price=12))
    f.add(NIMBU); f.ship_to()
    assert f.bar()[0] == "$23.82"
    f.add(HARI); assert f.bar()[0] == "$25.98", "the old price must not carry over to different jars"
    f.page.wait_for_timeout(1000); assert f.bar()[0] == "$37.14"
    f.page.fill("#sz", "14202"); f.page.wait_for_timeout(1000)
    assert f.bar()[0] == "$37.98" and len(f.quotes) == 3
    f.page.select_option("#how", "Pickup")
    assert f.bar() == ("$25.98", "1 x Nimbu Mirch 8 oz, 1 x Hari Mirch 8 oz")
    f.send(); assert f.posts[0]["total"] == 25.98 and "Shipping" not in f.wa_message()


@pytest.mark.parametrize("reply", [None, {"ok": False, "error": "We don't ship there yet."}, {"ok": True}])
def test_no_price_means_no_order_until_it_works(ship, reply):
    f = ship(reply, USPS)
    f.add(NIMBU); f.ship_to(); f.send()
    assert f.posts == [] and f.whatsapp == []
    assert ("We don't ship there yet." if reply and "error" in reply else "couldn't get a shipping price") in f.page.inner_text("#err2")
    f.page.wait_for_timeout(500); f.send()
    assert len(f.posts) == 1 and f.posts[0]["total"] == 23.82


def test_any_number_of_jars_can_ship(ship):
    f = ship(USPS, dict(USPS, price=24.5))
    f.add(NIMBU, 3); f.ship_to(); f.add(NIMBU, 4); f.page.wait_for_timeout(1000)
    assert f.quotes[-1]["items"] == "7 x Nimbu Mirch 8 oz" and f.bar()[0] == "$115.43"
    f.send()
    assert f.posts[0]["jars"] == 7 and f.posts[0]["total"] == 115.43


@pytest.mark.parametrize("field,value,msg", [("sa", "", "Enter your street address."), ("sc", "", "Enter your city."),
                                             ("sz", "105", "Enter a 5-digit ZIP code.")])
def test_ship_address_is_required(ship, field, value, msg):
    f = ship()
    f.add(NIMBU); f.ship_to(); f.page.fill("#" + field, value); f.send()
    assert f.page.inner_text("#err2") == msg and f.posts == []
    assert f.page.evaluate("document.activeElement.id") == field


# ---------- Amit: jars, delivery charge and total each shown clearly ----------

def rows(form, table):
    return [[" ".join(c.split()) for c in r.locator("th,td").all_inner_texts()] for r in form.page.locator(f"{table} tr").all()]


def test_charges_are_shown_separately_before_and_after_send(form):
    p = form.page
    assert not p.is_visible("#sumBox")
    form.add(NIMBU, 2); form.add(SARDI)
    form.details(how="Local delivery", address="5 Test Lane")
    want = [["2 x Nimbu Mirch 8 oz", "$25.98"], ["1 x Sardi ka Magic 12 oz", "$18.99"], ["Jars total", "$44.97"],
            ["Delivery charge Local delivery, within 5 miles of Allendale", "$7"], ["Total to pay", "$51.97"]]
    assert rows(form, "#sum") == want
    form.send()
    assert rows(form, "#dsum") == want and p.inner_text("#dtot") == "$51.97" and form.posts[0]["total"] == 51.97


@pytest.mark.parametrize("how,name", [("Pickup", "Pickup"), ("Drop-off (NY and CT)", "Drop-off")])
def test_no_charge_says_free(form, how, name):
    form.add(HARI); form.page.select_option("#how", how)
    got = rows(form, "#sum")
    assert got[1] == ["Jars total", "$12.99"] and got[2][0].startswith(name) and got[2][1] == "Free" and got[3] == ["Total to pay", "$12.99"]


def test_shipping_is_never_shown_as_free_before_the_price_is_in(ship):
    f = ship()
    f.add(NIMBU); f.page.select_option("#how", "Ship to me")
    assert rows(f, "#sum")[2:] == [["Shipping charge", "Price to come"], ["Total before shipping", "$12.99"]]
    assert f.page.inner_text("#totName") == "Before shipping"
    f.ship_to()
    assert rows(f, "#sum")[2:] == [["Shipping charge Shipping (USPS Ground Advantage)", "$10.83"], ["Total to pay", "$23.82"]]
    assert f.page.inner_text("#totName") == "Total"


# ---------- visit counting (track.js) ----------

@pytest.fixture(params=list(DEVICES))
def opened(request, browser):
    made = []

    def make(query):
        made.append(Form(browser, request.param, query=query))
        return made[-1]

    yield make
    for f in made:
        assert not f.errors
        f.ctx.close()


@pytest.mark.parametrize("query,src", [("", "direct"), ("?from=wa", "wa"), ("?from=IG", "ig"), ("?from=p-7k2m9x", "p-7k2m9x"),
                                       ("?from=%3Cb%3Ex", "direct"), ("?from=" + "a" * 30, "direct")])
def test_link_source_is_counted_once_and_saved_with_the_order(opened, query, src):
    f = opened(query)
    assert f.visits == [{"action": "visit", "page": "form", "src": src}]
    f.page.goto(URL); f.page.wait_for_load_state("networkidle")   # same visit, link code gone from the address
    assert len(f.visits) == 1
    f.add(NIMBU); f.details(); f.send()
    assert f.posts[0]["src"] == src


IG_APP = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/22B83 Instagram 360.0.0.30.109 (iPhone16,1; iOS 18_1; en_US)"
FB_APP = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/22B83 [FBAN/FBIOS;FBAV/490.0.0.44.109]"


@pytest.mark.parametrize("path,ua,referrer,src", [
    ("", IG_APP, "", "ig"), ("", None, "https://l.instagram.com/?u=secret", "ig"), ("", FB_APP, "", "fb"), ("", None, "https://lm.facebook.com/", "fb"),
    ("", None, "https://web.whatsapp.com/", "wa"), ("", None, "android-app://com.whatsapp/", "wa"), ("", None, "https://www.google.com/", "google"),
    ("", None, "https://www.google.co.in/", "google"), ("", None, "https://mail.google.com/", "direct"), ("", None, "https://www.bing.com/", "search"),
    ("", None, "https://www.aseesfoodsllc.com/", "store"), ("", None, "https://notinstagram.com/", "direct"), ("", None, "", "direct"),
    ("", None, "https://order.aseesfoodsllc.com/story/", "direct"), ("story/", None, "", "story"), ("story/", None, "https://order.aseesfoodsllc.com/", "direct"),
    ("?from=wa", IG_APP, "", "wa"), ("?from=p-7k2m9x", None, "https://www.google.com/", "p-7k2m9x"), ("b/NM/", None, "https://www.google.com/", "qr")])
def test_plain_link_says_which_app_opened_it(browser, path, ua, referrer, src):
    """The plain link is the one in people's chats and on Instagram, so the page works out the source itself. A marked link always wins."""
    from pathlib import Path
    root, site = Path(__file__).resolve().parent.parent, "https://order.aseesfoodsllc.com/"
    ctx = browser.new_context(**({"user_agent": ua} if ua else {})); page = ctx.new_page(); sent = []

    def serve(route):
        url = route.request.url
        if "/macros/" in url and route.request.post_data:
            sent.append(route.request.post_data)
        f = root / (url.split("?")[0][len(site):] or ".") if url.startswith(site) else None
        f = f / "index.html" if f and f.is_dir() else f
        route.fulfill(path=str(f)) if f and f.is_file() else route.fulfill(status=200, body="")

    ctx.route(lambda u: u.startswith("http"), serve)
    page.add_init_script(f"Object.defineProperty(document, 'referrer', {{get: () => {json.dumps(referrer)}}})")
    page.goto(site + path); page.wait_for_timeout(200)
    assert page.evaluate("asees.src") == src
    layer = page.evaluate("JSON.stringify(dataLayer.map(a=>[...a]))")
    assert "secret" not in layer + "".join(sent)
    if path == "story/" and not referrer:  # the form keeps "story" when it is opened from there
        page.click("#order"); page.wait_for_load_state()
        assert page.evaluate("asees.src") == "story"
    ctx.close()


def test_owner_link_stops_counting_that_device(opened):
    f = opened("?from=owner")
    f.page.goto(URL + "?from=wa"); f.page.wait_for_load_state("networkidle")
    assert f.visits == []


def test_typing_without_sending_sends_nothing(opened):
    f = opened("?from=wa")
    f.add(NIMBU); f.details(name="Asha Rao")
    assert f.posts == [] and "Asha" not in json.dumps(f.visits) and len(f.visits) == 1


def test_google_gets_no_personal_code(browser):
    """On the live address Google sees "personal", never the code in the link or anything typed."""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    live = "https://order.aseesfoodsllc.com/"
    ctx = browser.new_context(); page = ctx.new_page(); tags = []

    def serve(route):
        url = route.request.url
        if "googletagmanager" in url:
            tags.append(url)
        f = root / (url.split("?")[0][len(live):] or "index.html") if url.startswith(live) else None
        route.fulfill(path=str(f)) if f and f.is_file() else route.fulfill(status=200, body="")

    ctx.route(lambda u: u.startswith("http"), serve)
    page.goto(live + "?from=p-7k2m9x"); page.wait_for_timeout(300)
    page.click(f'button[data-k="{HARI}"][data-d="1"]'); page.fill("#nm", "Asha Rao"); page.fill("#ph", "9145550100"); page.select_option("#how", "Pickup"); page.fill("#sz", "07401"); page.click("#go")
    page.wait_for_timeout(500)
    layer = page.evaluate("JSON.stringify(dataLayer.map(a=>[...a]))")
    assert tags == ["https://www.googletagmanager.com/gtag/js?id=G-ZH4BCY0F6Y"]
    assert "utm_source=personal" in layer and "order_sent" in layer
    assert not any(x in layer for x in ("7k2m9x", "Asha", "9145550100", "AS-"))
    ctx.close()


def test_google_is_off_away_from_the_live_address(opened):
    f = opened("?from=wa")
    assert f.page.evaluate("window.dataLayer === undefined")


# ---------- click counting (track.js) ----------

@pytest.fixture
def live(browser):
    """The pages as if on the live address, where Google Analytics is on. Google itself is stubbed."""
    from pathlib import Path
    root, site = Path(__file__).resolve().parent.parent, "https://order.aseesfoodsllc.com/"
    ctx = browser.new_context(); pages = []

    def serve(route):
        url = route.request.url
        f = root / (url.split("?")[0][len(site):] or ".") if url.startswith(site) else None
        if f and f.is_dir():
            f = f / "index.html"
        route.fulfill(path=str(f)) if f and f.is_file() else route.fulfill(status=200, body="")

    ctx.route(lambda u: u.startswith("http"), serve)

    def make(path=""):
        page = ctx.new_page(); page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(site + path); pages.append(page)
        page.taps = lambda: page.evaluate("dataLayer.map(a=>[...a]).filter(a=>a[0]==='event').map(a=>a[1])")
        return page

    yield make
    for p in pages:
        assert not p.errors
    ctx.close()


def test_every_tap_on_a_zelle_order_is_named(live):
    p = live()
    p.click(f'button[data-k="{NIMBU}"][data-d="1"]'); p.click(f'button[data-k="{NIMBU}"][data-d="-1"]'); p.click(f'button[data-k="{BT_SET}"][data-d="1"]')
    p.click(f'button[data-k="{BT_SET}"][data-d="-1"]'); p.click("#go")
    p.click(f'button[data-k="{HARI}"][data-d="1"]'); p.locator(".more").first.click(); p.locator(".more").first.click(); p.locator(".pic").first.click()
    p.locator("#ways label").nth(1).click(); p.locator("#ways label").nth(0).click()
    p.select_option("#how", "Pickup"); p.click("#go"); p.click("#nm"); p.fill("#nm", "Asha Rao"); p.fill("#ph", "9145550100"); p.fill("#sz", "07401")
    with p.context.expect_page():
        p.click("#go")
    p.click("#cz"); p.click("#paid"); p.click("#surveyBtns button")
    assert p.taps() == ["tap_add_nimbu_mirch_8_oz", "tap_remove_nimbu_mirch_8_oz", "tap_add_butter_tomato_6_oz_set_of_2",
                        "tap_remove_butter_tomato_6_oz_set_of_2", "tap_send_order_on_whatsapp", "stopped_no_jars",
                        "tap_add_hari_mirch_8_oz", "tap_about_nimbu_mirch", "tap_close_about_nimbu_mirch", "tap_picture_nimbu_mirch",
                        "tap_pay_card", "tap_pay_zelle", "choose_pickup", "tap_send_order_on_whatsapp", "stopped_name", "tap_field_name",
                        "tap_send_order_on_whatsapp", "order_sent", "tap_copy_zelle_tag", "tap_i_ve_sent_the_payment", "tap_heard_friend_or_family"]


def test_clicks_never_carry_what_was_typed_or_an_order_link(live):
    p = live("?from=p-7k2m9x")
    p.click(f'button[data-k="{HARI}"][data-d="1"]'); p.select_option("#how", "Pickup")
    p.fill("#nm", "Asha Rao"); p.fill("#ph", "9145550100"); p.fill("#sz", "07401"); p.fill("#nt", "ring twice")
    with p.context.expect_page():
        p.click("#go")
    with p.context.expect_page():
        p.click("#walink")
    # Every control on the page, clicked wherever it is, including the ones that hold an order's own link or number.
    p.evaluate("document.addEventListener('click', e => e.preventDefault())")
    for el in p.locator("a:visible, button:visible, input:visible, select:visible, textarea:visible, summary:visible, #done p:visible").all():
        el.click(force=True, timeout=2000) if el.is_visible() else None
    layer = p.evaluate("JSON.stringify(dataLayer.map(a=>[...a]))")
    assert "tap_whatsapp_after_order" in layer and "tap_change_my_order" in layer
    assert not re.search(r"Asha|asha|914555|07401|ring|7k2m9x|AS-|as_\d|wa\.me|#change|http[^\"]*\?(?!utm)", layer), layer
    assert not [t for t in p.taps() if len(t) > 40 or "other" in t]


@pytest.mark.parametrize("path,sel,name", [("b/NM/", ".others a", "tap_open_b_hm"), ("b/NM/", "form button", "tap_check_lot_code"),
                                           ("b/NM/", ".contact a", "tap_email"), ("story/", "#order", "tap_open_order_form")])
def test_other_pages_count_clicks_too(live, path, sel, name):
    p = live(path)
    p.evaluate("document.addEventListener('click', e => e.preventDefault())")
    p.locator(sel).first.click()
    assert p.taps() == [name]


@pytest.mark.parametrize("path", ["", "b/NM/", "b/HM/", "b/SKM/", "story/"])
def test_privacy_policy_link_replaces_the_tracking_note(live, path):
    p = live(path)
    assert "We count visits" not in p.inner_text("body")
    with p.context.expect_page() as opened:
        p.click("text=Privacy policy")
    policy = opened.value
    policy.wait_for_load_state()
    assert policy.url.endswith("/privacy/") and policy.inner_text("h1") == "Privacy policy"
    assert all(x in policy.inner_text("main") for x in ("We count visits", "Google Analytics", "personal link", "only when you send your order"))
    assert policy.evaluate("window.dataLayer === undefined"), "the policy page itself counts nothing"
    assert p.taps() == ["tap_open_privacy"]


def test_policy_button_goes_back_to_the_order_with_the_jars_kept(live):
    p = live()
    p.click(f'button[data-k="{HARI}"][data-d="1"]')
    with p.context.expect_page() as opened:
        p.click("text=Privacy policy")
    with opened.value.expect_event("close"):
        opened.value.click("#order")
    assert p.inner_text("#tot") == "$12.99"


def test_owner_device_clicks_are_not_counted(live):
    p = live("?from=owner")
    p.click(f'button[data-k="{HARI}"][data-d="1"]')
    assert p.evaluate("window.dataLayer === undefined")


def test_shipping_is_the_starting_choice(ship):
    f = ship(); p = f.page
    assert p.locator("#how option").all_inner_texts() == ["Ship to me", "Pickup", "Local delivery", "Drop-off (NY and CT)"]
    assert p.input_value("#how") == "Ship to me" and p.is_visible("#sa") and not p.is_visible("#ad")
    f.add(NIMBU); p.fill("#nm", "Asha Rao"); p.fill("#ph", "9145550100")
    p.fill("#sa", "1 Main St"); p.fill("#sc", "Rye"); p.select_option("#ss", "NY"); p.fill("#sz", "10580"); p.wait_for_timeout(1000)
    assert p.inner_text("#tot") == "$23.82"
    p.select_option("#how", "Pickup")
    assert not p.is_visible("#sa") and p.inner_text("#tot") == "$12.99"


def test_ships_to_48_states_and_dc(form):
    states = form.page.locator("#ss option").evaluate_all("o => o.map(x => x.value)")
    assert len(states) == 50 and states[0] == "" and {"TX", "CA", "DC"} <= set(states) and not {"AK", "HI", "PR"} & set(states)


# ---------- sales features (Dec 25, 2026) ----------

def test_trust_badges_and_benefits_show(form):
    p = form.page
    assert p.locator(".trust li").count() == 4 and p.is_visible(".trust")
    assert [c.locator("ul li").count() for c in p.locator(".item").all()] == [3, 3, 3, 3, 2]
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), "no sideways scrolling"


def test_jar_details_open_and_close_without_touching_the_cart(form):
    p = form.page
    jar = p.locator(".item").nth(0)
    assert not jar.locator(".about").is_visible()
    form.tap(".item:nth-child(1) .more")
    assert jar.locator(".about img").is_visible() and "Good with dal" in jar.inner_text()
    assert jar.locator(".more").get_attribute("aria-expanded") == "true" and form.bar() == ("$0", "No jars yet")
    form.tap(".item:nth-child(1) .more")
    assert not jar.locator(".about").is_visible()


@pytest.mark.parametrize("width", [320, 360, 390, 430])
def test_bar_and_page_fit_narrow_phones(browser, width):
    f = Form(browser, "iphone"); p = f.page
    p.set_viewport_size({"width": width, "height": 700})
    f.add(SARDI, 9)
    for way in ("Zelle", "Credit or debit card"):
        p.check(f'input[name="way"][value="{way}"]')
        assert p.evaluate("document.documentElement.scrollWidth") <= width
        gap = p.evaluate("""(()=>{const right=e=>{const r=document.createRange();r.selectNodeContents(e);return r.getBoundingClientRect().right};
            return document.querySelector('#go').getBoundingClientRect().left-Math.max(...['tot','totName','other'].map(i=>right(document.getElementById(i))))})()""")
        assert gap >= 0, "the total must not run under the button"
    f.close()


def test_add_ons_add_what_is_missing(form):
    p = form.page
    form.add(NIMBU)
    names = p.locator("#addons button").all_inner_texts()
    assert len(names) == 3 and not any("Nimbu" in n for n in names)
    form.tap(f'#addons button[data-k="{SARDI}"]')
    assert form.bar() == ("$31.98", "1 x Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz")
    assert not any("Sardi" in n for n in p.locator("#addons button").all_inner_texts())


def test_big_shipped_orders_pay_the_quoted_price(ship):
    f = ship(); p = f.page
    f.add(SARDI, 6); f.ship_to()  # $108 of jars
    assert f.bar()[0] == "$124.77" and rows(f, "#sum")[3] == ["Total to pay", "$124.77"]
    assert "free shipping" not in p.inner_text("body").lower() and "shipping is free" not in p.inner_text("body").lower()
    f.send()
    assert f.posts[0]["total"] == 124.77 and "$10.83" in f.wa_message()


@pytest.mark.parametrize("how,cost,when", [("Pickup", "Pickup is free.", "ready by"), ("Local delivery", "$7", "ready by"),
                                           ("Drop-off (NY and CT)", "Free drop-off", "ready by")])
def test_date_and_cost_are_shown(form, how, cost, when):
    form.add(NIMBU); form.page.select_option("#how", how)
    msg = form.page.inner_text("#howMsg")
    assert cost in msg and when in msg


def test_shipping_date_skips_weekends_and_holidays(browser):
    f = ShipForm(browser, "desktop", [USPS])
    f.page.clock.set_fixed_time("2026-12-30T12:00:00"); f.page.goto(URL)
    f.add(NIMBU); f.ship_to()
    # Working days from Wed Dec 30: Dec 31, Jan 4, 5 (packed), 6, 7 (first), 8, 11, 12 (last)
    msg = f.page.inner_text("#howMsg")
    assert msg == "Shipping: $10.83 (card $11.30) by USPS Ground Advantage. Estimated arrival: Thu, Jan 7 to Tue, Jan 12."
    f.close()


def test_extra_jar_is_offered_on_the_page_and_makes_one_order(form):
    p = form.page
    form.add(SARDI); form.details(name="Asha Rao")
    assert "so you pay once" in p.inner_text("#addBox")
    form.tap(f'#addons button[data-k="{HARI}"]')
    form.send()
    d, = form.posts
    assert (d["items"], d["jars"], d["total"], d["due"]) == ("1 x Sardi ka Magic 12 oz; 1 x Hari Mirch 8 oz", 2, 31.98, "31.98")
    assert "Total: $31.98" in form.wa_message() and len(form.whatsapp) == 1
    assert p.inner_text("#dtot") == "$31.98" and form.bar()[0] == "$0"
    form.tap("#paid"); assert "Thank you" in p.inner_text("#paidMsg") and len(form.posts) == 1 and not p.is_visible("#paid")


def test_one_tap_on_send_places_the_order(form):
    form.add(NIMBU); form.details(); form.tap("#go")
    assert len(form.posts) == 1 and form.posts[0]["total"] == 12.99 and form.page.locator("dialog").count() == 0


# ---------- less to fill in ----------

@pytest.mark.parametrize("zip_,state", [("10580", "NY"), ("07401", "NJ"), ("90001", "CA"), ("06390", ""), ("20101", "")])
def test_zip_picks_the_state(ship, zip_, state):
    p = ship().page
    p.fill("#sz", zip_)
    assert p.input_value("#ss") == state, "ZIP areas in two states are left to the customer"


def test_zip_never_changes_the_customers_own_state(ship):
    p = ship().page
    p.select_option("#ss", "NY"); p.fill("#sz", "90001")
    assert p.input_value("#ss") == "NY"


def test_returning_customer_only_picks_jars_and_sends(ship):
    f = ship(); p = f.page
    assert not p.is_visible("#meNote")
    f.add(NIMBU); f.ship_to(name="Asha Rao"); f.send()
    p.reload()
    assert p.is_visible("#meNote") and p.input_value("#nm") == "Asha Rao" and p.input_value("#ss") == "NY"
    f.add(SARDI); p.wait_for_timeout(1000); f.send()
    first, second = f.posts
    assert second["items"] == "1 x Sardi ka Magic 12 oz" and second["total"] == 29.82
    assert all(first[k] == second[k] for k in ("name", "phone", "how", "address"))


def test_saved_details_can_be_cleared(form):
    p = form.page
    form.add(NIMBU); form.details(name="Asha Rao", how="Local delivery", address="12 Elm St"); form.send()
    p.reload(); assert p.input_value("#how") == "Local delivery" and p.input_value("#ad") == "12 Elm St"
    form.tap("#meClear")
    assert p.input_value("#nm") == p.input_value("#ph") == p.input_value("#ad") == "" and not p.is_visible("#meNote")
    p.reload(); assert p.input_value("#nm") == "" and not p.is_visible("#meNote")


def test_details_are_not_kept_before_an_order_is_sent(form):
    form.details(name="Asha Rao"); form.page.reload()
    assert form.page.input_value("#nm") == ""


def test_survey_is_one_tap_and_one_answer(form):
    p = form.page
    form.add(NIMBU); form.details(); form.send()
    form.tap("#surveyBtns button:nth-child(3)")
    assert form.posts[1] == {"action": "survey", "oid": form.posts[0]["oid"], "answer": "Instagram"}
    assert not p.is_visible("#surveyBtns") and "Thank you" in p.inner_text("#surveyMsg")
    form.add(HARI); form.send(); assert p.is_visible("#surveyBtns"), "asked again for a new order"


# ---- found in the review before going live

def test_big_order_checks_the_zip(ship):
    f = ship(USPS)
    f.add(SARDI, 6); f.ship_to(zip_="90001"); f.send()
    assert f.posts == [] and "doesn't match the state" in f.page.inner_text("#err")
    f.ship_to(); f.send()
    assert len(f.posts) == 1 and f.posts[0]["total"] == 124.77


@pytest.mark.parametrize("today,ready", [("2027-01-13", "Tue, Jan 19"), ("2026-11-24", "Mon, Nov 30"), ("2027-07-01", "Wed, Jul 7")])
def test_moving_and_observed_holidays_are_skipped(browser, today, ready):
    f = Form(browser, "desktop")
    f.page.clock.set_fixed_time(today + "T12:00:00"); f.page.goto(URL)
    f.add(NIMBU); f.page.select_option("#how", "Pickup")
    assert f"ready by {ready}." in f.page.inner_text("#howMsg")
    f.close()


def test_keyboard_stays_on_the_add_ons(browser):
    f = Form(browser, "desktop"); f.add(NIMBU)
    f.page.focus("#addons button"); f.page.keyboard.press("Enter"); f.page.wait_for_timeout(100)
    assert f.page.evaluate("document.activeElement.parentElement.id") == "addons"
    f.close()


# ---- card payments, on for customers since Dec 27, 2026

def test_customers_can_choose_card_and_zelle_is_first(form):
    p = form.page
    assert p.is_visible("#ways") and p.is_visible("#cardWhy")
    assert p.is_checked('input[name="way"][value="Zelle"]')
    assert p.inner_text("#band") == "Pick your jars, then pay with Apple Pay, Google Pay, card or Zelle."
    form.add(HARI)
    p.check('input[name="way"][value="Credit or debit card"]')
    assert "Apple Pay, Google Pay or card" in p.inner_text("#ways")
    assert form.bar()[0] == "$13.69" and p.inner_text("#go") == "Continue to payment"


def card_form(ship, reply, state="open", filled=True):
    """A filled-in form with the card choice showing. f.card is what the order sheet was asked; f.state is what it says."""
    f = ship(USPS)
    p = f.page
    p.set_default_timeout(8000)
    f.card, f.state = [], state

    def sheet(r):
        d = json.loads(r.request.post_data)
        if not str(d.get("action", "")).startswith("card"):
            return r.fallback()
        f.card.append(d)
        out = reply if d["action"] == "cardOrder" else {"ok": True, "state": f.state}
        r.fulfill(status=200, content_type="application/json", body=json.dumps(out), headers={"Access-Control-Allow-Origin": "*"})
    p.route("**/macros/**", sheet)
    p.route("https://www.aseesfoodsllc.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body="<h1>Shopify</h1>"))
    p.goto(URL)
    f.add(HARI, 2)
    f.add(SARDI)
    if not filled:
        return f
    p.fill("#nm", "Test Customer"); p.fill("#ph", "(914) 555-0100")
    p.fill("#sa", "1 Main St"); p.fill("#sc", "Rye"); p.select_option("#ss", "NY"); p.fill("#sz", "10580")
    p.wait_for_function("document.querySelector('#other').textContent.includes('57.78')")
    return f


PAY_PAGE = {"ok": True, "url": "https://www.aseesfoodsllc.com/1/invoices/x"}


def pay_page(f):
    """One tap on the button, and the customer is on the payment page."""
    f.tap("#go")
    f.page.wait_for_url(PAY_PAGE["url"])


def come_back(f):
    f.page.go_back()
    f.page.wait_for_selector("#done", state="visible")


def orders(f):
    return [o for o in f.posts if "oid" in o and "action" not in o]


def test_card_and_zelle_prices_are_side_by_side_and_card_is_billed_in_full(ship):
    f = card_form(ship, PAY_PAGE)
    assert "$12.99 Zelle" in f.page.inner_text("#menu") and "$13.69 card" in f.page.inner_text("#menu")
    ways = f.page.inner_text("#ways")
    assert "$55.80" in ways and "$57.78" in ways
    assert "higher than Zelle prices" in f.page.inner_text("#cardWhy")
    assert "Costs $1.98 more" in ways and f.page.inner_text("#other") == "By card: $57.78"
    f.page.check("#ways input[value^=Credit]")
    assert "57.78" in f.page.inner_text("#tot") and "55.80" in f.page.inner_text("#other")
    assert "$1.98 more than paying by Zelle" in f.page.inner_text("#sum")
    assert "secured by Shopify" in f.page.inner_text("#cardBox")
    pay_page(f); come_back(f)
    assert f.page.inner_text("#clink") == "Pay $57.78 now"
    assert "higher than Zelle prices" in f.page.inner_text("#cardNote")


def test_card_order_is_placed_only_after_it_is_paid(ship):
    f = card_form(ship, PAY_PAGE)
    p = f.page
    p.check("#ways input[value^=Credit]")
    assert p.inner_text("#go") == "Continue to payment"
    pay_page(f)
    assert not orders(f) and not f.whatsapp
    come_back(f); p.wait_for_timeout(500)
    assert f.card[0]["action"] == "cardOrder" and f.card[0]["total"] == 57.78 and len(f.card[0]["key"]) == 24
    assert any(d["action"] == "cardStatus" for d in f.card)
    # not paid: no order, no WhatsApp message, and the jars are still in the cart
    assert not f.whatsapp and not orders(f) and not p.is_visible("#walink") and not p.is_visible("#survey")
    assert "only once your card payment goes through" in p.inner_text("#done")
    p.wait_for_function("document.querySelector('#tot').textContent === '$57.78'")  # the shipping price is asked again
    f.state = "paid"
    p.wait_for_selector("#walink", state="visible", timeout=9000)
    assert "Paid" in p.inner_text("#dhead") and "confirmed" in p.inner_text("#cardOk")
    assert not p.is_visible("#cardPay") and not p.is_visible("#paid") and p.is_visible("#survey") and p.inner_text("#tot") == "$0"
    f.tap("#walink")
    p.wait_for_timeout(300)
    assert "PAID by card" in f.wa_message() and "$57.78" in f.wa_message() and "PENDING" not in f.wa_message()
    assert not orders(f)  # the order sheet saves it itself


def test_card_customer_can_go_back_and_pay_by_zelle(ship):
    f = card_form(ship, PAY_PAGE)
    p = f.page
    p.check("#ways input[value^=Credit]")
    pay_page(f); come_back(f)
    f.tap("#cardBack")
    p.wait_for_timeout(300)
    assert f.card[-1]["action"] == "cardCancel" and f.card[-1]["key"] == f.card[0]["key"] and not p.is_visible("#done")
    p.check("#ways input[value=Zelle]")
    f.send()
    assert len(f.whatsapp) == 1 and "$55.80" in f.wa_message() and "PAYMENT PENDING" in f.wa_message()
    assert len(orders(f)) == 1 and orders(f)[0]["oid"] != f.card[0]["oid"]


def test_changed_card_order_keeps_its_number(ship):
    f = card_form(ship, PAY_PAGE)
    f.page.check("#ways input[value^=Credit]")
    pay_page(f); come_back(f)
    f.page.fill("#nt", "Ring the bell"); f.page.wait_for_timeout(1000)
    pay_page(f)
    a, b = [d for d in f.card if d["action"] == "cardOrder"]
    assert a["oid"] == b["oid"] and a["key"] == b["key"] and b["notes"] == "Ring the bell"


def test_paid_card_order_is_confirmed_on_return(ship):
    f = card_form(ship, PAY_PAGE); p = f.page
    p.check("#ways input[value^=Credit]")
    pay_page(f); f.state = "paid"; come_back(f)
    p.wait_for_selector("#cardOk", state="visible")
    assert "$57.78" in p.inner_text("#cardOk") and p.inner_text("#tot") == "$0" and not orders(f)
    p.reload(); assert not p.is_visible("#done"), "a finished order doesn't come back"


@pytest.mark.parametrize("reply", [{"ok": False}, {"ok": True, "url": "https://aseesfoodsllc.com.evil.test/x"}])
def test_card_page_down_places_nothing(ship, reply):
    f = card_form(ship, reply)
    f.page.check("#ways input[value^=Credit]")
    f.send()
    f.page.wait_for_function("document.querySelector('#cardMsg').textContent.includes('placed yet')")
    assert not f.page.is_visible("#clink") and f.page.is_visible("#cardAgain") and not f.whatsapp and not orders(f)


def test_zelle_customer_is_told_payment_confirms_the_order(form):
    form.add(HARI)
    form.details()
    assert "confirmed once we receive your Zelle payment" in form.page.inner_text("#zelleWhy")
    form.send()
    assert "confirmed once we receive your Zelle payment" in form.page.inner_text("#zelleBox")
    assert "PAYMENT PENDING" in form.wa_message() and len(form.posts) == 1


# ---------- card customers give only a ZIP here, and the rest on Shopify's page (Amit, Dec 27, 2026) ----------

def card_only(ship, how, zip_):
    """A new customer who picks card first. They see no name, phone, street or city."""
    f = card_form(ship, PAY_PAGE, filled=False); p = f.page
    p.check("#ways input[value^=Credit]")
    p.select_option("#how", how)
    for hidden in ("#nm", "#ph", "#ad", "#sa", "#sc", "#ss", "#zn"):
        assert not p.is_visible(hidden), hidden
    p.fill("#sz", zip_); p.wait_for_timeout(1000)
    return f


@pytest.mark.parametrize("how,zip_,address,total", [("Ship to me", "10580", "NY 10580", 57.78), ("Local delivery", "07450", "07450", 53.83),
                                                    ("Pickup", "07401", "07401", 46.62), ("Drop-off (NY and CT)", "10001", "10001", 46.62)])
def test_card_customer_types_only_a_zip(ship, how, zip_, address, total):
    f = card_only(ship, how, zip_)
    pay_page(f)
    d = f.card[0]
    assert (d["name"], d["phone"], d["address"], d["how"], d["total"]) == ("", "", address, how, total)
    f.state = "paid"; come_back(f); f.page.wait_for_selector("#walink", state="visible")
    f.tap("#walink"); f.page.wait_for_timeout(300)
    assert "Name:" not in f.wa_message() and "WhatsApp:" not in f.wa_message() and zip_ in f.wa_message()


@pytest.mark.parametrize("how", ["Ship to me", "Local delivery", "Pickup", "Drop-off (NY and CT)"])
def test_card_order_needs_a_zip(ship, how):
    f = card_only(ship, how, ""); f.send()
    assert f.page.inner_text("#err2") == "Enter a 5-digit ZIP code." and not f.card


@pytest.mark.parametrize("how,zip_,msg", [("Ship to me", "99501", "We don't ship to that ZIP code yet."), ("Local delivery", "10580", "more than 5 miles")])
def test_card_order_outside_the_area_is_stopped(ship, how, zip_, msg):
    f = card_only(ship, how, zip_); f.send()
    assert msg in f.page.inner_text("#err2") and not f.card


def test_card_customer_picks_a_state_only_when_the_zip_crosses_a_state_line(ship):
    f = card_only(ship, "Ship to me", "05501"); p = f.page
    assert p.is_visible("#ss"); f.send()
    assert p.inner_text("#err2") == "Choose your state." and not f.card
    p.select_option("#ss", "MA"); p.wait_for_timeout(1000); pay_page(f)
    assert f.card[0]["address"] == "MA 05501"


def test_saved_details_are_never_sent_with_a_card_order(ship):
    f = card_form(ship, PAY_PAGE); p = f.page
    p.check("#ways input[value^=Credit]"); pay_page(f)
    sent = json.dumps(f.card[0])
    assert not any(x in sent for x in ("Test Customer", "555-0100", "1 Main St", "Rye"))


def test_going_back_to_zelle_keeps_what_was_typed(ship):
    f = card_form(ship, PAY_PAGE); p = f.page
    p.check("#ways input[value^=Credit]"); assert not p.is_visible("#nm")
    p.check("#ways input[value=Zelle]")
    assert p.is_visible("#nm") and p.input_value("#nm") == "Test Customer" and p.input_value("#sa") == "1 Main St"
    f.send()
    assert f.posts[-1]["address"] == "1 Main St, Rye, NY 10580" and len(f.quotes) == 1, "the shipping price is not asked again"


def test_zip_saved_by_the_older_form_is_kept(form):
    p = form.page
    p.evaluate("""localStorage.setItem("asees_me", JSON.stringify({nm:"Asha Rao",ph:"9145550100",how:"Local delivery",ad:"12 Elm St",dz:"07450",sa:"",sc:"",ss:"",sz:"",zn:""}))""")
    p.reload(); assert p.input_value("#sz") == "07450"


@pytest.mark.parametrize("device", list(DEVICES))
def test_story_link_opens_and_returns_to_the_same_order(browser, device):
    """The story opens beside the form, and its button comes back to the jars already picked."""
    ctx = browser.new_context(**DEVICES[device])
    site = os.environ.get("ASEES_URL", "https://order.test").rstrip("/")
    if not os.environ.get("ASEES_URL"):
        def serve(route):
            path = route.request.url[len(site):].split("?")[0].lstrip("/")
            file = ROOT / (path + "index.html" if path == "" or path.endswith("/") else path)
            route.fulfill(path=str(file)) if file.is_file() else route.fulfill(status=404)
        ctx.route(site + "/**", serve)
    ctx.route("https://script.google.com/**", lambda r: r.fulfill(status=200, body="ok"))
    form = ctx.new_page()
    form.goto(site + "/")
    form.get_by_role("button", name="Add one Hari Mirch 8 oz", exact=True).click()
    with ctx.expect_page() as opened:
        form.get_by_role("link", name="Read our story").click()
    story = opened.value
    assert story.get_by_role("heading", name="Our Story").is_visible()
    assert "And so, Asees Foods was born." in story.inner_text("main")
    assert story.evaluate("document.documentElement.scrollWidth <= innerWidth")
    with story.expect_event("close"):
        # The tab can close before Playwright's click returns. The close event is what is checked.
        with contextlib.suppress(PlaywrightError):
            story.get_by_role("link", name="Go to the order form").click()
    assert form.locator("#o28oz").inner_text() == "1"
    ctx.close()


# ---------- local delivery address ----------

@pytest.mark.parametrize("typed,zip_,want", [
    ("5 Test Lane", "07450", "5 Test Lane, Ridgewood, NJ 07450"),
    ("5 Test Lane, Ridgewood", "07450", "5 Test Lane, Ridgewood, NJ 07450"),
    ("5 Test Lane, ridgewood, NJ 07450", "07450", "5 Test Lane, Ridgewood, NJ 07450"),
    ("5 Test Lane, Apt 2, Ridgewood nj", "07450", "5 Test Lane, Apt 2, Ridgewood, NJ 07450"),
    ("5 Ridgewood Ave", "07450", "5 Ridgewood Ave, Ridgewood, NJ 07450"),
    ("12 Elm St, Upper Saddle River", "07458", "12 Elm St, Upper Saddle River, Saddle River, NJ 07458"),
])
def test_local_delivery_address_is_complete_for_shopify(form, typed, zip_, want):
    form.add(HARI); form.details(how="Local delivery", address=typed, zip_=zip_); form.send()
    assert form.posts[0]["address"] == want
    # The pattern the order sheet's script (shopAddress_) needs; without it Shopify saves no address at all.
    assert re.match(r"^(.+),\s*([^,]+),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)$", want)
    assert f"Delivery: {want}" in form.wa_message()


# ---------- sold out ----------

@pytest.mark.parametrize("device", list(DEVICES))
def test_sold_out_jars_are_shown_but_cannot_be_added(browser, device):
    names = ["Nimbu Mirch", "Sardi ka Magic"]
    f = Form(browser, device, sold_out=names); p = f.page
    assert p.locator(".item").count() == 5
    for card in p.locator(".item").all():
        out = card.locator("h3").inner_text() in names
        assert card.get_by_text("Sold out for now").count() == (card.locator(".sz").count() if out else 0)
        assert (card.locator("button[data-k]:visible").count() == 0) == out
    f.add(HARI)
    offered = " ".join(p.locator("#addons button").all_inner_texts())
    assert offered and not any(n in offered for n in names)
    f.details(); f.send()
    assert f.posts[0]["items"] == "1 x Hari Mirch 8 oz" and f.errors == []
    f.close()


@pytest.mark.parametrize("path,typed,says", [
    ("b/NM/", "LOT: NM-261228-1", "Nimbu Mirch, made on Monday, December 28, 2026, the first batch that day."),
    ("b/SKM/", "sm-261228-2", "Sardi ka Magic, made on Monday, December 28, 2026, the second batch that day."),
    ("b/SKM/", "L-SK-26353-A", "Sardi ka Magic, made on Saturday, December 19, 2026, the first batch that day."),
    ("b/HM/", "NM-261228-1", "Nimbu Mirch, made on Monday, December 28, 2026, the first batch that day. This page is for Hari Mirch."),
    ("b/HM/", "HM-261331-1", "The date in that number isn’t a real date. Please check your jar again."),
    ("b/HM/", "hello", "That doesn’t look like a batch number. It looks like HM-261228-1."),
])
def test_jar_page_reads_the_batch_number(browser, path, typed, says):
    """The bottom sticker writes NM-261228-1; jars with a back label have L-NM-26353-A. Both work."""
    page = browser.new_page()
    page.goto((os.environ.get("ASEES_URL") or ROOT.as_uri()).rstrip("/") + "/" + path + ("" if os.environ.get("ASEES_URL") else "index.html"))
    page.fill("#lotin", typed)
    page.click("#f button")
    assert page.inner_text("#out") == says
    page.close()
