"""The team page in add/ must stay shut without its code. The tests of the page itself live outside this public repo."""
import functools
import http.server
import pathlib
import threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


@pytest.fixture(scope="module")
def page():
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    exe = "/opt/pw-browsers/chromium"
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe if pathlib.Path(exe).exists() else None)
        pg = b.new_page()
        pg.goto(f"http://127.0.0.1:{s.server_port}/add/")
        pg.wait_for_selector("#lock:visible")
        yield pg
        b.close()
    s.shutdown()


def test_published_files_hold_nothing_readable():
    assert sorted(f.name for f in (ROOT / "add").iterdir()) == ["icon-180.png", "icon-512.png", "index.html", "manifest.json", "page.json"]
    everything = "".join(f.read_text() for f in (ROOT / "add").iterdir() if f.suffix != ".png")
    for word in ("Nimbu", "Sardi", "Paste the message", "Save order", "script.google.com", "Geetu"):
        assert word not in everything


def test_order_form_does_not_link_to_it():
    assert "/add" not in (ROOT / "index.html").read_text()


@pytest.mark.parametrize("code", ["", "asees", "1234", "aaaa-bbbb-cccc"])
def test_wrong_code_stays_shut(page, code):
    page.fill("#code", code)
    page.click("#open")
    page.wait_for_function("document.getElementById('lmsg').textContent === \"That code isn't right.\"")
    assert page.locator("#save").count() == 0
    assert page.evaluate("localStorage.getItem('asees_team_key')") is None


def test_wrong_saved_key_asks_again(page):
    page.evaluate("localStorage.setItem('asees_team_key', btoa('x'.repeat(32)))")
    page.reload()
    page.wait_for_selector("#lock:visible")
    assert page.locator("#save").count() == 0
