# Confirmation that requires typing an exact word

Add `click.confirm_by_typing(text, expected, abort=False, case_sensitive=True, err=False)`. It shows the prompt `{text} Type '{expected}' to confirm: ` and reads one line of input. It returns True only when the input, with surrounding whitespace stripped, equals `expected`. It returns False otherwise. With `abort=True` a mismatch raises `click.Abort` instead of returning False. It asks only once and never re-prompts.

## Motivation

Destructive commands such as `drop-database` need a stronger safeguard than `click.confirm`'s single `y`. Users often press `y` out of habit. A common pattern, used for example by GitHub when deleting a repository, makes the user type the name of the resource. Click has no helper for this today, so every author writes their own prompt loop. Those loops are inconsistent and often handle Ctrl-C/EOF badly. A small helper in termui fits next to `prompt` and `confirm` and gives deterministic behaviour under `CliRunner` input.

## Required behaviour

1. **R1.** The prompt is exactly `{text} Type '{expected}' to confirm: `. There is one space between `text` and `Type`, `expected` is inserted literally between single quotes (not repr-escaped), and the prompt ends with a colon and a single space. Example: under `CliRunner().invoke(cmd, input="mydb\n")`, a command that runs `click.echo(click.confirm_by_typing("Delete the database?", "mydb"))` produces `result.output == "Delete the database? Type 'mydb' to confirm: mydb\nTrue\n"` with exit code 0.
2. **R2.** Leading and trailing whitespace is stripped from the input before comparison, so input `"  mydb  \n"` with expected `"mydb"` returns True. Any other input returns False and prints no extra message, with exit code 0. This includes a different word, a prefix such as `"myd"`, and empty input `"\n"`. Example: input `"nope\n"` gives `result.output == "Delete the database? Type 'mydb' to confirm: nope\nFalse\n"`. The user is never re-prompted.
3. **R3.** With the default `case_sensitive=True`, input `"MYDB\n"` against expected `"mydb"` returns False. With `case_sensitive=False`, both values are compared with str.casefold(), so input `"MYDB\n"` returns True. The prompt still shows `expected` exactly as given (`Type 'mydb' to confirm: `).
4. **R4.** With `abort=True`, a mismatching input raises click.Abort instead of returning False. Example: a command calling `click.confirm_by_typing("Delete the database?", "mydb", abort=True)` and then `click.echo("dropped")`, invoked with `input="nope\n"`, gives exit code 1 and `result.output == "Delete the database? Type 'mydb' to confirm: nope\nAborted!\n"`. With `abort=True` and a matching input `"mydb\n"` the function returns True and `dropped` is printed with exit code 0.
5. **R5.** If reading input raises EOFError or KeyboardInterrupt, the function raises click.Abort whatever the value of `abort`. Example: under CliRunner with `input=""`, a command calling `click.confirm_by_typing("Delete the database?", "mydb")` exits with code 1 and `result.output == "Delete the database? Type 'mydb' to confirm: Aborted!\n"`.
6. **R6.** With `err=True`, the prompt and the echoed input go to stderr instead of stdout, the same as `click.confirm(err=True)`. Under `CliRunner()`, a command calling `click.confirm_by_typing("Delete?", "mydb", err=True)` with input `"mydb\n"` gives `result.stderr == "Delete? Type 'mydb' to confirm: mydb\n"` and `result.stdout == ""`.
7. **R7.** If `text` is the empty string, the prompt has no leading space and is exactly `Type '{expected}' to confirm: `. For example, `click.confirm_by_typing("", "mydb")` with input `"mydb\n"` writes `Type 'mydb' to confirm: mydb\n` and returns True.
8. **R8.** If `expected` is empty, or contains only whitespace, the function raises `ValueError("'expected' must not be empty.")` before any prompt is written or any input is read.

## Public API

- `def confirm_by_typing(text: str, expected: str, abort: bool = False, case_sensitive: bool = True, err: bool = False) -> bool`: Asks once for the user to type `expected`. The prompt is `{text} Type '{expected}' to confirm: `, or `Type '{expected}' to confirm: ` when `text` is empty. Returns True if the stripped input equals `expected`. The comparison uses str.casefold() on both sides when `case_sensitive=False`. Otherwise returns False, or raises click.Abort when `abort=True`. Ctrl-C/EOF always raises click.Abort. `err=True` sends the prompt to stderr, as with `click.confirm`. Also accessible as `click.termui.confirm_by_typing`. Docstring carries `.. versionadded:: 8.6`. Importable from `click`.

