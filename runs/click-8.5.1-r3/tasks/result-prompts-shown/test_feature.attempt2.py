import io
import sys

import pytest

import click
from click.testing import CliRunner
from click.testing import Result


def test_prompt_and_confirm_recorded_output_unchanged():
    """Requirements: R1. Visible prompt with default and confirm are recorded in order."""

    @click.command()
    def cli():
        name = click.prompt("Name", default="bob")
        if click.confirm("Continue?"):
            click.echo(f"Hello {name}")

    result = CliRunner().invoke(cli, input="alice\ny\n")
    assert result.prompts_shown == ["Name [bob]: ", "Continue? [y/N]: "]
    assert result.exit_code == 0
    assert result.output == "Name [bob]: alice\nContinue? [y/N]: y\nHello alice\n"


def test_prompts_shown_is_list_of_str():
    """Requirements: R1. The attribute is a list of strings."""

    @click.command()
    def cli():
        click.prompt("Name", default="bob")
        click.confirm("Continue?")

    result = CliRunner().invoke(cli, input="alice\ny\n")
    assert isinstance(result.prompts_shown, list)
    assert all(isinstance(p, str) for p in result.prompts_shown)
    assert result.prompts_shown == ["Name [bob]: ", "Continue? [y/N]: "]
    assert result.output == "Name [bob]: alice\nContinue? [y/N]: y\n"


def test_full_example_visible_hidden_confirmation_confirm():
    """Requirements: R1, R2. Example from the spec with all kinds of prompts."""

    @click.command()
    def cli():
        name = click.prompt("Name", default="bob")
        click.prompt("Password", hide_input=True, confirmation_prompt=True)
        if click.confirm("Continue?"):
            click.echo(f"Hello {name}")

    result = CliRunner().invoke(cli, input="alice\nsecret\nsecret\ny\n")
    assert result.prompts_shown == [
        "Name [bob]: ",
        "Password: ",
        "Repeat for confirmation: ",
        "Continue? [y/N]: ",
    ]
    assert result.output == (
        "Name [bob]: alice\nPassword: \nRepeat for confirmation: \n"
        "Continue? [y/N]: y\nHello alice\n"
    )


def test_hidden_confirmation_mismatch_recorded_each_time():
    """Requirements: R2. Mismatched confirmation repeats both prompts, no newline."""

    @click.command()
    def cli():
        value = click.prompt("Password", hide_input=True, confirmation_prompt=True)
        click.echo(f"got {value}")

    result = CliRunner().invoke(cli, input="a\nb\nc\nc\n")
    assert result.exit_code == 0
    assert result.prompts_shown == [
        "Password: ",
        "Repeat for confirmation: ",
        "Password: ",
        "Repeat for confirmation: ",
    ]
    assert all(not p.endswith("\n") for p in result.prompts_shown)
    assert "got c" in result.output


def test_custom_confirmation_prompt_text():
    """Requirements: R2. Custom confirmation text is recorded as built by prompt."""

    @click.command()
    def cli():
        click.prompt("Pw", hide_input=True, confirmation_prompt="Again")

    result = CliRunner().invoke(cli, input="a\na\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Pw: ", "Again: "]


def test_hidden_prompt_without_confirmation():
    """Requirements: R2. A single hidden prompt is recorded without trailing newline."""

    @click.command()
    def cli():
        click.prompt("Secret", hide_input=True)

    result = CliRunner().invoke(cli, input="x\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Secret: "]
    assert result.output == "Secret: \n"


def test_reprompt_after_empty_and_invalid_input():
    """Requirements: R3. Empty input without default and invalid input re-prompt."""

    @click.command()
    def cli():
        click.echo(click.prompt("Age", type=int))

    result = CliRunner().invoke(cli, input="\nx\n5\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Age: ", "Age: ", "Age: "]
    assert result.output.endswith("5\n")


