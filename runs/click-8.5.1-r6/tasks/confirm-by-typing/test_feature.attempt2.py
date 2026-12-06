"""Acceptance tests for ``click.confirm_by_typing``."""

import pytest

import click
from click.testing import CliRunner


def _make_cmd(text, expected, **kwargs):
    @click.command()
    def cmd():
        click.echo(click.confirm_by_typing(text, expected, **kwargs))

    return cmd


def _invoke(cmd, input):
    return CliRunner().invoke(cmd, input=input)


def test_match_returns_true_exact_prompt():
    """Requirements: R1. Matching input returns True with the exact prompt."""
    result = _invoke(_make_cmd("Delete the database?", "mydb"), "mydb\n")
    assert result.exit_code == 0
    assert result.output == "Delete the database? Type 'mydb' to confirm: mydb\nTrue\n"


def test_prompt_shows_expected_literally_with_quote():
    """Requirements: R1. Expected is inserted literally, not repr-escaped."""
    result = _invoke(_make_cmd("Remove?", "it's"), "it's\n")
    assert result.exit_code == 0
    assert result.output == "Remove? Type 'it's' to confirm: it's\nTrue\n"


def test_prompt_shows_expected_with_backslash_literally():
    """Requirements: R1. Special characters in expected are not escaped."""
    result = _invoke(_make_cmd("Remove?", "a\\b"), "a\\b\n")
    assert result.exit_code == 0
    assert result.output == "Remove? Type 'a\\b' to confirm: a\\b\nTrue\n"


def test_accessible_from_termui_and_full_prompt_passed(monkeypatch):
    """Requirements: R1. Available as click.termui.confirm_by_typing; prompt text."""
    assert click.termui.confirm_by_typing is click.confirm_by_typing
    received = []

    def capture(text):
        received.append(text)
        return "mydb"

    monkeypatch.setattr("click.termui.visible_prompt_func", capture)
    assert click.confirm_by_typing("Delete the database?", "mydb") is True
    assert received == ["Delete the database? Type 'mydb' to confirm: "]


def test_ansi_stripped_from_prompt_without_color():
    """Requirements: R1. ANSI styles in text are stripped when color is off."""
    text = click.style("Delete?", fg="red")
    result = CliRunner().invoke(_make_cmd(text, "mydb"), input="mydb\n", color=False)
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: mydb\nTrue\n"


def test_surrounding_whitespace_stripped():
    """Requirements: R2. Surrounding whitespace is stripped before comparison."""
    result = _invoke(_make_cmd("Delete the database?", "mydb"), "  mydb  \n")
    assert result.exit_code == 0
    assert result.output.endswith("True\n")
    assert result.output.startswith("Delete the database? Type 'mydb' to confirm: ")


def test_tab_whitespace_stripped():
    """Requirements: R2. Tabs around the input are stripped too."""
    result = _invoke(_make_cmd("Delete?", "mydb"), "\tmydb\t\n")
    assert result.exit_code == 0
    assert result.output.endswith("True\n")


def test_mismatch_returns_false_no_message():
    """Requirements: R2. A different word returns False without a message."""
    result = _invoke(_make_cmd("Delete the database?", "mydb"), "nope\n")
    assert result.exit_code == 0
    assert result.output == "Delete the database? Type 'mydb' to confirm: nope\nFalse\n"


@pytest.mark.parametrize("value", ["myd", "", "mydbx", "my db", "xmydb"])
def test_other_inputs_return_false(value):
    """Requirements: R2. Prefixes, empty input and inner whitespace do not match."""
    result = _invoke(_make_cmd("Delete?", "mydb"), f"{value}\n")
    assert result.exit_code == 0
    assert result.output == f"Delete? Type 'mydb' to confirm: {value}\nFalse\n"


