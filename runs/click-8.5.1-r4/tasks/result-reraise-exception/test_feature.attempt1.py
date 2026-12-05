import sys
import traceback

import pytest

import click
from click.testing import CliRunner
from click.testing import Result


def _inner_raiser():
    raise ValueError("deep")


def _make_boom():
    @click.command()
    def cli():
        raise ValueError("boom")

    return cli


def _snapshot(result):
    return (
        result.exception,
        result.exc_info,
        result.exit_code,
        result.return_value,
        result.output,
        result.stdout,
        result.stderr,
    )


def test_reraise_value_error_identity():
    """Requirements: R1. A caught crash is re-raised as the same object."""
    result = CliRunner().invoke(_make_boom())
    assert result.exit_code == 1
    with pytest.raises(ValueError) as excinfo:
        result.reraise_exception()
    assert str(excinfo.value) == "boom"
    assert excinfo.value is result.exception


def test_reraise_custom_exception_type():
    """Requirements: R1. Custom exception types are re-raised unchanged."""

    class MyError(Exception):
        pass

    @click.command()
    def cli():
        raise MyError("custom")

    result = CliRunner().invoke(cli)
    assert result.exit_code == 1
    assert repr(result) == f"<Result {result.exception!r}>"
    try:
        result.reraise_exception()
    except MyError as e:
        raised = e
    else:
        pytest.fail("reraise_exception did not raise")
    assert type(raised) is MyError
    assert raised is result.exception
    assert str(raised) == "custom"


def test_reraise_is_not_chained_or_wrapped():
    """Requirements: R1. The original exception is raised, not a wrapper."""
    result = CliRunner().invoke(_make_boom())
    with pytest.raises(BaseException) as excinfo:
        result.reraise_exception()
    assert type(excinfo.value) is ValueError
    assert excinfo.value is result.exception


def test_reraise_traceback_contains_callback_frame():
    """Requirements: R2. The traceback includes the command callback frame."""
    result = CliRunner().invoke(_make_boom())
    try:
        result.reraise_exception()
    except ValueError as e:
        frames = traceback.extract_tb(e.__traceback__)
    else:
        pytest.fail("reraise_exception did not raise")
    names = [f.name for f in frames]
    assert "cli" in names
    assert frames[-1].name == "cli"
    assert frames[-1].line == 'raise ValueError("boom")'


def test_reraise_traceback_last_frame_is_origin():
    """Requirements: R2. The last frame is where the exception was raised."""

    @click.command()
    def mycmd():
        _inner_raiser()

    result = CliRunner().invoke(mycmd)
    try:
        result.reraise_exception()
    except ValueError as e:
        frames = traceback.extract_tb(e.__traceback__)
    else:
        pytest.fail("reraise_exception did not raise")
    names = [f.name for f in frames]
    assert "mycmd" in names
    assert frames[-1].name == "_inner_raiser"
    assert frames[-1].line == 'raise ValueError("deep")'
    assert names.index("mycmd") < len(names) - 1


def test_reraise_attaches_exc_info_traceback():
    """Requirements: R2, R7. The traceback stored in exc_info is attached."""
    try:
        _inner_raiser()
    except ValueError:
        exc_info = sys.exc_info()
    exc = exc_info[1]
    exc.__traceback__ = None
    result = Result(CliRunner(), b"", b"", b"", None, 1, exc, exc_info)
    try:
        result.reraise_exception()
    except ValueError as e:
        assert e is exc
        frames = traceback.extract_tb(e.__traceback__)
    else:
        pytest.fail("reraise_exception did not raise")
    assert frames[-1].name == "_inner_raiser"
    assert result.exc_info is exc_info


def test_noop_on_success():
    """Requirements: R3. A successful run makes the call a no-op."""

    @click.command()
    def cli():
        click.echo("hi")

    result = CliRunner().invoke(cli)
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "hi\n"
    assert result.reraise_exception() is None
    assert repr(result) == "<Result okay>"


def test_noop_on_exit_zero_with_exc_info():
    """Requirements: R3. exc_info set but exception None returns None."""

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.exit(0)

    result = CliRunner().invoke(cli)
    assert result.exception is None
    assert result.exc_info is not None
    assert result.exit_code == 0
    assert result.reraise_exception() is None


def test_noop_on_sys_exit_none():
    """Requirements: R3. sys.exit() with no code returns None."""

    @click.command()
    def cli():
        sys.exit()

    result = CliRunner().invoke(cli)
    assert result.exception is None
    assert result.exit_code == 0
    assert result.reraise_exception() is None


def test_noop_on_ctx_exit_nonzero():
    """Requirements: R4. A SystemExit with a non-zero code is not re-raised."""

    @click.command()
    @click.pass_context
    def quits(ctx):
        ctx.exit(3)

    result = CliRunner().invoke(quits)
    assert result.exit_code == 3
    assert isinstance(result.exception, SystemExit)
    assert result.reraise_exception() is None


def test_noop_on_click_exception_standalone():
    """Requirements: R4. ClickException in standalone mode is a no-op."""

    @click.command()
    def fails():
        raise click.ClickException("bad")

    result = CliRunner().invoke(fails)
    assert result.exit_code == 1
    assert result.stderr == "Error: bad\n"
    assert isinstance(result.exception, SystemExit)
    assert result.reraise_exception() is None


def test_noop_on_string_exit_code():
    """Requirements: R4. SystemExit with a non-int code is a no-op."""

    @click.command()
    def cli():
        sys.exit("leaving")

    result = CliRunner().invoke(cli)
    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.reraise_exception() is None


