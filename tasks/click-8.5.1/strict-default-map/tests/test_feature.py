"""Acceptance tests for the ``strict_default_map`` context setting."""

import pytest

import click
from click.testing import CliRunner


def _port_cli(**context_settings):
    @click.command(context_settings=context_settings)
    @click.option("--port", default=80)
    def cli(port):
        click.echo(port)

    return cli


def _group_cli(group_settings=None, serve_settings=None, calls=None):
    @click.group(context_settings=group_settings or {})
    @click.option("--verbose/--quiet", default=False)
    def cli(verbose):
        if calls is not None:
            calls.append(("cli", verbose))

    @cli.command(context_settings=serve_settings or {})
    @click.option("--port", default=80)
    def serve(port):
        if calls is not None:
            calls.append(("serve", port))
        click.echo(port)

    @cli.command()
    @click.option("--level", default=1)
    def other(level):
        click.echo(level)

    return cli


SINGLE_PROT_OUTPUT = (
    "Usage: cli [OPTIONS]\n"
    "Try 'cli --help' for help.\n"
    "\n"
    "Error: Unknown key in default map: 'prot'.\n"
)


# R1 ---------------------------------------------------------------------


def test_default_off_ignores_unknown_key():
    """Requirements: R1. Without opting in, typos are ignored and the attribute is False."""
    cli = _port_cli(default_map={"prot": 8080})
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "80\n"
    ctx = click.Context(cli)
    assert ctx.strict_default_map is False


def test_explicit_false_and_none_resolve_to_bool():
    """Requirements: R1, R6. The resolved value is always a bool."""
    cli = _port_cli()
    assert click.Context(cli, strict_default_map=None).strict_default_map is False
    assert click.Context(cli, strict_default_map=False).strict_default_map is False
    assert click.Context(cli, strict_default_map=True).strict_default_map is True


def test_default_off_with_main_and_group():
    """Requirements: R1. Groups without the setting keep ignoring unknown keys."""
    cli = _group_cli()
    result = CliRunner().invoke(
        cli, ["serve"], default_map={"verbos": True, "serve": {"prot": 1}}
    )
    assert result.exit_code == 0
    assert result.output == "80\n"
    ctx = cli.make_context("cli", ["serve"], default_map={"verbos": True})
    assert ctx.strict_default_map is False


def test_to_info_dict_unchanged():
    """Requirements: R1. The new setting is not added to to_info_dict()."""
    cli = _port_cli()
    strict = click.Context(cli, strict_default_map=True)
    assert strict.strict_default_map is True
    info_strict = strict.to_info_dict()
    info_plain = click.Context(cli).to_info_dict()
    assert set(info_strict) == set(info_plain)
    assert "strict_default_map" not in info_strict


# R2 ---------------------------------------------------------------------


def test_strict_single_unknown_key_output():
    """Requirements: R2. Exact usage error output and exit code."""
    calls = []

    @click.command(
        context_settings={"default_map": {"prot": 8080}, "strict_default_map": True}
    )
    @click.option("--port", default=80)
    def cli(port):
        calls.append(port)
        click.echo(port)

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, SystemExit)
    assert result.exit_code == 2
    assert result.output == SINGLE_PROT_OUTPUT
    assert calls == []


def test_strict_standalone_false_raises_usage_error():
    """Requirements: R2. The exception is exactly click.UsageError with the context."""
    calls = []

    @click.command(
        context_settings={"default_map": {"prot": 8080}, "strict_default_map": True}
    )
    @click.option("--port", default=80)
    def cli(port):
        calls.append(port)

    with pytest.raises(click.UsageError) as exc_info:
        cli.main([], prog_name="cli", standalone_mode=False)

    exc = exc_info.value
    assert type(exc) is click.UsageError
    assert str(exc) == "Unknown key in default map: 'prot'."
    assert exc.ctx is not None
    assert exc.ctx.command is cli
    assert exc.ctx.info_name == "cli"
    assert calls == []


