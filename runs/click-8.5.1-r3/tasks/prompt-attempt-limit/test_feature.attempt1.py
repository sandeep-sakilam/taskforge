import inspect
import sys

import pytest

import click
import click.termui
from click.testing import CliRunner


def _int_cli(limit, **kwargs):
    @click.command()
    def cli():
        n = click.prompt("Number", type=int, attempt_limit=limit, **kwargs)
        click.echo(f"got {n}")

    return cli


def test_three_invalid_answers_abort_standalone():
    """Requirements: R1. Three bad answers with attempt_limit=3 abort with exit 1."""
    result = CliRunner().invoke(_int_cli(3), input="a\nb\nc\n")
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.output == (
        "Number: a\nError: 'a' is not a valid integer.\n"
        "Number: b\nError: 'b' is not a valid integer.\n"
        "Number: c\nError: 'c' is not a valid integer.\n"
        "Aborted!\n"
    )
    assert "Aborted!" in result.stderr
    assert "Aborted!" not in result.stdout
    assert "got" not in result.output


def test_no_further_prompt_after_limit_even_with_more_input():
    """Requirements: R1. Extra input after the limit is never read or prompted for."""
    result = CliRunner().invoke(_int_cli(3), input="a\nb\nc\n5\n")
    assert result.exit_code == 1
    assert result.output == (
        "Number: a\nError: 'a' is not a valid integer.\n"
        "Number: b\nError: 'b' is not a valid integer.\n"
        "Number: c\nError: 'c' is not a valid integer.\n"
        "Aborted!\n"
    )
    assert result.output.count("Number:") == 3


def test_limit_one_aborts_after_first_failure():
    """Requirements: R1. attempt_limit=1 aborts on the first bad answer."""
    result = CliRunner().invoke(_int_cli(1), input="a\n5\n")
    assert result.exit_code == 1
    assert result.output == "Number: a\nError: 'a' is not a valid integer.\nAborted!\n"
    assert result.stderr == "Aborted!\n"


def test_valid_answer_on_last_attempt():
    """Requirements: R2. A valid answer on the last allowed attempt is returned."""
    result = CliRunner().invoke(_int_cli(3), input="a\nb\n7\n")
    assert result.exit_code == 0
    assert result.exception is None
    assert result.output == (
        "Number: a\nError: 'a' is not a valid integer.\n"
        "Number: b\nError: 'b' is not a valid integer.\n"
        "Number: 7\ngot 7\n"
    )


def test_valid_answer_first_time_with_limit():
    """Requirements: R2. A valid first answer is returned with no error output."""
    result = CliRunner().invoke(_int_cli(1), input="5\n")
    assert result.exit_code == 0
    assert result.output == "Number: 5\ngot 5\n"


def test_each_prompt_call_has_its_own_limit():
    """Requirements: R2. Separate prompt() calls each allow their own failures."""

    @click.command()
    def cli():
        a = click.prompt("A", type=int, attempt_limit=2)
        b = click.prompt("B", type=int, attempt_limit=2)
        click.echo(f"{a + b}")

    result = CliRunner().invoke(cli, input="x\n1\ny\n2\n")
    assert result.exit_code == 0
    assert result.output == (
        "A: x\nError: 'x' is not a valid integer.\nA: 1\n"
        "B: y\nError: 'y' is not a valid integer.\nB: 2\n3\n"
    )


def test_direct_return_value_within_limit():
    """Requirements: R2. prompt() returns the converted value directly."""
    runner = CliRunner()
    with runner.isolation(input="q\n42\n") as (out, err, _):
        value = click.prompt("Number", type=int, attempt_limit=2)
    assert value == 42
    assert out.getvalue() == (
        b"Number: q\nError: 'q' is not a valid integer.\nNumber: 42\n"
    )


