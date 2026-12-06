# LazyGroup that imports subcommands on first use

Add `click.LazyGroup`, a `Group` subclass that takes a `lazy_subcommands` mapping from subcommand name to a `"module:attribute"` import string. Listing commands never imports anything. A lazy subcommand's module is imported only when that subcommand is looked up, for example when it is invoked, shown in help or completed. The resolved command is then cached. Eager commands (registered through `commands=`, `add_command` or `@group.command`) work as they do in a normal `Group`, and they take precedence over a lazy entry with the same name.

## Motivation

Large CLIs pay the import cost of every subcommand module at startup, even when the user runs only one command. Click's documentation ("Lazily Loading Subcommands" in docs/complex.md) already shows a hand-written LazyGroup recipe that each project copies and changes. Shipping a supported class gives users a single import-string syntax, sorted listing, clear errors for bad targets and "Did you mean" suggestions that include lazy names, without each project maintaining its own subclass.

## Required behaviour

1. **R1.** Given `@click.group(cls=click.LazyGroup, lazy_subcommands={"zeta": "no_such_module_xyz:cmd", "deploy": "also_missing_abc:deploy"})` named `cli` with one eager subcommand `build`, `cli.list_commands(ctx)` returns exactly `['build', 'deploy', 'zeta']` and raises nothing: no lazy target is imported, so modules that do not exist cause no error.
2. **R2.** If a module `myapp_cmds` (importable, e.g. present in `sys.modules`) defines `deploy` as a `click.Command` whose callback echoes `deploying`, and the group also has a lazy entry `"broken": "no_such_module_xyz:cmd"`, then `CliRunner().invoke(cli, ["deploy"])` has `exit_code == 0` and `output == "deploying\n"`: only the invoked entry is imported, so the broken entry is never imported.
3. **R3.** Calling `cli.get_command(ctx, "deploy")` twice returns the same object both times (`is`), and it is the object at `myapp_cmds.deploy`; once an entry has resolved, later lookups return the cached object without importing or calling getattr again. `cli.get_command(ctx, "nope")` for a name that is neither eager nor lazy returns `None`.
4. **R4.** If a lazy entry `"x": "myapp_cmds:notcmd"` resolves to an object that is not a `click.Command` (e.g. the int `42`), `cli.get_command(ctx, "x")` raises `TypeError` with exactly the message `Lazy command 'x' ('myapp_cmds:notcmd') did not resolve to a Command.`. The name and the import string are formatted with `repr()`.
5. **R5.** Constructing `click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds.deploy"})` raises `ValueError` with exactly the message `Lazy command 'x' has an invalid import path 'myapp_cmds.deploy'; expected 'module:attribute'.`, and it imports nothing. The same error, using `repr()` of the value, is raised for a value that is not a str, contains no colon or more than one colon, has an empty module part or an empty attribute part, or has a module part that starts with `.`.
6. **R6.** With eager command `build` (help `Build the app.`) and lazy `deploy` resolving to a command with help `Deploy the app.`, `CliRunner().invoke(cli, ["--help"])` exits with code 0 and its output is exactly `Usage: cli [OPTIONS] COMMAND [ARGS]...\n\nOptions:\n  --help  Show this message and exit.\n\nCommands:\n  build   Build the app.\n  deploy  Deploy the app.\n`. Lazy commands are listed under their mapping key, in sorted order together with the eager commands.
7. **R7.** For the group in R6, `CliRunner().invoke(cli, ["deplo"])` exits with code 2 and its output is exactly `Usage: cli [OPTIONS] COMMAND [ARGS]...\nTry 'cli --help' for help.\n\nError: No such command 'deplo'. Did you mean 'deploy'?\n`. The "Did you mean" suggestions are taken from both eager and lazy names, and the lookup imports nothing for the unknown name.
8. **R8.** When the same name is registered both eagerly and lazily (e.g. `commands=[build]` together with `lazy_subcommands={"build": "no_such_module_xyz:build"}`), `get_command(ctx, "build")` returns the eager command without trying the import, and `list_commands(ctx)` lists `build` only once.

## Public API

- `class LazyGroup(Group):
    def __init__(self, name: str | None = None, lazy_subcommands: cabc.Mapping[str, str] | None = None, **kwargs: t.Any) -> None`: A Group whose subcommands may be given as import strings of the form "module.path:attribute". All other keyword arguments (commands, chain, invoke_without_command, help, ...) are passed to Group unchanged. Also importable as click.core.LazyGroup. Usable with `@click.group(cls=click.LazyGroup, lazy_subcommands={...})`. Documented with `.. versionadded:: 8.6`. Importable from `click`.
- `lazy_subcommands: cabc.Mapping[str, str] | None = None`: Maps each subcommand name (the name users type and the name shown in help) to an import string "module:attribute". The module part is an absolute dotted module name. The attribute part is one attribute name, or a dotted chain of names resolved one getattr at a time (e.g. "pkg.mod:obj.cmd"). None or an empty mapping means no lazy subcommands. Every value is validated at construction time without importing anything. Importable from `click`.
- `lazy_subcommands: dict[str, str]`: A new dict copied from the mapping passed to __init__ (an empty dict if None was passed). Changing the caller's original mapping afterwards has no effect on the group. Importable from `click`.
- `def list_commands(self, ctx: Context) -> list[str]`: Returns the sorted union of the eager command names and the lazy_subcommands keys, without duplicates. Never imports anything. Importable from `click`.
- `def get_command(self, ctx: Context, cmd_name: str) -> Command | None`: Returns the eager command if one is registered under cmd_name. Otherwise, if cmd_name is a lazy key, imports and resolves the target the first time it is asked for, checks that it is a Command, caches it and returns it. Returns None for unknown names, without importing anything. Importable from `click`.

