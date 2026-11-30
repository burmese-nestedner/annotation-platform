"""The demo seed files parse and import cleanly (no database needed)."""

from app.services.importer import check_import
from app.services.validation import NOT_CLOSED, ProjectRules, validate_sentence
from scripts.seed_demo import DEMO_PROJECTS, SEED_DIR, read_conll, used_codes


def test_seed_files_import_and_validate() -> None:
    issues_by_file = {}
    for demo in DEMO_PROJECTS:
        sentences = read_conll(SEED_DIR / demo.file)
        assert sentences
        codes = used_codes(sentences) | set(demo.extra_codes)
        assert not check_import(sentences, codes, demo.layers)
        rules = ProjectRules(num_layers=demo.layers, entity_codes=codes)
        issues_by_file[demo.file] = [
            (s.source_id, i.code)
            for s in sentences
            for i in validate_sentence([t.tags for t in s.tokens], rules)
        ]

    # the nested demo keeps exactly one unclosed span on purpose; everything else is clean
    assert issues_by_file.pop("burmese-nestedner-v1.conll") == [
        ("burmese-nestedner-v1-8", NOT_CLOSED)
    ]
    assert all(not v for v in issues_by_file.values()), issues_by_file
