import json
import os
import uuid

from playwright.sync_api import sync_playwright

base = os.getenv("API", "http://localhost:8080")
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.goto(base + "/docs")

    token = None

    def authorize(route):
        headers = route.request.headers
        if token:
            headers["authorization"] = "Bearer " + token
        route.continue_(headers=headers)

    page.route(base + "/api/**", authorize)

    def execute(path, data=None, status=200, method="post", **params):
        block = page.locator(".opblock-" + method).filter(
            has=page.locator(".opblock-summary-path").get_by_text(path, exact=True)
        )
        if not block.count():
            block = page.locator(".opblock-" + method).filter(
                has=page.locator(f'.opblock-summary-path[data-path="{path}"]')
            )
        block.locator(".opblock-summary-control").first.click()
        block.locator(".try-out__btn").first.wait_for()
        if block.get_by_text("Try it out", exact=True).count():
            block.get_by_text("Try it out", exact=True).click()
        if data is not None:
            block.locator("textarea").first.fill(json.dumps(data))
        for key, value in params.items():
            block.locator(f'tr[data-param-name="{key}"] input').fill(value)
        with page.expect_response(
            lambda r: r.url.split("?")[0] == base + path.format(**params)
        ) as response:
            block.locator("button.execute").click()
        print(method, path, response.value.status)
        assert response.value.status == status
        block.locator(".opblock-summary-control").first.click()
        return response.value.json()

    name = uuid.uuid4().hex
    data = dict(username=name, email=name + "@example.com", password=uuid.uuid4().hex)
    execute("/api/v1/auth/register", data, 201)
    execute("/api/v1/auth/register", data, 409)
    data.pop("username")
    owner = execute("/api/v1/auth/login", data, 200)
    execute("/api/v1/auth/login", dict(data, password="badguess"), 401)
    token = owner["access_token"]
    execute("/api/v1/auth/me", method="get")
    root = "/api/v1/boards"
    board = root + "/{b}"
    member = board + "/members/{target}"
    pw = uuid.uuid4().hex
    row = execute(root, dict(title="Swagger", password=pw))
    b = row["id"]
    execute(root, method="get")
    for suffix in ["", "/members", "/state", "/events"]:
        execute(board + suffix, method="get", b=b)
    execute(board, dict(title="Review"), method="patch", b=b)
    execute(board + "/room/lock", dict(is_locked=False), method="patch", b=b)
    execute(board + "/room/password", dict(password=pw), method="patch", b=b)
    code = execute(board + "/room/regenerate-code", b=b)["room_code"]
    guest = uuid.uuid4().hex
    creds = dict(email=guest + "@example.com", password=uuid.uuid4().hex)
    target = execute("/api/v1/auth/register", dict(creds, username=guest), 201)["id"]
    guest_token = execute("/api/v1/auth/login", creds)["access_token"]
    token = guest_token
    join = dict(room_code=code, password=pw)
    execute(root + "/join", join)
    execute(board + "/leave", b=b)
    execute(root + "/join", join)
    token = owner["access_token"]
    execute(member, dict(role="viewer"), method="patch", b=b, target=target)
    execute(member, method="delete", b=b, target=target)
    execute(board + "/members", method="delete", b=b)
    execute(board, method="delete", b=b)
    browser.close()