def test_confirm_reprompt_after_invalid_input():
    """Requirements: R3. Invalid confirm input re-prompts and is recorded again."""

    @click.command()
    def cli():
        click.echo(click.confirm("Go?"))

    result = CliRunner().invoke(cli, input="maybe\ny\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Go? [y/N]: ", "Go? [y/N]: "]
    assert result.output.endswith("True\n")


def test_confirm_default_none_and_true():
    """Requirements: R3. Confirm default variants; default=None re-prompts on empty."""

    @click.command()
    def cli():
        click.confirm("Sure?", default=None)
        click.confirm("Really?", default=True)

    result = CliRunner().invoke(cli, input="\ny\n\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Sure? [y/n]: ", "Sure? [y/n]: ", "Really? [Y/n]: "]


def test_default_used_on_empty_line_recorded_once():
    """Requirements: R3. A prompt with a default answered by an empty line is recorded once."""

    @click.command()
    def cli():
        click.echo(click.prompt("Name", default="bob"))

    result = CliRunner().invoke(cli, input="\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name [bob]: "]
    assert result.output == "Name [bob]: \nbob\n"


def test_option_prompts_recorded():
    """Requirements: R4. Option prompts, including a flag prompt, are recorded."""

    @click.command()
    @click.option("--name", prompt=True)
    @click.option("--force", is_flag=True, prompt="Force it")
    def cli(name, force):
        click.echo(f"{name} {force}")

    result = CliRunner().invoke(cli, input="bob\nn\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name: ", "Force it [y/N]: "]
    assert result.output == "Name: bob\nForce it [y/N]: n\nbob False\n"


def test_option_values_on_command_line_no_prompts():
    """Requirements: R4. No prompts recorded when values are given on the command line."""

    @click.command()
    @click.option("--name", prompt=True)
    @click.option("--force", is_flag=True, prompt="Force it")
    def cli(name, force):
        click.echo(f"{name} {force}")

    runner = CliRunner()
    first = runner.invoke(cli, input="bob\ny\n")
    assert first.prompts_shown == ["Name: ", "Force it [y/N]: "]
    result = runner.invoke(cli, ["--name", "x", "--force"])
    assert result.exit_code == 0
    assert result.prompts_shown == []
    assert result.output == "x True\n"


def test_option_prompt_invalid_reprompt_and_none():
    """Requirements: R4, R3. Typed option prompt re-prompts; given value prompts nothing."""

    @click.command()
    @click.option("--age", type=int, prompt=True)
    def cli(age):
        click.echo(age)

    runner = CliRunner()
    assert runner.invoke(cli, input="x\n5\n").prompts_shown == ["Age: ", "Age: "]
    assert runner.invoke(cli, ["--age", "3"]).prompts_shown == []


def test_choice_prompt_records_choices():
    """Requirements: R4. Choice type prompts record the choices."""

    @click.command()
    def cli():
        click.prompt("Group by", type=click.Choice(["day", "week"]))

    result = CliRunner().invoke(cli, input="day\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Group by (day, week): "]


def test_prompt_suffix_and_show_default_false():
    """Requirements: R1. Custom suffix and show_default=False are reflected in entries."""

    @click.command()
    def cli():
        click.prompt("Name", prompt_suffix="> ")
        click.prompt("Name", default="bob", show_default=False)

    result = CliRunner().invoke(cli, input="a\n\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name> ", "Name: "]


def test_ansi_stripped_with_color_true():
    """Requirements: R5. Entries have no ANSI codes while output keeps them."""

    @click.command()
    def cli():
        click.prompt(click.style("Name", fg="red"))

    result = CliRunner().invoke(cli, input="x\n", color=True)
    assert result.prompts_shown == ["Name: "]
    assert result.output == "\x1b[31mName\x1b[0m: x\n"
    assert "\x1b[" in result.output


def test_ansi_stripped_with_color_false():
    """Requirements: R5. Entries have no ANSI codes when color is off."""

    @click.command()
    def cli():
        click.prompt(click.style("Name", fg="red"))
        click.confirm(click.style("Ok?", bold=True))

    result = CliRunner().invoke(cli, input="x\ny\n")
    assert result.prompts_shown == ["Name: ", "Ok? [y/N]: "]
    assert "\x1b[" not in result.output


