from __future__ import annotations

import inspect
import io
import types

import pytest

import click
from click.testing import CliRunner

RED = "\x1b[31mError:\x1b[0m"

PLAIN_ARG = (
    "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n"
    "Error: Missing argument 'ARG'.\n"
)
RED_ARG = (
    "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n"
    "\x1b[31mError:\x1b[0m Missing argument 'ARG'.\n"
)


def _arg_cmd(settings=None):
    kwargs = {} if settings is None else {"context_settings": settings}

    @click.command("cmd", **kwargs)
    @click.argument("arg")
    def cmd(arg):
        pass

    return cmd


def _group_with_sub(group_settings=None, sub_settings=None):
    gkw = {} if group_settings is None else {"context_settings": group_settings}
    skw = {} if sub_settings is None else {"context_settings": sub_settings}

    @click.group("cli", **gkw)
    def cli():
        pass

    @cli.command("sub", **skw)
    @click.argument("name")
    def sub(name):
        pass

    return cli


SUB_PREFIX = "Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n"


# R1 ---------------------------------------------------------------------


def test_default_output_unchanged_with_color():
    """Requirements: R1. No setting: byte-identical output even with color."""
    cmd = _arg_cmd()
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == PLAIN_ARG
    assert "\x1b" not in result.output
    assert result.exit_code == 2
    ctx = cmd.make_context("cmd", ["x"])
    assert ctx.error_prefix_style is None


def test_default_output_unchanged_runner_default_color():
    """Requirements: R1. No setting and runner default color gives plain text."""
    cmd = _arg_cmd()
    result = CliRunner().invoke(cmd, [])
    assert result.output == PLAIN_ARG
    styled = CliRunner().invoke(_arg_cmd({"error_prefix_style": {"fg": "red"}}), [])
    assert styled.output == PLAIN_ARG
    assert styled.exit_code == 2


def test_default_output_unchanged_direct_show_with_color_ctx():
    """Requirements: R1, R2. Direct show with color ctx: plain without setting."""
    ctx = click.Context(click.Command("cmd"), info_name="cmd", color=True)
    f = io.StringIO()
    click.UsageError("oops", ctx).show(file=f)
    assert f.getvalue() == "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\nError: oops\n"
    assert ctx.error_prefix_style is None

    sctx = click.Context(
        click.Command("cmd"),
        info_name="cmd",
        color=True,
        error_prefix_style={"fg": "red"},
    )
    f2 = io.StringIO()
    click.UsageError("oops", sctx).show(file=f2)
    assert f2.getvalue() == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n" + RED + " oops\n"
    )


# R2 ---------------------------------------------------------------------


def test_red_label_exact_output():
    """Requirements: R2. Exact styled output for a missing argument."""
    cmd = _arg_cmd({"error_prefix_style": {"fg": "red"}})
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == RED_ARG
    assert result.exit_code == 2


def test_only_label_is_styled():
    """Requirements: R2. Usage line, hint, space and message carry no codes."""
    cmd = _arg_cmd({"error_prefix_style": {"fg": "red", "bold": True}})
    result = CliRunner().invoke(cmd, [], color=True)
    lines = result.output.split("\n")
    assert lines[0] == "Usage: cmd [OPTIONS] ARG"
    assert lines[1] == "Try 'cmd --help' for help."
    assert lines[2] == ""
    assert lines[3] == "\x1b[31m\x1b[1mError:\x1b[0m Missing argument 'ARG'."
    assert lines[4] == ""
    assert result.output.count("\x1b[0m") == 1
    assert result.exit_code == 2


def test_red_label_via_context_kwarg_and_direct_show():
    """Requirements: R2. Passing the setting directly to Context works."""
    ctx = click.Context(
        click.Command("tool"),
        info_name="tool",
        color=True,
        error_prefix_style={"fg": "red"},
    )
    assert ctx.error_prefix_style == {"fg": "red"}
    f = io.StringIO()
    click.UsageError("Something broke.", ctx).show(file=f)
    assert f.getvalue() == (
        "Usage: tool [OPTIONS]\nTry 'tool --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Something broke.\n"
    )


# R3 ---------------------------------------------------------------------


def test_runner_default_color_strips_styling():
    """Requirements: R3. Runner default color=False gives plain text."""
    cmd = _arg_cmd({"error_prefix_style": {"fg": "red"}})
    result = CliRunner().invoke(cmd, [])
    assert result.output == PLAIN_ARG
    assert result.exit_code == 2
    colored = CliRunner().invoke(cmd, [], color=True)
    assert colored.output == RED_ARG


