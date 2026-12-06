import sys
import types

import pytest

import click
from click.shell_completion import ShellComplete
from click.testing import CliRunner

HELP_OUTPUT = (
    "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
    "\n"
    "Options:\n"
    "  --help  Show this message and exit.\n"
    "\n"
    "Commands:\n"
    "  build   Build the app.\n"
    "  deploy  Deploy the app.\n"
)

DEPLO_OUTPUT = (
    "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
    "Try 'cli --help' for help.\n"
    "\n"
    "Error: No such command 'deplo'. Did you mean 'deploy'?\n"
)


class _ImportRecorder:
    """Meta path finder that records every attempted import of a module
    that is not already in ``sys.modules``."""

    def __init__(self):
        self.names = []

    def find_spec(self, fullname, path=None, target=None):
        self.names.append(fullname)
        return None


@pytest.fixture
def import_log(monkeypatch):
    rec = _ImportRecorder()
    monkeypatch.setattr(sys, "meta_path", [rec, *sys.meta_path])
    return rec.names


@pytest.fixture
def myapp(monkeypatch):
    mod = types.ModuleType("myapp_cmds")

    @click.command(help="Deploy the app.")
    def deploy():
        click.echo("deploying")

    def plain_func():
        pass

    mod.deploy = deploy
    mod.notcmd = 42
    mod.plain_func = plain_func
    monkeypatch.setitem(sys.modules, "myapp_cmds", mod)
    return mod


def _make_cli(lazy, **kwargs):
    @click.group(cls=click.LazyGroup, lazy_subcommands=lazy, **kwargs)
    def cli():
        pass

    @cli.command()
    def build():
        """Build the app."""
        click.echo("building")

    return cli


def _words(cli, args, incomplete):
    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    return [c.value for c in comp.get_completions(args, incomplete)]


# R1


def test_list_commands_sorted_union_without_import(import_log):
    """Requirements: R1. Listing returns sorted eager+lazy names and imports nothing."""
    cli = _make_cli(
        {"zeta": "no_such_module_xyz:cmd", "deploy": "also_missing_abc:deploy"}
    )
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["build", "deploy", "zeta"]
    assert "no_such_module_xyz" not in import_log
    assert "also_missing_abc" not in import_log


def test_list_commands_only_lazy_direct_construction(import_log):
    """Requirements: R1. Direct construction with only lazy entries lists them sorted."""
    cli = click.LazyGroup(
        "cli",
        lazy_subcommands={
            "zeta": "no_such_module_xyz:cmd",
            "deploy": "also_missing_abc:deploy",
        },
    )
    assert isinstance(cli, click.Group)
    assert click.core.LazyGroup is click.LazyGroup
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["deploy", "zeta"]
        # listing twice is stable and still imports nothing
        assert cli.list_commands(ctx) == ["deploy", "zeta"]
    assert import_log == []


def test_list_commands_with_eager_commands_kwarg():
    """Requirements: R1. Eager commands passed via commands= are merged into the listing."""
    cli = click.LazyGroup(
        "cli",
        commands=[click.Command("alpha"), click.Command("omega")],
        lazy_subcommands={"mid": "no_such_module_xyz:mid"},
    )
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["alpha", "mid", "omega"]


# R2


def test_invoke_lazy_subcommand(myapp, import_log):
    """Requirements: R2. Invoking a lazy subcommand imports only that entry."""
    cli = _make_cli(
        {"deploy": "myapp_cmds:deploy", "broken": "no_such_module_xyz:cmd"}
    )
    result = CliRunner().invoke(cli, ["deploy"])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "deploying\n"
    assert "no_such_module_xyz" not in import_log


def test_invoke_eager_subcommand_does_not_import_lazy(import_log):
    """Requirements: R2. Invoking an eager subcommand imports no lazy target."""
    cli = _make_cli({"broken": "no_such_module_xyz:cmd"})
    result = CliRunner().invoke(cli, ["build"])
    assert result.exit_code == 0
    assert result.output == "building\n"
    assert "no_such_module_xyz" not in import_log


