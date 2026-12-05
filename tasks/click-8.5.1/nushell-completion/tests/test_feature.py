import io

import pytest

import click
import click.shell_completion
from click.core import Command
from click.core import Group
from click.core import Option
from click.shell_completion import add_completion_class
from click.shell_completion import BashComplete
from click.shell_completion import CompletionItem
from click.shell_completion import FishComplete
from click.shell_completion import get_completion_class
from click.shell_completion import PowerShellComplete
from click.shell_completion import shell_complete
from click.shell_completion import ShellComplete
from click.shell_completion import ZshComplete
from click.testing import CliRunner
from click.types import Path


def _nc(name="x", var="_X_COMPLETE"):
    from click.shell_completion import NushellComplete

    return NushellComplete(Command(name), {}, name, var)


def _group():
    return Group("cli", commands=[Command("a"), Command("b", help="bee")])


# R1


def test_nushell_class_importable_and_subclass():
    """Requirements: R1. The class is a ShellComplete subclass named "nu"."""
    from click.shell_completion import NushellComplete

    assert issubclass(NushellComplete, ShellComplete)
    assert NushellComplete.name == "nu"
    assert isinstance(NushellComplete.source_template, str)


def test_nushell_registered_under_nu_only():
    """Requirements: R1. Registered under "nu"; no "nushell" alias."""
    from click.shell_completion import NushellComplete

    assert get_completion_class("nu") is NushellComplete
    assert get_completion_class("nushell") is None
    assert get_completion_class("nu_") is None


def test_nushell_registration_keeps_other_shells():
    """Requirements: R1. Other built-in shells still resolve to the same classes."""
    from click.shell_completion import NushellComplete

    assert get_completion_class("nu") is NushellComplete
    assert get_completion_class("bash") is BashComplete
    assert get_completion_class("zsh") is ZshComplete
    assert get_completion_class("fish") is FishComplete
    assert get_completion_class("powershell") is PowerShellComplete
    assert get_completion_class("not_a_shell") is None


def test_nushell_not_exported_from_click():
    """Requirements: R1. Importable from click.shell_completion, not top-level click."""
    from click.shell_completion import NushellComplete

    assert NushellComplete.__module__ == "click.shell_completion"
    assert not hasattr(click, "NushellComplete")


def test_add_completion_class_overrides_nu():
    """Requirements: R1. add_completion_class(MyCls, "nu") still overrides "nu"."""
    from click.shell_completion import NushellComplete

    class MyNu(ShellComplete):
        name = "mynu"
        source_template = "custom nu source"

    assert get_completion_class("nu") is NushellComplete
    try:
        add_completion_class(MyNu, "nu")
        assert get_completion_class("nu") is MyNu
        cli = Group("cli", commands=[Command("a")])
        result = CliRunner().invoke(cli, env={"_CLI_COMPLETE": "nu_source"})
        assert result.output == "custom nu source"
    finally:
        add_completion_class(NushellComplete, "nu")

    assert get_completion_class("nu") is NushellComplete


# R2


def test_nu_source_output():
    """Requirements: R2. The nu_source script contains the required markers."""
    cli = Group("cli", commands=[Command("a"), Command("b")])
    result = CliRunner().invoke(cli, env={"_CLI_COMPLETE": "nu_source"})
    assert result.exit_code == 0
    out = result.output
    for sub in (
        "$env.config.completions.external.completer",
        "_CLI_COMPLETE",
        "nu_complete",
        "COMP_WORDS",
        "COMP_CWORD",
        "cli",
    ):
        assert sub in out, sub
    assert "%(" not in out
    assert "\r" not in out
    assert out.endswith("\n")


def test_nu_source_uses_prog_name_and_complete_var():
    """Requirements: R2. The script is generated for the given program and variable."""
    cli = Group("foo", commands=[Command("a")])
    result = CliRunner().invoke(
        cli, prog_name="foo", env={"_FOO_COMPLETE": "nu_source"}
    )
    assert result.exit_code == 0
    out = result.output
    assert "_FOO_COMPLETE" in out
    assert "nu_complete" in out
    assert "foo" in out
    assert "$env.config.completions.external.completer" in out
    assert "%(" not in out
    assert out.endswith("\n")


def test_nu_source_method_matches_cli_output():
    """Requirements: R2. NushellComplete.source() produces the printed script."""
    cli = Group("cli", commands=[Command("a"), Command("b")])
    from click.shell_completion import NushellComplete

    source = NushellComplete(cli, {}, "cli", "_CLI_COMPLETE").source()
    result = CliRunner().invoke(cli, env={"_CLI_COMPLETE": "nu_source"})
    assert result.output == source
    assert "COMP_WORDS" in source
    assert "COMP_CWORD" in source


