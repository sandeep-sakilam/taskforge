import io

import pytest

import click
from click.testing import CliRunner

PLAIN_MISSING = (
    "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n"
    "Error: Missing argument 'ARG'.\n"
)
RED_MISSING = (
    "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n"
    "\x1b[31mError:\x1b[0m Missing argument 'ARG'.\n"
)


def _make_cmd(**context_settings):
    kwargs = {}
    if context_settings:
        kwargs["context_settings"] = context_settings

    @click.command("cmd", **kwargs)
    @click.argument("arg")
    def cmd(arg):
        pass

    return cmd


def _styled(plain, label):
    head, sep, tail = plain.rpartition("\nError: ")
    assert sep, plain
    return f"{head}\n{label} {tail}"


def test_default_output_unchanged_with_color():
    """Requirements: R1. No setting means no escape codes even with color."""
    cmd = _make_cmd()
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == PLAIN_MISSING
    assert "\x1b" not in result.output
    assert result.exit_code == 2
    ctx = click.Context(cmd)
    assert ctx.error_prefix_style is None


def test_default_output_unchanged_direct_show_with_color_ctx():
    """Requirements: R1, R8. Context with color but no setting shows plain."""
    cmd = click.Command("cmd")
    ctx = click.Context(cmd, info_name="cmd", color=True)
    assert ctx.error_prefix_style is None
    f = io.StringIO()
    click.UsageError("oops", ctx=ctx).show(file=f)
    assert f.getvalue() == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\nError: oops\n"
    )


def test_default_output_unchanged_runner_default_color():
    """Requirements: R1, R3. Unconfigured output is plain; configured output
    without color is identical."""
    plain = CliRunner().invoke(_make_cmd(), []).output
    assert plain == PLAIN_MISSING
    styled_cmd = _make_cmd(error_prefix_style={"fg": "red"})
    assert CliRunner().invoke(styled_cmd, []).output == plain


def test_red_label_exact_output():
    """Requirements: R2."""
    cmd = _make_cmd(error_prefix_style={"fg": "red"})
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == RED_MISSING
    assert result.exit_code == 2


def test_only_label_is_styled():
    """Requirements: R2. Usage line, hint, space and message are unstyled."""
    cmd = _make_cmd(error_prefix_style={"fg": "red"})
    out = CliRunner().invoke(cmd, [], color=True).output
    lines = out.split("\n")
    assert lines[0] == "Usage: cmd [OPTIONS] ARG"
    assert lines[1] == "Try 'cmd --help' for help."
    assert lines[2] == ""
    assert lines[3] == "\x1b[31mError:\x1b[0m Missing argument 'ARG'."
    assert out.count("\x1b[") == 2


def test_red_label_via_context_kwarg_and_direct_show():
    """Requirements: R2, R3. Passed directly to Context with color=True."""
    cmd = click.Command("cmd")
    ctx = click.Context(
        cmd, info_name="cmd", color=True, error_prefix_style={"fg": "red"}
    )
    f = io.StringIO()
    click.UsageError("oops", ctx=ctx).show(file=f)
    assert f.getvalue() == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m oops\n"
    )


def test_runner_default_color_strips_styling():
    """Requirements: R3."""
    cmd = _make_cmd(error_prefix_style={"fg": "red"})
    result = CliRunner().invoke(cmd, [])
    assert result.output == PLAIN_MISSING
    assert result.exit_code == 2


def test_context_color_false_overrides_runner_color():
    """Requirements: R3."""
    cmd = _make_cmd(error_prefix_style={"fg": "red"}, color=False)
    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == PLAIN_MISSING


def test_context_color_true_overrides_runner_default():
    """Requirements: R3."""
    cmd = _make_cmd(error_prefix_style={"fg": "red"}, color=True)
    result = CliRunner().invoke(cmd, [])
    assert result.output == RED_MISSING


def test_direct_show_color_none_non_tty_and_color_false():
    """Requirements: R3. Non-TTY stream or color=False gives plain text."""
    cmd = click.Command("cmd")
    expected = "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\nError: oops\n"
    for color in (None, False):
        ctx = click.Context(
            cmd, info_name="cmd", color=color, error_prefix_style={"fg": "red"}
        )
        f = io.StringIO()
        click.UsageError("oops", ctx=ctx).show(file=f)
        assert f.getvalue() == expected


