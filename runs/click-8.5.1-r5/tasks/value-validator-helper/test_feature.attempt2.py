import pytest

import click
from click.testing import CliRunner


def _even_cli(**option_kwargs):
    @click.command()
    @click.option(
        "--n",
        type=int,
        callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
        **option_kwargs,
    )
    def cli(n):
        click.echo(repr(n))

    return cli


def _ctx_param(*param_decls, **kwargs):
    cmd = click.Command("cli", params=[click.Option(list(param_decls), **kwargs)])
    ctx = click.Context(cmd)
    return ctx, cmd.params[0]


def test_failing_value_full_error_output():
    """Requirements: R1. A failing value produces the standard BadParameter error."""
    cli = _even_cli()
    result = CliRunner().invoke(cli, ["--n", "3"])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '--n': must be even\n"
    )


def test_failing_value_with_multiple_option_names():
    """Requirements: R1. Several option names use the standard joined hint."""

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
    assert result.stdout == ""
    assert result.stderr.endswith(
        "Error: Invalid value for '-n' / '--num': must be even\n"
    )
    ok = CliRunner().invoke(cli, ["--num", "6"])
    assert ok.exit_code == 0
    assert ok.stdout == "6\n"


def test_failing_default_value_is_validated():
    """Requirements: R1. A non-None default is validated like any other value."""
    cli = _even_cli(default=3)
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.stderr == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '--n': must be even\n"
    )
    ok = CliRunner().invoke(_even_cli(default=4), [])
    assert ok.exit_code == 0
    assert ok.stdout == "4\n"


