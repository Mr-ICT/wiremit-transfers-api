from pathlib import Path

import pytest

from scripts.check_commit_msg import FORBIDDEN, find_violations, main

BANNED_WORDS = [pattern.pattern for pattern in FORBIDDEN]


@pytest.mark.parametrize("word", BANNED_WORDS)
@pytest.mark.parametrize("case", [str.lower, str.upper, str.title])
def test_rejects_each_pattern_in_any_case(word: str, case) -> None:
    message = f"feat(x): add thing\n\n- body line\n{case(word)}: someone"
    assert find_violations(message) == [word]


def test_accepts_clean_message() -> None:
    assert find_violations("feat(transfers): add atomic cancel\n\n- one conditional UPDATE") == []


def test_ignores_git_comment_lines() -> None:
    assert find_violations(f"chore(repo): tidy\n# {BANNED_WORDS[1]} git template") == []


def test_main_reads_message_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad"
    bad.write_text(f"feat(x): y\n\n{BANNED_WORDS[0]}: z", encoding="utf-8")
    good = tmp_path / "good"
    good.write_text("feat(x): y", encoding="utf-8")
    assert main([str(bad)]) == 1
    assert main([str(good)]) == 0


def test_main_checks_text_argument() -> None:
    assert main(["--text", f"feat(x): made with {BANNED_WORDS[2]}"]) == 1
    assert main(["--text", "feat(x): clean title"]) == 0


def test_main_rejects_bad_usage() -> None:
    assert main([]) == 2