def test_invoke_lazy_subcommand_with_args(monkeypatch):
    """Requirements: R2. Arguments are passed to the lazily imported command."""
    mod = types.ModuleType("myapp_args_mod")

    @click.command()
    @click.option("--count", type=int, default=1)
    @click.argument("name")
    def greet(count, name):
        click.echo(f"hi {name} x{count}")

    mod.greet = greet
    monkeypatch.setitem(sys.modules, "myapp_args_mod", mod)
    cli = click.LazyGroup(
        "cli",
        lazy_subcommands={
            "greet": "myapp_args_mod:greet",
            "broken": "no_such_module_xyz:cmd",
        },
    )
    result = CliRunner().invoke(cli, ["greet", "--count", "3", "bob"])
    assert result.exit_code == 0
    assert result.output == "hi bob x3\n"


# R3


def test_get_command_cached_identity(myapp):
    """Requirements: R3. Repeated lookups return the same cached object."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    with click.Context(cli) as ctx:
        first = cli.get_command(ctx, "deploy")
        second = cli.get_command(ctx, "deploy")
    assert first is second
    assert first is myapp.deploy


def test_get_command_cache_skips_import_and_getattr(myapp, monkeypatch, import_log):
    """Requirements: R3. After resolution, no import or getattr happens again."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    original = myapp.deploy
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "deploy") is original
        # replace the attribute and remove the module: a re-resolution would
        # either return the new object or fail to import
        myapp.deploy = click.Command("other")
        monkeypatch.delitem(sys.modules, "myapp_cmds")
        assert cli.get_command(ctx, "deploy") is original
        assert cli.get_command(ctx, "deploy") is original
    assert "myapp_cmds" not in import_log


def test_get_command_unknown_returns_none(import_log):
    """Requirements: R3. Unknown names return None without importing anything."""
    cli = _make_cli(
        {"zeta": "no_such_module_xyz:cmd", "deploy": "also_missing_abc:deploy"}
    )
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "nope") is None
        assert cli.get_command(ctx, "build").name == "build"
    assert import_log == []


# R4


def test_non_command_target_raises_type_error(myapp):
    """Requirements: R4. A non-Command target raises TypeError with exact message."""
    cli = click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds:notcmd"})
    with click.Context(cli) as ctx:
        with pytest.raises(TypeError) as exc_info:
            cli.get_command(ctx, "x")
    assert (
        str(exc_info.value)
        == "Lazy command 'x' ('myapp_cmds:notcmd') did not resolve to a Command."
    )


def test_plain_function_target_raises_type_error(myapp):
    """Requirements: R4. An undecorated function is not a Command."""
    cli = click.LazyGroup("cli", lazy_subcommands={"run-it": "myapp_cmds:plain_func"})
    with click.Context(cli) as ctx:
        with pytest.raises(TypeError) as exc_info:
            cli.get_command(ctx, "run-it")
    assert str(exc_info.value) == (
        "Lazy command 'run-it' ('myapp_cmds:plain_func') did not resolve to a Command."
    )


def test_non_command_target_on_invoke_raises(myapp):
    """Requirements: R4. Invoking a non-Command lazy entry surfaces the TypeError."""
    cli = click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds:notcmd"})
    result = CliRunner().invoke(cli, ["x"])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == (
        "Lazy command 'x' ('myapp_cmds:notcmd') did not resolve to a Command."
    )


# R5


def test_invalid_import_path_no_colon(import_log):
    """Requirements: R5. A value without a colon raises ValueError at construction."""
    with pytest.raises(ValueError) as exc_info:
        click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds.deploy"})
    assert str(exc_info.value) == (
        "Lazy command 'x' has an invalid import path 'myapp_cmds.deploy';"
        " expected 'module:attribute'."
    )
    assert "myapp_cmds" not in import_log
    assert "myapp_cmds.deploy" not in import_log


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        ("nocolon", "'nocolon'"),
        ("a:b:c", "'a:b:c'"),
        (":attr", "':attr'"),
        ("mod:", "'mod:'"),
        (":", "':'"),
        ("", "''"),
        (".rel:cmd", "'.rel:cmd'"),
        ("..pkg.mod:cmd", "'..pkg.mod:cmd'"),
        (42, "42"),
        (None, "None"),
    ],
)
def test_invalid_import_path_variants(value, shown):
    """Requirements: R5. Every malformed value raises ValueError using its repr."""
    with pytest.raises(ValueError) as exc_info:
        click.LazyGroup("cli", lazy_subcommands={"x": value})
    assert str(exc_info.value) == (
        f"Lazy command 'x' has an invalid import path {shown};"
        " expected 'module:attribute'."
    )


