"""Two independent Edge sessions. Run against a disposable local demo."""

import json
import os
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

url = os.getenv("API", "http://localhost:8090")
secret = uuid4().hex
events = {}


def register(browser):
    name = uuid4().hex
    p = browser.new_page(viewport={"width": 1200, "height": 800})
    events[p] = []
    p.on(
        "websocket",
        lambda ws: ws.on(
            "framereceived", lambda raw: events[p].append(json.loads(raw))
        ),
    )
    p.on("pageerror", lambda error: print("Page error", error))
    p.set_default_timeout(5000)
    p.goto(url)
    p.get_by_role("button", name="Create account", exact=True).click()
    submit(
        p, "Create account", email=name + "@example.com", username=name, password=secret
    )
    p.get_by_text("Your workspace").wait_for()
    return p


def submit(p, action, **values):
    for k, v in values.items():
        p.locator(f'input[name="{k}"]').fill(v)
    p.locator("dialog").get_by_role("button", name=action, exact=True).click()


def live(n):
    for p in [a, b]:
        expect(p.locator(".status")).to_contain_text(f"r{n} ·")
    print("Both clients at revision", n)


def tool(name):
    a.get_by_title(name, exact=True).click()


def drag(x, y, u, v, steps=10):
    a.mouse.move(x, y)
    a.mouse.down()
    a.mouse.move(u, v, steps=steps)
    a.mouse.up()


def enter(value):
    a.locator("textarea").fill(value)
    a.keyboard.press("Enter")


