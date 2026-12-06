import inspect
import uuid

import click
from click.core import ParameterSource
from click.testing import CliRunner


def _r1_command():
    @click.command()
    @click.option("-n", "--name", default="World")
    @click.option("-c", "--count", type=int, default=1)
    @click.option("--shout/--no-shout", default=False)
    @click.option("-t", "--tag", multiple=True)
    @click.option("-v", "--verbose", count=True)
    @click.argument("src")
    @click.argument("rest", nargs=-1)
    def cli(**kwargs):
        pass

    return cli


R1_ARGS = ["a.txt", "-t", "x", "-vv", "--tag=y", "-n", "Bob", "b", "-c", "3"]


def _recording_invoke(cli_factory, args, **kwargs):
    """Build a command via ``cli_factory(record)`` and invoke it with CliRunner.

    ``record`` is a callback that stores results computed in the callback.
    """
    seen = {}

    def record(ctx):
        seen["params"] = dict(ctx.params)
        seen["default"] = ctx.reconstruct_args()
        seen["all"] = ctx.reconstruct_args(include_defaults=True)

    cli = cli_factory(record)
    result = CliRunner().invoke(cli, args, catch_exceptions=False, **kwargs)
    assert result.exit_code == 0, result.output
    return seen


# R1


def test_r1_spec_example_normalized():
    """Requirements: R1. The spec example yields the normalized argument list."""
    cli = _r1_command()
    ctx = cli.make_context("cli", list(R1_ARGS))
    assert ctx.reconstruct_args() == [
        "--name",
        "Bob",
        "--count",
        "3",
        "--tag",
        "x",
        "--tag",
        "y",
        "--verbose",
        "--verbose",
        "a.txt",
        "b",
    ]


def test_r1_inside_callback_via_runner():
    """Requirements: R1, R2. Same results when called inside the command callback."""

    @click.command()
    @click.option("-n", "--name", default="World")
    @click.option("-c", "--count", type=int, default=1)
    @click.option("--shout/--no-shout", default=False)
    @click.option("-t", "--tag", multiple=True)
    @click.option("-v", "--verbose", count=True)
    @click.argument("src")
    @click.argument("rest", nargs=-1)
    @click.pass_context
    def cli(ctx, **kwargs):
        click.echo(repr(ctx.reconstruct_args()))
        click.echo(repr(ctx.reconstruct_args(include_defaults=True)))

    runner = CliRunner()
    result = runner.invoke(cli, list(R1_ARGS))
    assert result.exception is None, result.output
    assert result.output == (
        "['--name', 'Bob', '--count', '3', '--tag', 'x', '--tag', 'y',"
        " '--verbose', '--verbose', 'a.txt', 'b']\n"
        "['--name', 'Bob', '--count', '3', '--no-shout', '--tag', 'x', '--tag',"
        " 'y', '--verbose', '--verbose', 'a.txt', 'b']\n"
    )
    result = runner.invoke(cli, ["a.txt"])
    assert result.exception is None, result.output
    assert result.output == (
        "['a.txt']\n['--name', 'World', '--count', '1', '--no-shout', 'a.txt']\n"
    )


def test_r1_declaration_order_not_command_line_order():
    """Requirements: R1. Options follow declaration order, then arguments."""

    @click.command()
    @click.option("--b-opt")
    @click.option("--a-opt")
    @click.argument("first")
    @click.argument("second")
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["one", "--a-opt", "A", "two", "--b-opt", "B"])
    assert ctx.reconstruct_args() == ["--b-opt", "B", "--a-opt", "A", "one", "two"]


def test_r1_longest_name_and_ties():
    """Requirements: R1. Longest option name is used; ties go to the first declared."""

    @click.command()
    @click.option("-n", "--name", "--nick")
    @click.option("-x")
    @click.option("-f", "--fn", "--fullname")
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--nick", "a", "-x", "v", "-f", "z"])
    assert ctx.reconstruct_args() == ["--name", "a", "-x", "v", "--fullname", "z"]


def test_r1_commandline_value_equal_to_default_is_included():
    """Requirements: R1, R4. A command line value is kept even if equal to default."""
    cli = _r1_command()
    ctx = cli.make_context("cli", ["--name", "World", "--no-shout", "-c", "1", "s"])
    assert ctx.reconstruct_args() == [
        "--name",
        "World",
        "--count",
        "1",
        "--no-shout",
        "s",
    ]