def test_invalid_import_path_among_valid_entries(import_log):
    """Requirements: R5. One bad value among valid ones still fails, importing nothing."""
    with pytest.raises(ValueError) as exc_info:
        click.LazyGroup(
            "cli",
            lazy_subcommands={
                "good": "lazy_good_mod_abc:cmd",
                "bad-one": "lazy_bad_mod_abc:a:b",
            },
        )
    assert str(exc_info.value) == (
        "Lazy command 'bad-one' has an invalid import path 'lazy_bad_mod_abc:a:b';"
        " expected 'module:attribute'."
    )
    assert "lazy_good_mod_abc" not in import_log
    assert "lazy_bad_mod_abc" not in import_log


def test_invalid_import_path_via_decorator():
    """Requirements: R5. Validation also happens through @click.group(cls=...)."""
    with pytest.raises(ValueError) as exc_info:

        @click.group(cls=click.LazyGroup, lazy_subcommands={"y": "pkg.mod"})
        def cli():
            pass

    assert str(exc_info.value) == (
        "Lazy command 'y' has an invalid import path 'pkg.mod';"
        " expected 'module:attribute'."
    )


def test_valid_dotted_module_and_attribute_accepted(import_log):
    """Requirements: R5. Valid dotted paths are accepted without importing."""
    cli = click.LazyGroup(
        "cli",
        lazy_subcommands={"a": "pkg_missing_q.sub.mod:obj.cmd", "b": "m_missing_q:c"},
    )
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["a", "b"]
    assert import_log == []


# R6


def test_help_lists_eager_and_lazy(myapp):
    """Requirements: R6. Help output lists eager and lazy commands sorted."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == HELP_OUTPUT


def test_help_lists_lazy_under_mapping_key(myapp):
    """Requirements: R6. Lazy commands are shown under their mapping key, sorted."""
    myapp.renamed = click.Command("internal-name", help="Zap things.")
    cli = _make_cli(
        {"deploy": "myapp_cmds:deploy", "aaa": "myapp_cmds:renamed"},
    )
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  aaa     Zap things.\n"
        "  build   Build the app.\n"
        "  deploy  Deploy the app.\n"
    )
    assert "internal-name" not in result.output


def test_help_example_after_invoke(myapp):
    """Requirements: R2, R6. Spec example: invoke then help on the same group."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    runner = CliRunner()
    first = runner.invoke(cli, ["deploy"])
    second = runner.invoke(cli, ["--help"])
    assert first.output + second.output == "deploying\n" + HELP_OUTPUT


# R7


