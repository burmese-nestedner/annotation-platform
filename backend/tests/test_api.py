"""API tests against a real PostgreSQL with migrations applied (CI service, or local).

Set TEST_DATABASE_URL to a throwaway database; these tests TRUNCATE its tables.
They are skipped when it is not set, so `pytest` never touches the Supabase database.
"""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.session import get_db
from app.main import app

TEST_DB = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not TEST_DB, reason="TEST_DATABASE_URL not set")

TABLES = (
    "annotation_audit_log, gold_annotations, annotations, batch_permissions, batch_sentences, "
    "batches, tokens, sentences, documents, nesting_rules, entity_types, project_members, "
    "projects, users"
)


@pytest.fixture()
def client():  # noqa: ANN201
    engine = create_engine(TEST_DB)  # type: ignore[arg-type]
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _db():  # noqa: ANN202
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    settings = get_settings()
    old = settings.dev_user_email
    settings.dev_user_email = None
    yield TestClient(app)
    settings.dev_user_email = old
    app.dependency_overrides.clear()
    engine.dispose()


def _login(client: TestClient, email: str = "owner@test.io") -> dict[str, str]:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "password": "password123", "displayName": "Pyae Bhone Moe"},
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['accessToken']}"}


PROJECT = {
    "name": "Burmese-NestedNER pilot",
    "description": "pilot",
    "language": "my",
    "tokenizer": "oppaword",
    "mode": "nested",
    "layers": 3,
    "entityTypes": [
        {"code": "FAC_BRIDGE", "label": "Bridge", "color": "#f472b6", "nestable": False},
        {"code": "PER", "label": "Person", "color": "#60a5fa", "nestable": True},
        {"code": "TITLE", "label": "Honorific", "color": "#60a5fa", "nested": True},
    ],
    "document": {
        "name": "pilot.csv",
        "format": "csv",
        "columnMapping": {"token": "token", "l1": "layer1", "l2": "layer2", "l3": "layer3"},
    },
    "sentences": [
        {
            "sourceId": "1",
            "tokens": [
                {"text": "ဦး", "tags": ["B-FAC_BRIDGE", "B-PER", "S-TITLE"]},
                {"text": "ပိန်", "tags": ["I-FAC_BRIDGE", "E-PER", "S-PER"]},
                {"text": "တံတား", "tags": ["E-FAC_BRIDGE", "O", "O"]},
            ],
        },
        {"sourceId": "2", "tokens": [{"text": "ရန်ကုန်"}, {"text": "မြို့"}]},
    ],
}


def _create(client: TestClient, headers: dict[str, str]) -> dict:
    res = client.post("/api/projects", json=PROJECT, headers=headers)
    assert res.status_code == 201, res.text
    return res.json()


def test_auth_flow(client: TestClient) -> None:
    assert client.get("/api/projects").status_code == 401
    headers = _login(client)
    assert client.get("/api/auth/me", headers=headers).json()["initials"] == "PM"
    dup = client.post(
        "/api/auth/register",
        json={"email": "OWNER@test.io", "password": "password123", "displayName": "x"},
    )
    assert dup.status_code == 409
    bad = client.post("/api/auth/login", json={"email": "owner@test.io", "password": "nope"})
    assert bad.status_code == 401
    ok = client.post("/api/auth/login", json={"email": "owner@test.io", "password": "password123"})
    assert ok.status_code == 200


def test_dev_user(client: TestClient) -> None:
    get_settings().dev_user_email = "dev@nestedner.local"
    assert client.get("/api/auth/me").json()["email"] == "dev@nestedner.local"


def test_catalog_is_seeded_and_extendable(client: TestClient) -> None:
    headers = _login(client)
    rows = client.get("/api/entity-type-catalog", headers=headers).json()
    assert len(rows) >= 80
    assert rows[0]["code"] == "PER" and rows[0]["group"] == "Person"
    code = "TEST_CUSTOM_TYPE"
    res = client.post(
        "/api/entity-type-catalog", json={"code": code, "label": "Custom"}, headers=headers
    )
    assert res.status_code in (201, 409)
    assert (
        client.post(
            "/api/entity-type-catalog", json={"code": code, "label": "Custom"}, headers=headers
        ).status_code
        == 409
    )


