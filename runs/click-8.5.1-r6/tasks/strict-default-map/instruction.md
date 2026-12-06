# Reject unknown keys in default_map

Add an opt-in, inherited `strict_default_map` context setting. When enabled, after a command has processed its parameters, every key of the context's `default_map` that is neither the name of one of the command's parameters nor (for a Group) a name the group resolves to a subcommand causes a `click.UsageError` with the message `Unknown key in default map: 'prot'.` (singular) or `Unknown keys in default map: 'a', 'b'.` (plural).

## Motivation

CLI authors often load `default_map` from a config file. Today a typo such as `prot = 8080` instead of `port = 8080` is silently ignored, so the user's configuration quietly has no effect. An opt-in strict mode makes such mistakes visible as a normal usage error, without changing behaviour for anyone who does not enable it.

## Required behaviour

1. **R1.** With the setting not enabled (the default), `@click.command(context_settings={"default_map": {"prot": 8080}})` with `@click.option("--port", default=80)` and a callback that runs `click.echo(port)`, invoked by `CliRunner().invoke(cli, [])`, exits with code 0 and the output `80\n`, as it does today; `click.Context(cli).strict_default_map` is `False`.
2. **R2.** The same command with `context_settings={"default_map": {"prot": 8080}, "strict_default_map": True}`, invoked by `CliRunner().invoke(cli, [])`, does not run the callback; `result.exception` is a `SystemExit`, `result.exit_code == 2`, and `result.output` is exactly `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: Unknown key in default map: 'prot'.\n`. When run with `standalone_mode=False`, the exception raised is exactly `click.UsageError` (not a subclass), its `ctx` is the command's context, and `str(exc)` is `Unknown key in default map: 'prot'.`.
3. **R3.** When more than one key is unknown, all of them appear in a single error, in the default map's iteration order. Each key is formatted with `repr()` and the keys are joined by `, `. The text comes from `ngettext` and uses the plural form: with `strict_default_map=True`, `default_map={"a": 1, "port": 5, "b": 2}` and a single `--port` option, the output ends with `Error: Unknown keys in default map: 'a', 'b'.\n` and the exit code is 2.
4. **R4.** A key counts as known if it equals the `name` of any parameter returned by the command's `get_params(ctx)`. This includes parameters with `expose_value=False`, the help option (`help`) and a version option (`version`). For a `Group`, a key also counts as known if `group.get_command(ctx, key)` returns a command, so hidden commands, `CommandCollection` sources and lazily loaded commands all count. With `strict_default_map=True`, a group `cli` with option `--verbose/--quiet` and subcommand `serve` with option `--port` accepts `default_map={"verbose": True, "serve": {"port": 9000}}`: `CliRunner().invoke(cli, ["serve"])` exits with code 0 and `serve` sees `port == 9000`.
5. **R5.** A nested default map for a subcommand is checked in that subcommand's own context, and only when that subcommand's context is created. With `strict_default_map=True` on the group and `default_map={"serve": {"prot": 1}}`, `CliRunner().invoke(cli, ["serve"])` exits with code 2 and its output ends with `Usage: cli serve [OPTIONS]\nTry 'cli serve --help' for help.\n\nError: Unknown key in default map: 'prot'.\n`. The group's callback (which prints nothing in this example) still runs first, as it does today.
6. **R6.** When the argument is `None`, the value is inherited from the parent context; an explicit value always wins. If the group sets `strict_default_map=True` and the subcommand `serve` sets `context_settings={"strict_default_map": False}`, then `default_map={"serve": {"prot": 1}}` with args `["serve"]` exits with code 0 and no error. Conversely, a group without the setting and a subcommand with `context_settings={"strict_default_map": True}` rejects `{"serve": {"prot": 1}}` with exit code 2 and `Error: Unknown key in default map: 'prot'.`, while a typo at the group level, such as `{"verbos": True, "serve": {}}`, is ignored.
7. **R7.** The check runs only after all of the command's parameters have been processed and after the existing "Got unexpected extra argument" check, and only when `ctx.resilient_parsing` is false and `ctx.default_map` is not `None`. With `strict_default_map=True` and `default_map={"prot": 8080}`, invoking with `["--help"]` prints the normal help page and exits with code 0. A missing required option is reported as the existing `Error: Missing option '--name'.` instead of the unknown-key error. Creating the context with `resilient_parsing=True` raises no error.

## Public API

- `Context.__init__(self, command: Command, parent: Context | None = None, ..., show_default: bool | None = None, strict_default_map: bool | None = None) -> None`: New keyword parameter added as the last parameter of `Context.__init__` (after `show_default`). `None` (the default) means inherit the parent context's value, or `False` if there is no parent. `True` turns on checking for unknown `default_map` keys for this context and, by inheritance, its child contexts. Like other context parameters, it can be passed via `context_settings={"strict_default_map": True}`, `Command.main(..., strict_default_map=True)`, or `Command.make_context(..., strict_default_map=True)`. Docstring gets a `:param strict_default_map:` entry and `.. versionadded:: 8.6` / `.. versionchanged:: 8.6` note. Importable from `click`.
- `Context.strict_default_map: bool`: The resolved setting for this context. It is always a `bool`, never `None`: the explicit argument if one was given, otherwise the parent's value, otherwise `False`. Importable from `click`.

