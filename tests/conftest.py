import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from helpers import Actor
from main import app
from sse import broker


@pytest.fixture
def client():
    """Чистая in-memory БД и пустой SSE-брокер на каждый тест."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with Session() as s:
            yield s

    app.dependency_overrides[get_db] = override_db
    broker.clients.clear()
    with TestClient(app) as c:
        c.q = lambda fn: _run(Session, fn)  # c.q(lambda s: ...) — прямой запрос к БД
        yield c
    app.dependency_overrides.clear()
    broker.clients.clear()


def _run(Session, fn):
    with Session() as s:
        return fn(s)


@pytest.fixture
def make(client):
    return lambda role: Actor(client, role)


@pytest.fixture
def passenger(make):
    return make("passenger")


@pytest.fixture
def driver(make):
    return make("driver")


@pytest.fixture
def order(passenger):
    return passenger.order().json()