## Examples

Invoke a lazily imported subcommand, then show help that lists eager and lazy commands together.

```python
import sys
import types

import click
from click.testing import CliRunner

mod = types.ModuleType("myapp_cmds")

@click.command(help="Deploy the app.")
def deploy():
    click.echo("deploying")

mod.deploy = deploy
sys.modules["myapp_cmds"] = mod

@click.group(cls=click.LazyGroup, lazy_subcommands={"deploy": "myapp_cmds:deploy"})
def cli():
    pass

@cli.command()
def build():
    """Build the app."""

runner = CliRunner()
print(runner.invoke(cli, ["deploy"]).output, end="")
print(runner.invoke(cli, ["--help"]).output, end="")
```

Expected output:

```text
deploying
Usage: cli [OPTIONS] COMMAND [ARGS]...

Options:
  --help  Show this message and exit.

Commands:
  build   Build the app.
  deploy  Deploy the app.
```

Listing never imports; unknown names get suggestions that include lazy names.

```python
import click
from click.testing import CliRunner

cli = click.LazyGroup(
    "cli",
    lazy_subcommands={"zeta": "no_such_module_xyz:cmd", "deploy": "also_missing_abc:deploy"},
)
with click.Context(cli) as ctx:
    print(cli.list_commands(ctx))
    print(cli.get_command(ctx, "nope"))

result = CliRunner().invoke(cli, ["deplo"])
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
['deploy', 'zeta']
None
2
Usage: cli [OPTIONS] COMMAND [ARGS]...
Try 'cli --help' for help.

Error: No such command 'deplo'. Did you mean 'deploy'?
```

Invalid import strings and non-Command targets raise developer errors.

```python
import sys
import types

import click

mod = types.ModuleType("myapp_cmds")
mod.notcmd = 42
sys.modules["myapp_cmds"] = mod

try:
    click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds.deploy"})
except ValueError as e:
    print(e)

cli = click.LazyGroup("cli", lazy_subcommands={"x": "myapp_cmds:notcmd"})
with click.Context(cli) as ctx:
    try:
        cli.get_command(ctx, "x")
    except TypeError as e:
        print(e)
```

Expected output:

```text
Lazy command 'x' has an invalid import path 'myapp_cmds.deploy'; expected 'module:attribute'.
Lazy command 'x' ('myapp_cmds:notcmd') did not resolve to a Command.
```

## Edge cases

- `lazy_subcommands=None` or `{}`: the group behaves exactly like a plain `Group` with the same arguments: same listing, help, errors and invocation.
- The mapping is copied at construction. Changing the caller's dict afterwards does not change `list_commands`. Changing `group.lazy_subcommands` directly does take effect. A malformed value added that way raises the same `ValueError` as R5 when it is looked up with `get_command`.
- Import failures are not wrapped. If the module does not exist, `get_command` lets the original `ModuleNotFoundError`/`ImportError` propagate. If an attribute in the chain is missing, the original `AttributeError` propagates. Nothing is cached after a failure, so a later lookup tries again.
- A dotted attribute part such as `"myapp_cmds:ns.deploy"` is resolved as `getattr(getattr(module, 'ns'), 'deploy')`.
- If the resolved Command's own `name` differs from the mapping key, the key is still the name used in listing, help, dispatch, `ctx.invoked_subcommand` and the command path (same as `add_command(cmd, name=key)`).
- Rendering the group's `--help`, building `to_info_dict`, and shell-completing subcommand names all import every lazy target being shown. They need each command's short help and `hidden` flag, as the existing documentation describes. A lazy command that resolves to `hidden=True` is left out of help and completion after it is imported.
- `no_args_is_help`, `invoke_without_command`, `chain`, `result_callback`, `subcommand_metavar` and all `Command` keyword arguments behave exactly as on `Group`.
- In chain mode, a lazy entry that resolves to a `Group` raises `RuntimeError` on lookup. This is the same nested-chain check that `CommandCollection` uses. Only the exception type is guaranteed.
- `token_normalize_func` applies to lazy names exactly as it does to eager names. Command resolution retries `get_command` with the normalized name, and that lookup can import a lazy target.
- `@lazy_group.command()` and `@lazy_group.group()` register eager commands as usual. `group_class = type` on a LazyGroup subclass produces LazyGroup subgroups as on any Group.

## Out of scope

- Avoiding imports while rendering the parent group's `--help` or shell completion (e.g. static short-help strings for lazy entries) is not part of this task.
- No change to `Group`, `CommandCollection`, `NoSuchCommand` or any existing class's public behaviour. In particular, `Group.resolve_command` suggestions for plain groups must not change.
- No support for file paths, entry points, plugin discovery, or relative imports (module parts starting with `.`) in import strings.
- No new decorator (such as `click.lazy_group`). Use `@click.group(cls=click.LazyGroup, ...)`.
- No translation of the developer-facing `TypeError`/`ValueError` messages, which are not shown to CLI users as usage errors.

## Compatibility

- `import click` must not import any new top-level module at import time. The import machinery used for lazy loading must be loaded only when a lazy command is resolved, so the allowed-imports check in tests/test_imports.py keeps passing.
- All existing exports of `click` remain unchanged. `LazyGroup` is added to the `from .core import ...` block in alphabetical order and documented in docs/api.md.
- `Group.list_commands`, `Group.get_command`, `Group.resolve_command`, help formatting and error messages for plain `Group` and `CommandCollection` are unchanged.
- The documentation recipe in docs/complex.md may be updated to point to `click.LazyGroup`. User-defined classes named `LazyGroup` that subclass `click.Group` keep working.
- A CHANGES.md bullet under a new `## Version 8.6.0` / `Unreleased` section announces {class}`LazyGroup`.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
