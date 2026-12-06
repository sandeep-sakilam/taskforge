import enum
import types
import warnings

import click
from click.testing import CliRunner


class Speed(enum.Enum):
    FAST = "f"
    SAFE = "s"


def _complete(choice, incomplete="", ctx=None):
    cli = click.Command("cli", params=[click.Option(["--m"], type=choice)])
    if ctx is None:
        ctx = click.Context(cli)
    return choice.shell_complete(ctx, cli.params[0], incomplete)


def _pairs(choice, incomplete="", ctx=None):
    return [(i.value, i.help) for i in _complete(choice, incomplete, ctx)]


def _mode_cli(**kwargs):
    return click.Command(
        "cli",
        params=[
            click.Option(
                ["--mode"],
                type=click.Choice(["fast", "safe"], **kwargs),
            )
        ],
    )


def _invoke(cli, words, cword, shell):
    return CliRunner().invoke(
        cli,
        env={
            "COMP_WORDS": words,
            "COMP_CWORD": cword,
            "_CLI_COMPLETE": f"{shell}_complete",
        },
    )


# R1


def test_shell_complete_items_have_help():
    """Requirements: R1. Items carry help from the mapping, in choice order."""
    mode = click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"})
    items = _complete(mode, "")
    assert len(items) == 2
    assert items[0].value == "fast"
    assert items[0].help == "Skip checks"
    assert items[0].type == "plain"
    assert items[1].value == "safe"
    assert items[1].help is None
    assert items[1].type == "plain"


def test_shell_complete_prefix_filter():
    """Requirements: R1. Prefix matching still applies with choice_help."""
    mode = click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"})
    items = _complete(mode, "s")
    assert len(items) == 1
    assert items[0].value == "safe"
    assert items[0].help is None
    assert items[0].type == "plain"

    assert _pairs(mode, "f") == [("fast", "Skip checks")]
    assert _pairs(mode, "x") == []


def test_shell_complete_filtered_out_choices_with_help():
    """Requirements: R1, R2. Filtered choices produce no items even with help."""
    mode = click.Choice(
        ["fast", "safe", "slow"],
        choice_help={"fast": "A", "safe": "B", "slow": "C"},
    )
    assert _pairs(mode, "s") == [("safe", "B"), ("slow", "C")]
    assert _pairs(mode, "sa") == [("safe", "B")]
    assert _pairs(mode, "") == [("fast", "A"), ("safe", "B"), ("slow", "C")]


def test_shell_complete_with_real_context_example():
    """Requirements: R1. Example from the specification."""
    mode = click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"})
    cli = click.Command("cli", params=[click.Option(["--mode"], type=mode)])
    ctx = click.Context(cli)
    param = cli.params[0]
    out = [(i.value, i.type, i.help) for i in mode.shell_complete(ctx, param, "")]
    assert out == [("fast", "plain", "Skip checks"), ("safe", "plain", None)]


# R2


def test_lookup_by_original_and_normalized_key():
    """Requirements: R2. Keys may be the original value or the normalized string."""
    c = click.Choice(
        ["Fast", "Safe"],
        case_sensitive=False,
        choice_help={"Fast": "Skip checks", "safe": "Run checks"},
    )
    assert _pairs(c, "") == [("fast", "Skip checks"), ("safe", "Run checks")]


def test_original_value_wins_over_normalized():
    """Requirements: R2. On conflict the original value's entry wins."""
    c = click.Choice(
        ["Fast"], case_sensitive=False, choice_help={"Fast": "A", "fast": "B"}
    )
    assert _pairs(c, "") == [("fast", "A")]

    # Order of the keys in the mapping does not matter.
    c = click.Choice(
        ["Fast"], case_sensitive=False, choice_help={"fast": "B", "Fast": "A"}
    )
    assert _pairs(c, "") == [("fast", "A")]

    c = click.Choice(
        ["Fast", "Safe"],
        case_sensitive=False,
        choice_help={"Fast": "Skip checks", "fast": "ignored", "safe": "Run checks"},
    )
    assert _pairs(c, "") == [("fast", "Skip checks"), ("safe", "Run checks")]