def test_ansi_stripped_confirm_and_hidden_with_color():
    """Requirements: R5. Styled confirm and hidden prompts are stripped too."""

    @click.command()
    def cli():
        click.prompt(click.style("Pw", fg="green"), hide_input=True)
        click.confirm(click.style("Ok?", bold=True))

    result = CliRunner().invoke(cli, input="x\ny\n", color=True)
    assert result.prompts_shown == ["Pw: ", "Ok? [y/N]: "]
    assert all("\x1b" not in p for p in result.prompts_shown)
    assert "\x1b[" in result.output


def test_err_prompts_recorded_like_stdout():
    """Requirements: R1, R5. Prompts sent to stderr are recorded identically."""

    @click.command()
    def cli():
        click.prompt("Name", err=True)
        click.confirm("Ok?", err=True)

    result = CliRunner().invoke(cli, input="x\ny\n")
    assert result.prompts_shown == ["Name: ", "Ok? [y/N]: "]
    assert result.stdout == ""
    assert result.stderr == "Name: x\nOk? [y/N]: y\n"


def test_eof_records_prompt_and_aborts():
    """Requirements: R6. A prompt that gets no answer is still recorded."""

    @click.command()
    def cli():
        click.prompt("Name")

    result = CliRunner().invoke(cli, input="")
    assert result.exit_code == 1
    assert result.prompts_shown == ["Name: "]


def test_eof_hidden_and_confirm_after_answers():
    """Requirements: R6. EOF mid-sequence keeps all prompts shown so far."""

    @click.command()
    def cli():
        click.prompt("Name")
        click.prompt("Pw", hide_input=True)

    result = CliRunner().invoke(cli, input="bob\n")
    assert result.exit_code == 1
    assert result.prompts_shown == ["Name: ", "Pw: "]

    @click.command()
    def cli2():
        click.confirm("Go?")

    result = CliRunner().invoke(cli2, input="")
    assert result.exit_code == 1
    assert result.prompts_shown == ["Go? [y/N]: "]


def test_exception_after_prompt_caught():
    """Requirements: R6. Prompts before an exception are kept when it is caught."""

    @click.command()
    def cli():
        click.prompt("Name")
        click.confirm("Go?")
        raise ValueError("boom")

    result = CliRunner().invoke(cli, input="a\ny\n")
    assert isinstance(result.exception, ValueError)
    assert result.exit_code == 1
    assert result.prompts_shown == ["Name: ", "Go? [y/N]: "]


def test_exception_not_caught_propagates_then_next_invoke_fresh():
    """Requirements: R6, R7. Uncaught exception propagates; next invocation starts fresh."""

    @click.command()
    def bad():
        click.prompt("Name")
        raise ValueError("boom")

    @click.command()
    def good():
        click.prompt("Other")

    runner = CliRunner()
    with pytest.raises(ValueError):
        runner.invoke(bad, input="a\n", catch_exceptions=False)
    result = runner.invoke(good, input="b\n")
    assert result.prompts_shown == ["Other: "]


def test_per_invocation_recording():
    """Requirements: R7. Two consecutive invocations have separate lists."""

    @click.command()
    @click.option("--ask", is_flag=True)
    def cli(ask):
        if ask:
            click.prompt("Name")

    runner = CliRunner()
    first = runner.invoke(cli, ["--ask"], input="x\n")
    second = runner.invoke(cli)
    assert first.prompts_shown == ["Name: "]
    assert second.prompts_shown == []
    assert first.prompts_shown == ["Name: "]


def test_no_prompts_gives_empty_list():
    """Requirements: R7. No prompts gives an empty list, never None."""

    @click.command()
    def cli():
        click.echo("hi")

    result = CliRunner().invoke(cli)
    assert result.prompts_shown == []
    assert isinstance(result.prompts_shown, list)
    assert result.output == "hi\n"


