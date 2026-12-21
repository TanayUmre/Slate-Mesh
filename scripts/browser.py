"""Local Edge acceptance run. Temporarily stops one Compose replica."""

import json
import subprocess
import sys
import uuid

from playwright.sync_api import expect, sync_playwright

sqlite = "--sqlite" in sys.argv
base = "http://localhost:8090" if sqlite else "http://localhost:8080"
pw = uuid.uuid4().hex
suffix = pw[:5]
frames = {}


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def form(page, name, **fields):
    for k, v in fields.items():
        page.locator(f'input[name="{k}"]').fill(v)
    click(page.locator("dialog"), name)


def track(page, ws):
    ws.on("framereceived", lambda raw: frames[page].append(json.loads(raw)))


def register(name):
    page = browser.new_page(viewport={"width": 1150, "height": 760})
    frames[page] = []
    page.on("websocket", lambda ws: track(page, ws))
    page.on("pageerror", lambda exc: print("ERROR", exc))
    page.set_default_timeout(7000)
    page.goto(base)
    if name == "Ada":
        page.screenshot(path="docs/landing.png")
    click(page, "Create account")
    form(
        page,
        "Create account",
        username=name + suffix,
        email=name + suffix + "@example.com",
        password=pw,
    )
    page.get_by_text("Your workspace").wait_for()
    return page


def live(p, r):
    expect(p.locator(".status")).to_contain_text("Live", timeout=20000)
    expect(p.locator(".status")).to_have_attribute(
        "data-revision", str(r), timeout=12000
    )


def start(p, tool, x, y):
    p.get_by_title(tool, exact=True).click()
    p.mouse.move(x, y)
    p.mouse.down()


def instance(p):
    return [e["instance"] for e in frames[p] if e["type"] == "auth.success"][-1]


with sync_playwright() as pwright:
    browser = pwright.chromium.launch(channel="msedge")
    a, b, c, d = map(register, ["Ada", "Lin", "Sam", "Dev"])
    click(a, "New board")
    form(a, "New board", title="Studio review", password=pw)
    live(a, 0)
    click(a, "Share")
    code = a.locator("dialog h3").first.inner_text()
    click(a, "Done")
    for p in [b, c]:
        click(p, "Join room")
        if p == b:
            form(p, "Join room", room_code=code, password="invalid1")
            p.get_by_text("Invalid room credentials").wait_for()
        form(p, "Join room", room_code=code, password=pw)
        live(p, 0)
    pages = [a, b, c]
    print("Connected", *[instance(p) for p in pages])
    assert len({instance(p) for p in pages}) == (1 if sqlite else 2)
    for i, p in enumerate(pages):
        p.get_by_label("Color").fill(["#6952ed", "#188562", "#d75121"][i])
        start(p, ["rectangle", "circle", "arrow"][i], 190 + i * 260, 300)
    for i, p in enumerate(pages):
        p.mouse.move(370 + i * 260, 470, steps=6)
        p.mouse.up()
    for p in pages:
        live(p, 3)
    print("Concurrent draw passed")
    c.reload()
    live(c, 3)
    assert len([m for m in frames[c] if m["type"] == "board.state"][-1]["objects"]) == 3
    for p in [a, b]:
        start(p, "select", 250, 350)
        p.mouse.move(270, 370, steps=3)
    a.mouse.up()
    b.mouse.up()
    live(c, 4)
    c.wait_for_timeout(500)
    print("conflicts", sum(m["type"] == "error" for p in [a, b] for m in frames[p]))
    c.context.set_offline(True)
    start(a, "pen", 200, 550)
    for x, y in [(230, 510), (275, 530), (310, 475), (350, 560), (510, 530)]:
        a.mouse.move(x, y, steps=5)
    a.mouse.up()
    live(a, 5)
    c.context.set_offline(False)
    c.reload()
    live(c, 5)
    if not sqlite:
        service = "backend-1" if instance(a) == "one" else "backend-2"
        try:
            subprocess.run(["docker", "compose", "stop", service], check=True)
            live(a, 5)
            assert instance(a) != ("one" if service == "backend-1" else "two")
        finally:
            subprocess.run(["docker", "compose", "start", service], check=True)
        a.wait_for_timeout(3500)
    if not sqlite:
        a.screenshot(path="docs/editor.png")
    with a.expect_download() as download:
        click(a, "Download board")
        a.get_by_role("button", name="PNG", exact=True).click()
    assert download.value.path().stat().st_size > 1000
    click(a, "Share")
    a.get_by_label("lin" + suffix + " role").select_option("viewer")
    expect(b.locator(".status")).to_contain_text("viewer")
    a.once("dialog", lambda dialog: dialog.accept())
    a.get_by_title("Remove lin" + suffix).click()
    b.get_by_text("Your workspace").wait_for()
    click(a, "Lock room")
    a.get_by_text("Unlock room").wait_for()
    click(d, "Join room")
    form(d, "Join room", room_code=code, password=pw)
    d.get_by_text("Room unavailable").wait_for()
    click(d, "Cancel")
    click(d, "New board")
    form(d, "New board", title="Other board", password=pw)
    live(d, 0)
    start(d, "rectangle", 200, 350)
    d.mouse.move(300, 450)
    d.mouse.up()
    live(d, 1)
    live(c, 5)
    c.set_viewport_size({"width": 390, "height": 844})
    c.wait_for_timeout(400)
    if not sqlite:
        c.screenshot(path="docs/mobile.png")
    print("Refresh, export, viewer, revocation, lock and isolation passed")
    browser.close()
