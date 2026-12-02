import json
import random
import uuid

from models import User
from sse import broker

PLACES = ["Ленина 1", "Мира 25", "Вокзал", "Аэропорт", "Парк Горького", "ТЦ Галерея", "Университет", "Рынок"]
rnd = lambda: uuid.uuid4().hex[:8]


def order_data():
    a, b = random.sample(PLACES, 2)
    return {"origin": a, "destination": b, "price": round(random.uniform(100, 2000), 2)}


def offer_data():
    return {"price": round(random.uniform(100, 2000), 2), "eta_minutes": random.randint(1, 60)}


class Actor:
    def __init__(self, client, role):
        self.c, self.role, self.name, self.pw = client, role, f"{role}_{rnd()}", f"pw_{rnd()}"
        self.reg = client.post("/api/auth/register", json={"username": self.name, "password": self.pw, "role": role})
        self.h = {"Authorization": f"Bearer {self.reg.json()['access_token']}"}
        self.id = client.q(lambda s: s.query(User).filter_by(username=self.name).one().id)

    def get(self, url):
        return self.c.get(url, headers=self.h)

    def post(self, url, json=None):
        return self.c.post(url, json=json, headers=self.h)

    def order(self, **over):
        return self.post("/api/orders", {**order_data(), **over})

    def bid(self, order_id, **over):
        return self.post(f"/api/orders/{order_id}/offers", {**offer_data(), **over})

    def select(self, order_id, offer_id):
        return self.post(f"/api/orders/{order_id}/offers/{offer_id}/select")

    def listen(self):
        """Подписка на SSE-брокер; вызов результата отдаёт [(событие, данные), ...] с прошлого вызова."""
        q = broker.connect(self.id, self.role)

        def drain():
            out = []
            while not q.empty():
                ev, data = q.get_nowait().strip().split("\n", 1)
                out.append((ev[7:], json.loads(data[6:])))
            return out

        return drain