# R2


def test_r2_include_defaults_r1_invocation():
    """Requirements: R2. include_defaults adds the default-valued flag."""
    cli = _r1_command()
    ctx = cli.make_context("cli", list(R1_ARGS))
    assert ctx.reconstruct_args(include_defaults=True) == [
        "--name",
        "Bob",
        "--count",
        "3",
        "--no-shout",
        "--tag",
        "x",
        "--tag",
        "y",
        "--verbose",
        "--verbose",
        "a.txt",
        "b",
    ]


def test_r2_defaults_only_invocation():
    """Requirements: R2. Empty count/multiple/nargs=-1 give no tokens."""
    cli = _r1_command()
    ctx = cli.make_context("cli", ["a.txt"])
    assert ctx.reconstruct_args() == ["a.txt"]
    assert ctx.reconstruct_args(include_defaults=True) == [
        "--name",
        "World",
        "--count",
        "1",
        "--no-shout",
        "a.txt",
    ]


def test_r2_include_defaults_positional_and_truthiness():
    """Requirements: R2. include_defaults is positional-capable and truthy-based."""
    cli = _r1_command()
    ctx = cli.make_context("cli", ["a.txt"])
    full = ["--name", "World", "--count", "1", "--no-shout", "a.txt"]
    assert ctx.reconstruct_args(True) == full
    assert ctx.reconstruct_args(1) == full
    assert ctx.reconstruct_args("yes") == full
    assert ctx.reconstruct_args(False) == ["a.txt"]
    assert ctx.reconstruct_args(0) == ["a.txt"]
    assert ctx.reconstruct_args(None) == ["a.txt"]
    assert ctx.reconstruct_args(include_defaults=0) == ["a.txt"]
    sig = inspect.signature(click.Context.reconstruct_args)
    assert sig.parameters["include_defaults"].default is False


def test_r2_all_defaults_returns_empty():
    """Requirements: R2. A command with only defaults returns [] by default."""

    @click.command()
    @click.option("--name", default="x")
    @click.option("--tag", multiple=True)
    @click.option("-v", "--verbose", count=True)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--name", "x"]


# R3


def test_r3_bool_flag_on_and_off_spellings():
    """Requirements: R3. Bool flags use the longest primary or secondary name."""

    @click.command()
    @click.option("-s/-S", "--shout/--no-shout", default=False)
    def cli(**kwargs):
        pass

    assert cli.make_context("cli", ["-s"]).reconstruct_args() == ["--shout"]
    assert cli.make_context("cli", ["-S"]).reconstruct_args() == ["--no-shout"]
    assert cli.make_context("cli", []).reconstruct_args() == []
    assert cli.make_context("cli", []).reconstruct_args(True) == ["--no-shout"]


def test_r3_env_false_flag_without_secondary_emits_nothing():
    """Requirements: R3, R4. A false single flag from env contributes nothing."""

    def factory(record):
        @click.command()
        @click.option("--verbose", is_flag=True, envvar="VERBOSE")
        @click.pass_context
        def cli(ctx, verbose):
            assert ctx.get_parameter_source("verbose") == ParameterSource.ENVIRONMENT
            record(ctx)

        return cli

    seen = _recording_invoke(factory, [], env={"VERBOSE": "0"})
    assert seen["default"] == []
    assert seen["all"] == []

    seen = _recording_invoke(factory, [], env={"VERBOSE": "1"})
    assert seen["default"] == ["--verbose"]


def test_r3_feature_switch():
    """Requirements: R3. Feature switches emit only the active spelling, once."""

    @click.command()
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--lower", "transform", flag_value="lower")
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--upper"])
    assert ctx.reconstruct_args() == ["--upper"]
    assert ctx.reconstruct_args(include_defaults=True) == ["--upper"]
    ctx = cli.make_context("cli", ["--lower"])
    assert ctx.reconstruct_args() == ["--lower"]
    assert ctx.reconstruct_args(include_defaults=True) == ["--lower"]


