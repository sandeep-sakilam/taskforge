import copy
import pickle

import pytest

import click
from click.shell_completion import ShellComplete
from click.testing import CliRunner

USAGE = "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n"
CONFLICT_JSON_YAML = USAGE + (
    "Error: Options '--json' and '--yaml' are mutually exclusive.\n"
)
REQUIRED_JSON_YAML = USAGE + "Error: One of the options '--json', '--yaml' is required.\n"


def _pickle_callback(json, yaml):
    click.echo(f"json={json} yaml={yaml}")


def _make_basic(required=False, **json_attrs):
    calls = []

    @click.command()
    @click.mutually_exclusive("json", "yaml", required=required)
    @click.option("--json", is_flag=True, **json_attrs)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        calls.append((json, yaml))
        click.echo(f"json={json} yaml={yaml}")

    return cli, calls


def _make_three(short=False):
    json_decls = ("-j", "--json") if short else ("--json",)

    @click.command()
    @click.mutually_exclusive("json", "yaml", "toml")
    @click.option(*json_decls, is_flag=True)
    @click.option("--yaml", is_flag=True)
    @click.option("--toml", is_flag=True)
    def cli(json, yaml, toml):
        click.echo("ran")

    return cli


# R1


def test_conflict_exact_output_and_exit_code():
    """Requirements: R1. Two conflicting flags produce the exact usage error."""
    cli, calls = _make_basic()
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    assert calls == []


def test_conflict_raises_plain_usage_error_with_context():
    """Requirements: R1. The raised exception is a plain UsageError with the ctx."""
    cli, calls = _make_basic()
    with pytest.raises(click.UsageError) as exc_info:
        cli.make_context("cli", ["--json", "--yaml"])
    exc = exc_info.value
    assert type(exc) is click.UsageError
    assert not isinstance(exc, (click.BadParameter, click.BadOptionUsage))
    assert exc.ctx is not None
    assert exc.ctx.command is cli
    assert exc.ctx.info_name == "cli"
    assert exc.format_message() == (
        "Options '--json' and '--yaml' are mutually exclusive."
    )
    assert calls == []


def test_conflict_in_non_standalone_mode():
    """Requirements: R1. Without standalone mode the UsageError propagates."""
    cli, calls = _make_basic()
    result = CliRunner().invoke(cli, ["--yaml", "--json"], standalone_mode=False)
    assert isinstance(result.exception, click.UsageError)
    assert type(result.exception) is click.UsageError
    assert result.exception.ctx.command is cli
    assert calls == []