def test_style_order_follows_click_style():
    """Requirements: R4."""
    cmd = _make_cmd(error_prefix_style={"bold": True, "fg": "red"})
    out = CliRunner().invoke(cmd, [], color=True).output
    assert out.splitlines()[-1] == "\x1b[31m\x1b[1mError:\x1b[0m Missing argument 'ARG'."
    assert out == (
        "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n"
        "\x1b[31m\x1b[1mError:\x1b[0m Missing argument 'ARG'.\n"
    )


@pytest.mark.parametrize(
    "style",
    [
        {"fg": "red", "bold": True},
        {"underline": True, "bg": "blue", "fg": "green"},
        {"fg": "bright_yellow", "italic": True, "dim": True},
        {"strikethrough": True, "reverse": True, "blink": True, "overline": True},
        {"fg": (255, 0, 0)},
        {"bg": 42},
        {"bold": False},
    ],
)
def test_label_equals_click_style(style):
    """Requirements: R4."""
    cmd = _make_cmd(error_prefix_style=style)
    out = CliRunner().invoke(cmd, [], color=True).output
    expected = _styled(PLAIN_MISSING, click.style("Error:", **style))
    assert out == expected


def test_subcommand_inherits_setting():
    """Requirements: R5."""

    @click.group(context_settings={"error_prefix_style": {"fg": "red"}})
    def cli():
        pass

    @cli.command()
    @click.argument("name")
    def sub(name):
        pass

    result = CliRunner().invoke(cli, ["sub"], color=True)
    assert result.output == (
        "Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Missing argument 'NAME'.\n"
    )
    assert result.exit_code == 2


def test_subcommand_own_setting_wins():
    """Requirements: R5. Child's value replaces the parent's."""

    @click.group(context_settings={"error_prefix_style": {"fg": "red"}})
    def cli():
        pass

    @cli.command(context_settings={"error_prefix_style": {"fg": "green"}})
    @click.argument("name")
    def sub(name):
        pass

    out = CliRunner().invoke(cli, ["sub"], color=True).output
    assert out == (
        "Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n"
        "\x1b[32mError:\x1b[0m Missing argument 'NAME'.\n"
    )


def test_subcommand_setting_not_merged():
    """Requirements: R5. Parent fg red and child bold gives only bold."""

    @click.group(context_settings={"error_prefix_style": {"fg": "red"}})
    def cli():
        pass

    @cli.command(context_settings={"error_prefix_style": {"bold": True}})
    @click.argument("name")
    def sub(name):
        pass

    out = CliRunner().invoke(cli, ["sub"], color=True).output
    assert out.splitlines()[-1] == "\x1b[1mError:\x1b[0m Missing argument 'NAME'."
    assert "\x1b[31m" not in out


def test_subcommand_empty_mapping_disables():
    """Requirements: R5. Explicit {} on child means no codes at all."""

    @click.group(context_settings={"error_prefix_style": {"fg": "red"}})
    def cli():
        pass

    @cli.command(context_settings={"error_prefix_style": {}})
    @click.argument("name")
    def sub(name):
        pass

    out = CliRunner().invoke(cli, ["sub"], color=True).output
    assert out == (
        "Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n"
        "Error: Missing argument 'NAME'.\n"
    )
    assert "\x1b" not in out


def test_empty_mapping_on_root_no_codes():
    """Requirements: R5, R2. Empty mapping emits no codes, not even reset."""
    cmd = _make_cmd(error_prefix_style={})
    out = CliRunner().invoke(cmd, [], color=True).output
    assert out == PLAIN_MISSING
    assert "\x1b" not in out


def test_context_attribute_inheritance():
    """Requirements: R5. Resolved attribute on parent and child contexts."""
    ctx = click.Context(click.Command("cmd"), error_prefix_style={"fg": "red"})
    assert ctx.error_prefix_style == {"fg": "red"}
    child = click.Context(click.Command("sub"), parent=ctx)
    assert child.error_prefix_style == {"fg": "red"}
    grandchild = click.Context(click.Command("g"), parent=child)
    assert grandchild.error_prefix_style == {"fg": "red"}
    own = click.Context(
        click.Command("sub"), parent=ctx, error_prefix_style={"bold": True}
    )
    assert own.error_prefix_style == {"bold": True}
    empty = click.Context(click.Command("sub"), parent=ctx, error_prefix_style={})
    assert empty.error_prefix_style == {}
    assert empty.error_prefix_style is not None
    root = click.Context(click.Command("cmd"))
    assert root.error_prefix_style is None
    assert click.Context(click.Command("c"), parent=root).error_prefix_style is None