def test_noop_on_usage_error_and_abort():
    """Requirements: R4. Usage errors and Abort exits are no-ops."""

    @click.command()
    @click.option("--n", type=int)
    def cli(n):
        raise click.Abort()

    runner = CliRunner()
    r1 = runner.invoke(cli, ["--n", "x"])
    assert r1.exit_code == 2
    assert isinstance(r1.exception, SystemExit)
    assert r1.reraise_exception() is None
    r2 = runner.invoke(cli)
    assert r2.exit_code == 1
    assert isinstance(r2.exception, SystemExit)
    assert r2.reraise_exception() is None


def test_noop_on_manual_system_exit_subclass():
    """Requirements: R4. SystemExit and subclasses are never re-raised."""

    class MyExit(SystemExit):
        pass

    for code in (0, 5, "text"):
        exc = MyExit(code)
        result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
        assert result.reraise_exception() is None
        exc2 = SystemExit(code)
        result2 = Result(CliRunner(), b"", b"", b"", None, 1, exc2)
        assert result2.reraise_exception() is None


def test_standalone_false_click_exception_reraised():
    """Requirements: R5. With standalone_mode=False the ClickException is re-raised."""

    @click.command()
    def fails():
        raise click.ClickException("bad")

    result = CliRunner().invoke(fails, standalone_mode=False)
    assert isinstance(result.exception, click.ClickException)
    assert result.exit_code == 1
    with pytest.raises(click.ClickException) as excinfo:
        result.reraise_exception()
    assert excinfo.value is result.exception
    assert type(excinfo.value) is click.ClickException
    assert excinfo.value.message == "bad"


def test_standalone_false_usage_error_reraised():
    """Requirements: R5. A UsageError subclass is re-raised with standalone off."""

    @click.command()
    def fails():
        raise click.UsageError("nope")

    result = CliRunner().invoke(fails, standalone_mode=False)
    assert isinstance(result.exception, click.UsageError)
    with pytest.raises(click.UsageError) as excinfo:
        result.reraise_exception()
    assert excinfo.value is result.exception
    assert excinfo.value.message == "nope"


def test_repeated_calls_raise_same_object_and_keep_state():
    """Requirements: R6. Repeated calls re-raise the same object, state unchanged."""

    @click.command()
    def cli():
        click.echo("out")
        click.echo("err", err=True)
        raise ValueError("boom")

    result = CliRunner().invoke(cli)
    before = _snapshot(result)
    exc_info_before = result.exc_info
    raised = []
    for _ in range(3):
        with pytest.raises(ValueError) as excinfo:
            result.reraise_exception()
        raised.append(excinfo.value)
    assert all(r is before[0] for r in raised)
    after = _snapshot(result)
    assert after == before
    assert result.exception is before[0]
    assert result.exc_info is exc_info_before
    assert result.exc_info[2] is exc_info_before[2]
    assert result.stdout == "out\n"
    assert result.stderr == "err\n"
    assert result.output == "out\nerr\n"
    assert result.exit_code == 1


def test_repeated_calls_noop_keep_state():
    """Requirements: R6. Repeated no-op calls keep returning None."""

    @click.command()
    def ok():
        click.echo("hi")
        return 42

    @click.command()
    @click.pass_context
    def quits(ctx):
        ctx.exit(3)

    runner = CliRunner()
    r1 = runner.invoke(ok, standalone_mode=False)
    r2 = runner.invoke(quits)
    for r in (r1, r2):
        before = _snapshot(r)
        for _ in range(3):
            assert r.reraise_exception() is None
        assert _snapshot(r) == before
    assert r1.return_value == 42
    assert r1.output == "hi\n"
    assert r2.exit_code == 3


def test_manual_result_without_exc_info():
    """Requirements: R7. Manually built Result without exc_info re-raises as is."""
    exc = RuntimeError("x")
    result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
    assert result.exc_info is None
    with pytest.raises(RuntimeError) as excinfo:
        result.reraise_exception()
    assert excinfo.value is exc
    assert str(excinfo.value) == "x"
    assert result.exc_info is None
    assert result.exception is exc


def test_manual_result_without_exception():
    """Requirements: R7. Manually built Result with exception=None returns None."""
    result = Result(CliRunner(), b"", b"", b"", None, 1, None)
    assert result.reraise_exception() is None
    result2 = Result(CliRunner(), b"", b"", b"", None, 0, None, None)
    assert result2.reraise_exception() is None


def test_manual_result_keeps_existing_traceback():
    """Requirements: R7. Without exc_info the exception's own traceback is kept."""
    try:
        _inner_raiser()
    except ValueError as e:
        exc = e
    result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
    try:
        result.reraise_exception()
    except ValueError as e:
        assert e is exc
        frames = traceback.extract_tb(e.__traceback__)
    else:
        pytest.fail("reraise_exception did not raise")
    assert frames[-1].name == "_inner_raiser"


def test_manual_result_base_exception_reraised():
    """Requirements: R7. A non-Exception BaseException is re-raised."""
    exc = KeyboardInterrupt()
    result = Result(CliRunner(), b"", b"", b"", None, 1, exc)
    with pytest.raises(KeyboardInterrupt) as excinfo:
        result.reraise_exception()
    assert excinfo.value is exc


def test_decision_based_on_exception_only():
    """Requirements: R3, R7. exc_info alone does not trigger a raise."""
    try:
        _inner_raiser()
    except ValueError:
        exc_info = sys.exc_info()
    result = Result(CliRunner(), b"", b"", b"", None, 0, None, exc_info)
    assert result.reraise_exception() is None


def test_method_takes_no_arguments():
    """Requirements: R7. Calling with arguments is a TypeError."""
    result = Result(CliRunner(), b"", b"", b"", None, 0, None)
    assert result.reraise_exception() is None
    with pytest.raises(TypeError):
        result.reraise_exception(True)
