import sys

import pytest

import click
from click.testing import CliRunner

PROMPT = "Delete the database? Type 'mydb' to confirm: "


def _run(input, *args, **kwargs):
    """Invoke a command that echoes the return value of confirm_by_typing."""

    @click.command()
    def drop():
        click.echo(click.confirm_by_typing(*args, **kwargs))

    return CliRunner().invoke(drop, input=input)


def _capture(input, *args, **kwargs):
    """Invoke a command and record the returned value (not echoed)."""
    seen = []

    @click.command()
    def drop():
        seen.append(click.confirm_by_typing(*args, **kwargs))

    result = CliRunner().invoke(drop, input=input)
    return result, seen


def test_matching_input_returns_true_exact_prompt():
    """Requirements: R1. Matching input returns True with the exact prompt."""
    result = _run("mydb\n", "Delete the database?", "mydb")
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "Delete the database? Type 'mydb' to confirm: mydb\nTrue\n"


def test_return_value_is_bool_true():
    """Requirements: R1. The return value is the bool True for a match."""
    result, seen = _capture("mydb\n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert seen == [True]
    assert seen[0] is True
    assert result.output == PROMPT + "mydb\n"


def test_expected_with_single_quote_shown_literally():
    """Requirements: R1. Expected is inserted literally, not repr-escaped."""
    result = _run("it's\n", "Remove?", "it's")
    assert result.exit_code == 0
    assert result.output == "Remove? Type 'it's' to confirm: it's\nTrue\n"


def test_expected_with_special_chars_shown_literally():
    """Requirements: R1. Expected with backslash and double quotes is shown as is."""
    result = _run('a\\b"c\n', "Remove?", 'a\\b"c')
    assert result.exit_code == 0
    assert result.output == 'Remove? Type \'a\\b"c\' to confirm: a\\b"c\nTrue\n'


def test_public_api_exports_and_docstring():
    """Requirements: R1. Exported from click and click.termui, with versionadded."""
    import click.termui

    assert click.termui.confirm_by_typing is click.confirm_by_typing
    assert ".. versionadded:: 8.6" in click.confirm_by_typing.__doc__


def test_positional_argument_order():
    """Requirements: R1, R4. Parameters accept positional order text, expected, abort."""

    @click.command()
    def drop():
        click.confirm_by_typing("Delete the database?", "mydb", True)
        click.echo("dropped")

    result = CliRunner().invoke(drop, input="nope\n")
    assert result.exit_code == 1
    assert result.output == PROMPT + "nope\nAborted!\n"


def test_surrounding_whitespace_stripped():
    """Requirements: R2. Leading and trailing whitespace is stripped."""
    result = _run("  mydb  \n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert result.output == PROMPT + "  mydb  \nTrue\n"


def test_tab_whitespace_stripped():
    """Requirements: R2. Tabs around the input are stripped too."""
    result = _run("\tmydb\t\n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert result.output.endswith("True\n")


def test_mismatch_returns_false_no_message():
    """Requirements: R2. A different word returns False with no extra message."""
    result = _run("nope\n", "Delete the database?", "mydb")
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "Delete the database? Type 'mydb' to confirm: nope\nFalse\n"


@pytest.mark.parametrize("value", ["myd", "", "mydbx", "my db", "xmydb"])
def test_non_matching_inputs_return_false(value):
    """Requirements: R2. Prefixes, empty input, extra and inner whitespace fail."""
    result, seen = _capture(f"{value}\n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert seen == [False]
    assert seen[0] is False
    assert result.output == PROMPT + f"{value}\n"


def test_no_reprompt_after_mismatch():
    """Requirements: R2. The user is asked once only, never re-prompted."""
    result = _run("nope\nmydb\n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert result.output == PROMPT + "nope\nFalse\n"


def test_empty_input_no_reprompt():
    """Requirements: R2. Empty input returns False and does not re-prompt."""
    result = _run("\nmydb\n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert result.output == PROMPT + "\nFalse\n"


def test_expected_not_stripped():
    """Requirements: R2. Expected with surrounding whitespace never matches."""
    result, seen = _capture(" mydb\n", "Delete?", " mydb")
    assert result.exit_code == 0
    assert seen == [False]
    assert result.output == "Delete? Type ' mydb' to confirm:  mydb\n"


def test_case_sensitive_default_rejects_other_case():
    """Requirements: R3. Default comparison is case sensitive."""
    result = _run("MYDB\n", "Delete the database?", "mydb")
    assert result.exit_code == 0
    assert result.output == PROMPT + "MYDB\nFalse\n"


def test_case_sensitive_true_explicit():
    """Requirements: R3. Explicit case_sensitive=True rejects other case."""
    result, seen = _capture("Mydb\n", "Delete?", "mydb", case_sensitive=True)
    assert result.exit_code == 0
    assert seen == [False]


def test_case_insensitive_accepts_other_case():
    """Requirements: R3. case_sensitive=False matches; prompt shows expected as is."""
    result = _run("MYDB\n", "Delete?", "mydb", case_sensitive=False)
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: MYDB\nTrue\n"


def test_case_insensitive_prompt_keeps_expected_case():
    """Requirements: R3. The prompt keeps the original case of expected."""
    result = _run("mydb\n", "Delete?", "MyDB", case_sensitive=False)
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'MyDB' to confirm: mydb\nTrue\n"


def test_case_insensitive_uses_casefold():
    """Requirements: R3. casefold is used, so STRASSE matches straße."""
    result = _run("STRASSE\n", "Rename?", "straße", case_sensitive=False)
    assert result.exit_code == 0
    assert result.output == "Rename? Type 'straße' to confirm: STRASSE\nTrue\n"

    result = _run("STRASSE\n", "Rename?", "straße")
    assert result.exit_code == 0
    assert result.output == "Rename? Type 'straße' to confirm: STRASSE\nFalse\n"


def test_case_insensitive_strips_and_mismatch():
    """Requirements: R2, R3. Stripping applies; a different word still fails."""
    result, seen = _capture("  MyDb \n", "Delete?", "mydb", case_sensitive=False)
    assert seen == [True]
    result, seen = _capture("nope\n", "Delete?", "mydb", case_sensitive=False)
    assert seen == [False]
    assert result.output == "Delete? Type 'mydb' to confirm: nope\n"


def test_abort_on_mismatch():
    """Requirements: R4. abort=True turns a mismatch into Abort."""

    @click.command()
    def drop():
        click.confirm_by_typing("Delete the database?", "mydb", abort=True)
        click.echo("dropped")

    result = CliRunner().invoke(drop, input="nope\n")
    assert result.exit_code == 1
    assert result.output == "Delete the database? Type 'mydb' to confirm: nope\nAborted!\n"
    assert "Aborted!\n" in result.stderr
    assert "dropped" not in result.output


def test_abort_on_match_returns_true():
    """Requirements: R4. abort=True with matching input returns True."""
    seen = []

    @click.command()
    def drop():
        seen.append(
            click.confirm_by_typing("Delete the database?", "mydb", abort=True)
        )
        click.echo("dropped")

    result = CliRunner().invoke(drop, input="mydb\n")
    assert result.exit_code == 0
    assert seen == [True]
    assert result.output == PROMPT + "mydb\ndropped\n"


def test_abort_on_empty_input_no_reprompt():
    """Requirements: R4. Empty input with abort=True aborts without re-prompting."""

    @click.command()
    def drop():
        click.confirm_by_typing("Delete the database?", "mydb", abort=True)
        click.echo("dropped")

    result = CliRunner().invoke(drop, input="\nmydb\n")
    assert result.exit_code == 1
    assert result.output == PROMPT + "\nAborted!\n"


def test_abort_raises_click_abort_directly():
    """Requirements: R4. The exception raised is click.Abort."""
    runner = CliRunner()
    with runner.isolation(input="MYDB\n"):
        with pytest.raises(click.Abort):
            click.confirm_by_typing("Delete?", "mydb", abort=True)


def test_abort_case_insensitive_combination():
    """Requirements: R3, R4. abort=True honours case_sensitive=False."""
    runner = CliRunner()
    with runner.isolation(input="MYDB\n"):
        assert (
            click.confirm_by_typing(
                "Delete?", "mydb", abort=True, case_sensitive=False
            )
            is True
        )
    with runner.isolation(input="nope\n"):
        with pytest.raises(click.Abort):
            click.confirm_by_typing(
                "Delete?", "mydb", abort=True, case_sensitive=False
            )


def test_eof_aborts_without_abort_flag():
    """Requirements: R5. EOF raises Abort even with abort=False."""
    result = _run("", "Delete the database?", "mydb")
    assert result.exit_code == 1
    assert result.output == "Delete the database? Type 'mydb' to confirm: Aborted!\n"


def test_eof_aborts_with_abort_flag():
    """Requirements: R5. EOF raises Abort with abort=True as well."""

    @click.command()
    def drop():
        click.confirm_by_typing("Delete the database?", "mydb", abort=True)
        click.echo("dropped")

    result = CliRunner().invoke(drop, input="")
    assert result.exit_code == 1
    assert result.output == PROMPT + "Aborted!\n"


def test_eof_raises_click_abort_directly():
    """Requirements: R5. Calling directly with no input raises click.Abort."""
    runner = CliRunner()
    with runner.isolation(input=""):
        caught = None
        try:
            click.confirm_by_typing("Delete?", "mydb")
        except BaseException as e:  # noqa: B036
            caught = e
    assert isinstance(caught, click.Abort)


@pytest.mark.parametrize("exc", [KeyboardInterrupt, EOFError])
@pytest.mark.parametrize("abort", [False, True])
def test_interrupt_raises_click_abort(monkeypatch, exc, abort):
    """Requirements: R5. Ctrl-C or EOF while reading input raises click.Abort."""
    import click.termui

    def raising(prompt=None):
        raise exc()

    monkeypatch.setattr(click.termui, "visible_prompt_func", raising)
    caught = None
    try:
        click.confirm_by_typing("Delete?", "mydb", abort=abort)
    except BaseException as e:  # noqa: B036
        caught = e
    assert isinstance(caught, click.Abort)


def test_err_true_sends_prompt_to_stderr():
    """Requirements: R6. err=True writes the prompt and echoed input to stderr."""
    result, seen = _capture("mydb\n", "Delete?", "mydb", err=True)
    assert result.exit_code == 0
    assert seen == [True]
    assert result.stderr == "Delete? Type 'mydb' to confirm: mydb\n"
    assert result.stdout == ""


def test_err_true_mismatch():
    """Requirements: R6. err=True mismatch returns False and stdout stays empty."""
    result, seen = _capture("nope\n", "Delete?", "mydb", err=True)
    assert result.exit_code == 0
    assert seen == [False]
    assert result.stderr == "Delete? Type 'mydb' to confirm: nope\n"
    assert result.stdout == ""


def test_err_true_abort():
    """Requirements: R4, R6. err=True with abort=True prints everything to stderr."""

    @click.command()
    def drop():
        click.confirm_by_typing("Delete?", "mydb", abort=True, err=True)
        click.echo("dropped")

    result = CliRunner().invoke(drop, input="nope\n")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Delete? Type 'mydb' to confirm: nope\nAborted!\n"


def test_err_false_default_uses_stdout():
    """Requirements: R6. Without err the prompt goes to stdout like click.confirm."""
    result, seen = _capture("mydb\n", "Delete?", "mydb")
    assert seen == [True]
    assert result.stdout == "Delete? Type 'mydb' to confirm: mydb\n"
    assert result.stderr == ""


def test_empty_text_prompt():
    """Requirements: R7. Empty text gives a prompt without leading space."""
    result = _run("mydb\n", "", "mydb")
    assert result.exit_code == 0
    assert result.output == "Type 'mydb' to confirm: mydb\nTrue\n"


def test_empty_text_mismatch():
    """Requirements: R7. Empty text prompt with mismatch returns False."""
    result, seen = _capture("nope\n", "", "mydb")
    assert result.exit_code == 0
    assert seen == [False]
    assert result.output == "Type 'mydb' to confirm: nope\n"


def test_empty_text_eof():
    """Requirements: R5, R7. Empty text prompt with EOF aborts."""
    result = _run("", "", "mydb")
    assert result.exit_code == 1
    assert result.output == "Type 'mydb' to confirm: Aborted!\n"


@pytest.mark.parametrize("expected", ["", " ", "   ", "\t", " \n "])
def test_empty_expected_raises_value_error(expected):
    """Requirements: R8. Empty or whitespace-only expected raises ValueError."""
    runner = CliRunner()
    with runner.isolation(input="mydb\n") as (out, err, mixed):
        with pytest.raises(ValueError) as exc_info:
            click.confirm_by_typing("Delete?", expected)
        remaining = sys.stdin.read()
    assert str(exc_info.value) == "'expected' must not be empty."
    assert mixed.getvalue() == b""
    assert remaining == "mydb\n"


@pytest.mark.parametrize("abort", [False, True])
def test_empty_expected_no_prompt_under_invoke(abort):
    """Requirements: R8. ValueError is raised before any prompt is written."""

    @click.command()
    def drop():
        click.confirm_by_typing("Delete?", "", abort=abort)

    result = CliRunner().invoke(drop, input="\n")
    assert result.exit_code == 1
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "'expected' must not be empty."
    assert result.output == ""


def test_ansi_stripped_from_prompt_without_color():
    """Requirements: R1. ANSI styles in text are stripped when color is off."""
    result = _run("mydb\n", click.style("Delete?", fg="red"), "mydb")
    assert result.exit_code == 0
    assert result.output == "Delete? Type 'mydb' to confirm: mydb\nTrue\n"


def test_confirm_unchanged_alongside():
    """Requirements: R1, R2. click.confirm keeps its behaviour next to the helper."""

    @click.command()
    def drop():
        click.echo(click.confirm("Sure?"))
        click.echo(click.confirm_by_typing("Delete?", "mydb"))

    result = CliRunner().invoke(drop, input="x\ny\nmydb\n")
    assert result.exit_code == 0
    assert result.output == (
        "Sure? [y/N]: x\nError: invalid input\nSure? [y/N]: y\nTrue\n"
        "Delete? Type 'mydb' to confirm: mydb\nTrue\n"
    )
