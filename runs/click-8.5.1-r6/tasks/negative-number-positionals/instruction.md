# Treat negative numbers as positional values

Add an opt-in context setting `allow_negative_numbers`. When it is enabled, a command-line token that looks like a negative number (`-` followed by ASCII digits, with an optional `.` and more digits) is treated as a positional value, not an option, unless one of the command's declared option names is a prefix of that token. The setting is passed through `context_settings` or `Context(...)`. When it is left as `None`, it is inherited from the parent context, and a root context defaults to `False`. Default parsing does not change.

## Motivation

A command such as `calc add -5 3`, with two `int` arguments, currently fails with `Error: No such option '-5'.`. To get past this, users have to type `calc add -- -5 3`. argparse accepts negative numbers as positionals when no option looks like a number, and CLI authors have asked for the same in Click (#2676). Making it an inherited context setting fits the existing parsing settings and does not change any current command.

## Required behaviour

1. **R1.** Take a group `calc` declared with `@click.group(context_settings={"allow_negative_numbers": True})` and a subcommand `add` with `@click.argument("a", type=int)` and `@click.argument("b", type=int)` that runs `click.echo(a + b)`. Invoking it with args `["add", "-5", "3"]` exits with code 0 and prints exactly `-2\n` to stdout. With `["add", "3", "-5"]` it also prints `-2\n`, and with `["add", "--", "-5", "3"]` it prints `-2\n` as before.
2. **R2.** If the same group is declared without the setting, or with `allow_negative_numbers=False`, behaviour is unchanged: invoking it with `["add", "-5", "3"]` exits with code 2 and writes exactly `Usage: calc add [OPTIONS] A B\nTry 'calc add --help' for help.\n\nError: No such option '-5'.\n` to stderr.
3. **R3.** With the setting enabled, a token is treated as a number only if it fully matches the pattern `-` + one or more ASCII digits + an optional (`.` + one or more ASCII digits). For example, `-0`, `-007`, `-5` and `-2.5` match. Tokens such as `-1e3`, `-.5`, `-5.`, `-inf`, `--5` and `-5=3` do not match and go through normal option parsing. For example, a command with the setting and `@click.argument("x", type=float)` exits with code 0 and prints `-2.5\n` for `["-2.5"]`, but for `["-1e3"]` it exits with code 2 and stderr ends with `Error: No such option '-1'.\n`.
4. **R4.** A matching token is still treated as an option, exactly as today, if any name of any option declared on that command is a prefix of the token. This covers primary names, aliases and secondary (off-flag) names, compared as strings, e.g. option `-1` versus tokens `-1`, `-12` and `-1.5`. Take a command with the setting, `@click.option("-1", "one", is_flag=True)` and `@click.argument("nums", nargs=-1, type=int)` that runs `click.echo(f"{one} {nums}")`. The args `["-1", "-2"]` print `True (-2,)\n`. The args `["-12"]` exit with code 2 and stderr ends with `Error: No such option '-2'.\n`.
5. **R5.** Positional negative numbers work together with options and variadic arguments, under the normal interspersed-argument rules. Take a command with the setting, `@click.option("--scale", type=float, default=1.0)` and `@click.argument("values", nargs=-1, type=float)` that runs `click.echo(sum(values) * scale)`. The args `["-1", "--scale", "2", "-2.5"]` exit with code 0 and print `-7.0\n`.
6. **R6.** The setting is inherited by child contexts when they do not set it. `click.Context(cmd).allow_negative_numbers` is `False`. `click.Context(cmd, allow_negative_numbers=True).allow_negative_numbers` is `True`. `click.Context(sub, parent=click.Context(cmd, allow_negative_numbers=True)).allow_negative_numbers` is `True`. A subcommand declared with `context_settings={"allow_negative_numbers": False}` under the R1 group takes back the default behaviour: its invocation with `-5` fails with code 2 and `Error: No such option '-5'.`.
7. **R7.** If the setting is enabled on a group, a negative-number token where a subcommand name is expected becomes the subcommand name. With the R1 group, invoking `["-5"]` exits with code 2 and writes exactly `Usage: calc [OPTIONS] COMMAND [ARGS]...\nTry 'calc --help' for help.\n\nError: No such command '-5'.\n` to stderr.

## Public API

- `Context.__init__(self, command: Command, parent: Context | None = None, info_name: str | None = None, obj: t.Any | None = None, auto_envvar_prefix: str | None = None, default_map: cabc.MutableMapping[str, t.Any] | None = None, terminal_width: int | None = None, max_content_width: int | None = None, resilient_parsing: bool = False, allow_extra_args: bool | None = None, allow_interspersed_args: bool | None = None, ignore_unknown_options: bool | None = None, help_option_names: list[str] | None = None, token_normalize_func: t.Callable[[str], str] | None = None, color: bool | None = None, show_default: bool | None = None, allow_negative_numbers: bool | None = None) -> None`: New keyword parameter `allow_negative_numbers`, added after `show_default`. If it is `None` (the default), the value comes from the parent context, or is `False` when there is no parent. It can also be set with `context_settings={"allow_negative_numbers": True}` on any command or group. Documented in the Context docstring with a `.. versionchanged:: 8.6` note naming the new parameter. Importable from `click`.
- `Context.allow_negative_numbers: bool`: The resolved setting for this context. It is always a real `bool` (never `None`). When `True`, the parser for this context treats tokens that look like negative numbers as positional values, following the rules in the requirements. Importable from `click`.

## Examples

Opt in on a group; subcommands inherit the setting and accept negative numbers as arguments.

```python
import click
from click.testing import CliRunner

@click.group(context_settings={"allow_negative_numbers": True})
def calc():
    pass

@calc.command()
@click.argument("a", type=int)
@click.argument("b", type=int)
def add(a, b):
    click.echo(a + b)

result = CliRunner().invoke(calc, ["add", "-5", "3"])
print(result.exit_code)
print(result.stdout, end="")
```

Expected output:

```text
0
-2
```

Without the setting, behaviour is unchanged.

```python
import click
from click.testing import CliRunner

@click.group()
def calc():
    pass

@calc.command()
@click.argument("a", type=int)
@click.argument("b", type=int)
def add(a, b):
    click.echo(a + b)

result = CliRunner().invoke(calc, ["add", "-5", "3"])
print(result.exit_code)
print(result.stderr, end="")
```

Expected output:

```text
2
Usage: calc add [OPTIONS] A B
Try 'calc add --help' for help.

Error: No such option '-5'.
```

Negative floats used together with options and a variadic argument.

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"allow_negative_numbers": True})
@click.option("--scale", type=float, default=1.0)
@click.argument("values", nargs=-1, type=float)
def total(scale, values):
    click.echo(sum(values) * scale)

