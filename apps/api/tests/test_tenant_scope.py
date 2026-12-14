"""Tenant isolation: a user of one brand can never reach another brand's data."""

import re
import uuid
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute
from sqlalchemy.dialects import postgresql

from src.api.deps import get_current_user
from src.api.scope import (
    Scope,
    constrain_filters,
    filter_conversations,
    filter_recordings,
    scope_for,
)
from src.main import app
from src.models.recording import Recording
from src.models.user import UserRole

BRAND_A = uuid.uuid4()
BRAND_B = uuid.uuid4()
STORE_A = uuid.uuid4()
STORE_B = uuid.uuid4()


def _user(role, brand=None, store=None, salesperson=None):
    return MagicMock(
        id=uuid.uuid4(),
        role=role,
        brand_id=brand,
        store_id=store,
        salesperson_id=salesperson,
        is_active=True,
    )


# ── scope_for ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("role", [UserRole.SUPER_ADMIN, UserRole.OPERATOR])
def test_platform_roles_are_unrestricted(role):
    assert scope_for(_user(role)).unrestricted


def test_brand_admin_is_scoped_to_brand():
    scope = scope_for(_user(UserRole.BRAND_ADMIN, brand=BRAND_A))
    assert scope.brand_id == BRAND_A and not scope.unrestricted
    assert scope.allows(brand_id=BRAND_A, store_id=STORE_A)
    assert not scope.allows(brand_id=BRAND_B, store_id=STORE_B)


def test_store_manager_is_scoped_to_store():
    scope = scope_for(_user(UserRole.STORE_MANAGER, brand=BRAND_A, store=STORE_A))
    assert scope.allows(brand_id=BRAND_A, store_id=STORE_A)
    assert not scope.allows(brand_id=BRAND_A, store_id=uuid.uuid4())


def test_salesperson_is_scoped_to_self():
    me = uuid.uuid4()
    scope = scope_for(_user(UserRole.SALESPERSON, brand=BRAND_A, store=STORE_A, salesperson=me))
    assert scope.allows(brand_id=BRAND_A, store_id=STORE_A, salesperson_id=me)
    assert not scope.allows(brand_id=BRAND_A, store_id=STORE_A, salesperson_id=uuid.uuid4())


@pytest.mark.parametrize(
    "role", [UserRole.BRAND_ADMIN, UserRole.STORE_MANAGER, UserRole.SALESPERSON]
)
def test_scoped_role_without_assignment_sees_nothing(role):
    scope = scope_for(_user(role))
    assert scope.empty
    assert not scope.allows(brand_id=BRAND_A, store_id=STORE_A, salesperson_id=uuid.uuid4())


# ── constrain_filters ────────────────────────────────────────────────────────


def test_filters_are_filled_from_scope():
    scope = Scope(brand_id=BRAND_A)
    assert constrain_filters(scope) == (str(BRAND_A), None, None)


def test_filter_for_another_brand_is_refused():
    with pytest.raises(HTTPException) as exc:
        constrain_filters(Scope(brand_id=BRAND_A), brand_id=str(BRAND_B))
    assert exc.value.status_code == 403


def test_unrestricted_filters_pass_through():
    assert constrain_filters(Scope(unrestricted=True), str(BRAND_B)) == (str(BRAND_B), None, None)


# ── SQL filters ──────────────────────────────────────────────────────────────


def _sql(stmt) -> str:
    return str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def test_recording_query_is_filtered_by_brand_in_sql():
    from sqlalchemy import select

    sql = _sql(filter_recordings(select(Recording), Scope(brand_id=BRAND_A)))
    assert BRAND_A.hex in sql.replace("-", "")
    assert "stores.brand_id" in sql


def test_conversation_query_is_scoped_through_recording():
    from sqlalchemy import select

    from src.models.conversation import Conversation

    sql = _sql(filter_conversations(select(Conversation), Scope(store_id=STORE_A)))
    assert "conversations.recording_id IN" in sql
    assert STORE_A.hex in sql.replace("-", "")


def test_unrestricted_scope_adds_no_filter():
    from sqlalchemy import select

    assert "WHERE" not in _sql(filter_recordings(select(Recording), Scope(unrestricted=True)))


# ── Every {recording_id} / {conversation_id} route refuses another brand ─────


class _Result:
    """Answers every query as if the row belongs to BRAND_B."""

    def __init__(self, obj, row):
        self._obj, self._row = obj, row

    def scalar_one_or_none(self):
        return self._obj

    def one_or_none(self):
        return self._row

    def scalar(self):
        return None

    def scalars(self):
        m = MagicMock()
        m.all.return_value = []
        return m

    def all(self):
        return []


@pytest.fixture
def foreign_db(mock_db):
    sp_b = uuid.uuid4()
    foreign = MagicMock(
        id=uuid.uuid4(), salesperson_id=sp_b, recording_id=uuid.uuid4()
    )
    mock_db.execute.side_effect = None

    async def execute(*_a, **_k):
        return _Result(foreign, (sp_b, STORE_B, BRAND_B))

    mock_db.execute = execute
    return mock_db


@pytest.fixture
def brand_a_admin():
    user = _user(UserRole.BRAND_ADMIN, brand=BRAND_A)
    app.dependency_overrides[get_current_user] = lambda: user
    yield user
    app.dependency_overrides.pop(get_current_user, None)


