"""docs/testing.md names the test that proves each business workflow: every one must exist."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / "docs/testing.md").read_text(encoding="utf-8")
REFERENCE = re.compile(r"`(tests/[\w/]+\.py)::(test_\w+)`")


def test_every_test_the_testing_doc_names_exists():
    references = REFERENCE.findall(DOC)
    assert len(references) > 27, "docs/testing.md names fewer tests than it has workflows?"
    missing = [
        f"{path}::{name}"
        for path, name in references
        if not (ROOT / path).is_file()
        or not re.search(
            rf"^(async )?def {name}\(", (ROOT / path).read_text(encoding="utf-8"), re.M
        )
    ]
    assert missing == [], f"docs/testing.md names tests that do not exist: {missing}"