def test_confirmation_mismatches_count():
    """Requirements: R3. Two confirmation mismatches abort with attempt_limit=2."""

    @click.command()
    def cli():
        code = click.prompt("Code", confirmation_prompt=True, attempt_limit=2)
        click.echo(code)

    result = CliRunner().invoke(cli, input="a\nb\nc\nd\n")
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.output == (
        "Code: a\nRepeat for confirmation: b\n"
        "Error: The two entered values do not match.\n"
        "Code: c\nRepeat for confirmation: d\n"
        "Error: The two entered values do not match.\n"
        "Aborted!\n"
    )


def test_confirmation_mismatch_limit_one():
    """Requirements: R3. A single mismatch aborts with attempt_limit=1."""

    @click.command()
    def cli():
        code = click.prompt("Code", confirmation_prompt=True, attempt_limit=1)
        click.echo(code)

    result = CliRunner().invoke(cli, input="a\nb\na\na\n")
    assert result.exit_code == 1
    assert result.output == (
        "Code: a\nRepeat for confirmation: b\n"
        "Error: The two entered values do not match.\n"
        "Aborted!\n"
    )


def test_confirmation_match_within_limit():
    """Requirements: R3. A matching confirmation within the limit succeeds."""

    @click.command()
    def cli():
        code = click.prompt("Code", confirmation_prompt=True, attempt_limit=2)
        click.echo(f"code={code}")

    result = CliRunner().invoke(cli, input="a\nb\nc\nc\n")
    assert result.exit_code == 0
    assert result.output == (
        "Code: a\nRepeat for confirmation: b\n"
        "Error: The two entered values do not match.\n"
        "Code: c\nRepeat for confirmation: c\ncode=c\n"
    )


def test_custom_confirmation_text_mismatch_counts():
    """Requirements: R3. Custom confirmation prompt mismatches also count."""

    @click.command()
    def cli():
        code = click.prompt("Code", confirmation_prompt="Again", attempt_limit=1)
        click.echo(code)

    result = CliRunner().invoke(cli, input="a\nb\n")
    assert result.exit_code == 1
    assert result.output == (
        "Code: a\nAgain: b\nError: The two entered values do not match.\nAborted!\n"
    )


def test_conversion_and_mismatch_share_count():
    """Requirements: R4. A conversion failure then a mismatch exhaust limit 2."""

    @click.command()
    def cli():
        n = click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=2)
        click.echo(n)

    result = CliRunner().invoke(cli, input="x\n1\n2\n")
    assert result.exit_code == 1
    assert result.output == (
        "N: x\nError: 'x' is not a valid integer.\n"
        "N: 1\nRepeat for confirmation: 2\n"
        "Error: The two entered values do not match.\n"
        "Aborted!\n"
    )


def test_mismatch_then_conversion_share_count():
    """Requirements: R4. A mismatch then a conversion failure exhaust limit 2."""

    @click.command()
    def cli():
        n = click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=2)
        click.echo(n)

    result = CliRunner().invoke(cli, input="1\n2\nx\n3\n3\n")
    assert result.exit_code == 1
    assert result.output == (
        "N: 1\nRepeat for confirmation: 2\n"
        "Error: The two entered values do not match.\n"
        "N: x\nError: 'x' is not a valid integer.\n"
        "Aborted!\n"
    )


def test_mixed_failures_then_success_within_limit():
    """Requirements: R4. Mixed failures below the limit still allow success."""

    @click.command()
    def cli():
        n = click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=3)
        click.echo(f"n={n}")

    result = CliRunner().invoke(cli, input="x\n1\n2\n3\n3\n")
    assert result.exit_code == 0
    assert result.output == (
        "N: x\nError: 'x' is not a valid integer.\n"
        "N: 1\nRepeat for confirmation: 2\n"
        "Error: The two entered values do not match.\n"
        "N: 3\nRepeat for confirmation: 3\nn=3\n"
    )