def _id_routes():
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if not re.search(r"\{(recording_id|conversation_id)\}", route.path):
            continue
        if route.path.endswith("/confirm-upload"):
            continue  # uploader-only; has its own ownership check and tests
        for method in route.methods - {"HEAD", "OPTIONS"}:
            yield method, route.path


# Valid bodies for write routes, so the request reaches the handler.
BODIES = {
    ("PATCH", "/api/v1/recordings/{recording_id}/speaker-role"): {
        "speaker_label": "SPEAKER_00",
        "corrected_role": "Customer",
    },
}

SCOPE_MISS = "SCOPE-MISS"


@pytest.fixture
def mark_scope_misses(monkeypatch):
    """Make a scope 404 recognisable, so a 404 from elsewhere (e.g. a missing
    file) cannot pass for tenant isolation."""
    from fastapi import HTTPException as _HTTPException

    from src.api import scope as scope_mod

    monkeypatch.setattr(
        scope_mod, "not_found", lambda what="Resource": _HTTPException(404, SCOPE_MISS)
    )


@pytest.mark.parametrize("method,path", sorted(_id_routes()))
def test_route_refuses_another_brands_resource(
    method, path, test_client, foreign_db, brand_a_admin, mark_scope_misses
):
    url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
    resp = test_client.request(method, url, json=BODIES.get((method, path), {}))
    # 403 = the route needs a role a brand admin lacks (operator-only routes).
    # Otherwise the tenant scope itself must refuse it.
    if resp.status_code == 403:
        return
    assert resp.status_code == 404 and resp.json().get("detail") == SCOPE_MISS, (
        method,
        path,
        resp.status_code,
        resp.text[:200],
    )


def test_analytics_for_another_brand_is_refused(test_client, brand_a_admin):
    resp = test_client.get(f"/api/v1/analytics/overview?brand_id={BRAND_B}")
    assert resp.status_code == 403


def test_brand_admin_cannot_create_brands(test_client, brand_a_admin):
    resp = test_client.post("/api/v1/brands", json={"name": "X"})
    assert resp.status_code == 403


def test_brand_admin_cannot_read_another_brand(test_client, brand_a_admin):
    resp = test_client.get(f"/api/v1/brands/{BRAND_B}")
    assert resp.status_code == 404


# ── Own-brand access still works ─────────────────────────────────────────────


def _db_returning(obj, row):
    db = MagicMock()

    async def execute(*_a, **_k):
        return _Result(obj, row)

    db.execute = execute
    return db


@pytest.mark.asyncio
async def test_brand_admin_loads_own_brand_recording():
    from src.api.scope import load_recording

    sp = uuid.uuid4()
    rec = MagicMock(id=uuid.uuid4(), salesperson_id=sp)
    db = _db_returning(rec, (sp, STORE_A, BRAND_A))
    got = await load_recording(db, _user(UserRole.BRAND_ADMIN, brand=BRAND_A), rec.id)
    assert got is rec


@pytest.mark.asyncio
async def test_brand_admin_cannot_load_other_brand_recording():
    from src.api.scope import load_recording

    sp = uuid.uuid4()
    rec = MagicMock(id=uuid.uuid4(), salesperson_id=sp)
    db = _db_returning(rec, (sp, STORE_B, BRAND_B))
    with pytest.raises(HTTPException) as exc:
        await load_recording(db, _user(UserRole.BRAND_ADMIN, brand=BRAND_A), rec.id)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_brand_admin_cannot_grant_consent_in_another_brand():
    from src.api.v1.enrollment import _authorize

    db = _db_returning(BRAND_B, None)
    with pytest.raises(HTTPException) as exc:
        await _authorize(db, _user(UserRole.BRAND_ADMIN, brand=BRAND_A), uuid.uuid4())
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_brand_admin_cannot_invite_operators():
    from src.services import user_admin as ua

    with pytest.raises(PermissionError):
        await ua.invite_user(
            MagicMock(),
            _user(UserRole.BRAND_ADMIN, brand=BRAND_A),
            email="op@x.in",
            full_name="Op",
            role=UserRole.OPERATOR,
            brand_id=BRAND_A,
            store_id=None,
            salesperson_id=None,
        )


# ── Analytics id filters ─────────────────────────────────────────────────────


def test_analytics_with_another_brands_salesperson_is_hidden(test_client, foreign_db, brand_a_admin, mark_scope_misses):
    """DailyMetrics trends key on salesperson_id alone, so it must be checked."""
    resp = test_client.get(f"/api/v1/analytics/overview?salesperson_id={uuid.uuid4()}")
    assert resp.status_code == 404 and resp.json()["detail"] == SCOPE_MISS


@pytest.mark.asyncio
async def test_salesperson_can_see_own_store():
    from src.api.scope import ensure_store

    me = _user(UserRole.SALESPERSON, brand=BRAND_A, store=STORE_A, salesperson=uuid.uuid4())
    db = _db_returning(MagicMock(id=STORE_A, brand_id=BRAND_A), None)
    await ensure_store(db, me, STORE_A)  # does not raise


@pytest.mark.asyncio
async def test_store_manager_cannot_see_sibling_store():
    from src.api.scope import ensure_store

    mgr = _user(UserRole.STORE_MANAGER, brand=BRAND_A, store=STORE_A)
    sibling = uuid.uuid4()
    db = _db_returning(MagicMock(id=sibling, brand_id=BRAND_A), None)
    with pytest.raises(HTTPException) as exc:
        await ensure_store(db, mgr, sibling)
    assert exc.value.status_code == 404
