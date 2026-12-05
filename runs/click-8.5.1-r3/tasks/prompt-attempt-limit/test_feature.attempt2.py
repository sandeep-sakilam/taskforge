import sys

import pytest

import click
from click.testing import CliRunner

INT_ERR = "Error: {!r} is not a valid integer.\n"
MISMATCH = "Error: The two entered values do not match.\n"


def _number_cli(**kwargs):
    @click.command()
    def cli():
        n = click.prompt("Number", type=int, **kwargs)
        click.echo(f"got {n}")

    return cli


def test_three_failures_abort_standalone():
    """Requirements: R1. Three invalid answers with attempt_limit=3 abort."""
    result = CliRunner().invoke(_number_cli(attempt_limit=3), input="a\nb\nc\n")
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.output == (
        "Number: a\n"
        "Error: 'a' is not a valid integer.\n"
        "Number: b\n"
        "Error: 'b' is not a valid integer.\n"
        "Number: c\n"
        "Error: 'c' is not a valid integer.\n"
        "Aborted!\n"
    )
    assert "Aborted!" in result.stderr
    assert "Aborted!" not in result.stdout
    assert "got" not in result.output


def test_abort_with_more_input_available_no_extra_prompt():
    """Requirements: R1. Extra input lines are not read after the last failure."""
    result = CliRunner().invoke(
        _number_cli(attempt_limit=3), input="a\nb\nc\n5\n6\n"
    )
    assert result.exit_code == 1
    assert result.output.count("Number:") == 3
    assert result.output.endswith("Error: 'c' is not a valid integer.\nAborted!\n")
    assert "got" not in result.output


def test_limit_one_aborts_after_first_failure():
    """Requirements: R1, R5. attempt_limit=1 aborts after the first bad answer."""
    result = CliRunner().invoke(_number_cli(attempt_limit=1), input="x\n4\n")
    assert result.exit_code == 1
    assert result.output == "Number: x\n" + INT_ERR.format("x") + "Aborted!\n"


def test_valid_on_last_attempt():
    """Requirements: R2. A valid answer on the last allowed attempt succeeds."""
    result = CliRunner().invoke(_number_cli(attempt_limit=3), input="a\nb\n7\n")
    assert result.exit_code == 0
    assert result.exception is None
    assert result.output == (
        "Number: a\n"
        "Error: 'a' is not a valid integer.\n"
        "Number: b\n"
        "Error: 'b' is not a valid integer.\n"
        "Number: 7\n"
        "got 7\n"
    )


def test_valid_first_answer_returned():
    """Requirements: R2. A valid first answer is returned converted."""
    runner = CliRunner()
    with runner.isolation(input="42\n"):
        value = click.prompt("Number", type=int, attempt_limit=1)
    assert value == 42
    assert isinstance(value, int)


def test_valid_within_large_limit():
    """Requirements: R2. Failures below the limit then success returns value."""
    result = CliRunner().invoke(_number_cli(attempt_limit=5), input="a\nb\n9\n")
    assert result.exit_code == 0
    assert result.output.endswith("Number: 9\ngot 9\n")
    assert result.output.count("is not a valid integer") == 2


def test_confirmation_mismatches_count():
    """Requirements: R3. Two confirmation mismatches with attempt_limit=2 abort."""

    @click.command()
    def cli():
        code = click.prompt("Code", confirmation_prompt=True, attempt_limit=2)
        click.echo(code)

    result = CliRunner().invoke(cli, input="a\nb\nc\nd\n")
    assert result.exit_code == 1
    assert result.output == (
        "Code: a\n"
        "Repeat for confirmation: b\n"
        "Error: The two entered values do not match.\n"
        "Code: c\n"
        "Repeat for confirmation: d\n"
        "Error: The two entered values do not match.\n"
        "Aborted!\n"
    )