def test_tokenizers(client: TestClient) -> None:
    headers = _login(client)
    names = {t["value"]: t for t in client.get("/api/tokenizers", headers=headers).json()}
    assert names["pipe"]["available"] and names["none"]["available"]
    res = client.post(
        "/api/tokenize",
        json={"tokenizer": "pipe", "sentences": [{"id": "1", "text": "ဦး|ပိန်"}]},
        headers=headers,
    )
    assert res.json()["sentences"] == [{"id": "1", "tokens": ["ဦး", "ပိန်"]}]


def test_create_project_and_read_it_back(client: TestClient) -> None:
    headers = _login(client)
    created = _create(client, headers)
    assert created["mode"] == "nested" and created["layers"] == 3
    assert created["stats"] == {"sentences": 2, "batches": 1, "entityTypes": 3}
    assert created["completion"] == 50  # sentence 1 has imported tags
    assert created["role"] == "owner"
    pid, bid = created["id"], created["defaultBatchId"]

    assert client.post("/api/projects", json=PROJECT, headers=headers).status_code == 409
    assert [p["id"] for p in client.get("/api/projects", headers=headers).json()] == [pid]
    assert client.get("/api/projects?search=pilot", headers=headers).json()[0]["id"] == pid
    assert client.get("/api/projects?search=zzz", headers=headers).json() == []
    assert client.get(f"/api/projects/{pid}", headers=headers).json()["name"] == PROJECT["name"]

    batches = client.get(f"/api/projects/{pid}/batches", headers=headers).json()
    assert batches == [
        {
            "id": bid,
            "name": "Default batch",
            "purpose": "annotation",
            "sentenceCount": 2,
            "access": "edit",
            "createdAt": batches[0]["createdAt"],
        }
    ]
    types = client.get(f"/api/projects/{pid}/entity-types", headers=headers).json()
    assert [(t["code"], t["nestable"]) for t in types] == [
        ("FAC_BRIDGE", False),
        ("PER", True),
        ("TITLE", True),
    ]

    page = client.get(f"/api/batches/{bid}/sentences", headers=headers).json()
    assert page["total"] == 2 and page["layers"] == 3
    first, second = page["items"]
    assert [t["tags"] for t in first["tokens"]] == [
        t["tags"] for t in PROJECT["sentences"][0]["tokens"]
    ]
    assert first["text"] == "ဦးပိန်တံတား"
    assert [t["tags"] for t in second["tokens"]] == [["O", "O", "O"], ["O", "O", "O"]]
    one = client.get(
        f"/api/batches/{bid}/sentences?sentenceId={second['id']}", headers=headers
    ).json()
    assert one["total"] == 1


def test_all_o_import_is_not_counted_as_done(client: TestClient) -> None:
    headers = _login(client)
    body = {
        **PROJECT,
        "sentences": [{"tokens": [{"text": "a", "tags": ["O", "O", "O"]}, {"text": "b"}]}],
    }
    created = client.post("/api/projects", json=body, headers=headers).json()
    assert created["completion"] == 0


def test_other_users_cannot_see_the_project(client: TestClient) -> None:
    created = _create(client, _login(client))
    other = _login(client, "annotator@test.io")
    assert client.get("/api/projects", headers=other).json() == []
    assert client.get(f"/api/projects/{created['id']}", headers=other).status_code == 404
    bid = created["defaultBatchId"]
    assert client.get(f"/api/batches/{bid}/sentences", headers=other).status_code == 404


def test_create_rejects_unknown_types_in_file(client: TestClient) -> None:
    headers = _login(client)
    body = {**PROJECT, "sentences": [{"tokens": [{"text": "a", "tags": ["S-ORG"]}]}]}
    res = client.post("/api/projects", json=body, headers=headers)
    assert res.status_code == 422
    assert res.json()["detail"]["unknownTypes"] == ["ORG"]
    assert client.get("/api/projects", headers=headers).json() == []  # nothing half-created


