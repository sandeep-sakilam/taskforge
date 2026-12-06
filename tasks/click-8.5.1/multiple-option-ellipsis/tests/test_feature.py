from __future__ import annotations

import click
from click.testing import CliRunner

EXPECTED_ON = (
    "Usage: cli [OPTIONS]\n"
    "\n"
    "Options:\n"
    "  -t, --tag TEXT...  Add a tag.\n"
    "  --name TEXT        A name.\n"
    "  --help             Show this message and exit.\n"
)

EXPECTED_OFF = (
    "Usage: cli [OPTIONS]\n"
    "\n"
    "Options:\n"
    "  -t, --tag TEXT  Add a tag.\n"
    "  --name TEXT     A name.\n"
    "  --help          Show this message and exit.\n"
)


def _make_cli(**kwargs):
    @click.command(**kwargs)
    @click.option("-t", "--tag", multiple=True, help="Add a tag.")
    @click.option("--name", help="A name.")
    def cli(tag, name):
        pass

    return cli


def _spec(opt, **ctx_kwargs):
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, **ctx_kwargs)
    return opt.get_help_spec(ctx)


def test_context_settings_help_output_exact():
    """Requirements: R1."""
    cli = _make_cli(context_settings={"show_multiple_ellipsis": True})
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == EXPECTED_ON


def test_context_settings_only_multiple_option_gets_ellipsis():
    """Requirements: R1, R7. Non-multiple options keep their metavar."""
    cli = _make_cli(context_settings={"show_multiple_ellipsis": True})
    output = CliRunner().invoke(cli, ["--help"]).output
    assert "--name TEXT..." not in output
    assert "  --name TEXT        A name.\n" in output
    assert output.count("...") == 1


