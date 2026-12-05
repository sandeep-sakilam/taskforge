import os

import pytest

import click
from click.core import ParameterSource
from click.testing import CliRunner

ON = {"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True}

MISSING_SRC = (
    "Usage: copy [OPTIONS] SRC\nTry 'copy --help' for help.\n\n"
    "Error: Missing argument 'SRC'.\n"
)


def _make_copy(context_settings, **arg_kwargs):
    @click.command(name="copy", context_settings=context_settings)
    @click.argument("src", **arg_kwargs)
    @click.pass_context
    def copy(ctx, src):
        click.echo(f"{src} {ctx.get_parameter_source('src').name}")

    return copy


def test_single_argument_from_auto_envvar(runner):
    """Requirements: R1."""
    cmd = _make_copy(dict(ON))
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "a.txt ENVIRONMENT\n"


def test_spec_example_single_and_variadic(runner):
    """Requirements: R1, R3."""

    @click.command(context_settings=dict(ON))
    @click.argument("src")
    @click.argument("dst", nargs=-1)
    @click.pass_context
    def copy(ctx, src, dst):
        source = ctx.get_parameter_source("src").name
        click.echo(f"src={src} dst={','.join(dst)} source={source}")

    result = runner.invoke(copy, [], env={"MYTOOL_SRC": "a.txt", "MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert result.output == "src=a.txt dst=b,c source=ENVIRONMENT\n"


def test_parameter_source_is_environment():
    """Requirements: R1."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("src")
    @click.pass_context
    def copy(ctx, src):
        seen["src"] = src
        seen["source"] = ctx.get_parameter_source("src")

    result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "file"})
    assert result.exit_code == 0, result.output
    assert seen == {"src": "file", "source": ParameterSource.ENVIRONMENT}


def test_hyphenated_argument_name(runner):
    """Requirements: R2."""

    @click.command(context_settings=dict(ON))
    @click.argument("src-dir")
    def copy(src_dir):
        click.echo(f"got {src_dir}")

    result = runner.invoke(
        copy, [], env={"MYTOOL_SRC_DIR": "here", "MYTOOL_SRC-DIR": "wrong"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "got here\n"


def test_subcommand_inherits_setting_and_extended_prefix(runner):
    """Requirements: R2, R8."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command()
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    result = runner.invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "x"})
    assert result.exit_code == 0, result.output
    assert result.output == "sync x\n"

    result = runner.invoke(
        cli, ["sync"], env={"MYTOOL_SRC": "wrong", "MYTOOL_SYNC_SRC": "y"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "sync y\n"


def test_subcommand_does_not_use_parent_prefix_name(runner):
    """Requirements: R2."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command()
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    result = runner.invoke(cli, ["sync"], env={"MYTOOL_SRC": "wrong"})
    assert result.exit_code == 2
    assert "Error: Missing argument 'SRC'." in result.output

    result = runner.invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "ok"})
    assert result.exit_code == 0, result.output
    assert result.output == "sync ok\n"


def test_group_argument_reads_auto_envvar(runner):
    """Requirements: R2."""

    @click.group(context_settings=dict(ON), invoke_without_command=True)
    @click.argument("region")
    def cli(region):
        click.echo(f"region {region}")

    result = runner.invoke(cli, [], env={"MYTOOL_REGION": "eu"})
    assert result.exit_code == 0, result.output
    assert result.output == "region eu\n"


def test_nargs_variadic_split(runner):
    """Requirements: R3."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    @click.pass_context
    def cmd(ctx, dst):
        seen["dst"] = dst
        seen["source"] = ctx.get_parameter_source("dst")

    result = runner.invoke(cmd, [], env={"MYTOOL_DST": "b c"})
    assert result.exit_code == 0, result.output
    assert seen == {"dst": ("b", "c"), "source": ParameterSource.ENVIRONMENT}


def test_nargs_two_split(runner):
    """Requirements: R3."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("pair", nargs=2)
    def cmd(pair):
        seen["pair"] = pair

    result = runner.invoke(cmd, [], env={"MYTOOL_PAIR": "1 2"})
    assert result.exit_code == 0, result.output
    assert seen["pair"] == ("1", "2")


def test_nargs_two_split_with_type(runner):
    """Requirements: R3."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("point", nargs=2, type=click.INT)
    def cmd(point):
        seen["point"] = point

    result = runner.invoke(cmd, [], env={"MYTOOL_POINT": "3 4"})
    assert result.exit_code == 0, result.output
    assert seen["point"] == (3, 4)


def test_nargs_two_wrong_count(runner):
    """Requirements: R3, R7."""

    @click.command(context_settings=dict(ON))
    @click.argument("pair", nargs=2)
    def cmd(pair):
        click.echo("should not run")

    result = runner.invoke(cmd, [], env={"MYTOOL_PAIR": "a"})
    assert result.exit_code == 2
    assert "Takes 2 values but 1 was given." in result.output
    assert "should not run" not in result.output


def test_nargs_path_type_splits_with_type_splitter(runner, tmp_path):
    """Requirements: R3."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.argument("paths", nargs=-1, type=click.Path())
    def cmd(paths):
        seen["paths"] = paths

    a = str(tmp_path / "a")
    b = str(tmp_path / "b")
    result = runner.invoke(cmd, [], env={"MYTOOL_PATHS": os.pathsep.join([a, b])})
    assert result.exit_code == 0, result.output
    assert seen["paths"] == (a, b)


def test_nargs_variadic_empty_or_set(runner):
    """Requirements: R3, R6."""
    seen = []

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    def cmd(dst):
        seen.append(dst)

    result = runner.invoke(cmd, [], env={"MYTOOL_DST": ""})
    assert result.exit_code == 0, result.output
    result = runner.invoke(cmd, [], env={"MYTOOL_DST": "z"})
    assert result.exit_code == 0, result.output
    assert seen == [(), ("z",)]


def test_nargs_variadic_required_empty_is_missing(runner):
    """Requirements: R3, R6."""

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1, required=True)
    def cmd(dst):
        click.echo(f"dst={','.join(dst)}")

    result = runner.invoke(cmd, [], env={"MYTOOL_DST": ""})
    assert result.exit_code == 2
    assert "Missing argument" in result.output

    result = runner.invoke(cmd, [], env={"MYTOOL_DST": "p q"})
    assert result.exit_code == 0, result.output
    assert result.output == "dst=p,q\n"


def test_command_line_wins(runner):
    """Requirements: R4."""
    cmd = _make_copy(dict(ON))
    result = runner.invoke(cmd, ["x.txt"], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "x.txt COMMANDLINE\n"

    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.output == "a.txt ENVIRONMENT\n"


def test_command_line_wins_variadic(runner):
    """Requirements: R4, R3."""
    seen = []

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1)
    def cmd(dst):
        seen.append(dst)

    runner.invoke(cmd, ["one"], env={"MYTOOL_DST": "b c"})
    runner.invoke(cmd, [], env={"MYTOOL_DST": "b c"})
    assert seen == [("one",), ("b", "c")]


def test_explicit_envvar_wins_over_auto(runner):
    """Requirements: R4."""
    cmd = _make_copy(dict(ON), envvar="SOURCE")
    result = runner.invoke(cmd, [], env={"SOURCE": "s", "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "s ENVIRONMENT\n"


def test_explicit_envvar_unset_or_empty_falls_back_to_auto(runner):
    """Requirements: R4."""
    cmd = _make_copy(dict(ON), envvar="SOURCE")
    result = runner.invoke(cmd, [], env={"SOURCE": "", "MYTOOL_SRC": "a"})
    assert result.exit_code == 0, result.output
    assert result.output == "a ENVIRONMENT\n"

    result = runner.invoke(cmd, [], env={"SOURCE": None, "MYTOOL_SRC": "b"})
    assert result.exit_code == 0, result.output
    assert result.output == "b ENVIRONMENT\n"


def test_explicit_envvar_list_order_then_auto(runner):
    """Requirements: R4."""
    cmd = _make_copy(dict(ON), envvar=["FIRST", "SECOND"])
    result = runner.invoke(
        cmd, [], env={"FIRST": "", "SECOND": "two", "MYTOOL_SRC": "auto"}
    )
    assert result.output == "two ENVIRONMENT\n"

    result = runner.invoke(
        cmd, [], env={"FIRST": "one", "SECOND": "two", "MYTOOL_SRC": "auto"}
    )
    assert result.output == "one ENVIRONMENT\n"

    result = runner.invoke(
        cmd, [], env={"FIRST": "", "SECOND": None, "MYTOOL_SRC": "auto"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "auto ENVIRONMENT\n"


def test_auto_envvar_wins_over_default_map_and_default(runner):
    """Requirements: R4."""
    settings = dict(ON)
    settings["default_map"] = {"src": "dm"}
    cmd = _make_copy(settings, default="d")

    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "env"})
    assert result.output == "env ENVIRONMENT\n"

    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": None})
    assert result.output == "dm DEFAULT_MAP\n"

    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": ""})
    assert result.output == "dm DEFAULT_MAP\n"


def test_auto_envvar_wins_over_default(runner):
    """Requirements: R4, R6."""
    cmd = _make_copy(dict(ON), default="d")
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "env"})
    assert result.output == "env ENVIRONMENT\n"
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": None})
    assert result.output == "d DEFAULT\n"


def test_explicit_false_ignores_auto_envvar(runner):
    """Requirements: R5."""
    cmd = _make_copy({"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": False})
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC


def test_default_off_ignores_auto_envvar(runner):
    """Requirements: R5, R1."""
    off = _make_copy({"auto_envvar_prefix": "MYTOOL"})
    result = runner.invoke(off, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC

    on = _make_copy(dict(ON))
    result = runner.invoke(on, [], env={"MYTOOL_SRC": "a.txt"})
    assert result.exit_code == 0, result.output
    assert result.output == "a.txt ENVIRONMENT\n"


def test_setting_on_without_prefix_ignores_auto_names(runner):
    """Requirements: R5."""
    cmd = _make_copy({"auto_envvar_arguments": True})
    env = {"MYTOOL_SRC": "a", "SRC": "b", "NONE_SRC": "c", "None_SRC": "d", "_SRC": "e"}
    result = runner.invoke(cmd, [], env=env)
    assert result.exit_code == 2
    assert result.output == MISSING_SRC


def test_setting_on_without_prefix_explicit_envvar_still_works(runner):
    """Requirements: R5, R4."""
    cmd = _make_copy({"auto_envvar_arguments": True}, envvar="SOURCE")
    result = runner.invoke(cmd, [], env={"SOURCE": "s", "SRC": "x"})
    assert result.exit_code == 0, result.output
    assert result.output == "s ENVIRONMENT\n"


def test_subcommand_explicit_false_overrides_parent(runner):
    """Requirements: R5, R8."""

    @click.group(context_settings=dict(ON))
    def cli():
        pass

    @cli.command(context_settings={"auto_envvar_arguments": False})
    @click.argument("src")
    def sync(src):
        click.echo(f"sync {src}")

    result = runner.invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "x"})
    assert result.exit_code == 2
    assert "Error: Missing argument 'SRC'." in result.output


def test_empty_auto_envvar_is_missing(runner):
    """Requirements: R6."""
    cmd = _make_copy(dict(ON))
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": ""})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC


def test_empty_auto_envvar_uses_default(runner):
    """Requirements: R6."""
    cmd = _make_copy(dict(ON), default="d")
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": ""})
    assert result.exit_code == 0, result.output
    assert result.output == "d DEFAULT\n"


def test_missing_auto_envvar_required_message_unchanged(runner):
    """Requirements: R6, R1."""
    cmd = _make_copy(dict(ON))
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": None})
    assert result.exit_code == 2
    assert result.output == MISSING_SRC
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "v"})
    assert result.output == "v ENVIRONMENT\n"


def test_invalid_auto_envvar_value(runner):
    """Requirements: R7."""

    @click.command(name="cmd", context_settings=dict(ON))
    @click.argument("count", type=click.INT)
    def cmd(count):
        click.echo(count)

    result = runner.invoke(cmd, [], env={"MYTOOL_COUNT": "abc"})
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cmd [OPTIONS] COUNT\nTry 'cmd --help' for help.\n\n"
        "Error: Invalid value for 'COUNT': 'abc' is not a valid integer.\n"
    )

    result = runner.invoke(cmd, [], env={"MYTOOL_COUNT": "42"})
    assert result.exit_code == 0, result.output
    assert result.output == "42\n"


def test_invalid_auto_envvar_choice(runner):
    """Requirements: R7."""

    @click.command(name="cmd", context_settings=dict(ON))
    @click.argument("mode", type=click.Choice(["a", "b"]))
    def cmd(mode):
        click.echo(mode)

    env_result = runner.invoke(cmd, [], env={"MYTOOL_MODE": "zz"})
    cli_result = runner.invoke(cmd, ["zz"], env={"MYTOOL_MODE": None})
    assert env_result.exit_code == 2
    assert cli_result.exit_code == 2
    assert env_result.output == cli_result.output


def test_context_attribute_default_and_explicit():
    """Requirements: R8."""
    cmd = click.Command("cmd")
    assert click.Context(cmd).auto_envvar_arguments is False
    assert click.Context(cmd, auto_envvar_arguments=True).auto_envvar_arguments is True
    assert (
        click.Context(cmd, auto_envvar_arguments=False).auto_envvar_arguments is False
    )


def test_context_attribute_inheritance():
    """Requirements: R8."""
    cmd = click.Command("cmd")
    sub = click.Command("sub")

    parent_on = click.Context(cmd, auto_envvar_arguments=True)
    assert click.Context(sub, parent=parent_on).auto_envvar_arguments is True
    assert (
        click.Context(
            sub, parent=parent_on, auto_envvar_arguments=False
        ).auto_envvar_arguments
        is False
    )

    parent_off = click.Context(cmd)
    assert click.Context(sub, parent=parent_off).auto_envvar_arguments is False
    assert (
        click.Context(
            sub, parent=parent_off, auto_envvar_arguments=True
        ).auto_envvar_arguments
        is True
    )


def test_context_attribute_inherited_through_grandchild():
    """Requirements: R8."""
    cmd = click.Command("cmd")
    root = click.Context(cmd, auto_envvar_arguments=True)
    child = click.Context(cmd, parent=root)
    grandchild = click.Context(cmd, parent=child)
    assert grandchild.auto_envvar_arguments is True


def test_context_keyword_after_show_default():
    """Requirements: R8."""
    import inspect

    sig = inspect.signature(click.Context.__init__)
    params = list(sig.parameters)
    assert "auto_envvar_arguments" in params
    assert params.index("auto_envvar_arguments") > params.index("show_default")
    assert params.index("show_default") == params.index("color") + 1
    assert sig.parameters["auto_envvar_arguments"].default is None


def test_truthy_value_enables(runner):
    """Requirements: R8, R1."""
    cmd = _make_copy({"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": 1})
    result = runner.invoke(cmd, [], env={"MYTOOL_SRC": "t"})
    assert result.exit_code == 0, result.output
    assert result.output == "t ENVIRONMENT\n"


def test_via_cli_runner_extra(runner):
    """Requirements: R8, R1."""
    cmd = _make_copy({})
    result = runner.invoke(
        cmd,
        [],
        env={"MYTOOL_SRC": "r"},
        auto_envvar_prefix="MYTOOL",
        auto_envvar_arguments=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "r ENVIRONMENT\n"


def test_via_make_context(monkeypatch):
    """Requirements: R8, R1."""
    monkeypatch.setenv("MYTOOL_SRC", "mc")
    cmd = _make_copy({})
    ctx = cmd.make_context(
        "copy", [], auto_envvar_prefix="MYTOOL", auto_envvar_arguments=True
    )
    assert ctx.auto_envvar_arguments is True
    assert ctx.params["src"] == "mc"
    assert ctx.get_parameter_source("src") is ParameterSource.ENVIRONMENT


def test_via_main(monkeypatch):
    """Requirements: R8, R1."""
    monkeypatch.setenv("MYTOOL_SRC", "mainval")

    @click.command()
    @click.argument("src")
    def cmd(src):
        return src

    rv = cmd.main(
        [],
        standalone_mode=False,
        auto_envvar_prefix="MYTOOL",
        auto_envvar_arguments=True,
    )
    assert rv == "mainval"


def test_options_unchanged_with_setting(runner):
    """Requirements: R1, R4."""
    seen = {}

    @click.command(context_settings=dict(ON))
    @click.option("--name")
    @click.option("--other", allow_from_autoenv=False)
    @click.argument("src")
    def cmd(name, other, src):
        seen.update(name=name, other=other, src=src)

    result = runner.invoke(
        cmd,
        [],
        env={"MYTOOL_NAME": "n", "MYTOOL_OTHER": "o", "MYTOOL_SRC": "s"},
    )
    assert result.exit_code == 0, result.output
    assert seen == {"name": "n", "other": None, "src": "s"}


def test_help_output_unchanged(runner):
    """Requirements: R1, R5."""
    off = _make_copy({"auto_envvar_prefix": "MYTOOL"})
    on = _make_copy(dict(ON))
    env = {"MYTOOL_SRC": "a.txt"}
    off_help = runner.invoke(off, ["--help"], env=env)
    on_help = runner.invoke(on, ["--help"], env=env)
    assert on_help.exit_code == 0
    assert on_help.output == off_help.output
    assert "MYTOOL_SRC" not in on_help.output


def test_info_dict_unchanged_and_no_new_source():
    """Requirements: R8."""
    cmd = _make_copy({})
    on_ctx = click.Context(cmd, auto_envvar_prefix="MYTOOL", auto_envvar_arguments=True)
    off_ctx = click.Context(cmd, auto_envvar_prefix="MYTOOL")
    assert on_ctx.to_info_dict() == off_ctx.to_info_dict()
    assert "auto_envvar_arguments" not in on_ctx.to_info_dict()
    assert {m.name for m in ParameterSource} == {
        "PROMPT",
        "COMMANDLINE",
        "ENVIRONMENT",
        "DEFAULT_MAP",
        "DEFAULT",
    }


@pytest.mark.parametrize("value", ["", None])
def test_explicit_envvar_nargs_unchanged_with_auto(runner, value):
    """Requirements: R3, R4."""
    seen = []

    @click.command(context_settings=dict(ON))
    @click.argument("dst", nargs=-1, envvar="DESTS")
    def cmd(dst):
        seen.append(dst)

    runner.invoke(cmd, [], env={"DESTS": "x y", "MYTOOL_DST": "a b"})
    runner.invoke(cmd, [], env={"DESTS": value, "MYTOOL_DST": "a b"})
    assert seen == [("x", "y"), ("a", "b")]
