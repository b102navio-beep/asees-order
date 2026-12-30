"""Changing or cancelling a placed order: index.html opened by its private link, #change=<order #>.<key>.

The order sheet's script (OrderChange.gs) is stubbed here with the answers it gives. Its own tests are kept with the script.
"""
import json

import pytest

from test_order_form import DEVICES, HARI, NIMBU, SARDI, URL, Form

OID, KEY = "AS-1229-ABCD", "0123456789abcdef01234567"
NAMES = {"nimbu mirch 8 oz": 12.99, "sardi ka magic 12 oz": 18.99, "hari mirch 8 oz": 12.99, "og masala 6 oz (set of 2)": 16.99,
         "og masala 12 oz": 15.99, "butter tomato 6 oz (set of 2)": 16.99, "butter tomato 12 oz": 15.99}


def order(**kw):
    o = dict(oid=OID, state="open", name="Test Customer", items=[dict(key="nimbu mirch 8 oz", name="Nimbu Mirch 8 oz", n=2)], total=25.98,
             how="Pickup", place=dict(street="", city="", state="NJ", zip="07401"), ship=0, prices=dict(NAMES), card=False, paid=False,
             sent=False, got=0, rev="r1")
    o.update(kw)
    o["due"] = round(o["total"] - o["got"], 2)  # as the script works it out
    return o


class Change(Form):
    """The form opened by the link. `answers` is what the script says to each action; a list is used one by one."""

    def __init__(self, browser, device, first, sold_out=(), **answers):
        self.answers = {"orderGet": first, **answers}
        self.asked = []
        self.fail = False
        super().__init__(browser, device, query="?changetest=1", sold_out=sold_out)

        def script(route):
            body = json.loads(route.request.post_data)
            if body.get("action") not in self.answers:
                return route.fulfill(status=200, body="ok")
            self.asked.append(body)
            if self.fail:
                return route.abort()
            a = self.answers[body["action"]]
            if isinstance(a, list):
                a = a.pop(0)
            route.fulfill(status=200, content_type="application/json", body=json.dumps(a), headers={"Access-Control-Allow-Origin": "*"})

        self.page.unroute("**/macros/**")
        self.page.route("**/macros/**", script)
        self.page.goto("about:blank")
        self.page.goto(f"{URL}?changetest=1#change={OID}.{KEY}")
        self.page.wait_for_function("document.getElementById('chgMsg').textContent !== 'Opening your order...'")
        self.page.wait_for_timeout(150)

    def last(self):
        return self.asked[-1]

    def text(self, sel):
        return self.page.inner_text(sel)

    def seen(self, sel):
        return self.page.locator(sel).first.is_visible()


def ok(**kw):
    return dict(ok=True, order=order(**kw))


@pytest.fixture(params=list(DEVICES))
def device(request):
    return request.param


@pytest.fixture
def opened(browser, device):
    made = []

    def make(first, **kw):
        c = Change(browser, device, first, **kw)
        made.append(c)
        return c
    yield make
    for c in made:
        assert c.errors == [], c.errors
        c.close()


def test_link_opens_the_order_without_what_it_does_not_need(opened):
    c = opened(ok())
    assert c.asked[0] == {"action": "orderGet", "oid": OID, "key": KEY}
    assert "Change your order" in c.text("#chgTop") and OID in c.text("#chgTop") and "Not paid yet" in c.text("#chgTop")
    assert c.bar()[0] == "$25.98" and c.text('[data-k="0|8 oz"] ~ output') == "2"
    assert c.text("#go") == "Save my changes" and c.seen("#chgCancel")
    for gone in ("#nm", "#ph", "#pay", "#zn", "#nt", "#survey", 'input[name="way"]'):
        assert not c.seen(gone), gone


def test_unpaid_order_changes_and_shows_the_new_amount(opened):
    c = opened(ok(), orderChange=ok(items=[dict(key="sardi ka magic 12 oz", name="Sardi ka Magic 12 oz", n=1)], total=31.98))
    c.remove(NIMBU); c.add(SARDI)
    assert c.bar()[0] == "$31.98" and "It was $25.98" in c.text("#chgDue")
    c.send()
    assert c.last() == {"oid": OID, "key": KEY, "rev": "r1", "sent": False, "action": "orderChange", "how": "Pickup", "total": 31.98,
                        "items": "1 x Nimbu Mirch 8 oz; 1 x Sardi ka Magic 12 oz", "place": {"street": "", "city": "", "state": "", "zip": "07401"}}
    assert c.text("#dhead") == "Your order is changed" and c.text("#zamt") == "$31.98" and c.seen("#zelleBox")
    assert not c.seen("#chgSentBox")  # the tick belongs to the form, not to the result
    assert not c.seen("#go") and not c.seen("#chgCancel") and not c.seen("#survey") and c.whatsapp == []