def test_nu_source_uses_lf_line_endings(monkeypatch):
    """Requirements: R2. nu_source is written as bytes with LF line endings only."""
    stdout = io.BytesIO()
    stream = io.TextIOWrapper(stdout, encoding="utf-8", newline="\r\n")
    monkeypatch.setattr("click.utils._default_text_stdout", lambda: stream)

    cli = Group("cli", commands=[Command("a"), Command("b")])
    assert shell_complete(cli, {}, "cli", "_CLI_COMPLETE", "nu_source") == 0

    stream.flush()
    output = stdout.getvalue()
    assert b"\r" not in output
    assert b"\n" in output
    assert b"nu_complete" in output


# R3


def test_get_completion_args_trailing_space(monkeypatch):
    """Requirements: R3. A trailing space gives an empty incomplete value."""
    monkeypatch.setenv("COMP_WORDS", "cli sub --opt ")
    monkeypatch.setenv("COMP_CWORD", "3")
    nc = _nc("cli", "_CLI_COMPLETE")
    assert nc.get_completion_args() == (["sub", "--opt"], "")


def test_get_completion_args_middle_word(monkeypatch):
    """Requirements: R3. The word at COMP_CWORD is the incomplete value."""
    monkeypatch.setenv("COMP_WORDS", "cli b")
    monkeypatch.setenv("COMP_CWORD", "1")
    nc = _nc("cli", "_CLI_COMPLETE")
    assert nc.get_completion_args() == ([], "b")

    monkeypatch.setenv("COMP_WORDS", "cli sub --opt val extra")
    monkeypatch.setenv("COMP_CWORD", "2")
    assert nc.get_completion_args() == (["sub"], "--opt")


def test_get_completion_args_unclosed_quote(monkeypatch):
    """Requirements: R3. An unclosed quote is handled by split_arg_string."""
    monkeypatch.setenv("COMP_WORDS", 'cli "a b')
    monkeypatch.setenv("COMP_CWORD", "1")
    nc = _nc("cli", "_CLI_COMPLETE")
    assert nc.get_completion_args() == ([], "a b")


def test_get_completion_args_empty_and_past_end(monkeypatch):
    """Requirements: R3. Empty words and an index past the end give ""."""
    nc = _nc("cli", "_CLI_COMPLETE")
    monkeypatch.setenv("COMP_WORDS", "")
    monkeypatch.setenv("COMP_CWORD", "0")
    assert nc.get_completion_args() == ([], "")

    monkeypatch.setenv("COMP_WORDS", "cli a")
    monkeypatch.setenv("COMP_CWORD", "5")
    assert nc.get_completion_args() == (["a"], "")


def test_get_completion_args_errors_like_bash(monkeypatch):
    """Requirements: R3. Missing vars raise KeyError, non-int COMP_CWORD ValueError."""
    nc = _nc("cli", "_CLI_COMPLETE")
    monkeypatch.delenv("COMP_WORDS", raising=False)
    monkeypatch.setenv("COMP_CWORD", "1")
    with pytest.raises(KeyError):
        nc.get_completion_args()

    monkeypatch.setenv("COMP_WORDS", "cli a")
    monkeypatch.delenv("COMP_CWORD", raising=False)
    with pytest.raises(KeyError):
        nc.get_completion_args()

    monkeypatch.setenv("COMP_CWORD", "abc")
    with pytest.raises(ValueError):
        nc.get_completion_args()


# R4


def test_format_completion_plain_and_help():
    """Requirements: R4. type,value and type,value<TAB>help."""
    nc = _nc()
    assert nc.format_completion(CompletionItem("a")) == "plain,a"
    assert nc.format_completion(CompletionItem("b", help="bee")) == "plain,b\tbee"


def test_format_completion_types():
    """Requirements: R4. The item type is written before the value."""
    nc = _nc()
    assert nc.format_completion(CompletionItem("src", type="dir")) == "dir,src"
    assert nc.format_completion(CompletionItem("", type="file")) == "file,"
    assert nc.format_completion(CompletionItem("m", type="file", help="h")) == (
        "file,m\th"
    )


def test_format_completion_empty_help_and_comma_value():
    """Requirements: R4. Empty help writes no tab; values are written verbatim."""
    nc = _nc()
    assert nc.format_completion(CompletionItem("a", help="")) == "plain,a"
    assert nc.format_completion(CompletionItem("a", help=None)) == "plain,a"
    assert nc.format_completion(CompletionItem("k,v", help="h")) == "plain,k,v\th"
    assert nc.format_completion(CompletionItem("c:d", help="x:y")) == "plain,c:d\tx:y"


# R5


def test_format_completion_help_whitespace_replaced():
    """Requirements: R5. Each CR, LF and TAB in help becomes exactly one space."""
    nc = _nc()
    item = CompletionItem("v", help="line1\nline2\tx\r\ny")
    assert nc.format_completion(item) == "plain,v\tline1 line2 x  y"


def test_format_completion_help_not_stripped():
    """Requirements: R5. Nothing is stripped or collapsed."""
    nc = _nc()
    assert nc.format_completion(CompletionItem("v", help="\na\r")) == "plain,v\t a "
    assert nc.format_completion(CompletionItem("v", help="a\t\tb")) == (
        "plain,v\ta  b"
    )
    assert nc.format_completion(CompletionItem("v", help="  a  b  ")) == (
        "plain,v\t  a  b  "
    )
    assert nc.format_completion(CompletionItem("v", help="\r")) == "plain,v\t "


