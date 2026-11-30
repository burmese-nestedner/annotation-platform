"""Validation engine: BIOES (same messages as the frontend), nesting, depth."""

from app.services import validation as v
from app.services.validation import ProjectRules, sentence_spans, validate_sentence

CODES = {"PER", "TITLE", "FAC_BRIDGE", "ORG_COMPANY", "URBAN_SETTLEMENT", "COUNTRY"}


def rules(layers: int = 3, **kw) -> ProjectRules:
    return ProjectRules(num_layers=layers, entity_codes=CODES, **kw)


def codes(issues: list[v.Issue]) -> list[tuple[int, int, str]]:
    return [(i.token_index, i.layer, i.code) for i in issues]


# guideline "How to read the examples": [[[ဦး]TITLE [ပိန်]PER]PER တံတား]FAC_BRIDGE
BRIDGE = [
    ["B-FAC_BRIDGE", "B-PER", "S-TITLE"],  # ဦး
    ["I-FAC_BRIDGE", "E-PER", "S-PER"],  # ပိန်
    ["E-FAC_BRIDGE", "O", "O"],  # တံတား
]


def test_guideline_bridge_example_is_valid() -> None:
    assert validate_sentence(BRIDGE, rules()) == []


def test_all_o_and_empty_sentence_are_valid() -> None:
    assert validate_sentence([["O"], ["O", "O"], []], rules()) == []
    assert validate_sentence([], rules()) == []


def test_messages_match_frontend() -> None:
    issues = validate_sentence([["B-PER"], ["O"]], rules(1))
    assert issues[0].message == (
        '"B-PER" is not closed. Continue with I-PER or end with E-PER; '
        "use S-PER for a single-token entity."
    )
    (orphan,) = validate_sentence([["E-PER"]], rules(1))
    assert orphan.message == (
        '"E-PER" has nothing to close. Start the entity with B-PER, '
        "or use S-PER for a single token."
    )
    (bad,) = validate_sentence([["X-PER"]], rules(1))
    assert bad.code == v.INVALID_TAG
    (unknown,) = validate_sentence([["S-ORG"]], rules(1))
    assert unknown.message == '"ORG" is not an entity type in this project.'


def test_bioes_span_rules() -> None:
    # B not closed at end of sentence (spec §8: ends abruptly)
    assert codes(validate_sentence([["B-PER"], ["I-PER"]], rules(1))) == [(1, 1, v.NOT_CLOSED)]
    # single-token B alone (should be S)
    assert codes(validate_sentence([["B-PER"], ["O"]], rules(1))) == [(0, 1, v.NOT_CLOSED)]
    # orphan I then E is reported once
    assert codes(validate_sentence([["I-PER"], ["E-PER"]], rules(1))) == [(0, 1, v.ORPHAN)]


def test_type_mismatch_reported_once() -> None:
    issues = validate_sentence([["B-PER"], ["E-TITLE"]], rules(1))
    assert [i.code for i in issues] == [v.TYPE_MISMATCH]


def test_child_without_parent() -> None:
    issues = validate_sentence([["O", "S-PER"]], rules())
    assert codes(issues) == [(0, 2, v.NO_PARENT)]


def test_child_crossing_parent() -> None:
    sent = [
        ["O", "B-PER"],
        ["B-FAC_BRIDGE", "E-PER"],
        ["E-FAC_BRIDGE", "O"],
    ]
    assert codes(validate_sentence(sent, rules())) == [(0, 2, v.CROSSING)]


def test_same_boundaries_as_parent_is_rejected() -> None:
    sent = [["B-FAC_BRIDGE", "B-PER"], ["E-FAC_BRIDGE", "E-PER"]]
    assert codes(validate_sentence(sent, rules())) == [(0, 2, v.SAME_BOUNDARIES)]


def test_sharing_one_boundary_is_allowed() -> None:
    sent = [["B-FAC_BRIDGE", "S-PER"], ["E-FAC_BRIDGE", "O"]]
    assert validate_sentence(sent, rules()) == []


def test_parallel_children_share_a_layer() -> None:
    sent = [
        ["B-ORG_COMPANY", "S-COUNTRY"],
        ["I-ORG_COMPANY", "S-URBAN_SETTLEMENT"],
        ["E-ORG_COMPANY", "O"],
    ]
    assert validate_sentence(sent, rules()) == []


def test_layer3_must_sit_in_layer2_not_just_layer1() -> None:
    sent = [
        ["B-FAC_BRIDGE", "S-PER", "O"],
        ["E-FAC_BRIDGE", "O", "S-TITLE"],  # inside L1, but no L2 parent
    ]
    assert codes(validate_sentence(sent, rules())) == [(1, 3, v.NO_PARENT)]


def test_depth_limit() -> None:
    assert codes(validate_sentence([["S-PER", "S-PER"]], rules(1))) == [(0, 2, v.TOO_DEEP)]
    assert validate_sentence([["S-PER", "O", "O"]], rules(1)) == []  # extra O is fine


def test_nestable_flag() -> None:
    r = rules(nestable={"PER", "TITLE"})
    assert validate_sentence(BRIDGE, r) == []
    sent = [["B-ORG_COMPANY", "S-COUNTRY"], ["E-ORG_COMPANY", "O"]]
    assert codes(validate_sentence(sent, r)) == [(0, 2, v.NOT_NESTABLE)]


def test_nesting_rules() -> None:
    r = rules(nesting_rules={("FAC_BRIDGE", "PER"), ("PER", "TITLE"), ("PER", "PER")})
    assert validate_sentence(BRIDGE, r) == []
    sent = [["B-ORG_COMPANY", "S-PER"], ["E-ORG_COMPANY", "O"]]
    assert codes(validate_sentence(sent, r)) == [(0, 2, v.RULE_NOT_ALLOWED)]


def test_broken_parent_layer_skips_nesting_checks() -> None:
    # layer 1 is already red; do not pile containment errors on top
    sent = [["B-PER", "S-TITLE"], ["O", "O"]]
    assert codes(validate_sentence(sent, rules())) == [(0, 1, v.NOT_CLOSED)]


def test_sentence_spans() -> None:
    spans = sentence_spans(BRIDGE, 3)
    assert {(s.layer, s.start, s.end, s.code) for s in spans} == {
        (1, 0, 2, "FAC_BRIDGE"),
        (2, 0, 1, "PER"),
        (3, 0, 0, "TITLE"),
        (3, 1, 1, "PER"),
    }