def test_confirmation_match_on_last_attempt():
    """Requirements: R3, R2. A matching confirmation on the last attempt succeeds."""

    @click.command()
    def cli():
        code = click.prompt("Code", confirmation_prompt=True, attempt_limit=2)
        click.echo(f"code={code}")

    result = CliRunner().invoke(cli, input="a\nb\nc\nc\n")
    assert result.exit_code == 0
    assert result.output == (
        "Code: a\n"
        "Repeat for confirmation: b\n"
        "Error: The two entered values do not match.\n"
        "Code: c\n"
        "Repeat for confirmation: c\n"
        "code=c\n"
    )


def test_confirmation_mismatch_limit_one():
    """Requirements: R3. With attempt_limit=1 the first mismatch aborts."""
    runner = CliRunner()
    with runner.isolation(input="a\nb\na\na\n") as (out, err, _):
        with pytest.raises(click.Abort):
            click.prompt("Code", confirmation_prompt=True, attempt_limit=1)
        sys.stdout.flush()
        assert out.getvalue().decode() == (
            "Code: a\nRepeat for confirmation: b\n" + MISMATCH
        )


def test_conversion_and_mismatch_share_count():
    """Requirements: R4. Conversion failure and mismatch add up to one count."""

    @click.command()
    def cli():
        n = click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=2)
        click.echo(n)

    result = CliRunner().invoke(cli, input="x\n1\n2\n")
    assert result.exit_code == 1
    assert result.output == (
        "N: x\n"
        "Error: 'x' is not a valid integer.\n"
        "N: 1\n"
        "Repeat for confirmation: 2\n"
        "Error: The two entered values do not match.\n"
        "Aborted!\n"
    )


def test_mismatch_then_conversion_share_count():
    """Requirements: R4. Mismatch followed by conversion failure also aborts."""

    @click.command()
    def cli():
        n = click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=2)
        click.echo(n)

    result = CliRunner().invoke(cli, input="1\n2\ny\n3\n3\n")
    assert result.exit_code == 1
    assert result.output == (
        "N: 1\n"
        "Repeat for confirmation: 2\n"
        "Error: The two entered values do not match.\n"
        "N: y\n"
        "Error: 'y' is not a valid integer.\n"
        "Aborted!\n"
    )


def test_shared_count_success_on_last_attempt():
    """Requirements: R4, R2. One of each failure kind then success with limit 3."""

    @click.command()
    def cli():
        n = click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=3)
        click.echo(f"n={n}")

    result = CliRunner().invoke(cli, input="x\n1\n2\n5\n5\n")
    assert result.exit_code == 0
    assert result.output.endswith("N: 5\nRepeat for confirmation: 5\nn=5\n")


def test_direct_call_raises_abort():
    """Requirements: R5. Outside standalone mode click.Abort is raised."""
    runner = CliRunner()
    with runner.isolation(input="z\n") as (out, err, _):
        with pytest.raises(click.exceptions.Abort) as exc_info:
            click.prompt("Number", type=int, attempt_limit=1)
        sys.stdout.flush()
        assert out.getvalue().decode() == (
            "Number: z\nError: 'z' is not a valid integer.\n"
        )
    exc = exc_info.value
    assert isinstance(exc, click.Abort)
    assert not isinstance(exc, click.BadParameter)
    assert not isinstance(exc, click.UsageError)
    assert not isinstance(exc, ValueError)


def test_non_standalone_invoke_raises_abort():
    """Requirements: R5. invoke with standalone_mode=False surfaces Abort."""
    result = CliRunner().invoke(
        _number_cli(attempt_limit=2), input="a\nb\n", standalone_mode=False
    )
    assert isinstance(result.exception, click.Abort)
    assert not isinstance(result.exception, click.UsageError)
    assert "Aborted!" not in result.output
    assert result.output == (
        "Number: a\n"
        "Error: 'a' is not a valid integer.\n"
        "Number: b\n"
        "Error: 'b' is not a valid integer.\n"
    )


@pytest.mark.parametrize("limit", [0, -1, -5])
def test_non_positive_limit_value_error(limit):
    """Requirements: R6. Non-positive limits raise ValueError with exact message."""
    runner = CliRunner()
    with runner.isolation(input="hello\n") as (out, err, _):
        with pytest.raises(ValueError) as exc_info:
            click.prompt("Number", attempt_limit=limit)
        sys.stdout.flush()
        sys.stderr.flush()
        assert out.getvalue() == b""
        assert err.getvalue() == b""
        # Nothing was read: the first line is still available.
        assert click.prompt("Next") == "hello"
    assert str(exc_info.value) == (
        f"attempt_limit must be a positive integer or None, got {limit!r}."
    )