def test_argument_single_value_uses_metavar_hint():
    """Requirements: R1. An argument uses its metavar as hint."""

    @click.command()
    @click.argument(
        "n",
        type=int,
        callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
    )
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["7"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for 'N': must be even\n")
    ok = CliRunner().invoke(cli, ["8"])
    assert ok.exit_code == 0
    assert ok.stdout == "8\n"


def test_passing_value_printed():
    """Requirements: R2. A passing value reaches the command."""
    cli = _even_cli()
    result = CliRunner().invoke(cli, ["--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "4\n"
    assert result.stderr == ""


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


def test_value_returned_is_identical_object():
    """Requirements: R2. The callback returns the same object it received."""
    created = []
    received = []

    class Marker:
        pass

    class MarkerType(click.ParamType):
        name = "marker"

        def convert(self, value, param, ctx):
            obj = Marker()
            created.append(obj)
            return obj

    @click.command()
    @click.option(
        "--m", type=MarkerType(), callback=click.value_validator(bool, "bad")
    )
    def cli(m):
        received.append(m)

    result = CliRunner().invoke(cli, ["--m", "x"])
    assert result.exit_code == 0, result.output
    assert len(created) == 1
    assert received[0] is created[0]


def test_direct_call_returns_identical_object():
    """Requirements: R2, R6. Direct calls return the very same value object."""
    ctx, param = _ctx_param("--n")
    obj = object()
    cb = click.value_validator(lambda v: True, "bad")
    assert cb(ctx, param, obj) is obj

    mctx, mparam = _ctx_param("--n", type=int, multiple=True)
    value = (2, 4)
    assert cb(mctx, mparam, value) is value


def test_none_value_not_checked_via_cli():
    """Requirements: R3. An unset option gives None without calling check."""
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


def test_none_value_r1_command():
    """Requirements: R3. The R1 command prints None when --n is not given."""
    result = CliRunner().invoke(_even_cli(), [])
    assert result.exit_code == 0
    assert result.stdout == "None\n"


def test_none_value_direct_call():
    """Requirements: R3. Calling the callback with None returns None, no check."""
    calls = []

    def check(v):
        calls.append(v)
        return False

    cb = click.value_validator(check, "bad")
    ctx, param = _ctx_param("--n", type=int)
    assert cb(ctx, param, None) is None
    mctx, mparam = _ctx_param("--n", type=int, multiple=True, nargs=2)
    assert cb(mctx, mparam, None) is None
    assert calls == []


def _multi_cli(check):
    @click.command()
    @click.option(
        "--n",
        type=int,
        multiple=True,
        callback=click.value_validator(check, "must be even"),
    )
    def cli(n):
        click.echo(repr(n))

    return cli


def test_multiple_all_pass():
    """Requirements: R4. Each element is checked; passing tuple reaches command."""
    seen = []

    def check(v):
        seen.append(v)
        return v % 2 == 0

    result = CliRunner().invoke(_multi_cli(check), ["--n", "2", "--n", "4"])
    assert result.exit_code == 0
    assert result.stdout == "(2, 4)\n"
    assert seen == [2, 4]


def test_multiple_one_fails():
    """Requirements: R4. One failing element gives the standard error."""
    result = CliRunner().invoke(
        _multi_cli(lambda v: v % 2 == 0), ["--n", "2", "--n", "3"]
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr.endswith("Error: Invalid value for '--n': must be even\n")


def test_multiple_empty_not_checked():
    """Requirements: R4. No values gives () without calling check."""
    calls = []

    def check(v):
        calls.append(v)
        return False

    result = CliRunner().invoke(_multi_cli(check), [])
    assert result.exit_code == 0
    assert result.stdout == "()\n"
    assert calls == []


def test_multiple_direct_call_checks_items_not_tuple():
    """Requirements: R4. check receives individual items, never the tuple."""
    seen = []

    def check(v):
        seen.append(v)
        return isinstance(v, int)

    cb = click.value_validator(check, "bad")
    ctx, param = _ctx_param("--n", type=int, multiple=True)
    value = (2, 4, 6)
    assert cb(ctx, param, value) is value
    assert seen == [2, 4, 6]
    empty = ()
    assert cb(ctx, param, empty) == ()
    assert seen == [2, 4, 6]


def test_nargs_multiple_option_fails_on_inner_item():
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

    result = CliRunner().invoke(cli, ["--p", "1", "2", "--p", "3", "-4"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--p': must be positive\n"
    )
    ok = CliRunner().invoke(cli, ["--p", "1", "2", "--p", "3", "4"])
    assert ok.exit_code == 0
    assert ok.stdout == "((1, 2), (3, 4))\n"


def test_nargs_variadic_argument():
    """Requirements: R5. nargs=-1 argument checks each item, with metavar hint."""

    @click.command()
    @click.argument(
        "nums",
        nargs=-1,
        type=int,
        callback=click.value_validator(lambda v: v > 0, "must be positive"),
    )
    def cli(nums):
        click.echo(repr(nums))

    result = CliRunner().invoke(cli, ["1", "0"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '[NUMS]...': must be positive\n"
    )
    ok = CliRunner().invoke(cli, ["1", "2"])
    assert ok.exit_code == 0
    assert ok.stdout == "(1, 2)\n"
    empty = CliRunner().invoke(cli, [])
    assert empty.exit_code == 0
    assert empty.stdout == "()\n"


def test_nargs_two_option_items_checked():
    """Requirements: R5. nargs=2 without multiple checks each item of the tuple."""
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

    ok = CliRunner().invoke(cli, ["--p", "1", "2"])
    assert ok.exit_code == 0
    assert ok.stdout == "(1, 2)\n"
    assert seen == [1, 2]
    bad = CliRunner().invoke(cli, ["--p", "1", "-2"])
    assert bad.exit_code == 2
    assert bad.stderr.endswith("Error: Invalid value for '--p': neg\n")


def test_composite_type_items_checked():
    """Requirements: R5. A tuple type checks each element of the tuple."""
    seen = []

    def check(v):
        seen.append(v)
        return True

    @click.command()
    @click.option(
        "--pair", type=(int, str), callback=click.value_validator(check, "bad")
    )
    def cli(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(cli, ["--pair", "1", "a"])
    assert result.exit_code == 0
    assert result.stdout == "(1, 'a')\n"
    assert seen == [1, "a"]


def test_direct_call_raises_bad_parameter():
    """Requirements: R6. Direct call raises BadParameter with message/ctx/param."""
    cb = click.value_validator(lambda v: v % 2 == 0, "must be even")
    ctx, param = _ctx_param("--n", type=int)
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, 3)
    exc = exc_info.value
    assert exc.message == "must be even"
    assert exc.ctx is ctx
    assert exc.param is param
    assert exc.format_message() == "Invalid value for '--n': must be even"
    assert cb(ctx, param, 4) == 4


def test_direct_call_nargs_multiple():
    """Requirements: R6, R5. Direct call on nested tuples checks inner items."""
    seen = []

    def check(v):
        seen.append(v)
        return v > 0

    cb = click.value_validator(check, "must be positive")
    ctx, param = _ctx_param("--p", type=int, nargs=2, multiple=True)
    good = ((1, 2), (3, 4))
    assert cb(ctx, param, good) is good
    assert seen == [1, 2, 3, 4]
    with pytest.raises(click.BadParameter) as exc_info:
        cb(ctx, param, ((1, 2), (3, -4)))
    assert exc_info.value.message == "must be positive"
    assert exc_info.value.param is param


def test_importable_from_decorators():
    """Requirements: R6. value_validator is importable from click.decorators."""
    from click.decorators import value_validator

    assert value_validator is click.value_validator
    cb = value_validator(lambda v: v % 2 == 0, "must be even")
    assert callable(cb)
    ctx, param = _ctx_param("--n", type=int)
    assert cb(ctx, param, 4) == 4


def test_non_callable_check_raises_type_error():
    """Requirements: R7. A non-callable check raises TypeError immediately."""
    with pytest.raises(TypeError) as exc_info:
        click.value_validator(42, "msg")
    assert str(exc_info.value) == "'check' must be callable."


def test_non_callable_check_other_values():
    """Requirements: R7. Strings and None are also rejected as check."""
    for bad in ("not callable", None, [1, 2]):
        with pytest.raises(TypeError) as exc_info:
            click.value_validator(bad, "msg")
        assert str(exc_info.value) == "'check' must be callable."


def test_callable_objects_accepted():
    """Requirements: R7. Builtins and objects with __call__ are accepted."""

    class Check:
        def __call__(self, v):
            return v > 0

    ctx, param = _ctx_param("--n", type=int)
    cb = click.value_validator(Check(), "bad")
    assert cb(ctx, param, 5) == 5
    cb2 = click.value_validator(bool, "bad")
    assert cb2(ctx, param, 5) == 5
    with pytest.raises(click.BadParameter):
        cb2(ctx, param, 0)


def test_truthiness_of_check_results():
    """Requirements: R8. Falsy results fail, truthy results pass."""
    ctx, param = _ctx_param("--n", type=int)
    for result in (0, "", None, False, [], ()):
        cb = click.value_validator(lambda v, r=result: r, "nope")
        with pytest.raises(click.BadParameter) as exc_info:
            cb(ctx, param, 5)
        assert exc_info.value.message == "nope"
    for result in (1, "yes", True, [0]):
        cb = click.value_validator(lambda v, r=result: r, "nope")
        assert cb(ctx, param, 5) == 5


def test_check_value_error_propagates():
    """Requirements: R8. An exception raised by check propagates unchanged."""

    def check(v):
        raise ValueError("boom")

    ctx, param = _ctx_param("--n", type=int)
    cb = click.value_validator(check, "must be even")
    with pytest.raises(ValueError, match="^boom$"):
        cb(ctx, param, 3)

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(check, "x"))
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "3"])
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "boom"
    assert "Invalid value" not in result.output


def test_check_bad_parameter_custom_message_propagates():
    """Requirements: R8. A BadParameter from check keeps its own message."""

    def check(v):
        raise click.BadParameter("custom problem")

    @click.command()
    @click.option(
        "--n", type=int, callback=click.value_validator(check, "must be even")
    )
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "3"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': custom problem\n")
    assert "must be even" not in result.stderr


def test_short_circuit_after_first_failure():
    """Requirements: R8. Items after the first failing one are not checked."""
    seen = []

    def check(v):
        seen.append(v)
        return v > 0

    @click.command()
    @click.argument(
        "nums", nargs=-1, type=int, callback=click.value_validator(check, "x")
    )
    def cli(nums):
        click.echo(repr(nums))

    result = CliRunner().invoke(cli, ["1", "0", "2", "5"])
    assert result.exit_code == 2
    assert seen == [1, 0]
    assert result.stderr.endswith("Error: Invalid value for '[NUMS]...': x\n")

    seen.clear()
    ctx, param = _ctx_param("--p", type=int, nargs=2, multiple=True)
    cb = click.value_validator(check, "x")
    with pytest.raises(click.BadParameter):
        cb(ctx, param, ((1, -2), (3, 4)))
    assert seen == [1, -2]


def test_boolean_flag_values_are_checked():
    """Requirements: R8, R3. Flag values False/True are not None and are checked."""
    seen = []

    def check(v):
        seen.append(v)
        return v

    @click.command()
    @click.option(
        "--flag/--no-flag", callback=click.value_validator(check, "must be set")
    )
    def cli(flag):
        click.echo(repr(flag))

    ok = CliRunner().invoke(cli, ["--flag"])
    assert ok.exit_code == 0
    assert ok.stdout == "True\n"
    assert seen == [True]
    bad = CliRunner().invoke(cli, ["--no-flag"])
    assert bad.exit_code == 2
    assert bad.stderr.endswith("Error: Invalid value for '--flag': must be set\n")
    assert seen == [True, False]


def test_empty_message_used_verbatim():
    """Requirements: R1, R8. An empty message is used verbatim."""

    @click.command()
    @click.option("--n", type=int, callback=click.value_validator(lambda v: v, ""))
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "0"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': \n")


def test_message_with_braces_not_formatted():
    """Requirements: R1, R6. Messages containing braces appear literally."""

    @click.command()
    @click.option(
        "--n",
        type=int,
        callback=click.value_validator(lambda v: False, "{value} is %s bad"),
    )
    def cli(n):
        click.echo(repr(n))

    result = CliRunner().invoke(cli, ["--n", "1"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: Invalid value for '--n': {value} is %s bad\n")


def test_resilient_parsing_swallows_failure():
    """Requirements: R1. With resilient parsing, the validation error is swallowed."""
    cli = _even_cli()
    ctx = cli.make_context("cli", ["--n", "3"], resilient_parsing=True)
    assert ctx.params.get("n") != 3
    with pytest.raises(click.BadParameter):
        cli.make_context("cli", ["--n", "3"])