def test_paid_zelle_order_pays_only_the_difference(opened):
    c = opened(ok(paid=True, got=25.98), orderChange=ok(paid=True, got=25.98, total=38.97, due=12.99))
    c.add(HARI)
    assert "You have paid $25.98. Still to pay: $12.99." in c.text("#chgDue") and not c.seen("#chgSentBox")
    c.send()
    assert c.text("#zamt") == "$12.99" and "pay the other $12.99" in c.text("#done")


def test_paid_order_made_smaller_says_what_is_refunded(opened):
    c = opened(ok(paid=True, got=25.98), orderChange=ok(paid=True, got=25.98, total=12.99, due=-12.99))
    c.remove(NIMBU)
    assert "We refund you $12.99" in c.text("#chgDue")
    c.send()
    assert "We'll refund you $12.99 by Zelle" in c.text("#done") and not c.seen("#zelleBox") and not c.seen("#cardPay")


def test_card_order_gets_a_link_for_the_difference(opened):
    prices = {**NAMES, "nimbu mirch 8 oz": 13.53}
    pay = "https://www.aseesfoodsllc.com/pay/abc"
    c = opened(ok(card=True, paid=True, total=27.06, got=27.06, prices=prices),
               orderChange=ok(card=True, paid=True, total=40.59, got=27.06, due=13.53, pay=pay))
    assert c.bar()[0] == "$27.06"
    c.add(NIMBU)
    assert c.bar()[0] == "$40.59"
    c.send()
    assert c.last()["total"] == 40.59 and not c.seen("#zelleBox")
    assert c.text("#clink") == "Pay $13.53 now" and c.page.get_attribute("#clink", "href") == pay


@pytest.mark.parametrize("pay", [None, "https://evil.example/pay", "javascript:alert(1)"])
def test_card_difference_without_a_good_link_promises_one(opened, pay):
    o = dict(card=True, paid=True, total=40.0, got=27.06, due=12.94)
    c = opened(ok(card=True, paid=True, total=27.06, got=27.06), orderChange=ok(**o, **({"pay": pay} if pay else {})))
    c.add(NIMBU); c.send()
    assert not c.seen("#clink") and "payment link on WhatsApp" in c.text("#cardMsg")


def test_already_sent_zelle_counts_as_paid(opened):
    c = opened(ok(), orderChange=ok(sent=True, got=25.98, total=38.97, due=12.99))
    c.page.check("#chgSent"); c.add(HARI)
    assert "Still to pay: $12.99" in c.text("#chgDue")
    c.send()
    assert c.last()["sent"] is True and "already sent $25.98" in c.text("#done")


def test_kept_shipping_price_until_the_boxes_or_zip_change(opened):
    place = dict(street="1 Test St", city="Los Angeles", state="CA", zip="90001")
    c = opened(ok(how="Ship to me", place=place, ship=11.5, total=37.48), orderChange=ok(total=38.48))
    assert c.bar()[0] == "$37.48" and c.page.input_value("#sa") == "1 Test St" and c.page.input_value("#sc") == "Los Angeles"
    assert not any(a["action"] != "orderGet" for a in c.asked)
    c.page.fill("#sa", "2 Test St"); c.send()
    assert c.last()["place"]["street"] == "2 Test St" and c.last()["total"] == 37.48


@pytest.mark.parametrize("card,ship", [(False, 7), (True, 7.32)])
def test_kept_local_delivery_price(opened, card, ship):
    place = dict(street="5 Test Lane, Ridgewood", city="Ridgewood", state="NJ", zip="07450")
    c = opened(ok(how="Local delivery", place=place, ship=ship, total=25.98 + ship, card=card, paid=card, got=25.98 + ship if card else 0))
    assert c.bar()[0] == f"${25.98 + ship:.2f}"
    c.page.select_option("#how", "Pickup"); assert c.bar()[0] == "$25.98"
    c.page.select_option("#how", "Local delivery"); assert c.bar()[0] == f"${25.98 + ship:.2f}"


def test_new_delivery_on_a_card_order_covers_the_card_fee(opened):
    c = opened(ok(card=True, paid=True, got=25.98))
    c.page.select_option("#how", "Local delivery")
    assert c.bar()[0] == "$33.19"


def test_a_different_price_is_shown_before_it_is_accepted(opened):
    c = opened(ok(), orderChange=[dict(ok=False, state="price", total=39.97, ship=0), ok(total=39.97)])
    c.add(HARI); c.send()
    assert "The new total is $39.97" in c.text("#err2") and not c.seen("#done")
    assert c.text("#go") == "Save my changes" and c.page.is_enabled("#go")
    c.send()
    assert c.seen("#done")