def test_direct_call_raises_abort():
    """Requirements: R5. Outside standalone mode the Abort exception propagates."""
    runner = CliRunner()
    with runner.isolation(input="z\n") as (out, err, mixed):
        with pytest.raises(click.exceptions.Abort) as excinfo:
            click.prompt("Number", type=int, attempt_limit=1)
    exc = excinfo.value
    assert isinstance(exc, click.Abort)
    assert not isinstance(exc, click.BadParameter)
    assert not isinstance(exc, click.UsageError)
    assert not isinstance(exc, ValueError)
    assert out.getvalue() == b"Number: z\nError: 'z' is not a valid integer.\n"
    assert err.getvalue() == b""


def test_non_standalone_main_raises_abort():
    """Requirements: R5. main(standalone_mode=False) lets Abort propagate."""

    @click.command()
    def cli():
        n = click.prompt("Number", type=int, attempt_limit=2)
        click.echo(n)

    runner = CliRunner()
    with runner.isolation(input="a\nb\n") as (out, err, mixed):
        with pytest.raises(click.Abort):
            cli.main([], standalone_mode=False)
    assert out.getvalue() == (
        b"Number: a\nError: 'a' is not a valid integer.\n"
        b"Number: b\nError: 'b' is not a valid integer.\n"
    )
    assert b"Aborted!" not in mixed.getvalue()


def test_direct_call_confirmation_mismatch_raises_abort():
    """Requirements: R5, R3. A confirmation mismatch also raises Abort directly."""
    runner = CliRunner()
    with runner.isolation(input="a\nb\n") as (out, err, mixed):
        with pytest.raises(click.Abort):
            click.prompt("Code", confirmation_prompt=True, attempt_limit=1)
    assert out.getvalue() == (
        b"Code: a\nRepeat for confirmation: b\n"
        b"Error: The two entered values do not match.\n"
    )


@pytest.mark.parametrize("limit", [0, -1, -5])
def test_non_positive_limit_raises_value_error(limit):
    """Requirements: R6. Non-positive limits raise ValueError with exact message."""
    runner = CliRunner()
    with runner.isolation(input="5\n") as (out, err, mixed):
        with pytest.raises(ValueError) as excinfo:
            click.prompt("Number", attempt_limit=limit)
        remaining = sys.stdin.read()
    assert (
        str(excinfo.value)
        == f"attempt_limit must be a positive integer or None, got {limit!r}."
    )
    assert out.getvalue() == b""
    assert err.getvalue() == b""
    assert mixed.getvalue() == b""
    assert remaining == "5\n"


def test_zero_limit_message_exact():
    """Requirements: R6. Exact message for attempt_limit=0 with other params set."""
    runner = CliRunner()
    with runner.isolation(input="1\n1\n") as (out, err, mixed):
        with pytest.raises(ValueError) as excinfo:
            click.prompt(
                "Number",
                type=int,
                confirmation_prompt=True,
                err=True,
                attempt_limit=0,
            )
    assert str(excinfo.value) == (
        "attempt_limit must be a positive integer or None, got 0."
    )
    assert mixed.getvalue() == b""


def test_negative_limit_in_command_is_not_click_error():
    """Requirements: R6. The ValueError is not converted to a click error."""

    @click.command()
    def cli():
        click.prompt("Number", attempt_limit=-1)

    result = CliRunner().invoke(cli, input="x\n")
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == (
        "attempt_limit must be a positive integer or None, got -1."
    )
    assert result.output == ""


def test_empty_answers_not_counted():
    """Requirements: R7. Empty lines re-show the prompt without counting."""
    result = CliRunner().invoke(_int_cli(1), input="\n\n5\n")
    assert result.exit_code == 0
    assert result.output == "Number: \nNumber: \nNumber: 5\ngot 5\n"


def test_empty_answers_interleaved_with_failures():
    """Requirements: R7. Only non-empty failures count toward the limit."""
    result = CliRunner().invoke(_int_cli(2), input="\na\n\nb\n9\n")
    assert result.exit_code == 1
    assert result.output == (
        "Number: \nNumber: a\nError: 'a' is not a valid integer.\n"
        "Number: \nNumber: b\nError: 'b' is not a valid integer.\n"
        "Aborted!\n"
    )


