# Refuse to silently replace an already registered subcommand

Add an opt-in `replace_existing` parameter to `Group.add_command`. With the default `replace_existing=True`, registering a command under a name that is already in `Group.commands` replaces the existing command, as it does today. With `replace_existing=False`, a name collision raises `ValueError("A command named 'sync' is already registered.")`, where the name is formatted with `repr()`. The group's `commands` mapping is then left exactly as it was.

## Motivation

Plugin-based CLIs often register commands from several packages on one group. Today `Group.add_command` overwrites any command that already uses the name, so when two plugins pick the same name, one of them disappears with no warning. That is hard to debug. An opt-in strict mode lets authors find the collision when the command is registered, and the group keeps the original command.

## Required behaviour

1. **R1.** Given `g = click.Group('cli')` with `a = click.Command('sync')` and `b = click.Command('sync')`, calling `g.add_command(a)` and then `g.add_command(b)` (default `replace_existing=True`) raises nothing, and afterwards `g.commands['sync'] is b` and `list(g.commands) == ['sync']`.
2. **R2.** Given the same `g`, `a` and `b`, calling `g.add_command(a)` and then `g.add_command(b, replace_existing=False)` raises `ValueError`, and `str(exc)` is exactly `A command named 'sync' is already registered.`.
3. **R3.** After the `ValueError` in R2, `g.commands['sync'] is a`, `len(g.commands) == 1`, and running `CliRunner().invoke(g, ['sync'])` invokes `a`'s callback, not `b`'s.
4. **R4.** When `replace_existing=False` is passed and the name is not yet registered, the command is registered normally. For example, `g.add_command(click.Command('push'), replace_existing=False)` on a group without `push` leaves `'push' in g.commands` and raises nothing. With an explicit name, `g.add_command(cmd, 'p', replace_existing=False)` registers `cmd` under `'p'` and raises nothing, even if `cmd.name` is already registered.
5. **R5.** The collision check uses the effective registration name, which is the explicit `name` argument if given and `cmd.name` otherwise. If `g` already has a command under `'s'`, `g.add_command(click.Command('other'), 's', replace_existing=False)` raises `ValueError` with message `A command named 's' is already registered.`.
6. **R6.** With `replace_existing=False`, re-registering the very same command object under its existing name also raises the `ValueError` from R2, because the check only asks whether the name is already a key in `g.commands`, not which object is registered there.
7. **R7.** A command with no name still raises `TypeError('Command has no name.')` whatever the value of `replace_existing`. If a nested group is added under an already registered name to a group with `chain=True`, the call raises the existing `RuntimeError` about chain mode when `replace_existing=True`, and raises the `ValueError` from R2 when `replace_existing=False`, because the duplicate check runs before the chain-mode check.

## Public API

- `Group.add_command(self, cmd: Command, name: str | None = None, replace_existing: bool = True) -> None`: Registers `cmd` with this group under `name`, or under `cmd.name` if `name` is not given. New parameter `replace_existing`. If it is True (the default), a command already registered under the same name is replaced, which is the current behaviour. If it is False and the name is already a key in `self.commands`, the method raises `ValueError` with the message `A command named {name!r} is already registered.` and leaves `self.commands` unchanged. Documented with `.. versionchanged:: 8.6` (Added the ``replace_existing`` parameter.). Importable from `click`.
- `replace_existing: bool = True`: Parameter of `click.Group.add_command` (also inherited by `click.CommandCollection`). It controls whether a command already registered under the same name in this group's own `commands` mapping may be replaced. Importable from `click`.

## Examples

Strict registration refuses a duplicate name and keeps the original command.

```python
import click
from click.testing import CliRunner

@click.group()
def cli():
    pass

@click.command("sync")
def sync_a():
    click.echo("plugin A sync")

@click.command("sync")
def sync_b():
    click.echo("plugin B sync")

cli.add_command(sync_a, replace_existing=False)
try:
    cli.add_command(sync_b, replace_existing=False)
except ValueError as e:
    print(e)

print(cli.commands["sync"] is sync_a)
print(CliRunner().invoke(cli, ["sync"]).output, end="")
```

Expected output:

```text
A command named 'sync' is already registered.
True
plugin A sync
```

The default behaviour is unchanged: the later command silently replaces the earlier one.

```python
import click
from click.testing import CliRunner

@click.group()
def cli():
    pass

@click.command("sync")
def sync_a():
    click.echo("plugin A sync")

@click.command("sync")
def sync_b():
    click.echo("plugin B sync")

cli.add_command(sync_a)
cli.add_command(sync_b)
print(CliRunner().invoke(cli, ["sync"]).output, end="")
```

Expected output:

```text
plugin B sync
```

The collision check uses the explicit registration name.

```python
import click

g = click.Group("cli")
g.add_command(click.Command("sync"), "s")
g.add_command(click.Command("sync"), replace_existing=False)
try:
    g.add_command(click.Command("status"), "s", replace_existing=False)
except ValueError as e:
    print(e)
print(sorted(g.commands))
```

Expected output:

```text
A command named 's' is already registered.
['s', 'sync']
```

## Edge cases

- Missing name: if `name` is None and `cmd.name` is None, `TypeError('Command has no name.')` is raised first, whatever the value of `replace_existing`.
- Empty-string `name` falls back to `cmd.name`, as it does today (`name or cmd.name`). The collision check then uses `cmd.name`.
- Conflict: the check is an exact key lookup in the group's own `commands` mapping (`name in self.commands`). Names that differ only by case or by `token_normalize_func` are not collisions.
- Conflict: commands provided through `CommandCollection` sources are not considered. Only the collection's own `commands` mapping is checked.
- Hidden or deprecated commands already registered under the name still count as collisions.
- When the `ValueError` is raised, the group is not modified in any way: the original command remains registered and nothing new is added.
- The error message formats the name with `repr()`, for example `'sync'`. It is a programmer-facing `ValueError`, not a `ClickException`, so it is not shown with an `Error: ` prefix or usage line and does not go through standalone-mode error handling.
- `replace_existing` is used only for truthiness. Callers are expected to pass a bool.

## Out of scope

- Changing the default: `add_command` without `replace_existing` must keep replacing silently.
- Adding a strictness flag to `Group.__init__`, to the `Group.command`/`Group.group` decorators, or to `click.group`/`click.command`. Those decorators keep calling `add_command` with the default behaviour.
- Detecting collisions in the `commands` argument of `Group.__init__`, which may be a sequence or a mapping.
- Warnings or logging when a command is replaced.
- Checking collisions across `CommandCollection` sources or after token normalization.
- Changing help output, shell completion, `to_info_dict`, or command dispatch.

## Compatibility

- `g.add_command(cmd)` and `g.add_command(cmd, name)` behave exactly as before: they register or replace the command and raise nothing for duplicates.
- The existing `TypeError('Command has no name.')` for unnamed commands is unchanged.
- The existing `RuntimeError` for adding a group to a chain-mode group is unchanged when `replace_existing` is True or the name is not yet registered.
- `Group.command` and `Group.group` decorators keep replacing an existing command with the same name.
- The positions of the `cmd` and `name` parameters are unchanged, and the new parameter is appended last with a default, so existing positional and keyword calls keep working. Subclasses that override `add_command(self, cmd, name=None)` keep working for callers that do not pass the new argument.
- No new names are exported from `click`, and no existing exception classes change.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