def test_key_neither_original_nor_normalized_does_not_match():
    """Requirements: R2. With case_sensitive=False, key "FAST" for "fast" is no match."""
    c = click.Choice(["fast"], case_sensitive=False, choice_help={"FAST": "x"})
    assert _pairs(c, "") == [("fast", None)]

    # Case-sensitive: a differently cased key also does not match.
    c = click.Choice(["fast"], choice_help={"Fast": "x"})
    assert _pairs(c, "") == [("fast", None)]


def test_lookup_uses_token_normalize_func():
    """Requirements: R2. Normalized lookup includes the token_normalize_func."""
    c = click.Choice(["FAST", "SAFE"], choice_help={"fast": "lower", "SAFE": "orig"})
    cli = click.Command("cli", params=[click.Option(["--m"], type=c)])
    ctx = click.Context(cli, token_normalize_func=lambda s: s.lower())
    items = c.shell_complete(ctx, cli.params[0], "")
    assert [(i.value, i.help) for i in items] == [("fast", "lower"), ("safe", "orig")]


def test_case_insensitive_prefix_with_help():
    """Requirements: R2, R1. Case-insensitive prefix matching is unchanged."""
    c = click.Choice(
        ["Fast", "Safe"], case_sensitive=False, choice_help={"Fast": "A", "safe": "B"}
    )
    assert _pairs(c, "F") == [("fast", "A")]
    assert _pairs(c, "s") == [("safe", "B")]


def test_non_string_choices():
    """Requirements: R2. Non-string choices match by original value or str form."""
    c = click.Choice([1, 2], choice_help={1: "one", "2": "two"})
    assert _pairs(c, "") == [("1", "one"), ("2", "two")]


# R3


def test_enum_member_and_name_keys():
    """Requirements: R3. Enum members and normalized names are valid keys."""
    c = click.Choice(
        Speed, choice_help={Speed.FAST: "Skip checks", "SAFE": "Run checks"}
    )
    assert _pairs(c, "") == [("FAST", "Skip checks"), ("SAFE", "Run checks")]


def test_enum_value_key_does_not_match():
    """Requirements: R3. A key equal to the member's .value is not a match."""
    c = click.Choice(Speed, choice_help={"f": "x", "s": "y"})
    assert _pairs(c, "") == [("FAST", None), ("SAFE", None)]


def test_enum_member_wins_over_name():
    """Requirements: R3, R2. Member key beats the normalized-name key."""
    c = click.Choice(Speed, choice_help={"FAST": "name", Speed.FAST: "member"})
    assert _pairs(c, "") == [("FAST", "member"), ("SAFE", None)]


def test_enum_case_insensitive_normalized_name():
    """Requirements: R3. Normalized name of a case-insensitive enum is casefolded."""
    c = click.Choice(
        Speed, case_sensitive=False, choice_help={"fast": "lower", "SAFE": "upper"}
    )
    assert _pairs(c, "") == [("fast", "lower"), ("safe", None)]


# R4


def test_full_zsh_complete():
    """Requirements: R4. Exact zsh output shows choice help."""
    cli = _mode_cli(choice_help={"fast": "Skip checks"})
    result = _invoke(cli, "cli --mode", "2", "zsh")
    assert result.output == "plain\nfast\nSkip checks\nplain\nsafe\n_\n"


def test_full_powershell_complete():
    """Requirements: R4. Exact PowerShell output shows choice help."""
    cli = _mode_cli(choice_help={"fast": "Skip checks"})
    result = _invoke(cli, "cli --mode", "2", "powershell")
    assert result.output == "plain\nfast\nSkip checks\nplain\nsafe\n_\n"


