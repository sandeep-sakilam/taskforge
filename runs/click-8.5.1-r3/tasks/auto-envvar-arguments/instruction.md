# auto_envvar_prefix also covers arguments

Add an opt-in context setting, `auto_envvar_arguments`. When it is `True` and the context has an `auto_envvar_prefix`, positional arguments read automatic environment variables named `{PREFIX}_{NAME}` (for example `MYTOOL_SRC`), the same way options already do. Values are split for `nargs != 1` like explicit argument envvars are, and `ctx.get_parameter_source()` reports `ParameterSource.ENVIRONMENT` for them. The setting is off by default and child contexts inherit it.

## Motivation

Today `auto_envvar_prefix` applies only to `Option`. An `Argument` reads the environment only when you give it an explicit `envvar=`. This surprises users, and it means a containerised deployment can't configure a whole CLI through environment variables without annotating every argument by hand. An opt-in context setting gives arguments the same automatic naming scheme and keeps current behaviour unchanged for everyone else.

## Required behaviour

1. **R1.** With `@click.command(context_settings={"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True})` on `def copy(src)` that echoes `src` and `ctx.get_parameter_source('src').name`, decorated with `@click.argument("src")`, running `CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})` exits 0 with output exactly `a.txt ENVIRONMENT\n`.
2. **R2.** The automatic variable name is `{ctx.auto_envvar_prefix}_{param.name.upper()}`, using the argument's Python name. So `@click.argument("src-dir")` reads `MYTOOL_SRC_DIR`. For an argument of a subcommand `sync` under a group whose context has prefix `MYTOOL` and the setting enabled through `context_settings`, the subcommand inherits the setting, and invoking `["sync"]` with `env={"MYTOOL_SYNC_SRC": "x"}` gives that argument the value `x`.
3. **R3.** For arguments with `nargs != 1`, the environment value is split with the argument type's `split_envvar_value`. With `@click.argument("dst", nargs=-1)`, the setting on and prefix `MYTOOL`, `env={"MYTOOL_DST": "b c"}` gives `dst == ("b", "c")`. With `@click.argument("pair", nargs=2)` and `env={"MYTOOL_PAIR": "1 2"}`, it gives `pair == ("1", "2")`.
4. **R4.** Precedence is: command line, then the argument's explicit `envvar`, then the automatic variable, then `default_map`, then the argument's `default`. If the explicit envvar(s) are unset or empty, lookup falls back to the automatic name, just as for options. For example, invoking R1's command with `["x.txt"]` and `env={"MYTOOL_SRC": "a.txt"}` outputs `x.txt COMMANDLINE\n`. An argument declared with `envvar="SOURCE"` and invoked with `env={"SOURCE": "s", "MYTOOL_SRC": "a"}` receives `s`.
5. **R5.** When the setting is off (the default), or `auto_envvar_prefix` is None, arguments ignore automatic variables. For a command with only `auto_envvar_prefix="MYTOOL"` and `@click.argument("src")`, invoking `[]` with `env={"MYTOOL_SRC": "a.txt"}` exits 2 with output exactly `Usage: copy [OPTIONS] SRC\nTry 'copy --help' for help.\n\nError: Missing argument 'SRC'.\n`.
6. **R6.** An automatic variable that is set to an empty string counts as unset. With the setting on, a required `@click.argument("src")` invoked with `env={"MYTOOL_SRC": ""}` gives the same `Error: Missing argument 'SRC'.` output and exit code 2 as R5. An argument with `default="d"` receives `d` with source `DEFAULT`.
7. **R7.** An invalid value taken from an automatic variable is reported exactly like a command-line value. With the setting on, `@click.command(name="cmd")` and `@click.argument("count", type=click.INT)`, invoking `[]` with `env={"MYTOOL_COUNT": "abc"}` exits 2 with output exactly `Usage: cmd [OPTIONS] COUNT\nTry 'cmd --help' for help.\n\nError: Invalid value for 'COUNT': 'abc' is not a valid integer.\n`.
8. **R8.** `click.Context(cmd).auto_envvar_arguments` is `False`. `click.Context(cmd, auto_envvar_arguments=True).auto_envvar_arguments` is `True`. A child created as `click.Context(sub, parent=parent_ctx)` with `auto_envvar_arguments` omitted takes the parent's value, and passing `auto_envvar_arguments=False` explicitly on the child overrides a parent's `True`.

## Public API

- `Context(command: Command, parent: Context | None = None, ..., show_default: bool | None = None, auto_envvar_arguments: bool | None = None) -> None`: New keyword parameter, added after `show_default`. `True` enables automatic environment variables for `Argument` parameters, `False` disables them, and `None` (the default) inherits the parent context's value, or `False` if there is no parent. It has no effect unless the context's `auto_envvar_prefix` is not None. Like every other Context parameter, it can be passed through `context_settings`, `Command.make_context(**extra)`, `Command.main(**extra)` and `CliRunner.invoke(**extra)`. Documented with `.. versionadded:: 8.6`. Importable from `click`.
- `auto_envvar_arguments: bool`: The resolved setting on the context. It is always a plain bool after construction: the explicit value, else the parent's value, else False. Importable from `click`.

