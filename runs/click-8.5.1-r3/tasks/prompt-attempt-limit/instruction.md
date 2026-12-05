# Limit retries in prompt()

Add an opt-in `attempt_limit` keyword parameter to `click.prompt()`. When it is set to a positive integer N, the prompt gives up after N failed answers. A failed answer is a value that does not convert or a confirmation that does not match. After the last failure, prompt() echoes the usual error message and raises `click.Abort` instead of asking again. The default `None` keeps the current unlimited retry loop.

## Motivation

Right now `click.prompt()` asks again forever when an answer is invalid. In scripts, or with users who don't understand the expected format, the program can get stuck in that loop. CLI authors want to stop after a few bad answers and abort cleanly. In standalone mode an abort prints "Aborted!" and exits with code 1, as it does for Ctrl+C.

## Required behaviour

1. **R1.** In a command run with `CliRunner().invoke(cli, input="a\nb\nc\n")` where `cli` calls `click.prompt("Number", type=int, attempt_limit=3)` and then echoes the result, `result.exit_code` is 1, `isinstance(result.exception, SystemExit)` holds, and `result.output` is exactly "Number: a\nError: 'a' is not a valid integer.\nNumber: b\nError: 'b' is not a valid integer.\nNumber: c\nError: 'c' is not a valid integer.\nAborted!\n". The error for the last failed attempt is still echoed, no fourth prompt is shown, and "Aborted!" is written to stderr, so it also appears in `result.stderr`.
2. **R2.** A valid answer given within the limit is returned normally, including on the last allowed attempt. With `click.prompt("Number", type=int, attempt_limit=3)` and input "a\nb\n7\n", the command echoing `f"got {n}"` exits with code 0 and `result.output` is exactly "Number: a\nError: 'a' is not a valid integer.\nNumber: b\nError: 'b' is not a valid integer.\nNumber: 7\ngot 7\n".
3. **R3.** Confirmation mismatches count as failed attempts. With `click.prompt("Code", confirmation_prompt=True, attempt_limit=2)` and input "a\nb\nc\nd\n", the command exits with code 1 and `result.output` is exactly "Code: a\nRepeat for confirmation: b\nError: The two entered values do not match.\nCode: c\nRepeat for confirmation: d\nError: The two entered values do not match.\nAborted!\n".
4. **R4.** Conversion failures and confirmation mismatches add up to one shared count. With `click.prompt("N", type=int, confirmation_prompt=True, attempt_limit=2)` and input "x\n1\n2\n", the command exits with code 1 and `result.output` is exactly "N: x\nError: 'x' is not a valid integer.\nN: 1\nRepeat for confirmation: 2\nError: The two entered values do not match.\nAborted!\n".
5. **R5.** Outside standalone mode, the abort is the existing exception type. Calling `click.prompt("Number", type=int, attempt_limit=1)` directly, with stdin giving "z\n" (for example inside `CliRunner().isolation(input="z\n")`), writes "Error: 'z' is not a valid integer." after the prompt and raises `click.exceptions.Abort` (also available as `click.Abort`). It does not raise `BadParameter`, `UsageError` or `ValueError`.
6. **R6.** Calling `click.prompt("Number", attempt_limit=0)` or `click.prompt("Number", attempt_limit=-1)` raises `ValueError` whose `str()` is exactly "attempt_limit must be a positive integer or None, got 0." (or "..., got -1."). The value is formatted with `repr`. The error is raised before any prompt text is written or any input is read.
7. **R7.** Empty answers are not counted as attempts. With `click.prompt("Number", type=int, attempt_limit=1)` and input "\n\n5\n" (no default), the empty lines just re-show the prompt with no error message, and 5 is returned. If the prompt has a default and the answer is empty, the default is used and goes through conversion as it does today, and a default that fails conversion counts as a failed attempt.
8. **R8.** With `attempt_limit=None` (the default, or when the argument is omitted), behaviour is the same as today. For example, `click.prompt("Number", type=int)` with input "a\nb\nc\nd\n5\n" shows four error messages and returns 5 with exit code 0. When input runs out, EOF or Ctrl+C still raises `Abort` as before.

## Public API