def test_r3_feature_switch_with_env_and_examples():
    """Requirements: R3, R4. Second spec example with env, default_map and switches."""

    @click.command()
    @click.option("--port", type=int, envvar="PORT")
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--lower", "transform", flag_value="lower")
    @click.pass_context
    def cli(ctx, **kwargs):
        click.echo(repr(ctx.reconstruct_args()))
        click.echo(repr(ctx.reconstruct_args(include_defaults=True)))

    runner = CliRunner()
    result = runner.invoke(cli, ["--upper"], env={"PORT": "8080"})
    assert result.exception is None, result.output
    assert result.output == "['--port', '8080', '--upper']\n" * 2
    result = runner.invoke(cli, [], default_map={"port": 9000}, env={"PORT": None})
    assert result.exception is None, result.output
    assert result.output == "[]\n['--port', '9000']\n"


def test_r3_missing_spelling_emits_nothing():
    """Requirements: R3. A flag whose needed spelling does not exist emits nothing."""

    @click.command()
    @click.option("--on", is_flag=True, default=False)
    @click.option("enabled", " /--off", default=True)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.params == {"on": False, "enabled": True}
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == []

    ctx = cli.make_context("cli", ["--on", "--off"])
    assert ctx.reconstruct_args() == ["--on", "--off"]


def test_r3_non_bool_flag_value():
    """Requirements: R3. A non-bool flag_value flag emits its name when active."""

    @click.command()
    @click.option("--mode", flag_value="fast")
    def cli(**kwargs):
        pass

    assert cli.make_context("cli", ["--mode"]).reconstruct_args() == ["--mode"]
    assert cli.make_context("cli", []).reconstruct_args(True) == []


# R4


def test_r4_environment_included():
    """Requirements: R4. Environment-sourced values are always included."""

    def factory(record):
        @click.command()
        @click.option("--port", type=int, envvar="PORT")
        @click.pass_context
        def cli(ctx, port):
            record(ctx)

        return cli

    seen = _recording_invoke(factory, [], env={"PORT": "8080"})
    assert seen["default"] == ["--port", "8080"]
    assert seen["all"] == ["--port", "8080"]


def test_r4_default_map_treated_as_default():
    """Requirements: R4. DEFAULT_MAP values only appear with include_defaults."""

    @click.command()
    @click.option("--port", type=int)
    def cli(**kwargs):
        pass

    def factory(record):
        @click.command()
        @click.option("--port", type=int, envvar="PORT")
        @click.pass_context
        def inner(ctx, port):
            assert ctx.get_parameter_source("port") == ParameterSource.DEFAULT_MAP
            record(ctx)

        return inner

    seen = _recording_invoke(
        factory, [], default_map={"port": 9000}, env={"PORT": None}
    )
    assert seen["default"] == []
    assert seen["all"] == ["--port", "9000"]

    ctx = cli.make_context("cli", [], default_map={"port": 9000})
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--port", "9000"]


def test_r4_prompt_included():
    """Requirements: R4. Prompt-sourced values are always included."""

    def factory(record):
        @click.command()
        @click.option("--name", prompt=True)
        @click.pass_context
        def cli(ctx, name):
            assert ctx.get_parameter_source("name") == ParameterSource.PROMPT
            record(ctx)

        return cli

    seen = _recording_invoke(factory, [], input="Ann\n")
    assert seen["default"] == ["--name", "Ann"]
    assert seen["all"] == ["--name", "Ann"]


# R5


def test_r5_spec_example_bool_and_nargs_multiple():
    """Requirements: R5. Bool rendering and nargs>1 multiple options."""

    @click.command()
    @click.option("--enable", type=bool)
    @click.option("--point", nargs=2, type=float, multiple=True)
    def cli(**kwargs):
        pass

    ctx = cli.make_context(
        "cli", ["--enable", "yes", "--point", "1", "2.5", "--point", "3", "4"]
    )
    assert ctx.reconstruct_args() == [
        "--enable",
        "true",
        "--point",
        "1.0",
        "2.5",
        "--point",
        "3.0",
        "4.0",
    ]
    ctx = cli.make_context("cli", ["--enable", "no"])
    assert ctx.reconstruct_args() == ["--enable", "false"]


def test_r5_nargs_tuple_and_tuple_type():
    """Requirements: R5. Each element of an nargs>1 tuple is its own token."""

    @click.command()
    @click.option("--pair", type=(str, int))
    @click.option("--pt", nargs=2, type=int)
    @click.argument("flag", type=bool)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["1", "--pt", "3", "4", "--pair", "a", "07"])
    assert ctx.reconstruct_args() == [
        "--pair",
        "a",
        "7",
        "--pt",
        "3",
        "4",
        "true",
    ]