def test_empty_answer_uses_default():
    """Requirements: R7. Empty answer with a valid default returns the default."""
    runner = CliRunner()
    with runner.isolation(input="\n") as (out, err, mixed):
        value = click.prompt("Number", default=4, type=int, attempt_limit=1)
    assert value == 4
    assert out.getvalue() == b"Number [4]: \n"


def test_invalid_default_counts_as_failure():
    """Requirements: R7. A default that fails conversion counts as an attempt."""

    @click.command()
    def cli():
        n = click.prompt("Number", default="abc", type=int, attempt_limit=1)
        click.echo(f"got {n}")

    result = CliRunner().invoke(cli, input="\n7\n")
    assert result.exit_code == 1
    assert result.output == (
        "Number [abc]: \nError: 'abc' is not a valid integer.\nAborted!\n"
    )


def test_invalid_default_then_valid_answer():
    """Requirements: R7. Invalid default counts once, later valid answer works."""

    @click.command()
    def cli():
        n = click.prompt("Number", default="abc", type=int, attempt_limit=2)
        click.echo(f"got {n}")

    result = CliRunner().invoke(cli, input="\n7\n")
    assert result.exit_code == 0
    assert result.output == (
        "Number [abc]: \nError: 'abc' is not a valid integer.\nNumber [abc]: 7\n"
        "got 7\n"
    )


def test_empty_confirmation_not_counted():
    """Requirements: R7. An empty confirmation answer re-asks without counting."""
    runner = CliRunner()
    with runner.isolation(input="a\n\na\n") as (out, err, mixed):
        value = click.prompt("Code", confirmation_prompt=True, attempt_limit=1)
    assert value == "a"
    assert out.getvalue() == (
        b"Code: a\nRepeat for confirmation: \nRepeat for confirmation: a\n"
    )


def test_none_limit_unlimited_retries():
    """Requirements: R8. attempt_limit=None retries without limit like today."""
    runner = CliRunner()

    @click.command()
    def explicit():
        n = click.prompt("Number", type=int, attempt_limit=None)
        click.echo(f"got {n}")

    @click.command()
    def omitted():
        n = click.prompt("Number", type=int)
        click.echo(f"got {n}")

    data = "a\nb\nc\nd\n5\n"
    r1 = runner.invoke(explicit, input=data)
    r2 = runner.invoke(omitted, input=data)
    expected = (
        "Number: a\nError: 'a' is not a valid integer.\n"
        "Number: b\nError: 'b' is not a valid integer.\n"
        "Number: c\nError: 'c' is not a valid integer.\n"
        "Number: d\nError: 'd' is not a valid integer.\n"
        "Number: 5\ngot 5\n"
    )
    assert r1.exit_code == 0
    assert r1.output == expected
    assert r2.exit_code == 0
    assert r2.output == expected


def test_none_limit_eof_aborts_as_before():
    """Requirements: R8. EOF with attempt_limit=None aborts like the default."""
    runner = CliRunner()

    @click.command()
    def explicit():
        click.echo(click.prompt("Number", type=int, attempt_limit=None))

    @click.command()
    def omitted():
        click.echo(click.prompt("Number", type=int))

    r1 = runner.invoke(explicit, input="a\n")
    r2 = runner.invoke(omitted, input="a\n")
    assert r1.exit_code == 1
    assert r1.exit_code == r2.exit_code
    assert r1.output == r2.output
    assert r1.stderr == r2.stderr
    assert "Aborted!" in r1.output


def test_eof_before_limit_aborts_immediately():
    """Requirements: R8, R1. EOF before the limit raises Abort as today."""
    runner = CliRunner()

    @click.command()
    def limited():
        click.echo(click.prompt("Number", type=int, attempt_limit=10))

    @click.command()
    def unlimited():
        click.echo(click.prompt("Number", type=int))

    r1 = runner.invoke(limited, input="a\nb\n")
    r2 = runner.invoke(unlimited, input="a\nb\n")
    assert r1.exit_code == 1
    assert r1.output == r2.output
    assert r1.stderr == r2.stderr
    assert r1.output.count("Error:") == 2

    with runner.isolation(input="a\n"):
        with pytest.raises(click.Abort):
            click.prompt("Number", type=int, attempt_limit=5)


