# CliRunner records the prompts shown to the user

`CliRunner.invoke()` records the text of every prompt shown through `click.prompt()` (visible or hidden, confirmation step included) and `click.confirm()`, in order. The list is available as a new `Result.prompts_shown: list[str]` attribute. Each entry is the full prompt text as the user would see it, such as `'Name [bob]: '`, with ANSI styles removed. `Result.__init__` gets a new keyword-only `prompts_shown` argument that defaults to an empty list.

## Motivation

Today a test author who wants to check which prompts a command asked has to pull them out of `result.output`. There the prompt text is mixed with the echoed answers, error messages and normal output, and a hidden prompt is followed by a newline. During isolation, CliRunner already replaces the functions that click.prompt and click.confirm call with the final prompt text. Recording that text there gives a clean, ordered list that tests can compare directly, for example `assert result.prompts_shown == ["Name [bob]: ", "Continue? [y/N]: "]`.

## Required behaviour

1. **R1.** Invoking a command whose body calls `click.prompt("Name", default="bob")` and then `click.confirm("Continue?")` with `CliRunner().invoke(cli, input="alice\ny\n")` gives `result.prompts_shown == ["Name [bob]: ", "Continue? [y/N]: "]`, `result.exit_code == 0`, and `result.output` is exactly the same as before this feature (`"Name [bob]: alice\nContinue? [y/N]: y\n"` followed by anything the command echoes).
2. **R2.** A hidden prompt with confirmation, `click.prompt("Password", hide_input=True, confirmation_prompt=True)`, invoked with `input="a\nb\nc\nc\n"` (first pair mismatched, second pair matching) gives `result.prompts_shown == ["Password: ", "Repeat for confirmation: ", "Password: ", "Repeat for confirmation: "]`: entries have no trailing newline, and each repeated prompt is recorded every time it is shown.
3. **R3.** A prompt that is shown again because input was empty without a default, or because input was invalid, is recorded again each time: `click.prompt("Age", type=int)` invoked with `input="\nx\n5\n"` gives `result.prompts_shown == ["Age: ", "Age: ", "Age: "]`, and `click.confirm("Go?")` invoked with `input="maybe\ny\n"` gives `result.prompts_shown == ["Go? [y/N]: ", "Go? [y/N]: "]`.
4. **R4.** Option prompts are recorded the same way. For `@click.option("--name", prompt=True)` followed by `@click.option("--force", is_flag=True, prompt="Force it")` invoked with no args and `input="bob\nn\n"`, `result.prompts_shown == ["Name: ", "Force it [y/N]: "]`. When the option value is given on the command line (`args=["--name", "x", "--force"]`), nothing is prompted and `result.prompts_shown == []`.
5. **R5.** Entries never contain ANSI escape sequences, whatever the `color` argument. `click.prompt(click.style("Name", fg="red"))` invoked with `color=True` and `input="x\n"` gives `result.prompts_shown == ["Name: "]`, while `result.output` still contains the ANSI codes, as it did before this feature.
6. **R6.** A prompt that is shown but gets no answer because input runs out is still recorded. `click.prompt("Name")` invoked with `input=""` gives `result.exit_code == 1` and `result.prompts_shown == ["Name: "]`. If the command raises an exception after prompting and `catch_exceptions` is true, the prompts shown before the exception are in `result.prompts_shown`.
7. **R7.** Recording is per invocation. Two consecutive `invoke()` calls on the same `CliRunner`, the first answering one prompt and the second prompting nothing, give `["Name: "]` and `[]` respectively. A `Result` built directly without `prompts_shown` (e.g. `Result(runner, b"", b"", b"", None, 0, None)`) has `prompts_shown == []`, and one built with `prompts_shown=["A: "]` has `prompts_shown == ["A: "]`.

## Public API

- `prompts_shown: list[str]`: The prompt strings shown during the invocation, in the order shown. Each entry is the exact text passed to the prompt (message, choices, default preview and suffix), with ANSI escape sequences removed and no trailing newline added. The list includes visible prompts from click.prompt, hidden prompts from click.prompt(hide_input=True), confirmation ('Repeat for confirmation') prompts, re-prompts after empty or invalid input, and click.confirm prompts. Empty list when nothing was prompted. Docstring gets `.. versionadded:: 8.6`. Importable from `click.testing`.
- `Result.__init__(self, runner: CliRunner, stdout_bytes: bytes, stderr_bytes: bytes, output_bytes: bytes, return_value: t.Any, exit_code: int, exception: BaseException | None, exc_info: ExceptionInfo | None = None, *, prompts_shown: list[str] | None = None) -> None`: New keyword-only parameter `prompts_shown`. If it is None or omitted, `result.prompts_shown` is a new empty list `[]`. Otherwise `result.prompts_shown` is a list with the same strings in the same order. All existing positional and keyword parameters keep their order, meaning and defaults. Docstring gets `.. versionchanged:: 8.6` noting the added `prompts_shown` parameter. Importable from `click.testing`.

