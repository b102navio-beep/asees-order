"""Tests for add/, the page Geetu uses to add an order that came by message or phone. Nothing real is sent."""
import functools
import http.server
import json
import pathlib
import threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
PHONES = {"iphone": dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=3),
          "android": dict(viewport={"width": 360, "height": 740}, is_mobile=True, has_touch=True, device_scale_factor=2.75)}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


@pytest.fixture(scope="module")
def site():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}"
    s.shutdown()


@pytest.fixture(scope="module")
def chrome():
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium" if pathlib.Path("/opt/pw-browsers/chromium").exists() else None)
        yield b
        b.close()


@pytest.fixture(params=list(PHONES))
def page(request, chrome, site):
    ctx = chrome.new_context(**PHONES[request.param], permissions=["clipboard-read", "clipboard-write"])
    pg = ctx.new_page()
    pg.posts, pg.down, errors = [], False, []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    def log(route):
        body = json.loads(route.request.post_data)
        if body.get("action") == "shipQuote":
            return route.fulfill(status=200, headers={"access-control-allow-origin": "*"}, body=json.dumps({"ok": True, "price": 10.83, "service": "USPS"}))
        if pg.down:
            return route.abort()
        pg.posts.append(body)
        route.fulfill(status=200, body="ok")
    ctx.route("**/macros/**", log)
    pg.goto(site + "/add/")
    pg.wait_for_selector("#save:enabled")
    yield pg
    assert errors == []
    ctx.close()


def jars(pg):
    return pg.evaluate("[...document.querySelectorAll('.jar')].map(j=>j.querySelector('output').textContent).join('')")


def paste(pg, text):
    pg.evaluate("t=>navigator.clipboard.writeText(t)", text)
    pg.tap("#paste")
    pg.wait_for_function("t=>document.getElementById('msg').value.length>0", arg=text)


# order on the page: Nimbu, Sardi, Hari, OG set, OG 12, Butter set, Butter 12
@pytest.mark.parametrize("text,want,warns", [
    ("Hi Geetu, can I get 2 Sardi and 1 Nimbu please", "1200000", ""),
    ("Sardi ka Magic - 3\nHari mirch - 2", "0320000", ""),
    ("ek nimbu, teen hari mirch", "1030000", ""),
    ("2 Nimbu Mirch 8 oz, 1 x Sardi ka Magic 12 oz", "2100000", ""),
    ("2 og masala 12 oz and 1 set of butter tomato", "0000210", ""),
    ("1 butter tomato", "0000000", "Which size of Butter Tomato"),
    ("2 jars mirch", "0000000", "could be Nimbu Mirch or Hari Mirch"),
    ("sardi please", "0100000", "No number for Sardi ka Magic"),
    ("actually no sardi, 3 nimbu instead", "3000000", "takes something back"),
    ("Happy new year!", "0000000", "couldn't find a jar"),
    ("New ASEES order AS-1229-68XP\n- 1 x Hari Mirch 8 oz = $12.99", "0010000", "already in the sheet"),
])
def test_reads_messages(page, text, want, warns):
    paste(page, text)
    assert jars(page) == want
    assert (warns in page.inner_text("#warn")) if warns else not page.is_visible("#warn")


def test_paste_check_save(page):
    paste(page, "[12/29, 8:10 PM] Neha Kapoor: hi\n[12/29, 8:11 PM] Neha Kapoor: 2 sardi and 1 nimbu, will pick up. 201-555-0142")
    assert page.inner_text("#tot") == "$50.97"
    page.tap("#save")
    page.wait_for_selector("#done:visible")
    o = page.posts[0]
    assert len(page.posts) == 1 and o.pop("oid").startswith("AS-")
    assert o == {"name": "Neha Kapoor", "phone": "201-555-0142", "items": "1 x Nimbu Mirch 8 oz; 2 x Sardi ka Magic 12 oz", "jars": 3, "total": 50.97,
                 "due": "50.97", "zelleName": "", "how": "Pickup", "address": "", "pay": "Zelle", "notes": "Added by Geetu", "src": "geetu"}
    assert "Total: $50.97" in page.input_value("#replyText")
    page.tap("#again")
    assert jars(page) == "0000000" and page.input_value("#nm") == ""


def test_name_needed_phone_and_zip_not(page):
    paste(page, "2 hari mirch")
    page.tap("#save")
    assert "customer's name" in page.inner_text("#err") and page.posts == []
    page.fill("#nm", "Rina"); page.tap("#save")
    page.wait_for_selector("#done:visible")
    assert page.posts[0]["how"] == "Not decided yet" and page.posts[0]["phone"] == ""


def test_delivery_and_shipping(page):
    paste(page, "1 sardi")
    page.fill("#nm", "Rina"); page.select_option("#how", "Local delivery"); page.fill("#st", "12 Oak St"); page.fill("#zp", "90001")
    page.tap("#save"); assert "outside local delivery" in page.inner_text("#err")
    page.fill("#zp", "07450"); assert page.inner_text("#tot") == "$25.99"
    page.select_option("#how", "Ship to me"); page.fill("#ci", "Austin"); page.fill("#zp", "78701")
    page.wait_for_function("document.getElementById('tot').textContent==='$29.82'")
    page.tap("#save"); page.wait_for_selector("#done:visible")
    assert (page.posts[0]["address"], page.posts[0]["total"]) == ("12 Oak St, Austin, TX 78701", 29.82)


def test_no_connection_keeps_the_order_and_its_number(page):
    paste(page, "1 sardi"); page.fill("#nm", "Rina"); page.down = True
    page.tap("#save"); page.wait_for_function("document.getElementById('err').textContent.startsWith('Not saved')")
    assert jars(page) == "0100000"
    page.down = False; page.tap("#save"); page.wait_for_selector("#done:visible")
    assert len(page.posts) == 1


def test_new_message_replaces_jars_but_not_what_was_typed(page):
    paste(page, "2 sardi"); page.fill("#nm", "Rina")
    page.fill("#msg", "1 hari mirch")
    assert jars(page) == "0010000" and page.input_value("#nm") == "Rina"