def test_keyboard_interrupt_aborts_with_limit():
    """Requirements: R8. Ctrl+C during a limited prompt still raises Abort."""

    def interrupt(prompt):
        raise KeyboardInterrupt()

    runner = CliRunner()
    with runner.isolation() as (out, err, mixed):
        # The isolation context restores the original prompt function on exit.
        click.termui.visible_prompt_func = interrupt
        with pytest.raises(click.Abort):
            click.prompt("Number", type=int, attempt_limit=3)
    assert b"Error" not in mixed.getvalue()


def test_signature_parameter_added_last():
    """Requirements: R8. attempt_limit is the last parameter, default None."""
    params = list(inspect.signature(click.prompt).parameters.values())
    names = [p.name for p in params]
    assert names == [
        "text",
        "default",
        "hide_input",
        "confirmation_prompt",
        "type",
        "value_proc",
        "prompt_suffix",
        "show_default",
        "err",
        "show_choices",
        "attempt_limit",
    ]
    assert params[-1].default is None


def test_hidden_input_masked_on_last_error():
    """Requirements: R1, R7. hide_input masks the last error and then aborts."""

    @click.command()
    def cli():
        n = click.prompt("Pin", type=int, hide_input=True, attempt_limit=1)
        click.echo(n)

    result = CliRunner().invoke(cli, input="secret\n")
    assert result.exit_code == 1
    assert result.output == "Pin: \nError: '***' is not a valid integer.\nAborted!\n"
    assert "secret" not in result.output


def test_err_true_writes_to_stderr():
    """Requirements: R1. With err=True prompts, errors and Aborted! go to stderr."""

    @click.command()
    def cli():
        n = click.prompt("Number", type=int, err=True, attempt_limit=1)
        click.echo(n)

    result = CliRunner().invoke(cli, input="a\n")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == ("Number: a\nError: 'a' is not a valid integer.\nAborted!\n")


def test_value_proc_usage_error_counts():
    """Requirements: R1, R5. value_proc raising BadParameter counts as a failure."""

    def proc(value):
        if value != "ok":
            raise click.BadParameter(f"bad {value}")
        return value

    runner = CliRunner()
    with runner.isolation(input="x\ny\nok\n") as (out, err, mixed):
        with pytest.raises(click.Abort):
            click.prompt("V", value_proc=proc, attempt_limit=2)
    assert out.getvalue() == b"V: x\nError: bad x\nV: y\nError: bad y\n"

    with runner.isolation(input="x\nok\n") as (out, err, mixed):
        assert click.prompt("V", value_proc=proc, attempt_limit=2) == "ok"


def test_value_proc_other_exception_propagates():
    """Requirements: R5. Non-UsageError exceptions from value_proc propagate."""

    def proc(value):
        raise KeyError(value)

    runner = CliRunner()
    with runner.isolation(input="x\ny\n"):
        with pytest.raises(KeyError):
            click.prompt("V", value_proc=proc, attempt_limit=1)


def test_option_prompt_unchanged_alongside_limited_prompt():
    """Requirements: R8. Option prompts keep retrying; only prompt() is limited."""
    runner = CliRunner()

    @click.command()
    @click.option("--count", prompt=True, type=int)
    def only_option(count):
        click.echo(f"count={count}")

    @click.command()
    @click.option("--count", prompt=True, type=int)
    def with_prompt(count):
        click.echo(f"count={count}")
        click.prompt("Number", type=int, attempt_limit=1)

    base = runner.invoke(only_option, input="x\ny\n3\n")
    assert base.exit_code == 0
    assert base.output.count("Error:") == 2
    result = runner.invoke(with_prompt, input="x\ny\n3\na\n")
    assert result.exit_code == 1
    assert result.output == (
        base.output + "Number: a\nError: 'a' is not a valid integer.\nAborted!\n"
    )