def test_full_bash_complete_ignores_help():
    """Requirements: R4. Bash output ignores the choice help."""
    cli = _mode_cli(choice_help={"fast": "Skip checks"})
    result = _invoke(cli, "cli --mode", "2", "bash")
    assert result.output == "plain,fast\nplain,safe\n"


def test_full_zsh_complete_prefix_and_colon_escape():
    """Requirements: R4. zsh escapes ':' only in values that have help."""
    cli = click.Command(
        "cli",
        params=[
            click.Option(
                ["--mode"],
                type=click.Choice(["a:b", "a:c"], choice_help={"a:b": "x"}),
            )
        ],
    )
    result = _invoke(cli, "cli --mode", "2", "zsh")
    assert result.output == "plain\na\\:b\nx\nplain\na:c\n_\n"

    cli = _mode_cli(choice_help={"fast": "Skip checks", "safe": "Run checks"})
    result = _invoke(cli, "cli --mode s", "2", "zsh")
    assert result.output == "plain\nsafe\nRun checks\n"


# R5


def test_full_fish_complete():
    """Requirements: R5. Exact fish output shows choice help after a tab."""
    cli = _mode_cli(choice_help={"fast": "Skip checks"})
    result = _invoke(cli, "cli --mode", "", "fish")
    assert result.output == "plain,fast\tSkip checks\nplain,safe\n"


def test_full_fish_complete_with_prefix():
    """Requirements: R5. Fish output with an incomplete prefix."""
    cli = _mode_cli(choice_help={"fast": "Skip checks", "safe": "Run checks"})
    result = _invoke(cli, "cli --mode f", "f", "fish")
    assert result.output == "plain,fast\tSkip checks\n"


# R6


def test_empty_string_description_is_none():
    """Requirements: R6. An empty description becomes help=None."""
    c = click.Choice(["fast"], choice_help={"fast": ""})
    items = _complete(c, "")
    assert len(items) == 1
    assert items[0].value == "fast"
    assert items[0].help is None


def test_empty_mapping_gives_no_help():
    """Requirements: R6. An empty mapping gives help=None for every value."""
    c = click.Choice(["fast", "safe"], choice_help={})
    assert _pairs(c, "") == [("fast", None), ("safe", None)]
    assert c.choice_help == {}