def test_group_error_inherits_into_deep_nesting():
    """Requirements: R5, R6. Nested groups inherit; NoSuchCommand is styled."""

    @click.group(context_settings={"error_prefix_style": {"fg": "red"}})
    def cli():
        pass

    @cli.group()
    def inner():
        pass

    @inner.command()
    def leaf():
        pass

    plain_cli = click.Group(
        "cli", commands=[click.Group("inner", commands=[click.Command("leaf")])]
    )
    plain = CliRunner().invoke(plain_cli, ["inner", "nope"], color=True).output
    assert "\x1b" not in plain
    out = CliRunner().invoke(cli, ["inner", "nope"], color=True).output
    assert out == _styled(plain, "\x1b[31mError:\x1b[0m")


def test_plain_usage_error_in_callback():
    """Requirements: R6."""

    @click.command(context_settings={"error_prefix_style": {"fg": "red"}})
    def cmd():
        raise click.UsageError("Something went wrong.")

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == (
        "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n"
        "\x1b[31mError:\x1b[0m Something went wrong.\n"
    )
    assert result.exit_code == 2


def test_click_exception_not_styled():
    """Requirements: R6. ClickException output stays plain."""

    @click.command(context_settings={"error_prefix_style": {"fg": "red"}})
    def cmd():
        raise click.ClickException("Something went wrong.")

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.output == "Error: Something went wrong.\n"
    assert result.exit_code == 1


def _build(kind, settings):
    kwargs = {"context_settings": settings} if settings is not None else {}
    if kind == "bad_parameter":

        @click.command("cmd", **kwargs)
        @click.option("--num", type=int)
        def cmd(num):
            pass

        return cmd, ["--num", "abc"]
    if kind == "missing_option":

        @click.command("cmd", **kwargs)
        @click.option("--name", required=True)
        def cmd(name):
            pass

        return cmd, []
    if kind == "no_such_option":

        @click.command("cmd", **kwargs)
        @click.option("--name")
        def cmd(name):
            pass

        return cmd, ["--nope"]
    if kind == "no_such_command":

        @click.group("cli", **kwargs)
        def cli():
            pass

        @cli.command()
        def sub():
            pass

        return cli, ["nope"]
    if kind == "bad_option_usage":

        @click.command("cmd", **kwargs)
        @click.option("--name")
        def cmd(name):
            pass

        return cmd, ["--name"]
    if kind == "bad_argument_usage":

        @click.command("cmd", **kwargs)
        def cmd():
            raise click.BadArgumentUsage("Bad argument here.")

        return cmd, []
    if kind == "bad_option_usage_raised":

        @click.command("cmd", **kwargs)
        def cmd():
            raise click.BadOptionUsage("name", "Bad option here.")

        return cmd, []
    if kind == "bad_parameter_raised":

        @click.command("cmd", **kwargs)
        def cmd():
            raise click.BadParameter("Bad value.")

        return cmd, []
    if kind == "extra_args":

        @click.command("cmd", **kwargs)
        def cmd():
            pass

        return cmd, ["extra"]
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind",
    [
        "bad_parameter",
        "missing_option",
        "no_such_option",
        "no_such_command",
        "bad_option_usage",
        "bad_argument_usage",
        "bad_option_usage_raised",
        "bad_parameter_raised",
        "extra_args",
    ],
)
def test_all_usage_error_subclasses_styled(kind):
    """Requirements: R6. Every UsageError subclass gets the styled label."""
    plain_cmd, args = _build(kind, None)
    plain = CliRunner().invoke(plain_cmd, args, color=True)
    assert plain.exit_code == 2
    assert "\x1b" not in plain.output

    styled_cmd, args = _build(kind, {"error_prefix_style": {"fg": "red"}})
    result = CliRunner().invoke(styled_cmd, args, color=True)
    assert result.exit_code == 2
    assert result.output == _styled(plain.output, "\x1b[31mError:\x1b[0m")

    no_color = CliRunner().invoke(styled_cmd, args)
    assert no_color.output == plain.output