def test_conflict_order_of_command_line_does_not_matter():
    """Requirements: R1, R3. Message order follows the decorator, not argv."""
    cli, _ = _make_basic()
    result = CliRunner().invoke(cli, ["--yaml", "--json"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML


# R2


def test_single_option_or_none_succeeds():
    """Requirements: R2. Giving one or no option runs the callback."""
    cli, calls = _make_basic()
    runner = CliRunner()
    result = runner.invoke(cli, ["--json"])
    assert result.exit_code == 0
    assert result.output == "json=True yaml=False\n"
    result = runner.invoke(cli, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=True\n"
    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=False\n"
    assert calls == [(True, False), (False, True), (False, False)]


def test_default_map_does_not_count():
    """Requirements: R2. Values from default_map are not explicit values."""
    cli, _ = _make_basic()
    result = CliRunner().invoke(cli, ["--yaml"], default_map={"json": True})
    assert result.exit_code == 0
    assert result.output == "json=True yaml=True\n"


def test_option_default_does_not_count():
    """Requirements: R2. A non-falsy default= on the option is not explicit."""
    cli, _ = _make_basic(default=True)
    result = CliRunner().invoke(cli, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=True yaml=True\n"

    @click.command()
    @click.mutually_exclusive("fmt", "out")
    @click.option("--fmt", default="text")
    @click.option("--out", default="stdout")
    def cli2(fmt, out):
        click.echo(f"{fmt} {out}")

    result = CliRunner().invoke(cli2, ["--out", "file"])
    assert result.exit_code == 0
    assert result.output == "text file\n"
    result = CliRunner().invoke(cli2, ["--out", "file", "--fmt", "csv"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--fmt' and '--out' are mutually exclusive.\n"
    )


def test_environment_variable_counts():
    """Requirements: R2. A value from an envvar counts as given."""
    cli, calls = _make_basic(envvar="APP_JSON")
    result = CliRunner().invoke(cli, ["--yaml"], env={"APP_JSON": "1"})
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    assert calls == []
    result = CliRunner().invoke(cli, [], env={"APP_JSON": "1"})
    assert result.exit_code == 0
    assert result.output == "json=True yaml=False\n"


def test_auto_envvar_prefix_counts():
    """Requirements: R2. Auto envvar values also have source ENVIRONMENT."""
    cli, _ = _make_basic()
    result = CliRunner().invoke(
        cli, ["--json"], auto_envvar_prefix="APP", env={"APP_YAML": "1"}
    )
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML


def test_prompt_value_counts():
    """Requirements: R2. A value obtained through a prompt counts as given."""

    @click.command()
    @click.mutually_exclusive("name", "json")
    @click.option("--name", prompt=True)
    @click.option("--json", is_flag=True)
    def cli(name, json):
        click.echo(f"name={name} json={json}")

    result = CliRunner().invoke(cli, ["--json"], input="bob\n")
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--name' and '--json' are mutually exclusive.\n"
    )
    assert "name=bob" not in result.output

    result = CliRunner().invoke(cli, [], input="bob\n")
    assert result.exit_code == 0
    assert result.output.endswith("name=bob json=False\n")


def test_repeated_option_counts_once():
    """Requirements: R2. Repeating the same option is not a conflict."""
    cli, _ = _make_basic()
    result = CliRunner().invoke(cli, ["--json", "--json"])
    assert result.exit_code == 0
    assert result.output == "json=True yaml=False\n"

    @click.command()
    @click.mutually_exclusive("tag", "every")
    @click.option("--tag", multiple=True)
    @click.option("--every", is_flag=True)
    def cli2(tag, every):
        click.echo(f"tag={tag!r} every={every}")

    result = CliRunner().invoke(cli2, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 0
    assert result.output == "tag=('a', 'b') every=False\n"
    result = CliRunner().invoke(cli2, ["--tag", "a", "--every"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--tag' and '--every' are mutually exclusive.\n"
    )


def test_hidden_and_unexposed_options_take_part():
    """Requirements: R2. expose_value=False and hidden=True options still count."""

    @click.command()
    @click.mutually_exclusive("json", "yaml")
    @click.option("--json", is_flag=True, expose_value=False)
    @click.option("--yaml", is_flag=True, hidden=True)
    def cli(yaml):
        click.echo(f"yaml={yaml}")

    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "yaml=True\n"
    result = CliRunner().invoke(cli, ["--json"])
    assert result.exit_code == 0
    assert result.output == "yaml=False\n"


def test_feature_switch_shared_name():
    """Requirements: R2, R4. A shared name counts as given and shows the first
    option declared with that name."""

    @click.command()
    @click.mutually_exclusive("fmt", "plain")
    @click.option("--json", "fmt", flag_value="json")
    @click.option("--xml", "fmt", flag_value="xml")
    @click.option("--plain", is_flag=True)
    def cli(fmt, plain):
        click.echo(f"fmt={fmt} plain={plain}")

    result = CliRunner().invoke(cli, ["--xml"])
    assert result.exit_code == 0
    assert result.output == "fmt=xml plain=False\n"
    result = CliRunner().invoke(cli, ["--xml", "--plain"])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: Options '--json' and '--plain' are mutually exclusive.\n"
    )
    result = CliRunner().invoke(cli, ["--plain"])
    assert result.exit_code == 0
    assert result.output.endswith("plain=True\n")


# R3


def test_three_options_all_given():
    """Requirements: R3. Three given options are listed in decorator order."""
    cli = _make_three()
    result = CliRunner().invoke(cli, ["--toml", "--yaml", "--json"])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: Options '--json', '--yaml' and '--toml' are mutually exclusive.\n"
    )
    assert "ran" not in result.output


def test_three_options_only_given_listed():
    """Requirements: R3. Only the options actually given are named."""
    cli = _make_three()
    runner = CliRunner()
    result = runner.invoke(cli, ["--toml", "--json"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--json' and '--toml' are mutually exclusive.\n"
    )
    result = runner.invoke(cli, ["--toml", "--yaml"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--yaml' and '--toml' are mutually exclusive.\n"
    )
    result = runner.invoke(cli, ["--toml"])
    assert result.exit_code == 0
    assert result.output == "ran\n"


def test_four_options_join():
    """Requirements: R3. Four options: comma joined, last two joined by 'and'."""

    @click.command()
    @click.mutually_exclusive("d", "c", "b", "a")
    @click.option("--a", is_flag=True)
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli(a, b, c, d):
        pass

    result = CliRunner().invoke(cli, ["--a", "--b", "--c", "--d"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--d', '--c', '--b' and '--a' are mutually exclusive.\n"
    )
    result = CliRunner().invoke(cli, ["--a", "--b", "--d"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--d', '--b' and '--a' are mutually exclusive.\n"
    )


def test_three_options_with_short_name_example():
    """Requirements: R3, R4. Spec example with a short option."""
    cli = _make_three(short=True)
    result = CliRunner().invoke(cli, ["--toml", "-j", "--yaml"])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == (
        "Error: Options '-j' / '--json', '--yaml' and '--toml'"
        " are mutually exclusive."
    )


# R4


def test_short_and_long_option_strings():
    """Requirements: R4. All primary option strings are shown joined by ' / '."""

    @click.command()
    @click.mutually_exclusive("json", "yaml")
    @click.option("-j", "--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        pass

    result = CliRunner().invoke(cli, ["-j", "--yaml"])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: Options '-j' / '--json' and '--yaml' are mutually exclusive.\n"
    )
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.output.endswith(
        "Error: Options '-j' / '--json' and '--yaml' are mutually exclusive.\n"
    )


def test_secondary_opts_not_shown_and_explicit_false_counts():
    """Requirements: R4. Boolean flag shows only primary opts; --no-json counts."""

    @click.command()
    @click.mutually_exclusive("json", "yaml")
    @click.option("--json/--no-json", default=False)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo(f"json={json} yaml={yaml}")

    result = CliRunner().invoke(cli, ["--no-json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli, ["--no-json"])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=False\n"


def test_envvar_suffix_not_shown():
    """Requirements: R4. show_envvar does not add an env-var suffix."""
    cli, _ = _make_basic(envvar="APP_JSON", show_envvar=True)
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli, ["--yaml"], env={"APP_JSON": "1"})
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML


def test_option_with_explicit_name_uses_option_strings():
    """Requirements: R4. Options named differently from their flags show opts."""

    @click.command()
    @click.mutually_exclusive("as_json", "as_yaml")
    @click.option("--json", "as_json", is_flag=True)
    @click.option("-y", "--yaml", "--yml", "as_yaml", is_flag=True)
    def cli(as_json, as_yaml):
        pass

    result = CliRunner().invoke(cli, ["--json", "--yml"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--json' and '-y' / '--yaml' / '--yml' are mutually"
        " exclusive.\n"
    )


# R5


def test_required_none_given():
    """Requirements: R5. required=True with no option given fails."""
    cli, calls = _make_basic(required=True)
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.output == REQUIRED_JSON_YAML
    assert calls == []
    with pytest.raises(click.UsageError) as exc_info:
        cli.make_context("cli", [])
    assert type(exc_info.value) is click.UsageError
    assert exc_info.value.ctx.command is cli


def test_required_one_given_and_conflict():
    """Requirements: R5. required=True still allows one and rejects two."""
    cli, _ = _make_basic(required=True)
    runner = CliRunner()
    result = runner.invoke(cli, ["--json"])
    assert result.exit_code == 0
    assert result.output == "json=True yaml=False\n"
    result = runner.invoke(cli, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=True\n"
    result = runner.invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML


def test_required_defaults_do_not_satisfy():
    """Requirements: R5. default_map and default= do not satisfy required."""

    @click.mutually_exclusive("json", "yaml", required=True)
    @click.command()
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True, default=True)
    def cli(json, yaml):
        click.echo(f"json={json} yaml={yaml}")

    result = CliRunner().invoke(cli, [], default_map={"json": True})
    assert result.exit_code == 2
    assert result.output == REQUIRED_JSON_YAML
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.output == REQUIRED_JSON_YAML
    result = CliRunner().invoke(cli, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=True\n"


def test_required_satisfied_by_envvar_and_prompt():
    """Requirements: R5. Env var and prompt values satisfy required."""
    cli, _ = _make_basic(required=True, envvar="APP_JSON")
    result = CliRunner().invoke(cli, [], env={"APP_JSON": "1"})
    assert result.exit_code == 0
    assert result.output == "json=True yaml=False\n"

    @click.command()
    @click.mutually_exclusive("name", "json", required=True)
    @click.option("--name", prompt=True)
    @click.option("--json", is_flag=True)
    def cli2(name, json):
        click.echo(f"name={name} json={json}")

    result = CliRunner().invoke(cli2, [], input="bob\n")
    assert result.exit_code == 0
    assert result.output.endswith("name=bob json=False\n")


def test_required_message_formatting():
    """Requirements: R5, R4. Required message lists all options in order."""

    @click.command()
    @click.mutually_exclusive("toml", "json", "yaml", required=True)
    @click.option("-j", "--json/--no-json", default=False)
    @click.option("--yaml", is_flag=True)
    @click.option("--toml", is_flag=True)
    def cli(json, yaml, toml):
        pass

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: One of the options '--toml', '-j' / '--json', '--yaml'"
        " is required.\n"
    )


def test_required_false_explicit_allows_none():
    """Requirements: R5. required=False (explicit) does not require an option."""

    @click.command()
    @click.mutually_exclusive("json", "yaml", required=False)
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo("ok")

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "ok\n"


# R6


def test_decorator_above_command():
    """Requirements: R6. The decorator works above @click.command()."""
    calls = []

    @click.mutually_exclusive("json", "yaml")
    @click.command()
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        calls.append(1)
        click.echo(f"json={json} yaml={yaml}")

    assert isinstance(cli, click.Command)
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    assert calls == []
    result = CliRunner().invoke(cli, ["--json"])
    assert result.output == "json=True yaml=False\n"


def test_decorator_below_options():
    """Requirements: R6. The decorator works below the option decorators."""

    @click.command()
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    @click.mutually_exclusive("json", "yaml")
    def cli(json, yaml):
        click.echo(f"json={json} yaml={yaml}")

    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=True\n"


def test_decorator_between_options_and_options_above_command():
    """Requirements: R6. Interleaved placement, also with options added later."""

    @click.command()
    @click.option("--json", is_flag=True)
    @click.mutually_exclusive("json", "yaml")
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo(f"json={json} yaml={yaml}")

    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML

    @click.option("--yaml", is_flag=True)
    @click.mutually_exclusive("json", "yaml")
    @click.command("cli")
    @click.option("--json", is_flag=True)
    def cli2(json, yaml):
        click.echo(f"json={json} yaml={yaml}")

    result = CliRunner().invoke(cli2, ["--yaml", "--json"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli2, ["--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=False yaml=True\n"


def test_returns_same_kind():
    """Requirements: R6. A function stays a function, a Command the same Command."""

    def func(json, yaml):
        pass

    decorated = click.mutually_exclusive("json", "yaml")(func)
    assert callable(decorated)
    assert not isinstance(decorated, click.Command)

    cmd = click.Command(
        "cli",
        callback=_pickle_callback,
        params=[
            click.Option(["--json"], is_flag=True),
            click.Option(["--yaml"], is_flag=True),
        ],
    )
    assert click.mutually_exclusive("json", "yaml")(cmd) is cmd
    result = CliRunner().invoke(cmd, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML

    grp = click.Group("cli")
    assert click.mutually_exclusive("a", "b")(grp) is grp
    assert isinstance(grp, click.Group)


def test_group_checks_before_subcommand():
    """Requirements: R6. On a group the check runs before subcommand resolution."""
    calls = []

    @click.group()
    @click.mutually_exclusive("json", "yaml")
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def grp(json, yaml):
        calls.append("grp")

    @grp.command()
    def sub():
        calls.append("sub")
        click.echo("sub ran")

    group_usage = (
        "Usage: grp [OPTIONS] COMMAND [ARGS]...\nTry 'grp --help' for help.\n\n"
    )
    result = CliRunner().invoke(grp, ["--json", "--yaml", "sub"])
    assert result.exit_code == 2
    assert result.output == group_usage + (
        "Error: Options '--json' and '--yaml' are mutually exclusive.\n"
    )
    assert calls == []

    result = CliRunner().invoke(grp, ["--json", "--yaml", "nosuch"])
    assert result.exit_code == 2
    assert result.output == group_usage + (
        "Error: Options '--json' and '--yaml' are mutually exclusive.\n"
    )

    result = CliRunner().invoke(grp, ["--json", "sub"])
    assert result.exit_code == 0
    assert result.output == "sub ran\n"
    assert calls == ["grp", "sub"]


def test_decorator_above_group_and_on_subcommand():
    """Requirements: R6. Above @click.group() and on a subcommand."""

    @click.mutually_exclusive("json", "yaml")
    @click.group()
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def grp(json, yaml):
        pass

    @grp.command()
    @click.mutually_exclusive("a", "b")
    @click.option("--a", is_flag=True)
    @click.option("--b", is_flag=True)
    def sub(a, b):
        click.echo(f"a={a} b={b}")

    result = CliRunner().invoke(grp, ["--yaml", "--json", "sub"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--json' and '--yaml' are mutually exclusive.\n"
    )
    result = CliRunner().invoke(grp, ["--json", "sub", "--a", "--b"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: grp sub [OPTIONS]\nTry 'grp sub --help' for help.\n\n"
        "Error: Options '--a' and '--b' are mutually exclusive.\n"
    )
    result = CliRunner().invoke(grp, ["--json", "sub", "--b"])
    assert result.exit_code == 0
    assert result.output == "a=False b=True\n"


def test_multiple_groups_first_in_source_reported():
    """Requirements: R6. Several groups are checked top to bottom."""

    @click.command()
    @click.mutually_exclusive("c", "d")
    @click.mutually_exclusive("a", "b")
    @click.option("--a", is_flag=True)
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli(a, b, c, d):
        click.echo("ran")

    runner = CliRunner()
    result = runner.invoke(cli, ["--a", "--b", "--c", "--d"])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: Options '--c' and '--d' are mutually exclusive.\n"
    )
    result = runner.invoke(cli, ["--a", "--b", "--c"])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: Options '--a' and '--b' are mutually exclusive.\n"
    )
    # Groups are independent: one option from each group is fine.
    result = runner.invoke(cli, ["--a", "--c"])
    assert result.exit_code == 0
    assert result.output == "ran\n"

    @click.command()
    @click.mutually_exclusive("a", "b")
    @click.mutually_exclusive("c", "d")
    @click.option("--a", is_flag=True)
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli2(a, b, c, d):
        pass

    result = runner.invoke(cli2, ["--c", "--d", "--a", "--b"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--a' and '--b' are mutually exclusive.\n"
    )


def test_multiple_groups_mixed_placement_order():
    """Requirements: R6. Source order also holds across @click.command()."""

    @click.mutually_exclusive("c", "d")
    @click.command()
    @click.mutually_exclusive("a", "b")
    @click.option("--a", is_flag=True)
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli(a, b, c, d):
        pass

    result = CliRunner().invoke(cli, ["--a", "--b", "--c", "--d"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--c' and '--d' are mutually exclusive.\n"
    )

    @click.mutually_exclusive("a", "b", required=True)
    @click.command()
    @click.mutually_exclusive("c", "d")
    @click.option("--a", is_flag=True)
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True)
    @click.option("--d", is_flag=True)
    def cli2(a, b, c, d):
        pass

    result = CliRunner().invoke(cli2, ["--c", "--d"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: One of the options '--a', '--b' is required.\n"
    )
    result = CliRunner().invoke(cli2, ["--a", "--c", "--d"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--c' and '--d' are mutually exclusive.\n"
    )


def test_help_and_info_dict_unchanged():
    """Requirements: R6. Help output and to_info_dict are not affected."""

    def build(with_constraint):
        def cb(json, yaml):
            """Export data."""

        f = click.option("--yaml", is_flag=True, help="YAML output.")(cb)
        f = click.option("--json", is_flag=True, help="JSON output.")(f)
        if with_constraint:
            f = click.mutually_exclusive("json", "yaml")(f)
        return click.command("cli")(f)

    plain = build(False)
    constrained = build(True)
    runner = CliRunner()
    help_plain = runner.invoke(plain, ["--help"])
    help_constrained = runner.invoke(constrained, ["--help"])
    assert help_constrained.exit_code == 0
    assert help_constrained.output == help_plain.output
    assert "exclusive" not in help_constrained.output
    assert constrained.to_info_dict(click.Context(constrained)) == plain.to_info_dict(
        click.Context(plain)
    )
    assert runner.invoke(constrained, ["--json", "--yaml"]).exit_code == 2


def test_deepcopy_and_pickle_keep_constraint():
    """Requirements: R6, R1. Copies of a constrained command keep working."""
    cmd = click.Command(
        "cli",
        callback=_pickle_callback,
        params=[
            click.Option(["--json"], is_flag=True),
            click.Option(["--yaml"], is_flag=True),
        ],
    )
    click.mutually_exclusive("json", "yaml")(cmd)
    runner = CliRunner()
    for copied in (copy.deepcopy(cmd), pickle.loads(pickle.dumps(cmd))):
        result = runner.invoke(copied, ["--json", "--yaml"])
        assert result.exit_code == 2
        assert result.output == CONFLICT_JSON_YAML
        result = runner.invoke(copied, ["--yaml"])
        assert result.exit_code == 0
        assert result.output == "json=False yaml=True\n"


# R7


def test_missing_required_option_takes_precedence():
    """Requirements: R7. A missing required option is reported first."""

    @click.command()
    @click.mutually_exclusive("json", "yaml", required=True)
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    @click.option("--name", required=True)
    def cli(json, yaml, name):
        pass

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 2
    assert result.output.endswith("Error: Missing option '--name'.\n")
    assert "required." not in result.output
    result = CliRunner().invoke(cli, ["--json", "--yaml"])
    assert result.exit_code == 2
    assert result.output.endswith("Error: Missing option '--name'.\n")
    result = CliRunner().invoke(cli, ["--json", "--yaml", "--name", "x"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Options '--json' and '--yaml' are mutually exclusive.\n"
    )


def test_conversion_error_takes_precedence():
    """Requirements: R7. A type conversion error is reported first."""

    @click.command()
    @click.mutually_exclusive("json", "yaml")
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    @click.option("--count", type=int)
    def cli(json, yaml, count):
        pass

    result = CliRunner().invoke(cli, ["--json", "--yaml", "--count", "x"])
    assert result.exit_code == 2
    assert result.output == USAGE + (
        "Error: Invalid value for '--count': 'x' is not a valid integer.\n"
    )
    result = CliRunner().invoke(cli, ["--json", "--yaml", "--count", "3"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML


def test_eager_help_and_version_take_precedence():
    """Requirements: R7. --help and --version win over the constraint."""

    @click.command()
    @click.version_option("1.0")
    @click.mutually_exclusive("json", "yaml", required=True)
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["--json", "--yaml", "--help"])
    assert result.exit_code == 0
    assert result.output.startswith("Usage: cli [OPTIONS]\n")
    assert "Error" not in result.output
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Error" not in result.output
    result = runner.invoke(cli, ["--json", "--yaml", "--version"])
    assert result.exit_code == 0
    assert result.output == "cli, version 1.0\n"
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert result.output == "cli, version 1.0\n"
    result = runner.invoke(cli, [])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: One of the options '--json', '--yaml' is required.\n"
    )


def test_constraint_before_extra_arguments_check():
    """Requirements: R7. The constraint is checked before extra arguments."""
    cli, _ = _make_basic()
    result = CliRunner().invoke(cli, ["--json", "--yaml", "extra"])
    assert result.exit_code == 2
    assert result.output == CONFLICT_JSON_YAML
    result = CliRunner().invoke(cli, ["--json", "extra"])
    assert result.exit_code == 2
    assert result.output == USAGE + "Error: Got unexpected extra argument (extra)\n"


def test_resilient_parsing_skips_check():
    """Requirements: R7. With resilient_parsing the check is skipped."""
    cli, _ = _make_basic(required=True)
    ctx = cli.make_context("cli", ["--json", "--yaml"], resilient_parsing=True)
    assert ctx.params == {"json": True, "yaml": True}
    ctx = cli.make_context("cli", [], resilient_parsing=True)
    assert ctx.params == {"json": False, "yaml": False}
    with pytest.raises(click.UsageError):
        cli.make_context("cli", ["--json", "--yaml"])


def test_shell_completion_unaffected():
    """Requirements: R7. Shell completion ignores the constraint."""
    grp = click.Group(
        "cli",
        params=[
            click.Option(["--json"], is_flag=True),
            click.Option(["--yaml"], is_flag=True),
        ],
        commands=[click.Command("x"), click.Command("y")],
    )
    click.mutually_exclusive("json", "yaml", required=True)(grp)
    comp = ShellComplete(grp, {}, grp.name, "_CLICK_COMPLETE")
    words = [c.value for c in comp.get_completions(["--json", "--yaml"], "")]
    assert words == ["x", "y"]
    words = [c.value for c in comp.get_completions([], "")]
    assert words == ["x", "y"]
    result = CliRunner().invoke(grp, ["--json", "--yaml", "x"])
    assert result.exit_code == 2


def test_ctx_invoke_and_forward_do_not_check():
    """Requirements: R7. ctx.invoke and ctx.forward do not parse arguments."""
    inner, calls = _make_basic(required=True)

    @click.command()
    @click.pass_context
    def outer(ctx):
        ctx.invoke(inner, json=True, yaml=True)

    result = CliRunner().invoke(outer, [])
    assert result.exit_code == 0
    assert result.output == "json=True yaml=True\n"

    @click.command()
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    @click.pass_context
    def fwd(ctx, json, yaml):
        ctx.forward(inner)

    result = CliRunner().invoke(fwd, ["--json", "--yaml"])
    assert result.exit_code == 0
    assert result.output == "json=True yaml=True\n"
    assert calls == [(True, True), (True, True)]


# R8


def test_too_few_names():
    """Requirements: R8. Fewer than two names raise TypeError immediately."""
    with pytest.raises(TypeError) as exc_info:
        click.mutually_exclusive("json")
    assert str(exc_info.value) == (
        "mutually_exclusive() requires at least two parameter names."
    )
    with pytest.raises(TypeError) as exc_info:
        click.mutually_exclusive()
    assert str(exc_info.value) == (
        "mutually_exclusive() requires at least two parameter names."
    )
    with pytest.raises(TypeError) as exc_info:
        click.mutually_exclusive("json", required=True)
    assert str(exc_info.value) == (
        "mutually_exclusive() requires at least two parameter names."
    )


def test_duplicate_names():
    """Requirements: R8. Duplicate names raise TypeError immediately."""
    with pytest.raises(TypeError) as exc_info:
        click.mutually_exclusive("json", "json")
    assert str(exc_info.value) == (
        "mutually_exclusive() got duplicate parameter name 'json'."
    )
    with pytest.raises(TypeError) as exc_info:
        click.mutually_exclusive("json", "yaml", "yaml")
    assert str(exc_info.value) == (
        "mutually_exclusive() got duplicate parameter name 'yaml'."
    )


def test_unknown_name_raises_at_parse_time():
    """Requirements: R8. An unknown name raises TypeError when parsing."""

    decorator = click.mutually_exclusive("json", "xml")

    @click.command()
    @decorator
    @click.option("--json", is_flag=True)
    @click.option("--yaml", is_flag=True)
    def cli(json, yaml):
        click.echo("ran")

    for args in ([], ["--json"]):
        result = CliRunner().invoke(cli, args)
        assert isinstance(result.exception, TypeError)
        assert not isinstance(result.exception, click.UsageError)
        assert str(result.exception) == (
            "mutually_exclusive(): no option named 'xml' on command 'cli'."
        )
        assert "ran" not in result.output
        assert "Usage:" not in result.output

    with pytest.raises(TypeError) as exc_info:
        cli.make_context("cli", [])
    assert str(exc_info.value) == (
        "mutually_exclusive(): no option named 'xml' on command 'cli'."
    )


def test_argument_name_is_not_an_option():
    """Requirements: R8. A name that matches only an Argument raises TypeError."""

    @click.command("export")
    @click.mutually_exclusive("json", "xml")
    @click.option("--json", is_flag=True)
    @click.argument("xml", required=False)
    def cli(json, xml):
        click.echo("ran")

    result = CliRunner().invoke(cli, ["--json"])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) == (
        "mutually_exclusive(): no option named 'xml' on command 'export'."
    )
    assert "ran" not in result.output


def test_command_without_params_raises_at_parse_time():
    """Requirements: R8. No params: decoration succeeds, parsing raises."""

    @click.command()
    @click.mutually_exclusive("json", "yaml")
    def cli():
        click.echo("ran")

    result = CliRunner().invoke(cli, [])
    assert isinstance(result.exception, TypeError)
    assert str(result.exception) in {
        "mutually_exclusive(): no option named 'json' on command 'cli'.",
        "mutually_exclusive(): no option named 'yaml' on command 'cli'.",
    }
    assert "ran" not in result.output


def test_importable_from_decorators():
    """Requirements: R8, R1. The decorator is exported from click.decorators."""
    from click.decorators import mutually_exclusive

    assert mutually_exclusive is click.mutually_exclusive
    assert "mutually_exclusive" in dir(click)