def test_never_reprompts():
    """Requirements: R2. A mismatch does not prompt again."""
    result = _invoke(_make_cmd("Delete?", "mydb"), "nope\nmydb\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: nope\nFalse\n"


def test_empty_line_never_reprompts():
    """Requirements: R2. Empty input returns False without re-prompting."""
    result = _invoke(_make_cmd("Delete?", "mydb"), "\nmydb\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: \nFalse\n"


def test_expected_not_stripped():
    """Requirements: R2. Expected with surrounding whitespace is used as given."""
    result = _invoke(_make_cmd("Delete?", " mydb"), " mydb\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type ' mydb' to confirm:  mydb\nFalse\n"


def test_case_sensitive_by_default():
    """Requirements: R3. Default comparison is case sensitive."""
    result = _invoke(_make_cmd("Delete?", "mydb"), "MYDB\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: MYDB\nFalse\n"


def test_case_sensitive_true_explicit():
    """Requirements: R3. case_sensitive=True rejects different case."""
    result = _invoke(_make_cmd("Delete?", "MyDb", case_sensitive=True), "mydb\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'MyDb' to confirm: mydb\nFalse\n"


def test_case_insensitive_matches():
    """Requirements: R3. case_sensitive=False matches; prompt shows expected as given."""
    result = _invoke(_make_cmd("Delete?", "mydb", case_sensitive=False), "MYDB\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: MYDB\nTrue\n"


def test_case_insensitive_uses_casefold():
    """Requirements: R3. casefold is used, so STRASSE matches straße."""
    result = _invoke(_make_cmd("Delete?", "straße", case_sensitive=False), "STRASSE\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'straße' to confirm: STRASSE\nTrue\n"


def test_case_insensitive_still_rejects_other_word_and_strips():
    """Requirements: R3, R2. Case-insensitive mode still strips and rejects others."""
    cmd = _make_cmd("Delete?", "MyDb", case_sensitive=False)
    result = _invoke(cmd, "  mYdB \n")
    assert result.exit_code == 0
    assert result.output.endswith("True\n")
    result = _invoke(cmd, "MYD\n")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'MyDb' to confirm: MYD\nFalse\n"


def _abort_cmd(**kwargs):
    @click.command()
    def cmd():
        click.confirm_by_typing("Delete the database?", "mydb", abort=True, **kwargs)
        click.echo("dropped")

    return cmd


def test_abort_on_mismatch():
    """Requirements: R4. abort=True turns a mismatch into click.Abort."""
    result = _invoke(_abort_cmd(), "nope\n")
    assert result.exit_code == 1
    assert result.output == (
        "Delete the database? Type 'mydb' to confirm: nope\nAborted!\n"
    )
    assert result.stderr == "Aborted!\n"


def test_abort_on_match_returns_true():
    """Requirements: R4. abort=True with matching input returns True."""

    @click.command()
    def cmd():
        rv = click.confirm_by_typing("Delete the database?", "mydb", abort=True)
        click.echo(rv)
        click.echo("dropped")

    result = _invoke(cmd, "mydb\n")
    assert result.exit_code == 0
    assert result.output == (
        "Delete the database? Type 'mydb' to confirm: mydb\nTrue\ndropped\n"
    )


def test_abort_on_empty_line():
    """Requirements: R4. Empty input with abort=True raises Abort."""
    result = _invoke(_abort_cmd(), "\n")
    assert result.exit_code == 1
    assert result.output == "Delete the database? Type 'mydb' to confirm: \nAborted!\n"


def test_abort_case_mismatch_and_direct_raise(monkeypatch):
    """Requirements: R4, R3. Case mismatch with abort=True raises click.Abort."""
    monkeypatch.setattr("click.termui.visible_prompt_func", lambda text: "MYDB")
    with pytest.raises(click.Abort):
        click.confirm_by_typing("Delete?", "mydb", abort=True)
    assert click.confirm_by_typing("Delete?", "mydb", case_sensitive=False, abort=True)


def test_eof_aborts_without_abort_flag():
    """Requirements: R5. EOF raises Abort even when abort=False."""
    result = _invoke(_make_cmd("Delete the database?", "mydb"), "")
    assert result.exit_code == 1
    assert result.output == "Delete the database? Type 'mydb' to confirm: Aborted!\n"


def test_eof_aborts_with_abort_flag():
    """Requirements: R5. EOF raises Abort when abort=True."""
    result = _invoke(_abort_cmd(), "")
    assert result.exit_code == 1
    assert result.output == "Delete the database? Type 'mydb' to confirm: Aborted!\n"


@pytest.mark.parametrize("exc", [KeyboardInterrupt, EOFError])
@pytest.mark.parametrize("abort", [False, True])
def test_interrupt_raises_abort(monkeypatch, exc, abort):
    """Requirements: R5. KeyboardInterrupt/EOFError while reading raise click.Abort."""

    def f(text):
        raise exc()

    monkeypatch.setattr("click.termui.visible_prompt_func", f)
    with pytest.raises(click.Abort):
        click.confirm_by_typing("Delete?", "mydb", abort=abort)


def test_err_sends_prompt_to_stderr():
    """Requirements: R6. err=True writes the prompt and echoed input to stderr."""

    @click.command()
    def cmd():
        click.confirm_by_typing("Delete?", "mydb", err=True)

    result = _invoke(cmd, "mydb\n")
    assert result.exit_code == 0
    assert result.stderr == "Delete? Type 'mydb' to confirm: mydb\n"
    assert result.stdout == ""


def test_err_returns_value_and_mismatch():
    """Requirements: R6, R2. err=True still returns the comparison result."""

    @click.command()
    def cmd():
        rv = click.confirm_by_typing("Delete?", "mydb", err=True)
        click.echo(rv)

    result = _invoke(cmd, "nope\n")
    assert result.exit_code == 0
    assert result.stderr == "Delete? Type 'mydb' to confirm: nope\n"
    assert result.stdout == "False\n"


def test_err_false_uses_stdout():
    """Requirements: R6. Without err the prompt goes to stdout."""

    @click.command()
    def cmd():
        click.confirm_by_typing("Delete?", "mydb")

    result = _invoke(cmd, "mydb\n")
    assert result.exit_code == 0
    assert result.stdout == "Delete? Type 'mydb' to confirm: mydb\n"
    assert result.stderr == ""


def test_empty_text_prompt():
    """Requirements: R7. Empty text gives a prompt without leading space."""
    result = _invoke(_make_cmd("", "mydb"), "mydb\n")
    assert result.exit_code == 0
    assert result.output == "Type 'mydb' to confirm: mydb\nTrue\n"


def test_empty_text_prompt_passed_to_prompt_func(monkeypatch):
    """Requirements: R7. The prompt text for empty text is exact."""
    received = []

    def capture(text):
        received.append(text)
        return "nope"

    monkeypatch.setattr("click.termui.visible_prompt_func", capture)
    assert click.confirm_by_typing("", "mydb") is False
    assert received == ["Type 'mydb' to confirm: "]


def test_empty_text_mismatch():
    """Requirements: R7, R2. Empty text with mismatching input returns False."""
    result = _invoke(_make_cmd("", "mydb"), "x\n")
    assert result.exit_code == 0
    assert result.output == "Type 'mydb' to confirm: x\nFalse\n"


@pytest.mark.parametrize("expected", ["", " ", "   ", "\t\n"])
def test_empty_expected_raises_value_error(monkeypatch, expected):
    """Requirements: R8. Empty or whitespace expected raises ValueError first."""
    calls = []

    def capture(text):
        calls.append(text)
        return ""

    monkeypatch.setattr("click.termui.visible_prompt_func", capture)
    with pytest.raises(ValueError) as exc_info:
        click.confirm_by_typing("Delete?", expected)
    assert str(exc_info.value) == "'expected' must not be empty."
    assert calls == []


def test_empty_expected_no_prompt_written():
    """Requirements: R8. No prompt is written and no input read."""

    @click.command()
    def cmd():
        click.confirm_by_typing("Delete?", "", abort=True)

    result = CliRunner().invoke(cmd, input="\n")
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "'expected' must not be empty."
    assert result.output == ""


def test_empty_expected_with_options_still_raises(monkeypatch):
    """Requirements: R8. ValueError also with case_sensitive=False and err=True."""
    monkeypatch.setattr("click.termui.visible_prompt_func", lambda text: " ")
    with pytest.raises(ValueError, match=r"^'expected' must not be empty\.$"):
        click.confirm_by_typing("", "  ", case_sensitive=False, err=True)


def test_confirm_unchanged_alongside():
    """Requirements: R1, R2. click.confirm keeps its behaviour next to the helper."""

    @click.command()
    def cmd():
        a = click.confirm("Proceed?")
        b = click.confirm_by_typing("Delete?", "mydb")
        click.echo(a)
        click.echo(b)

    result = _invoke(cmd, "maybe\ny\nmydb\n")
    assert result.exit_code == 0
    assert result.output == (
        "Proceed? [y/N]: maybe\nError: invalid input\n"
        "Proceed? [y/N]: y\n"
        "Delete? Type 'mydb' to confirm: mydb\nTrue\nTrue\n"
    )
