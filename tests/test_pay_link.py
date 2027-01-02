"""Paying for a placed order from the link on its invoice: index.html opened by #pay=<order #>.<key>.

The order sheet's script (PayLink.gs) is stubbed here with the answers it gives. Its own tests are kept with the script.
"""
import json
import re

import pytest

from test_order_form import DEVICES, URL, Form

OID, KEY = "AS-1229-ABCD", "0123456789abcdef01234567"
SHOP = "https://www.aseesfoodsllc.com/pay/abc"


def pay(**kw):
    return dict(ok=True, pay={**dict(oid=OID, state="open", no="1099", items=["2 x Nimbu Mirch 8 oz", "1 x <b>Sardi</b> ka Magic 12 oz"], zelle=44.97, card=46.62), **kw})


class Pay(Form):
    def __init__(self, browser, device, **answers):
        self.answers, self.asked, self.fail = answers, [], False
        super().__init__(browser, device)

        def script(route):
            body = json.loads(route.request.post_data)
            if body.get("action") not in self.answers:
                return route.fulfill(status=200, body="ok")
            self.asked.append(body)
            if self.fail:
                return route.abort()
            a = self.answers[body["action"]]
            a = a.pop(0) if isinstance(a, list) else a
            route.fulfill(status=200, content_type="application/json", body=json.dumps(a), headers={"Access-Control-Allow-Origin": "*"})

        self.page.unroute("**/macros/**")
        self.page.route("**/macros/**", script)
        self.ctx.route(re.compile(r"^https://(www\.aseesfoodsllc\.com|evil\.example)/"), lambda r: r.fulfill(status=200, content_type="text/html", body="<p>payment page</p>"))
        self.open()

    def open(self):
        self.page.goto("about:blank")
        self.page.goto(f"{URL}#pay={OID}.{KEY}")
        self.page.wait_for_function("document.getElementById('chgMsg').textContent !== 'Opening your order...'")

    def text(self, sel):
        return self.page.inner_text(sel)

    def seen(self, sel):
        return self.page.locator(sel).first.is_visible()


@pytest.fixture(params=list(DEVICES))
def opened(browser, request):
    made = []

    def make(**kw):
        made.append(Pay(browser, request.param, **kw))
        return made[-1]
    yield make
    for p in made:
        assert p.errors == []
        p.ctx.close()


def test_both_ways_to_pay(opened):
    p = opened(payGet=pay())
    box = p.text("#chgTop")
    assert p.text("#chgHead") == "Pay for order 1099" and "Zelle, $44.97" in box and "Zelle tag: aseesfoods" in box
    assert "Please write 1099 in the note" in box and "Apple Pay, Google Pay or card, $46.62" in box and p.text("#payCard") == "Pay $46.62 now"
    assert "1 x <b>Sardi</b> ka Magic 12 oz" in box  # shown as text, never as page code
    assert p.asked == [dict(action="payGet", oid=OID, key=KEY)]
    assert not any(p.seen(x) for x in ("#menu", "#go", "#done", "#chgCancel", ".total"))
    assert p.page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert p.posts == []
    for b in ("#payCopy", "#payCard"):  # words you can read on the button
        assert p.page.evaluate("s => { const c = getComputedStyle(document.querySelector(s)); return c.color !== c.backgroundColor }", b)


def test_goes_to_the_payment_page_with_the_price_shown(opened):
    p = opened(payGet=pay(), payCard=dict(ok=True, url=SHOP))
    p.tap("#payCard")
    p.page.wait_for_url(SHOP)
    assert p.asked[-1] == dict(action="payCard", oid=OID, key=KEY, total=46.62)


@pytest.mark.parametrize("url", [None, "https://evil.example/pay", "javascript:alert(1)"])
def test_never_goes_to_another_site(opened, url):
    p = opened(payGet=pay(), payCard=dict(ok=True, url=url))
    p.tap("#payCard")
    assert "pay by Zelle" in p.text("#payErr") and p.page.url.startswith(URL) and p.page.is_enabled("#payCard")


def test_new_price_is_shown_before_paying(opened):
    p = opened(payGet=pay(), payCard=[dict(ok=False, state="price", pay=pay(zelle=57.96, card=60.00)["pay"]), dict(ok=True, url=SHOP)])
    p.tap("#payCard")
    assert "just updated" in p.text("#chgMsg") and p.text("#payCard") == "Pay $60.00 now" and p.page.url.startswith(URL)
    p.tap("#payCard")
    p.page.wait_for_url(SHOP)
    assert p.asked[-1]["total"] == 60


@pytest.mark.parametrize("state, head", [("paid", "This order is paid"), ("cancelled", "This order is cancelled"), ("ask", "Please message us")])
def test_nothing_to_pay(opened, state, head):
    p = opened(payGet=dict(ok=True, pay=dict(oid=OID, state=state)))
    assert p.text("#chgHead") == head and not p.seen("#payCard") and "wa.me/15512976601" in p.page.inner_html("#chgBtns")


def test_paid_while_the_page_was_open(opened):
    p = opened(payGet=pay(), payCard=dict(ok=False, state="paid"))
    p.tap("#payCard")
    assert p.text("#chgHead") == "This order is paid" and not p.seen("#payCard")


def test_wrong_key(opened):
    p = opened(payGet=dict(ok=False, state="gone"))
    assert "can't find this order" in p.text("#chgHead") and not p.seen("#payCard")


def test_no_connection_then_try_again(opened):
    p = opened(payGet=pay(), payCard=dict(ok=False, error="Your order is still being saved."))
    p.tap("#payCard")
    assert p.text("#payErr") == "Your order is still being saved."
    p.fail = True
    p.open()
    assert "couldn't open" in p.text("#chgMsg")
    p.fail = False
    p.tap("#payRetry")
    assert p.text("#chgHead") == "Pay for order 1099"


def test_no_number_yet(opened):
    p = opened(payGet=pay(no=""))
    assert p.text("#chgHead") == "Pay for your order" and "in the note" not in p.text("#chgTop")
