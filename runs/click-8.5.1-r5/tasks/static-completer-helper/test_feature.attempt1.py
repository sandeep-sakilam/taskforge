import click
import click.shell_completion
from click.shell_completion import CompletionItem
from click.shell_completion import ShellComplete
from click.testing import CliRunner
from click.types import StringParamType

REGIONS = {"eu": "Europe", "us": "United States", "us-west": None}


def _static_completer(*args, **kwargs):
    return click.shell_completion.static_completer(*args, **kwargs)


def _values(items):
    return [i.value for i in items]


def _region_cli():
    @click.command()
    @click.option("--region", shell_complete=_static_completer(dict(REGIONS)))
    def cli(region):
        click.echo(region)

    return cli


def test_mapping_prefix_with_help():
    """Requirements: R1. Mapping input yields plain items with mapped help."""
    f = _static_completer({"eu": "Europe", "us": "United States", "us-west": None})
    assert callable(f)
    result = f(None, None, "u")
    assert isinstance(result, list)
    assert all(isinstance(i, CompletionItem) for i in result)
    assert [(i.value, i.help, i.type) for i in result] == [
        ("us", "United States", "plain"),
        ("us-west", None, "plain"),
    ]


def test_mapping_empty_incomplete_returns_all_in_order():
    """Requirements: R1. Empty incomplete returns every value in given order."""
    f = _static_completer({"eu": "Europe", "us": "United States", "us-west": None})
    items = f(None, None, "")
    assert [(i.value, i.help, i.type) for i in items] == [
        ("eu", "Europe", "plain"),
        ("us", "United States", "plain"),
        ("us-west", None, "plain"),
    ]
    # Order follows input order, not sorted order.
    g = _static_completer({"zz": "last", "aa": "first", "mm": None})
    assert _values(g(None, None, "")) == ["zz", "aa", "mm"]


def test_ctx_and_param_not_inspected():
    """Requirements: R1. Real ctx/param and None give identical results."""
    f = _static_completer(dict(REGIONS))
    cmd = click.Command("cli", params=[click.Option(["--region"])])
    ctx = click.Context(cmd)
    param = cmd.params[0]
    with_real = [(i.value, i.help, i.type) for i in f(ctx, param, "u")]
    with_none = [(i.value, i.help, i.type) for i in f(None, None, "u")]
    assert with_real == with_none == [
        ("us", "United States", "plain"),
        ("us-west", None, "plain"),
    ]
    # Object types that are clearly not a Context/Parameter also work.
    assert _values(f(object(), "param", "e")) == ["eu"]


def test_mapping_full_value_and_help_edge_cases():
    """Requirements: R1. Full value matches itself; '' help kept; help unchanged."""
    f = _static_completer(dict(REGIONS))
    assert _values(f(None, None, "us")) == ["us", "us-west"]
    assert _values(f(None, None, "us-west")) == ["us-west"]
    assert f(None, None, "x") == []

    g = _static_completer({"a": "", "b": "  Some\tHelp \n", "c": None})
    items = g(None, None, "")
    assert items[0].help == ""
    assert items[1].help == "  Some\tHelp \n"
    assert items[2].help is None


def test_docstring_versionadded_and_not_top_level():
    """Requirements: R1. Documented as new in 8.6, not exported from click."""
    from click.shell_completion import static_completer

    assert static_completer.__doc__ is not None
    assert ".. versionadded:: 8.6" in static_completer.__doc__
    assert not hasattr(click, "static_completer")


def test_list_prefix_matching():
    """Requirements: R2. Non-mapping iterable gives items without help."""
    f = _static_completer(["json", "yaml", "jsonl"])
    items = f(None, None, "js")
    assert [(i.value, i.help, i.type) for i in items] == [
        ("json", None, "plain"),
        ("jsonl", None, "plain"),
    ]
    assert f(None, None, "x") == []
    assert _values(f(None, None, "")) == ["json", "yaml", "jsonl"]
    assert _values(f(None, None, "json")) == ["json", "jsonl"]


def test_tuple_and_set_like_iterables():
    """Requirements: R2. Tuples and other iterables are accepted."""
    f = _static_completer(("json", "yaml", "jsonl"))
    assert _values(f(None, None, "js")) == ["json", "jsonl"]
    g = _static_completer(iter(["b", "a"]))
    assert _values(g(None, None, "")) == ["b", "a"]


def test_generator_consumed_once():
    """Requirements: R2. A generator is read fully when the helper is called."""
    gen = (v for v in ["json", "yaml", "jsonl"])
    f = _static_completer(gen)
    first = _values(f(None, None, "js"))
    second = _values(f(None, None, "js"))
    third = _values(f(None, None, ""))
    assert first == second == ["json", "jsonl"]
    assert third == ["json", "yaml", "jsonl"]
    assert _values(f(None, None, "")) == ["json", "yaml", "jsonl"]