def test_context_settings_parsing_unchanged():
    """Requirements: R1. Parsing of multiple options still collects a tuple."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("-t", "--tag", multiple=True, help="Add a tag.")
    def cli(tag):
        click.echo(repr(tag))

    runner = CliRunner()
    result = runner.invoke(cli, ["-t", "a", "--tag", "b"])
    assert result.exit_code == 0
    assert result.output == "('a', 'b')\n"
    help_out = runner.invoke(cli, ["--help"]).output
    assert "  -t, --tag TEXT...  Add a tag.\n" in help_out


def test_default_no_setting_unchanged():
    """Requirements: R2. Without the setting the help is unchanged."""
    on = _make_cli(context_settings={"show_multiple_ellipsis": True})
    assert CliRunner().invoke(on, ["--help"]).output == EXPECTED_ON
    cli = _make_cli()
    assert CliRunner().invoke(cli, ["--help"]).output == EXPECTED_OFF


def test_setting_none_unchanged():
    """Requirements: R2. An explicit None behaves like no setting."""
    cli = _make_cli(context_settings={"show_multiple_ellipsis": None})
    assert CliRunner().invoke(cli, ["--help"]).output == EXPECTED_OFF
    on = _make_cli(context_settings={"show_multiple_ellipsis": True})
    assert CliRunner().invoke(on, ["--help"]).output == EXPECTED_ON


def test_setting_false_unchanged():
    """Requirements: R2. An explicit False behaves like no setting."""
    cli = _make_cli(context_settings={"show_multiple_ellipsis": False})
    assert CliRunner().invoke(cli, ["--help"]).output == EXPECTED_OFF
    on = _make_cli(context_settings={"show_multiple_ellipsis": True})
    assert CliRunner().invoke(on, ["--help"]).output == EXPECTED_ON


def test_help_spec_and_record_unchanged_when_not_true():
    """Requirements: R2, R4. get_help_spec/get_help_record unchanged unless true."""
    opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
    cmd = click.Command("cmd", params=[opt])
    for kwargs in ({}, {"show_multiple_ellipsis": None}, {"show_multiple_ellipsis": False}):
        ctx = click.Context(cmd, **kwargs)
        assert opt.get_help_spec(ctx) == "-t, --tag TEXT"
        assert opt.get_help_record(ctx) == ("-t, --tag TEXT", "Add a tag.")
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.get_help_spec(ctx) == "-t, --tag TEXT..."


def _make_group():
    @click.group(context_settings={"show_multiple_ellipsis": True})
    def cli():
        pass

    @cli.command()
    @click.option("--tag", multiple=True)
    def sub(tag):
        pass

    return cli, sub


def test_group_setting_inherited_by_subcommand_help():
    """Requirements: R3."""
    cli, _ = _make_group()
    result = CliRunner().invoke(cli, ["sub", "--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli sub [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --tag TEXT...\n"
        "  --help         Show this message and exit.\n"
    )


def test_context_attribute_inheritance():
    """Requirements: R3."""
    cli, sub = _make_group()
    parent = click.Context(cli, show_multiple_ellipsis=True)
    assert click.Context(sub, parent=parent).show_multiple_ellipsis is True
    assert (
        click.Context(
            sub, parent=parent, show_multiple_ellipsis=False
        ).show_multiple_ellipsis
        is False
    )
    assert click.Context(cli).show_multiple_ellipsis is None


def test_context_attribute_explicit_values_root():
    """Requirements: R3. Root context keeps the explicit value."""
    cmd = click.Command("cmd")
    assert click.Context(cmd, show_multiple_ellipsis=True).show_multiple_ellipsis is True
    assert (
        click.Context(cmd, show_multiple_ellipsis=False).show_multiple_ellipsis
        is False
    )
    assert click.Context(cmd, show_multiple_ellipsis=None).show_multiple_ellipsis is None


def test_child_explicit_false_beats_parent_true():
    """Requirements: R3. An explicit False child shows no ellipsis."""
    opt = click.Option(["--tag"], multiple=True)
    sub = click.Command("sub", params=[opt])
    cli = click.Group("cli", commands=[sub])
    parent = click.Context(cli, show_multiple_ellipsis=True)
    child = click.Context(sub, parent=parent, show_multiple_ellipsis=False)
    assert opt.get_help_spec(child) == "--tag TEXT"
    inherited = click.Context(sub, parent=parent)
    assert opt.get_help_spec(inherited) == "--tag TEXT..."


def test_middle_group_opt_in_only_affects_descendants():
    """Requirements: R3. Explicit True below an unset root affects only descendants."""

    @click.group()
    @click.option("--top", multiple=True, help="Top tags.")
    def cli(top):
        pass

    @cli.group(context_settings={"show_multiple_ellipsis": True})
    @click.option("--gtag", multiple=True, help="Group tags.")
    def mid(gtag):
        pass

    @mid.command()
    @click.option("--tag", multiple=True, help="Leaf tags.")
    def leaf(tag):
        pass

    runner = CliRunner()
    root_out = runner.invoke(cli, ["--help"]).output
    assert "  --top TEXT  Top tags.\n" in root_out
    assert "TEXT..." not in root_out

    mid_out = runner.invoke(cli, ["mid", "--help"]).output
    assert "  --gtag TEXT...  Group tags.\n" in mid_out

    leaf_out = runner.invoke(cli, ["mid", "leaf", "--help"]).output
    assert "  --tag TEXT...  Leaf tags.\n" in leaf_out

    root_ctx = click.Context(cli)
    mid_ctx = click.Context(mid, parent=root_ctx, show_multiple_ellipsis=True)
    leaf_ctx = click.Context(leaf, parent=mid_ctx)
    assert root_ctx.show_multiple_ellipsis is None
    assert leaf_ctx.show_multiple_ellipsis is True


def test_option_help_record_and_spec():
    """Requirements: R4."""
    opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.get_help_record(ctx) == ("-t, --tag TEXT...", "Add a tag.")
    assert opt.get_help_spec(ctx) == "-t, --tag TEXT..."


def test_make_metavar_unchanged():
    """Requirements: R4. make_metavar does not include the ellipsis."""
    opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.make_metavar(ctx) == "TEXT"
    assert opt.get_help_spec(ctx) == "-t, --tag TEXT..."
    assert opt.make_metavar(ctx) == "TEXT"


def test_hidden_option_spec_has_ellipsis():
    """Requirements: R4. Hidden options return no record, but the spec has '...'."""
    opt = click.Option(["--tag"], multiple=True, hidden=True)
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.get_help_record(ctx) is None
    assert opt.get_help_spec(ctx) == "--tag TEXT..."


def test_help_record_with_extras():
    """Requirements: R4. Extras in the help column are unchanged."""
    opt = click.Option(
        ["--tag"], multiple=True, required=True, help="Add a tag."
    )
    cmd = click.Command("cmd", params=[opt])
    off = opt.get_help_record(click.Context(cmd))
    on = opt.get_help_record(click.Context(cmd, show_multiple_ellipsis=True))
    assert off[0] == "--tag TEXT"
    assert on == ("--tag TEXT...", off[1])


def test_explicit_metavar():
    """Requirements: R5."""
    opt = click.Option(["--tag"], multiple=True, metavar="NAME")
    assert _spec(opt, show_multiple_ellipsis=True) == "--tag NAME..."
    assert _spec(opt) == "--tag NAME"


def test_choice_metavar():
    """Requirements: R5."""
    opt = click.Option(["--mode"], multiple=True, type=click.Choice(["a", "b"]))
    assert _spec(opt, show_multiple_ellipsis=True) == "--mode [a|b]..."
    assert _spec(opt) == "--mode [a|b]"


def test_path_metavar():
    """Requirements: R5."""
    opt = click.Option(["--path"], multiple=True, type=click.Path())
    assert _spec(opt, show_multiple_ellipsis=True) == "--path PATH..."
    assert _spec(opt) == "--path PATH"


def test_int_metavar_in_help_output():
    """Requirements: R5. The ellipsis follows the type metavar in --help."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--num", multiple=True, type=int, help="Numbers.")
    @click.option("--mode", multiple=True, type=click.Choice(["a", "b"]), help="M.")
    def cli(num, mode):
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    assert "  --num INTEGER...  Numbers.\n" in out
    assert "  --mode [a|b]...   M.\n" in out