result = CliRunner().invoke(total, ["-1", "--scale", "2", "-2.5"])
print(result.stdout, end="")
```

Expected output:

```text
-7.0
```

A declared numeric option is never hidden: `-1` stays an option, `-2` is positional, and `-12` goes through normal short-option parsing.

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"allow_negative_numbers": True})
@click.option("-1", "one", is_flag=True)
@click.argument("nums", nargs=-1, type=int)
def cli(one, nums):
    click.echo(f"{one} {nums}")

runner = CliRunner()
print(runner.invoke(cli, ["-1", "-2"]).stdout, end="")
r = runner.invoke(cli, ["-12"])
print(r.exit_code)
print(r.stderr.splitlines()[-1])
```

Expected output:

```text
True (-2,)
2
Error: No such option '-2'.
```

## Edge cases

- Setting omitted or `None` on a root context: the value is `False` and parsing is exactly as before.
- An explicit `False` on a child context overrides a `True` inherited from the parent, and the other way round.
- The bare token `-` is already positional and stays that way. `--` still ends option parsing, and everything after it is positional whatever the setting.
- A token that only partly matches the pattern (`-1e3`, `-.5`, `-5.`, `-1,000`, `-0x1F`, `-inf`, `-nan`, `-5=3`) gets no special treatment, and the existing `No such option` error (or option match) applies.
- Only ASCII digits 0-9 count as digits. Other Unicode digit characters do not make a token match.
- When an option name is a prefix of the token (e.g. a declared `-1` and the token `-1`, `-12` or `-1.5`), the token goes through normal option parsing, so a declared option is never hidden by this feature. An option such as `-1` does NOT stop `-2` or `-3` from being positional, because `-1` is not a prefix of them.
- If the command has `allow_interspersed_args=False`, a negative-number token counts as the first positional argument, the same as any other non-option token. Option parsing stops there, and later tokens such as `--verbose` are treated as positionals or extra args.
- If `ignore_unknown_options=True` and the setting is disabled, the behaviour is unchanged (unknown `-5` is already passed through as a leftover token). With the setting enabled, the token is positional.
- A negative number passed as the value of an option that requires a value (e.g. `--scale -2`) is consumed as that option's value, exactly as today.
- An option that may be given without a value (`is_flag=False` with `flag_value`) behaves as today when it is followed by a negative-number token: the token is not consumed as its value. This feature does not change option-value consumption.
- Type conversion and validation happen as normal after parsing. For example, `-5` given to an `int` argument with `IntRange(min=0)` gives the usual `Invalid value for 'A'` range error, and `-2.5` given to an `int` argument gives the usual `is not a valid integer` error.
- If there are more numbers than declared arguments, the usual `Got unexpected extra argument (-7)` error is raised, unless `allow_extra_args` is enabled, in which case they end up in `ctx.args`.

## Out of scope

- Changing default parsing behaviour: with the setting off, every existing command must parse identically.
- Recognising scientific notation, a leading `.`, a trailing `.`, thousands separators, hex, `inf`/`nan` or locale-specific number formats.
- Changing how options with optional values (`flag_value`) decide whether to consume the next token.
- Shell completion behaviour, help output, usage lines and error message wording: none of these change.
- Adding the setting to `Context.to_info_dict()` or `Command.to_info_dict()` output: the existing dictionaries stay byte-for-byte the same.
- Adding a `Command` class attribute, a new decorator parameter, or a per-argument flag for this behaviour.
- Changing the deprecated `click.parser` names or any other public parser API.

## Compatibility

- The default value of `allow_negative_numbers` is `None`, which resolves to `False` at the root, so existing CLIs see no change: `-5` still gives `Error: No such option '-5'.` with exit code 2.
- Existing positional and keyword parameters of `Context.__init__` keep their order and defaults. The new parameter is appended at the end.
- `Context.to_info_dict()` keeps returning exactly the keys `command`, `info_name`, `allow_extra_args`, `allow_interspersed_args`, `ignore_unknown_options` and `auto_envvar_prefix`.
- Options whose names start with `-` followed by a digit (e.g. `-1`) still work as before whatever the setting.
- `--` handling, `allow_interspersed_args`, `ignore_unknown_options`, `allow_extra_args`, `token_normalize_func` and `resilient_parsing` keep their current meaning.
- Negative numbers given as values of options that take a value (e.g. `--offset -5`) keep working as today.
- The change is recorded as one bullet in `CHANGES.md` under a new `## Version 8.6.0` / `Unreleased` section.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