def test_values_copied_at_call_time():
    """Requirements: R2. Mutating the original list or mapping later has no effect."""
    values = ["json", "yaml"]
    f = _static_completer(values)
    values.append("jsonl")
    values.remove("yaml")
    values[0] = "toml"
    assert _values(f(None, None, "")) == ["json", "yaml"]

    mapping = {"eu": "Europe", "us": "United States"}
    g = _static_completer(mapping)
    mapping["eu"] = "Changed"
    mapping["uk"] = "United Kingdom"
    del mapping["us"]
    items = g(None, None, "")
    assert [(i.value, i.help) for i in items] == [
        ("eu", "Europe"),
        ("us", "United States"),
    ]


def test_values_with_special_characters_unchanged():
    """Requirements: R2. Values with ':' or spaces are returned unchanged."""
    f = _static_completer(["a:b", "a b", "a\\c"])
    assert _values(f(None, None, "a")) == ["a:b", "a b", "a\\c"]
    assert _values(f(None, None, "a:")) == ["a:b"]
    assert _values(f(None, None, "a ")) == ["a b"]


def test_case_sensitive_default():
    """Requirements: R3. Default matching is case-sensitive."""
    f = _static_completer(["Alpha", "beta", "ALPHA2"])
    assert f(None, None, "al") == []
    assert _values(f(None, None, "Al")) == ["Alpha"]
    assert _values(f(None, None, "AL")) == ["ALPHA2"]
    explicit = _static_completer(["Alpha", "beta", "ALPHA2"], case_sensitive=True)
    assert explicit(None, None, "al") == []


def test_case_insensitive_keeps_spelling():
    """Requirements: R3. case_sensitive=False matches ignoring case, keeps spelling."""
    f = _static_completer(["Alpha", "beta", "ALPHA2"], case_sensitive=False)
    assert _values(f(None, None, "al")) == ["Alpha", "ALPHA2"]
    assert _values(f(None, None, "AL")) == ["Alpha", "ALPHA2"]
    assert _values(f(None, None, "B")) == ["beta"]
    assert _values(f(None, None, "")) == ["Alpha", "beta", "ALPHA2"]
    assert f(None, None, "x") == []


def test_case_insensitive_uses_casefold():
    """Requirements: R3. Comparison uses str.casefold, not lower."""
    f = _static_completer(["Straße"], case_sensitive=False)
    assert _values(f(None, None, "STRASS")) == ["Straße"]
    assert _values(f(None, None, "strasse")) == ["Straße"]
    g = _static_completer(["Straße"])
    assert g(None, None, "STRASS") == []


def test_case_insensitive_mapping_keeps_help():
    """Requirements: R3. Case-insensitive matching on a mapping keeps help text."""
    f = _static_completer({"EU": "Europe", "us": None}, case_sensitive=False)
    items = f(None, None, "e")
    assert [(i.value, i.help, i.type) for i in items] == [("EU", "Europe", "plain")]


def test_option_get_completions():
    """Requirements: R4. ShellComplete uses the helper's suggestions."""
    cli = _region_cli()
    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    items = comp.get_completions(["--region"], "u")
    assert [i.value for i in items] == ["us", "us-west"]
    assert [i.help for i in items] == ["United States", None]
    items = comp.get_completions(["--region"], "")
    assert [i.value for i in items] == ["eu", "us", "us-west"]


def test_option_accepts_any_value():
    """Requirements: R4. The helper does not restrict accepted values."""
    cli = _region_cli()
    result = CliRunner().invoke(cli, ["--region", "asia"])
    assert result.exit_code == 0
    assert result.output == "asia\n"
    result = CliRunner().invoke(cli, ["--region", "us"])
    assert result.exit_code == 0
    assert result.output == "us\n"


def test_parameter_type_unchanged():
    """Requirements: R4. The parameter type stays the default string type."""
    cli = _region_cli()
    opt = next(p for p in cli.params if p.name == "region")
    assert isinstance(opt.type, StringParamType)
    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    assert [i.value for i in comp.get_completions(["--region"], "e")] == ["eu"]


def test_argument_with_static_completer():
    """Requirements: R4. Works on an Argument too, and accepts any value."""

    @click.command()
    @click.argument("fmt", shell_complete=_static_completer(["json", "yaml", "jsonl"]))
    def cli(fmt):
        click.echo(fmt)

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    items = comp.get_completions([], "js")
    assert [(i.value, i.help) for i in items] == [("json", None), ("jsonl", None)]
    result = CliRunner().invoke(cli, ["xml"])
    assert result.exit_code == 0
    assert result.output == "xml\n"


def test_zsh_end_to_end():
    """Requirements: R5. zsh completion output through the CLI runner."""
    cli = _region_cli()
    result = CliRunner().invoke(
        cli,
        env={
            "_CLI_COMPLETE": "zsh_complete",
            "COMP_WORDS": "cli --region u",
            "COMP_CWORD": "2",
        },
    )
    assert result.exit_code == 0
    assert result.output == "plain\nus\nUnited States\nplain\nus-west\n_\n"


