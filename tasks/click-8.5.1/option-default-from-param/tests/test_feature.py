import click
from click.testing import CliRunner


def _r1_cli(**out_kwargs):
    @click.command()
    @click.option("--output-dir", default_from_param="input_dir", **out_kwargs)
    @click.option("--input-dir", default=".")
    @click.pass_context
    def cli(ctx, output_dir, input_dir):
        click.echo(f"{input_dir} -> {output_dir}")
        click.echo(ctx.get_parameter_source("output_dir").name)

    return cli


def _make_log():
    def log(ctx, param, value):
        click.echo(f"processing {param.name}={value}")
        return value

    return log


def _make_repr_log():
    def log(ctx, param, value):
        click.echo(f"processing {param.name}={value!r}")
        return value

    return log


# R1


def test_r1_derived_from_given_and_default_value():
    """Requirements: R1. Option takes the processed value of the named parameter."""
    cli = _r1_cli()
    runner = CliRunner()
    result = runner.invoke(cli, ["--input-dir", "src"])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "src -> src\nDEFAULT\n"

    result = runner.invoke(cli, [])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == ". -> .\nDEFAULT\n"


def test_r1_named_param_declared_first():
    """Requirements: R1. Works regardless of which option is declared first."""

    @click.command()
    @click.option("--input-dir", default=".")
    @click.option("--output-dir", default_from_param="input_dir")
    @click.pass_context
    def cli(ctx, input_dir, output_dir):
        click.echo(f"{input_dir} -> {output_dir}")
        click.echo(ctx.get_parameter_source("output_dir").name)

    runner = CliRunner()
    result = runner.invoke(cli, ["--input-dir", "lib"])
    assert result.exit_code == 0
    assert result.output == "lib -> lib\nDEFAULT\n"
    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == ". -> .\nDEFAULT\n"


def test_r1_attribute_stored_and_info_dict_keys_unchanged():
    """Requirements: R1. The attribute stores the name; info dict keys do not change."""
    opt = click.Option(["--output-dir"], default_from_param="input_dir")
    assert opt.default_from_param == "input_dir"
    plain = click.Option(["--output-dir"])
    assert plain.default_from_param is None
    assert click.Option(["--x"], default_from_param="").default_from_param == ""

    ctx = click.Context(click.Command("cli"))
    assert set(opt.to_info_dict().keys()) == set(plain.to_info_dict().keys())
    assert opt.to_info_dict() == plain.to_info_dict()
    own = click.Option(["--o"], default="own", default_from_param="input_dir")
    assert own.get_default(ctx) == "own"


def test_r1_derived_value_preferred_over_own_default():
    """Requirements: R1, R2. Derived value sits before the option's own default."""
    cli = _r1_cli(default="own")
    runner = CliRunner()
    result = runner.invoke(cli, ["--input-dir", "src"])
    assert result.exit_code == 0
    assert result.output == "src -> src\nDEFAULT\n"
    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == ". -> .\nDEFAULT\n"


# R2


def test_r2_command_line_wins():
    """Requirements: R2. A command-line value beats the derived value."""
    cli = _r1_cli(envvar="OUT")
    result = CliRunner().invoke(cli, ["--input-dir", "src", "--output-dir", "build"])
    assert result.exit_code == 0
    assert result.output == "src -> build\nCOMMANDLINE\n"


def test_r2_environment_wins():
    """Requirements: R2. An environment variable beats the derived value."""
    cli = _r1_cli(envvar="OUT")
    result = CliRunner().invoke(cli, ["--input-dir", "src"], env={"OUT": "env"})
    assert result.exit_code == 0
    assert result.output == "src -> env\nENVIRONMENT\n"

    result = CliRunner().invoke(cli, ["--input-dir", "src"], env={"OUT": None})
    assert result.exit_code == 0
    assert result.output == "src -> src\nDEFAULT\n"


def test_r2_auto_envvar_prefix_wins():
    """Requirements: R2. Automatic environment variables beat the derived value."""
    cli = _r1_cli()
    result = CliRunner().invoke(
        cli,
        ["--input-dir", "src"],
        auto_envvar_prefix="APP",
        env={"APP_OUTPUT_DIR": "auto"},
    )
    assert result.exit_code == 0
    assert result.output == "src -> auto\nENVIRONMENT\n"


