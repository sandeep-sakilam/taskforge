import os

import click
from click.core import ParameterSource
from click.testing import CliRunner

ON = {"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True}


def _copy_cmd(context_settings=None, **arg_kwargs):
    @click.command(context_settings=context_settings or dict(ON))
    @click.argument("src", **arg_kwargs)
    @click.pass_context
    def copy(ctx, src):
        click.echo(f"{src} {ctx.get_parameter_source('src').name}")

    return copy


MISSING_SRC = (
    "Usage: copy [OPTIONS] SRC\n"
    "Try 'copy --help' for help.\n"
    "\n"
    "Error: Missing argument 'SRC'.\n"
)


def test_argument_reads_auto_envvar():
    """Requirements: R1."""
    copy = _copy_cmd()
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "a.txt ENVIRONMENT\n"


def test_example_single_and_variadic():
    """Requirements: R1, R3. Example from the specification."""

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


def test_parameter_source_environment_for_variadic():
    """Requirements: R1, R3. Variadic argument from auto envvar reports ENVIRONMENT."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    @click.pass_context
    def cmd(ctx, dst):
        seen["dst"] = dst
        seen["source"] = ctx.get_parameter_source("dst")

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert seen["dst"] == ("b", "c")
    assert seen["source"] is ParameterSource.ENVIRONMENT


def test_help_unchanged_with_setting():
    """Requirements: R1. Help output is the same with and without the setting."""
    on = _copy_cmd()
    off = _copy_cmd(context_settings={"auto_envvar_prefix": "MYTOOL"})
    r_on = CliRunner().invoke(on, ["--help"], env={"MYTOOL_SRC": "a.txt"})
    r_off = CliRunner().invoke(off, ["--help"], env={"MYTOOL_SRC": "a.txt"})
    assert r_on.exit_code == 0, r_on.output
    assert r_on.output == r_off.output
    r_val = CliRunner().invoke(on, [], env={"MYTOOL_SRC": "a.txt"})
    assert r_val.output == "a.txt ENVIRONMENT\n"


def test_hyphenated_argument_name():
    """Requirements: R2. ``src-dir`` reads ``MYTOOL_SRC_DIR``."""

    @click.command(context_settings=dict(ON))
    @click.argument("src-dir")
    def cmd(src_dir):
        click.echo(src_dir)

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_SRC_DIR": "here"})
    assert result.exit_code == 0, result.output
    assert result.output == "here\n"


def test_prefix_normalised_by_context():
    """Requirements: R2. Prefix is the context's normalised auto_envvar_prefix."""
    copy = _copy_cmd(
        context_settings={"auto_envvar_prefix": "my-tool", "auto_envvar_arguments": True}
    )
    result = CliRunner().invoke(copy, [], env={"MY_TOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "a.txt ENVIRONMENT\n"


def test_subcommand_inherits_setting():
    """Requirements: R2, R8. Example from the specification for subcommands."""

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


def test_subcommand_does_not_read_parent_prefix_name():
    """Requirements: R2. Subcommand uses the extended prefix, not the group's."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command("sync-all")
    @click.argument("src")
    @click.pass_context
    def sync_all(ctx, src):
        click.echo(f"{src} {ctx.get_parameter_source('src').name}")

    result = CliRunner().invoke(cli, ["sync-all"], env={"MYTOOL_SRC": "wrong"})
    assert result.exit_code == 2
    assert "Missing argument 'SRC'." in result.output

    result = CliRunner().invoke(
        cli, ["sync-all"], env={"MYTOOL_SRC": "wrong", "MYTOOL_SYNC_ALL_SRC": "ok"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "ok ENVIRONMENT\n"


def test_setting_via_invoke_extra():
    """Requirements: R2, R8. Setting passed through CliRunner.invoke extra kwargs."""

    @click.group()
    def cli():
        pass

    @cli.command()
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    result = CliRunner().invoke(
        cli,
        ["sync"],
        env={"MYTOOL_SYNC_SRC": "x"},
        auto_envvar_prefix="MYTOOL",
        auto_envvar_arguments=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "sync x\n"


def test_nargs_variadic_split():
    """Requirements: R3."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    def cmd(dst):
        seen["dst"] = dst

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert seen["dst"] == ("b", "c")


def test_nargs_two_split():
    """Requirements: R3."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("pair", nargs=2)
    def cmd(pair):
        seen["pair"] = pair

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_PAIR": "1 2"})
    assert result.exit_code == 0, result.output
    assert seen["pair"] == ("1", "2")


def test_nargs_split_uses_path_type_split():
    """Requirements: R3. Path type splits on os.pathsep."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("paths", nargs=-1, type=click.Path())
    def cmd(paths):
        seen["paths"] = paths

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_PATHS": f"a{os.pathsep}b"})
    assert result.exit_code == 0, result.output
    assert seen["paths"] == ("a", "b")


def test_nargs_fixed_int_conversion():
    """Requirements: R3. Split values are converted by the type."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("nums", nargs=3, type=click.INT)
    def cmd(nums):
        seen["nums"] = nums

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_NUMS": "1 2 3"})
    assert result.exit_code == 0, result.output
    assert seen["nums"] == (1, 2, 3)


def test_nargs_wrong_count_from_auto_envvar():
    """Requirements: R3, R7. Wrong number of split items fails like explicit envvar."""

    @click.command(context_settings=dict(ON))
    @click.argument("pair", nargs=2)
    def cmd(pair):
        click.echo(repr(pair))

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_PAIR": "a"})
    assert result.exit_code == 2
    assert "Takes 2 values but 1 was given." in result.output


def test_command_line_wins():
    """Requirements: R4. Example from the specification."""
    copy = _copy_cmd()
    result = CliRunner().invoke(copy, ["x.txt"], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "x.txt COMMANDLINE\n"
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.output == "a.txt ENVIRONMENT\n"


def test_command_line_wins_variadic():
    """Requirements: R4, R3. Variadic command-line values beat the auto envvar."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    @click.pass_context
    def cmd(ctx, dst):
        seen["dst"] = dst
        seen["source"] = ctx.get_parameter_source("dst")

    result = CliRunner().invoke(cmd, ["x"], env={"MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert seen["dst"] == ("x",)
    assert seen["source"] is ParameterSource.COMMANDLINE

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_DST": "b c"})
    assert seen["dst"] == ("b", "c")
    assert seen["source"] is ParameterSource.ENVIRONMENT


def test_explicit_envvar_wins_and_falls_back():
    """Requirements: R4. Explicit envvar beats auto; empty explicit falls back."""
    copy = _copy_cmd(envvar="SOURCE")
    result = CliRunner().invoke(copy, [], env={"SOURCE": "s", "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "s ENVIRONMENT\n"

    result = CliRunner().invoke(copy, [], env={"SOURCE": "", "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"

    result = CliRunner().invoke(copy, [], env={"SOURCE": None, "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"


def test_explicit_envvar_list_order_then_auto():
    """Requirements: R4. List of explicit envvars is checked in order before auto."""
    copy = _copy_cmd(envvar=["A1", "A2"])
    result = CliRunner().invoke(
        copy, [], env={"A1": "one", "A2": "two", "MYTOOL_SRC": "auto"}
    )
    assert result.output == "one ENVIRONMENT\n"
    result = CliRunner().invoke(
        copy, [], env={"A1": "", "A2": "two", "MYTOOL_SRC": "auto"}
    )
    assert result.output == "two ENVIRONMENT\n"
    result = CliRunner().invoke(
        copy, [], env={"A1": None, "A2": "", "MYTOOL_SRC": "auto"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "auto ENVIRONMENT\n"


def test_auto_envvar_beats_default_map_and_default():
    """Requirements: R4. Auto envvar beats default_map, which beats default."""
    settings = dict(ON)
    settings["default_map"] = {"src": "dm"}
    copy = _copy_cmd(context_settings=settings, default="d")
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"

    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": None})
    assert result.exit_code == 0, result.output
    assert result.output == "dm DEFAULT_MAP\n"

    copy2 = _copy_cmd(default="d")
    result = CliRunner().invoke(copy2, [], env={"MYTOOL_SRC": "a"})
    assert result.output == "a ENVIRONMENT\n"
    result = CliRunner().invoke(copy2, [], env={"MYTOOL_SRC": None})
    assert result.output == "d DEFAULT\n"


def test_off_by_default_ignores_auto_envvar():
    """Requirements: R5. Without the opt-in arguments ignore auto envvars."""

    @click.command(context_settings={"auto_envvar_prefix": "MYTOOL"})
    @click.argument("src")
    @click.pass_context
    def copy(ctx, src):
        click.echo(src)

    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC

    ctx = click.Context(copy, auto_envvar_prefix="MYTOOL")
    assert ctx.auto_envvar_arguments is False


def test_explicit_false_ignores_auto_envvar():
    """Requirements: R5. Setting explicitly False keeps arguments off."""
    copy = _copy_cmd(
        context_settings={"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": False}
    )
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC


def test_setting_without_prefix_reads_only_explicit():
    """Requirements: R5. Setting on but no prefix: only the explicit envvar is used."""

    @click.command(context_settings={"auto_envvar_arguments": True})
    @click.argument("src", default="none")
    @click.argument("dst", envvar="DEST", default="nodst")
    @click.pass_context
    def copy(ctx, src, dst):
        click.echo(f"{src} {dst} {ctx.auto_envvar_arguments}")

    env = {
        "SRC": "y",
        "_SRC": "x",
        "NONE_SRC": "w",
        "None_SRC": "z",
        "DEST": "d",
        "_DST": "q",
    }
    result = CliRunner().invoke(copy, [], env=env)
    assert result.exit_code == 0, result.output
    assert result.output == "none d True\n"


def test_options_unaffected_by_setting():
    """Requirements: R5. Options keep reading auto envvars with the setting on or off."""
    for settings in (
        {"auto_envvar_prefix": "MYTOOL"},
        {"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": False},
        dict(ON),
    ):

        @click.command(context_settings=settings)
        @click.option("--name")
        @click.argument("src", default="dflt")
        def cmd(name, src):
            click.echo(f"{name} {src}")

        result = CliRunner().invoke(
            cmd, [], env={"MYTOOL_NAME": "n", "MYTOOL_SRC": "s"}
        )
        assert result.exit_code == 0, result.output
        expected_src = "s" if settings.get("auto_envvar_arguments") else "dflt"
        assert result.output == f"n {expected_src}\n"


def test_empty_auto_envvar_is_missing():
    """Requirements: R6."""
    copy = _copy_cmd()
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": ""})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.output == "a.txt ENVIRONMENT\n"


def test_empty_auto_envvar_uses_default():
    """Requirements: R6."""
    copy = _copy_cmd(default="d")
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": ""})
    assert result.exit_code == 0, result.output
    assert result.output == "d DEFAULT\n"
    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "e"})
    assert result.output == "e ENVIRONMENT\n"


def test_variadic_empty_or_missing_auto_envvar():
    """Requirements: R6, R3. Empty variadic gives (), error only if required."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    def cmd(dst):
        seen["dst"] = dst

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_DST": ""})
    assert result.exit_code == 0, result.output
    assert seen["dst"] == ()
    result = CliRunner().invoke(cmd, [], env={"MYTOOL_DST": None})
    assert result.exit_code == 0, result.output
    assert seen["dst"] == ()

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1, required=True)
    def req(dst):
        click.echo(",".join(dst))

    result = CliRunner().invoke(req, [], env={"MYTOOL_DST": ""})
    assert result.exit_code == 2
    assert "Missing argument" in result.output
    result = CliRunner().invoke(req, [], env={"MYTOOL_DST": "p q"})
    assert result.exit_code == 0, result.output
    assert result.output == "p,q\n"


def test_invalid_value_from_auto_envvar():
    """Requirements: R7."""

    @click.command(name="cmd", context_settings=dict(ON))
    @click.argument("count", type=click.INT)
    def cmd(count):
        click.echo(count)

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_COUNT": "abc"})
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cmd [OPTIONS] COUNT\n"
        "Try 'cmd --help' for help.\n"
        "\n"
        "Error: Invalid value for 'COUNT': 'abc' is not a valid integer.\n"
    )


def test_invalid_value_from_auto_envvar_matches_command_line():
    """Requirements: R7. Env error output equals the command-line error output."""

    @click.command(name="cmd", context_settings=dict(ON))
    @click.argument("count", type=click.INT)
    def cmd(count):
        click.echo(count)

    from_env = CliRunner().invoke(cmd, [], env={"MYTOOL_COUNT": "abc"})
    from_cli = CliRunner().invoke(cmd, ["abc"])
    assert from_env.exit_code == from_cli.exit_code == 2
    assert from_env.output == from_cli.output
    ok = CliRunner().invoke(cmd, [], env={"MYTOOL_COUNT": "7"})
    assert ok.output == "7\n"


def test_invalid_variadic_value_from_auto_envvar():
    """Requirements: R7, R3."""

    @click.command(context_settings=dict(ON))
    @click.argument("nums", nargs=-1, type=click.INT)
    def cmd(nums):
        click.echo(repr(nums))

    result = CliRunner().invoke(cmd, [], env={"MYTOOL_NUMS": "1 x"})
    assert result.exit_code == 2
    assert "'x' is not a valid integer." in result.output


def test_context_attribute_defaults():
    """Requirements: R8."""
    cmd = click.Command("cmd")
    assert click.Context(cmd).auto_envvar_arguments is False
    assert click.Context(cmd, auto_envvar_arguments=True).auto_envvar_arguments is True
    assert (
        click.Context(cmd, auto_envvar_arguments=False).auto_envvar_arguments is False
    )


def test_context_attribute_inheritance():
    """Requirements: R8."""
    cmd = click.Group("cli")
    sub = click.Command("sub")
    parent_on = click.Context(cmd, auto_envvar_arguments=True)
    parent_off = click.Context(cmd)

    assert click.Context(sub, parent=parent_on).auto_envvar_arguments is True
    assert click.Context(sub, parent=parent_off).auto_envvar_arguments is False
    assert (
        click.Context(
            sub, parent=parent_on, auto_envvar_arguments=False
        ).auto_envvar_arguments
        is False
    )
    assert (
        click.Context(
            sub, parent=parent_off, auto_envvar_arguments=True
        ).auto_envvar_arguments
        is True
    )
    child = click.Context(sub, parent=parent_on, info_name="sub")
    grandchild = click.Context(sub, parent=child, info_name="x")
    assert grandchild.auto_envvar_arguments is True


def test_child_override_false_ignores_auto_envvar():
    """Requirements: R8, R5. Subcommand context_settings override the parent's True."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command(context_settings={"auto_envvar_arguments": False})
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    @cli.command()
    @click.argument("src")
    def other(src):
        click.echo(f"other {src}")

    result = CliRunner().invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "x"})
    assert result.exit_code == 2
    assert "Missing argument 'SRC'." in result.output

    result = CliRunner().invoke(cli, ["other"], env={"MYTOOL_OTHER_SRC": "y"})
    assert result.exit_code == 0, result.output
    assert result.output == "other y\n"


def test_make_context_extra(monkeypatch):
    """Requirements: R8, R1. Setting passed through Command.make_context extra."""

    @click.command()
    @click.argument("src")
    def copy(src):
        pass

    ctx = click.Context(copy, auto_envvar_prefix="MYTOOL", auto_envvar_arguments=True)
    assert ctx.auto_envvar_arguments is True

    monkeypatch.setenv("MYTOOL_SRC", "a.txt")
    ctx = copy.make_context(
        "copy", [], auto_envvar_prefix="MYTOOL", auto_envvar_arguments=True
    )
    assert ctx.auto_envvar_arguments is True
    assert ctx.params["src"] == "a.txt"
    assert ctx.get_parameter_source("src") is ParameterSource.ENVIRONMENT
