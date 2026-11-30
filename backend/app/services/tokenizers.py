"""Pluggable tokenizers (spec §6). Each takes one sentence and returns its tokens.

oppaword: loaded from settings.oppaword_entrypoint ("package.module:function"), so the
  team can point it at the installed oppaWord package or a vendored copy.
myword:   `pip install myword` (Ye Kyaw Thu's myWord), used when installed.
pipe:     split on "|" (the wizard's manual boundaries).
none:     already tokenized; split on whitespace.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from app.core.config import get_settings

Segmenter = Callable[[str], list[str]]


class TokenizerUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class TokenizerInfo:
    value: str
    label: str
    description: str


TOKENIZERS = [
    TokenizerInfo("oppaword", "oppaWord (default)", "Burmese word segmentation on the server"),
    TokenizerInfo("myword", "myWord", "Ye Kyaw Thu's myWord word segmenter"),
    TokenizerInfo("pipe", "Pipe-delimited ( | )", "Tokens are separated by |"),
    TokenizerInfo("none", "None (pre-tokenized)", "Tokens are separated by spaces, or CoNLL"),
]


def _as_tokens(result: object) -> list[str]:
    if isinstance(result, str):
        result = result.split()
    return [t.strip() for t in result if isinstance(t, str) and t.strip()]  # type: ignore[union-attr]


def _split_pipe(text: str) -> list[str]:
    return [t.strip() for t in text.split("|") if t.strip()]


def _split_space(text: str) -> list[str]:
    return text.split()


@lru_cache
def _oppaword() -> Segmenter:
    entry = get_settings().oppaword_entrypoint
    if not entry or ":" not in entry:
        raise TokenizerUnavailable(
            "oppaWord is not configured. Set OPPAWORD_ENTRYPOINT=package.module:function in .env."
        )
    module_name, func_name = entry.split(":", 1)
    try:
        func = getattr(importlib.import_module(module_name), func_name)
    except (ImportError, AttributeError) as e:
        raise TokenizerUnavailable(f"oppaWord could not be loaded from {entry}: {e}") from e
    return lambda text: _as_tokens(func(text))


@lru_cache
def _myword() -> Segmenter:
    try:
        from myword import WordTokenizer  # type: ignore[import-not-found]
    except ImportError as e:
        raise TokenizerUnavailable("myWord is not installed (pip install myword).") from e
    tok = WordTokenizer()
    return lambda text: _as_tokens(tok.tokenize(text))


def get_segmenter(name: str) -> Segmenter:
    if name == "pipe":
        return _split_pipe
    if name == "none":
        return _split_space
    if name == "oppaword":
        return _oppaword()
    if name == "myword":
        return _myword()
    raise TokenizerUnavailable(f"Unknown tokenizer: {name}")


def is_available(name: str) -> bool:
    try:
        get_segmenter(name)
    except TokenizerUnavailable:
        return False
    return True


def tokenize(name: str, text: str) -> list[str]:
    """Segment one sentence. Text containing "|" is already pipe-tokenized (as in the wizard)."""
    if "|" in text and name != "none":
        return _split_pipe(text)
    return get_segmenter(name)(text)