## Examples

A single unknown key on a command with strict mode enabled.

```python
import click
from click.testing import CliRunner

@click.command(
    context_settings={"default_map": {"prot": 8080}, "strict_default_map": True}
)
@click.option("--port", default=80)
def cli(port):
    click.echo(port)

result = CliRunner().invoke(cli, [])
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Unknown key in default map: 'prot'.
```

Several unknown keys are reported together, in map order, using the plural message.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--port", default=80)
def cli(port):
    click.echo(port)

result = CliRunner().invoke(
    cli,
    [],
    default_map={"a": 1, "port": 5, "b": 2},
    strict_default_map=True,
)
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Unknown keys in default map: 'a', 'b'.
```

In a group, subcommand names are known keys, and the nested map is checked in the subcommand's context.

```python
import click
from click.testing import CliRunner

@click.group(context_settings={"strict_default_map": True})
@click.option("--verbose/--quiet", default=False)
def cli(verbose):
    pass

@cli.command()
@click.option("--port", default=80)
def serve(port):
    click.echo(port)

ok = CliRunner().invoke(
    cli, ["serve"], default_map={"verbose": True, "serve": {"port": 9000}}
)
print(ok.exit_code)
print(ok.output, end="")
bad = CliRunner().invoke(cli, ["serve"], default_map={"serve": {"prot": 1}})
print(bad.exit_code)
print(bad.output, end="")
```

Expected output:

```text
0
9000
2
Usage: cli serve [OPTIONS]
Try 'cli serve --help' for help.

Error: Unknown key in default map: 'prot'.
```

Without opting in, existing behaviour is unchanged and the typo is ignored.

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"default_map": {"prot": 8080}})
@click.option("--port", default=80)
def cli(port):
    click.echo(port)

result = CliRunner().invoke(cli, [])
print(result.exit_code)
print(result.output, end="")
print(click.Context(cli).strict_default_map)
```

Expected output:

```text
0
80
False
```

## Edge cases

- `default_map` is `None` (no map, or the parent's map has no entry for this subcommand): there is no check and no error, even with `strict_default_map=True`.
- An empty `default_map` (`{}`) never raises an error.
- Keys are compared exactly against parameter `name` values. For `--port-number` the known key is `port_number`, so a key of `port-number` or `--port-number` is unknown. `token_normalize_func` is not applied to default map keys.
- Only keys are checked. The values (including callables, nested mappings and a value of `None`) are not inspected by this feature. A key whose value is `None` but whose name is unknown is still reported.
- A non-string key (for example `1`) never matches a parameter or subcommand name. It is reported using `repr()`, e.g. `Unknown key in default map: 1.`.
- A key that names a subcommand is known even if that subcommand is not invoked. The nested mapping of a subcommand that is not invoked is never checked, because no context is created for it.
- For a plain `Command` (not a `Group`), a key that happens to match a command name elsewhere is still unknown unless it is also one of this command's parameter names.
- In a chained group (`chain=True`), each invoked subcommand's nested map is checked in that subcommand's context when its context is created during the chain. Subcommand names are known keys on the chained group.
- A group invoked with no subcommand (`invoke_without_command=True` and no args) still checks its own map after parsing. `no_args_is_help` raises its existing help error before any parsing, so no check takes place.
- Errors raised while processing a parameter's value (for example `BadParameter` from an invalid default_map value of a known key) take precedence over the unknown-key error, because the check runs after parameter processing.
- Passing `strict_default_map=False` explicitly turns the check off for that context even if the parent has it enabled. Children of that context then inherit `False`.

## Out of scope

- No validation of default_map values, value types, or the shape of nested mappings beyond what Click already does.
- No "did you mean" suggestions in the unknown-key error message.
- No change to how `default_map` is looked up, inherited by subcommands, or reported through `ParameterSource.DEFAULT_MAP`.
- No new exception class; the error is a plain `click.UsageError`.
- No change to `Context.to_info_dict()` output (the new setting is not added to it).
- No loading of config files; this feature only checks the mapping it is given.
- No changes to shell completion behaviour (completion uses resilient parsing, so it is never affected).

## Compatibility

- The default is off: when `strict_default_map` is never set, unknown default_map keys are silently ignored, exactly as before.
- Existing positional and keyword parameters of `Context.__init__` keep their order and defaults. The new parameter is keyword-compatible and added last.
- `Context.lookup_default`, `ParameterSource` values and how default_map values are processed do not change.
- Existing error messages and exit codes do not change, for example `Got unexpected extra argument (...)`, `Missing option ...`, and `No such command ...`.
- `Context.to_info_dict()` returns the same keys as before.
- Help output, usage lines and eager options (`--help`, `--version`) behave exactly as before, including when strict mode is on and the map contains unknown keys.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
