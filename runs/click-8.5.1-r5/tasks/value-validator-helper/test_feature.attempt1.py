import pytest

import click
from click.testing import CliRunner


def _even(v):
    return v % 2 == 0


def _make_even_cli(**option_kwargs):
    kwargs = {"type": int}
    kwargs.update(option_kwargs)

    @click.command()
    @click.option(
        "--n",
        callback=click.value_validator(_even, "must be even"),
        **kwargs,
    )
    def cli(n):
        click.echo(repr(n))

    return cli


def _ctx():
    return click.Context(click.Command("cli"))


# R1


def test_failing_value_exact_error_output():
    """Requirements: R1. A falsy check produces Click's standard BadParameter error."""
    cli = _make_even_cli()
    result = CliRunner().invoke(cli, ["--n", "3"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == (
        "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n"
        "Error: Invalid value for '--n': must be even\n"
    )


def test_failing_value_with_equals_syntax():
    """Requirements: R1. The error is the same whatever option syntax is used."""
    cli = _make_even_cli()
    result = CliRunner().invoke(cli, ["--n=7"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith("Error: Invalid value for '--n': must be even\n")
    assert result.stderr.startswith("Usage: cli [OPTIONS]\n")


def test_failing_value_multiple_names_joined_hint():
    """Requirements: R1. Options with several names use the joined hint."""

    @click.command()
    @click.option(
        "-n",
        "--num",
        type=int,
        callback=click.value_validator(_even, "must be even"),
    )
    def cli(num):
        click.echo(repr(num))

    result = CliRunner().invoke(cli, ["-n", "5"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '-n' / '--num': must be even\n"
    )


def test_argument_failure_uses_metavar_hint():
    """Requirements: R1. Arguments use their metavar as hint."""

    @click.command()
    @click.argument("n", type=int, callback=click.value_validator(_even, "must be even"))
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["3"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith("Error: Invalid value for 'N': must be even\n")


# R2


def test_passing_value_is_forwarded():
    """Requirements: R2. A passing value reaches the command."""
    cli = _make_even_cli()
    result = CliRunner().invoke(cli, ["--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "4\n"


def test_check_receives_converted_value():
    """Requirements: R2. check receives the value after type conversion."""
    seen = []

    def check(v):
        seen.append(v)
        return True

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(check, "bad"))
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "4\n"
    assert seen == [4]
    assert type(seen[0]) is int


def test_callback_returns_identical_object():
    """Requirements: R2. The callback returns the very object it was given."""
    received = []

    class Obj:
        pass

    class ObjType(click.ParamType):
        name = "obj"

        def convert(self, value, param, ctx):
            o = Obj()
            o.raw = value
            return o

    def check(v):
        received.append(v)
        return True

    @click.command()
    @click.option("--x", type=ObjType(), callback=click.value_validator(check, "bad"))
    def cli(x):
        received.append(x)

    result = CliRunner().invoke(cli, ["--x", "a"])
    assert result.exit_code == 0
    assert len(received) == 2
    assert received[0] is received[1]
    assert received[1].raw == "a"

    obj = object()
    cb = click.value_validator(lambda v: True, "bad")
    assert cb(_ctx(), click.Option(["--x"]), obj) is obj


def test_passing_value_with_truthy_non_bool_result():
    """Requirements: R2, R8. A truthy non-bool result passes and value is unchanged."""
    cb = click.value_validator(lambda v: "yes", "bad")
    value = [1, 2]
    assert cb(_ctx(), click.Option(["--x"]), value) is value


# R3


def test_none_not_checked_when_option_missing():
    """Requirements: R3. A missing option yields None without calling check."""
    calls = []

    def check(v):
        calls.append(v)
        return False

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(check, "bad"))
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.stdout == "None\n"
    assert calls == []


def test_none_with_even_check_command():
    """Requirements: R3. The R1 command invoked without args prints None."""
    cli = _make_even_cli()
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.stdout == "None\n"


def test_direct_call_with_none():
    """Requirements: R3. Calling the callback with None returns None, no check."""
    calls = []

    def check(v):
        calls.append(v)
        return False

    cb = click.value_validator(check, "bad")
    assert cb(_ctx(), click.Option(["--n"], type=int), None) is None
    assert calls == []


# R4


def test_multiple_all_valid():
    """Requirements: R4. Every element of a multiple option is checked."""
    seen = []

    def check(v):
        seen.append(v)
        return v % 2 == 0

    @click.command()
    @click.option(
        "--n", type=int, multiple=True, callback=click.value_validator(check, "x")
    )
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "2", "--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "(2, 4)\n"
    assert seen == [2, 4]


def test_multiple_one_invalid():
    """Requirements: R4. One failing element fails the whole option."""
    cli = _make_even_cli(multiple=True)
    result = CliRunner().invoke(cli, ["--n", "2", "--n", "3"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith("Error: Invalid value for '--n': must be even\n")


def test_multiple_empty_not_checked():
    """Requirements: R4. An empty multiple option passes () without checking."""
    calls = []

    def check(v):
        calls.append(v)
        return False

    @click.command()
    @click.option(
        "--n", type=int, multiple=True, callback=click.value_validator(check, "x")
    )
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.stdout == "()\n"
    assert calls == []


def test_multiple_direct_call_returns_same_tuple():
    """Requirements: R4, R2. The tuple is returned unchanged; items checked."""
    seen = []

    def check(v):
        seen.append(v)
        return True

    cb = click.value_validator(check, "x")
    param = click.Option(["--n"], type=int, multiple=True)
    value = (2, 4, 6)
    assert cb(_ctx(), param, value) is value
    assert seen == [2, 4, 6]


# R5


def test_nargs_multiple_inner_items_checked():
    """Requirements: R5. nargs=2 with multiple checks each inner item."""

    @click.command()
    @click.option(
        "--p",
        nargs=2,
        type=int,
        multiple=True,
        callback=click.value_validator(lambda v: v > 0, "must be positive"),
    )
    def cli(p):
        click.echo(repr(p))

    runner = CliRunner()
    result = runner.invoke(cli, ["--p", "1", "2", "--p", "3", "-4"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith(
        "Error: Invalid value for '--p': must be positive\n"
    )

    ok = runner.invoke(cli, ["--p", "1", "2", "--p", "3", "4"])
    assert ok.exit_code == 0
    assert ok.stdout == "((1, 2), (3, 4))\n"


def test_nargs_multiple_check_receives_scalars():
    """Requirements: R5. check is called with scalars, never tuples."""
    seen = []

    def check(v):
        seen.append(v)
        return True

    cb = click.value_validator(check, "x")
    param = click.Option(["--p"], nargs=2, type=int, multiple=True)
    value = ((1, 2), (3, 4))
    assert cb(_ctx(), param, value) is value
    assert seen == [1, 2, 3, 4]


def test_argument_nargs_minus_one():
    """Requirements: R5. nargs=-1 argument checks each item and uses metavar hint."""

    @click.command()
    @click.argument(
        "nums",
        nargs=-1,
        type=int,
        callback=click.value_validator(lambda v: v > 0, "must be positive"),
    )
    def cli(nums):
        click.echo(repr(nums))

    runner = CliRunner()
    result = runner.invoke(cli, ["1", "0"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith(
        "Error: Invalid value for '[NUMS]...': must be positive\n"
    )

    ok = runner.invoke(cli, ["1", "2", "3"])
    assert ok.exit_code == 0
    assert ok.stdout == "(1, 2, 3)\n"

    empty = runner.invoke(cli, [])
    assert empty.exit_code == 0
    assert empty.stdout == "()\n"


def test_nargs_two_option_without_multiple():
    """Requirements: R5. nargs=2 option checks each item of the tuple."""
    seen = []

    def check(v):
        seen.append(v)
        return v > 0

    @click.command()
    @click.option(
        "--p", nargs=2, type=int, callback=click.value_validator(check, "neg")
    )
    def cli(p):
        click.echo(repr(p))

    runner = CliRunner()
    ok = runner.invoke(cli, ["--p", "1", "2"])
    assert ok.exit_code == 0
    assert ok.stdout == "(1, 2)\n"
    assert seen == [1, 2]

    bad = runner.invoke(cli, ["--p", "1", "-2"])
    assert bad.exit_code == 2
    assert bad.stderr.endswith("Error: Invalid value for '--p': neg\n")


def test_composite_type_items_checked():
    """Requirements: R5. Composite tuple types are checked element-wise."""
    seen = []

    def check(v):
        seen.append(v)
        return True

    @click.command()
    @click.option(
        "--t", type=(int, str), callback=click.value_validator(check, "bad")
    )
    def cli(t):
        click.echo(repr(t))

    result = CliRunner().invoke(cli, ["--t", "1", "a"])
    assert result.exit_code == 0
    assert result.stdout == "(1, 'a')\n"
    assert seen == [1, "a"]


# R6


def test_direct_call_raises_bad_parameter():
    """Requirements: R6. Direct call with a failing value raises BadParameter."""
    cb = click.value_validator(_even, "must be even")
    ctx = _ctx()
    param = click.Option(["--n"], type=int)
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, 3)
    exc = exc_info.value
    assert exc.message == "must be even"
    assert exc.ctx is ctx
    assert exc.param is param
    assert exc.format_message() == "Invalid value for '--n': must be even"


def test_direct_call_passing_returns_value():
    """Requirements: R6. Direct call with a passing value returns it."""
    cb = click.value_validator(_even, "must be even")
    assert cb(_ctx(), click.Option(["--n"], type=int), 4) == 4


def test_direct_call_with_argument_param():
    """Requirements: R6. ctx and param are attached for an Argument too."""
    cb = click.value_validator(lambda v: v > 0, "must be positive")
    ctx = _ctx()
    param = click.Argument(["nums"], nargs=-1, type=int)
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, (1, 0))
    assert exc_info.value.param is param
    assert exc_info.value.ctx is ctx
    assert exc_info.value.message == "must be positive"


def test_message_used_verbatim():
    """Requirements: R6. message is not formatted or substituted."""
    cb = click.value_validator(lambda v: False, "{value} is {bad}!")
    with pytest.raises(click.BadParameter) as exc_info:
        cb(_ctx(), click.Option(["--n"]), 1)
    assert exc_info.value.message == "{value} is {bad}!"

    @click.command()
    @click.option("--n", callback=click.value_validator(lambda v: False, "{value}"))
    def cli(n):
        pass

    result = CliRunner().invoke(cli, ["--n", "x"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': {value}\n")


def test_empty_message():
    """Requirements: R6. An empty message is used verbatim."""

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(_even, ""))
    def cli(n):
        pass

    result = CliRunner().invoke(cli, ["--n", "3"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': \n")


# R7


def test_non_callable_check_raises_type_error():
    """Requirements: R7. A non-callable check raises TypeError immediately."""
    with pytest.raises(TypeError) as exc_info:
        click.value_validator(42, "msg")
    assert str(exc_info.value) == "'check' must be callable."


def test_non_callable_check_other_values():
    """Requirements: R7. None and strings are not callable either."""
    for bad in (None, "not callable", [lambda v: True]):
        with pytest.raises(TypeError) as exc_info:
            click.value_validator(bad, "msg")
        assert str(exc_info.value) == "'check' must be callable."


def test_callable_objects_accepted():
    """Requirements: R7. Any callable (builtin, class instance) is accepted."""

    class Check:
        def __call__(self, v):
            return v == "ok"

    cb = click.value_validator(Check(), "bad")
    assert cb(_ctx(), click.Option(["--x"]), "ok") == "ok"
    cb2 = click.value_validator(bool, "bad")
    with pytest.raises(click.BadParameter):
        cb2(_ctx(), click.Option(["--x"]), "")


def test_value_validator_importable_from_decorators():
    """Requirements: R7. value_validator is exported from click and click.decorators."""
    from click.decorators import value_validator

    assert click.value_validator is value_validator
    with pytest.raises(TypeError):
        value_validator(1, "m")


# R8


def test_truthiness_failures():
    """Requirements: R8. 0, '' and None results fail."""
    for result_value in (0, "", None, False, [], 0.0):
        cb = click.value_validator(lambda v, r=result_value: r, "nope")
        with pytest.raises(click.BadParameter) as exc_info:
            cb(_ctx(), click.Option(["--x"]), "v")
        assert exc_info.value.message == "nope"


def test_truthiness_passes():
    """Requirements: R8. 1 and non-empty strings pass."""
    for result_value in (1, "x", [0], True):
        cb = click.value_validator(lambda v, r=result_value: r, "nope")
        assert cb(_ctx(), click.Option(["--x"]), "v") == "v"


def test_exception_in_check_propagates():
    """Requirements: R8. Exceptions raised by check propagate unchanged."""
    err = ValueError("boom")

    def check(v):
        raise err

    cb = click.value_validator(check, "nope")
    with pytest.raises(ValueError) as exc_info:
        cb(_ctx(), click.Option(["--x"]), "v")
    assert exc_info.value is err

    @click.command()
    @click.option("--x", callback=click.value_validator(check, "nope"))
    def cli(x):
        pass

    result = CliRunner().invoke(cli, ["--x", "v"])
    assert result.exception is err
    assert "nope" not in result.output


def test_bad_parameter_in_check_keeps_custom_message():
    """Requirements: R8. A BadParameter raised by check keeps its own message."""

    def check(v):
        raise click.BadParameter("custom problem")

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(check, "nope"))
    def cli(n):
        pass

    result = CliRunner().invoke(cli, ["--n", "3"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': custom problem\n")
    assert "nope" not in result.stderr


def test_stops_at_first_failure():
    """Requirements: R8. Items after the first failing one are not checked."""
    seen = []

    def check(v):
        seen.append(v)
        return v > 0

    @click.command()
    @click.argument("nums", nargs=-1, type=int, callback=click.value_validator(check, "x"))
    def cli(nums):
        pass

    result = CliRunner().invoke(cli, ["1", "0", "-1", "5"])
    assert result.exit_code == 2
    assert seen == [1, 0]

    seen.clear()
    cb = click.value_validator(check, "x")
    param = click.Option(["--p"], nargs=2, type=int, multiple=True)
    with pytest.raises(click.BadParameter):
        cb(_ctx(), param, ((1, -2), (3, 4)))
    assert seen == [1, -2]


# Edge cases


def test_default_is_validated():
    """Requirements: R1, R3. A non-None default goes through the check."""
    cli = _make_even_cli(default=3)
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': must be even\n")

    ok = _make_even_cli(default=6)
    result = CliRunner().invoke(ok, [])
    assert result.exit_code == 0
    assert result.stdout == "6\n"


def test_boolean_flag_value_is_checked():
    """Requirements: R3, R8. False from a flag is not None, so it is checked."""
    seen = []

    def check(v):
        seen.append(v)
        return v

    @click.command()
    @click.option("--flag", is_flag=True, callback=click.value_validator(check, "must be set"))
    def cli(flag):
        click.echo(repr(flag))

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 2
    assert seen == [False]
    assert result.stderr.endswith("Error: Invalid value for '--flag': must be set\n")

    seen.clear()
    ok = runner.invoke(cli, ["--flag"])
    assert ok.exit_code == 0
    assert ok.stdout == "True\n"
    assert seen == [True]


def test_resilient_parsing_swallows_error():
    """Requirements: R8. With resilient_parsing, callback errors are swallowed."""
    cli = _make_even_cli()
    ctx = cli.make_context("cli", ["--n", "3"], resilient_parsing=True)
    assert ctx.resilient_parsing is True
    with pytest.raises(click.BadParameter):
        cli.make_context("cli", ["--n", "3"])