def test_no_args_is_help_unchanged():
    """Requirements: R6. NoArgsIsHelpError output does not get a label."""

    @click.command("cmd", no_args_is_help=True)
    @click.option("--name")
    def plain_cmd(name):
        pass

    @click.command(
        "cmd",
        no_args_is_help=True,
        context_settings={"error_prefix_style": {"fg": "red"}},
    )
    @click.option("--name")
    def styled_cmd(name):
        pass

    plain = CliRunner().invoke(plain_cmd, [], color=True)
    styled = CliRunner().invoke(styled_cmd, [], color=True)
    assert styled.output == plain.output
    assert styled.exit_code == plain.exit_code
    assert "Error:" not in styled.output


def test_standalone_mode_false_then_show():
    """Requirements: R6. Propagated exception shows with styling via exc.ctx."""
    cmd = _make_cmd(error_prefix_style={"fg": "red"}, color=True)
    with pytest.raises(click.MissingParameter) as exc_info:
        cmd.main([], prog_name="cmd", standalone_mode=False)
    f = io.StringIO()
    exc_info.value.show(file=f)
    assert f.getvalue() == RED_MISSING


def test_invalid_key_raises_type_error():
    """Requirements: R7."""
    ctx = click.Context(click.Command("cmd"), error_prefix_style={"fg": "red"})
    assert ctx.error_prefix_style == {"fg": "red"}
    for key in ("colour", "text", "reset", "color", "foreground"):
        with pytest.raises(TypeError):
            click.Context(click.Command("cmd"), error_prefix_style={key: "red"})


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
    ctx = click.Context(click.Command("cmd"), error_prefix_style=style)
    assert ctx.error_prefix_style == style


def test_non_mapping_raises_type_error():
    """Requirements: R7."""
    ok = click.Context(click.Command("cmd"), error_prefix_style={})
    assert ok.error_prefix_style == {}
    for value in ("red", ["fg", "red"], 1, True):
        with pytest.raises(TypeError):
            click.Context(click.Command("cmd"), error_prefix_style=value)


def test_invalid_color_raises_value_error():
    """Requirements: R7."""
    with pytest.raises(ValueError):
        click.Context(click.Command("cmd"), error_prefix_style={"fg": "not-a-color"})
    with pytest.raises(ValueError):
        click.Context(click.Command("cmd"), error_prefix_style={"bg": "not-a-color"})


def test_invalid_setting_via_context_settings_raises_at_construction():
    """Requirements: R7. Validation happens when the context is made."""
    cmd = click.Command("cmd", context_settings={"error_prefix_style": {"fg": "nope"}})
    with pytest.raises(ValueError):
        cmd.make_context("cmd", [])
    cmd2 = click.Command(
        "cmd", context_settings={"error_prefix_style": {"colour": "red"}}
    )
    with pytest.raises(TypeError):
        cmd2.make_context("cmd", [])


def test_no_ctx_usage_error_not_styled():
    """Requirements: R8. Without a context nothing is styled."""
    f = io.StringIO()
    click.UsageError("oops").show(file=f)
    assert f.getvalue() == "Error: oops\n"
    # A styled context with color enabled styles; the same error without
    # a context does not.
    ctx = click.Context(
        click.Command("cmd"),
        info_name="cmd",
        color=True,
        error_prefix_style={"fg": "red"},
    )
    g = io.StringIO()
    click.UsageError("oops", ctx=ctx).show(file=g)
    assert g.getvalue().endswith("\x1b[31mError:\x1b[0m oops\n")


def test_no_ctx_usage_error_with_runner_color():
    """Requirements: R8. No-context error inside a styled command run is plain."""
    out = io.StringIO()

    @click.command(
        "cmd", context_settings={"error_prefix_style": {"fg": "red"}, "color": True}
    )
    def cmd():
        click.UsageError("oops").show(file=out)

    result = CliRunner().invoke(cmd, [], color=True)
    assert result.exit_code == 0
    assert out.getvalue() == "Error: oops\n"


def test_compat_positional_args_and_info_dict():
    """Requirements: R7, R1. Positional args still work; info dict unchanged."""
    cmd = click.Command("cmd")
    base_keys = set(click.Context(cmd, None, "cmd").to_info_dict().keys())
    ctx = click.Context(cmd, None, "cmd", error_prefix_style={"fg": "red"})
    assert ctx.info_name == "cmd"
    assert ctx.error_prefix_style == {"fg": "red"}
    assert set(ctx.to_info_dict().keys()) == base_keys
    assert "error_prefix_style" not in ctx.to_info_dict()
