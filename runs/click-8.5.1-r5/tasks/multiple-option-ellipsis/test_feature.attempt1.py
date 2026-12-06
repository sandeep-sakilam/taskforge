import click
from click.testing import CliRunner


def _make_cli(context_settings=None):
    kwargs = {}
    if context_settings is not None:
        kwargs["context_settings"] = context_settings

    @click.command(**kwargs)
    @click.option("-t", "--tag", multiple=True, help="Add a tag.")
    @click.option("--name", help="A name.")
    def cli(tag, name):
        pass

    return cli


ENABLED_HELP = (
    "Usage: cli [OPTIONS]\n"
    "\n"
    "Options:\n"
    "  -t, --tag TEXT...  Add a tag.\n"
    "  --name TEXT        A name.\n"
    "  --help             Show this message and exit.\n"
)

DEFAULT_HELP = (
    "Usage: cli [OPTIONS]\n"
    "\n"
    "Options:\n"
    "  -t, --tag TEXT  Add a tag.\n"
    "  --name TEXT     A name.\n"
    "  --help          Show this message and exit.\n"
)


def _spec(opt, **ctx_kwargs):
    cmd = click.Command("cli", params=[opt])
    ctx = click.Context(cmd, **ctx_kwargs)
    return opt.get_help_spec(ctx)


def test_context_settings_enabled_help_output():
    """Requirements: R1. Only the multiple option gets the ellipsis."""
    cli = _make_cli({"show_multiple_ellipsis": True})
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == ENABLED_HELP


def test_enabled_parsing_unchanged():
    """Requirements: R1. Parsing of multiple options still collects a tuple."""
    seen = {}

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("-t", "--tag", multiple=True)
    def cli(tag):
        seen["tag"] = tag

    result = CliRunner().invoke(cli, ["-t", "a", "--tag", "b"])
    assert result.exception is None
    assert seen["tag"] == ("a", "b")


