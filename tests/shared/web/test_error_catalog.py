import re
from pathlib import Path

from app.shared.kernel.errors import DEFAULT_MESSAGES, ErrorCode
from app.shared.web.error_catalog import ERROR_STATUS, catalog_markdown, docs_url

CONTRACT = Path(__file__).resolve().parents[3] / "docs" / "api-contract.md"


def test_every_code_has_a_status_and_a_default_message() -> None:  # R4
    assert set(ERROR_STATUS) == set(ErrorCode)
    assert set(DEFAULT_MESSAGES) == set(ErrorCode)
    for code in ErrorCode:
        assert 400 <= ERROR_STATUS[code] <= 599
        assert DEFAULT_MESSAGES[code].endswith(".")


def test_catalog_matches_the_public_contract() -> None:
    text = CONTRACT.read_text(encoding="utf-8")
    section = text.split("### Error catalog", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| `([A-Z_]+)` \| (\d{3}) \|", section, flags=re.MULTILINE)
    assert {code: int(status) for code, status in rows} == {
        str(code): status for code, status in ERROR_STATUS.items()
    }


def test_docs_url_points_at_the_catalog_anchor() -> None:
    assert docs_url(ErrorCode.VALIDATION_FAILED) == "/docs#errors-validation_failed"
    assert 'id="errors-validation_failed"' in catalog_markdown()