def test_context_color_false_overrides_runner_color():
    """Requirements: R3. Context color=False wins over runner color=True."""
    cmd = _arg_cmd({"error_prefix_style": {"fg": "red"}, "color": False})
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == PLAIN_ARG
    assert result.exit_code == 2
    ctx = cmd.make_context("cmd", ["x"])
    assert ctx.error_prefix_style == {"fg": "red"}


def test_context_color_true_overrides_runner_default():
    """Requirements: R3. Context color=True styles even with runner default."""
    cmd = _arg_cmd({"error_prefix_style": {"fg": "red"}, "color": True})
    result = CliRunner().invoke(cmd, [])
    assert result.output == RED_ARG
    assert result.exit_code == 2


def test_direct_show_color_none_non_tty_and_color_false():
    """Requirements: R3. Color None on a non-TTY stream or False: plain label."""
    for color in (None, False):
        ctx = click.Context(
            click.Command("cmd"),
            info_name="cmd",
            color=color,
            error_prefix_style={"fg": "red"},
        )
        f = io.StringIO()
        click.UsageError("oops", ctx).show(file=f)
        assert f.getvalue() == (
            "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\nError: oops\n"
        )


def test_group_color_true_inherited_with_style():
    """Requirements: R3, R5. Inherited color=True styles the subcommand error."""
    cli = _group_with_sub({"error_prefix_style": {"fg": "red"}, "color": True})
    result = CliRunner().invoke(cli, ["sub"])
    assert result.output == SUB_PREFIX + RED + " Missing argument 'NAME'.\n"


# R4 ---------------------------------------------------------------------


def test_style_order_follows_click_style():
    """Requirements: R4. Code order follows style(), not mapping key order."""
    cmd = _arg_cmd({"error_prefix_style": {"bold": True, "fg": "red"}})
    result = CliRunner().invoke(cmd, [], color=True)
    last = result.output.rstrip("\n").split("\n")[-1]
    assert last == "\x1b[31m\x1b[1mError:\x1b[0m Missing argument 'ARG'."


@pytest.mark.parametrize(
    "style",
    [
        {"fg": "green"},
        {"bg": "blue", "fg": "yellow"},
        {"underline": True, "bold": True},
        {"strikethrough": True, "italic": True, "dim": True},
        {"fg": (255, 0, 0)},
        {"bg": 17},
        {"bold": False},
        {"reverse": True, "blink": True, "overline": True, "fg": "bright_red"},
    ],
)
def test_label_equals_click_style(style):
    """Requirements: R4. The label equals click.style('Error:', **mapping)."""
    cmd = _arg_cmd({"error_prefix_style": style})
    result = CliRunner().invoke(cmd, [], color=True)
    expected = (
        "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n"
        + click.style("Error:", **style)
        + " Missing argument 'ARG'.\n"
    )
    assert result.output == expected
    assert result.exit_code == 2


def test_mapping_proxy_value_accepted():
    """Requirements: R4, R7. Any mapping works and styles like click.style."""
    style = types.MappingProxyType({"fg": "cyan", "bold": True})
    ctx = click.Context(
        click.Command("cmd"), info_name="cmd", color=True, error_prefix_style=style
    )
    assert ctx.error_prefix_style == {"fg": "cyan", "bold": True}
    f = io.StringIO()
    click.UsageError("oops", ctx).show(file=f)
    assert f.getvalue() == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n"
        + click.style("Error:", fg="cyan", bold=True)
        + " oops\n"
    )


# R5 ---------------------------------------------------------------------


def test_subcommand_inherits_setting():
    """Requirements: R5. Subcommand inherits the group's setting."""
    cli = _group_with_sub({"error_prefix_style": {"fg": "red"}})
    result = CliRunner().invoke(cli, ["sub"], color=True)
    assert result.output == (
        "Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Missing argument 'NAME'.\n"
    )
    assert result.exit_code == 2


def test_subcommand_own_setting_wins():
    """Requirements: R5. A child's own setting replaces the parent's."""
    cli = _group_with_sub(
        {"error_prefix_style": {"fg": "red"}},
        {"error_prefix_style": {"fg": "green"}},
    )
    result = CliRunner().invoke(cli, ["sub"], color=True)
    assert result.output == (
        SUB_PREFIX + "\x1b[32mError:\x1b[0m Missing argument 'NAME'.\n"
    )


