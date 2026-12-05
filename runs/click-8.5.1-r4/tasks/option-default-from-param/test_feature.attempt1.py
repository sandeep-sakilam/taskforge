import pytest

import click
from click.core import ParameterSource
from click.testing import CliRunner


def _make_r1_cli(**out_kwargs):
    @click.command()
    @click.option("--output-dir", default_from_param="input_dir", **out_kwargs)
    @click.option("--input-dir", default=".")
    @click.pass_context
    def cli(ctx, output_dir, input_dir):
        click.echo(f"{input_dir} -> {output_dir}")
        click.echo(ctx.get_parameter_source("output_dir").name)

    return cli


def _log(ctx, param, value):
    click.echo(f"processing {param.name}={value}")
    return value


# R1


def test_basic_derived_from_command_line_value():
    """Requirements: R1. Derived value comes from the named param given on the CLI."""
    cli = _make_r1_cli()
    result = CliRunner().invoke(cli, ["--input-dir", "src"])
    assert result.exception is None, result.output
    assert result.exit_code == 0
    assert result.output == "src -> src\nDEFAULT\n"


def test_basic_derived_from_named_param_default():
    """Requirements: R1. Derived value comes from the named param's own default."""
    cli = _make_r1_cli()
    result = CliRunner().invoke(cli, [])
    assert result.exception is None, result.output
    assert result.exit_code == 0
    assert result.output == ". -> .\nDEFAULT\n"


def test_derived_from_named_param_default_map_value():
    """Requirements: R1, R2. Named param sourced from default_map still forwards
    its value, and the deriving option reports DEFAULT."""
    cli = _make_r1_cli()
    result = CliRunner().invoke(cli, [], default_map={"input_dir": "dmin"})
    assert result.exit_code == 0, result.output
    assert result.output == "dmin -> dmin\nDEFAULT\n"


def test_parameter_source_is_default_enum():
    """Requirements: R1. The parameter source is ParameterSource.DEFAULT."""
    seen = {}

    @click.command()
    @click.option("--output-dir", default_from_param="input_dir")
    @click.option("--input-dir", default=".")
    @click.pass_context
    def cli(ctx, output_dir, input_dir):
        seen["src"] = ctx.get_parameter_source("output_dir")
        seen["value"] = output_dir

    result = CliRunner().invoke(cli, ["--input-dir", "abc"])
    assert result.exit_code == 0, result.output
    assert seen["src"] is ParameterSource.DEFAULT
    assert seen["value"] == "abc"


# R2