def test_did_you_mean_includes_lazy_names(myapp):
    """Requirements: R7. Suggestions include lazy names."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    result = CliRunner().invoke(cli, ["deplo"])
    assert result.exit_code == 2
    assert result.output == DEPLO_OUTPUT


def test_did_you_mean_without_import(import_log):
    """Requirements: R7. Unknown names get lazy suggestions without importing."""
    cli = click.LazyGroup(
        "cli",
        lazy_subcommands={
            "zeta": "no_such_module_xyz:cmd",
            "deploy": "also_missing_abc:deploy",
        },
    )
    result = CliRunner().invoke(cli, ["deplo"])
    assert result.exception is None or isinstance(result.exception, SystemExit)
    assert result.exit_code == 2
    assert result.output == DEPLO_OUTPUT
    assert "no_such_module_xyz" not in import_log
    assert "also_missing_abc" not in import_log


def test_did_you_mean_eager_names_and_plain_group_unchanged():
    """Requirements: R7. Eager names are still suggested; plain Group is unchanged."""
    cli = _make_cli({"zeta": "no_such_module_xyz:cmd"})
    result = CliRunner().invoke(cli, ["buil"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: No such command 'buil'. Did you mean 'build'?\n"
    )

    plain = click.Group("cli", commands=[click.Command("build")])
    plain_result = CliRunner().invoke(plain, ["buil"])
    assert plain_result.output == result.output


# R8


def test_eager_takes_precedence_over_lazy(import_log):
    """Requirements: R8. Eager command wins over same-named lazy entry."""
    build = click.Command("build", help="Build the app.")
    cli = click.LazyGroup(
        "cli",
        commands=[build],
        lazy_subcommands={"build": "no_such_module_xyz:build"},
    )
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "build") is build
        assert cli.list_commands(ctx) == ["build"]
    assert "no_such_module_xyz" not in import_log


def test_eager_precedence_help_and_invoke(import_log):
    """Requirements: R8. Help lists the shared name once and invoke uses eager."""
    cli = _make_cli({"build": "no_such_module_xyz:build"})
    runner = CliRunner()
    result = runner.invoke(cli, ["build"])
    assert result.exit_code == 0
    assert result.output == "building\n"
    help_result = runner.invoke(cli, ["--help"])
    assert help_result.exit_code == 0
    assert help_result.output == (
        "Usage: cli [OPTIONS] COMMAND [ARGS]...\n"
        "\n"
        "Options:\n"
        "  --help  Show this message and exit.\n"
        "\n"
        "Commands:\n"
        "  build  Build the app.\n"
    )
    assert "no_such_module_xyz" not in import_log


def test_eager_added_later_takes_precedence(myapp):
    """Requirements: R8. add_command after construction overrides a lazy entry."""
    cli = click.LazyGroup("cli", lazy_subcommands={"deploy": "myapp_cmds:deploy"})
    replacement = click.Command("deploy", callback=lambda: click.echo("eager"))
    cli.add_command(replacement)
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "deploy") is replacement
        assert cli.list_commands(ctx) == ["deploy"]
    result = CliRunner().invoke(cli, ["deploy"])
    assert result.output == "eager\n"


# Edge cases


def test_empty_or_none_behaves_like_group():
    """Requirements: R1, R6, R7. None or {} lazy mapping behaves like a plain Group."""
    runner = CliRunner()

    def build_cb():
        click.echo("built")

    plain = click.Group(
        "cli", commands=[click.Command("build", callback=build_cb, help="Build.")]
    )
    for lazy in (None, {}):
        cli = click.LazyGroup(
            "cli",
            commands=[click.Command("build", callback=build_cb, help="Build.")],
            lazy_subcommands=lazy,
        )
        assert cli.lazy_subcommands == {}
        assert isinstance(cli.lazy_subcommands, dict)
        with click.Context(cli) as ctx:
            assert cli.list_commands(ctx) == ["build"]
            assert cli.get_command(ctx, "nope") is None
        for args in (["--help"], ["build"], ["buil"], ["nope"], []):
            got = runner.invoke(cli, args)
            want = runner.invoke(plain, args)
            assert got.output == want.output
            assert got.exit_code == want.exit_code


def test_mapping_copied_and_attribute_mutable(myapp):
    """Requirements: R1, R3. The mapping is copied; group.lazy_subcommands is live."""
    original = {"deploy": "myapp_cmds:deploy"}
    cli = click.LazyGroup("cli", lazy_subcommands=original)
    assert cli.lazy_subcommands == {"deploy": "myapp_cmds:deploy"}
    assert type(cli.lazy_subcommands) is dict
    assert cli.lazy_subcommands is not original
    original["later"] = "no_such_module_xyz:cmd"
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["deploy"]
        cli.lazy_subcommands["extra"] = "myapp_cmds:deploy"
        assert cli.list_commands(ctx) == ["deploy", "extra"]
        assert cli.get_command(ctx, "extra") is myapp.deploy


def test_non_dict_mapping_accepted(myapp):
    """Requirements: R1, R2. Any Mapping is accepted and copied to a dict."""
    proxy = types.MappingProxyType({"deploy": "myapp_cmds:deploy"})
    cli = click.LazyGroup("cli", lazy_subcommands=proxy)
    assert type(cli.lazy_subcommands) is dict
    assert cli.lazy_subcommands == {"deploy": "myapp_cmds:deploy"}
    result = CliRunner().invoke(cli, ["deploy"])
    assert result.output == "deploying\n"


def test_malformed_value_added_later_raises_on_lookup():
    """Requirements: R5. A malformed value added to the attribute raises on lookup."""
    cli = click.LazyGroup("cli")
    cli.lazy_subcommands["bad"] = "nocolon_mod"
    with click.Context(cli) as ctx:
        with pytest.raises(ValueError) as exc_info:
            cli.get_command(ctx, "bad")
    assert str(exc_info.value) == (
        "Lazy command 'bad' has an invalid import path 'nocolon_mod';"
        " expected 'module:attribute'."
    )


def test_missing_module_propagates_and_is_not_cached(monkeypatch):
    """Requirements: R3. ModuleNotFoundError propagates; a later lookup retries."""
    cli = click.LazyGroup("cli", lazy_subcommands={"late": "late_mod_xyz_123:cmd"})
    with click.Context(cli) as ctx:
        with pytest.raises(ImportError) as exc_info:
            cli.get_command(ctx, "late")
        assert isinstance(exc_info.value, ModuleNotFoundError)
        mod = types.ModuleType("late_mod_xyz_123")
        mod.cmd = click.Command("late")
        monkeypatch.setitem(sys.modules, "late_mod_xyz_123", mod)
        assert cli.get_command(ctx, "late") is mod.cmd


def test_missing_attribute_propagates_and_is_not_cached(myapp):
    """Requirements: R3. AttributeError propagates; a later lookup retries."""
    cli = click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds:not_there_yet"})
    with click.Context(cli) as ctx:
        with pytest.raises(AttributeError):
            cli.get_command(ctx, "x")
        myapp.not_there_yet = click.Command("x")
        assert cli.get_command(ctx, "x") is myapp.not_there_yet


def test_dotted_attribute_chain(myapp, monkeypatch):
    """Requirements: R2, R3. A dotted attribute part is resolved one getattr at a time."""
    myapp.ns = types.SimpleNamespace(inner=types.SimpleNamespace(cmd=myapp.deploy))
    pkg = types.ModuleType("myapp_pkg_q")
    sub = types.ModuleType("myapp_pkg_q.sub")
    sub.ns = types.SimpleNamespace(deploy=myapp.deploy)
    pkg.sub = sub
    monkeypatch.setitem(sys.modules, "myapp_pkg_q", pkg)
    monkeypatch.setitem(sys.modules, "myapp_pkg_q.sub", sub)
    cli = click.LazyGroup(
        "cli",
        lazy_subcommands={
            "a": "myapp_cmds:ns.inner.cmd",
            "b": "myapp_pkg_q.sub:ns.deploy",
        },
    )
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "a") is myapp.deploy
        assert cli.get_command(ctx, "b") is myapp.deploy
    result = CliRunner().invoke(cli, ["b"])
    assert result.output == "deploying\n"


def test_mapping_key_used_when_name_differs(myapp):
    """Requirements: R2, R6. The mapping key is used for dispatch and command path."""

    @click.command("internal-name")
    @click.pass_context
    def renamed(ctx):
        click.echo(f"{ctx.command_path}|{ctx.info_name}|{ctx.parent.invoked_subcommand}")

    myapp.renamed = renamed
    cli = click.LazyGroup("cli", lazy_subcommands={"deploy": "myapp_cmds:renamed"})
    runner = CliRunner()
    result = runner.invoke(cli, ["deploy"])
    assert result.exit_code == 0
    assert result.output == "cli deploy|deploy|deploy\n"
    sub_help = runner.invoke(cli, ["deploy", "--help"])
    assert sub_help.output.startswith("Usage: cli deploy [OPTIONS]\n")
    bad = runner.invoke(cli, ["internal-name"])
    assert bad.exit_code == 2


def test_hidden_lazy_command_excluded_from_help_and_completion(myapp):
    """Requirements: R6. Hidden lazy commands are left out of help and completion."""
    myapp.secret = click.Command("secret", help="Secret.", hidden=True)
    cli = _make_cli({"deploy": "myapp_cmds:deploy", "secret": "myapp_cmds:secret"})
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output == HELP_OUTPUT
    assert _words(cli, [], "") == ["build", "deploy"]
    assert _words(cli, [], "s") == []
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["build", "deploy", "secret"]


def test_shell_completion_includes_lazy(myapp):
    """Requirements: R1, R6. Completion offers lazy names with their short help."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    assert _words(cli, [], "") == ["build", "deploy"]
    comp = ShellComplete(cli, {}, cli.name, "_CLICK_COMPLETE")
    items = comp.get_completions([], "de")
    assert [(i.value, i.help) for i in items] == [("deploy", "Deploy the app.")]