def test_strict_via_main_kwargs():
    """Requirements: R2. The setting can be passed through main() (CliRunner extra)."""
    cli = _port_cli()
    result = CliRunner().invoke(
        cli, [], default_map={"prot": 8080}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output == SINGLE_PROT_OUTPUT


def test_strict_via_make_context():
    """Requirements: R2. make_context(..., strict_default_map=True) raises UsageError."""
    cli = _port_cli()
    with pytest.raises(click.UsageError) as exc_info:
        cli.make_context(
            "cli", [], default_map={"prot": 8080}, strict_default_map=True
        )
    assert type(exc_info.value) is click.UsageError
    assert str(exc_info.value) == "Unknown key in default map: 'prot'."
    assert exc_info.value.ctx.command is cli


def test_strict_known_key_is_used():
    """Requirements: R2, R4. A known key in strict mode works normally."""
    cli = _port_cli(default_map={"port": 8080}, strict_default_map=True)
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "8080\n"


# R3 ---------------------------------------------------------------------


def test_plural_message_in_map_order():
    """Requirements: R3. Several unknown keys in one error, plural form, map order."""
    cli = _port_cli()
    result = CliRunner().invoke(
        cli, [], default_map={"a": 1, "port": 5, "b": 2}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Unknown keys in default map: 'a', 'b'.\n"
    )


def test_plural_order_follows_map_not_sorted():
    """Requirements: R3. Order follows the mapping's iteration order."""
    cli = _port_cli()
    with pytest.raises(click.UsageError) as exc_info:
        cli.main(
            [],
            prog_name="cli",
            standalone_mode=False,
            default_map={"zeta": 1, "alpha": 2, "mid": 3},
            strict_default_map=True,
        )
    assert type(exc_info.value) is click.UsageError
    assert str(exc_info.value) == (
        "Unknown keys in default map: 'zeta', 'alpha', 'mid'."
    )


def test_non_string_key_uses_repr():
    """Requirements: R3. Non-string keys never match and are reported with repr()."""
    cli = _port_cli()
    result = CliRunner().invoke(
        cli, [], default_map={1: "x"}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output.endswith("Error: Unknown key in default map: 1.\n")

    result = CliRunner().invoke(
        cli, [], default_map={1: "x", "prot": 2}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output.endswith("Error: Unknown keys in default map: 1, 'prot'.\n")


def test_unknown_key_with_none_value_reported():
    """Requirements: R3. A None value does not hide an unknown key."""
    cli = _port_cli()
    result = CliRunner().invoke(
        cli, [], default_map={"prot": None}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output == SINGLE_PROT_OUTPUT


# R4 ---------------------------------------------------------------------


def test_group_accepts_params_and_subcommand_names():
    """Requirements: R4. Group param names and subcommand names are known keys."""
    cli = _group_cli(group_settings={"strict_default_map": True})
    result = CliRunner().invoke(
        cli, ["serve"], default_map={"verbose": True, "serve": {"port": 9000}}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "9000\n"

    bad = CliRunner().invoke(cli, ["serve"], default_map={"verbos": True})
    assert bad.exit_code == 2
    assert bad.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Unknown key in default map: 'verbos'.\n"
    )


def test_help_version_and_unexposed_params_are_known():
    """Requirements: R4. expose_value=False params, help and version are known keys."""

    @click.command()
    @click.option("--port", default=80)
    @click.option("--secret", default="s", expose_value=False)
    @click.version_option("1.0")
    def cli(port):
        click.echo(port)

    result = CliRunner().invoke(
        cli,
        [],
        default_map={"port": 1, "secret": "x", "help": False, "version": False},
        strict_default_map=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "1\n"

    bad = CliRunner().invoke(
        cli,
        [],
        default_map={"help": False, "helps": False},
        strict_default_map=True,
    )
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'helps'.\n")


def test_hidden_command_and_uninvoked_subcommand_are_known():
    """Requirements: R4. Hidden and not-invoked subcommands are known; their maps unchecked."""
    cli = _group_cli(group_settings={"strict_default_map": True})

    @cli.command(hidden=True)
    def secret():
        pass

    result = CliRunner().invoke(
        cli,
        ["serve"],
        default_map={"secret": {"prot": 1}, "other": {"bogus": 2}},
    )
    assert result.exit_code == 0, result.output
    assert result.output == "80\n"

    bad = CliRunner().invoke(
        cli, ["serve"], default_map={"secret": {}, "secrets": {}}
    )
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'secrets'.\n")


def test_command_collection_sources_are_known():
    """Requirements: R4. CommandCollection source commands count as known keys."""

    @click.group()
    def g1():
        pass

    @g1.command()
    @click.option("--x", default=0)
    def one(x):
        click.echo(f"one {x}")

    @click.group()
    def g2():
        pass

    @g2.command()
    @click.option("--y", default=0)
    def two(y):
        click.echo(f"two {y}")

    cli = click.CommandCollection(name="cli", sources=[g1, g2])
    result = CliRunner().invoke(
        cli,
        ["one"],
        default_map={"one": {"x": 3}, "two": {"y": 4}},
        strict_default_map=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "one 3\n"

    bad = CliRunner().invoke(
        cli,
        ["two"],
        default_map={"two": {"y": 4}, "three": {}},
        strict_default_map=True,
    )
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'three'.\n")


def test_lazy_group_get_command_is_used():
    """Requirements: R4. Names resolved by get_command count even if not listed."""

    @click.command()
    @click.option("--level", default=0)
    def lazy(level):
        click.echo(f"lazy {level}")

    @click.command()
    def serve():
        click.echo("serve")

    class LazyGroup(click.Group):
        def list_commands(self, ctx):
            return ["serve"]

        def get_command(self, ctx, cmd_name):
            if cmd_name == "lazy":
                return lazy
            if cmd_name == "serve":
                return serve
            return None

    @click.group(cls=LazyGroup)
    def cli():
        pass

    result = CliRunner().invoke(
        cli,
        ["serve"],
        default_map={"lazy": {"level": 2}},
        strict_default_map=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "serve\n"

    result = CliRunner().invoke(
        cli,
        ["lazy"],
        default_map={"lazy": {"level": 2}},
        strict_default_map=True,
    )
    assert result.exit_code == 0, result.output
    assert result.output == "lazy 2\n"

    bad = CliRunner().invoke(
        cli, ["serve"], default_map={"lazzy": {}}, strict_default_map=True
    )
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'lazzy'.\n")


def test_keys_compared_exactly_with_param_name():
    """Requirements: R4. Keys must equal the param name; dashes and prefixes are unknown."""

    @click.command()
    @click.option("--port-number", default=80)
    def cli(port_number):
        click.echo(port_number)

    ok = CliRunner().invoke(
        cli, [], default_map={"port_number": 5}, strict_default_map=True
    )
    assert ok.exit_code == 0, ok.output
    assert ok.output == "5\n"

    bad = CliRunner().invoke(
        cli, [], default_map={"port-number": 5}, strict_default_map=True
    )
    assert bad.exit_code == 2
    assert bad.output.endswith(
        "Error: Unknown key in default map: 'port-number'.\n"
    )

    bad = CliRunner().invoke(
        cli, [], default_map={"--port-number": 5}, strict_default_map=True
    )
    assert bad.exit_code == 2
    assert bad.output.endswith(
        "Error: Unknown key in default map: '--port-number'.\n"
    )


def test_token_normalize_func_not_applied():
    """Requirements: R4. token_normalize_func is not applied to default map keys."""
    cli = _port_cli(token_normalize_func=lambda s: s.lower())
    result = CliRunner().invoke(
        cli, [], default_map={"PORT": 5}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output.endswith("Error: Unknown key in default map: 'PORT'.\n")


def test_plain_command_does_not_know_command_names():
    """Requirements: R4. A plain Command does not accept other command names as keys."""
    cli = _group_cli()

    @click.command()
    @click.option("--port", default=80)
    def single(port):
        click.echo(port)

    result = CliRunner().invoke(
        single,
        [],
        default_map={"serve": {}, "single": {}},
        strict_default_map=True,
        prog_name="single",
    )
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Unknown keys in default map: 'serve', 'single'.\n"
    )
    assert cli.get_command(None, "serve") is not None


def test_chained_group_subcommands():
    """Requirements: R4, R5. Chained group: names known, each nested map checked."""
    calls = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command()
    @click.option("--x", default=0)
    def a(x):
        calls.append(("a", x))

    @cli.command()
    @click.option("--y", default=0)
    def b(y):
        calls.append(("b", y))

    ok = CliRunner().invoke(
        cli,
        ["a", "b"],
        default_map={"a": {"x": 1}, "b": {"y": 2}},
        strict_default_map=True,
    )
    assert ok.exit_code == 0, ok.output
    assert calls == [("a", 1), ("b", 2)]

    bad = CliRunner().invoke(
        cli,
        ["a", "b"],
        default_map={"a": {"x": 1}, "b": {"prot": 2}},
        strict_default_map=True,
    )
    assert bad.exit_code == 2
    assert "Usage: cli b [OPTIONS]" in bad.output
    assert bad.output.endswith("Error: Unknown key in default map: 'prot'.\n")


# R5 ---------------------------------------------------------------------


def test_nested_map_checked_in_subcommand_context():
    """Requirements: R5. The nested map error uses the subcommand's usage; group ran first."""
    calls = []
    cli = _group_cli(group_settings={"strict_default_map": True}, calls=calls)
    result = CliRunner().invoke(cli, ["serve"], default_map={"serve": {"prot": 1}})
    assert result.exit_code == 2
    assert result.output.endswith(
        "Usage: cli serve [OPTIONS]\n"
        "Try 'cli serve --help' for help.\n"
        "\n"
        "Error: Unknown key in default map: 'prot'.\n"
    )
    assert calls == [("cli", False)]


def test_nested_error_context_is_subcommand():
    """Requirements: R5. In standalone_mode=False the error's ctx is the subcommand's."""
    cli = _group_cli(group_settings={"strict_default_map": True})
    with pytest.raises(click.UsageError) as exc_info:
        cli.main(
            ["serve"],
            prog_name="cli",
            standalone_mode=False,
            default_map={"serve": {"prot": 1}},
        )
    exc = exc_info.value
    assert type(exc) is click.UsageError
    assert str(exc) == "Unknown key in default map: 'prot'."
    assert exc.ctx.info_name == "serve"
    assert exc.ctx.parent is not None
    assert exc.ctx.parent.info_name == "cli"


def test_no_nested_map_means_no_check():
    """Requirements: R5. A subcommand without an entry has default_map None: no error."""
    cli = _group_cli(group_settings={"strict_default_map": True})
    result = CliRunner().invoke(cli, ["serve"], default_map={"verbose": True})
    assert result.exit_code == 0, result.output
    assert result.output == "80\n"

    result = CliRunner().invoke(cli, ["serve"])
    assert result.exit_code == 0, result.output

    ctx = _port_cli().make_context("cli", [], strict_default_map=True)
    assert ctx.strict_default_map is True
    assert ctx.default_map is None


def test_empty_map_never_errors():
    """Requirements: R5, R7. An empty default map raises no error."""
    cli = _port_cli()
    result = CliRunner().invoke(cli, [], default_map={}, strict_default_map=True)
    assert result.exit_code == 0, result.output
    assert result.output == "80\n"

    group = _group_cli(group_settings={"strict_default_map": True})
    result = CliRunner().invoke(group, ["serve"], default_map={"serve": {}})
    assert result.exit_code == 0, result.output
    assert result.output == "80\n"


# R6 ---------------------------------------------------------------------


def test_subcommand_explicit_false_overrides_parent():
    """Requirements: R6. An explicit False on the subcommand wins over the group."""
    cli = _group_cli(
        group_settings={"strict_default_map": True},
        serve_settings={"strict_default_map": False},
    )
    result = CliRunner().invoke(cli, ["serve"], default_map={"serve": {"prot": 1}})
    assert result.exit_code == 0, result.output
    assert result.output == "80\n"

    # The group itself is still strict.
    bad = CliRunner().invoke(cli, ["serve"], default_map={"verbos": True})
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'verbos'.\n")


def test_subcommand_only_strict():
    """Requirements: R6. Strict only on the subcommand: group typos are ignored."""
    cli = _group_cli(serve_settings={"strict_default_map": True})
    bad = CliRunner().invoke(cli, ["serve"], default_map={"serve": {"prot": 1}})
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'prot'.\n")

    ok = CliRunner().invoke(cli, ["serve"], default_map={"verbos": True, "serve": {}})
    assert ok.exit_code == 0, ok.output
    assert ok.output == "80\n"


def test_context_inheritance():
    """Requirements: R6. None inherits from the parent; explicit values win."""
    cli = _group_cli()
    serve = cli.get_command(None, "serve")

    parent = click.Context(cli, strict_default_map=True)
    assert parent.strict_default_map is True
    child = click.Context(serve, parent=parent, info_name="serve")
    assert child.strict_default_map is True
    child_off = click.Context(
        serve, parent=parent, info_name="serve", strict_default_map=False
    )
    assert child_off.strict_default_map is False
    grandchild = click.Context(serve, parent=child_off, info_name="serve")
    assert grandchild.strict_default_map is False

    plain_parent = click.Context(cli)
    assert plain_parent.strict_default_map is False
    assert click.Context(serve, parent=plain_parent).strict_default_map is False
    assert (
        click.Context(
            serve, parent=plain_parent, strict_default_map=True
        ).strict_default_map
        is True
    )


def test_inherited_false_through_middle_group():
    """Requirements: R6. Children of an explicitly non-strict context inherit False."""

    @click.group(context_settings={"strict_default_map": True})
    def cli():
        pass

    @cli.group(context_settings={"strict_default_map": False})
    def mid():
        pass

    @mid.command()
    @click.option("--port", default=80)
    def leaf(port):
        click.echo(port)

    result = CliRunner().invoke(
        cli,
        ["mid", "leaf"],
        default_map={"mid": {"typo": 1, "leaf": {"prot": 2}}},
    )
    assert result.exit_code == 0, result.output
    assert result.output == "80\n"

    bad = CliRunner().invoke(cli, ["mid", "leaf"], default_map={"mdi": {}})
    assert bad.exit_code == 2
    assert bad.output.endswith("Error: Unknown key in default map: 'mdi'.\n")


def test_inherited_true_through_middle_group():
    """Requirements: R6. Strict mode propagates through nested groups."""

    @click.group(context_settings={"strict_default_map": True})
    def cli():
        pass

    @cli.group()
    def mid():
        pass

    @mid.command()
    @click.option("--port", default=80)
    def leaf(port):
        click.echo(port)

    bad = CliRunner().invoke(
        cli, ["mid", "leaf"], default_map={"mid": {"leaf": {"prot": 2}}}
    )
    assert bad.exit_code == 2
    assert "Usage: cli mid leaf [OPTIONS]" in bad.output
    assert bad.output.endswith("Error: Unknown key in default map: 'prot'.\n")


# R7 ---------------------------------------------------------------------


def test_help_unaffected_by_unknown_keys():
    """Requirements: R7. --help prints the normal help page and exits 0."""
    plain = _port_cli()
    expected = CliRunner().invoke(plain, ["--help"])
    assert expected.exit_code == 0

    cli = _port_cli(default_map={"prot": 8080}, strict_default_map=True)
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == expected.output
    assert "Unknown key" not in result.output

    # Without --help the same command does fail.
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.output == SINGLE_PROT_OUTPUT


def test_version_and_subcommand_help_unaffected():
    """Requirements: R7. Eager --version and subcommand --help work with bad keys."""

    @click.command()
    @click.option("--port", default=80)
    @click.version_option("1.0", prog_name="cli")
    def cli(port):
        click.echo(port)

    result = CliRunner().invoke(
        cli, ["--version"], default_map={"prot": 1}, strict_default_map=True
    )
    assert result.exit_code == 0
    assert result.output == "cli, version 1.0\n"

    group = _group_cli(group_settings={"strict_default_map": True})
    result = CliRunner().invoke(
        group, ["serve", "--help"], default_map={"serve": {"prot": 1}}
    )
    assert result.exit_code == 0
    assert "Usage: cli serve [OPTIONS]" in result.output
    assert "Unknown key" not in result.output

    bad = CliRunner().invoke(group, ["serve"], default_map={"serve": {"prot": 1}})
    assert bad.exit_code == 2


def test_missing_required_option_takes_precedence():
    """Requirements: R7. Missing required option is reported instead."""

    @click.command()
    @click.option("--name", required=True)
    def cli(name):
        click.echo(name)

    result = CliRunner().invoke(
        cli, [], default_map={"prot": 1}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert "Error: Missing option '--name'." in result.output
    assert "Unknown key" not in result.output

    result = CliRunner().invoke(
        cli, ["--name", "x"], default_map={"prot": 1}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output.endswith("Error: Unknown key in default map: 'prot'.\n")


def test_extra_argument_error_takes_precedence():
    """Requirements: R7. The unexpected extra argument check runs first."""
    cli = _port_cli()
    result = CliRunner().invoke(
        cli, ["x"], default_map={"prot": 1}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output.endswith("Error: Got unexpected extra argument (x)\n")
    assert "Unknown key" not in result.output

    result = CliRunner().invoke(cli, [], default_map={"prot": 1}, strict_default_map=True)
    assert result.exit_code == 2
    assert result.output == SINGLE_PROT_OUTPUT


def test_bad_parameter_takes_precedence():
    """Requirements: R7. Errors from processing a known key's value come first."""

    @click.command()
    @click.option("--port", default=80, type=int)
    def cli(port):
        click.echo(port)

    result = CliRunner().invoke(
        cli, [], default_map={"port": "abc", "prot": 1}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert "Invalid value for '--port'" in result.output
    assert "Unknown key" not in result.output

    result = CliRunner().invoke(
        cli, [], default_map={"port": "7", "prot": 1}, strict_default_map=True
    )
    assert result.exit_code == 2
    assert result.output == SINGLE_PROT_OUTPUT


def test_resilient_parsing_skips_check():
    """Requirements: R7. resilient_parsing=True never raises the error."""
    cli = _port_cli()
    ctx = cli.make_context(
        "cli",
        [],
        default_map={"prot": 1},
        strict_default_map=True,
        resilient_parsing=True,
    )
    assert ctx.strict_default_map is True
    assert ctx.resilient_parsing is True

    group = _group_cli(group_settings={"strict_default_map": True})
    gctx = group.make_context(
        "cli", ["serve"], default_map={"verbos": 1}, resilient_parsing=True
    )
    assert gctx.strict_default_map is True


def test_group_without_subcommand_checks_own_map():
    """Requirements: R7. invoke_without_command group still checks its map."""

    @click.group(invoke_without_command=True)
    @click.option("--verbose/--quiet", default=False)
    def cli(verbose):
        click.echo("group ran")

    @cli.command()
    def serve():
        pass

    bad = CliRunner().invoke(cli, [], default_map={"verbos": 1}, strict_default_map=True)
    assert bad.exit_code == 2
    assert "group ran" not in bad.output
    assert bad.output.endswith("Error: Unknown key in default map: 'verbos'.\n")

    ok = CliRunner().invoke(
        cli, [], default_map={"verbose": True, "serve": {}}, strict_default_map=True
    )
    assert ok.exit_code == 0, ok.output
    assert ok.output == "group ran\n"


def test_no_args_is_help_comes_first():
    """Requirements: R7. no_args_is_help raises its help error before any check."""

    @click.command(no_args_is_help=True)
    @click.option("--port", default=80)
    def cli(port):
        click.echo(port)

    expected = CliRunner().invoke(cli, [])
    result = CliRunner().invoke(
        cli, [], default_map={"prot": 1}, strict_default_map=True
    )
    assert result.exit_code == expected.exit_code
    assert result.output == expected.output
    assert "Unknown key" not in result.output

    bad = CliRunner().invoke(
        cli, ["--port", "1"], default_map={"prot": 1}, strict_default_map=True
    )
    assert bad.exit_code == 2
    assert bad.output == SINGLE_PROT_OUTPUT
