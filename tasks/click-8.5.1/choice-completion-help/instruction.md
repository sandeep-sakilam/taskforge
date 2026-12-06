# Descriptions for Choice values in shell completion

Add an optional keyword parameter `choice_help` to `click.Choice`. It maps choices to short description strings. `Choice.shell_complete` puts the matching description in `CompletionItem.help`, so zsh, fish and PowerShell show it next to each completed value. Bash ignores help text, as it already does. You can key the mapping by the original choice value or by the choice's normalized string form. Choices with no description get `help=None`. `Choice.to_info_dict()` includes the mapping when one was given.

## Motivation

`CompletionItem` already has a `help` field. The zsh, fish and PowerShell completion formats already show it for commands and options. But `Choice.shell_complete` always returns items without help, so CLI authors cannot describe what each choice means while the user is completing a value. Today they have to write a custom `shell_complete` callback for every Choice parameter. A declarative mapping on `Choice` keeps this simple.

## Required behaviour

1. **R1.** `click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"}).shell_complete(ctx, param, "")` returns two `CompletionItem`s, in this order: value "fast" with help "Skip checks", and value "safe" with help `None`. Both have type "plain". With incomplete "s" it returns only value "safe", with help `None`.
2. **R2.** The help for each completed choice is found as follows. (1) If the original choice value is a key in `choice_help`, use that entry. (2) Otherwise, if the choice's normalized string (from `normalize_choice(choice, ctx)`, i.e. the completed value) is a key, use that entry. (3) Otherwise use `None`. If both keys exist, the original value wins. Two examples: `Choice(["Fast", "Safe"], case_sensitive=False, choice_help={"Fast": "Skip checks", "safe": "Run checks"})` completes "" to ("fast", help "Skip checks") and ("safe", help "Run checks"). `Choice(["Fast"], case_sensitive=False, choice_help={"Fast": "A", "fast": "B"})` completes "" to ("fast", help "A").
3. **R3.** For an enum, `Speed` with members `FAST = "f"` and `SAFE = "s"`: `Choice(Speed, choice_help={Speed.FAST: "Skip checks", "SAFE": "Run checks"})` completes "" to ("FAST", help "Skip checks") and ("SAFE", help "Run checks"). A key equal to an enum member's `.value` (e.g. "f") is not a match unless it equals the member itself or its normalized name.
4. **R4.** Take `cli = click.Command("cli", params=[click.Option(["--mode"], type=click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"}))])`. Invoking it with `CliRunner().invoke(cli, env={...})` and env `COMP_WORDS="cli --mode"`, `COMP_CWORD="2"` produces this exact output: "plain\nfast\nSkip checks\nplain\nsafe\n_\n" when `_CLI_COMPLETE="zsh_complete"`; the same output when `_CLI_COMPLETE="powershell_complete"`; and "plain,fast\nplain,safe\n" when `_CLI_COMPLETE="bash_complete"`.
5. **R5.** With the same `cli`, invoking it with env `COMP_WORDS="cli --mode"`, `COMP_CWORD=""`, `_CLI_COMPLETE="fish_complete"` produces exactly "plain,fast\tSkip checks\nplain,safe\n".
6. **R6.** An empty-string description is treated as no description: `Choice(["fast"], choice_help={"fast": ""})` completes "" to value "fast" with help `None`. `Choice(["fast", "safe"], choice_help={})` completes every value with help `None`. Keys that match no choice (e.g. `{"turbo": "x"}`) are silently ignored, with no error or warning at construction or completion time.
7. **R7.** `click.Choice(("a", "b"), choice_help={"a": "Alpha"}).to_info_dict()` returns exactly `{"param_type": "Choice", "name": "choice", "choices": ("a", "b"), "case_sensitive": True, "choice_help": {"a": "Alpha"}}`. `click.Choice(("a", "b")).to_info_dict()` still returns exactly `{"param_type": "Choice", "name": "choice", "choices": ("a", "b"), "case_sensitive": True}`, without a "choice_help" key. `Choice(("a",), choice_help={}).to_info_dict()["choice_help"]` is `{}`.

## Public API

- `Choice.__init__(self, choices: cabc.Iterable[_ValueT_co], case_sensitive: bool = True, choice_help: cabc.Mapping[t.Any, str] | None = None) -> None`: New optional parameter `choice_help`. It is the third positional parameter, but callers normally pass it by keyword. It maps choices to description strings that are used only for shell completion. A key may be an original choice value, or the string that `Choice.normalize_choice(choice, ctx)` returns for that choice. Documented with a `:param choice_help:` line and `.. versionadded:: 8.6` in the Choice docstring. Importable from `click`.
- `choice_help: dict[t.Any, str] | None`: `None` when `choice_help` was not passed or was `None`. Otherwise a new `dict` built from the passed mapping, with the same keys, values and iteration order. Changing the caller's mapping after construction does not affect it. Importable from `click`.
- `shell_complete(self, ctx: Context, param: Parameter, incomplete: str) -> list[CompletionItem]`: Changed behaviour, same signature. The values, their order and the prefix matching are unchanged. Each returned `CompletionItem` now has `help` set to the description resolved from `choice_help`, or `None`. Documented with `.. versionchanged:: 8.6`. Importable from `click`.
- `to_info_dict(self) -> ChoiceInfoDict[_ValueT_co]`: Changed behaviour, same signature. When `choice_help` is not `None`, the result also has the key "choice_help" holding the stored dict. When `choice_help` is `None`, the key is absent and the result is exactly what it is today. Importable from `click`.

