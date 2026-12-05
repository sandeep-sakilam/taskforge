import click
from click.testing import CliRunner


def _name_confirm_cli():
    @click.command()
    def cli():
        name = click.prompt("Name", default="bob")
        if click.confirm("Continue?"):
            click.echo(f"Hello {name}")

    return cli


def test_prompt_and_confirm_recorded_in_order():
    """Requirements: R1. Visible prompt then confirm are recorded in order."""
    result = CliRunner().invoke(_name_confirm_cli(), input="alice\ny\n")
    assert result.exit_code == 0
    assert result.output == "Name [bob]: alice\nContinue? [y/N]: y\nHello alice\n"
    assert result.prompts_shown == ["Name [bob]: ", "Continue? [y/N]: "]


def test_prompts_shown_is_list_of_str():
    """Requirements: R1. The attribute is a list of plain strings."""
    result = CliRunner().invoke(_name_confirm_cli(), input="alice\nn\n")
    assert result.exit_code == 0
    assert result.output == "Name [bob]: alice\nContinue? [y/N]: n\n"
    assert isinstance(result.prompts_shown, list)
    assert all(type(p) is str for p in result.prompts_shown)
    assert result.prompts_shown == ["Name [bob]: ", "Continue? [y/N]: "]


def test_full_example_visible_hidden_confirmation_confirm():
    """Requirements: R1, R2. Spec example with all prompt kinds; output unchanged."""

    @click.command()
    def cli():
        name = click.prompt("Name", default="bob")
        click.prompt("Password", hide_input=True, confirmation_prompt=True)
        if click.confirm("Continue?"):
            click.echo(f"Hello {name}")

    result = CliRunner().invoke(cli, input="alice\nsecret\nsecret\ny\n")
    assert result.exit_code == 0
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
    """Requirements: R2. Mismatched confirmation re-shows both prompts."""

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
    assert "got c\n" in result.output


def test_custom_confirmation_prompt_text():
    """Requirements: R2. A custom confirmation text is recorded as built."""

    @click.command()
    def cli():
        click.prompt("Password", hide_input=True, confirmation_prompt="Again")

    result = CliRunner().invoke(cli, input="x\nx\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Password: ", "Again: "]


def test_visible_confirmation_prompt_recorded():
    """Requirements: R2. Confirmation step of a visible prompt is recorded."""

    @click.command()
    def cli():
        click.prompt("Code", confirmation_prompt=True)

    result = CliRunner().invoke(cli, input="1\n1\n")
    assert result.exit_code == 0
    assert result.output == "Code: 1\nRepeat for confirmation: 1\n"
    assert result.prompts_shown == ["Code: ", "Repeat for confirmation: "]


def test_reprompt_after_empty_and_invalid_input():
    """Requirements: R3. Empty and invalid input re-prompts are each recorded."""

    @click.command()
    def cli():
        age = click.prompt("Age", type=int)
        click.echo(f"age={age}")

    result = CliRunner().invoke(cli, input="\nx\n5\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Age: ", "Age: ", "Age: "]
    assert result.output.endswith("age=5\n")


def test_confirm_reprompt_after_invalid_input():
    """Requirements: R3. Invalid confirm answer re-prompts and is recorded."""

    @click.command()
    def cli():
        click.echo(click.confirm("Go?"))

    result = CliRunner().invoke(cli, input="maybe\ny\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Go? [y/N]: ", "Go? [y/N]: "]
    assert result.output.endswith("True\n")


def test_confirm_default_variants():
    """Requirements: R3. Confirm default=None re-prompts on empty input; default=True."""

    @click.command()
    def cli():
        click.confirm("Sure?", default=None)
        click.confirm("Again?", default=True)

    result = CliRunner().invoke(cli, input="\ny\n\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Sure? [y/n]: ", "Sure? [y/n]: ", "Again? [Y/n]: "]


def test_default_used_on_empty_line_recorded_once():
    """Requirements: R3. A prompt with default answered by an empty line is recorded once."""

    @click.command()
    def cli():
        click.echo(click.prompt("Name", default="bob"))

    result = CliRunner().invoke(cli, input="\n")
    assert result.exit_code == 0
    assert result.output == "Name [bob]: \nbob\n"
    assert result.prompts_shown == ["Name [bob]: "]


def _option_cli():
    @click.command()
    @click.option("--name", prompt=True)
    @click.option("--force", is_flag=True, prompt="Force it")
    def cli(name, force):
        click.echo(f"{name} {force}")

    return cli


def test_option_prompts_recorded():
    """Requirements: R4. Option prompts, including a flag confirm, are recorded."""
    result = CliRunner().invoke(_option_cli(), input="bob\nn\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name: ", "Force it [y/N]: "]
    assert result.output.endswith("bob False\n")