def test_subcommand_empty_mapping_disables():
    """Requirements: R5. An explicit empty mapping on the child: no codes at all."""
    cli = _group_with_sub(
        {"error_prefix_style": {"fg": "red"}}, {"error_prefix_style": {}}
    )
    result = CliRunner().invoke(cli, ["sub"], color=True)
    assert result.output == SUB_PREFIX + "Error: Missing argument 'NAME'.\n"
    assert "\x1b" not in result.output
    assert result.exit_code == 2


def test_empty_mapping_on_root_no_codes():
    """Requirements: R5, R2. An empty mapping emits no codes, not even a reset."""
    cmd = _arg_cmd({"error_prefix_style": {}})
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == PLAIN_ARG
    assert "\x1b" not in result.output
    ctx = cmd.make_context("cmd", ["x"])
    assert ctx.error_prefix_style == {}


def test_subcommand_setting_not_merged():
    """Requirements: R5. Parent and child mappings are not merged."""
    cli = _group_with_sub(
        {"error_prefix_style": {"fg": "red"}},
        {"error_prefix_style": {"bold": True}},
    )
    result = CliRunner().invoke(cli, ["sub"], color=True)
    assert result.output == (
        SUB_PREFIX + "\x1b[1mError:\x1b[0m Missing argument 'NAME'.\n"
    )


def test_group_error_inherits_into_deep_nesting():
    """Requirements: R5. Setting reaches grandchild contexts."""

    @click.group("cli", context_settings={"error_prefix_style": {"fg": "red"}})
    def cli():
        pass

    @cli.group("mid")
    def mid():
        pass

    @mid.command("leaf")
    @click.argument("name")
    def leaf(name):
        pass

    result = CliRunner().invoke(cli, ["mid", "leaf"], color=True)
    assert result.output == (
        "Usage: cli mid leaf [OPTIONS] NAME\nTry 'cli mid leaf --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Missing argument 'NAME'.\n"
    )


def test_context_attribute_inheritance():
    """Requirements: R5. The attribute resolves from the parent when None."""
    parent = click.Context(click.Command("cmd"), error_prefix_style={"fg": "red"})
    child = click.Context(click.Command("sub"), parent=parent)
    assert child.error_prefix_style == {"fg": "red"}
    grandchild = click.Context(click.Command("leaf"), parent=child)
    assert grandchild.error_prefix_style == {"fg": "red"}
    own = click.Context(
        click.Command("sub"), parent=parent, error_prefix_style={"bold": True}
    )
    assert own.error_prefix_style == {"bold": True}
    empty = click.Context(click.Command("sub"), parent=parent, error_prefix_style={})
    assert empty.error_prefix_style == {}
    assert empty.error_prefix_style is not None
    root = click.Context(click.Command("cmd"))
    assert root.error_prefix_style is None
    assert click.Context(click.Command("sub"), parent=root).error_prefix_style is None


# R6 ---------------------------------------------------------------------


def _scenario(name, settings):
    kw = {} if settings is None else {"context_settings": settings}

    if name == "missing_option":

        @click.command("cmd", **kw)
        @click.option("--name", required=True)
        def cmd(name):
            pass

        return cmd, []

    if name == "bad_parameter":

        @click.command("cmd", **kw)
        @click.option("--n", type=int)
        def cmd(n):
            pass

        return cmd, ["--n", "abc"]

    if name == "bad_parameter_raised":

        @click.command("cmd", **kw)
        def cmd():
            raise click.BadParameter("bad value", param_hint="'--x'")

        return cmd, []

    if name == "missing_parameter_raised":

        @click.command("cmd", **kw)
        def cmd():
            raise click.MissingParameter(param_hint="'X'", param_type="parameter")

        return cmd, []

    if name == "no_such_option":

        @click.command("cmd", **kw)
        @click.option("--name")
        def cmd(name):
            pass

        return cmd, ["--nmae"]

    if name == "no_such_command":

        @click.group("cli", **kw)
        def cli():
            pass

        @cli.command("sub")
        def sub():
            pass

        return cli, ["sbu"]

    if name == "bad_option_usage":

        @click.command("cmd", **kw)
        @click.option("--name")
        def cmd(name):
            pass

        return cmd, ["--name"]

    if name == "bad_option_usage_raised":

        @click.command("cmd", **kw)
        def cmd():
            raise click.BadOptionUsage("--name", "Bad option usage.")

        return cmd, []

    if name == "bad_argument_usage_raised":

        @click.command("cmd", **kw)
        def cmd():
            raise click.BadArgumentUsage("Bad argument usage.")

        return cmd, []

    if name == "extra_args":

        @click.command("cmd", **kw)
        @click.argument("arg")
        def cmd(arg):
            pass

        return cmd, ["a", "b"]

    raise AssertionError(name)