- `prompt(text: str, default: V | str | None = None, hide_input: bool = False, confirmation_prompt: bool | str = False, type: ParamType[V, str] | type[V] | None = None, value_proc: t.Callable[[str], V] | None = None, prompt_suffix: str = ": ", show_default: bool | str = True, err: bool = False, show_choices: bool = True, attempt_limit: int | None = None) -> V`: New parameter `attempt_limit`, added after `show_choices` in the implementation signature and in both typing overloads. Docs and examples pass it by keyword. `None` (the default) means unlimited retries, which is the current behaviour. A positive int N is the maximum number of failed answers. A failed answer is one where the type conversion or `value_proc` raises `UsageError`, or where the confirmation value does not match. After the Nth failure, prompt() echoes that failure's normal error message and then raises `click.Abort`. Any int below 1 raises `ValueError` before anything is prompted. The docstring gets a `:param attempt_limit:` entry and a `.. versionadded:: 8.6` note ("Added the ``attempt_limit`` parameter."). `CHANGES.md` gets one bullet under a new `## Version 8.6.0` / `Unreleased` section. Importable from `click`.

## Examples

Three invalid answers with attempt_limit=3 abort in standalone mode.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    n = click.prompt("Number", type=int, attempt_limit=3)
    click.echo(f"got {n}")

result = CliRunner().invoke(cli, input="a\nb\nc\n")
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
1
Number: a
Error: 'a' is not a valid integer.
Number: b
Error: 'b' is not a valid integer.
Number: c
Error: 'c' is not a valid integer.
Aborted!
```

A valid answer on the last allowed attempt succeeds.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    n = click.prompt("Number", type=int, attempt_limit=3)
    click.echo(f"got {n}")

result = CliRunner().invoke(cli, input="a\nb\n7\n")
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
0
Number: a
Error: 'a' is not a valid integer.
Number: b
Error: 'b' is not a valid integer.
Number: 7
got 7
```

Confirmation mismatches count toward the limit.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    code = click.prompt("Code", confirmation_prompt=True, attempt_limit=2)
    click.echo(code)

result = CliRunner().invoke(cli, input="a\nb\nc\nd\n")
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
1
Code: a
Repeat for confirmation: b
Error: The two entered values do not match.
Code: c
Repeat for confirmation: d
Error: The two entered values do not match.
Aborted!
```

A non-positive limit is rejected before prompting.

```python
import click

try:
    click.prompt("Number", attempt_limit=0)
except ValueError as e:
    print(e)
```

Expected output:

```text
attempt_limit must be a positive integer or None, got 0.
```

## Edge cases

- attempt_limit=1: the first failed answer (bad conversion or confirmation mismatch) echoes its error and aborts right away. No second prompt is shown.
- attempt_limit=0 or any negative int: ValueError with the exact message from R6. Nothing is written to stdout or stderr and nothing is read.
- attempt_limit=None: unlimited retries, the same as before this feature.
- Empty input with no default re-shows the prompt without an error and does not count as an attempt. An empty confirmation answer re-shows the confirmation prompt (when the first value was non-empty) and does not count.
- Empty input with a default: the default is converted. If conversion fails, the usual error is echoed and the attempt counts.
- hide_input=True: the last error message is masked exactly as it is today, then Abort is raised. The raw value never appears in the output.
- err=True: prompts and error messages go to stderr as they do today. In standalone mode "Aborted!" also goes to stderr.
- When input is exhausted (EOF) before the limit is reached, Abort is raised immediately as it is today. Remaining attempts make no difference.
- value_proc raising UsageError (or a subclass such as BadParameter) counts as a failed attempt. Other exceptions from value_proc propagate unchanged and are not counted.

## Out of scope

- Adding an attempt limit to `click.Option` prompts (`prompt=True`), `click.confirm()`, or any other function. Only `click.prompt()` gets the parameter.
- Showing a remaining-attempts counter or any new message text. Only the existing error lines and the existing "Aborted!" are printed.
- Changing the wording of the existing error messages, the prompt formatting, or the "Aborted!" message.
- Validating non-int values for attempt_limit, such as floats, strings or bools. Their behaviour is unspecified and will not be tested.
- Introducing a new exception class. The existing `click.Abort` is used.

## Compatibility

- The default `attempt_limit=None` keeps today's infinite retry loop exactly, with the same output and return values.
- The existing positional order of all current `prompt()` parameters is unchanged. The new parameter is added last.
- The error texts "Error: {message}" and "Error: The two entered values do not match.", hidden-input masking of error messages, and the "Repeat for confirmation" prompt are unchanged.
- KeyboardInterrupt and EOFError during a prompt still raise Abort with the same output as today.
- Option prompts (`@click.option(..., prompt=True)`) behave exactly as before.
- The return type narrowing and overloads of `prompt()` keep working. The overloads only gain the new keyword parameter.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
