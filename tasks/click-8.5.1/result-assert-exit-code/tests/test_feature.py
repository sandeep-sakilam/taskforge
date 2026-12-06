import sys

import pytest

import click
from click.testing import CliRunner
from click.testing import Result


def _ok_cli():
    @click.command()
    def cli():
        click.echo("hi")

    return cli


def _exit_cli(code, text=None):
    @click.command()
    @click.pass_context
    def cli(ctx):
        if text is not None:
            click.echo(text)
        ctx.exit(code)

    return cli


def _value_error_cli():
    @click.command()
    def cli():
        click.echo("partial")
        raise ValueError("bad")

    return cli


def test_success_returns_self_default():
    """Requirements: R1. No argument passes for exit code 0 and returns the same Result."""
    r = CliRunner().invoke(_ok_cli())
    assert r.assert_exit_code() is r
    assert r.output == "hi\n"
    assert r.exit_code == 0


def test_success_returns_self_positional_and_keyword():
    """Requirements: R1. Positional 0 and keyword expected=0 both return self."""
    r = CliRunner().invoke(_ok_cli())
    assert r.assert_exit_code(0) is r
    assert r.assert_exit_code(expected=0) is r


def test_chaining_from_invoke():
    """Requirements: R1. The call chains directly after invoke."""
    result = CliRunner().invoke(_ok_cli()).assert_exit_code()
    assert isinstance(result, Result)
    assert result.output == "hi\n"


def test_mismatch_message_exact():
    """Requirements: R2. A mismatch raises AssertionError with the exact message."""
    r = CliRunner().invoke(_exit_cli(3, "hello"))
    assert r.exit_code == 3
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(0)
    assert str(excinfo.value) == "Expected exit code 0, got 3.\nOutput:\nhello\n"
    assert excinfo.value.__cause__ is None


def test_matching_nonzero_code_returns_self():
    """Requirements: R2. A matching non-zero expected code returns self."""
    r = CliRunner().invoke(_exit_cli(3, "hello"))
    assert r.assert_exit_code(3) is r
    assert r.assert_exit_code(expected=3) is r


def test_mismatch_message_uses_expected_value():
    """Requirements: R2. The expected value given is shown in the message."""
    r = CliRunner().invoke(_exit_cli(3, "hello"))
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(expected=4)
    assert str(excinfo.value) == "Expected exit code 4, got 3.\nOutput:\nhello\n"


def test_mismatch_default_expected_is_zero():
    """Requirements: R2, R7. Omitting expected behaves exactly like expected=0."""
    r = CliRunner().invoke(_exit_cli(3, "hello"))
    with pytest.raises(AssertionError) as e1:
        r.assert_exit_code()
    with pytest.raises(AssertionError) as e2:
        r.assert_exit_code(0)
    assert str(e1.value) == str(e2.value)
    assert str(e1.value) == "Expected exit code 0, got 3.\nOutput:\nhello\n"


def test_output_mixes_stdout_and_stderr():
    """Requirements: R3. The message includes mixed stdout and stderr in order."""

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo("out")
        click.echo("err", err=True)
        ctx.exit(1)

    r = CliRunner().invoke(cli)
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code()
    assert str(excinfo.value) == "Expected exit code 0, got 1.\nOutput:\nout\nerr\n"
    assert excinfo.value.__cause__ is None


def test_output_order_stderr_first():
    """Requirements: R3. Interleaved order of stderr and stdout is preserved."""

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.echo("e1", err=True)
        click.echo("o1")
        click.echo("e2", err=True)
        ctx.exit(4)

    r = CliRunner().invoke(cli)
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(0)
    assert str(excinfo.value) == (
        "Expected exit code 0, got 4.\nOutput:\ne1\no1\ne2\n"
    )
    assert str(excinfo.value).endswith(r.output)


def test_output_inserted_verbatim_with_ansi():
    """Requirements: R3. ANSI codes in the output are not stripped."""

    @click.command()
    @click.pass_context
    def cli(ctx):
        click.secho("red", fg="red")
        ctx.exit(2)

    r = CliRunner().invoke(cli, color=True)
    assert "\x1b[" in r.output
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code()
    assert str(excinfo.value) == "Expected exit code 0, got 2.\nOutput:\n" + r.output


def test_exception_chained_as_cause():
    """Requirements: R4. A swallowed non-SystemExit exception becomes __cause__."""
    r = CliRunner().invoke(_value_error_cli())
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(0)
    err = excinfo.value
    assert str(err) == "Expected exit code 0, got 1.\nOutput:\npartial\n"
    assert err.__cause__ is r.exception
    assert isinstance(err.__cause__, ValueError)
    assert str(err.__cause__) == "bad"


def test_exception_chained_default_argument():
    """Requirements: R4. Chaining also happens with the default expected value."""
    r = CliRunner().invoke(_value_error_cli())
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code()
    assert excinfo.value.__cause__ is r.exception
    assert repr(excinfo.value.__cause__) == "ValueError('bad')"