def test_r2_default_map_wins():
    """Requirements: R2. A default_map entry beats the derived value."""
    cli = _r1_cli(envvar="OUT")
    result = CliRunner().invoke(
        cli, ["--input-dir", "src"], default_map={"output_dir": "dm"}
    )
    assert result.exit_code == 0
    assert result.output == "src -> dm\nDEFAULT_MAP\n"

    # A default_map entry for another key does not interfere.
    result = CliRunner().invoke(
        cli, ["--input-dir", "src"], default_map={"other": "dm"}
    )
    assert result.exit_code == 0
    assert result.output == "src -> src\nDEFAULT\n"


def test_r2_default_map_none_value_wins():
    """Requirements: R2. A default_map key with value None still takes precedence."""
    cli = _r1_cli()
    result = CliRunner().invoke(
        cli, ["--input-dir", "src"], default_map={"output_dir": None}
    )
    assert result.exit_code == 0
    assert result.output == "src -> None\nDEFAULT_MAP\n"


# R3


def _r3_cli(input_kwargs=None, **out_kwargs):
    input_kwargs = input_kwargs or {}

    @click.command()
    @click.option("--input-dir", **input_kwargs)
    @click.option("--output-dir", default_from_param="input_dir", **out_kwargs)
    @click.pass_context
    def cli(ctx, input_dir, output_dir):
        click.echo(f"{input_dir!r} {output_dir!r}")
        click.echo(ctx.get_parameter_source("output_dir").name)

    return cli


def test_r3_fallback_to_own_default():
    """Requirements: R3. A None named value falls back to the option's own default."""
    result = CliRunner().invoke(_r3_cli(default="out"), [])
    assert result.exit_code == 0
    assert result.output == "None 'out'\nDEFAULT\n"

    result = CliRunner().invoke(_r3_cli(default="out"), ["--input-dir", "in"])
    assert result.exit_code == 0
    assert result.output == "'in' 'in'\nDEFAULT\n"


def test_r3_no_own_default_gives_none():
    """Requirements: R3. Without an own default the value is None."""
    result = CliRunner().invoke(_r3_cli(), [])
    assert result.exit_code == 0
    assert result.output == "None None\nDEFAULT\n"


def test_r3_fallback_when_named_default_is_explicit_none():
    """Requirements: R3. A named parameter with explicit default None triggers fallback."""
    result = CliRunner().invoke(_r3_cli({"default": None}, default="out"), [])
    assert result.exit_code == 0
    assert result.output == "None 'out'\nDEFAULT\n"


def test_r3_fallback_when_named_callback_returns_none():
    """Requirements: R3, R5. A final value of None after the callback triggers fallback."""

    def to_none(ctx, param, value):
        return None

    cli = _r3_cli({"callback": to_none, "default": "x"}, default="out")
    result = CliRunner().invoke(cli, ["--input-dir", "given"])
    assert result.exit_code == 0
    assert result.output == "None 'out'\nDEFAULT\n"


def test_r3_required_missing_error():
    """Requirements: R3. Required option with no fallback shows the usual error."""
    cli = _r3_cli(required=True)
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert "Error: Missing option '--output-dir'." in result.output
    assert result.output.splitlines()[-1] == "Error: Missing option '--output-dir'."

    # Derived value satisfies the required check.
    result = CliRunner().invoke(cli, ["--input-dir", "in"])
    assert result.exit_code == 0
    assert result.output == "'in' 'in'\nDEFAULT\n"

    # Own default fallback also satisfies it.
    result = CliRunner().invoke(_r3_cli(required=True, default="out"), [])
    assert result.exit_code == 0
    assert result.output == "None 'out'\nDEFAULT\n"


def test_r3_falsy_non_none_values_used_as_is():
    """Requirements: R3. Falsy values other than None are used, not the own default."""

    @click.command()
    @click.option("--quiet-log", is_flag=True, default=True, default_from_param="quiet")
    @click.option("--quiet", is_flag=True)
    def cli(quiet_log, quiet):
        click.echo(f"{quiet!r} {quiet_log!r}")

    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "False False\n"
    result = runner.invoke(cli, ["--quiet"])
    assert result.exit_code == 0
    assert result.output == "True True\n"

    result = runner.invoke(_r3_cli({"default": ""}, default="out"), [])
    assert result.exit_code == 0
    assert result.output == "'' ''\nDEFAULT\n"


# R4


