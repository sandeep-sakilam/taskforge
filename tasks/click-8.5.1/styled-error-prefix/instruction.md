# Configurable styling of the 'Error:' prefix

Adds a new `error_prefix_style` setting to `click.Context`, so it can be passed directly or through `context_settings`. The value is a mapping of `click.style()` keyword arguments, and child contexts inherit it. When it is set and non-empty, `UsageError.show` (used by every UsageError subclass) wraps only the `Error:` label of the final error line in ANSI codes, exactly as `click.style("Error:", **mapping)` would produce. The codes reach the output only when color is enabled; otherwise the usual ANSI stripping removes them, so the text is the same as today. If the setting is not used, output does not change at all.

## Motivation

Issue #944: CLI authors want usage errors to stand out in terminal output, for example with a red, bold `Error:` label. Today the only way is to subclass the exceptions or override `UsageError.show`. A declarative, inherited context setting covers this without changing default output. It also respects the existing color resolution (`Context.color`, TTY detection, `CliRunner.invoke(color=...)`).

## Required behaviour

1. **R1.** Default output does not change. Take a command declared as `@click.command()` with `@click.argument("arg")` and named `cmd`, with no `error_prefix_style` configured. `CliRunner().invoke(cmd, [], color=True).output` is exactly "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\nError: Missing argument 'ARG'.\n" and contains no escape characters.
2. **R2.** Take the same command declared with `context_settings={"error_prefix_style": {"fg": "red"}}`. `CliRunner().invoke(cmd, [], color=True).output` is exactly "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n\x1b[31mError:\x1b[0m Missing argument 'ARG'.\n". Only the `Error:` label is styled: the usage line, the help hint, the space after the label and the message are not.
3. **R3.** Styling is applied only when color resolves to enabled. With `{"fg": "red"}` configured, `CliRunner().invoke(cmd, [])` (runner default `color=False`) gives exactly "Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\nError: Missing argument 'ARG'.\n". If the context also has `color=False` (for example `context_settings={"error_prefix_style": {"fg": "red"}, "color": False}`), the output is the same plain text even with `invoke(..., color=True)`. If the context has `color=True`, the styled output from R2 is produced even with the runner's default `color=False`.
4. **R4.** The styled label always equals `click.style("Error:", **error_prefix_style)`, so the codes follow `style()`'s fixed order and not the mapping's key order. With `{"bold": True, "fg": "red"}` and `invoke(..., color=True)`, the last output line is exactly "\x1b[31m\x1b[1mError:\x1b[0m Missing argument 'ARG'.".
5. **R5.** Child contexts inherit the setting. Take a group `cli` declared with `context_settings={"error_prefix_style": {"fg": "red"}}` and a subcommand `sub` with `@click.argument("name")`. `CliRunner().invoke(cli, ["sub"], color=True).output` is exactly "Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n\x1b[31mError:\x1b[0m Missing argument 'NAME'.\n". If `sub` has its own `context_settings={"error_prefix_style": {"fg": "green"}}`, its label becomes "\x1b[32mError:\x1b[0m". If `sub` sets `{"error_prefix_style": {}}`, its error line is the plain "Error: Missing argument 'NAME'." with no escape codes.
6. **R6.** Styling applies to every exception shown through `UsageError.show`, including BadParameter, MissingParameter, NoSuchOption, NoSuchCommand, BadOptionUsage, BadArgumentUsage, and a plain `click.UsageError` raised in a callback. For example, with `{"fg": "red"}` on a command `cmd` with no parameters whose callback does `raise click.UsageError("Something went wrong.")`, `invoke(cmd, [], color=True).output` is exactly "Usage: cmd [OPTIONS]\nTry 'cmd --help' for help.\n\n\x1b[31mError:\x1b[0m Something went wrong.\n". If the callback instead raises `click.ClickException("Something went wrong.")`, the output stays exactly "Error: Something went wrong.\n".
7. **R7.** Invalid settings are rejected when the Context is constructed. These raise `TypeError`: a key that is not one of fg, bg, bold, dim, underline, overline, italic, blink, reverse, strikethrough (for example `click.Context(click.Command("cmd"), error_prefix_style={"colour": "red"})`, or the keys `text` or `reset`), and a value that is not a mapping (for example `error_prefix_style="red"`). A value that `click.style()` rejects as a color raises `ValueError` (for example `error_prefix_style={"fg": "not-a-color"}`). The exact exception messages are not specified.
8. **R8.** If a UsageError has no context (`click.UsageError("oops").show(file=f)`, where `f` is an `io.StringIO`), nothing is styled: `f.getvalue()` is exactly "Error: oops\n", the same as today.

## Public API

- `Context.__init__(self, command: Command, parent: Context | None = None, info_name: str | None = None, obj: t.Any | None = None, auto_envvar_prefix: str | None = None, default_map: cabc.MutableMapping[str, t.Any] | None = None, terminal_width: int | None = None, max_content_width: int | None = None, resilient_parsing: bool = False, allow_extra_args: bool | None = None, allow_interspersed_args: bool | None = None, ignore_unknown_options: bool | None = None, help_option_names: list[str] | None = None, token_normalize_func: t.Callable[[str], str] | None = None, color: bool | None = None, show_default: bool | None = None, error_prefix_style: cabc.Mapping[str, t.Any] | None = None) -> None`: New keyword parameter, added last and defaulting to None. It is a mapping of `click.style()` keyword arguments used to style the `Error:` label when a UsageError is shown. Allowed keys: fg, bg, bold, dim, underline, overline, italic, blink, reverse, strikethrough. If None, the value is inherited from the parent context (None if there is no parent). An explicit empty mapping means no styling and is not replaced by the parent's value. Can also be set through `Command(context_settings={"error_prefix_style": {...}})`. The docstring documents it with `.. versionchanged:: 8.6` (Added the ``error_prefix_style`` parameter). Importable from `click`.
- `Context.error_prefix_style: cabc.Mapping[str, t.Any] | None`: The resolved setting for this context: the value passed in, or the parent's value when None was passed. It compares equal to the mapping supplied. It is None when nothing was configured anywhere in the context chain. Importable from `click`.