def test_unknown_keys_ignored_without_warning():
    """Requirements: R6. Keys matching no choice are silently ignored."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        c = click.Choice(["fast", "safe"], choice_help={"turbo": "x", "safe": "y"})
        assert _pairs(c, "") == [("fast", None), ("safe", "y")]
        c = click.Choice(["fast", "safe"], choice_help={"turbo": "x"})
        assert _pairs(c, "") == [("fast", None), ("safe", None)]


def test_empty_description_shell_output():
    """Requirements: R6, R4, R5. Empty help prints '_' in zsh and no tab in fish."""
    cli = _mode_cli(choice_help={"fast": "", "safe": "Run checks"})
    result = _invoke(cli, "cli --mode", "2", "zsh")
    assert result.output == "plain\nfast\n_\nplain\nsafe\nRun checks\n"
    result = _invoke(cli, "cli --mode", "", "fish")
    assert result.output == "plain,fast\nplain,safe\tRun checks\n"


# R7


def test_to_info_dict_with_choice_help():
    """Requirements: R7. Info dict includes the mapping when given."""
    info = click.Choice(("a", "b"), choice_help={"a": "Alpha"}).to_info_dict()
    assert info == {
        "param_type": "Choice",
        "name": "choice",
        "choices": ("a", "b"),
        "case_sensitive": True,
        "choice_help": {"a": "Alpha"},
    }


def test_to_info_dict_without_and_empty_choice_help():
    """Requirements: R7. No key without choice_help; empty mapping is kept."""
    assert click.Choice(("a",), choice_help={}).to_info_dict()["choice_help"] == {}
    assert click.Choice(("a", "b")).to_info_dict() == {
        "param_type": "Choice",
        "name": "choice",
        "choices": ("a", "b"),
        "case_sensitive": True,
    }
    info = click.Choice(("a", "b"), choice_help=None).to_info_dict()
    assert "choice_help" not in info


def test_choice_help_attribute():
    """Requirements: R7. The attribute is None by default, else a copied dict."""
    assert click.Choice(["a"]).choice_help is None
    assert click.Choice(["a"], choice_help=None).choice_help is None

    source = {"b": "Beta", "a": "Alpha"}
    c = click.Choice(["a", "b"], choice_help=source)
    assert type(c.choice_help) is dict
    assert list(c.choice_help.items()) == [("b", "Beta"), ("a", "Alpha")]
    source["a"] = "changed"
    source["c"] = "new"
    assert c.choice_help == {"b": "Beta", "a": "Alpha"}
    assert c.to_info_dict()["choice_help"] == {"b": "Beta", "a": "Alpha"}
    assert _pairs(c, "") == [("a", "Alpha"), ("b", "Beta")]

    proxy = types.MappingProxyType({"a": "Alpha"})
    c = click.Choice(["a", "b"], choice_help=proxy)
    assert type(c.choice_help) is dict
    assert c.choice_help == {"a": "Alpha"}
    assert _pairs(c, "") == [("a", "Alpha"), ("b", None)]


def test_option_info_dict_includes_choice_help():
    """Requirements: R7. A parameter's info dict includes the type's choice_help."""
    opt = click.Option(["--mode"], type=click.Choice(["a"], choice_help={"a": "A"}))
    assert opt.to_info_dict()["type"]["choice_help"] == {"a": "A"}


# Compatibility combined with new behaviour


def test_positional_third_parameter_and_existing_signature():
    """Requirements: R1, R2. choice_help is the third positional parameter."""
    c = click.Choice(["Fast", "safe"], False, {"Fast": "A"})
    assert c.case_sensitive is False
    assert _pairs(c, "") == [("fast", "A"), ("safe", None)]

    old = click.Choice(["Fast", "safe"], False)
    assert old.choice_help is None
    assert _pairs(old, "") == [("fast", None), ("safe", None)]


def test_conversion_errors_and_help_unchanged():
    """Requirements: R1, R4. Conversion, errors and --help are unchanged."""
    with_help = _mode_cli(choice_help={"fast": "Skip checks"})
    without = _mode_cli()

    @click.command()
    @click.option(
        "--mode", type=click.Choice(["fast", "safe"], choice_help={"fast": "Skip"})
    )
    def cli(mode):
        click.echo(repr(mode))

    runner = CliRunner()
    assert runner.invoke(cli, ["--mode", "safe"]).output == "'safe'\n"

    r1 = runner.invoke(with_help, ["--mode", "x"])
    r2 = runner.invoke(without, ["--mode", "x"])
    assert r1.exit_code == 2
    assert r1.output == r2.output
    assert (
        "Error: Invalid value for '--mode': 'x' is not one of 'fast', 'safe'."
        in r1.output
    )

    h1 = runner.invoke(with_help, ["--help"])
    h2 = runner.invoke(without, ["--help"])
    assert h1.output == h2.output
    assert "Skip checks" not in h1.output


def test_no_choice_help_completion_output_unchanged():
    """Requirements: R4, R5. Without choice_help all shells print no help."""
    cli = _mode_cli()
    assert cli.params[0].type.choice_help is None
    assert _invoke(cli, "cli --mode", "2", "zsh").output == (
        "plain\nfast\n_\nplain\nsafe\n_\n"
    )
    assert _invoke(cli, "cli --mode", "", "fish").output == (
        "plain,fast\nplain,safe\n"
    )
    assert _invoke(cli, "cli --mode", "2", "bash").output == (
        "plain,fast\nplain,safe\n"
    )