def test_r4_named_processed_first_even_if_option_given():
    """Requirements: R4. Named parameter is processed before the option."""
    log = _make_log()

    @click.command()
    @click.option("--b", default_from_param="a", callback=log)
    @click.option("--a", callback=log)
    def cli(b, a):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--b", "x", "--a", "y"])
    assert result.exit_code == 0
    assert result.output == "processing a=y\nprocessing b=x\n"

    result = runner.invoke(cli, ["--a", "y", "--b", "x"])
    assert result.exit_code == 0
    assert result.output == "processing a=y\nprocessing b=x\n"

    result = runner.invoke(cli, ["--b", "x"])
    assert result.exit_code == 0
    assert result.output == "processing a=None\nprocessing b=x\n"


def test_r4_chain_processed_in_dependency_order():
    """Requirements: R4. Chains resolve in dependency order."""

    @click.command()
    @click.option("--c", default_from_param="b")
    @click.option("--b", default_from_param="a")
    @click.option("--a", default="1")
    def cli(c, b, a):
        click.echo(f"{a} {b} {c}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "1 1 1\n"

    result = CliRunner().invoke(cli, ["--b", "2"])
    assert result.exit_code == 0
    assert result.output == "1 2 2\n"


def test_r4_chain_callback_order():
    """Requirements: R4. Callbacks in a chain run in dependency order."""
    log = _make_log()

    @click.command()
    @click.option("--c", default_from_param="b", callback=log)
    @click.option("--b", default_from_param="a", callback=log)
    @click.option("--a", default="1", callback=log)
    def cli(c, b, a):
        pass

    result = CliRunner().invoke(cli, ["--c", "3"])
    assert result.exit_code == 0
    assert result.output == "processing a=1\nprocessing b=1\nprocessing c=3\n"


def test_r4_eager_option_waits_for_named_param():
    """Requirements: R4. Eagerness does not let the option run before its source."""
    log = _make_log()

    @click.command()
    @click.option("--b", default_from_param="a", callback=log, is_eager=True)
    @click.option("--a", callback=log)
    def cli(b, a):
        click.echo(f"{a} {b}")

    result = CliRunner().invoke(cli, ["--b", "x", "--a", "y"])
    assert result.exit_code == 0
    assert result.output == "processing a=y\nprocessing b=x\ny x\n"

    result = CliRunner().invoke(cli, ["--a", "y"])
    assert result.exit_code == 0
    assert result.output == "processing a=y\nprocessing b=y\ny y\n"


def test_r4_argument_as_named_param():
    """Requirements: R4, R5. An argument can be the named parameter."""
    log = _make_log()

    @click.command()
    @click.option("--b", default_from_param="a", callback=log)
    @click.argument("a", callback=log)
    def cli(b, a):
        click.echo(f"{a} {b}")

    result = CliRunner().invoke(cli, ["--b", "x", "v"])
    assert result.exit_code == 0
    assert result.output == "processing a=v\nprocessing b=x\nv x\n"

    result = CliRunner().invoke(cli, ["v"])
    assert result.exit_code == 0
    assert result.output == "processing a=v\nprocessing b=v\nv v\n"


def test_r4_commands_without_feature_keep_order():
    """Requirements: R4. Reordering applies to dependencies; plain commands unchanged."""
    log = _make_log()

    @click.command()
    @click.option("--b", default_from_param="a", callback=log)
    @click.option("--a", callback=log)
    def dep(b, a):
        pass

    result = CliRunner().invoke(dep, ["--b", "x", "--a", "y"])
    assert result.output == "processing a=y\nprocessing b=x\n"

    @click.command()
    @click.option("--b", callback=log)
    @click.option("--a", callback=log)
    def plain(b, a):
        pass

    result = CliRunner().invoke(plain, ["--b", "x", "--a", "y"])
    assert result.exit_code == 0
    assert result.output == "processing b=x\nprocessing a=y\n"


# R5


def test_r5_converted_with_own_type():
    """Requirements: R5. Derived value converted with the option's type."""

    @click.command()
    @click.option("--b", type=int, default_from_param="a")
    @click.option("--a")
    def cli(b, a):
        click.echo(f"{a!r} {b!r} {type(b).__name__}")

    result = CliRunner().invoke(cli, ["--a", "5"])
    assert result.exit_code == 0
    assert result.output == "'5' 5 int\n"


def test_r5_conversion_error_reported_against_option():
    """Requirements: R5. Conversion errors name the deriving option."""

    @click.command()
    @click.option("--b", type=int, default_from_param="a")
    @click.option("--a")
    def cli(b, a):
        click.echo("ran")

    result = CliRunner().invoke(cli, ["--a", "x"])
    assert result.exit_code == 2
    assert "ran" not in result.output
    assert result.output.splitlines()[-1] == (
        "Error: Invalid value for '--b': 'x' is not a valid integer."
    )


def test_r5_example_callbacks_see_converted_values():
    """Requirements: R5, R4. The option's callback receives the converted value."""
    log = _make_repr_log()

    @click.command()
    @click.option("--b", type=int, default_from_param="a", callback=log)
    @click.option("--a", callback=log)
    def cli(b, a):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--a", "5"])
    assert result.exit_code == 0
    assert result.output == "processing a='5'\nprocessing b=5\n"
    result = runner.invoke(cli, ["--a", "x"])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == (
        "Error: Invalid value for '--b': 'x' is not a valid integer."
    )


def test_r5_uses_value_after_named_callback():
    """Requirements: R5. The final processed value of the named parameter is used."""

    def upper(ctx, param, value):
        return value.upper() if value is not None else value

    @click.command()
    @click.option("--b", default_from_param="a")
    @click.option("--a", callback=upper)
    def cli(b, a):
        click.echo(f"{a} {b}")

    result = CliRunner().invoke(cli, ["--a", "hello"])
    assert result.exit_code == 0
    assert result.output == "HELLO HELLO\n"


def test_r5_uses_value_after_named_type_conversion():
    """Requirements: R5. The named parameter's type conversion happens first."""

    def double(ctx, param, value):
        return value * 2

    @click.command()
    @click.option("--b", type=int, default_from_param="a")
    @click.option("--a", type=int, callback=double, default=2)
    def cli(b, a):
        click.echo(f"{a!r} {b!r}")

    result = CliRunner().invoke(cli, ["--a", "4"])
    assert result.exit_code == 0
    assert result.output == "8 8\n"
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "4 4\n"


def test_r5_own_callback_transforms_derived_value():
    """Requirements: R5. The option's own callback processes the derived value."""

    def suffix(ctx, param, value):
        return f"{value}/out"

    @click.command()
    @click.option("--b", default_from_param="a", callback=suffix)
    @click.option("--a", default="in")
    def cli(b, a):
        click.echo(f"{a} {b}")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "in in/out\n"


# R6


def _unknown_message(name, value):
    return (
        f"Option {name!r} sets default_from_param={value!r}, but no parameter "
        f"named {value!r} exists on the command."
    )


def test_r6_unknown_name_raises_type_error():
    """Requirements: R6. Unknown name raises TypeError at parse time."""
    calls = []

    def record(ctx, param, value):
        calls.append(param.name)
        return value

    @click.command()
    @click.option("--output-dir", default_from_param="input")
    @click.option("--input-dir", callback=record, is_eager=True)
    def cli(output_dir, input_dir):
        click.echo("ran")

    result = CliRunner().invoke(cli, ["--input-dir", "x"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == (
        "Option 'output_dir' sets default_from_param='input', but no parameter "
        "named 'input' exists on the command."
    )
    assert calls == []
    assert "ran" not in result.output


def test_r6_unknown_name_with_help_only():
    """Requirements: R6. The error is raised even when only --help is passed."""

    @click.command()
    @click.option("--output-dir", default_from_param="input")
    @click.option("--input-dir")
    def cli(output_dir, input_dir):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _unknown_message("output_dir", "input")
    assert "Usage:" not in result.output


def test_r6_empty_string_and_flag_spelling():
    """Requirements: R6. Empty string and option flags are not parameter names."""

    @click.command()
    @click.option("--output-dir", default_from_param="")
    @click.option("--input-dir")
    def cli(output_dir, input_dir):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _unknown_message("output_dir", "")
    assert "default_from_param=''" in str(result.exception)
    assert "no parameter named ''" in str(result.exception)

    @click.command()
    @click.option("--output-dir", default_from_param="--input-dir")
    @click.option("--input-dir")
    def cli2(output_dir, input_dir):
        pass

    result = CliRunner().invoke(cli2, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == _unknown_message("output_dir", "--input-dir")


def test_r6_unexposed_params_are_unknown():
    """Requirements: R6. Parameters with expose_value=False, incl. help, are unknown."""

    @click.command()
    @click.option("--out", default_from_param="hidden")
    @click.option("--hidden", expose_value=False, default="h")
    def cli(out):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _unknown_message("out", "hidden")

    @click.command()
    @click.option("--out", default_from_param="help")
    def cli2(out):
        pass

    result = CliRunner().invoke(cli2, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _unknown_message("out", "help")


def test_r6_parent_group_param_is_unknown():
    """Requirements: R6. A name only on the parent group is unknown."""

    @click.group()
    @click.option("--input-dir", default=".")
    def grp(input_dir):
        pass

    # Construction of option and command must not raise.
    @grp.command()
    @click.option("--output-dir", default_from_param="input_dir")
    def sub(output_dir):
        click.echo("ran")

    result = CliRunner().invoke(grp, ["--input-dir", "x", "sub"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == _unknown_message("output_dir", "input_dir")
    assert "ran" not in result.output


# R7


def test_r7_self_reference():
    """Requirements: R7. Self-reference raises TypeError."""

    @click.command()
    @click.option("--a", default_from_param="a")
    def cli(a):
        click.echo("ran")

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == (
        "Circular default_from_param reference involving option 'a'."
    )
    assert "ran" not in result.output


def test_r7_two_option_cycle():
    """Requirements: R7. Longer cycles raise TypeError naming the first option."""
    calls = []

    def record(ctx, param, value):
        calls.append(param.name)
        return value

    @click.command()
    @click.option("--a", default_from_param="b")
    @click.option("--b", default_from_param="a")
    @click.option("--z", callback=record, is_eager=True)
    def cli(a, b, z):
        click.echo("ran")

    result = CliRunner().invoke(cli, ["--a", "1", "--b", "2", "--z", "3"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == (
        "Circular default_from_param reference involving option 'a'."
    )
    assert calls == []
    assert "ran" not in result.output


def test_r7_cycle_name_follows_param_order():
    """Requirements: R7. The reported option is the first in get_params order."""

    @click.command()
    @click.option("--b", default_from_param="a")
    @click.option("--a", default_from_param="b")
    def cli(b, a):
        pass

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == (
        "Circular default_from_param reference involving option 'b'."
    )

    @click.command()
    @click.option("--x", default_from_param="a")
    @click.option("--a", default_from_param="b")
    @click.option("--b", default_from_param="a")
    def cli2(x, a, b):
        pass

    result = CliRunner().invoke(cli2, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == (
        "Circular default_from_param reference involving option 'a'."
    )


def test_r7_cycle_with_help_only():
    """Requirements: R7. The cycle error is raised even with --help."""

    @click.command()
    @click.option("--a", default_from_param="a")
    def cli(a):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert isinstance(result.exception, TypeError)
    assert result.exit_code == 1
    assert str(result.exception) == (
        "Circular default_from_param reference involving option 'a'."
    )


# R8


def test_r8_prompt_rejected_at_construction():
    """Requirements: R8. Option with prompt and default_from_param raises TypeError."""
    try:
        click.Option(["--b"], prompt=True, default_from_param="a")
    except TypeError as e:
        assert str(e) == "'default_from_param' is not valid with 'prompt'."
    else:
        raise AssertionError("TypeError not raised")


def test_r8_prompt_rejected_via_decorator():
    """Requirements: R8. The decorator also rejects the combination immediately."""
    try:

        @click.command()
        @click.option("--b", prompt="Value", default_from_param="a")
        @click.option("--a")
        def cli(b, a):
            pass

    except TypeError as e:
        assert str(e) == "'default_from_param' is not valid with 'prompt'."
    else:
        raise AssertionError("TypeError not raised")


def test_r8_falsy_prompt_or_none_param_allowed():
    """Requirements: R8. Only a truthy prompt with a non-None name is rejected."""
    opt = click.Option(["--b"], prompt=False, default_from_param="a")
    assert opt.default_from_param == "a"
    opt = click.Option(["--b"], prompt=True, default_from_param=None)
    assert opt.default_from_param is None

    # Argument does not accept the keyword.
    try:
        click.Argument(["a"], default_from_param="b")
    except TypeError as e:
        assert "default_from_param" in str(e)
    else:
        raise AssertionError("TypeError not raised")
