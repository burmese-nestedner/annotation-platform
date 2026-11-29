"""Server-side annotation checks for one sentence (spec §7-§8, guideline R12).

Pure functions: no database access, so the same code serves POST /validate and the
bulk save. BIOES messages match frontend/src/utils/bioes.ts word for word, so the
grid shows the same text whether the check ran in the browser or on the server.

Layers are 1-based here and in the API; token indexes are 0-based positions.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.services.tags import OUTSIDE, parse_tag

# error codes (stable; the frontend may switch on them)
INVALID_TAG = "invalid_tag"
UNKNOWN_TYPE = "unknown_type"
NOT_CLOSED = "not_closed"
ORPHAN = "orphan"
TYPE_MISMATCH = "type_mismatch"
TOO_DEEP = "too_deep"
NO_PARENT = "no_parent"
CROSSING = "crossing"
SAME_BOUNDARIES = "same_boundaries"
NOT_NESTABLE = "not_nestable"
RULE_NOT_ALLOWED = "nesting_rule"


@dataclass(frozen=True)
class Span:
    layer: int
    start: int  # first token index
    end: int  # last token index (inclusive)
    code: str

    def contains(self, other: Span) -> bool:
        return self.start <= other.start and other.end <= self.end

    def overlaps(self, other: Span) -> bool:
        return self.start <= other.end and other.start <= self.end


@dataclass(frozen=True)
class Issue:
    token_index: int
    layer: int
    code: str
    message: str


@dataclass
class ProjectRules:
    """What a sentence is checked against; built once per request from the project."""

    num_layers: int
    entity_codes: set[str]
    nestable: set[str] | None = None  # None = every type may be nested
    # allowed (parent code, child code); empty = any pair passes this check
    nesting_rules: set[tuple[str, str]] = field(default_factory=set)


def _not_closed(tag: str, code: str) -> str:
    return (
        f'"{tag}" is not closed. Continue with I-{code} or end with E-{code}; '
        f"use S-{code} for a single-token entity."
    )


def _check_layer(
    tags: Sequence[str], layer: int, entity_codes: set[str]
) -> tuple[list[Issue], list[Span]]:
    """BIOES rules for one layer. Returns issues and the well-formed spans."""
    issues: list[Issue] = []
    spans: list[Span] = []
    # open span: code, index of the token that opened/continued it, start, still well formed
    open_code: str | None = None
    open_index = 0
    open_start = 0
    open_ok = False

    def report(i: int, code: str, message: str) -> None:
        issues.append(Issue(i, layer, code, message))

    def close_open() -> None:
        nonlocal open_code
        if open_code is not None:
            report(open_index, NOT_CLOSED, _not_closed(tags[open_index], open_code))
        open_code = None

    for i, raw in enumerate(tags):
        tag = raw or OUTSIDE
        p = parse_tag(tag)
        if p is None:
            close_open()
            report(
                i,
                INVALID_TAG,
                f'"{tag}" is not a valid tag. Use O, or B-, I-, E-, S- followed by an entity type.',
            )
            continue
        if p.prefix != OUTSIDE and p.code not in entity_codes:
            close_open()
            report(i, UNKNOWN_TYPE, f'"{p.code}" is not an entity type in this project.')
            continue

        if p.prefix in (OUTSIDE, "S"):
            close_open()
            if p.prefix == "S":
                spans.append(Span(layer, i, i, p.code))  # type: ignore[arg-type]
        elif p.prefix == "B":
            close_open()
            open_code, open_index, open_start, open_ok = p.code, i, i, True
        else:  # I or E
            role = "continue" if p.prefix == "I" else "close"
            if open_code is None:
                report(
                    i,
                    ORPHAN,
                    f'"{tag}" has nothing to {role}. Start the entity with B-{p.code}, '
                    f"or use S-{p.code} for a single token.",
                )
                open_ok, open_start = False, i
            elif open_code != p.code:
                report(
                    i,
                    TYPE_MISMATCH,
                    f'"{tag}" cannot {role} the open {open_code} entity. '
                    f"Use {p.prefix}-{open_code}, or end {open_code} first.",
                )
                open_ok = False
            if p.prefix == "I":
                # report once: a stray I- still counts as open so the next E- is not flagged again
                open_code, open_index = p.code, i
            else:
                if open_ok and open_code == p.code:
                    spans.append(Span(layer, open_start, i, p.code))  # type: ignore[arg-type]
                open_code = None
    close_open()
    return issues, spans


def _layer_label(layer: int) -> str:
    return f"Layer {layer}"


def _check_nesting(
    child: Span, parents: list[Span], rules: ProjectRules, issues: list[Issue]
) -> None:
    up = child.layer - 1
    parent = next((p for p in parents if p.contains(child)), None)
    if parent is None:
        crossed = next((p for p in parents if p.overlaps(child)), None)
        if crossed is not None:
            issues.append(
                Issue(
                    child.start,
                    child.layer,
                    CROSSING,
                    f"This {child.code} span crosses the {crossed.code} span in "
                    f"{_layer_label(up)}. A nested span must lie fully inside its parent.",
                )
            )
        else:
            issues.append(
                Issue(
                    child.start,
                    child.layer,
                    NO_PARENT,
                    f"This {child.code} span has no parent span in {_layer_label(up)}. "
                    f"Tag the outer entity first.",
                )
            )
        return

    if parent.start == child.start and parent.end == child.end:
        issues.append(
            Issue(
                child.start,
                child.layer,
                SAME_BOUNDARIES,
                f"This {child.code} span has the same boundaries as its {parent.code} parent. "
                f"Keep one label on identical boundaries.",
            )
        )
    if rules.nestable is not None and child.code not in rules.nestable:
        issues.append(
            Issue(
                child.start,
                child.layer,
                NOT_NESTABLE,
                f"{child.code} is not marked as nestable in this project, "
                f"so it cannot appear inside another entity.",
            )
        )
    elif rules.nesting_rules and (parent.code, child.code) not in rules.nesting_rules:
        issues.append(
            Issue(
                child.start,
                child.layer,
                RULE_NOT_ALLOWED,
                f"{child.code} is not allowed inside {parent.code} in this project.",
            )
        )


def validate_sentence(token_tags: Sequence[Sequence[str]], rules: ProjectRules) -> list[Issue]:
    """Check one sentence. token_tags[i][k] is token i's tag on layer k+1 (missing = O)."""
    width = max((len(t) for t in token_tags), default=0)
    issues: list[Issue] = []

    # tags beyond the project's layer count
    for i, tags in enumerate(token_tags):
        for k in range(rules.num_layers, len(tags)):
            if (tags[k] or OUTSIDE) != OUTSIDE:
                issues.append(
                    Issue(
                        i,
                        k + 1,
                        TOO_DEEP,
                        f"This project has {rules.num_layers} "
                        f"{'layer' if rules.num_layers == 1 else 'layers'}; "
                        f"{_layer_label(k + 1)} cannot be used.",
                    )
                )

    layers = min(max(width, 1), rules.num_layers)
    spans_by_layer: dict[int, list[Span]] = {}
    clean: dict[int, bool] = {}
    for k in range(layers):
        column = [(t[k] if k < len(t) else OUTSIDE) for t in token_tags]
        layer_issues, spans = _check_layer(column, k + 1, rules.entity_codes)
        issues.extend(layer_issues)
        spans_by_layer[k + 1] = spans
        clean[k + 1] = not layer_issues

    # cross-layer checks only against a parent layer whose spans are trustworthy
    for layer in range(2, layers + 1):
        if not clean.get(layer - 1, False):
            continue
        for child in spans_by_layer[layer]:
            _check_nesting(child, spans_by_layer[layer - 1], rules, issues)

    issues.sort(key=lambda x: (x.token_index, x.layer))
    return issues


def sentence_spans(token_tags: Sequence[Sequence[str]], num_layers: int) -> list[Span]:
    """Well-formed spans of a sentence (for stats and export). Unknown types are kept."""
    out: list[Span] = []
    for k in range(num_layers):
        column = [(t[k] if k < len(t) else OUTSIDE) for t in token_tags]
        codes = {p.code for tag in column if (p := parse_tag(tag)) and p.code}
        out.extend(_check_layer(column, k + 1, codes)[1])
    return out
