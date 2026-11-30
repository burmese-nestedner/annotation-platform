"""Pure parts: passwords, tokens, request schemas, import checks, tokenizers."""

import pytest
from pydantic import ValidationError

from app.core import security
from app.schemas.projects import CatalogTypeIn, ImportSentence, ProjectCreateIn
from app.services import tokenizers
from app.services.importer import check_import, sentence_text
from app.services.tags import parse_tag


def test_password_hash_roundtrip() -> None:
    h = security.hash_password("correct horse")
    assert h.startswith("scrypt$")
    assert security.verify_password("correct horse", h)
    assert not security.verify_password("wrong", h)
    assert not security.verify_password("x", "not-a-hash")


def test_access_token_roundtrip() -> None:
    token = security.create_access_token(42)
    assert security.decode_access_token(token) == 42
    assert security.decode_access_token(token + "x") is None


def test_parse_tag() -> None:
    assert str(parse_tag("O")) == "O"
    assert str(parse_tag("")) == "O"
    t = parse_tag(" S-URBAN_SETTLEMENT ")
    assert t is not None and (t.prefix, t.code) == ("S", "URBAN_SETTLEMENT")
    assert parse_tag("B_PER") is None
    assert parse_tag("X-PER") is None


def _create(**kw):  # noqa: ANN003, ANN202
    base = {
        "name": "  Pilot   v1 ",
        "mode": "nested",
        "layers": 3,
        "entityTypes": [{"code": "per", "label": "Person", "nestable": True}],
        "document": {"name": "pilot.csv", "format": "csv"},
        "sentences": [{"tokens": [{"text": "ဦး", "tags": ["S-PER"]}]}],
    }
    base.update(kw)
    return ProjectCreateIn.model_validate(base)


def test_create_payload_normalises() -> None:
    body = _create()
    assert body.name == "Pilot v1"
    assert body.entity_types[0].code == "PER"  # upper-cased
    assert _create(mode="flat").layers == 1  # flat is always one layer


def test_entity_type_nestable_default_and_wizard_name() -> None:
    body = _create(
        entityTypes=[
            {"code": "PER", "label": "Person"},  # missing -> nestable
            {"code": "ORG", "label": "Org", "nested": False},  # wizard's field name
            {"code": "LOC", "label": "Loc", "nestable": False},
        ]
    )
    assert [e.nestable for e in body.entity_types] == [True, False, False]


def test_create_payload_rejects_bad_input() -> None:
    with pytest.raises(ValidationError):
        _create(entityTypes=[{"code": "PER", "label": "a"}, {"code": "PER", "label": "b"}])
    with pytest.raises(ValidationError):
        _create(nestingRules=[{"parent": "PER", "child": "ORG"}])
    with pytest.raises(ValidationError):
        _create(layers=11)
    with pytest.raises(ValidationError):
        _create(sentences=[{"tokens": [{"text": "   "}]}])
    with pytest.raises(ValidationError):
        CatalogTypeIn(code="ORG-X", label="bad")
    with pytest.raises(ValidationError):
        CatalogTypeIn(code="ORG", label="x", color="red")


def test_check_import() -> None:
    sents = [
        ImportSentence.model_validate(
            {
                "sourceId": "s1",
                "tokens": [
                    {"text": "a", "tags": ["B-PER", "O"]},
                    {"text": "b", "tags": ["S-ORG", "O"]},  # ORG not in project
                    {"text": "c", "tags": ["oops"]},  # not a tag
                    {"text": "d", "tags": ["O", "O", "S-PER"]},  # layer 3 of 2
                ],
            }
        )
    ]
    problems = check_import(sents, {"PER"}, layers=2)
    assert problems.unknown_types == {"ORG"}
    assert len(problems.messages) == 2
    assert problems.detail()["unknownTypes"] == ["ORG"]
    # BIOES mistakes (B-PER never closed) are imported as they are
    assert not check_import(sents[:1][:1], {"PER", "ORG"}, 2).unknown_types


def test_sentence_text_defaults_to_joined_tokens() -> None:
    s = ImportSentence.model_validate({"tokens": [{"text": "ရန်ကုန်"}, {"text": "မြို့"}]})
    assert sentence_text(s) == "ရန်ကုန်မြို့"


def test_tokenizers() -> None:
    assert tokenizers.tokenize("pipe", "ဦး | ပိန် |တံတား") == ["ဦး", "ပိန်", "တံတား"]
    assert tokenizers.tokenize("none", "a  b c") == ["a", "b", "c"]
    # manual pipes win over the segmenter (wizard step 2)
    assert tokenizers.tokenize("oppaword", "a|b") == ["a", "b"]


def test_oppaword_entrypoint(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    tokenizers._oppaword.cache_clear()
    monkeypatch.setattr(get_settings(), "oppaword_entrypoint", None)
    assert not tokenizers.is_available("oppaword")
    tokenizers._oppaword.cache_clear()
    monkeypatch.setattr(get_settings(), "oppaword_entrypoint", "textwrap:wrap")
    assert tokenizers.tokenize("oppaword", "ab cd") == ["ab cd"]
    tokenizers._oppaword.cache_clear()
