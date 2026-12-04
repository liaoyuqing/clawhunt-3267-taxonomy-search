from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.db import Base
from app.models import entities  # noqa: F401  (register mappers + events)


def _base_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set; run against a PostgreSQL 16 test database")
    return url


@pytest.fixture()
def engine():
    base_url = _base_url()
    schema = "t_" + uuid.uuid4().hex[:12]
    admin = create_engine(base_url, future=True)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    scoped = create_engine(
        base_url,
        future=True,
        connect_args={"options": f"-csearch_path={schema}"},
    )
    with scoped.begin() as conn:
        Base.metadata.create_all(conn)
    try:
        yield scoped
    finally:
        scoped.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture()
def session(engine):
    with Session(engine, autoflush=False, expire_on_commit=False) as s:
        yield s


@pytest.fixture()
def client(engine):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker

    from app.db import get_session
    from app.main import app

    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    def _override():
        s = TestSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_session] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()