def state():
    b.reload()
    expect(b.locator(".status")).to_contain_text("Live")
    return [m for m in events[b] if m["type"] == "board.state"][-1]["objects"]


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    a, b = register(browser), register(browser)
    a.get_by_role("button", name="New board").click()
    submit(a, "New board", title="Editing checks", password=secret)
    a.get_by_text("Share", exact=True).click()
    code = a.locator("dialog h3").first.inner_text()
    a.get_by_text("Done", exact=True).click()
    b.get_by_role("button", name="Join room").click()
    submit(b, "Join room", room_code=code, password=secret)
    live(0)
    undo = a.get_by_role("button", name="Undo", exact=True)
    redo = a.get_by_role("button", name="Redo", exact=True)
    expect(undo).to_be_disabled()
    expect(redo).to_be_disabled()
    tool("pen")
    drag(180, 300, 480, 300)
    live(1)
    expect(undo).to_be_enabled()
    expect(redo).to_be_disabled()
    expect(b.get_by_role("button", name="Undo", exact=True)).to_be_disabled()
    tool("eraser")
    drag(330, 230, 330, 370, 1)
    live(2)
    stroke = state()[0]["data"]
    assert len(stroke["breaks"]) == 1 and stroke["points"][-2] == 300
    tool("text")
    a.mouse.click(520, 300)
    enter("Title")
    live(3)
    a.mouse.dblclick(540, 311)
    a.locator("textarea").fill("Discard")
    a.keyboard.press("Escape")
    expect(a.locator("textarea")).to_have_count(0)
    a.mouse.dblclick(540, 311)
    enter("Revised")
    live(4)
    tool("sticky")
    a.mouse.click(760, 300)
    enter("First")
    live(5)
    drag(810, 340, 860, 420)
    live(6)
    a.mouse.dblclick(840, 430)
    enter("Second")
    live(7)
    data = {o["object_type"]: o["data"] for o in state()}
    assert data["sticky"]["text"] == "Second" and data["sticky"]["x"] == 810
    assert data["text"]["text"] == "Revised"
    a.mouse.click(540, 311)
    a.keyboard.down("Shift")
    a.mouse.click(840, 430)
    a.keyboard.up("Shift")
    drag(540, 311, 570, 331)
    live(8)
    moved = {o["object_type"]: o["data"] for o in state()}
    assert moved["sticky"]["x"] == 840 and moved["text"]["x"] == 550, moved
    a.mouse.click(1000, 600)
    expect(a.get_by_title("Delete selected")).to_be_disabled()
    a.mouse.click(570, 331)
    a.keyboard.down("Shift")
    a.mouse.click(870, 450)
    a.keyboard.up("Shift")
    a.keyboard.press("Backspace")
    live(9)
    assert len(state()) == 1
    tool("rectangle")
    drag(700, 430, 770, 510)
    live(10)
    tool("select")
    drag(120, 210, 940, 580)
    a.keyboard.press("Delete")
    live(11)
    assert state() == []
    a.keyboard.press("Control+z")
    live(12)
    restored = state()
    assert len(restored) == 2
    assert next(o for o in restored if o["object_type"] == "pen")["data"]["breaks"]
    a.keyboard.press("Control+y")
    live(13)
    assert state() == []
    b.get_by_title("circle", exact=True).click()
    b.mouse.move(650, 340)
    b.mouse.down()
    b.mouse.move(760, 430, steps=6)
    b.mouse.up()
    live(14)
    a.keyboard.press("Control+z")
    live(15)
    assert sorted(o["object_type"] for o in state()) == ["circle", "pen", "rectangle"]
    b.keyboard.press("Control+z")
    live(16)
    a.keyboard.press("Control+y")
    live(17)
    b.keyboard.press("Control+y")
    live(18)
    assert [o["object_type"] for o in state()] == ["circle"]
    undo.click()
    live(19)
    expect(redo).to_be_enabled()
    a.reload()
    expect(redo).to_be_enabled()
    redo.click()
    live(20)
    expect(redo).to_be_disabled()
    other = b.get_by_role("button", name="Undo", exact=True)
    other.click()
    live(21)
    expect(other).to_be_disabled()
    expect(b.get_by_role("button", name="Redo", exact=True)).to_be_enabled()
    assert state() == []
    tool("rectangle")
    drag(200, 300, 320, 400)
    live(22)
    original = state()[0]
    tool("select")
    a.mouse.click(240, 340)
    a.keyboard.press("Control+c")
    a.keyboard.press("Control+v")
    live(23)
    single = state()
    assert len(single) == 2
    clone = next(o for o in single if o["id"] != original["id"])
    assert clone["data"]["x"] == original["data"]["x"] + 24
    a.keyboard.press("Control+z")
    live(24)
    assert state() == [original]
    a.keyboard.press("Control+y")
    live(25)
    assert {o["id"] for o in state()} == {original["id"], clone["id"]}
    tool("sticky")
    a.mouse.click(540, 320)
    enter("Copy me")
    live(26)
    originals = state()
    drag(120, 220, 820, 580)
    a.keyboard.press("Control+c")
    a.keyboard.press("Control+v")
    live(27)
    pasted = state()
    assert len(pasted) == 6
    copies = [o for o in pasted if o["version"] == 27]
    assert len(copies) == 3
    for src in originals:
        d = src["data"]
        assert any(
            o["object_type"] == src["object_type"]
            and o["data"] == dict(d, x=d["x"] + 24, y=d["y"] + 24)
            for o in copies
        )
    undo.click()
    live(28)
    assert state() == originals
    redo.click()
    live(29)
    assert {o["id"] for o in state()} == {o["id"] for o in pasted}
    a.keyboard.press("Control+v")
    live(30)
    assert len(state()) == 9
    a.keyboard.press("Delete")
    live(31)
    before_cut = state()
    assert len(before_cut) == 6
    tool("pen")
    a.keyboard.press("Control+a")
    expect(a.get_by_title("Delete selected")).to_be_enabled()
    a.keyboard.press("Control+x")
    live(32)
    assert state() == []
    a.keyboard.press("Control+z")
    live(33)
    assert {o["id"]: o["data"] for o in state()} == {
        o["id"]: o["data"] for o in before_cut
    }
    a.keyboard.press("Control+a")
    expect(redo).to_be_enabled()
    a.keyboard.press("Control+y")
    live(34)
    assert state() == []
    a.keyboard.press("Control+v")
    live(35)
    pasted = state()
    assert len(pasted) == 6
    assert not {o["id"] for o in pasted}.intersection(o["id"] for o in before_cut)

    def contents(rows):
        return sorted(
            json.dumps([o["object_type"], o["data"]], sort_keys=True) for o in rows
        )

    assert contents(pasted) == contents(before_cut)
    undo.click()
    live(36)
    assert state() == []
    redo.click()
    live(37)
    assert contents(state()) == contents(before_cut)
    a.mouse.click(1000, 600)
    a.mouse.click(210, 310)
    a.keyboard.press("Control+x")
    live(38)
    assert len(state()) == 5
    undo.click()
    live(39)
    assert contents(state()) == contents(before_cut)
    tool("text")
    a.mouse.click(800, 500)
    field = a.locator("textarea")
    field.fill("Local text")
    field.press("Control+a")
    field.press("Control+x")
    expect(field).to_have_value("")
    field.press("Escape")
    live(39)
    assert contents(state()) == contents(before_cut)
    browser.close()