def test_format_completion_single_line_single_tab():
    """Requirements: R5. Each completion stays on one line with at most one tab."""
    nc = _nc()
    out = nc.format_completion(CompletionItem("--x", help="a\tb\nc\rd\r\n\te"))
    assert "\n" not in out
    assert "\r" not in out
    assert out.count("\t") == 1
    assert out == "plain,--x\ta b c d   e"


# R6


def test_full_complete_group():
    """Requirements: R6. nu_complete lists subcommands with help."""
    result = CliRunner().invoke(
        _group(),
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "", "COMP_CWORD": "0"},
    )
    assert result.exit_code == 0
    assert result.output == "plain,a\nplain,b\tbee\n"


def test_full_complete_group_prefix():
    """Requirements: R6. Only matching subcommands are listed."""
    result = CliRunner().invoke(
        _group(),
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "a b", "COMP_CWORD": "1"},
    )
    assert result.output == "plain,b\tbee\n"


def test_full_complete_example_trailing_space():
    """Requirements: R6. The documented example with a trailing space."""

    @click.group()
    def cli():
        pass

    @cli.command()
    def a():
        pass

    @cli.command(help="bee")
    def b():
        pass

    result = CliRunner().invoke(
        cli,
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "cli ", "COMP_CWORD": "1"},
    )
    assert result.output == "plain,a\nplain,b\tbee\n"


def test_full_complete_option_help_and_no_completions():
    """Requirements: R6, R5. Option help is flattened; no completions print "\\n"."""
    cli = Command("cli", params=[Option(["--name"], help="Your\nname")])
    runner = CliRunner()
    result = runner.invoke(
        cli,
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "cli --n", "COMP_CWORD": "1"},
    )
    assert result.output == "plain,--name\tYour name\n"

    result = runner.invoke(
        cli,
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "cli x", "COMP_CWORD": "1"},
    )
    assert result.exit_code == 0
    assert result.output == "\n"


def test_unknown_instruction_and_shell_still_fail():
    """Requirements: R6. nu_complete works; nu_foo and nushell_source exit 1."""
    runner = CliRunner()
    ok = runner.invoke(
        _group(),
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "", "COMP_CWORD": "0"},
    )
    assert ok.exit_code == 0
    assert ok.output == "plain,a\nplain,b\tbee\n"

    for value in ("nu_foo", "nushell_source", "nushell_complete"):
        result = runner.invoke(
            _group(),
            env={"_CLI_COMPLETE": value, "COMP_WORDS": "", "COMP_CWORD": "0"},
        )
        assert result.exit_code == 1, value
        assert result.output == "", value


def test_other_shells_complete_output_unchanged():
    """Requirements: R6. Other shells' complete output stays the same."""
    runner = CliRunner()
    nu = runner.invoke(
        _group(),
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "a b", "COMP_CWORD": "1"},
    )
    assert nu.output == "plain,b\tbee\n"

    cases = [
        ("bash", {"COMP_WORDS": "", "COMP_CWORD": "0"}, "plain,a\nplain,b\n"),
        ("zsh", {"COMP_WORDS": "", "COMP_CWORD": "0"}, "plain\na\n_\nplain\nb\nbee\n"),
        ("fish", {"COMP_WORDS": "", "COMP_CWORD": ""}, "plain,a\nplain,b\tbee\n"),
        (
            "powershell",
            {"COMP_WORDS": "a b", "COMP_CWORD": "1"},
            "plain\nb\nbee\n",
        ),
    ]
    for shell, env, expect in cases:
        env = {**env, "_CLI_COMPLETE": f"{shell}_complete"}
        result = runner.invoke(_group(), env=env)
        assert result.output == expect, shell


# R7


def test_full_complete_path_empty():
    """Requirements: R7. A path option yields a file item with empty value."""
    cli = Command("cli", params=[Option(["--f"], type=Path())])
    result = CliRunner().invoke(
        cli,
        env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "cli --f ", "COMP_CWORD": "2"},
    )
    assert result.exit_code == 0
    assert result.output == "file,\n"


def test_full_complete_path_partial():
    """Requirements: R7. The file item value is the incomplete text."""
    cli = Command("cli", params=[Option(["--f"], type=Path())])
    result = CliRunner().invoke(
        cli,
        env={
            "_CLI_COMPLETE": "nu_complete",
            "COMP_WORDS": "cli --f src/m",
            "COMP_CWORD": "2",
        },
    )
    assert result.output == "file,src/m\n"


def test_full_complete_dir_type():
    """Requirements: R7. A directory-only path option yields a dir item."""
    cli = Command("cli", params=[Option(["--d"], type=Path(file_okay=False))])
    result = CliRunner().invoke(
        cli,
        env={
            "_CLI_COMPLETE": "nu_complete",
            "COMP_WORDS": "cli --d src",
            "COMP_CWORD": "2",
        },
    )
    assert result.output == "dir,src\n"