def test_option_values_on_command_line_no_prompts():
    """Requirements: R4. No prompts when values are given on the command line."""
    runner = CliRunner()
    first = runner.invoke(_option_cli(), input="bob\ny\n")
    assert first.prompts_shown == ["Name: ", "Force it [y/N]: "]
    result = runner.invoke(_option_cli(), args=["--name", "x", "--force"])
    assert result.exit_code == 0
    assert result.output == "x True\n"
    assert result.prompts_shown == []


def test_option_int_prompt_example():
    """Requirements: R4, R3. Spec example with typed option prompt."""

    @click.command()
    @click.option("--age", type=int, prompt=True)
    def cli(age):
        click.echo(age)

    runner = CliRunner()
    assert runner.invoke(cli, input="x\n5\n").prompts_shown == ["Age: ", "Age: "]
    result = runner.invoke(cli, ["--age", "3"])
    assert result.prompts_shown == []
    assert result.output == "3\n"


def test_partial_option_prompting():
    """Requirements: R4. Only options missing from the command line are prompted."""
    result = CliRunner().invoke(_option_cli(), args=["--name", "x"], input="y\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Force it [y/N]: "]


def test_ansi_stripped_with_color_true():
    """Requirements: R5. Entries have no ANSI codes while output keeps them."""

    @click.command()
    def cli():
        click.prompt(click.style("Name", fg="red"))

    result = CliRunner().invoke(cli, input="x\n", color=True)
    assert result.exit_code == 0
    assert "\x1b[" in result.output
    assert result.prompts_shown == ["Name: "]


def test_ansi_stripped_with_color_false():
    """Requirements: R5. Entries have no ANSI codes with color off."""

    @click.command()
    def cli():
        click.prompt(click.style("Name", fg="red"))
        click.confirm(click.style("Go?", bold=True))

    result = CliRunner().invoke(cli, input="x\ny\n")
    assert result.exit_code == 0
    assert "\x1b[" not in result.output
    assert result.prompts_shown == ["Name: ", "Go? [y/N]: "]


def test_ansi_stripped_confirm_color_true():
    """Requirements: R5. Styled confirm and hidden prompts are stripped with color."""

    @click.command()
    def cli():
        click.prompt(click.style("Secret", fg="green"), hide_input=True)
        click.confirm(click.style("Go?", fg="blue"))

    result = CliRunner().invoke(cli, input="s\ny\n", color=True)
    assert result.exit_code == 0
    assert "\x1b[" in result.output
    assert result.prompts_shown == ["Secret: ", "Go? [y/N]: "]
    assert all("\x1b" not in p for p in result.prompts_shown)


def test_eof_prompt_still_recorded():
    """Requirements: R6. A prompt that gets no answer because of EOF is recorded."""

    @click.command()
    def cli():
        click.prompt("Name")

    result = CliRunner().invoke(cli, input="")
    assert result.exit_code == 1
    assert result.prompts_shown == ["Name: "]


def test_eof_hidden_and_confirm_recorded():
    """Requirements: R6. EOF during hidden prompt / confirm still records them."""

    @click.command()
    def hidden():
        click.prompt("Pw", hide_input=True)

    @click.command()
    def conf():
        click.prompt("Name")
        click.confirm("Go?")

    runner = CliRunner()
    r1 = runner.invoke(hidden, input="")
    assert r1.exit_code == 1
    assert r1.prompts_shown == ["Pw: "]
    r2 = runner.invoke(conf, input="bob\n")
    assert r2.exit_code == 1
    assert r2.prompts_shown == ["Name: ", "Go? [y/N]: "]


def test_exception_after_prompt_caught():
    """Requirements: R6. Prompts shown before a caught exception are recorded."""

    @click.command()
    def cli():
        click.prompt("Name")
        click.confirm("Go?")
        raise ValueError("boom")

    result = CliRunner().invoke(cli, input="bob\ny\n")
    assert result.exit_code == 1
    assert isinstance(result.exception, ValueError)
    assert result.prompts_shown == ["Name: ", "Go? [y/N]: "]


def test_exception_propagates_and_globals_restored():
    """Requirements: R6, R7. Uncaught exception propagates; later invoke records fresh."""

    @click.command()
    def bad():
        click.prompt("Name")
        raise ValueError("boom")

    @click.command()
    def good():
        click.prompt("Other")

    orig_visible = click.termui.visible_prompt_func
    orig_hidden = click.termui.hidden_prompt_func
    runner = CliRunner()
    try:
        runner.invoke(bad, input="x\n", catch_exceptions=False)
    except ValueError:
        pass
    else:
        raise AssertionError("exception did not propagate")
    assert click.termui.visible_prompt_func is orig_visible
    assert click.termui.hidden_prompt_func is orig_hidden
    result = runner.invoke(good, input="y\n")
    assert result.prompts_shown == ["Other: "]


