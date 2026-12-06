import inspect
import uuid

import click
from click.testing import CliRunner

R1_ARGV = ["a.txt", "-t", "x", "-vv", "--tag=y", "-n", "Bob", "b", "-c", "3"]


def make_r1_cli(out=None):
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
        if out is not None:
            out.append(
                (
                    ctx.reconstruct_args(),
                    ctx.reconstruct_args(include_defaults=True),
                    dict(ctx.params),
                )
            )

    return cli


def run(cli, args, **kwargs):
    result = CliRunner().invoke(cli, args, catch_exceptions=False, **kwargs)
    assert result.exit_code == 0, result.output
    return result


# R1


def test_r1_example_invocation():
    """Requirements: R1. The spec's messy invocation is normalized."""
    out = []
    run(make_r1_cli(out), list(R1_ARGV))
    assert out[0][0] == [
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


def test_r1_via_make_context():
    """Requirements: R1. Works on a context built with make_context."""
    cli = make_r1_cli()
    ctx = cli.make_context("cli", list(R1_ARGV))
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


def test_r1_declaration_order_not_command_line_order():
    """Requirements: R1. Options follow declaration order, then arguments."""

    @click.command()
    @click.option("--zeta")
    @click.option("--alpha")
    @click.argument("first")
    @click.argument("second")
    def cli(zeta, alpha, first, second):
        pass

    ctx = cli.make_context("cli", ["one", "--alpha", "A", "two", "--zeta", "Z"])
    assert ctx.reconstruct_args() == ["--zeta", "Z", "--alpha", "A", "one", "two"]


def test_r1_longest_name_and_ties():
    """Requirements: R1. Longest name is used, first declared wins a tie."""

    @click.command()
    @click.option("-n", "--name", "--nick")
    @click.option("--abc", "-q", "--xyz")
    @click.option("-x")
    @click.option("--n", "-verbose")
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", ["--nick", "a", "-q", "b", "-x", "c", "--n", "d"])
    assert ctx.reconstruct_args() == [
        "--name",
        "a",
        "--abc",
        "b",
        "-x",
        "c",
        "-verbose",
        "d",
    ]


def test_r1_commandline_value_equal_to_default_is_included():
    """Requirements: R1, R4. Inclusion depends on the source, not the value."""
    cli = make_r1_cli()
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
    """Requirements: R2. Defaults are added when requested."""
    out = []
    run(make_r1_cli(out), list(R1_ARGV))
    assert out[0][1] == [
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


def test_r2_minimal_invocation():
    """Requirements: R2. Empty count/multiple/nargs=-1 produce no tokens."""
    out = []
    run(make_r1_cli(out), ["a.txt"])
    assert out[0][0] == ["a.txt"]
    assert out[0][1] == ["--name", "World", "--count", "1", "--no-shout", "a.txt"]


def test_r2_include_defaults_positional_and_truthy():
    """Requirements: R2. include_defaults is positional-or-keyword; truthiness."""
    cli = make_r1_cli()
    ctx = cli.make_context("cli", ["a.txt"])
    full = ["--name", "World", "--count", "1", "--no-shout", "a.txt"]
    assert ctx.reconstruct_args(True) == full
    assert ctx.reconstruct_args(1) == full
    assert ctx.reconstruct_args(include_defaults="yes") == full
    assert ctx.reconstruct_args(False) == ["a.txt"]
    assert ctx.reconstruct_args(include_defaults=0) == ["a.txt"]
    assert ctx.reconstruct_args(include_defaults=None) == ["a.txt"]


def test_r2_all_defaults_returns_empty_list():
    """Requirements: R2. Everything at default gives [] by default."""

    @click.command()
    @click.option("--name", default="World")
    @click.option("--count", count=True)
    @click.option("--tag", multiple=True)
    @click.argument("rest", nargs=-1)
    def cli(**kwargs):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--name", "World"]


# R3


def test_r3_bool_flag_on_and_off():
    """Requirements: R3. On spelling for True, off spelling for False."""

    @click.command()
    @click.option("--shout/--no-shout", default=False)
    def cli(shout):
        pass

    assert cli.make_context("cli", ["--shout"]).reconstruct_args() == ["--shout"]
    assert cli.make_context("cli", ["--no-shout"]).reconstruct_args() == [
        "--no-shout"
    ]
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--no-shout"]


def test_r3_longest_secondary_name():
    """Requirements: R3. The longest secondary name is used for the off value."""

    @click.command()
    @click.option("--warnings/--no-warnings", " /-W", default=True)
    def cli(warnings):
        pass

    ctx = cli.make_context("cli", ["-W"])
    assert ctx.params == {"warnings": False}
    assert ctx.reconstruct_args() == ["--no-warnings"]
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args(include_defaults=True) == ["--warnings"]


def test_r3_single_flag_env_false_contributes_nothing(monkeypatch):
    """Requirements: R3, R4. A false single flag from env emits nothing."""

    @click.command()
    @click.option("--verbose", is_flag=True, envvar="VERBOSE")
    def cli(verbose):
        pass

    monkeypatch.setenv("VERBOSE", "0")
    ctx = cli.make_context("cli", [])
    assert ctx.params == {"verbose": False}
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == []
    monkeypatch.setenv("VERBOSE", "1")
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == ["--verbose"]


def test_r3_feature_switch_emits_active_spelling_once():
    """Requirements: R3. Feature switches emit only the active option."""

    @click.command()
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--lower", "transform", flag_value="lower")
    def cli(transform):
        pass

    ctx = cli.make_context("cli", ["--upper"])
    assert ctx.reconstruct_args() == ["--upper"]
    assert ctx.reconstruct_args(include_defaults=True) == ["--upper"]
    ctx = cli.make_context("cli", ["--lower"])
    assert ctx.reconstruct_args() == ["--lower"]
    assert ctx.reconstruct_args(include_defaults=True) == ["--lower"]


def test_r3_shared_name_same_flag_value_emitted_once():
    """Requirements: R3. A shared parameter name produces its value only once."""

    @click.command()
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--up", "transform", flag_value="upper")
    def cli(transform):
        pass

    ctx = cli.make_context("cli", ["--up"])
    assert ctx.params == {"transform": "upper"}
    result = ctx.reconstruct_args()
    assert len(result) == 1
    assert result[0] in ("--upper", "--up")


def test_r3_missing_spelling_emits_nothing():
    """Requirements: R3. A flag lacking the required spelling emits nothing."""

    @click.command()
    @click.option("--on", is_flag=True, default=False)
    def only_on(on):
        pass

    ctx = only_on.make_context("cli", [])
    assert ctx.reconstruct_args(include_defaults=True) == []
    ctx = only_on.make_context("cli", ["--on"])
    assert ctx.reconstruct_args() == ["--on"]

    @click.command()
    @click.option(" /--off", "flag", default=True)
    def only_off(flag):
        pass

    ctx = only_off.make_context("cli", [])
    assert ctx.params == {"flag": True}
    assert ctx.reconstruct_args(include_defaults=True) == []
    ctx = only_off.make_context("cli", ["--off"])
    assert ctx.params == {"flag": False}
    assert ctx.reconstruct_args() == ["--off"]


# R4


def test_r4_environment_included(monkeypatch):
    """Requirements: R4. Environment values are always included."""

    @click.command()
    @click.option("--port", type=int, envvar="PORT")
    def cli(port):
        pass

    monkeypatch.setenv("PORT", "8080")
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == ["--port", "8080"]
    assert ctx.reconstruct_args(include_defaults=True) == ["--port", "8080"]


def test_r4_default_map_treated_as_default(monkeypatch):
    """Requirements: R4. default_map values only appear with include_defaults."""

    @click.command()
    @click.option("--port", type=int, envvar="PORT")
    def cli(port):
        pass

    monkeypatch.delenv("PORT", raising=False)
    ctx = cli.make_context("cli", [], default_map={"port": 9000})
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--port", "9000"]


def test_r4_spec_example_with_runner():
    """Requirements: R4, R3. The second spec example."""
    out = []

    @click.command()
    @click.option("--port", type=int, envvar="PORT")
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--lower", "transform", flag_value="lower")
    @click.pass_context
    def cli(ctx, **kwargs):
        out.append(ctx.reconstruct_args())
        out.append(ctx.reconstruct_args(include_defaults=True))

    run(cli, ["--upper"], env={"PORT": "8080"})
    run(cli, [], default_map={"port": 9000}, env={"PORT": None})
    assert out == [
        ["--port", "8080", "--upper"],
        ["--port", "8080", "--upper"],
        [],
        ["--port", "9000"],
    ]


def test_r4_prompt_value_included():
    """Requirements: R4. Prompted values are always included."""
    out = []

    @click.command()
    @click.option("--name", prompt=True)
    @click.pass_context
    def cli(ctx, name):
        out.append(ctx.reconstruct_args())

    run(cli, [], input="Bob\n")
    assert out == [["--name", "Bob"]]


def test_r4_no_source_treated_as_default():
    """Requirements: R4. Params without a source (Context.invoke) are defaults."""
    out = []

    @click.command()
    @click.option("--name", default="World")
    @click.pass_context
    def other(ctx, name):
        out.append(ctx.reconstruct_args())
        out.append(ctx.reconstruct_args(include_defaults=True))

    @click.command()
    @click.pass_context
    def cli(ctx):
        ctx.invoke(other)

    run(cli, [])
    assert out == [[], ["--name", "World"]]


# R5


def test_r5_bool_and_nargs_multiple():
    """Requirements: R5. Spec example for bool values and nargs tuples."""

    @click.command()
    @click.option("--enable", type=bool)
    @click.option("--point", nargs=2, type=float, multiple=True)
    def cli(enable, point):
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
    ctx = cli.make_context("cli", ["--enable", "off"])
    assert ctx.reconstruct_args() == ["--enable", "false"]


def test_r5_tuple_option_and_bool_argument():
    """Requirements: R5. nargs tuple tokens follow the name; bool arguments."""

    @click.command()
    @click.option("--pair", type=(str, int))
    @click.argument("flag", type=bool)
    def cli(pair, flag):
        pass

    ctx = cli.make_context("cli", ["0", "--pair", "a", "7"])
    assert ctx.reconstruct_args() == ["--pair", "a", "7", "false"]


def test_r5_none_and_unexposed_values_contribute_nothing():
    """Requirements: R5. None values and expose_value=False params are skipped."""

    @click.command()
    @click.version_option("1.0")
    @click.option("--name")
    @click.option("--secret", expose_value=False, default="s")
    @click.option("--level", type=int, default=2)
    def cli(name, level):
        pass

    ctx = cli.make_context("cli", ["--secret", "z"])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--level", "2"]


def test_r5_uuid_value_str():
    """Requirements: R5. Other values use str()."""

    @click.command()
    @click.option("--id", "ident", type=click.UUID)
    def cli(ident):
        pass

    value = "12345678-1234-5678-1234-567812345678"
    ctx = cli.make_context("cli", ["--id", value.upper()])
    assert ctx.reconstruct_args() == ["--id", str(uuid.UUID(value))]


# R6


def test_r6_separator_before_dash_argument():
    """Requirements: R6. Spec example with '--' separator."""
    out = []

    @click.command()
    @click.option("--name")
    @click.argument("src")
    @click.pass_context
    def cli(ctx, name, src):
        out.append(ctx.reconstruct_args())

    run(cli, ["--name", "x", "--", "-weird"])
    assert out == [["--name", "x", "--", "-weird"]]


def test_r6_separator_inserted_before_first_argument_once():
    """Requirements: R6. A single '--' goes before the first argument token."""

    @click.command()
    @click.option("--name")
    @click.argument("src")
    @click.argument("rest", nargs=-1)
    def cli(name, src, rest):
        pass

    ctx = cli.make_context("cli", ["a", "--name", "n", "--", "-b", "-c"])
    assert ctx.reconstruct_args() == ["--name", "n", "--", "a", "-b", "-c"]
    ctx = cli.make_context("cli", ["a", "b"])
    assert ctx.reconstruct_args() == ["a", "b"]


def test_r6_single_dash_argument_no_separator():
    """Requirements: R6. A lone '-' needs no separator."""

    @click.command()
    @click.argument("src")
    def cli(src):
        pass

    ctx = cli.make_context("cli", ["-"])
    assert ctx.reconstruct_args() == ["-"]


def test_r6_option_value_starting_with_dash_not_separated():
    """Requirements: R6. Option values are never preceded by '--'."""

    @click.command()
    @click.option("--name")
    def cli(name):
        pass

    ctx = cli.make_context("cli", ["--name", "-x"])
    assert ctx.reconstruct_args() == ["--name", "-x"]

    @click.command()
    @click.option("--name")
    @click.argument("src")
    def cli2(name, src):
        pass

    ctx = cli2.make_context("cli", ["--name", "-x", "a"])
    assert ctx.reconstruct_args() == ["--name", "-x", "a"]


def test_r6_separator_for_default_argument_with_dash():
    """Requirements: R6, R2. Defaulted argument values are also protected."""

    @click.command()
    @click.argument("a", default="-d", required=False)
    def cli(a):
        pass

    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == ["--", "-d"]


# R7


def test_r7_default_argument_kept_for_alignment(monkeypatch):
    """Requirements: R7. Spec example for positional alignment."""

    @click.command()
    @click.argument("a", default="x", required=False)
    @click.argument("b", envvar="B", required=False)
    def cli(a, b):
        pass

    monkeypatch.setenv("B", "y")
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == ["x", "y"]
    monkeypatch.delenv("B")
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == []


def test_r7_trailing_defaults_dropped():
    """Requirements: R7. Only trailing default arguments are omitted."""

    @click.command()
    @click.argument("a")
    @click.argument("b", default="y", required=False)
    @click.argument("c", default="z", required=False)
    def cli(a, b, c):
        pass

    ctx = cli.make_context("cli", ["one"])
    assert ctx.reconstruct_args() == ["one"]
    assert ctx.reconstruct_args(include_defaults=True) == ["one", "y", "z"]
    ctx = cli.make_context("cli", ["one", "two"])
    assert ctx.reconstruct_args() == ["one", "two"]


def test_r7_middle_default_kept_before_explicit(monkeypatch):
    """Requirements: R7. Defaults before an explicit argument are emitted."""

    @click.command()
    @click.argument("a", default="x", required=False)
    @click.argument("b", default="y", required=False)
    @click.argument("c", envvar="C", required=False)
    def cli(a, b, c):
        pass

    monkeypatch.setenv("C", "z")
    ctx = cli.make_context("cli", [])
    assert ctx.reconstruct_args() == ["x", "y", "z"]


def test_r7_none_argument_skipped(monkeypatch):
    """Requirements: R7. An aligned argument with value None is skipped."""

    @click.command()
    @click.argument("a", required=False)
    @click.argument("b", envvar="B", required=False)
    def cli(a, b):
        pass

    monkeypatch.setenv("B", "y")
    ctx = cli.make_context("cli", [])
    assert ctx.params == {"a": None, "b": "y"}
    assert ctx.reconstruct_args() == ["y"]


# R8


def test_r8_round_trip_r1():
    """Requirements: R8. The R1 invocation reparses to the same params."""
    out = []
    cli = make_r1_cli(out)
    run(cli, list(R1_ARGV))
    args = list(out[0][1])
    new = cli.make_context("cli", args)
    assert new.params == {
        "name": "Bob",
        "count": 3,
        "shout": False,
        "tag": ("x", "y"),
        "verbose": 2,
        "src": "a.txt",
        "rest": ("b",),
    }
    assert new.params == out[0][2]


def test_r8_round_trip_many_types():
    """Requirements: R8, R5. Supported types survive a round trip."""

    @click.command()
    @click.option("-s", "--string", default="d")
    @click.option("-i", "--integer", type=int)
    @click.option("-f", "--flt", type=float, default=0.5)
    @click.option("--enabled", type=bool)
    @click.option("--ident", type=click.UUID)
    @click.option("--path", type=click.Path())
    @click.option("--color", type=click.Choice(["red", "green"]))
    @click.option("--pair", type=click.Tuple([str, int]))
    @click.option("--pts", type=(int, float), multiple=True)
    @click.option("--on/--off", default=True)
    @click.option("--debug", is_flag=True)
    @click.option("-v", "--verbose", count=True)
    @click.option("--tag", multiple=True)
    @click.argument("src", type=click.Path())
    @click.argument("rest", nargs=-1, type=int)
    def cli(**kwargs):
        pass

    argv = [
        "s.txt",
        "-s",
        "-dashy",
        "-i",
        "-4",
        "--enabled",
        "no",
        "--ident",
        "12345678-1234-5678-1234-567812345678",
        "--path",
        "a/b.txt",
        "--color",
        "green",
        "--pair",
        "p",
        "9",
        "--pts",
        "1",
        "2",
        "--pts",
        "3",
        "4.5",
        "--off",
        "--debug",
        "-vvv",
        "--tag",
        "t1",
        "--tag=t2",
        "1",
        "2",
    ]
    ctx = cli.make_context("cli", argv)
    new = cli.make_context("cli", list(ctx.reconstruct_args(include_defaults=True)))
    assert new.params == ctx.params

    ctx = cli.make_context("cli", ["s.txt"])
    new = cli.make_context("cli", list(ctx.reconstruct_args(include_defaults=True)))
    assert new.params == ctx.params


def test_r8_round_trip_dash_arguments():
    """Requirements: R8, R6. Dash-like argument values reparse correctly."""

    @click.command()
    @click.option("--name")
    @click.argument("src")
    @click.argument("rest", nargs=-1)
    def cli(name, src, rest):
        pass

    ctx = cli.make_context("cli", ["--name", "-n", "--", "-a", "--b", "-"])
    args = list(ctx.reconstruct_args(include_defaults=True))
    new = cli.make_context("cli", args)
    assert (
        new.params
        == ctx.params
        == {
            "name": "-n",
            "src": "-a",
            "rest": ("--b", "-"),
        }
    )


# Edge cases


def test_edge_unparsed_context_and_no_params():
    """Requirements: R2, R5. Unparsed contexts and parameterless commands give []."""
    cli = make_r1_cli()
    ctx = click.Context(cli)
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == []

    @click.command()
    def bare():
        pass

    ctx = bare.make_context("bare", [])
    assert ctx.reconstruct_args() == []
    assert ctx.reconstruct_args(include_defaults=True) == []


def test_edge_new_list_and_context_unchanged():
    """Requirements: R1, R2. Each call returns a new list; the context is unchanged."""
    cli = make_r1_cli()
    ctx = cli.make_context("cli", list(R1_ARGV))
    params_before = dict(ctx.params)
    sources_before = {name: ctx.get_parameter_source(name) for name in ctx.params}
    args_before = list(ctx.args)

    first = ctx.reconstruct_args()
    assert isinstance(first, list)
    assert all(isinstance(x, str) for x in first)
    expected = list(first)
    first.append("junk")
    first[0] = "changed"
    second = ctx.reconstruct_args()
    assert second == expected
    assert second is not first
    ctx.reconstruct_args(include_defaults=True)

    assert ctx.params == params_before
    assert {
        name: ctx.get_parameter_source(name) for name in ctx.params
    } == sources_before
    assert ctx.args == args_before


def test_edge_unknown_params_entries_ignored():
    """Requirements: R5. ctx.params entries not matching a declared param are ignored."""
    out = []

    @click.command()
    @click.option("--name")
    @click.pass_context
    def cli(ctx, name):
        ctx.params["extra"] = "z"
        out.append(ctx.reconstruct_args(include_defaults=True))

    run(cli, ["--name", "n"])
    assert out == [["--name", "n"]]


def test_edge_hidden_option_included():
    """Requirements: R1. Hidden options are included."""

    @click.command()
    @click.option("--secret", hidden=True)
    @click.option("--flag", is_flag=True, hidden=True)
    def cli(secret, flag):
        pass

    ctx = cli.make_context("cli", ["--flag", "--secret", "s"])
    assert ctx.reconstruct_args() == ["--secret", "s", "--flag"]


def test_edge_group_and_subcommand_contexts():
    """Requirements: R1. Group context only reconstructs the group's own params."""
    out = {}

    @click.group()
    @click.option("--debug", is_flag=True)
    @click.option("--level", default="info")
    @click.pass_context
    def grp(ctx, debug, level):
        out["group"] = ctx.reconstruct_args()
        out["group_full"] = ctx.reconstruct_args(include_defaults=True)

    @grp.command()
    @click.option("--x", type=int)
    @click.argument("item")
    @click.pass_context
    def sub(ctx, x, item):
        out["sub"] = ctx.reconstruct_args()

    run(grp, ["--debug", "sub", "thing", "--x", "1"])
    assert out["group"] == ["--debug"]
    assert out["group_full"] == ["--debug", "--level", "info"]
    assert out["sub"] == ["--x", "1", "thing"]


def test_edge_extra_args_not_included():
    """Requirements: R1. ctx.args extras are not part of the result."""

    @click.command(
        context_settings={"ignore_unknown_options": True, "allow_extra_args": True}
    )
    @click.option("--name")
    def cli(name):
        pass

    ctx = cli.make_context("cli", ["--name", "n", "--unknown", "extra"])
    assert ctx.args == ["--unknown", "extra"]
    assert ctx.reconstruct_args() == ["--name", "n"]
    assert ctx.args == ["--unknown", "extra"]


def test_edge_context_subclass_inherits():
    """Requirements: R1. Context subclasses inherit the method; it is public API."""

    class MyContext(click.Context):
        pass

    @click.command()
    @click.option("--name")
    def cli(name):
        pass

    cli.context_class = MyContext
    ctx = cli.make_context("cli", ["--name", "n"])
    assert isinstance(ctx, MyContext)
    assert ctx.reconstruct_args() == ["--name", "n"]

    assert click.core.Context.reconstruct_args is click.Context.reconstruct_args
    sig = inspect.signature(click.Context.reconstruct_args)
    assert sig.parameters["include_defaults"].default is False
    assert "versionadded:: 8.6" in click.Context.reconstruct_args.__doc__
