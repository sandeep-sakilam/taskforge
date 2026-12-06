import pytest

import click
from click.testing import CliRunner

CALC_ADD_NO_SUCH_5 = (
    "Usage: calc add [OPTIONS] A B\n"
    "Try 'calc add --help' for help.\n"
    "\n"
    "Error: No such option '-5'.\n"
)


def _make_calc(group_settings=None, add_settings=None):
    group_kwargs = {}
    if group_settings is not None:
        group_kwargs["context_settings"] = group_settings

    @click.group(**group_kwargs)
    def calc():
        pass

    add_kwargs = {}
    if add_settings is not None:
        add_kwargs["context_settings"] = add_settings

    @calc.command(**add_kwargs)
    @click.argument("a", type=int)
    @click.argument("b", type=int)
    def add(a, b):
        click.echo(a + b)

    return calc


def _str_cmd(**settings):
    @click.command(context_settings={"allow_negative_numbers": True, **settings})
    @click.argument("x")
    def cli(x):
        click.echo(f"x={x}")

    return cli


# R1


def test_group_add_negative_first():
    """Requirements: R1."""
    calc = _make_calc({"allow_negative_numbers": True})
    result = CliRunner().invoke(calc, ["add", "-5", "3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-2\n"


def test_group_add_negative_second():
    """Requirements: R1."""
    calc = _make_calc({"allow_negative_numbers": True})
    result = CliRunner().invoke(calc, ["add", "3", "-5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-2\n"


def test_group_add_double_dash_still_works():
    """Requirements: R1."""
    calc = _make_calc({"allow_negative_numbers": True})
    result = CliRunner().invoke(calc, ["add", "--", "-5", "3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-2\n"
    result = CliRunner().invoke(calc, ["add", "-5", "--", "3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-2\n"


def test_group_add_both_negative():
    """Requirements: R1, R3."""
    calc = _make_calc({"allow_negative_numbers": True})
    result = CliRunner().invoke(calc, ["add", "-10", "-007"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-17\n"


# R2


def test_default_unchanged_and_explicit_false():
    """Requirements: R2."""
    runner = CliRunner()
    result = runner.invoke(_make_calc(), ["add", "-5", "3"])
    assert result.exit_code == 2
    assert result.stderr == CALC_ADD_NO_SUCH_5

    result = runner.invoke(
        _make_calc({"allow_negative_numbers": False}), ["add", "-5", "3"]
    )
    assert result.exit_code == 2
    assert result.stderr == CALC_ADD_NO_SUCH_5


def test_explicit_false_on_command():
    """Requirements: R2."""

    @click.command(context_settings={"allow_negative_numbers": False})
    @click.argument("x", type=int)
    def cli(x):
        click.echo(x)

    result = CliRunner().invoke(cli, ["-5"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: No such option '-5'.\n")
    result = CliRunner().invoke(cli, ["--", "-5"])
    assert result.exit_code == 0
    assert result.stdout == "-5\n"


def test_explicit_none_setting_is_default():
    """Requirements: R2, R6."""
    calc = _make_calc({"allow_negative_numbers": None})
    result = CliRunner().invoke(calc, ["add", "-5", "3"])
    assert result.exit_code == 2
    assert result.stderr == CALC_ADD_NO_SUCH_5
    ctx = click.Context(click.Command("x"), allow_negative_numbers=None)
    assert ctx.allow_negative_numbers is False


# R3


@pytest.mark.parametrize("token", ["-0", "-007", "-5", "-2.5", "-123456789", "-0.0"])
def test_matching_tokens_are_positional(token):
    """Requirements: R3."""
    result = CliRunner().invoke(_str_cmd(), [token])
    assert result.exit_code == 0, result.output
    assert result.stdout == f"x={token}\n"


def test_float_argument_and_scientific_rejected():
    """Requirements: R3."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.argument("x", type=float)
    def cli(x):
        click.echo(x)

    runner = CliRunner()
    result = runner.invoke(cli, ["-2.5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-2.5\n"

    result = runner.invoke(cli, ["-1e3"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: No such option '-1'.\n")


@pytest.mark.parametrize(
    ("token", "bad"),
    [
        ("-1e3", "-1"),
        ("-.5", "-."),
        ("-5.", "-5"),
        ("-inf", "-i"),
        ("-nan", "-n"),
        ("-5=3", "-5"),
        ("-1,000", "-1"),
        ("-0x1F", "-0"),
        ("--5", "--5"),
        ("-5.5.5", "-5"),
    ],
)
def test_non_matching_tokens_use_option_parsing(token, bad):
    """Requirements: R3."""
    runner = CliRunner()
    result = runner.invoke(_str_cmd(), [token])
    assert result.exit_code == 2
    assert result.stderr.endswith(f"Error: No such option '{bad}'.\n")
    # A matching token still works in the same command.
    result = runner.invoke(_str_cmd(), ["-5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "x=-5\n"


@pytest.mark.parametrize(
    "token", ["-\u0663", "-\uff15", "-\u00b2", "-1\u0663", "-1.\u0663"]
)
def test_non_ascii_digits_do_not_match(token):
    """Requirements: R3."""
    runner = CliRunner()
    result = runner.invoke(_str_cmd(), [token])
    assert result.exit_code == 2
    assert "No such option" in result.stderr
    result = runner.invoke(_str_cmd(), ["-15"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "x=-15\n"


def test_bare_dash_and_double_dash():
    """Requirements: R3."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("--verbose", is_flag=True)
    @click.argument("items", nargs=-1)
    def cli(verbose, items):
        click.echo(f"{verbose} {items}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-", "-5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False ('-', '-5')\n"
    result = runner.invoke(cli, ["-5", "--", "--verbose", "-x"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False ('-5', '--verbose', '-x')\n"


# R4


def test_numeric_flag_option_and_positional():
    """Requirements: R4."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("-1", "one", is_flag=True)
    @click.argument("nums", nargs=-1, type=int)
    def cli(one, nums):
        click.echo(f"{one} {nums}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-1", "-2"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "True (-2,)\n"

    result = runner.invoke(cli, ["-2", "-3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False (-2, -3)\n"

    result = runner.invoke(cli, ["-12"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: No such option '-2'.\n")


def test_numeric_option_prefix_of_float_token():
    """Requirements: R4."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("-1", "one", is_flag=True)
    @click.argument("nums", nargs=-1, type=float)
    def cli(one, nums):
        click.echo(f"{one} {nums}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-1.5"])
    assert result.exit_code == 2
    assert "No such option" in result.stderr
    result = runner.invoke(cli, ["-2.5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False (-2.5,)\n"


def test_numeric_option_alias():
    """Requirements: R4."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("--five", "-5", "five", is_flag=True)
    @click.argument("nums", nargs=-1, type=int)
    def cli(five, nums):
        click.echo(f"{five} {nums}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-5", "-6"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "True (-6,)\n"

    result = runner.invoke(cli, ["-6"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False (-6,)\n"

    result = runner.invoke(cli, ["-56"])
    assert result.exit_code == 2
    assert result.stderr.endswith("Error: No such option '-6'.\n")


def test_numeric_secondary_name():
    """Requirements: R4."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("--up/-2", "up", default=True)
    @click.argument("nums", nargs=-1, type=int)
    def cli(up, nums):
        click.echo(f"{up} {nums}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-2", "-3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False (-3,)\n"

    result = runner.invoke(cli, ["-3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "True (-3,)\n"


def test_numeric_multichar_option_prefix_is_string_comparison():
    """Requirements: R4."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("-12", "twelve", is_flag=True)
    @click.argument("nums", nargs=-1, type=int)
    def cli(twelve, nums):
        click.echo(f"{twelve} {nums}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-12", "-1"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "True (-1,)\n"

    result = runner.invoke(cli, ["-123"])
    assert result.exit_code == 2
    assert "No such option" in result.stderr


def test_parent_numeric_option_does_not_affect_subcommand():
    """Requirements: R4, R6."""

    @click.group(context_settings={"allow_negative_numbers": True})
    @click.option("-1", "one", is_flag=True)
    def calc(one):
        click.echo(f"one={one}")

    @calc.command()
    @click.argument("a", type=int)
    @click.argument("b", type=int)
    def add(a, b):
        click.echo(a + b)

    runner = CliRunner()
    result = runner.invoke(calc, ["-1", "add", "-1", "3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "one=True\n2\n"


# R5


def test_scale_with_variadic_floats():
    """Requirements: R5."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("--scale", type=float, default=1.0)
    @click.argument("values", nargs=-1, type=float)
    def total(scale, values):
        click.echo(sum(values) * scale)

    runner = CliRunner()
    result = runner.invoke(total, ["-1", "--scale", "2", "-2.5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-7.0\n"

    # A negative number as an option value is consumed as the value.
    result = runner.invoke(total, ["--scale", "-2", "-1", "3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-4.0\n"


def test_optional_value_option_not_consuming_negative():
    """Requirements: R5."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.option("--name", is_flag=False, flag_value="dflt", default="none")
    @click.argument("nums", nargs=-1, type=int)
    def cli(name, nums):
        click.echo(f"{name} {nums}")

    runner = CliRunner()
    result = runner.invoke(cli, ["--name", "-5", "-6"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "dflt (-5, -6)\n"


def test_no_interspersed_args():
    """Requirements: R5."""

    @click.command(
        context_settings={
            "allow_negative_numbers": True,
            "allow_interspersed_args": False,
        }
    )
    @click.option("--verbose", is_flag=True)
    @click.argument("items", nargs=-1)
    def cli(verbose, items):
        click.echo(f"{verbose} {items}")

    runner = CliRunner()
    result = runner.invoke(cli, ["-5", "--verbose"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "False ('-5', '--verbose')\n"
    result = runner.invoke(cli, ["--verbose", "-5"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "True ('-5',)\n"


def test_ignore_unknown_options_with_setting():
    """Requirements: R5."""

    @click.command(
        context_settings={
            "allow_negative_numbers": True,
            "ignore_unknown_options": True,
        }
    )
    @click.argument("a", type=int)
    @click.argument("b", type=int)
    def cli(a, b):
        click.echo(f"{a} {b}")

    result = CliRunner().invoke(cli, ["-5", "-6"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-5 -6\n"


def test_type_validation_after_parsing():
    """Requirements: R5."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.argument("a", type=click.IntRange(min=0))
    def ranged(a):
        click.echo(a)

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.argument("a", type=int)
    def plain(a):
        click.echo(a)

    runner = CliRunner()
    result = runner.invoke(ranged, ["-5"])
    assert result.exit_code == 2
    assert "Invalid value for 'A'" in result.stderr
    assert "No such option" not in result.stderr

    result = runner.invoke(plain, ["-2.5"])
    assert result.exit_code == 2
    assert "is not a valid integer" in result.stderr


def test_extra_args():
    """Requirements: R5."""

    @click.command(context_settings={"allow_negative_numbers": True})
    @click.argument("a", type=int)
    def strict(a):
        click.echo(a)

    @click.command(
        context_settings={"allow_negative_numbers": True, "allow_extra_args": True}
    )
    @click.argument("a", type=int)
    @click.pass_context
    def loose(ctx, a):
        click.echo(f"{a} {ctx.args}")

    runner = CliRunner()
    result = runner.invoke(strict, ["-5", "-7"])
    assert result.exit_code == 2
    assert "Got unexpected extra argument (-7)" in result.stderr

    result = runner.invoke(loose, ["-5", "-7"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-5 ['-7']\n"


# R6


def test_context_attribute_defaults_and_inheritance():
    """Requirements: R6."""
    cmd = click.Command("cmd")
    sub = click.Command("sub")
    assert click.Context(cmd).allow_negative_numbers is False
    assert click.Context(cmd, allow_negative_numbers=True).allow_negative_numbers is True
    parent = click.Context(cmd, allow_negative_numbers=True)
    assert click.Context(sub, parent=parent).allow_negative_numbers is True
    parent_false = click.Context(cmd)
    assert click.Context(sub, parent=parent_false).allow_negative_numbers is False


def test_context_explicit_override_of_parent():
    """Requirements: R6."""
    cmd = click.Command("cmd")
    sub = click.Command("sub")
    parent = click.Context(cmd, allow_negative_numbers=True)
    child = click.Context(sub, parent=parent, allow_negative_numbers=False)
    assert child.allow_negative_numbers is False
    parent = click.Context(cmd, allow_negative_numbers=False)
    child = click.Context(sub, parent=parent, allow_negative_numbers=True)
    assert child.allow_negative_numbers is True
    grandchild = click.Context(cmd, parent=child)
    assert grandchild.allow_negative_numbers is True


def test_context_param_is_keyword_after_show_default():
    """Requirements: R6."""
    import inspect

    params = inspect.signature(click.Context.__init__).parameters
    names = list(params)
    assert names[-1] == "allow_negative_numbers"
    assert names[-2] == "show_default"
    assert params["allow_negative_numbers"].default is None


def test_subcommand_opts_out():
    """Requirements: R6."""
    calc = _make_calc(
        {"allow_negative_numbers": True}, {"allow_negative_numbers": False}
    )
    result = CliRunner().invoke(calc, ["add", "-5", "3"])
    assert result.exit_code == 2
    assert result.stderr == CALC_ADD_NO_SUCH_5


def test_subcommand_opts_in_under_default_group():
    """Requirements: R6."""
    calc = _make_calc(None, {"allow_negative_numbers": True})
    result = CliRunner().invoke(calc, ["add", "-5", "3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "-2\n"


def test_subcommand_context_inherits_value():
    """Requirements: R6."""
    seen = {}

    @click.group(context_settings={"allow_negative_numbers": True})
    def cli():
        pass

    @cli.command()
    @click.pass_context
    def sub(ctx):
        seen["value"] = ctx.allow_negative_numbers
        seen["parent"] = ctx.parent.allow_negative_numbers

    result = CliRunner().invoke(cli, ["sub"])
    assert result.exit_code == 0, result.output
    assert seen == {"value": True, "parent": True}


def test_to_info_dict_unchanged():
    """Requirements: R6."""
    cmd = click.Command("cmd")
    ctx = click.Context(cmd, allow_negative_numbers=True)
    assert ctx.allow_negative_numbers is True
    assert set(ctx.to_info_dict()) == {
        "command",
        "info_name",
        "allow_extra_args",
        "allow_interspersed_args",
        "ignore_unknown_options",
        "auto_envvar_prefix",
    }


# R7


def test_group_negative_number_as_command_name():
    """Requirements: R7."""
    calc = _make_calc({"allow_negative_numbers": True})
    result = CliRunner().invoke(calc, ["-5"])
    assert result.exit_code == 2
    assert result.stderr == (
        "Usage: calc [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'calc --help' for help.\n"
        "\n"
        "Error: No such command '-5'.\n"
    )


def test_group_negative_command_name_resolves():
    """Requirements: R7."""

    @click.group(context_settings={"allow_negative_numbers": True})
    def cli():
        pass

    @cli.command("-1")
    def minus_one():
        click.echo("minus one")

    result = CliRunner().invoke(cli, ["-1"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "minus one\n"


def test_group_numeric_option_still_option():
    """Requirements: R7, R4."""

    @click.group(context_settings={"allow_negative_numbers": True})
    @click.option("-5", "five", is_flag=True)
    def cli(five):
        click.echo(f"five={five}")

    @cli.command()
    @click.argument("n", type=int)
    def show(n):
        click.echo(n)

    result = CliRunner().invoke(cli, ["-5", "show", "-3"])
    assert result.exit_code == 0, result.output
    assert result.stdout == "five=True\n-3\n"