def test_r5_none_and_unexposed_values_skipped():
    """Requirements: R5. None values and expose_value=False params contribute nothing."""

    @click.command()
    @click.option("--opt")
    @click.option("--name")
    @click.option("--hidden-flag", is_flag=True, expose_value=False)
    @click.version_option("1.0")
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--name", "a", "--hidden-flag"])
    assert ctx.reconstruct_args() == ["--name", "a"]
    assert ctx.reconstruct_args(include_defaults=True) == ["--name", "a"]


def test_r5_str_of_values():
    """Requirements: R5. Non-bool values are rendered with str()."""

    @click.command()
    @click.option("--id", "ident", type=click.UUID)
    @click.option("--ratio", type=float)
    @click.option("--num", type=int)
    def cli(**kwargs):
        pass

    u = "12345678-1234-5678-1234-567812345678"
    ctx = cli.make_context("cli", ["--id", u.upper(), "--ratio", "2", "--num", "+5"])
    assert ctx.reconstruct_args() == ["--id", u, "--ratio", "2.0", "--num", "5"]


# R6


def test_r6_separator_before_dashy_argument():
    """Requirements: R6. A '--' is inserted before arguments if one looks like an option."""

    @click.command()
    @click.option("--name")
    @click.argument("src")
    @click.pass_context
    def cli(ctx, name, src):
        click.echo(repr(ctx.reconstruct_args()))

    result = CliRunner().invoke(cli, ["--name", "x", "--", "-weird"])
    assert result.exception is None, result.output
    assert result.output == "['--name', 'x', '--', '-weird']\n"


def test_r6_single_dash_and_option_values():
    """Requirements: R6. '-' alone needs no separator; option values never get one."""

    @click.command()
    @click.option("--name")
    @click.argument("src")
    def cli(**kwargs):
        pass

    assert cli.make_context("cli", ["-"]).reconstruct_args() == ["-"]
    assert cli.make_context("cli", ["--name", "-x", "s"]).reconstruct_args() == [
        "--name",
        "-x",
        "s",
    ]


def test_r6_separator_before_first_argument_only_once():
    """Requirements: R6. A single separator goes before the first argument token."""

    @click.command()
    @click.option("--name")
    @click.argument("src")
    @click.argument("rest", nargs=-1)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--name", "n", "a", "--", "-b", "--c"])
    assert ctx.reconstruct_args() == ["--name", "n", "--", "a", "-b", "--c"]
    ctx = cli.make_context("cli", ["--", "-a", "-b"])
    assert ctx.reconstruct_args() == ["--", "-a", "-b"]


def test_r6_roundtrip_dashy_argument():
    """Requirements: R6, R8. The separated output parses back to the same values."""

    @click.command()
    @click.option("--name")
    @click.argument("src")
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--name", "-x", "--", "-weird"])
    args = ctx.reconstruct_args(include_defaults=True)
    assert args == ["--name", "-x", "--", "-weird"]
    assert cli.make_context("cli", args).params == ctx.params


# R7


def test_r7_default_argument_kept_for_alignment():
    """Requirements: R7. Default arguments before an emitted argument are kept."""

    def factory(record):
        @click.command()
        @click.argument("a", default="x", required=False)
        @click.argument("b", envvar="B", required=False)
        @click.pass_context
        def cli(ctx, a, b):
            record(ctx)

        return cli

    seen = _recording_invoke(factory, [], env={"B": "y"})
    assert seen["default"] == ["x", "y"]
    assert seen["all"] == ["x", "y"]

    seen = _recording_invoke(factory, [], env={"B": None})
    assert seen["default"] == []
    assert seen["all"] == ["x"]


def test_r7_trailing_defaults_dropped():
    """Requirements: R7. Several default arguments with a later non-default one."""

    def factory(record):
        @click.command()
        @click.argument("a", default="x", required=False)
        @click.argument("b", default="z", required=False)
        @click.argument("c", envvar="C", required=False)
        @click.pass_context
        def cli(ctx, a, b, c):
            record(ctx)

        return cli

    seen = _recording_invoke(factory, [], env={"C": "y"})
    assert seen["default"] == ["x", "z", "y"]

    seen = _recording_invoke(factory, [], env={"C": None})
    assert seen["default"] == []
    assert seen["all"] == ["x", "z"]