def test_enabled_alignment_with_long_other_option():
    """Requirements: R1. Column alignment uses the longest spec as usual."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--tag", multiple=True, help="Tag.")
    @click.option("--a-very-long-name", help="Long.")
    def cli(tag, a_very_long_name):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --tag TEXT...            Tag.\n"
        "  --a-very-long-name TEXT  Long.\n"
        "  --help                   Show this message and exit.\n"
    )


def test_setting_missing_output_unchanged():
    """Requirements: R2, R3. Without the setting help is unchanged and the
    context attribute is None."""
    cli = _make_cli()
    result = CliRunner().invoke(cli, ["--help"])
    assert result.output == DEFAULT_HELP
    assert click.Context(cli).show_multiple_ellipsis is None


def test_setting_none_output_unchanged():
    """Requirements: R2."""
    cli = _make_cli({"show_multiple_ellipsis": None})
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert result.output == DEFAULT_HELP


def test_setting_false_output_unchanged():
    """Requirements: R2."""
    cli = _make_cli({"show_multiple_ellipsis": False})
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert result.output == DEFAULT_HELP


def test_help_record_unchanged_when_false_or_none():
    """Requirements: R2, R4. get_help_record/get_help_spec return the old values
    when the setting is not true."""
    opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
    cmd = click.Command("cmd", params=[opt])
    for value in (None, False):
        ctx = click.Context(cmd, show_multiple_ellipsis=value)
        assert opt.get_help_record(ctx) == ("-t, --tag TEXT", "Add a tag.")
        assert opt.get_help_spec(ctx) == "-t, --tag TEXT"
    ctx = click.Context(cmd)
    assert opt.get_help_record(ctx) == ("-t, --tag TEXT", "Add a tag.")
    assert ctx.show_multiple_ellipsis is None


def test_group_setting_inherited_by_subcommand_help():
    """Requirements: R3."""

    @click.group(context_settings={"show_multiple_ellipsis": True})
    def cli():
        pass

    @cli.command()
    @click.option("--tag", multiple=True)
    def sub(tag):
        pass

    result = CliRunner().invoke(cli, ["sub", "--help"])
    assert result.exception is None
    assert result.output == (
        "Usage: cli sub [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --tag TEXT...\n"
        "  --help         Show this message and exit.\n"
    )


def test_context_attribute_inheritance():
    """Requirements: R3."""

    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--tag", multiple=True)
    def sub(tag):
        pass

    parent = click.Context(cli, show_multiple_ellipsis=True)
    assert parent.show_multiple_ellipsis is True
    assert click.Context(sub, parent=parent).show_multiple_ellipsis is True
    parent2 = click.Context(cli, show_multiple_ellipsis=True)
    child = click.Context(sub, parent=parent2, show_multiple_ellipsis=False)
    assert child.show_multiple_ellipsis is False
    assert click.Context(cli).show_multiple_ellipsis is None
    assert click.Context(sub, parent=click.Context(cli)).show_multiple_ellipsis is None


def test_child_explicit_false_beats_parent_true_in_help():
    """Requirements: R3. An explicit False on a subcommand wins over the group."""

    @click.group(context_settings={"show_multiple_ellipsis": True})
    def cli():
        pass

    @cli.command(context_settings={"show_multiple_ellipsis": False})
    @click.option("--tag", multiple=True)
    def sub(tag):
        pass

    result = CliRunner().invoke(cli, ["sub", "--help"])
    assert result.exception is None
    assert result.output == (
        "Usage: cli sub [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  --tag TEXT\n"
        "  --help      Show this message and exit.\n"
    )

    opt = sub.params[0]
    parent = click.Context(cli, show_multiple_ellipsis=True)
    child = click.Context(sub, parent=parent, show_multiple_ellipsis=False)
    assert opt.get_help_spec(child) == "--tag TEXT"
    assert opt.get_help_spec(click.Context(sub, parent=parent)) == "--tag TEXT..."


def test_child_explicit_true_under_unset_parent():
    """Requirements: R3. Only the child that opts in and its descendants show it."""

    @click.group()
    @click.option("--top", multiple=True)
    def cli(top):
        pass

    @cli.group(context_settings={"show_multiple_ellipsis": True})
    @click.option("--gtag", multiple=True)
    def mid(gtag):
        pass

    @mid.command()
    @click.option("--tag", multiple=True)
    def leaf(tag):
        pass

    root = click.Context(cli)
    mid_ctx = click.Context(mid, parent=root, show_multiple_ellipsis=True)
    leaf_ctx = click.Context(leaf, parent=mid_ctx)
    assert root.show_multiple_ellipsis is None
    assert mid_ctx.show_multiple_ellipsis is True
    assert leaf_ctx.show_multiple_ellipsis is True
    assert cli.params[0].get_help_spec(root) == "--top TEXT"

    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exception is None
    assert "  --top TEXT  " in result.output
    assert "..." not in result.output
    result = runner.invoke(cli, ["mid", "leaf", "--help"])
    assert result.exception is None
    assert "  --tag TEXT...\n" in result.output
    result = runner.invoke(cli, ["mid", "--help"])
    assert result.exception is None
    assert "  --gtag TEXT...  " in result.output


def test_show_default_inheritance_unchanged():
    """Requirements: R3. show_default inheritance still works alongside it."""
    cmd = click.Command("cli")
    parent = click.Context(cmd, show_default=True, show_multiple_ellipsis=True)
    child = click.Context(cmd, parent=parent)
    assert child.show_default is True
    assert child.show_multiple_ellipsis is True
    child2 = click.Context(cmd, parent=parent, show_default=False)
    assert child2.show_default is False
    assert child2.show_multiple_ellipsis is True


def test_help_record_and_spec_direct():
    """Requirements: R4."""
    opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.get_help_record(ctx) == ("-t, --tag TEXT...", "Add a tag.")
    assert opt.get_help_spec(ctx) == "-t, --tag TEXT..."


def test_make_metavar_unchanged():
    """Requirements: R4. make_metavar does not get the ellipsis."""
    opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.make_metavar(ctx) == "TEXT"
    named = click.Option(["--tag"], multiple=True, metavar="NAME")
    ctx2 = click.Context(click.Command("c", params=[named]), show_multiple_ellipsis=True)
    assert named.make_metavar(ctx2) == "NAME"


def test_hidden_option_spec_includes_ellipsis():
    """Requirements: R4. Hidden options still have no record, but the spec has it."""
    opt = click.Option(["--tag"], multiple=True, hidden=True)
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    assert opt.get_help_record(ctx) is None
    assert opt.get_help_spec(ctx) == "--tag TEXT..."


def test_help_record_with_extra_help():
    """Requirements: R4. Help extras are unaffected, spec gets the ellipsis."""
    opt = click.Option(["--tag"], multiple=True, required=True, help="Tags.")
    cmd = click.Command("cmd", params=[opt])
    ctx = click.Context(cmd, show_multiple_ellipsis=True)
    plain = opt.get_help_record(click.Context(cmd))
    record = opt.get_help_record(ctx)
    assert record == ("--tag TEXT...", plain[1])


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
    """Requirements: R5. The ellipsis follows the type metavar in help output."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--num", multiple=True, type=int, help="Numbers.")
    def cli(num):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert "  --num INTEGER...  Numbers.\n" in result.output