## Examples

Fill a single argument and a variadic argument from automatic environment variables

```python
import click
from click.testing import CliRunner

@click.command(
    context_settings={"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True}
)
@click.argument("src")
@click.argument("dst", nargs=-1)
@click.pass_context
def copy(ctx, src, dst):
    source = ctx.get_parameter_source("src").name
    click.echo(f"src={src} dst={','.join(dst)} source={source}")

result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt", "MYTOOL_DST": "b c"})
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
0
src=a.txt dst=b,c source=ENVIRONMENT
```

The command line still wins over the environment

```python
import click
from click.testing import CliRunner

@click.command(
    context_settings={"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True}
)
@click.argument("src")
@click.pass_context
def copy(ctx, src):
    click.echo(f"{src} {ctx.get_parameter_source('src').name}")

result = CliRunner().invoke(copy, ["x.txt"], env={"MYTOOL_SRC": "a.txt"})
print(result.output, end="")
```

Expected output:

```text
x.txt COMMANDLINE
```

Without the opt-in, arguments ignore automatic variables (current behaviour)

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"auto_envvar_prefix": "MYTOOL"})
@click.argument("src")
def copy(src):
    click.echo(src)

result = CliRunner().invoke(copy, [], env={"MYTOOL_SRC": "a.txt"})
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
2
Usage: copy [OPTIONS] SRC
Try 'copy --help' for help.

Error: Missing argument 'SRC'.
```

Subcommands inherit the setting and use the extended prefix

```python
import click
from click.testing import CliRunner

@click.group(
    context_settings={"auto_envvar_prefix": "MYTOOL", "auto_envvar_arguments": True}
)
def cli():
    pass

@cli.command()
@click.argument("src")
def sync(src):
    click.echo(f"sync {src}")

result = CliRunner().invoke(cli, ["sync"], env={"MYTOOL_SYNC_SRC": "x"})
print(result.output, end="")
```

Expected output:

```text
sync x
```

## Edge cases

- Setting enabled but `auto_envvar_prefix` is None: arguments only read their explicit `envvar`. No automatic name is built.
- Automatic variable missing or empty: treated as unset. Lookup continues to `default_map`, then `default`. A required argument with no value still raises `Missing argument '<METAVAR>'.` with exit code 2, and the message is unchanged.
- `nargs=-1` with an empty or missing automatic variable: the value is `()`. It is a missing-argument error only if the argument is `required=True`.
- `nargs=2` with an automatic variable that splits into the wrong number of items (e.g. `"a"`): it fails the same way an explicit envvar would, with a BadParameter whose message contains `Takes 2 values but 1 was given.`
- Argument declared with an explicit `envvar` (a string or a list): explicit variables are checked first, in order. The automatic name is used only if none of them has a non-empty value.
- Argument with `expose_value=False` and no name: no automatic variable is looked up.
- Hyphens in the argument declaration become underscores in the variable name, because the name is derived from the parameter's Python name, e.g. `src-dir` gives `MYTOOL_SRC_DIR`. Hyphens in the prefix are already turned into underscores by Context.
- The value of the `auto_envvar_arguments` setting is used as a truthy/falsy flag. Only `None` means inherit.

## Out of scope

- No change to how options resolve automatic environment variables, including `allow_from_autoenv`, flag handling and `show_envvar`.
- No new `allow_from_autoenv`-style per-argument opt-out parameter on `Argument`.
- Argument help output (`--help`) does not gain an env var annotation. Argument help rows and usage lines stay exactly as they are.
- `Context.to_info_dict()` and `Command.to_info_dict()` output is unchanged, and no new key is added.
- Shell completion behaviour is unchanged.
- No change to how `auto_envvar_prefix` is computed or inherited for subcommands.

## Compatibility

- The default is off. Without `auto_envvar_arguments=True`, arguments behave exactly as at 8.5.1 and never read `{PREFIX}_{NAME}` variables.
- Explicit `envvar=` on arguments keeps working exactly as before, including splitting for `nargs != 1` and the rule that the environment is read only when no command-line values were given.
- Options keep their existing automatic-envvar behaviour, whatever the new setting is.
- Existing Context keyword parameters keep their positions and defaults. The new parameter is keyword-usable and added after `show_default`.
- Error message texts (`Missing argument ...`, `Invalid value for ...`) and usage/help formatting are unchanged.
- `ParameterSource` gains no new members. Values filled from automatic argument variables report the existing `ENVIRONMENT` member.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
