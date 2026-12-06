import io

import pytest

import click
from click.testing import CliRunner

R1_STDERR = (
    "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n"
    "Error: Invalid value for '--n': must be even\n"
)


def _even_cli(check=None, **opt_kwargs):
    if check is None:

        def check(v):
            return v % 2 == 0

    opt_kwargs.setdefault("type", int)

    @click.command()
    @click.option(
        "--n", callback=click.value_validator(check, "must be even"), **opt_kwargs
    )
    def cli(n):
        click.echo(repr(n))

    return cli


def _recorder(predicate):
    calls = []

    def check(v):
        calls.append(v)
        return predicate(v)

    return check, calls


# R1 -------------------------------------------------------------------------


def test_r1_odd_value_rejected_exact_output():
    """Requirements: R1."""
    result = CliRunner().invoke(_even_cli(), ["--n", "3"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == R1_STDERR


def test_r1_exception_details_standalone_false():
    """Requirements: R1, R6. The raised error is a BadParameter for the option."""
    cli = _even_cli()
    result = CliRunner().invoke(cli, ["--n", "3"], standalone_mode=False)
    exc = result.exception
    assert isinstance(exc, click.BadParameter)
    assert exc.message == "must be even"
    assert exc.param is cli.params[0]
    assert exc.ctx is not None
    assert exc.ctx.command is cli
    assert exc.format_message() == "Invalid value for '--n': must be even"


def test_r1_direct_error_shows_usage_and_hint():
    """Requirements: R1, R6. The error itself carries ctx so show() prints usage."""
    cli = _even_cli()
    ctx = click.Context(cli, info_name="cli")
    param = cli.params[0]
    cb = click.value_validator(lambda v: v % 2 == 0, "must be even")
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, 3)
    buf = io.StringIO()
    exc_info.value.show(file=buf)
    assert buf.getvalue() == R1_STDERR
    assert exc_info.value.exit_code == 2


def test_r1_multiple_names_hint_and_argument_hint():
    """Requirements: R1. Standard hints for several names and for arguments."""

    @click.command()
    @click.option(
        "-n",
        "--num",
        type=int,
        callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
    )
    def cli(num):
        click.echo(repr(num))

    result = CliRunner().invoke(cli, ["-n", "5"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '-n' / '--num': must be even\n"
    )

    @click.command()
    @click.argument(
        "n",
        type=int,
        callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
    )
    def cli2(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli2, ["7"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for 'N': must be even\n")
    result = CliRunner().invoke(cli2, ["8"])
    assert result.exit_code == 0
    assert result.stdout == "8\n"


def test_r1_default_is_validated():
    """Requirements: R1. A non-None default goes through the callback."""
    result = CliRunner().invoke(_even_cli(default=3), [])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == R1_STDERR
    result = CliRunner().invoke(_even_cli(default=6), [])
    assert result.exit_code == 0
    assert result.stdout == "6\n"


def test_r1_message_verbatim_empty_and_braces():
    """Requirements: R1. Message used verbatim: empty and braces untouched."""

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(lambda v: False, ""))
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "1"])
    assert result.exit_code == 2
    assert result.stderr.endswith("\n\nError: Invalid value for '--n': \n")

    @click.command()
    @click.option(
        "--n",
        type=int,
        callback=click.value_validator(lambda v: False, "bad {value} {0} %s"),
    )
    def cli2(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli2, ["--n", "1"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--n': bad {value} {0} %s\n"
    )


# R2 -------------------------------------------------------------------------


def test_r2_even_value_passes():
    """Requirements: R2."""
    result = CliRunner().invoke(_even_cli(), ["--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "4\n"
    assert result.stderr == ""


def test_r2_check_receives_converted_value():
    """Requirements: R2. check gets the int, not the string."""
    check, calls = _recorder(lambda v: v % 2 == 0)
    result = CliRunner().invoke(_even_cli(check), ["--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "4\n"
    assert calls == [4]
    assert type(calls[0]) is int


def test_r2_identical_object_passed_through():
    """Requirements: R2. The command receives the very object returned by the type."""

    class Thing:
        pass

    class ThingType(click.ParamType):
        name = "thing"

        def convert(self, value, param, ctx):
            obj = Thing()
            obj.raw = value
            return obj

    seen = []
    received = []

    def check(v):
        seen.append(v)
        return True

    @click.command()
    @click.option("--t", type=ThingType(), callback=click.value_validator(check, "x"))
    def cli(t):
        received.append(t)

    result = CliRunner().invoke(cli, ["--t", "abc"])
    assert result.exit_code == 0, result.output
    assert len(seen) == 1 and len(received) == 1
    assert received[0] is seen[0]
    assert isinstance(received[0], Thing)
    assert received[0].raw == "abc"


def test_r2_direct_call_returns_same_object():
    """Requirements: R2, R6. Truthy check returns the value itself."""
    cli = _even_cli()
    ctx = click.Context(cli, info_name="cli")
    value = 10**30
    cb = click.value_validator(lambda v: v % 2 == 0, "must be even")
    assert cb(ctx, cli.params[0], value) is value


# R3 -------------------------------------------------------------------------


def test_r3_missing_option_gives_none_without_check():
    """Requirements: R3."""
    check, calls = _recorder(lambda v: v % 2 == 0)
    result = CliRunner().invoke(_even_cli(check), [])
    assert result.exit_code == 0
    assert result.stdout == "None\n"
    assert calls == []


def test_r3_none_not_checked_even_with_permissive_check():
    """Requirements: R3. A check accepting None is still never called with it."""
    check, calls = _recorder(lambda v: True)
    result = CliRunner().invoke(_even_cli(check), [])
    assert result.exit_code == 0
    assert result.stdout == "None\n"
    assert calls == []


def test_r3_direct_call_none_returns_none():
    """Requirements: R3, R6."""
    cli = _even_cli()
    ctx = click.Context(cli, info_name="cli")

    def check(v):
        raise AssertionError("check must not be called")

    cb = click.value_validator(check, "must be even")
    assert cb(ctx, cli.params[0], None) is None

    falsy_cb = click.value_validator(lambda v: False, "nope")
    assert falsy_cb(ctx, cli.params[0], None) is None


def test_r3_none_for_nargs_and_multiple_params():
    """Requirements: R3. None is returned for multi-valued params too."""

    def check(v):
        raise AssertionError("check must not be called")

    cb = click.value_validator(check, "msg")

    @click.command()
    @click.option("--p", nargs=2, type=int)
    @click.option("--m", type=int, multiple=True)
    @click.argument("rest", nargs=-1, type=int)
    def cli(p, m, rest):
        pass

    ctx = click.Context(cli, info_name="cli")
    for param in cli.params:
        assert cb(ctx, param, None) is None


def test_r3_unset_nargs2_option_gives_none():
    """Requirements: R3. Unset nargs=2 option reaches the callback as None."""
    check, calls = _recorder(lambda v: v > 0)

    @click.command()
    @click.option("--p", nargs=2, type=int, callback=click.value_validator(check, "x"))
    def cli(p):
        click.echo(repr(p))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.stdout == "None\n"
    assert calls == []


def test_r3_optional_argument_none():
    """Requirements: R3. Optional argument not given."""
    check, calls = _recorder(lambda v: v > 0)

    @click.command()
    @click.argument(
        "n", type=int, required=False, callback=click.value_validator(check, "x")
    )
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.stdout == "None\n"
    assert calls == []


# R4 -------------------------------------------------------------------------


def test_r4_multiple_all_valid():
    """Requirements: R4."""
    check, calls = _recorder(lambda v: v % 2 == 0)
    result = CliRunner().invoke(
        _even_cli(check, multiple=True), ["--n", "2", "--n", "4"]
    )
    assert result.exit_code == 0
    assert result.stdout == "(2, 4)\n"
    assert calls == [2, 4]


def test_r4_multiple_one_invalid():
    """Requirements: R4."""
    result = CliRunner().invoke(
        _even_cli(multiple=True), ["--n", "2", "--n", "3"]
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == R1_STDERR


def test_r4_multiple_empty():
    """Requirements: R4."""
    check, calls = _recorder(lambda v: False)
    result = CliRunner().invoke(_even_cli(check, multiple=True), [])
    assert result.exit_code == 0
    assert result.stdout == "()\n"
    assert calls == []


def test_r4_multiple_first_invalid_and_direct_call():
    """Requirements: R4, R6. Each element checked, tuple returned unchanged."""
    cli = _even_cli(multiple=True)
    result = CliRunner().invoke(cli, ["--n", "1", "--n", "2"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': must be even\n")

    ctx = click.Context(cli, info_name="cli")
    check, calls = _recorder(lambda v: v % 2 == 0)
    cb = click.value_validator(check, "must be even")
    value = (2, 4, 6)
    assert cb(ctx, cli.params[0], value) is value
    assert calls == [2, 4, 6]
    empty = ()
    assert cb(ctx, cli.params[0], empty) == ()
    assert calls == [2, 4, 6]


# R5 -------------------------------------------------------------------------


def _p_cli(check):
    @click.command()
    @click.option(
        "--p",
        nargs=2,
        type=int,
        multiple=True,
        callback=click.value_validator(check, "must be positive"),
    )
    def cli(p):
        click.echo(repr(p))

    return cli


def test_r5_multiple_nargs_invalid():
    """Requirements: R5."""
    result = CliRunner().invoke(
        _p_cli(lambda v: v > 0), ["--p", "1", "2", "--p", "3", "-4"]
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith(
        "Error: Invalid value for '--p': must be positive\n"
    )


def test_r5_multiple_nargs_valid_items_checked():
    """Requirements: R5. check runs on each inner item."""
    check, calls = _recorder(lambda v: v > 0)
    result = CliRunner().invoke(_p_cli(check), ["--p", "1", "2", "--p", "3", "4"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "((1, 2), (3, 4))\n"
    assert calls == [1, 2, 3, 4]

    check, calls = _recorder(lambda v: v > 0)
    result = CliRunner().invoke(_p_cli(check), [])
    assert result.exit_code == 0, result.output
    assert result.stdout == "()\n"
    assert calls == []


def test_r5_argument_nargs_minus_one():
    """Requirements: R5."""
    check, calls = _recorder(lambda v: v > 0)

    @click.command()
    @click.argument(
        "nums",
        nargs=-1,
        type=int,
        callback=click.value_validator(check, "must be positive"),
    )
    def cli(nums):
        click.echo(repr(nums))

    result = CliRunner().invoke(cli, ["1", "0"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith(
        "Error: Invalid value for '[NUMS]...': must be positive\n"
    )
    assert calls == [1, 0]

    check_calls_before = len(calls)
    result = CliRunner().invoke(cli, ["1", "2", "3"])
    assert result.exit_code == 0
    assert result.stdout == "(1, 2, 3)\n"
    assert calls[check_calls_before:] == [1, 2, 3]

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.stdout == "()\n"
    assert calls[check_calls_before:] == [1, 2, 3]


def test_r5_nargs_two_single_option():
    """Requirements: R5. nargs=2 without multiple checks each item."""
    check, calls = _recorder(lambda v: v > 0)

    @click.command()
    @click.option(
        "--p", nargs=2, type=int, callback=click.value_validator(check, "neg")
    )
    def cli(p):
        click.echo(repr(p))

    result = CliRunner().invoke(cli, ["--p", "5", "6"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "(5, 6)\n"
    assert calls == [5, 6]

    result = CliRunner().invoke(cli, ["--p", "5", "-6"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--p': neg\n")


def test_r5_composite_type_items_checked():
    """Requirements: R5. type=(int, str) is checked item by item."""
    check, calls = _recorder(lambda v: bool(v))

    @click.command()
    @click.option(
        "--pair", type=(int, str), callback=click.value_validator(check, "empty")
    )
    def cli(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(cli, ["--pair", "3", "x"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "(3, 'x')\n"
    assert calls == [3, "x"]

    result = CliRunner().invoke(cli, ["--pair", "3", ""])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--pair': empty\n")


def test_r5_direct_call_nested_tuples():
    """Requirements: R5, R6. Direct call iterates nested tuples and returns value."""
    cli = _p_cli(lambda v: v > 0)
    ctx = click.Context(cli, info_name="cli")
    param = cli.params[0]
    check, calls = _recorder(lambda v: v > 0)
    cb = click.value_validator(check, "must be positive")
    value = ((1, 2), (3, 4))
    assert cb(ctx, param, value) is value
    assert calls == [1, 2, 3, 4]

    calls.clear()
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, ((1, 2), (-3, 4)))
    assert exc_info.value.message == "must be positive"
    assert calls == [1, 2, -3]


# R6 -------------------------------------------------------------------------


def test_r6_direct_call_raises_with_ctx_and_param():
    """Requirements: R6."""
    cli = _even_cli()
    ctx = click.Context(cli, info_name="cli")
    param = cli.params[0]
    cb = click.value_validator(lambda v: v % 2 == 0, "must be even")
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, 3)
    exc = exc_info.value
    assert type(exc) is click.BadParameter
    assert exc.message == "must be even"
    assert exc.ctx is ctx
    assert exc.param is param
    assert exc.format_message() == "Invalid value for '--n': must be even"
    assert cb(ctx, param, 4) == 4


def test_r6_callback_reusable_and_exported():
    """Requirements: R6. Same callback reused across params; exported names."""
    import click.decorators

    assert click.decorators.value_validator is click.value_validator

    cb = click.value_validator(lambda v: v % 2 == 0, "must be even")

    @click.command()
    @click.option("--a", type=int, callback=cb)
    @click.argument("b", type=int, callback=cb)
    def cli(a, b):
        click.echo(f"{a} {b}")

    ctx = click.Context(cli, info_name="cli")
    for param in cli.params:
        with pytest.raises(click.BadParameter) as exc_info:
            cb(ctx, param, 1)
        assert exc_info.value.param is param
        assert exc_info.value.ctx is ctx

    result = CliRunner().invoke(cli, ["--a", "2", "4"])
    assert result.exit_code == 0
    assert result.stdout == "2 4\n"
    result = CliRunner().invoke(cli, ["--a", "2", "5"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for 'B': must be even\n")


# R7 -------------------------------------------------------------------------


def test_r7_non_callable_check_rejected():
    """Requirements: R7."""
    with pytest.raises(TypeError) as exc_info:
        click.value_validator(42, "msg")
    assert str(exc_info.value) == "'check' must be callable."


@pytest.mark.parametrize("bad", [None, "even", 3.5, [lambda v: True]])
def test_r7_other_non_callables(bad):
    """Requirements: R7."""
    with pytest.raises(TypeError, match=r"^'check' must be callable\.$"):
        click.value_validator(bad, "msg")


def test_r7_callable_objects_accepted():
    """Requirements: R7. Builtins and callable instances are accepted."""

    class Checker:
        def __call__(self, v):
            return v > 1

    cb = click.value_validator(Checker(), "too small")
    assert callable(cb)
    cb2 = click.value_validator(bool, "empty")
    assert callable(cb2)

    @click.command()
    @click.option("--s", callback=cb2)
    def cli(s):
        click.echo(repr(s))

    result = CliRunner().invoke(cli, ["--s", ""])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--s': empty\n")
    result = CliRunner().invoke(cli, ["--s", "x"])
    assert result.exit_code == 0
    assert result.stdout == "'x'\n"


# R8 -------------------------------------------------------------------------


@pytest.mark.parametrize("falsy", [0, "", None, False, [], ()])
def test_r8_falsy_results_fail(falsy):
    """Requirements: R8."""
    cli = _even_cli(check=lambda v: falsy)
    result = CliRunner().invoke(cli, ["--n", "4"])
    assert result.exit_code == 2
    assert result.stderr == R1_STDERR


@pytest.mark.parametrize("truthy", [1, "yes", True, [0], 2.5])
def test_r8_truthy_results_pass(truthy):
    """Requirements: R8."""
    cli = _even_cli(check=lambda v: truthy)
    result = CliRunner().invoke(cli, ["--n", "3"])
    assert result.exit_code == 0
    assert result.stdout == "3\n"


def test_r8_value_error_propagates():
    """Requirements: R8."""
    err = ValueError("boom")

    def check(v):
        raise err

    cli = _even_cli(check=check)
    result = CliRunner().invoke(cli, ["--n", "4"])
    assert result.exit_code == 1
    assert result.exception is err
    assert "must be even" not in result.output

    ctx = click.Context(cli, info_name="cli")
    cb = click.value_validator(check, "must be even")
    with pytest.raises(ValueError) as exc_info:
        cb(ctx, cli.params[0], 4)
    assert exc_info.value is err


def test_r8_custom_bad_parameter_propagates():
    """Requirements: R8."""

    def check(v):
        raise click.BadParameter("custom problem")

    cli = _even_cli(check=check)
    result = CliRunner().invoke(cli, ["--n", "4"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--n': custom problem\n"
    )
    assert "must be even" not in result.stderr

    err = click.BadParameter("direct custom")

    def check2(v):
        raise err

    ctx = click.Context(cli, info_name="cli")
    cb = click.value_validator(check2, "must be even")
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, cli.params[0], 4)
    assert exc_info.value is err
    assert exc_info.value.message == "direct custom"


def test_r8_stops_at_first_failure():
    """Requirements: R8."""
    check, calls = _recorder(lambda v: v % 2 == 0)
    result = CliRunner().invoke(
        _even_cli(check, multiple=True),
        ["--n", "2", "--n", "3", "--n", "4", "--n", "5"],
    )
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': must be even\n")
    assert calls == [2, 3]


def test_r8_bool_flag_value_checked():
    """Requirements: R8. Flag values False/True are passed to check."""
    check, calls = _recorder(lambda v: v)

    @click.command()
    @click.option("--f", is_flag=True, callback=click.value_validator(check, "need f"))
    def cli(f):
        click.echo(repr(f))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--f': need f\n")
    assert calls == [False]

    calls.clear()
    result = CliRunner().invoke(cli, ["--f"])
    assert result.exit_code == 0
    assert result.stdout == "True\n"
    assert calls == [True]


def test_r8_resilient_parsing_swallows_failure():
    """Requirements: R8. Existing resilient parsing behaviour still applies."""
    check, calls = _recorder(lambda v: v % 2 == 0)
    cli = _even_cli(check)
    ctx = cli.make_context("cli", ["--n", "3"], resilient_parsing=True)
    assert calls == [3]
    assert ctx.params.get("n") != 3
