import jwt
import pytest

from auth import SECRET_KEY
from helpers import offer_data, order_data, rnd
from models import Offer, Order


@pytest.mark.parametrize("role", ["passenger", "driver"])
def test_01_register(make, role):
    u = make(role)
    assert u.reg.status_code == 201 and u.reg.json()["role"] == role
    assert u.get("/api/me").json() == {"username": u.name, "role": role}


@pytest.mark.parametrize("user_ok, pw_ok, code", [(1, 1, 200), (1, 0, 401), (0, 1, 401)],
                         ids=["correct_pw", "wrong_pw", "unknown_user"])
def test_02_login(client, passenger, user_ok, pw_ok, code):
    body = {"username": passenger.name if user_ok else f"nobody_{rnd()}",
            "password": passenger.pw if pw_ok else passenger.pw + "x"}
    r = client.post("/api/auth/login", json=body)
    assert r.status_code == code
    if code == 200:
        assert jwt.decode(r.json()["access_token"], SECRET_KEY, algorithms=["HS256"])["sub"] == passenger.name


def test_03_create_order(client, passenger):
    data = order_data()
    r = passenger.order(**data)
    assert r.status_code == 201
    row = client.q(lambda s: s.get(Order, r.json()["id"]))
    assert (row.origin, row.destination, row.price, row.status) == (data["origin"], data["destination"], data["price"], "open")
    assert [o["id"] for o in passenger.get("/api/orders/my").json()] == [row.id]


def test_04_driver_cannot_create_order(driver):
    assert driver.order().status_code == 403


def test_05_create_offer(client, driver, order):
    data = offer_data()
    r = driver.bid(order["id"], **data)
    assert r.status_code == 201
    row = client.q(lambda s: s.get(Offer, r.json()["id"]))
    assert (row.order_id, row.price, row.eta_minutes, row.status) == (order["id"], data["price"], data["eta_minutes"], "pending")


def test_06_duplicate_offer(client, driver, order):
    assert driver.bid(order["id"]).status_code == 201
    assert driver.bid(order["id"]).status_code == 409
    assert client.q(lambda s: s.query(Offer).count()) == 1


def test_07_passenger_cannot_offer(make, passenger, order):
    assert all(p.bid(order["id"]).status_code == 403 for p in (passenger, make("passenger")))


def test_08_sse_new_order(make, passenger):
    boxes = [make("driver").listen() for _ in range(3)]
    p_box = passenger.listen()
    oid = passenger.order().json()["id"]
    for box in boxes:
        assert [(e, d["order"]["id"]) for e, d in box()] == [("order_created", oid)]
    assert p_box() == []


def test_09_select_driver(make, passenger, order):
    d1, d2 = make("driver"), make("driver")
    o1, o2 = (d.bid(order["id"]).json() for d in (d1, d2))
    box = d2.listen()
    r = passenger.select(order["id"], o2["id"])
    assert r.status_code == 200 and (r.json()["status"], r.json()["selected_offer_id"]) == ("assigned", o2["id"])
    assert {o["id"]: o["status"] for o in r.json()["offers"]} == {o1["id"]: "rejected", o2["id"]: "accepted"}
    assert [t["id"] for t in d2.get("/api/driver/trips").json()] == [order["id"]]
    assert d1.get("/api/driver/trips").json() == []
    assert [e for e, _ in box()] == ["offer_accepted"]


@pytest.mark.parametrize("losers", [1, 3])
def test_10_sse_others_notified(make, passenger, order, losers):
    drivers = [make("driver") for _ in range(losers + 1)]
    offers = [d.bid(order["id"]).json() for d in drivers]
    boxes = [d.listen() for d in drivers]
    passenger.select(order["id"], offers[0]["id"])
    assert [e for e, _ in boxes[0]()] == ["offer_accepted"]
    for box in boxes[1:]:
        assert box() == [("order_closed", {"order_id": order["id"], "reason": "taken"})]

@pytest.mark.parametrize("assigned", [False, True], ids=["open", "assigned"])
def test_11_cancel_order(client, make, passenger, order, assigned):
    driver, other = make("driver"), make("driver")
    if assigned:
        passenger.select(order["id"], driver.bid(order["id"]).json()["id"])
    box = driver.listen()
    r = passenger.post(f"/api/orders/{order['id']}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert client.q(lambda s: s.get(Order, order["id"]).status) == "cancelled"
    assert other.bid(order["id"]).status_code == 409
    assert other.get("/api/orders/available").json() == []
    assert [e for e, _ in box()] == ["order_cancelled" if assigned else "order_closed"]


@pytest.mark.parametrize("url", ["/api/events", "/api/events?token=bad"])
def test_sse_requires_token(client, url):
    assert client.get(url).status_code == 401