def test_validate_endpoint(client: TestClient) -> None:
    headers = _login(client)
    pid = _create(client, headers)["id"]
    ok = client.post(
        f"/api/projects/{pid}/validate",
        json={"tags": [t["tags"] for t in PROJECT["sentences"][0]["tokens"]]},
        headers=headers,
    ).json()
    assert ok == {"valid": True, "errors": []}
    bad = client.post(
        f"/api/projects/{pid}/validate", json={"tags": [["O", "S-PER"]]}, headers=headers
    ).json()
    assert bad["valid"] is False
    assert bad["errors"][0]["code"] == "no_parent" and bad["errors"][0]["layer"] == 2
    not_nestable = client.post(
        f"/api/projects/{pid}/validate",
        json={"tags": [["B-PER", "S-FAC_BRIDGE"], ["E-PER", "O"]]},
        headers=headers,
    ).json()
    assert not_nestable["errors"][0]["code"] == "not_nestable"


def test_save_annotations_with_audit(client: TestClient) -> None:
    headers = _login(client)
    created = _create(client, headers)
    bid = created["defaultBatchId"]
    second = client.get(f"/api/batches/{bid}/sentences", headers=headers).json()["items"][1]
    t1, t2 = (t["id"] for t in second["tokens"])

    # invalid: B- never closed -> 422 with per-token errors, nothing saved
    res = client.put(
        f"/api/batches/{bid}/annotations",
        json={"changes": [{"tokenId": t1, "layer": 1, "tag": "B-PER"}]},
        headers=headers,
    )
    assert res.status_code == 422
    err = res.json()["detail"]["errors"][0]
    assert err["sentenceId"] == second["id"] and err["code"] == "not_closed"

    res = client.put(
        f"/api/batches/{bid}/annotations",
        json={
            "changes": [
                {"tokenId": t1, "layer": 1, "tag": "B-PER"},
                {"tokenId": t2, "layer": 1, "tag": "E-PER"},
                {"tokenId": t2, "layer": 2, "tag": "S-TITLE"},
            ]
        },
        headers=headers,
    )
    assert res.status_code == 200, res.text
    assert (res.json()["created"], res.json()["updated"]) == (3, 0)

    res = client.put(
        f"/api/batches/{bid}/annotations",
        json={
            "changes": [
                {"tokenId": t1, "layer": 1, "tag": "B-PER"},  # unchanged
                {"tokenId": t2, "layer": 2, "tag": "O"},  # update
            ]
        },
        headers=headers,
    )
    body = res.json()
    assert (body["created"], body["updated"], body["unchanged"]) == (0, 1, 1)

    tags = client.get(
        f"/api/batches/{bid}/sentences?sentenceId={second['id']}", headers=headers
    ).json()["items"][0]["tokens"]
    assert [t["tags"] for t in tags] == [["B-PER", "O", "O"], ["E-PER", "O", "O"]]

    engine = create_engine(TEST_DB)  # type: ignore[arg-type]
    with engine.connect() as conn:
        log = conn.execute(
            text("SELECT action, old_value, new_value FROM annotation_audit_log ORDER BY id")
        ).all()
    engine.dispose()
    assert [r[0] for r in log] == ["create", "create", "create", "update"]
    assert log[-1][1] == {"tag": "S-TITLE"} and log[-1][2]["tag"] == "O"


def test_save_rejects_bad_changes(client: TestClient) -> None:
    headers = _login(client)
    bid = _create(client, headers)["defaultBatchId"]
    for change, status in (
        ({"tokenId": 999999, "layer": 1, "tag": "O"}, 422),
        ({"tokenId": 1, "layer": 4, "tag": "O"}, 422),
        ({"tokenId": 1, "layer": 1, "tag": "S-ORG"}, 422),
        ({"tokenId": 1, "layer": 1, "tag": "S_PER"}, 422),
    ):
        res = client.put(
            f"/api/batches/{bid}/annotations", json={"changes": [change]}, headers=headers
        )
        assert res.status_code == status, (change, res.text)