def test_stale_page_reloads_the_order(opened):
    c = opened(ok(), orderChange=dict(ok=False, state="stale", order=order(paid=True, got=25.98, rev="r2")))
    c.add(HARI); c.send()
    assert "just updated" in c.text("#err2") and c.bar()[0] == "$25.98" and "You have paid $25.98" in c.text("#chgTop")


@pytest.mark.parametrize("state,head", [("packed", "Your jars are packed"), ("cancelled", "This order is cancelled"), ("ask", "Please message us")])
def test_closed_orders_cannot_be_changed(opened, state, head):
    c = opened(dict(ok=True, order=dict(oid=OID, state=state)))
    assert c.text("#chgHead") == head and not c.seen("#go") and not c.seen("#menu") and not c.seen("#chgCancel")
    assert "wa.me/15512976601" in c.page.inner_html("#chgBtns")


def test_wrong_key(opened):
    c = opened(dict(ok=False, state="gone"))
    assert "can't find this order" in c.text("#chgHead") and not c.seen("#go")


def test_packed_while_the_page_was_open(opened):
    c = opened(ok(), orderChange=dict(ok=False, state="packed", order=dict(oid=OID, state="packed")))
    c.add(HARI); c.send()
    assert c.text("#chgHead") == "Your jars are packed" and not c.seen("#go")


def test_no_connection_can_be_tried_again(opened):
    c = opened(ok(), orderChange=ok(total=38.97))
    c.add(HARI); c.fail = True; c.send(); c.page.wait_for_timeout(300)
    assert "couldn't reach" in c.text("#err2") and c.page.is_enabled("#go") and c.bar()[0] == "$38.97"
    c.fail = False; c.send()
    assert c.seen("#done")


def test_nothing_changed_and_no_jars_send_nothing(opened):
    c = opened(ok(), orderChange=ok())
    c.send()
    assert c.text("#err2") == "Nothing has changed yet."
    c.remove(NIMBU); c.remove(NIMBU); c.send()
    assert "Keep at least one jar" in c.text("#err2") and len(c.asked) == 1


def test_cancel_unpaid_needs_a_second_tap(opened):
    c = opened(ok(), orderCancel=dict(ok=True, order=dict(oid=OID, state="cancelled", got=0)))
    c.tap("#chgCancel")
    assert "nothing to refund" in c.text("#chgTop") and len(c.asked) == 1 and not c.seen("#go")
    c.tap("#chgNo")
    assert c.seen("#go") and c.bar()[0] == "$25.98"
    c.tap("#chgCancel"); c.tap("#chgYes")
    assert c.last() == {"oid": OID, "key": KEY, "rev": "r1", "sent": False, "action": "orderCancel"}
    assert c.text("#chgHead") == "Your order is cancelled" and "don't send a payment" in c.text("#chgMsg")


def test_cancel_paid_says_the_refund(opened):
    c = opened(ok(paid=True, got=25.98), orderCancel=dict(ok=True, order=dict(oid=OID, state="cancelled", got=25.98)))
    c.tap("#chgCancel")
    assert "$25.98 is refunded by Zelle" in c.text("#chgMsg")
    c.tap("#chgYes")
    assert "We'll refund you $25.98 by Zelle" in c.text("#chgMsg")


def test_cancel_that_fails_says_so(opened):
    c = opened(ok(), orderCancel=dict(ok=False, error="Your order is still being saved. Please try again in 10 minutes."))
    c.tap("#chgCancel"); c.tap("#chgYes")
    assert "still being saved" in c.text("#chgFail") and c.page.is_enabled("#chgYes")


def test_sold_out_jar_on_the_order_can_go_but_not_grow(opened):
    c = opened(ok(), sold_out=["Nimbu Mirch"])
    assert c.bar()[0] == "$25.98"
    c.add(NIMBU); assert c.bar()[0] == "$25.98"
    c.remove(NIMBU); assert c.bar()[0] == "$12.99"


def test_new_order_gives_the_customer_the_link(browser, device):
    f = Form(browser, device, query="?changetest=1")
    f.add(NIMBU); f.details(); f.send()
    o = [p for p in f.posts if p.get("oid")][0]
    link = f.page.get_attribute("#chgLink", "href")
    assert len(o["key"]) == 24 and link.endswith(f"#change={o['oid']}.{o['key']}") and f.page.is_visible("#chgLink")
    assert f"Change or cancel: {link}" in f.wa_message()
    assert f.errors == []; f.close()


def test_hidden_until_it_is_switched_on(browser, device):
    if "const CHANGE_ON = true" in (__import__("pathlib").Path(__file__).parent.parent / "index.html").read_text():
        pytest.skip("switched on")
    f = Form(browser, device)
    f.add(NIMBU); f.details(); f.send()
    o = [p for p in f.posts if p.get("oid")][0]
    assert "key" not in o and "Change or cancel" not in f.wa_message() and not f.page.is_visible("#chgLink")
    assert f.errors == []; f.close()
