# Choice type whose choices are computed at use time

Add `click.LazyChoice`, a subclass of `click.Choice[str]` that takes a factory callable instead of a fixed iterable. Click calls the factory with the current `Context` (or `None`) only when it needs the choices: to convert a value, to render help or error messages, to complete in the shell, or to show a prompt. It is never called when the class is constructed or when a command is decorated. All of `Choice`'s matching, normalisation, case-insensitivity, error messages, metavar and completion behaviour is reused unchanged, applied to whatever the factory returns at that moment.

## Motivation

CLI authors often need choices that depend on runtime state, such as profiles from a config file loaded into `ctx.obj`. People have asked for dynamic choices for a long time (#928). Today `Choice` turns its iterable into a tuple when it is constructed, at import/decoration time, before any context or configuration exists. Authors work around this with callbacks or copied `Choice` code, and lose consistent error messages, help metavars and shell completion. Subclassing `Choice` keeps all of that behaviour while delaying evaluation until a context exists.

## Required behaviour

1. **R1.** Constructing `click.LazyChoice(factory)`, using it in `@click.option("--profile", type=click.LazyChoice(factory))` on a `@click.command()`, and invoking that command with `[]` (option absent, no default, not required) must not call `factory` at all: the call count stays 0, and the command runs normally with `profile` set to `None`.
2. **R2.** For `def profiles(ctx): return ctx.obj["profiles"]` and `@click.option("--profile", type=click.LazyChoice(profiles))` on a command that echoes `f"profile={profile}"`, `CliRunner().invoke(cli, ["--profile", "prod"], obj={"profiles": ["dev", "prod"]})` exits 0 with output `profile=prod\n`. The factory receives that command's `click.Context` (a `Context` whose `.obj` is the passed dict). Choices are re-evaluated on every use, so invoking the same command again with `obj={"profiles": ["qa"]}` and `["--profile", "qa"]` outputs `profile=qa\n`.
3. **R3.** With the command from R2 and `obj={"profiles": ["dev", "prod"]}`, invoking with `["--profile", "qa"]` exits with code 2, stdout empty, and stderr exactly `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: Invalid value for '--profile': 'qa' is not one of 'dev', 'prod'.\n`. If the factory returns exactly one choice `["dev"]`, the last line is instead `Error: Invalid value for '--profile': 'qa' is not 'dev'.`
4. **R4.** With the command from R2 and `obj={"profiles": ["dev", "prod"]}`, invoking with `["--help"]` exits 0 and outputs exactly `Usage: cli [OPTIONS]\n\nOptions:\n  --profile [dev|prod]\n  --help                Show this message and exit.\n`. With `@click.argument("profile", type=click.LazyChoice(profiles))` instead (required argument), the usage line is `Usage: cli [OPTIONS] {dev|prod}`. A required option `@click.option("--profile", required=True, type=click.LazyChoice(profiles))` invoked with `[]` exits 2 and stderr ends with `Error: Missing option '--profile'. Choose from:\n\tdev,\n\tprod\n`.
5. **R5.** `click.LazyChoice(profiles).shell_complete(ctx, param, "d")`, where `ctx = click.Context(cli, obj={"profiles": ["dev", "prod", "demo"]})` and `param` is the command's `--profile` option, calls the factory with that `ctx` and returns `CompletionItem`s whose `.value`s are `["dev", "demo"]` in factory order. An empty `incomplete` string returns all three values.
6. **R6.** With `click.LazyChoice(profiles, case_sensitive=False)` and `obj={"profiles": ["dev", "prod"]}`, invoking the R2 command with `["--profile", "PROD"]` outputs `profile=prod\n` (the original string the factory returned). `shell_complete(ctx, param, "P")` returns values `["prod"]`. The same type with the default `case_sensitive=True` rejects `PROD` with `Error: Invalid value for '--profile': 'PROD' is not one of 'dev', 'prod'.`
7. **R7.** Calls made without a context: `click.LazyChoice(f).convert("dev", None, None)` calls `f(None)` and returns `"dev"` if `"dev"` is among the results. Otherwise it raises `click.BadParameter` with `str(exc) == "'dev' is not one of 'a', 'b'."` (for results `["a", "b"]`). Reading `.choices` outside any context calls `f(None)` and returns a tuple, e.g. `("a", "b")`. Inside an active context (e.g. `with ctx:`) it calls `f(ctx)`. `to_info_dict()` returns `{"choices": <same tuple as .choices>, "case_sensitive": <bool>, "param_type": "LazyChoice", "name": "choice"}`.
8. **R8.** `repr(click.LazyChoice(f))` returns exactly `"LazyChoice(" + repr(f) + ")"` and does not call `f`. When used with `prompt=True`, e.g. `@click.option("--profile", prompt=True, type=click.LazyChoice(profiles))` invoked with `[]`, input `"dev\n"` and `obj={"profiles": ["dev", "prod"]}`, the prompt shown is `Profile (dev, prod): ` and the command outputs `profile=dev`.

## Public API

- `class LazyChoice(Choice[str]): def __init__(self, choices_factory: t.Callable[[Context | None], cabc.Iterable[str]], case_sensitive: bool = True) -> None`: Choice type whose choices come from calling `choices_factory(ctx)` each time they are needed. Also importable from `click.types`. `isinstance(LazyChoice(f), click.Choice)` is True. `name` is "choice", the same as Choice. Documented with `.. versionadded:: 8.6`. Importable from `click`.
- `choices_factory: t.Callable[[Context | None], cabc.Iterable[str]]`: The factory passed to the constructor, stored as given (the same object). Importable from `click`.
- `case_sensitive: bool`: Same meaning as Choice.case_sensitive. Importable from `click`.
- `choices: tuple[str, ...]  (read-only property)`: Each read calls `choices_factory(click.get_current_context(silent=True))`, i.e. with the active context or None if there is none, and returns the result as a tuple. Nothing is cached. Assigning to it raises AttributeError. Importable from `click`.

## Examples

Valid conversion: choices come from ctx.obj when the command runs

```python
import click
from click.testing import CliRunner

def profiles(ctx):
    return ctx.obj["profiles"]

@click.command()
@click.option("--profile", type=click.LazyChoice(profiles))
def cli(profile):
    click.echo(f"profile={profile}")

result = CliRunner().invoke(cli, ["--profile", "prod"], obj={"profiles": ["dev", "prod"]})
print(result.output, end="")
print(result.exit_code)
```

Expected output:

```text
profile=prod
0
```

Invalid value: the standard Choice error built from the factory's current result

```python
import click
from click.testing import CliRunner

def profiles(ctx):
    return ctx.obj["profiles"]

@click.command()
@click.option("--profile", type=click.LazyChoice(profiles))
def cli(profile):
    click.echo(f"profile={profile}")

result = CliRunner().invoke(cli, ["--profile", "qa"], obj={"profiles": ["dev", "prod"]})
print(result.stderr, end="")
print(result.exit_code)
```

Expected output:

```text
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--profile': 'qa' is not one of 'dev', 'prod'.
2
```

Help output shows the choices computed when help is rendered

```python
import click
from click.testing import CliRunner

def profiles(ctx):
    return ctx.obj["profiles"]

@click.command()
@click.option("--profile", type=click.LazyChoice(profiles))
def cli(profile):
    click.echo(f"profile={profile}")

result = CliRunner().invoke(cli, ["--help"], obj={"profiles": ["dev", "prod"]})
print(result.output, end="")
```

Expected output:

```text
Usage: cli [OPTIONS]

Options:
  --profile [dev|prod]
  --help                Show this message and exit.
```

The factory is not called at construction or decoration time, or when the option is absent

```python
import click
from click.testing import CliRunner

calls = []

def factory(ctx):
    calls.append(ctx)
    return ["a", "b"]

@click.command()
@click.option("--x", type=click.LazyChoice(factory))
def cli(x):
    click.echo(f"x={x}")

print(len(calls))
result = CliRunner().invoke(cli, [])
print(result.output, end="")
print(len(calls))
print(click.LazyChoice(factory).convert("b", None, None))
print(calls[-1])
```

Expected output:

```text
0
x=None
0
b
None
```

Shell completion with a context; case-insensitive matching returns the original string

```python
import click

def profiles(ctx):
    return ctx.obj["profiles"]

@click.command()
@click.option("--profile", type=click.LazyChoice(profiles, case_sensitive=False))
def cli(profile):
    pass

ctx = click.Context(cli, obj={"profiles": ["dev", "prod", "demo"]})
param = cli.params[0]
print([c.value for c in param.type.shell_complete(ctx, param, "D")])
print(param.type.convert("PROD", param, ctx))
```

Expected output:

```text
['dev', 'demo']
prod
```

## Edge cases

- Empty factory result (e.g. `[]` or an empty generator): every value is rejected, using the same text Choice gives for an empty tuple. Invoking with `["--profile", "x"]` gives stderr ending `Error: Invalid value for '--profile': 'x' is not one of .\n` with exit code 2. The help metavar is `[]`.
- The factory may return any iterable of str, including a one-shot generator. It is turned into a tuple every time choices are needed, so a generator factory works correctly on repeated use.
- Click calls the factory again every time choices are needed, with no caching, so one conversion may call it more than once. The guarantees are: zero calls at construction/decoration time, zero calls when the parameter's value is missing and no message or help needs the choices, and at least one call whenever conversion, help, an error message, completion, a prompt, `.choices` or `to_info_dict()` needs them.
- Methods that take a `ctx` argument (convert, get_metavar, get_missing_message, get_invalid_choice_message, shell_complete) pass that exact argument to the factory, even when it is None. Only `.choices`, `to_info_dict()` and code that reads `.choices` directly (such as the prompt) use `click.get_current_context(silent=True)`.
- Exceptions raised by the factory (e.g. KeyError when `ctx.obj` lacks a key) propagate unchanged. They are not turned into BadParameter or UsageError.
- A default value (e.g. `default="dev"`) is converted like any other value when the command runs, so the factory is called then. If the default is not among the current choices, the usual 'is not one of' error is raised. A default is never validated at decoration time.
- Duplicate strings returned by the factory behave as they do in Choice (the first matching original is returned).
- `ctx.token_normalize_func` is applied exactly as in Choice.

## Out of scope

- No change to the behaviour, signature or messages of `click.Choice` or any other existing type.
- No caching or memoisation option for factory results, and no async factories.
- No support for non-str (e.g. enum) choices from the factory. The type is `Choice[str]` only.
- No checking of the factory's return type, and no wrapping of factory exceptions.
- No new parameters on `click.option`, `click.argument` or `click.prompt`.
- No changes to shell completion scripts or the completion protocol.

## Compatibility

- `click.Choice(...)` keeps eagerly building its tuple at construction, and keeps its existing error text (`'x' is not one of 'a', 'b'.`), missing message (`Choose from:\n\t...`), metavar and completion behaviour.
- All existing exports from `click` and `click.types` remain. `LazyChoice` is a purely additive export, placed alphabetically among the `.types` imports in `click/__init__.py`.
- `isinstance(x, click.Choice)` checks elsewhere (e.g. prompt choice display) keep working and now also match `LazyChoice` instances.
- Commands that don't use `LazyChoice` produce byte-identical help, error and completion output.
- Document the class in `docs/api.md` next to `Choice`, and add a bullet under the unreleased 8.6 section in `CHANGES.md` mentioning {class}`LazyChoice`.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