def test_to_info_dict_includes_lazy(myapp):
    """Requirements: R6. to_info_dict includes lazy commands under their key."""
    cli = _make_cli({"deploy": "myapp_cmds:deploy"})
    with click.Context(cli) as ctx:
        info = cli.to_info_dict(ctx)
    assert sorted(info["commands"]) == ["build", "deploy"]
    assert info["commands"]["deploy"]["help"] == "Deploy the app."
    assert info["chain"] is False


def test_chain_mode_lazy_group_raises_runtime_error(myapp):
    """Requirements: R3. In chain mode a lazy Group target raises RuntimeError."""
    myapp.subgroup = click.Group("subgroup")
    cli = click.LazyGroup(
        "cli", chain=True, lazy_subcommands={"sub": "myapp_cmds:subgroup"}
    )
    with click.Context(cli) as ctx:
        with pytest.raises(RuntimeError):
            cli.get_command(ctx, "sub")


def test_chain_mode_invokes_lazy_commands(myapp):
    """Requirements: R2. Chain mode invokes several lazy and eager commands in order."""

    @click.command()
    def other():
        click.echo("other")
        return "o"

    myapp.other = other
    cli = _make_cli(
        {"deploy": "myapp_cmds:deploy", "other": "myapp_cmds:other"}, chain=True
    )
    collected = []

    @cli.result_callback()
    def done(results):
        collected.append(results)

    result = CliRunner().invoke(cli, ["deploy", "other", "build"])
    assert result.exit_code == 0
    assert result.output == "deploying\nother\nbuilding\n"
    assert collected == [[None, "o", None]]