## Examples

Red, bold `Error:` label for a missing argument when color is enabled

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"error_prefix_style": {"fg": "red", "bold": True}})
@click.argument("arg")
def cmd(arg):
    pass

result = CliRunner().invoke(cmd, [], color=True)
print(repr(result.output))
print(result.exit_code)
```

Expected output:

```text
"Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\n\x1b[31m\x1b[1mError:\x1b[0m Missing argument 'ARG'.\n"
2
```

With color disabled (the runner default), the output is plain and the same as without the setting

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"error_prefix_style": {"fg": "red"}})
@click.argument("arg")
def cmd(arg):
    pass

result = CliRunner().invoke(cmd, [])
print(repr(result.output))
```

Expected output:

```text
"Usage: cmd [OPTIONS] ARG\nTry 'cmd --help' for help.\n\nError: Missing argument 'ARG'.\n"
```

A subcommand inherits the setting from its group

```python
import click
from click.testing import CliRunner

@click.group(context_settings={"error_prefix_style": {"fg": "red"}})
def cli():
    pass

@cli.command()
@click.argument("name")
def sub(name):
    pass

result = CliRunner().invoke(cli, ["sub"], color=True)
print(repr(result.output))
```

Expected output:

```text
"Usage: cli sub [OPTIONS] NAME\nTry 'cli sub --help' for help.\n\n\x1b[31mError:\x1b[0m Missing argument 'NAME'.\n"
```

Invalid setting is rejected at Context construction

```python
import click

try:
    click.Context(click.Command("cmd"), error_prefix_style={"colour": "red"})
except TypeError:
    print("TypeError")

try:
    click.Context(click.Command("cmd"), error_prefix_style={"fg": "not-a-color"})
except ValueError:
    print("ValueError")

ctx = click.Context(click.Command("cmd"), error_prefix_style={"fg": "red"})
child = click.Context(click.Command("sub"), parent=ctx)
print(child.error_prefix_style == {"fg": "red"})
```

Expected output:

```text
TypeError
ValueError
True
```

## Edge cases

- Missing setting (`error_prefix_style` is None in the whole context chain): output is the same as at the base commit, byte for byte, whether color is enabled or disabled.
- Empty mapping `{}`: no escape codes are emitted at all, not even a reset code `\x1b[0m`. The error line is plain `Error: <message>`. An explicit `{}` on a child context overrides a styled parent.
- Color disabled (resolved `Context.color` is False, or None with a non-TTY stream / runner default color=False): the label is printed as plain `Error:`. The existing ANSI stripping removes the codes, so output is the same as without the setting.
- Conflicting settings between parent and child: the child's non-None value wins completely. Mappings are not merged, so a parent `{"fg": "red"}` with a child `{"bold": True}` gives `\x1b[1mError:\x1b[0m` for the child's errors.
- Invalid keys (`colour`, `text`, `reset`, or any other name that is not a style attribute) or a non-mapping value raise TypeError when the Context is constructed. Invalid color values raise ValueError when the Context is constructed. Nothing is deferred until an error is shown.
- `standalone_mode=False`: the UsageError propagates as before and nothing is printed. If the caller later calls `exc.show(file=...)`, the same styling rules apply, based on `exc.ctx`.
- NoArgsIsHelpError (`no_args_is_help=True`) prints the help page with no `Error:` label, and its output does not change.
- Translations: the existing translatable template `Error: {message}` is still used. With the default (untranslated) catalog the styled label is exactly `Error:`, and the following space is not styled.

## Out of scope

- Styling for `ClickException` / `FileError` output shown via `ClickException.show`. These have no context and keep printing a plain `Error: ...`.
- Styling the usage line, the `Try '... --help' for help.` hint, or the error message text.
- Changes to the default look of errors: no color is applied unless `error_prefix_style` is configured.
- New command-line flags, environment variables, or automatic color detection changes.
- Changes to `click.style`, `click.echo`, `CliRunner`, or how `Context.color` is resolved.
- Adding the setting to `Context.to_info_dict()` output.

## Compatibility

- All existing `Context.__init__` parameters keep their names, positions and defaults. The new parameter is keyword-capable and comes after `show_default`, so existing positional calls still work.
- Without `error_prefix_style`, the output of `UsageError.show` and all its subclasses is the same as before, byte for byte, including the `Usage:` line, the help hint, the blank line and `Error: <message>`.
- `ClickException.show`, `FileError`, `NoArgsIsHelpError.show`, exit codes (2 for usage errors, 1 for ClickException) and the messages of every exception stay the same.
- `Context.to_info_dict()` returns the same keys as before.
- The `Error: {message}` gettext msgid stays the same, so existing translation catalogs keep working.
- The setting is documented in the Context docstring with `.. versionchanged:: 8.6` and added as a bullet in the Unreleased section of CHANGES.md. No new top-level names are exported.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