def test_nargs_no_double_ellipsis():
    """Requirements: R6."""
    opt = click.Option(["--point"], multiple=True, nargs=2)
    spec = _spec(opt, show_multiple_ellipsis=True)
    assert spec == "--point TEXT..."
    assert "......" not in spec


def test_explicit_metavar_with_ellipsis_not_doubled():
    """Requirements: R6."""
    opt = click.Option(["--f"], multiple=True, metavar="FILES...")
    assert _spec(opt, show_multiple_ellipsis=True) == "--f FILES..."
    # A non-ellipsis multiple option in the same setting still gets one.
    other = click.Option(["--g"], multiple=True, metavar="FILES")
    assert _spec(other, show_multiple_ellipsis=True) == "--g FILES..."


def test_nargs_help_output():
    """Requirements: R6. Exactly one trailing '...' in --help output."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--point", multiple=True, nargs=2, help="A point.")
    @click.option("--tag", multiple=True, help="A tag.")
    def cli(point, tag):
        pass

    out = CliRunner().invoke(cli, ["--help"]).output
    assert "  --point TEXT...  A point.\n" in out
    assert "  --tag TEXT...    A tag.\n" in out
    assert "......" not in out


def test_count_option_unchanged():
    """Requirements: R7."""
    opt = click.Option(["-v", "--verbose"], count=True)
    assert _spec(opt, show_multiple_ellipsis=True) == "-v, --verbose"
    multi = click.Option(["--tag"], multiple=True)
    assert _spec(multi, show_multiple_ellipsis=True) == "--tag TEXT..."


def test_flag_multiple_unchanged():
    """Requirements: R7."""
    opt = click.Option(["--flag"], is_flag=True, multiple=True)
    assert _spec(opt, show_multiple_ellipsis=True) == "--flag"
    multi = click.Option(["--tag"], multiple=True)
    assert _spec(multi, show_multiple_ellipsis=True) == "--tag TEXT..."


def test_non_multiple_option_unchanged():
    """Requirements: R7."""
    opt = click.Option(["--name"])
    assert _spec(opt, show_multiple_ellipsis=True) == "--name TEXT"
    multi = click.Option(["--name"], multiple=True)
    assert _spec(multi, show_multiple_ellipsis=True) == "--name TEXT..."


def test_bool_flag_secondary_unchanged():
    """Requirements: R7. Bool flags with secondary options show no metavar."""
    opt = click.Option(["--x/--no-x"])
    assert _spec(opt, show_multiple_ellipsis=True) == "--x / --no-x"
    assert _spec(opt) == "--x / --no-x"
    multi = click.Option(["--y"], multiple=True)
    assert _spec(multi, show_multiple_ellipsis=True) == "--y TEXT..."


def test_arguments_and_usage_unaffected():
    """Requirements: R1, R7. Usage line and arguments are not affected."""
    arg = click.Argument(["files"], nargs=-1)
    opt = click.Option(["--tag"], multiple=True)
    cmd = click.Command("cli", params=[opt, arg])
    off = click.Context(cmd, info_name="cli")
    on = click.Context(cmd, info_name="cli", show_multiple_ellipsis=True)
    assert arg.make_metavar(on) == arg.make_metavar(off)
    assert arg.get_help_record(on) == arg.get_help_record(off)
    assert cmd.get_usage(on) == cmd.get_usage(off)
    assert opt.get_help_spec(on) == "--tag TEXT..."


def test_error_messages_unaffected():
    """Requirements: R1. Error messages do not include the ellipsis."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--tag", multiple=True, required=True)
    @click.option("--mode", multiple=True, type=click.Choice(["a", "b"]))
    def cli(tag, mode):
        pass

    @click.command()
    @click.option("--tag", multiple=True, required=True)
    @click.option("--mode", multiple=True, type=click.Choice(["a", "b"]))
    def plain(tag, mode):
        pass

    runner = CliRunner()
    on = runner.invoke(cli, [])
    off = runner.invoke(plain, [])
    assert on.exit_code == off.exit_code == 2
    assert on.output == off.output.replace("plain", "cli")

    on = runner.invoke(cli, ["--tag", "x", "--mode", "c"])
    off = runner.invoke(plain, ["--tag", "x", "--mode", "c"])
    assert on.exit_code == off.exit_code == 2
    assert on.output == off.output.replace("plain", "cli")

    help_out = runner.invoke(cli, ["--help"]).output
    assert "--tag TEXT..." in help_out