def test_token_normalize_func_applies_to_lazy(myapp):
    """Requirements: R2. token_normalize_func lets normalized names resolve lazily."""
    cli = _make_cli(
        {"deploy": "myapp_cmds:deploy"},
        context_settings={"token_normalize_func": lambda s: s.lower()},
    )
    result = CliRunner().invoke(cli, ["DEPLOY"])
    assert result.exit_code == 0
    assert result.output == "deploying\n"


def test_invoke_without_command_and_no_args_is_help(import_log):
    """Requirements: R2, R6. Group options behave as on Group without importing."""
    runner = CliRunner()

    @click.group(
        cls=click.LazyGroup,
        invoke_without_command=True,
        lazy_subcommands={"broken": "no_such_module_xyz:cmd"},
    )
    @click.pass_context
    def cli(ctx):
        click.echo(f"group {ctx.invoked_subcommand}")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "group None\n"
    assert "no_such_module_xyz" not in import_log

    lazy = click.LazyGroup(
        "cli",
        no_args_is_help=True,
        commands=[click.Command("build", help="Build the app.")],
        lazy_subcommands={},
    )
    plain = click.Group(
        "cli",
        no_args_is_help=True,
        commands=[click.Command("build", help="Build the app.")],
    )
    got = runner.invoke(lazy, [])
    want = runner.invoke(plain, [])
    assert got.output == want.output
    assert got.exit_code == want.exit_code


def test_decorators_register_eager_and_group_class_type():
    """Requirements: R8. @group.command/@group.group register eager commands."""

    class MyLazy(click.LazyGroup):
        group_class = type

    @click.group(cls=MyLazy, lazy_subcommands={"zeta": "no_such_module_xyz:cmd"})
    def cli():
        pass

    @cli.group()
    def sub():
        pass

    @cli.command()
    def run():
        click.echo("ran")

    assert isinstance(sub, MyLazy)
    assert sub.lazy_subcommands == {}
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["run", "sub", "zeta"]
        assert cli.get_command(ctx, "sub") is sub
        assert cli.get_command(ctx, "run") is run
    result = CliRunner().invoke(cli, ["run"])
    assert result.output == "ran\n"