def test_zero_limit_message_exact():
    """Requirements: R6. Exact message for attempt_limit=0 and -1."""
    with pytest.raises(ValueError) as exc_info:
        click.prompt("Number", attempt_limit=0)
    assert str(exc_info.value) == (
        "attempt_limit must be a positive integer or None, got 0."
    )
    with pytest.raises(ValueError) as exc_info:
        click.prompt("Number", attempt_limit=-1)
    assert str(exc_info.value) == (
        "attempt_limit must be a positive integer or None, got -1."
    )


def test_non_positive_limit_in_command_before_prompt():
    """Requirements: R6. ValueError raised before any prompt in a command."""

    @click.command()
    def cli():
        click.prompt(
            "Number", type=int, confirmation_prompt=True, default=3, attempt_limit=0
        )

    result = CliRunner().invoke(cli, input="1\n1\n")
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == (
        "attempt_limit must be a positive integer or None, got 0."
    )
    assert result.output == ""


def test_empty_answers_not_counted():
    """Requirements: R7. Empty lines without default re-show prompt silently."""
    runner = CliRunner()
    with runner.isolation(input="\n\n5\n") as (out, err, _):
        value = click.prompt("Number", type=int, attempt_limit=1)
        sys.stdout.flush()
        assert out.getvalue().decode() == "Number: \nNumber: \nNumber: 5\n"
    assert value == 5


def test_empty_answers_not_counted_then_failure_aborts():
    """Requirements: R7. Empty lines don't count; the first real failure does."""
    result = CliRunner().invoke(_number_cli(attempt_limit=1), input="\n\nq\n5\n")
    assert result.exit_code == 1
    assert result.output == (
        "Number: \nNumber: \nNumber: q\n" + INT_ERR.format("q") + "Aborted!\n"
    )


def test_empty_with_valid_default_returns_default():
    """Requirements: R7. Empty answer with a valid default returns it converted."""
    runner = CliRunner()
    with runner.isolation(input="\n"):
        value = click.prompt("Number", type=int, default="4", attempt_limit=1)
    assert value == 4


def test_empty_with_invalid_default_counts():
    """Requirements: R7. A default failing conversion counts as a failed attempt."""

    @click.command()
    def cli():
        n = click.prompt("Number", type=int, default="x", attempt_limit=1)
        click.echo(f"got {n}")

    result = CliRunner().invoke(cli, input="\n5\n")
    assert result.exit_code == 1
    assert result.output == (
        "Number [x]: \n" + INT_ERR.format("x") + "Aborted!\n"
    )


def test_invalid_default_and_bad_input_share_count():
    """Requirements: R7, R4. Invalid default plus bad input reach limit 2."""

    @click.command()
    def cli():
        n = click.prompt("Number", type=int, default="x", attempt_limit=2)
        click.echo(f"got {n}")

    result = CliRunner().invoke(cli, input="\nq\n5\n")
    assert result.exit_code == 1
    assert result.output == (
        "Number [x]: \n"
        + INT_ERR.format("x")
        + "Number [x]: q\n"
        + INT_ERR.format("q")
        + "Aborted!\n"
    )


def test_empty_confirmation_not_counted():
    """Requirements: R7, R3. Empty confirmation answer re-shows the confirmation."""
    runner = CliRunner()
    with runner.isolation(input="a\n\nb\n") as (out, err, _):
        with pytest.raises(click.Abort):
            click.prompt("Code", confirmation_prompt=True, attempt_limit=1)
        sys.stdout.flush()
        assert out.getvalue().decode() == (
            "Code: a\n"
            "Repeat for confirmation: \n"
            "Repeat for confirmation: b\n" + MISMATCH
        )