def test_nargs_metavar_not_doubled():
    """Requirements: R6."""
    opt = click.Option(["--point"], multiple=True, nargs=2)
    assert _spec(opt, show_multiple_ellipsis=True) == "--point TEXT..."


def test_explicit_metavar_with_ellipsis_not_doubled():
    """Requirements: R6."""
    opt = click.Option(["--f"], multiple=True, metavar="FILES...")
    assert _spec(opt, show_multiple_ellipsis=True) == "--f FILES..."


def test_nargs_not_doubled_in_help_output():
    """Requirements: R6."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--point", multiple=True, nargs=2, help="Point.")
    def cli(point):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert "  --point TEXT...  Point.\n" in result.output
    assert "TEXT......" not in result.output


def test_count_option_unchanged():
    """Requirements: R7."""
    opt = click.Option(["-v", "--verbose"], count=True)
    assert _spec(opt, show_multiple_ellipsis=True) == "-v, --verbose"


def test_multiple_flag_unchanged():
    """Requirements: R7."""
    opt = click.Option(["--flag"], is_flag=True, multiple=True)
    assert _spec(opt, show_multiple_ellipsis=True) == "--flag"


def test_non_multiple_option_unchanged():
    """Requirements: R7."""
    opt = click.Option(["--name"])
    assert _spec(opt, show_multiple_ellipsis=True) == "--name TEXT"
    opt2 = click.Option(["--point"], nargs=2)
    assert _spec(opt2, show_multiple_ellipsis=True) == "--point TEXT..."


def test_bool_secondary_flag_unchanged():
    """Requirements: R7."""
    opt = click.Option(["--x/--no-x"])
    assert _spec(opt, show_multiple_ellipsis=True) == "--x / --no-x"
    opt2 = click.Option(["--x/--no-x"], multiple=True)
    assert _spec(opt2, show_multiple_ellipsis=True) == "--x / --no-x"


def test_arguments_and_usage_unaffected():
    """Requirements: R7, R1. Arguments and the usage line are not affected."""

    @click.command(context_settings={"show_multiple_ellipsis": True})
    @click.option("--tag", multiple=True)
    @click.argument("files", nargs=-1)
    def cli(tag, files):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exception is None
    assert result.output.startswith("Usage: cli [OPTIONS] [FILES]...\n")
    assert "  --tag TEXT...\n" in result.output
    arg = cli.params[1]
    ctx = click.Context(cli, show_multiple_ellipsis=True)
    assert arg.make_metavar(ctx) == "[FILES]..."


def test_error_messages_unaffected():
    """Requirements: R7, R2. Error messages are identical with and without it."""

    def build(settings):
        @click.command(context_settings=settings)
        @click.option("-t", "--tag", multiple=True, required=True)
        @click.option("--mode", multiple=True, type=click.Choice(["a", "b"]))
        def cli(tag, mode):
            pass

        return cli

    runner = CliRunner()
    for args in (["--mode", "a"], ["-t"], ["-t", "x", "--mode", "c"]):
        on = runner.invoke(build({"show_multiple_ellipsis": True}), args)
        off = runner.invoke(build({}), args)
        assert on.exit_code == off.exit_code == 2
        assert on.output == off.output
        assert "..." not in on.output


def test_to_info_dict_unchanged():
    """Requirements: R3. to_info_dict output is not changed by the setting."""
    cmd = click.Command("cli", params=[click.Option(["--tag"], multiple=True)])
    on = click.Context(cmd, show_multiple_ellipsis=True)
    off = click.Context(cmd)
    assert on.to_info_dict() == off.to_info_dict()