def test_r7_none_argument_skipped():
    """Requirements: R7. An aligned argument whose value is None is skipped."""

    def factory(record):
        @click.command()
        @click.argument("a", required=False)
        @click.argument("b", envvar="B", required=False)
        @click.pass_context
        def cli(ctx, a, b):
            record(ctx)

        return cli

    seen = _recording_invoke(factory, [], env={"B": "y"})
    assert seen["default"] == ["y"]
    assert seen["params"] == {"a": None, "b": "y"}


def test_r7_commandline_arguments_with_default_map_option():
    """Requirements: R7, R4. Command line arguments are emitted, default_map opts not."""

    @click.command()
    @click.option("--level", default="info")
    @click.argument("a", default="x", required=False)
    @click.argument("b", required=False)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["p", "q"], default_map={"level": "debug"})
    assert ctx.reconstruct_args() == ["p", "q"]
    assert ctx.reconstruct_args(True) == ["--level", "debug", "p", "q"]


# R8


def test_r8_roundtrip_r1_invocation():
    """Requirements: R8. Reparsing the full reconstruction gives the same params."""
    cli = _r1_command()
    ctx = cli.make_context("cli", list(R1_ARGS))
    new = cli.make_context("cli", ctx.reconstruct_args(include_defaults=True))
    assert new.params == {
        "name": "Bob",
        "count": 3,
        "shout": False,
        "tag": ("x", "y"),
        "verbose": 2,
        "src": "a.txt",
        "rest": ("b",),
    }
    assert new.params == ctx.params


def test_r8_roundtrip_many_types(tmp_path):
    """Requirements: R8. Round trip for STRING, INT, FLOAT, BOOL, UUID, Path, Choice."""

    @click.command()
    @click.option("--s", type=click.STRING)
    @click.option("--i", type=click.INT)
    @click.option("--f", type=click.FLOAT)
    @click.option("--b", type=click.BOOL)
    @click.option("--u", type=click.UUID)
    @click.option("--p", type=click.Path())
    @click.option("--c", type=click.Choice(["red", "green"]))
    @click.option("--t", type=click.Tuple([str, int, float]))
    @click.option("--flag/--no-flag", default=True)
    @click.option("--on", is_flag=True)
    @click.option("-q", "--quiet", count=True)
    @click.option("--m", multiple=True, type=int)
    @click.argument("files", nargs=-1, type=click.Path())
    def cli(**kwargs):
        pass

    path = str(tmp_path / "out.txt")
    ctx = cli.make_context(
        "cli",
        [
            "--s",
            "hello world",
            "--i",
            "-4",
            "--f",
            "0.1",
            "--b",
            "off",
            "--u",
            "12345678-1234-5678-1234-567812345678",
            "--p",
            path,
            "--c",
            "green",
            "--t",
            "a",
            "2",
            "3.5",
            "--no-flag",
            "--on",
            "-qqq",
            "--m",
            "1",
            "--m",
            "2",
            "--",
            path,
            "-dash",
        ],
    )
    args = ctx.reconstruct_args(include_defaults=True)
    assert all(isinstance(a, str) for a in args)
    new = cli.make_context("cli", args)
    assert new.params == ctx.params
    assert new.params["u"] == uuid.UUID("12345678-1234-5678-1234-567812345678")
    assert new.params["files"] == (path, "-dash")


def test_r8_roundtrip_defaults_only():
    """Requirements: R8, R2. Round trip when every value is a default."""

    @click.command()
    @click.option("--name", default="x")
    @click.option("--flag/--no-flag", default=True)
    @click.option("--b", type=bool, default=False)
    @click.option("--tag", multiple=True)
    @click.option("-v", count=True)
    @click.argument("rest", nargs=-1)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", [])
    args = ctx.reconstruct_args(include_defaults=True)
    assert args == ["--name", "x", "--flag", "--b", "false"]
    assert cli.make_context("cli", args).params == ctx.params


# Edge cases


def test_edge_unparsed_context_and_no_params():
    """Requirements: R1, R2. An unparsed context or a parameterless command gives []."""
    cli = _r1_command()
    ctx = click.Context(cli)
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == []

    @click.command()
    def bare():
        pass

    ctx = bare.make_context("bare", [])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == []


def test_edge_new_list_and_no_mutation():
    """Requirements: R1. Each call returns a new list; the context is unchanged."""
    cli = _r1_command()
    ctx = cli.make_context("cli", list(R1_ARGS))
    params_before = dict(ctx.params)
    sources_before = {p.name: ctx.get_parameter_source(p.name) for p in cli.params}
    args_before = list(ctx.args)

    first = ctx.reconstruct_args()
    assert isinstance(first, list)
    expected = list(first)
    first.append("junk")
    first[0] = "changed"
    second = ctx.reconstruct_args()
    assert second == expected
    assert second is not first
    assert ctx.reconstruct_args(include_defaults=True) is not ctx.reconstruct_args(
        include_defaults=True
    )

    assert ctx.params == params_before
    assert {
        p.name: ctx.get_parameter_source(p.name) for p in cli.params
    } == sources_before
    assert ctx.args == args_before


def test_edge_no_source_from_context_invoke():
    """Requirements: R2, R4. Params filled by Context.invoke have no source."""
    seen = {}

    @click.command()
    @click.option("--name", default="n")
    @click.option("--other")
    @click.pass_context
    def other(ctx, name, other):
        seen["default"] = ctx.reconstruct_args()
        seen["all"] = ctx.reconstruct_args(include_defaults=True)

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.invoke(other, other="z")

    result = CliRunner().invoke(cli, [], catch_exceptions=False)
    assert result.exit_code == 0, result.output
    assert seen["default"] == []
    assert seen["all"] == ["--name", "n", "--other", "z"]


def test_edge_unknown_params_and_extra_args_ignored():
    """Requirements: R1. Undeclared params entries and ctx.args extras are ignored."""

    def factory(record):
        @click.command(
            context_settings={"allow_extra_args": True, "ignore_unknown_options": True}
        )
        @click.option("--name")
        @click.pass_context
        def cli(ctx, name):
            ctx.params["added"] = "value"
            assert ctx.args
            record(ctx)

        return cli

    seen = _recording_invoke(factory, ["--name", "a", "--foo", "bar"])
    assert seen["default"] == ["--name", "a"]
    assert seen["all"] == ["--name", "a"]


def test_edge_hidden_option_included():
    """Requirements: R1. Hidden options are included like any other option."""

    @click.command()
    @click.option("--secret", hidden=True)
    @click.option("--flag", is_flag=True, hidden=True)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--flag", "--secret", "s"])
    assert ctx.reconstruct_args() == ["--secret", "s", "--flag"]


def test_edge_group_and_subcommand_contexts():
    """Requirements: R1. Group and subcommand contexts reconstruct only their params."""
    seen = {}

    @click.group()
    @click.option("--debug", is_flag=True)
    @click.option("--level", default="info")
    @click.pass_context
    def cli(ctx, debug, level):
        seen["group"] = ctx.reconstruct_args()
        seen["group_all"] = ctx.reconstruct_args(include_defaults=True)

    @cli.command()
    @click.option("-x", "--ex")
    @click.argument("target")
    @click.pass_context
    def run(ctx, ex, target):
        seen["sub"] = ctx.reconstruct_args()
        seen["parent"] = ctx.parent.reconstruct_args()

    result = CliRunner().invoke(
        cli, ["--debug", "run", "-x", "1", "tgt"], catch_exceptions=False
    )
    assert result.exit_code == 0, result.output
    assert seen["group"] == ["--debug"]
    assert seen["group_all"] == ["--debug", "--level", "info"]
    assert seen["sub"] == ["--ex", "1", "tgt"]
    assert seen["parent"] == ["--debug"]


def test_edge_context_subclass_inherits():
    """Requirements: R1. Context subclasses inherit the method and may override it."""

    class MyContext(click.Context):
        pass

    class OverrideContext(click.Context):
        def reconstruct_args(self, include_defaults=False):
            return ["custom", *super().reconstruct_args(include_defaults)]

    @click.command()
    @click.option("--name")
    def cli(**kwargs):
        pass

    cli.context_class = MyContext
    ctx = cli.make_context("cli", ["--name", "a"])
    assert isinstance(ctx, MyContext)
    assert ctx.reconstruct_args() == ["--name", "a"]

    cli.context_class = OverrideContext
    ctx = cli.make_context("cli", ["--name", "a"])
    assert ctx.reconstruct_args() == ["custom", "--name", "a"]
    assert click.core.Context.reconstruct_args is click.Context.reconstruct_args