## Examples

Completion items returned by Choice.shell_complete

```python
import click

mode = click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"})
cli = click.Command("cli", params=[click.Option(["--mode"], type=mode)])
ctx = click.Context(cli)
param = cli.params[0]
for item in mode.shell_complete(ctx, param, ""):
    print(item.value, item.type, item.help)
```

Expected output:

```text
fast plain Skip checks
safe plain None
```

Full zsh completion output through the completion environment variables

```python
import click
from click.testing import CliRunner

cli = click.Command(
    "cli",
    params=[
        click.Option(
            ["--mode"],
            type=click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"}),
        )
    ],
)
result = CliRunner().invoke(
    cli,
    env={"COMP_WORDS": "cli --mode", "COMP_CWORD": "2", "_CLI_COMPLETE": "zsh_complete"},
)
print(repr(result.output))
```

Expected output:

```text
'plain\nfast\nSkip checks\nplain\nsafe\n_\n'
```

Full fish completion output

```python
import click
from click.testing import CliRunner

cli = click.Command(
    "cli",
    params=[
        click.Option(
            ["--mode"],
            type=click.Choice(["fast", "safe"], choice_help={"fast": "Skip checks"}),
        )
    ],
)
result = CliRunner().invoke(
    cli,
    env={"COMP_WORDS": "cli --mode", "COMP_CWORD": "", "_CLI_COMPLETE": "fish_complete"},
)
print(repr(result.output))
```

Expected output:

```text
'plain,fast\tSkip checks\nplain,safe\n'
```

Keys may be original values or normalized strings; the original value wins on conflict

```python
import click

cli = click.Command("cli")
ctx = click.Context(cli)
param = click.Option(["--m"])
c = click.Choice(
    ["Fast", "Safe"],
    case_sensitive=False,
    choice_help={"Fast": "Skip checks", "fast": "ignored", "safe": "Run checks"},
)
print([(i.value, i.help) for i in c.shell_complete(ctx, param, "")])
```

Expected output:

```text
[('fast', 'Skip checks'), ('safe', 'Run checks')]
```

Info dict includes the mapping only when given

```python
import click

print(click.Choice(("a", "b"), choice_help={"a": "Alpha"}).to_info_dict()["choice_help"])
print("choice_help" in click.Choice(("a", "b")).to_info_dict())
```

Expected output:

```text
{'a': 'Alpha'}
False
```

## Edge cases

- `choice_help` omitted or `None`: the `choice_help` attribute is `None`, every completion item has `help=None`, and `to_info_dict()` has no "choice_help" key. Behaviour is identical to the base commit.
- Empty mapping `{}`: every completion item has `help=None`. The `choice_help` attribute is `{}` and `to_info_dict()` includes "choice_help": {}.
- Empty-string description: becomes `help=None`, so zsh and PowerShell print the `_` sentinel and fish prints no tab.
- Keys that match no choice: silently ignored, never raise.
- Both the original value and the normalized string are keys for the same choice (conflicting entries): the original value's entry wins.
- Lookup by normalized string uses the same normalized form that completion prints. That form includes the context's `token_normalize_func` and casefolding when `case_sensitive=False`. For example, with `case_sensitive=False` a key "FAST" for choice "fast" is neither the original value nor the normalized string, so it does not match.
- Non-string choices, e.g. `Choice([1, 2], choice_help={1: "one", "2": "two"})`: completing "" gives ("1", help "one") and ("2", help "two").
- Choices that are filtered out by the incomplete prefix produce no items, whether or not they have a description.
- Multi-line descriptions and colons in values are handled by the shells' existing formatting rules. For example, zsh escapes ':' in a value only when that value has help, so choice "a:b" with help "x" is printed as "a\:b".

## Out of scope

- Showing choice descriptions in `--help` output, in metavars, in the missing-value message or in the invalid-choice error message. All of these stay unchanged.
- Validating `choice_help` keys against the choices, or validating that the values are strings. Behaviour with non-string values is unspecified.
- Changes to `CompletionItem`, `ShellComplete` subclasses, `format_completion`, or the generated shell source scripts.
- Bash showing descriptions. Bash output keeps ignoring `help`.
- Changes to `Choice.convert`, `normalize_choice`, `get_metavar`, `get_missing_message`, `get_invalid_choice_message` or `__repr__`.
- Adding description support to any other ParamType.

## Compatibility

- `Choice(choices)` and `Choice(choices, case_sensitive=...)` keep working exactly as before, both positionally and by keyword.
- Without `choice_help`, `Choice.shell_complete` returns the same values in the same order with `help=None`, so bash, zsh, fish and PowerShell completion output is byte-for-byte unchanged.
- Without `choice_help`, `Choice.to_info_dict()` returns exactly the same dict as before (no new key).
- Prefix matching in completion, including case-insensitive matching when `case_sensitive=False`, is unchanged.
- Conversion, error messages (e.g. "Error: Invalid value for '--mode': 'x' is not one of 'fast', 'safe'.") and help/metavar rendering are unchanged whether or not `choice_help` is given.
- `CHANGES.md` gets a bullet under a new `## Version 8.6.0` section marked `Unreleased`, describing the new {class}`Choice` `choice_help` parameter.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