def test_command_line_wins_over_derived():
    """Requirements: R2. Explicit command line value wins."""
    cli = _make_r1_cli(envvar="OUT")
    result = CliRunner().invoke(
        cli, ["--input-dir", "src", "--output-dir", "build"], env={"OUT": "env"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "src -> build\nCOMMANDLINE\n"


def test_envvar_wins_over_derived():
    """Requirements: R2. Environment variable wins over derived value."""
    cli = _make_r1_cli(envvar="OUT")
    result = CliRunner().invoke(cli, ["--input-dir", "src"], env={"OUT": "env"})
    assert result.exit_code == 0, result.output
    assert result.output == "src -> env\nENVIRONMENT\n"


def test_default_map_wins_over_derived():
    """Requirements: R2. default_map value for the option wins over derived."""
    cli = _make_r1_cli(envvar="OUT")
    result = CliRunner().invoke(
        cli, ["--input-dir", "src"], default_map={"output_dir": "dm"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "src -> dm\nDEFAULT_MAP\n"


def test_default_map_none_wins_over_derived():
    """Requirements: R2. default_map with the option's key set to None still wins."""
    cli = _make_r1_cli()
    result = CliRunner().invoke(
        cli, ["--input-dir", "src"], default_map={"output_dir": None}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "src -> None\nDEFAULT_MAP\n"


def test_auto_envvar_prefix_wins_over_derived():
    """Requirements: R2. auto_envvar_prefix environment value wins over derived."""
    cli = _make_r1_cli()
    result = CliRunner().invoke(
        cli,
        ["--input-dir", "src"],
        auto_envvar_prefix="APP",
        env={"APP_OUTPUT_DIR": "auto"},
    )
    assert result.exit_code == 0, result.output
    assert result.output == "src -> auto\nENVIRONMENT\n"


def test_derived_wins_over_own_default():
    """Requirements: R2, R3. Derived value is used before the option's own default."""
    cli = _make_r1_cli(default="own")
    result = CliRunner().invoke(cli, ["--input-dir", "src"])
    assert result.exit_code == 0, result.output
    assert result.output == "src -> src\nDEFAULT\n"


# R3


def test_fallback_to_own_default_when_named_is_none():
    """Requirements: R3. Named param None falls back to the option's default."""
    seen = {}

    @click.command()
    @click.option("--output-dir", default_from_param="input_dir", default="out")
    @click.option("--input-dir")
    @click.pass_context
    def cli(ctx, output_dir, input_dir):
        seen["out"] = output_dir
        seen["in"] = input_dir
        seen["src"] = ctx.get_parameter_source("output_dir")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert seen == {"out": "out", "in": None, "src": ParameterSource.DEFAULT}


def test_fallback_none_without_own_default():
    """Requirements: R3. Without own default the option value is None."""
    seen = {}

    @click.command()
    @click.option("--output-dir", default_from_param="input_dir")
    @click.option("--input-dir")
    def cli(output_dir, input_dir):
        seen["out"] = output_dir

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert seen["out"] is None

    result = CliRunner().invoke(cli, ["--input-dir", "z"])
    assert result.exit_code == 0, result.output
    assert seen["out"] == "z"


def test_fallback_example_output_declared_after():
    """Requirements: R3. Spec example with the deriving option declared last."""

    @click.command()
    @click.option("--input-dir")
    @click.option("--output-dir", default_from_param="input_dir", default="out")
    def cli(input_dir, output_dir):
        click.echo(f"{input_dir!r} {output_dir!r}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == "None 'out'\n"


def test_required_missing_when_fallback_missing():
    """Requirements: R3. Required option without any value shows usual error."""

    @click.command()
    @click.option("--output-dir", default_from_param="input_dir", required=True)
    @click.option("--input-dir")
    def cli(output_dir, input_dir):
        click.echo(f"ok {output_dir}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == "Error: Missing option '--output-dir'."

    result = CliRunner().invoke(cli, ["--input-dir", "src"])
    assert result.exit_code == 0, result.output
    assert result.output == "ok src\n"


def test_falsy_values_do_not_trigger_fallback():
    """Requirements: R3. Only None triggers fallback; False and 0 are forwarded."""
    seen = {}

    @click.command()
    @click.option("--quiet-log", is_flag=True, default_from_param="quiet")
    @click.option("--quiet", is_flag=True)
    @click.option("--n2", type=int, default_from_param="n", default=7)
    @click.option("--n", type=int, default=0)
    def cli(quiet_log, quiet, n2, n):
        seen.update(quiet_log=quiet_log, quiet=quiet, n2=n2, n=n)

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert seen["quiet_log"] is False
    assert seen["n2"] == 0

    result = CliRunner().invoke(cli, ["--quiet", "--n", "3"])
    assert result.exit_code == 0, result.output
    assert seen["quiet_log"] is True
    assert seen["n2"] == 3


def test_resilient_parsing_failed_named_value_falls_back():
    """Requirements: R3. In resilient parsing a failed named value counts as None."""

    @click.command()
    @click.option("--b", default_from_param="a", default="fb")
    @click.option("--a", type=int)
    def cli(b, a):
        pass

    ctx = cli.make_context("cli", ["--a", "x"], resilient_parsing=True)
    assert ctx.params["a"] is None
    assert ctx.params["b"] == "fb"


# R4


def test_named_processed_first_even_if_option_given():
    """Requirements: R4. Spec example: named param callback runs first."""

    @click.command()
    @click.option("--b", default_from_param="a", callback=_log)
    @click.option("--a", callback=_log)
    def cli(b, a):
        pass

    result = CliRunner().invoke(cli, ["--b", "x", "--a", "y"])
    assert result.exit_code == 0, result.output
    assert result.output == "processing a=y\nprocessing b=x\n"


def test_named_processed_first_when_option_is_eager():
    """Requirements: R4. is_eager on the deriving option does not reorder it first."""

    @click.command()
    @click.option("--b", default_from_param="a", callback=_log, is_eager=True)
    @click.option("--a", callback=_log)
    def cli(b, a):
        click.echo(f"b={b}")

    result = CliRunner().invoke(cli, ["--a", "y"])
    assert result.exit_code == 0, result.output
    assert result.output == "processing a=y\nprocessing b=y\nb=y\n"

    result = CliRunner().invoke(cli, ["--b", "x", "--a", "y"])
    assert result.exit_code == 0, result.output
    assert result.output == "processing a=y\nprocessing b=x\nb=x\n"


def test_chain_processed_in_dependency_order():
    """Requirements: R4. Chains c<-b<-a resolve and process in dependency order."""
    seen = {}

    @click.command()
    @click.option("--c", default_from_param="b", callback=_log)
    @click.option("--b", default_from_param="a", callback=_log)
    @click.option("--a", default="1", callback=_log)
    def cli(c, b, a):
        seen.update(a=a, b=b, c=c)

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert seen == {"a": "1", "b": "1", "c": "1"}
    assert result.output == "processing a=1\nprocessing b=1\nprocessing c=1\n"

    result = CliRunner().invoke(cli, ["--c", "9", "--b", "2"])
    assert result.exit_code == 0, result.output
    assert seen == {"a": "1", "b": "2", "c": "9"}
    assert result.output == "processing a=1\nprocessing b=2\nprocessing c=9\n"


def test_argument_as_named_param():
    """Requirements: R4, R5. An Argument may be named and is processed first."""

    @click.command()
    @click.option("--out", default_from_param="src", callback=_log)
    @click.argument("src", callback=_log)
    def cli(out, src):
        click.echo(f"{src} {out}")

    result = CliRunner().invoke(cli, ["--out", "o", "s"])
    assert result.exit_code == 0, result.output
    assert result.output == "processing src=s\nprocessing out=o\ns o\n"

    result = CliRunner().invoke(cli, ["s"])
    assert result.exit_code == 0, result.output
    assert result.output == "processing src=s\nprocessing out=s\ns s\n"


def test_feature_switch_named_params():
    """Requirements: R4. All params sharing the named slot are processed first and
    the winning value is used."""
    seen = {}

    @click.command()
    @click.option("--style", default_from_param="mode")
    @click.option("--fast", "mode", flag_value="fast")
    @click.option("--slow", "mode", flag_value="slow")
    def cli(style, mode):
        seen.update(style=style, mode=mode)

    result = CliRunner().invoke(cli, ["--slow"])
    assert result.exit_code == 0, result.output
    assert seen == {"style": "slow", "mode": "slow"}

    result = CliRunner().invoke(cli, ["--fast"])
    assert result.exit_code == 0, result.output
    assert seen == {"style": "fast", "mode": "fast"}


def test_order_unchanged_without_feature_and_dependency_respected_with_it():
    """Requirements: R4. Commands without the feature keep eager-first then
    invocation order; with the feature the named param precedes the option."""

    @click.command()
    @click.option("--b", callback=_log)
    @click.option("--a", callback=_log)
    @click.option("--x", callback=_log)
    @click.option("--e", callback=_log, is_eager=True)
    def plain(b, a, x, e):
        pass

    result = CliRunner().invoke(plain, ["--x", "1", "--b", "4", "--a", "2", "--e", "3"])
    assert result.exit_code == 0, result.output
    assert result.output == (
        "processing e=3\nprocessing x=1\nprocessing b=4\nprocessing a=2\n"
    )

    @click.command()
    @click.option("--b", default_from_param="a", callback=_log)
    @click.option("--a", callback=_log)
    @click.option("--x", callback=_log)
    @click.option("--e", callback=_log, is_eager=True)
    def cli(b, a, x, e):
        pass

    result = CliRunner().invoke(cli, ["--x", "1", "--b", "4", "--a", "2", "--e", "3"])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert sorted(lines) == sorted(
        ["processing e=3", "processing x=1", "processing b=4", "processing a=2"]
    )
    assert lines.index("processing a=2") < lines.index("processing b=4")


# R5


def test_derived_value_converted_with_own_type():
    """Requirements: R5. Derived value converted with the option's type."""
    seen = {}

    @click.command()
    @click.option("--b", type=int, default_from_param="a")
    @click.option("--a")
    def cli(b, a):
        seen.update(a=a, b=b)

    result = CliRunner().invoke(cli, ["--a", "5"])
    assert result.exit_code == 0, result.output
    assert seen["a"] == "5"
    assert seen["b"] == 5
    assert type(seen["b"]) is int


def test_derived_conversion_error_reported_on_option():
    """Requirements: R5. Conversion errors are reported against the deriving option."""

    @click.command()
    @click.option("--b", type=int, default_from_param="a")
    @click.option("--a")
    def cli(b, a):
        pass

    result = CliRunner().invoke(cli, ["--a", "x"])
    assert result.exit_code == 2
    assert (
        result.output.splitlines()[-1]
        == "Error: Invalid value for '--b': 'x' is not a valid integer."
    )


def test_example_callbacks_with_type():
    """Requirements: R4, R5. Spec example with repr logging."""

    def log(ctx, param, value):
        click.echo(f"processing {param.name}={value!r}")
        return value

    @click.command()
    @click.option("--b", type=int, default_from_param="a", callback=log)
    @click.option("--a", callback=log)
    def cli(b, a):
        pass

    result = CliRunner().invoke(cli, ["--a", "5"])
    assert result.exit_code == 0, result.output
    assert result.output == "processing a='5'\nprocessing b=5\n"


def test_named_value_is_after_named_callback():
    """Requirements: R5. The forwarded value is the named param's final value
    after its callback, then passed through the option's own callback."""
    seen = {}

    def upper(ctx, param, value):
        return value.upper() if value is not None else value

    def suffix(ctx, param, value):
        return f"{value}!"

    @click.command()
    @click.option("--b", default_from_param="a", callback=suffix)
    @click.option("--a", callback=upper)
    def cli(b, a):
        seen.update(a=a, b=b)

    result = CliRunner().invoke(cli, ["--a", "abc"])
    assert result.exit_code == 0, result.output
    assert seen == {"a": "ABC", "b": "ABC!"}


# R6


_UNKNOWN_MSG = (
    "Option 'output_dir' sets default_from_param='input', but no parameter"
    " named 'input' exists on the command."
)


def test_unknown_name_raises_type_error_at_parse_time():
    """Requirements: R6. Unknown name raises TypeError when invoked."""

    @click.command()
    @click.option("--output-dir", default_from_param="input")
    @click.option("--input-dir")
    def cli(output_dir, input_dir):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _UNKNOWN_MSG

    with pytest.raises(TypeError) as exc_info:
        cli.make_context("cli", [])
    assert str(exc_info.value) == _UNKNOWN_MSG


def test_unknown_name_raised_even_with_help_and_before_processing():
    """Requirements: R6. Raised even with --help, before any parameter callback."""

    @click.command()
    @click.option("--output-dir", default_from_param="input")
    @click.option("--input-dir", callback=_log, is_eager=True)
    def cli(output_dir, input_dir):
        click.echo("ran")

    result = CliRunner().invoke(cli, ["--help"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _UNKNOWN_MSG
    assert "processing" not in result.output
    assert "Usage:" not in result.output

    result = CliRunner().invoke(cli, ["--input-dir", "q"])
    assert isinstance(result.exception, TypeError)
    assert "processing" not in result.output
    assert "ran" not in result.output


def test_empty_string_name_is_unknown():
    """Requirements: R6. Empty string matches no parameter."""
    opt = click.Option(["--output-dir"], default_from_param="")
    assert opt.default_from_param == ""
    cli = click.Command("cli", params=[opt, click.Option(["--input-dir"])])

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == (
        "Option 'output_dir' sets default_from_param='', but no parameter"
        " named '' exists on the command."
    )


def test_unexposed_named_param_is_unknown():
    """Requirements: R6. expose_value=False params, including help, are unknown."""

    @click.command()
    @click.option("--output-dir", default_from_param="input")
    @click.option("--input", expose_value=False)
    def cli(output_dir):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _UNKNOWN_MSG

    @click.command()
    @click.option("--output-dir", default_from_param="help")
    def cli2(output_dir):
        pass

    result = CliRunner().invoke(cli2, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == (
        "Option 'output_dir' sets default_from_param='help', but no parameter"
        " named 'help' exists on the command."
    )


def test_name_only_on_parent_group_is_unknown():
    """Requirements: R6. Parameters of a parent group are not considered."""

    @click.group()
    @click.option("--input", default="x")
    def grp(input):
        pass

    @grp.command()
    @click.option("--output-dir", default_from_param="input")
    def sub(output_dir):
        click.echo(f"sub {output_dir}")

    result = CliRunner().invoke(grp, ["--input", "y", "sub"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _UNKNOWN_MSG
    assert "sub" not in result.output


# R7


def test_self_reference_raises():
    """Requirements: R7. Self reference is circular."""

    @click.command()
    @click.option("--a", default_from_param="a")
    def cli(a):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert (
        str(result.exception)
        == "Circular default_from_param reference involving option 'a'."
    )


def test_two_cycle_reports_first_in_param_order():
    """Requirements: R7. Longer cycle names the first option in get_params order."""

    @click.command()
    @click.option("--a", default_from_param="b", callback=_log)
    @click.option("--b", default_from_param="a", callback=_log)
    def cli(a, b):
        pass

    result = CliRunner().invoke(cli, ["--a", "1", "--help"])
    assert isinstance(result.exception, TypeError)
    assert (
        str(result.exception)
        == "Circular default_from_param reference involving option 'a'."
    )
    assert "processing" not in result.output

    @click.command()
    @click.option("--b", default_from_param="a")
    @click.option("--a", default_from_param="b")
    def cli2(b, a):
        pass

    with pytest.raises(TypeError) as exc_info:
        cli2.make_context("cli2", [])
    assert (
        str(exc_info.value)
        == "Circular default_from_param reference involving option 'b'."
    )


def test_cycle_reported_member_not_dependent():
    """Requirements: R7. An option depending on a cycle but not in it is not named;
    the first cycle member in parameter order is."""

    @click.command()
    @click.option("--x", default_from_param="a")
    @click.option("--b", default_from_param="a")
    @click.option("--a", default_from_param="b")
    def cli(x, b, a):
        pass

    with pytest.raises(TypeError) as exc_info:
        cli.make_context("cli", [])
    assert (
        str(exc_info.value)
        == "Circular default_from_param reference involving option 'b'."
    )


def test_three_cycle_raises():
    """Requirements: R7. Three-element cycle is detected."""

    @click.command()
    @click.option("--c", default_from_param="a")
    @click.option("--a", default_from_param="b")
    @click.option("--b", default_from_param="c")
    def cli(c, a, b):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert (
        str(result.exception)
        == "Circular default_from_param reference involving option 'c'."
    )


# R8


def test_prompt_with_default_from_param_rejected():
    """Requirements: R8. Constructor rejects prompt combined with default_from_param."""
    with pytest.raises(TypeError) as exc_info:
        click.Option(["--b"], prompt=True, default_from_param="a")
    assert str(exc_info.value) == "'default_from_param' is not valid with 'prompt'."

    with pytest.raises(TypeError) as exc_info:
        click.Option(["--b"], prompt="Enter b", default_from_param="a")
    assert str(exc_info.value) == "'default_from_param' is not valid with 'prompt'."


def test_prompt_rejected_through_decorator():
    """Requirements: R8. The decorator raises straight away."""
    with pytest.raises(TypeError) as exc_info:

        @click.command()
        @click.option("--b", prompt=True, default_from_param="")
        def cli(b):
            pass

    assert str(exc_info.value) == "'default_from_param' is not valid with 'prompt'."


def test_attribute_and_valid_combinations():
    """Requirements: R8, R6. The attribute stores the value; no prompt, or None,
    does not raise; unknown names do not raise at construction."""
    opt = click.Option(["--b"], default_from_param="a")
    assert opt.default_from_param == "a"
    assert click.Option(["--b"]).default_from_param is None
    assert click.Option(["--b"], prompt=True).default_from_param is None
    opt = click.Option(["--b"], prompt=False, default_from_param="nope")
    assert opt.default_from_param == "nope"
    click.Command("cli", params=[opt])
    with pytest.raises(TypeError):
        click.Argument(["x"], default_from_param="a")


# Compatibility


def test_help_get_default_and_info_dict_unchanged():
    """Requirements: R1, R3. Help, get_default and to_info_dict are unaffected."""

    def make(with_feature):
        kw = {"default_from_param": "input_dir"} if with_feature else {}

        @click.command()
        @click.option("--output-dir", show_default=True, help="Out.", **kw)
        @click.option("--other", default="o", show_default=True, help="Ot.", **kw)
        @click.option("--input-dir", default=".", show_default=True, help="In.")
        def cli(output_dir, other, input_dir):
            pass

        return cli

    with_f = make(True)
    without = make(False)
    runner = CliRunner()
    r1 = runner.invoke(with_f, ["--help"])
    r2 = runner.invoke(without, ["--help"])
    assert r1.exit_code == 0, r1.output
    assert r1.output == r2.output

    ctx_with = click.Context(with_f)
    ctx_without = click.Context(without)
    assert with_f.params[1].get_default(ctx_with) == "o"
    assert with_f.params[0].get_default(ctx_with) == without.params[0].get_default(
        ctx_without
    )
    assert with_f.params[1].to_info_dict() == without.params[1].to_info_dict()
    assert with_f.params[0].to_info_dict() == without.params[0].to_info_dict()