## Examples

Matching input returns True.

```python
import click
from click.testing import CliRunner

@click.command()
def drop():
    click.echo(click.confirm_by_typing("Delete the database?", "mydb"))

result = CliRunner().invoke(drop, input="mydb\n")
print(repr(result.output), result.exit_code)
```

Expected output:

```text
"Delete the database? Type 'mydb' to confirm: mydb\nTrue\n" 0
```

Mismatching input returns False without re-prompting.

```python
import click
from click.testing import CliRunner

@click.command()
def drop():
    click.echo(click.confirm_by_typing("Delete the database?", "mydb"))

result = CliRunner().invoke(drop, input="nope\n")
print(repr(result.output), result.exit_code)
```

Expected output:

```text
"Delete the database? Type 'mydb' to confirm: nope\nFalse\n" 0
```

abort=True turns a mismatch into click.Abort.

```python
import click
from click.testing import CliRunner

@click.command()
def drop():
    click.confirm_by_typing("Delete the database?", "mydb", abort=True)
    click.echo("dropped")

result = CliRunner().invoke(drop, input="nope\n")
print(repr(result.output), result.exit_code)
```

Expected output:

```text
"Delete the database? Type 'mydb' to confirm: nope\nAborted!\n" 1
```

Case-insensitive comparison.

```python
import click
from click.testing import CliRunner

@click.command()
def drop():
    click.echo(click.confirm_by_typing("Delete?", "mydb", case_sensitive=False))

result = CliRunner().invoke(drop, input="MYDB\n")
print(repr(result.output), result.exit_code)
```

Expected output:

```text
"Delete? Type 'mydb' to confirm: MYDB\nTrue\n" 0
```

EOF aborts even without abort=True.

```python
import click
from click.testing import CliRunner

@click.command()
def drop():
    click.echo(click.confirm_by_typing("Delete the database?", "mydb"))

result = CliRunner().invoke(drop, input="")
print(repr(result.output), result.exit_code)
```

Expected output:

```text
"Delete the database? Type 'mydb' to confirm: Aborted!\n" 1
```

## Edge cases

- Empty input line (just Enter) never matches, because `expected` cannot be empty. It returns False, or raises Abort with `abort=True`. It does not re-prompt.
- No input available (EOF) or Ctrl-C raises click.Abort even when `abort=False`. Under standalone mode this prints `Aborted!` and exits with code 1.
- Only whitespace around the input is stripped. Whitespace inside the input is kept, so `"my db"` does not match `"mydb"`.
- `expected` is used for comparison exactly as given and is not stripped. Callers should pass a value without surrounding whitespace, because stripped input could never match it. An `expected` that is empty or all whitespace raises ValueError (R8).
- If `expected` contains a single quote, it is shown literally, e.g. `Type 'it's' to confirm: `.
- Case-insensitive mode uses str.casefold(), so for example `"STRASSE"` matches `"straße"`.
- ANSI styles in `text` are stripped from the prompt when the output stream does not support color, as with `click.confirm`.
- A mismatch prints no error message of its own. The caller decides what to print when False is returned.

## Out of scope

- No changes to `click.confirm`, `click.prompt`, `confirmation_option` or any decorator. In particular there is no new option or decorator built on this helper.
- No retry or attempts parameter, no default value, no hidden-input mode, and no customizable prompt suffix or prompt template.
- No new exception class. Mismatch and interruption use the existing click.Abort.
- No change to how CliRunner echoes input or to how standalone mode handles Abort.

## Compatibility

- `click.confirm` and `click.prompt` keep their exact prompts, messages (`Error: invalid input`, etc.) and Abort behaviour.
- `Aborted!` printed to stderr with exit code 1 stays the standalone-mode handling for click.Abort.
- All existing names exported from `click` remain. The only change to the package namespace is the new `confirm_by_typing` export.
- The helper reads input through the same mechanism as `click.confirm`, so CliRunner `input=` and the existing ANSI-stripping rules apply unchanged.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
