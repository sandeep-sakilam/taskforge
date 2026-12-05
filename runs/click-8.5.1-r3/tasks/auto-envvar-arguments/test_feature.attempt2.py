import os

import click
from click.testing import CliRunner

ON = {"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True}

MISSING_SRC = (
    "Usage: copy [OPTIONS] SRC\n"
    "Try 'copy --help' for help.\n"
    "\n"
    "Error: Missing argument 'SRC'.\n"
)


def _copy_cmd(settings=None, **arg_kwargs):
    @click.command(context_settings=dict(ON if settings is None else settings))
    @click.argument("src", **arg_kwargs)
    @click.pass_context
    def copy(ctx, src):
        click.echo(f"{src} {ctx.get_parameter_source('src').name}")

    return copy


def test_single_argument_from_auto_envvar():
    """Requirements: R1."""
    result = CliRunner().invoke(_copy_cmd(), [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "a.txt ENVIRONMENT\n"


def test_example_single_and_variadic():
    """Requirements: R1, R3."""

    @click.command(context_settings=dict(ON))
    @click.argument("src")
    @click.argument("dst", nargs=-1)
    @click.pass_context
    def copy(ctx, src, dst):
        source = ctx.get_parameter_source("src").name
        click.echo(f"src={src} dst={','.join(dst)} source={source}")

    result = CliRunner().invoke(
        copy, [], env={"MYTOOL_SRC": "a.txt", "MYTOOL_DST": "b c"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "src=a.txt dst=b,c source=ENVIRONMENT\n"


def test_settings_via_invoke_extra():
    """Requirements: R1, R8. The setting can be passed through invoke/main extra."""

    @click.command()
    @click.argument("src")
    @click.pass_context
    def copy(ctx, src):
        click.echo(f"{src} {ctx.get_parameter_source('src').name}")

    result = CliRunner().invoke(
        copy,
        [],
        env={"MYTOOL_SRC": "a.txt"},
        auto_envvar_prefix="MYTOOL",
        auto_envvar_arguments=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "a.txt ENVIRONMENT\n"


def test_make_context_extra():
    """Requirements: R1, R8."""

    @click.command()
    @click.argument("src")
    def copy(src):
        pass

    ctx = copy.make_context(
        "copy",
        [],
        auto_envvar_prefix="MYTOOL",
        auto_envvar_arguments=True,
    )
    assert ctx.auto_envvar_arguments is True
    old = os.environ.get("MYTOOL_SRC")
    os.environ["MYTOOL_SRC"] = "zz"
    try:
        ctx = copy.make_context(
            "copy", [], auto_envvar_prefix="MYTOOL", auto_envvar_arguments=True
        )
    finally:
        if old is None:
            del os.environ["MYTOOL_SRC"]
        else:
            os.environ["MYTOOL_SRC"] = old
    assert ctx.params["src"] == "zz"
    assert ctx.get_parameter_source("src") is click.core.ParameterSource.ENVIRONMENT


def test_hyphenated_argument_name():
    """Requirements: R2."""

    @click.command(context_settings=dict(ON))
    @click.argument("src-dir")
    def copy(src_dir):
        click.echo(f"dir={src_dir}")

    result = CliRunner().invoke(
        copy, [], env={"MYTOOL_SRC_DIR": "here", "MYTOOL_SRC-DIR": "wrong"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "dir=here\n"


def test_hyphenated_prefix():
    """Requirements: R2. Prefix hyphens become underscores."""
    cmd = _copy_cmd({"auto_envvar_prefix": "my-tool", "auto_envvar_arguments": True})
    result = CliRunner().invoke(cmd, [], env={"MY_TOOL_SRC": "v"})
    assert result.exit_code == 0, result.output
    assert result.output == "v ENVIRONMENT\n"


def test_subcommand_inherits_setting():
    """Requirements: R2, R8."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command()
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    result = CliRunner().invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "x"})
    assert result.exit_code == 0, result.output
    assert result.output == "sync x\n"


def test_subcommand_does_not_read_unextended_name():
    """Requirements: R2. The subcommand uses its own extended prefix."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command()
    @click.argument("src", default="dflt")
    def sync(src):
        click.echo(f"sync {src}")

    result = CliRunner().invoke(
        cli, ["sync"], env={"MYTOOL_SRC": "wrong", "MYTOOL_SYNC_SRC": None}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "sync dflt\n"


def test_group_argument_and_subcommand_argument():
    """Requirements: R2."""

    @click.group(context_settings=dict(ON))
    @click.argument("root")
    def cli(root):
        click.echo(f"root {root}")

    @cli.command()
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    result = CliRunner().invoke(
        cli,
        ["r", "sync"],
        env={"MYTOOL_SYNC_SRC": "x"},
    )
    assert result.exit_code == 0, result.output
    assert result.output == "root r\nsync x\n"


def test_nargs_variadic_split():
    """Requirements: R3."""

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    @click.pass_context
    def copy(ctx, dst):
        click.echo(repr(dst))
        click.echo(ctx.get_parameter_source("dst").name)

    result = CliRunner().invoke(copy, [], env={"MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert result.output == "('b', 'c')\nENVIRONMENT\n"


def test_nargs_two_split():
    """Requirements: R3."""

    @click.command(context_settings=dict(ON))
    @click.argument("pair", nargs=2)
    def copy(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(copy, [], env={"MYTOOL_PAIR": "1 2"})
    assert result.exit_code == 0, result.output
    assert result.output == "('1', '2')\n"


def test_nargs_split_uses_type_split():
    """Requirements: R3. Path type splits on os.pathsep; INT converts items."""

    @click.command(context_settings=dict(ON))
    @click.argument("paths", nargs=-1, type=click.Path())
    @click.argument("nums", nargs=-1, type=click.INT)
    def copy(paths, nums):
        click.echo(repr(paths))
        click.echo(repr(nums))

    result = CliRunner().invoke(
        copy,
        [],
        env={"MYTOOL_PATHS": f"a b{os.pathsep}c", "MYTOOL_NUMS": "1 2 3"},
    )
    assert result.exit_code == 0, result.output
    assert result.output == "('a b', 'c')\n(1, 2, 3)\n"


def test_nargs_two_wrong_count():
    """Requirements: R3. Wrong number of items fails like an explicit envvar."""

    @click.command(context_settings=dict(ON))
    @click.argument("pair", nargs=2)
    def copy(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(copy, [], env={"MYTOOL_PAIR": "a"})
    assert result.exit_code == 2
    assert "Takes 2 values but 1 was given." in result.output


def test_commandline_wins():
    """Requirements: R4."""
    result = CliRunner().invoke(_copy_cmd(), ["x.txt"], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "x.txt COMMANDLINE\n"


def test_commandline_wins_variadic():
    """Requirements: R4, R3."""

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    def copy(dst):
        click.echo(repr(dst))

    result = CliRunner().invoke(copy, ["x"], env={"MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert result.output == "('x',)\n"


def test_explicit_envvar_wins_then_falls_back():
    """Requirements: R4."""
    cmd = _copy_cmd(envvar="SOURCE")
    runner = CliRunner()
    result = runner.invoke(cmd, [], env={"SOURCE": "s", "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "s ENVIRONMENT\n"

    result = runner.invoke(cmd, [], env={"SOURCE": "", "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"

    result = runner.invoke(cmd, [], env={"SOURCE": None, "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"


def test_explicit_envvar_list_order_then_auto():
    """Requirements: R4."""
    cmd = _copy_cmd(envvar=["A1", "A2"])
    runner = CliRunner()
    result = runner.invoke(cmd, [], env={"A1": "", "A2": "two", "MYTOOL_SRC": "a"})
    assert result.output == "two ENVIRONMENT\n"
    result = runner.invoke(cmd, [], env={"A1": "one", "A2": "two", "MYTOOL_SRC": "a"})
    assert result.output == "one ENVIRONMENT\n"
    result = runner.invoke(cmd, [], env={"A1": "", "A2": None, "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"


def test_auto_envvar_beats_default_map_and_default():
    """Requirements: R4."""
    settings = dict(ON)
    settings["default_map"] = {"src": "dm"}
    cmd = _copy_cmd(settings, default="d")
    runner = CliRunner()
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"

    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": None})
    assert result.exit_code == 0, result.output
    assert result.output == "dm DEFAULT_MAP\n"

    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": ""})
    assert result.output == "dm DEFAULT_MAP\n"


def test_auto_envvar_beats_default():
    """Requirements: R4, R1."""
    cmd = _copy_cmd(default="d")
    result = CliRunner().invoke(cmd, [], env={"MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"


def test_off_by_default_ignores_auto_envvar():
    """Requirements: R5. Also checks that the setting works when turned on."""
    runner = CliRunner()
    off = _copy_cmd({"auto_envvar_prefix": "MYTOOL"})
    result = runner.invoke(off, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC

    on = _copy_cmd()
    result = runner.invoke(on, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0
    assert result.output == "a.txt ENVIRONMENT\n"


def test_explicitly_disabled_ignores_auto_envvar():
    """Requirements: R5, R8."""
    cmd = _copy_cmd({"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": False})
    result = CliRunner().invoke(cmd, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC


def test_enabled_without_prefix_ignores_auto_envvar():
    """Requirements: R5. Only the explicit envvar is read when there is no prefix."""
    runner = CliRunner()
    cmd = _copy_cmd({"auto_envvar_arguments": True})
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "a.txt", "_SRC": "a", "SRC": "b"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC

    cmd = _copy_cmd({"auto_envvar_arguments": True}, envvar="SOURCE")
    result = runner.invoke(cmd, [], env={"SOURCE": "s"})
    assert result.exit_code == 0, result.output
    assert result.output == "s ENVIRONMENT\n"


def test_disabled_child_overrides_group():
    """Requirements: R5, R8. A subcommand can disable the inherited setting."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command(context_settings={"auto_envvar_arguments": False})
    @click.argument("src", default="dflt")
    def sync(src):
        click.echo(f"sync {src}")

    @cli.command()
    @click.argument("src", default="dflt")
    def other(src):
        click.echo(f"other {src}")

    runner = CliRunner()
    result = runner.invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "x"})
    assert result.exit_code == 0, result.output
    assert result.output == "sync dflt\n"
    result = runner.invoke(cli, ["other"], env={"MYTOOL_OTHER_SRC": "y"})
    assert result.output == "other y\n"


def test_empty_auto_envvar_required_missing():
    """Requirements: R6."""
    result = CliRunner().invoke(_copy_cmd(), [], env={"MYTOOL_SRC": ""})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC


def test_empty_auto_envvar_uses_default():
    """Requirements: R6."""
    cmd = _copy_cmd(default="d")
    runner = CliRunner()
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": ""})
    assert result.exit_code == 0, result.output
    assert result.output == "d DEFAULT\n"
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": None})
    assert result.output == "d DEFAULT\n"
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "e"})
    assert result.output == "e ENVIRONMENT\n"


def test_variadic_empty_or_missing_auto_envvar():
    """Requirements: R6, R3."""

    def make(settings, required):
        @click.command(context_settings=dict(settings))
        @click.argument("dst", nargs=-1, required=required)
        def copy(dst):
            click.echo(repr(dst))

        return copy

    runner = CliRunner()
    cmd = make(ON, False)
    result = runner.invoke(cmd, [], env={"MYTOOL_DST": ""})
    assert result.exit_code == 0, result.output
    assert result.output == "()\n"
    result = runner.invoke(cmd, [], env={"MYTOOL_DST": None})
    assert result.output == "()\n"
    result = runner.invoke(cmd, [], env={"MYTOOL_DST": "q"})
    assert result.output == "('q',)\n"

    expected = runner.invoke(
        make({"auto_envvar_prefix": "MYTOOL"}, True), [], env={"MYTOOL_DST": "z"}
    )
    assert expected.exit_code == 2
    result = runner.invoke(make(ON, True), [], env={"MYTOOL_DST": ""})
    assert result.exit_code == 2
    assert result.output == expected.output
    assert "Error: Missing argument" in result.output
    result = runner.invoke(make(ON, True), [], env={"MYTOOL_DST": "z"})
    assert result.exit_code == 0, result.output
    assert result.output == "('z',)\n"


def test_invalid_value_from_auto_envvar():
    """Requirements: R7."""

    @click.command(name="cmd", context_settings=dict(ON))
    @click.argument("count", type=click.INT)
    def cli(count):
        click.echo(count)

    runner = CliRunner()
    result = runner.invoke(cli, [], env={"MYTOOL_COUNT": "abc"})
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cmd [OPTIONS] COUNT\n"
        "Try 'cmd --help' for help.\n"
        "\n"
        "Error: Invalid value for 'COUNT': 'abc' is not a valid integer.\n"
    )
    result = runner.invoke(cli, [], env={"MYTOOL_COUNT": "42"})
    assert result.exit_code == 0, result.output
    assert result.output == "42\n"


def test_invalid_value_matches_commandline_error():
    """Requirements: R7."""

    @click.command(name="cmd", context_settings=dict(ON))
    @click.argument("count", type=click.IntRange(0, 5))
    def cli(count):
        click.echo(count)

    runner = CliRunner()
    from_env = runner.invoke(cli, [], env={"MYTOOL_COUNT": "9"})
    from_cli = runner.invoke(cli, ["9"], env={"MYTOOL_COUNT": None})
    assert from_env.exit_code == 2
    assert from_cli.exit_code == 2
    assert from_env.output == from_cli.output


def test_context_attribute_default_and_explicit():
    """Requirements: R8."""

    @click.command()
    def cmd():
        pass

    assert click.Context(cmd).auto_envvar_arguments is False
    assert click.Context(cmd, auto_envvar_arguments=True).auto_envvar_arguments is True
    assert (
        click.Context(cmd, auto_envvar_arguments=False).auto_envvar_arguments is False
    )
    assert click.Context(cmd, auto_envvar_arguments=None).auto_envvar_arguments is False


def test_context_attribute_inheritance():
    """Requirements: R8."""

    @click.group()
    def grp():
        pass

    @grp.command()
    def sub():
        pass

    parent = click.Context(grp, auto_envvar_arguments=True)
    child = click.Context(sub, parent=parent)
    assert child.auto_envvar_arguments is True
    grandchild = click.Context(sub, parent=child)
    assert grandchild.auto_envvar_arguments is True

    overridden = click.Context(sub, parent=parent, auto_envvar_arguments=False)
    assert overridden.auto_envvar_arguments is False

    off_parent = click.Context(grp)
    assert click.Context(sub, parent=off_parent).auto_envvar_arguments is False
    on_child = click.Context(sub, parent=off_parent, auto_envvar_arguments=True)
    assert on_child.auto_envvar_arguments is True


def test_options_unaffected_by_setting():
    """Requirements: R5, R1. Options keep auto envvar behaviour either way."""

    def make(settings):
        @click.command(context_settings=dict(settings))
        @click.option("--name")
        @click.argument("src", default="d")
        def copy(name, src):
            click.echo(f"{name} {src}")

        return copy

    runner = CliRunner()
    env = {"MYTOOL_NAME": "n", "MYTOOL_SRC": "s"}
    result = runner.invoke(make({"auto_envvar_prefix": "MYTOOL"}), [], env=env)
    assert result.output == "n d\n"
    result = runner.invoke(make(ON), [], env=env)
    assert result.exit_code == 0, result.output
    assert result.output == "n s\n"


def test_help_and_info_dict_unchanged():
    """Requirements: R8. Help output and info dict gain nothing."""

    def make(settings):
        @click.command(context_settings=dict(settings))
        @click.argument("src")
        def copy(src):
            pass

        return copy

    runner = CliRunner()
    on_help = runner.invoke(make(ON), ["--help"])
    off_help = runner.invoke(make({"auto_envvar_prefix": "MYTOOL"}), ["--help"])
    assert on_help.exit_code == 0
    assert on_help.output == off_help.output

    cmd = make({})
    ctx = click.Context(cmd, auto_envvar_arguments=True)
    assert ctx.auto_envvar_arguments is True
    assert ctx.to_info_dict() == click.Context(cmd).to_info_dict()