@pytest.mark.parametrize(
    "name",
    [
        "missing_option",
        "bad_parameter",
        "bad_parameter_raised",
        "missing_parameter_raised",
        "no_such_option",
        "no_such_command",
        "bad_option_usage",
        "bad_option_usage_raised",
        "bad_argument_usage_raised",
        "extra_args",
    ],
)
def test_all_usage_error_subclasses_styled(name):
    """Requirements: R6, R8. Every UsageError shown with a context is styled."""
    runner = CliRunner()
    base_cmd, args = _scenario(name, None)
    baseline = runner.invoke(base_cmd, args, color=True)
    assert baseline.exit_code == 2
    assert "\x1b" not in baseline.output

    styled_cmd, args = _scenario(name, {"error_prefix_style": {"fg": "red"}})
    styled = runner.invoke(styled_cmd, args, color=True)
    assert styled.exit_code == 2

    if baseline.output.startswith("Error: "):
        # The error reaches show() without a context: nothing is styled.
        assert styled.output == baseline.output
    else:
        assert baseline.output.startswith("Usage: ")
        idx = baseline.output.rfind("\nError: ")
        assert idx != -1
        expected = (
            baseline.output[: idx + 1] + RED + baseline.output[idx + len("\nError:") :]
        )
        assert styled.output == expected

    plain = runner.invoke(styled_cmd, args)
    assert plain.output == baseline.output


def test_plain_usage_error_in_callback():
    """Requirements: R6. A plain UsageError raised in a callback is styled."""

    @click.command("cmd", context_settings={"error_prefix_style": {"fg": "red"}})
    def cmd():
        raise click.UsageError("Something went wrong.")

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Something went wrong.\n"
    )
    assert result.exit_code == 2


def test_bad_option_usage_raised_exact():
    """Requirements: R6. BadOptionUsage raised in a callback: exact output."""

    @click.command("cmd", context_settings={"error_prefix_style": {"fg": "red"}})
    def cmd():
        raise click.BadOptionUsage("--name", "Bad option usage.")

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Bad option usage.\n"
    )


def test_click_exception_not_styled():
    """Requirements: R6. ClickException output stays plain."""

    @click.command("cmd", context_settings={"error_prefix_style": {"fg": "red"}})
    def cmd():
        raise click.ClickException("Something went wrong.")

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == "Error: Something went wrong.\n"
    assert result.exit_code == 1


def test_standalone_mode_false_then_show():
    """Requirements: R6, R2. With standalone_mode=False, a later show() styles."""
    cmd = _arg_cmd({"error_prefix_style": {"fg": "red"}, "color": True})
    result = CliRunner().invoke(cmd, [], standalone_mode=False)
    assert result.output == ""
    exc = result.exception
    assert isinstance(exc, click.MissingParameter)
    f = io.StringIO()
    exc.show(file=f)
    assert f.getvalue() == RED_ARG

    with pytest.raises(click.UsageError) as info:
        cmd.main([], prog_name="cmd", standalone_mode=False)
    f2 = io.StringIO()
    info.value.show(file=f2)
    assert f2.getvalue() == RED_ARG


def test_no_args_is_help_unchanged():
    """Requirements: R6, R1. no_args_is_help output gets no Error label."""

    def make(settings):
        kw = {} if settings is None else {"context_settings": settings}

        @click.command("cmd", no_args_is_help=True, **kw)
        @click.option("--name")
        def cmd(name):
            pass

        return cmd

    base = CliRunner().invoke(make(None), [], color=True)
    styled = CliRunner().invoke(
        make({"error_prefix_style": {"fg": "red"}}), [], color=True
    )
    assert base.output != ""
    assert styled.output == base.output
    assert styled.exit_code == base.exit_code
    assert "Error:" not in styled.output


# R7 ---------------------------------------------------------------------


def test_all_allowed_keys_accepted():
    """Requirements: R7. Every documented key is accepted."""
    style = {
        "fg": "red",
        "bg": "blue",
        "bold": True,
        "dim": True,
        "underline": True,
        "overline": True,
        "italic": True,
        "blink": True,
        "reverse": True,
        "strikethrough": True,
    }
    ctx = click.Context(
        click.Command("cmd"), info_name="cmd", color=True, error_prefix_style=style
    )
    assert ctx.error_prefix_style == style
    f = io.StringIO()
    click.UsageError("oops", ctx).show(file=f)
    assert f.getvalue().endswith(click.style("Error:", **style) + " oops\n")