def test_zsh_end_to_end_all_values():
    """Requirements: R5. zsh completion with empty incomplete lists all values."""
    cli = _region_cli()
    result = CliRunner().invoke(
        cli,
        env={
            "_CLI_COMPLETE": "zsh_complete",
            "COMP_WORDS": "cli --region ",
            "COMP_CWORD": "2",
        },
    )
    assert result.exit_code == 0
    assert result.output == (
        "plain\neu\nEurope\nplain\nus\nUnited States\nplain\nus-west\n_\n"
    )


def test_fish_end_to_end():
    """Requirements: R5. fish completion shows the mapped help text."""
    cli = _region_cli()
    result = CliRunner().invoke(
        cli,
        env={
            "_CLI_COMPLETE": "fish_complete",
            "COMP_WORDS": "cli --region u",
            "COMP_CWORD": "u",
        },
    )
    assert result.exit_code == 0
    assert result.output == "plain,us\tUnited States\nplain,us-west\n"


def test_deduplicate_keeps_first():
    """Requirements: R6. Duplicates removed, first occurrence position kept."""
    f = _static_completer(["b", "a", "b", "c"])
    assert _values(f(None, None, "")) == ["b", "a", "c"]
    assert _values(f(None, None, "b")) == ["b"]
    g = _static_completer(x for x in ["x", "y", "x", "y", "z"])
    assert _values(g(None, None, "")) == ["x", "y", "z"]


def test_case_variants_are_distinct():
    """Requirements: R6. Values differing only in case are both kept."""
    f = _static_completer(["a", "A", "a"], case_sensitive=False)
    assert _values(f(None, None, "")) == ["a", "A"]
    assert _values(f(None, None, "a")) == ["a", "A"]
    g = _static_completer(["a", "A"])
    assert _values(g(None, None, "")) == ["a", "A"]
    assert _values(g(None, None, "A")) == ["A"]


def test_empty_values():
    """Requirements: R6. Empty input yields a callable that always returns []."""
    for empty in ([], (), {}, (x for x in [])):
        f = _static_completer(empty)
        assert f(None, None, "") == []
        assert f(None, None, "a") == []
    f = _static_completer([], case_sensitive=False)
    assert f(None, None, "") == []


def test_empty_string_value():
    """Requirements: R6. An empty-string value only matches empty incomplete."""
    f = _static_completer(["", "a"])
    assert _values(f(None, None, "")) == ["", "a"]
    assert _values(f(None, None, "a")) == ["a"]


def test_single_string_rejected():
    """Requirements: R7. A str or bytes passed as values raises TypeError."""
    msg = (
        "static_completer() expects a mapping or an iterable of strings, "
        "not a single string."
    )
    for bad in ("abc", b"abc", ""):
        try:
            _static_completer(bad)
        except TypeError as e:
            assert str(e) == msg
        else:
            raise AssertionError(f"no TypeError for {bad!r}")
    try:
        _static_completer("abc", case_sensitive=False)
    except TypeError as e:
        assert str(e) == msg
    else:
        raise AssertionError("no TypeError")


def test_non_string_values_rejected():
    """Requirements: R7. Non-str values or keys raise TypeError naming the type."""
    cases = [
        (["a", 1], "int"),
        ([1.5], "float"),
        (["a", None], "NoneType"),
        ([b"a"], "bytes"),
        ({"a": "x", 3: "y"}, "int"),
        ((v for v in ["a", 2]), "int"),
    ]
    for bad, name in cases:
        try:
            _static_completer(bad)
        except TypeError as e:
            assert str(e) == f"static_completer() values must be strings, got {name}."
        else:
            raise AssertionError(f"no TypeError for {bad!r}")


def test_non_string_help_rejected():
    """Requirements: R7. Help that is neither str nor None raises TypeError."""
    cases = [
        ({"a": 2}, "int"),
        ({"a": "ok", "b": 1.0}, "float"),
        ({"a": b"help"}, "bytes"),
        ({"a": ["x"]}, "list"),
    ]
    for bad, name in cases:
        try:
            _static_completer(bad)
        except TypeError as e:
            assert (
                str(e)
                == f"static_completer() help text must be a string or None, got {name}."
            )
        else:
            raise AssertionError(f"no TypeError for {bad!r}")


def test_errors_raised_at_creation_not_completion():
    """Requirements: R7. Invalid input fails at creation, valid input never fails."""
    import pytest

    with pytest.raises(TypeError):
        _static_completer(["ok", 5], case_sensitive=False)
    with pytest.raises(TypeError):
        _static_completer({"ok": 5})
    f = _static_completer(["ok"])
    assert f(None, None, "zzz") == []
