from tests.hooks.conftest import load_hook

sv = load_hook("spec_validator")

GOOD_DESIGN = """---
title: x
---
# Overview
## Non-Goals
- nada
"""

NO_FRONTMATTER = """# Overview
## Non-Goals
- nada
"""

DUP_ADR = """---
title: x
---
## Non-Goals
- nada
ADR-001 ... ADR-001
"""


def test_good_design_no_issues():
    assert sv.validate("docs/design/2026-x.md", GOOD_DESIGN) == []


def test_missing_frontmatter_flagged():
    issues = sv.validate("docs/design/2026-x.md", NO_FRONTMATTER)
    assert any("front-matter" in i for i in issues)


def test_missing_non_goals_flagged():
    issues = sv.validate("docs/design/2026-x.md", "---\nt: x\n---\n# Overview\n")
    assert any("Non-Goals" in i for i in issues)


def test_duplicate_adr_ids_flagged():
    issues = sv.validate("plans/p.md", DUP_ADR)
    assert any("ADR-" in i for i in issues)


def test_ignores_unrelated_md():
    assert sv.validate("README.md", NO_FRONTMATTER) == []