def test_abort_on_confirm_records_prompt():
    """Requirements: R6. confirm(abort=True) answered no still records the prompt."""

    @click.command()
    def cli():
        click.confirm("Delete?", abort=True)

    result = CliRunner().invoke(cli, input="n\n")
    assert result.exit_code == 1
    assert result.prompts_shown == ["Delete? [y/N]: "]


def test_recording_is_per_invocation():
    """Requirements: R7. Consecutive invocations have independent lists."""

    @click.command()
    @click.option("--ask", is_flag=True)
    def cli(ask):
        if ask:
            click.prompt("Name")

    runner = CliRunner()
    r1 = runner.invoke(cli, ["--ask"], input="bob\n")
    r2 = runner.invoke(cli, [])
    assert r1.prompts_shown == ["Name: "]
    assert r2.prompts_shown == []
    assert r1.prompts_shown == ["Name: "]


def test_result_constructed_directly_default():
    """Requirements: R7. Result without prompts_shown gets a new empty list."""
    from click.testing import Result

    runner = CliRunner()
    r1 = Result(runner, b"", b"", b"", None, 0, None)
    r2 = Result(runner, b"", b"", b"", None, 0, None, None)
    assert r1.prompts_shown == []
    assert isinstance(r1.prompts_shown, list)
    assert r2.prompts_shown == []
    assert r1.prompts_shown is not r2.prompts_shown
    r3 = Result(runner, b"", b"", b"", None, 0, None, prompts_shown=None)
    assert r3.prompts_shown == []
    assert isinstance(r3.prompts_shown, list)


def test_result_constructed_with_prompts_shown():
    """Requirements: R7. Result keeps given prompts_shown and existing params."""
    from click.testing import Result

    runner = CliRunner()
    r = Result(runner, b"out", b"err", b"outerr", 5, 2, None, prompts_shown=["A: "])
    assert r.prompts_shown == ["A: "]
    assert r.stdout == "out"
    assert r.stderr == "err"
    assert r.output == "outerr"
    assert r.return_value == 5
    assert r.exit_code == 2
    assert r.exception is None
    assert r.exc_info is None
    r2 = Result(
        runner=runner,
        stdout_bytes=b"",
        stderr_bytes=b"",
        output_bytes=b"",
        return_value=None,
        exit_code=0,
        exception=None,
        exc_info=None,
        prompts_shown=["A: ", "B [y/N]: "],
    )
    assert r2.prompts_shown == ["A: ", "B [y/N]: "]


def test_no_prompts_empty_list():
    """Requirements: R7, R1. A command that prompts nothing gives an empty list."""

    @click.command()
    def cli():
        click.echo("hi")

    result = CliRunner().invoke(cli)
    assert result.output == "hi\n"
    assert result.prompts_shown == []
    assert isinstance(result.prompts_shown, list)


def test_err_prompts_recorded_same_text():
    """Requirements: R1, R3. Prompts with err=True are recorded like stdout prompts."""

    @click.command()
    def cli():
        click.prompt("Name", err=True)
        click.prompt("Pw", hide_input=True, err=True)
        click.confirm("Go?", err=True)

    result = CliRunner().invoke(cli, input="a\nb\ny\n")
    assert result.exit_code == 0
    assert "Name: " in result.stderr
    assert result.stdout == ""
    assert result.prompts_shown == ["Name: ", "Pw: ", "Go? [y/N]: "]


def test_suffix_show_default_and_choices():
    """Requirements: R1. Entry includes suffix, choices and default preview as built."""

    @click.command()
    def cli():
        click.prompt("Name", prompt_suffix="> ")
        click.prompt("User", default="bob", show_default=False)
        click.prompt("Group by", type=click.Choice(["day", "week"]))

    result = CliRunner().invoke(cli, input="a\n\nday\n")
    assert result.exit_code == 0
    assert result.prompts_shown == ["Name> ", "User: ", "Group by (day, week): "]


def test_getchar_pause_and_builtin_input_not_recorded():
    """Requirements: R1. getchar, pause and builtin input() are not recorded."""

    @click.command()
    def cli():
        click.getchar()
        click.pause()
        raw = input("raw: ")
        name = click.prompt("Name")
        click.echo(f"{raw} {name}")

    result = CliRunner().invoke(cli, input="zfoo\nbar\n")
    assert result.exit_code == 0
    assert result.output.endswith("foo bar\n")
    assert result.prompts_shown == ["Name: "]


def test_echo_stdin_runner_records_prompts():
    """Requirements: R1. Recording works with echo_stdin=True and output is unchanged."""

    @click.command()
    def cli():
        click.prompt("Name")
        click.confirm("Go?")

    result = CliRunner(echo_stdin=True).invoke(cli, input="bob\ny\n")
    assert result.exit_code == 0
    assert result.output == "Name: bob\nGo? [y/N]: y\n"
    assert result.prompts_shown == ["Name: ", "Go? [y/N]: "]