def test_result_constructed_directly():
    """Requirements: R7. Result default and explicit prompts_shown."""
    runner = CliRunner()
    r1 = Result(runner, b"", b"", b"", None, 0, None)
    assert r1.prompts_shown == []
    assert isinstance(r1.prompts_shown, list)
    r2 = Result(runner, b"", b"", b"", None, 0, None, prompts_shown=["A: "])
    assert r2.prompts_shown == ["A: "]
    r3 = Result(runner, b"", b"", b"", None, 0, None, None, prompts_shown=None)
    assert r3.prompts_shown == []
    # Existing parameters keep their meaning.
    assert r2.exit_code == 0
    assert r2.exception is None
    assert r2.exc_info is None
    assert r2.output == ""


def test_result_default_lists_not_shared():
    """Requirements: R7. Each Result without prompts_shown gets a new empty list."""
    runner = CliRunner()
    r1 = Result(runner, b"", b"", b"", None, 0, None)
    r2 = Result(runner, b"", b"", b"", None, 0, None)
    r1.prompts_shown.append("X: ")
    assert r2.prompts_shown == []
    r3 = Result(runner, b"", b"", b"", None, 0, None, prompts_shown=["A: ", "B: "])
    assert r3.prompts_shown == ["A: ", "B: "]


def test_result_prompts_shown_keyword_only():
    """Requirements: R7. prompts_shown is keyword-only; positional args keep order."""
    runner = CliRunner()
    exc = ValueError("x")
    r = Result(runner, b"o", b"e", b"oe", 42, 3, exc, None, prompts_shown=["A: "])
    assert r.prompts_shown == ["A: "]
    assert r.stdout == "o"
    assert r.stderr == "e"
    assert r.output == "oe"
    assert r.return_value == 42
    assert r.exit_code == 3
    assert r.exception is exc
    with pytest.raises(TypeError):
        Result(runner, b"", b"", b"", None, 0, None, None, ["A: "])


def test_getchar_pause_and_builtin_input_not_recorded():
    """Requirements: R7. getchar, pause and built-in input() are not prompts."""

    @click.command()
    def cli():
        raw = input("Raw: ")
        click.echo(raw)
        click.echo(click.getchar())
        click.pause()

    result = CliRunner().invoke(cli, input="a\nz")
    assert result.prompts_shown == []
    assert result.output == "Raw: a\nz\n"


def test_builtin_input_mixed_with_click_prompt():
    """Requirements: R1, R7. Only click prompts are recorded, not built-in input()."""

    @click.command()
    def cli():
        input("Raw: ")
        click.prompt("Name")

    result = CliRunner().invoke(cli, input="a\nb\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name: "]


def test_prompt_outside_invocation_not_recorded_and_restored():
    """Requirements: R7. After invoke, prompt functions are restored; nothing recorded."""

    @click.command()
    def cli():
        click.prompt("Name")
        raise RuntimeError("x")

    result = CliRunner().invoke(cli, input="a\n")
    assert result.prompts_shown == ["Name: "]

    old_in, old_out = sys.stdin, sys.stdout
    sys.stdin = io.StringIO("v\n")
    sys.stdout = io.StringIO()
    try:
        value = click.prompt("X")
    finally:
        sys.stdin, sys.stdout = old_in, old_out
    assert value == "v"
    assert result.prompts_shown == ["Name: "]


def test_echo_stdin_runner_records_prompts():
    """Requirements: R1. Recording also works with echo_stdin=True."""

    @click.command()
    def cli():
        click.prompt("Name")
        click.confirm("Ok?")

    result = CliRunner(echo_stdin=True).invoke(cli, input="a\ny\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name: ", "Ok? [y/N]: "]


def test_isolation_still_yields_three_streams():
    """Requirements: R7. isolation() still yields three streams; invoke records."""
    runner = CliRunner()
    with runner.isolation(input="x\n") as streams:
        assert len(streams) == 3
        assert all(isinstance(s, io.BytesIO) for s in streams)

    @click.command()
    def cli():
        click.prompt("Name")

    assert runner.invoke(cli, input="x\n").prompts_shown == ["Name: "]