## Examples

Visible, hidden, confirmation and confirm prompts recorded in order; output unchanged.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    name = click.prompt("Name", default="bob")
    click.prompt("Password", hide_input=True, confirmation_prompt=True)
    if click.confirm("Continue?"):
        click.echo(f"Hello {name}")

result = CliRunner().invoke(cli, input="alice\nsecret\nsecret\ny\n")
print(result.prompts_shown)
print(repr(result.output))
```

Expected output:

```text
['Name [bob]: ', 'Password: ', 'Repeat for confirmation: ', 'Continue? [y/N]: ']
'Name [bob]: alice\nPassword: \nRepeat for confirmation: \nContinue? [y/N]: y\nHello alice\n'
```

Re-prompt after invalid input is recorded each time; no prompts gives an empty list.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--age", type=int, prompt=True)
def cli(age):
    click.echo(age)

runner = CliRunner()
print(runner.invoke(cli, input="x\n5\n").prompts_shown)
print(runner.invoke(cli, ["--age", "3"]).prompts_shown)
```

Expected output:

```text
['Age: ', 'Age: ']
[]
```

ANSI styles are stripped from entries even with color=True.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    click.prompt(click.style("Name", fg="red"))

result = CliRunner().invoke(cli, input="x\n", color=True)
print(result.prompts_shown)
print("\x1b[" in result.output)
```

Expected output:

```text
['Name: ']
True
```

## Edge cases

- No prompts at all: `result.prompts_shown == []` (an empty list, never None).
- Prompts written with `err=True` are recorded exactly like stdout prompts. The entry text does not depend on which stream the prompt went to.
- A custom `prompt_suffix` is part of the entry: `click.prompt("Name", prompt_suffix="> ")` records `"Name> "`. `show_default=False` records the text without the `[default]` preview, for example `"Name: "`.
- A Choice type with `show_choices` true records the choices: `click.prompt("Group by", type=click.Choice(["day", "week"]))` records `"Group by (day, week): "`.
- A custom confirmation text is recorded as built by prompt: `confirmation_prompt="Again"` records `"Again: "`.
- `click.confirm("Sure?", default=None)` records `"Sure? [y/n]: "`, and `default=True` records `"Sure? [Y/n]: "`.
- A prompt with a default that gets an empty line (`input="\n"`) is recorded once, and the default is used.
- Input that runs out (EOF) still records the prompt that was being shown. The invocation aborts with exit code 1, the same as before this feature.
- `click.getchar()` and `click.pause()` are not prompts and add nothing to `prompts_shown`. `pause()` does nothing under CliRunner because stdin is not a TTY.
- Calls to the built-in `input()` or `getpass.getpass()` made directly by user code, not through click.prompt or click.confirm, are not recorded.
- If `catch_exceptions` is false and the command raises, the exception propagates and no Result is returned, the same as before this feature.

## Out of scope

- No change to `result.output`, `result.stdout`, `result.stderr` or their byte variants. Prompts and echoed input appear in them exactly as before.
- No change to the value yielded by `CliRunner.isolation()` (still a 3-tuple of BytesIO streams). This feature does not ask for a way to read recorded prompts when `isolation()` is used directly.
- No recording of the user's answers or input values, of getchar or pause, of editor or launch calls, or of `Result.__repr__` changes.
- No change to click.prompt, click.confirm, or how prompt text is built or styled outside CliRunner.
- No new CliRunner constructor or invoke parameters; recording is always on.

## Compatibility

- Existing positional and keyword arguments of `Result.__init__` keep their order and defaults. Code that builds a `Result` without `prompts_shown` keeps working.
- Prompt behaviour under CliRunner is unchanged: what gets written to output, input consumption, echo_stdin handling, Abort on exhausted input, and exit codes.
- termui prompt functions, getchar, should_strip_ansi and the other patched globals are still restored after each invocation, even when the command raises.
- Default `CliRunner()` and `invoke()` signatures are unchanged.
- The change is documented in CHANGES.md under an unreleased `## Version 8.6.0` section, using `{attr}`/`{class}` roles for `Result.prompts_shown`.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