def test_custom_exception_chained():
    """Requirements: R4. Any non-SystemExit exception type is chained."""

    class MyError(RuntimeError):
        pass

    @click.command()
    def cli():
        raise MyError("oops")

    r = CliRunner().invoke(cli)
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(0)
    assert str(excinfo.value) == "Expected exit code 0, got 1.\nOutput:\n"
    assert excinfo.value.__cause__ is r.exception
    assert isinstance(excinfo.value.__cause__, MyError)


def test_click_exception_no_cause():
    """Requirements: R5. A ClickException exits via SystemExit, so no cause."""

    @click.command()
    def cli():
        raise click.ClickException("boom")

    r = CliRunner().invoke(cli)
    assert r.exit_code == 1
    assert isinstance(r.exception, SystemExit)
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(0)
    assert str(excinfo.value) == "Expected exit code 0, got 1.\nOutput:\nError: boom\n"
    assert excinfo.value.__cause__ is None


def test_success_with_wrong_expected_no_cause():
    """Requirements: R5. A successful run with a non-matching expected has no cause."""
    r = CliRunner().invoke(_ok_cli())
    assert r.exception is None
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(5)
    assert str(excinfo.value) == "Expected exit code 5, got 0.\nOutput:\nhi\n"
    assert excinfo.value.__cause__ is None


def test_sys_exit_string_no_cause():
    """Requirements: R5. sys.exit with a string gives exit code 1 and no cause."""

    @click.command()
    def cli():
        sys.exit("fatal")

    r = CliRunner().invoke(cli)
    assert r.exit_code == 1
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code()
    assert str(excinfo.value) == "Expected exit code 0, got 1.\nOutput:\nfatal\n"
    assert excinfo.value.__cause__ is None


def test_ctx_exit_no_cause():
    """Requirements: R5. ctx.exit with non-zero code records SystemExit; no cause."""
    r = CliRunner().invoke(_exit_cli(7, "x"))
    assert isinstance(r.exception, SystemExit)
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(0)
    assert excinfo.value.__cause__ is None


def test_exception_with_matching_code_passes():
    """Requirements: R6. A recorded exception does not fail when exit code matches."""
    r = CliRunner().invoke(_value_error_cli())
    assert isinstance(r.exception, ValueError)
    assert r.assert_exit_code(1) is r
    assert r.assert_exit_code(expected=1) is r


def test_manual_result_exception_with_zero_code_passes():
    """Requirements: R6. Only exit_code decides, even for a hand-made Result."""
    runner = CliRunner()
    exc = RuntimeError("ignored")
    r = Result(
        runner=runner,
        stdout_bytes=b"",
        stderr_bytes=b"",
        output_bytes=b"",
        return_value=None,
        exit_code=0,
        exception=exc,
    )
    assert r.assert_exit_code() is r
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(2)
    assert str(excinfo.value) == "Expected exit code 2, got 0.\nOutput:\n"
    assert excinfo.value.__cause__ is exc


def test_click_exception_matching_code_passes():
    """Requirements: R6. A ClickException run passes with expected=1."""

    @click.command()
    def cli():
        raise click.ClickException("boom")

    r = CliRunner().invoke(cli)
    assert r.assert_exit_code(1) is r


def test_empty_output_message():
    """Requirements: R7. With no output the message ends with the Output line."""
    r = CliRunner().invoke(_exit_cli(2))
    assert r.output == ""
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code()
    assert str(excinfo.value) == "Expected exit code 0, got 2.\nOutput:\n"


def test_empty_output_message_explicit_expected():
    """Requirements: R7. Empty output with an explicit expected value."""
    r = CliRunner().invoke(_exit_cli(2))
    with pytest.raises(AssertionError) as excinfo:
        r.assert_exit_code(9)
    assert str(excinfo.value) == "Expected exit code 9, got 2.\nOutput:\n"
    assert excinfo.value.__cause__ is None


def test_result_unchanged_after_calls():
    """Requirements: R1, R4, R6. The method does not modify the Result."""
    r = CliRunner().invoke(_value_error_cli())
    before = (
        r.exit_code,
        r.output,
        r.stdout,
        r.stderr,
        r.exception,
        r.exc_info,
        r.return_value,
        r.stdout_bytes,
        r.stderr_bytes,
        r.output_bytes,
        r.runner,
    )
    with pytest.raises(AssertionError):
        r.assert_exit_code()
    assert r.assert_exit_code(1) is r
    after = (
        r.exit_code,
        r.output,
        r.stdout,
        r.stderr,
        r.exception,
        r.exc_info,
        r.return_value,
        r.stdout_bytes,
        r.stderr_bytes,
        r.output_bytes,
        r.runner,
    )
    assert before == after
    assert before[4] is after[4]