@pytest.mark.parametrize("bad", ["colour", "text", "reset", "color", "foo"])
def test_invalid_key_raises_type_error(bad):
    """Requirements: R7. Unknown keys raise TypeError at construction."""
    ok = click.Context(click.Command("cmd"), error_prefix_style={"fg": "red"})
    assert ok.error_prefix_style == {"fg": "red"}
    value = True if bad == "reset" else "red"
    with pytest.raises(TypeError):
        click.Context(click.Command("cmd"), error_prefix_style={bad: value})
    with pytest.raises(TypeError):
        click.Context(
            click.Command("cmd"), error_prefix_style={"fg": "red", bad: value}
        )


@pytest.mark.parametrize("bad", ["red", ["fg"], 42, ("fg", "red")])
def test_non_mapping_raises_type_error(bad):
    """Requirements: R7. A non-mapping value raises TypeError."""
    ok = click.Context(click.Command("cmd"), error_prefix_style={})
    assert ok.error_prefix_style == {}
    with pytest.raises(TypeError):
        click.Context(click.Command("cmd"), error_prefix_style=bad)


@pytest.mark.parametrize(
    "style",
    [{"fg": "not-a-color"}, {"bg": "nope"}, {"fg": 256}, {"fg": (1, 2)}],
)
def test_invalid_color_raises_value_error(style):
    """Requirements: R7. Invalid color values raise ValueError at construction."""
    with pytest.raises(ValueError):
        click.Context(click.Command("cmd"), error_prefix_style=style)


def test_invalid_setting_via_context_settings_raises_at_construction():
    """Requirements: R7. Validation happens when the context is made."""
    cmd = click.Command("cmd", context_settings={"error_prefix_style": {"fg": "nope"}})
    with pytest.raises(ValueError):
        cmd.make_context("cmd", [])
    cmd2 = click.Command(
        "cmd", context_settings={"error_prefix_style": {"colour": "red"}}
    )
    good = click.Command("cmd", context_settings={"error_prefix_style": {"fg": "red"}})
    assert good.make_context("cmd", []).error_prefix_style == {"fg": "red"}
    with pytest.raises(TypeError):
        cmd2.make_context("cmd", [])


def test_child_invalid_setting_raises():
    """Requirements: R7, R5. Child context validation also happens eagerly."""
    parent = click.Context(click.Command("cmd"), error_prefix_style={"fg": "red"})
    with pytest.raises(ValueError):
        click.Context(
            click.Command("sub"), parent=parent, error_prefix_style={"fg": "zzz"}
        )
    with pytest.raises(TypeError):
        click.Context(
            click.Command("sub"), parent=parent, error_prefix_style={"text": "x"}
        )


def test_compat_positional_args_and_signature():
    """Requirements: R7, R1. Parameter is last, defaults to None; info dict same."""
    params = list(inspect.signature(click.Context.__init__).parameters.values())
    assert params[-1].name == "error_prefix_style"
    assert params[-1].default is None
    assert params[-2].name == "show_default"
    cmd = click.Command("cmd")
    base_keys = set(click.Context(cmd, None, "cmd").to_info_dict().keys())
    ctx = click.Context(cmd, None, "cmd", error_prefix_style={"fg": "red"})
    assert set(ctx.to_info_dict().keys()) == base_keys


# R8 ---------------------------------------------------------------------


def test_no_ctx_usage_error_not_styled():
    """Requirements: R8. Without a context nothing is styled."""
    f = io.StringIO()
    click.UsageError("oops").show(file=f)
    assert f.getvalue() == "Error: oops\n"
    ctx = click.Context(
        click.Command("cmd"),
        info_name="cmd",
        color=True,
        error_prefix_style={"fg": "red"},
    )
    f2 = io.StringIO()
    click.UsageError("oops", ctx).show(file=f2)
    assert f2.getvalue().endswith(RED + " oops\n")


def test_no_ctx_usage_error_with_runner_color():
    """Requirements: R8. A no-context error inside a styled command is plain."""
    out = io.StringIO()

    @click.command(
        "cmd", context_settings={"error_prefix_style": {"fg": "red"}, "color": True}
    )
    def cmd():
        click.UsageError("oops").show(file=out)

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.exit_code == 0
    assert out.getvalue() == "Error: oops\n"