def test_none_limit_unlimited_retries():
    """Requirements: R8. attempt_limit=None keeps unlimited retries."""
    result = CliRunner().invoke(
        _number_cli(attempt_limit=None), input="a\nb\nc\nd\n5\n"
    )
    assert result.exit_code == 0
    assert result.output == (
        "Number: a\n"
        + INT_ERR.format("a")
        + "Number: b\n"
        + INT_ERR.format("b")
        + "Number: c\n"
        + INT_ERR.format("c")
        + "Number: d\n"
        + INT_ERR.format("d")
        + "Number: 5\ngot 5\n"
    )


def test_omitted_limit_unchanged_alongside_limited_prompt():
    """Requirements: R8. Omitted limit retries forever; a limited prompt after aborts."""

    @click.command()
    def cli():
        n = click.prompt("Number", type=int)
        click.echo(f"got {n}")
        m = click.prompt("Other", type=int, attempt_limit=1)
        click.echo(f"got {m}")

    result = CliRunner().invoke(cli, input="a\nb\nc\nd\n5\nz\n")
    assert result.exit_code == 1
    assert result.output.count("Error:") == 5
    assert "got 5\n" in result.output
    assert result.output.endswith(
        "Other: z\n" + INT_ERR.format("z") + "Aborted!\n"
    )


def test_none_limit_eof_still_aborts():
    """Requirements: R8. EOF with attempt_limit=None still raises Abort."""
    runner = CliRunner()
    with runner.isolation(input="a\n"):
        with pytest.raises(click.Abort):
            click.prompt("Number", type=int, attempt_limit=None)


def test_eof_before_limit_aborts_immediately():
    """Requirements: R8, R1. EOF before reaching the limit aborts as today."""
    runner = CliRunner()
    with runner.isolation(input="a\n") as (out, err, _):
        with pytest.raises(click.Abort):
            click.prompt("Number", type=int, attempt_limit=5)
        sys.stdout.flush()
        assert out.getvalue().decode() == (
            "Number: a\n" + INT_ERR.format("a") + "Number: "
        )

    result = CliRunner().invoke(_number_cli(attempt_limit=5), input="a\n")
    assert result.exit_code == 1
    assert "got" not in result.output


def test_hidden_input_masks_last_error():
    """Requirements: R1, R5. hide_input masks the final error then aborts."""
    runner = CliRunner()
    with runner.isolation(input="secretval\n") as (out, err, _):
        with pytest.raises(click.Abort):
            click.prompt("Password", type=int, hide_input=True, attempt_limit=1)
        sys.stdout.flush()
        text = out.getvalue().decode()
    assert "secretval" not in text
    assert text == "Password: \nError: '***' is not a valid integer.\n"


def test_err_true_goes_to_stderr():
    """Requirements: R1. With err=True prompts, errors and Aborted! go to stderr."""

    @click.command()
    def cli():
        n = click.prompt("Number", type=int, err=True, attempt_limit=1)
        click.echo(f"got {n}")

    result = CliRunner().invoke(cli, input="a\n")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Number: a\n" + INT_ERR.format("a") + "Aborted!\n"


def test_value_proc_usage_error_counts():
    """Requirements: R1, R2. value_proc raising BadParameter counts as a failure."""

    def proc(value):
        if value.startswith("bad"):
            raise click.BadParameter(f"nope {value}")
        return value.upper()

    runner = CliRunner()
    with runner.isolation(input="bad1\nok\n"):
        assert click.prompt("V", value_proc=proc, attempt_limit=2) == "OK"

    with runner.isolation(input="bad1\nbad2\nok\n") as (out, err, _):
        with pytest.raises(click.Abort):
            click.prompt("V", value_proc=proc, attempt_limit=2)
        sys.stdout.flush()
        assert out.getvalue().decode() == (
            "V: bad1\nError: nope bad1\nV: bad2\nError: nope bad2\n"
        )


def test_value_proc_other_exception_propagates():
    """Requirements: R5. Non-UsageError exceptions from value_proc propagate."""

    class Boom(Exception):
        pass

    def proc(value):
        raise Boom(value)

    runner = CliRunner()
    with runner.isolation(input="v\n"):
        with pytest.raises(Boom):
            click.prompt("V", value_proc=proc, attempt_limit=1)
