# Rebuild a normalized command line from a context's parameters

Add `Context.reconstruct_args(include_defaults=False)`. It returns a new `list[str]`: a normalized command line built from the context's parsed values (`ctx.params`) and their parameter sources (`ctx.get_parameter_source`). Parsing that list again with the same command gives the same parameter values. Options come first, in declaration order, each spelled with its longest option name. Flags use their on or off spelling, `multiple` options are repeated once per value, and `count` options are repeated N times. Arguments follow the options. Values whose source is `DEFAULT` or `DEFAULT_MAP` are left out unless `include_defaults=True`.

## Motivation

Issue #1279: CLI authors who re-run a command (in a subprocess, a remote worker, a retry loop) or who log the effective invocation have no supported way to turn a parsed context back into argv. `sys.argv` is unnormalized: short options are bundled, `--opt=value` and `--opt value` are mixed, and values from env vars or prompts are missing. Click already records each parameter's value and where it came from, so the context can produce a canonical argument list itself.

## Required behaviour

1. **R1.** Inside the callback of the command `cli` declared top to bottom as `@click.option("-n", "--name", default="World")`, `@click.option("-c", "--count", type=int, default=1)`, `@click.option("--shout/--no-shout", default=False)`, `@click.option("-t", "--tag", multiple=True)`, `@click.option("-v", "--verbose", count=True)`, `@click.argument("src")`, `@click.argument("rest", nargs=-1)`, invoked with `["a.txt", "-t", "x", "-vv", "--tag=y", "-n", "Bob", "b", "-c", "3"]`, `ctx.reconstruct_args()` returns `['--name', 'Bob', '--count', '3', '--tag', 'x', '--tag', 'y', '--verbose', '--verbose', 'a.txt', 'b']`. The rules: options come first in declaration order (the order of `ctx.command.params`) and arguments follow in declaration order, whatever the order on the original command line; each option is spelled with its longest name in `opts` (on a tie, the first one declared); the value is a separate token after the name; a `multiple` option repeats name and value once per value, in order; a `count` option with value N repeats its name N times; the default-valued `--shout/--no-shout` is left out.
2. **R2.** With the same command, `ctx.reconstruct_args(include_defaults=True)` returns `['--name', 'Bob', '--count', '3', '--no-shout', '--tag', 'x', '--tag', 'y', '--verbose', '--verbose', 'a.txt', 'b']` for the R1 invocation. For the invocation `["a.txt"]` it returns `['--name', 'World', '--count', '1', '--no-shout', 'a.txt']`, while `ctx.reconstruct_args()` returns `['a.txt']`. A count of 0, an empty `multiple` tuple and an empty `nargs=-1` tuple produce no tokens even when defaults are included.
3. **R3.** Flag options: if the value in `ctx.params` equals the option's `flag_activation_value`, emit the longest primary name (`--shout` for True on `--shout/--no-shout`). Otherwise, if it is a boolean flag with secondary names, emit the longest secondary name (`--no-shout` for False). Otherwise emit nothing. So `@click.option("--verbose", is_flag=True, envvar="VERBOSE")` with env `VERBOSE=0` contributes nothing. For the feature-switch pair `@click.option("--upper", "transform", flag_value="upper")` and `@click.option("--lower", "transform", flag_value="lower")` invoked with `["--upper"]`, the result is exactly `['--upper']`, and the value is emitted only once even though both options share the name `transform`.
4. **R4.** Sources: values from `ParameterSource.COMMANDLINE`, `ParameterSource.ENVIRONMENT` and `ParameterSource.PROMPT` are always included, and values from `ParameterSource.DEFAULT_MAP` are treated like defaults. So for `@click.option("--port", type=int, envvar="PORT")` invoked with `[]` and env `{"PORT": "8080"}`, `ctx.reconstruct_args()` returns `['--port', '8080']`. When the value comes from `default_map={"port": 9000}` instead, `ctx.reconstruct_args()` returns `[]` and `ctx.reconstruct_args(include_defaults=True)` returns `['--port', '9000']`.
5. **R5.** Value rendering: a `bool` value of a non-flag parameter becomes `'true'` or `'false'`, and every other value becomes `str(value)`. Each element of an `nargs>1` tuple becomes its own token right after the option name, and a `multiple` option with `nargs>1` repeats the name before each tuple. For example, `@click.option("--enable", type=bool)`, `@click.option("--point", nargs=2, type=float, multiple=True)` invoked with `["--enable", "yes", "--point", "1", "2.5", "--point", "3", "4"]` gives `['--enable', 'true', '--point', '1.0', '2.5', '--point', '3.0', '4.0']`. A parameter whose value is `None`, or which has no entry in `ctx.params` (including all `expose_value=False` parameters such as the help and version options), contributes nothing.
6. **R6.** If any argument token starts with `-` and is longer than one character, a single `'--'` token is inserted right before the first argument token. For example, `@click.option("--name")`, `@click.argument("src")` invoked with `["--name", "x", "--", "-weird"]` gives `['--name', 'x', '--', '-weird']`. An argument value of exactly `-` (as in `["-"]`) gives `['-']` with no separator. Option values are never preceded by `'--'` (for example `["--name", "-x"]` gives `['--name', '-x']`).
7. **R7.** For arguments, a value whose source is `DEFAULT`/`DEFAULT_MAP` (or which has no source) is left out only when every later argument is also left out. Otherwise it is emitted so positions stay aligned. For example, `@click.argument("a", default="x", required=False)`, `@click.argument("b", envvar="B", required=False)` invoked with `[]` and env `{"B": "y"}` gives `ctx.reconstruct_args() == ['x', 'y']`, while with no `B` set it gives `[]`.
8. **R8.** Round trip: for parameters of type STRING, INT, FLOAT, BOOL, UUID, `click.Path`, `click.Choice` with string choices, `click.Tuple` of those types, flags, counts and `multiple` options, calling `cli.make_context("cli", ctx.reconstruct_args(include_defaults=True))` gives a context whose `params` equals the original `ctx.params`. For the R1 invocation the new context's `params` is `{'name': 'Bob', 'count': 3, 'shout': False, 'tag': ('x', 'y'), 'verbose': 2, 'src': 'a.txt', 'rest': ('b',)}`.

## Public API

- `def reconstruct_args(self, include_defaults: bool = False) -> list[str]`: Method on `click.Context` (also `click.core.Context`). Returns a newly created list of strings: a normalized command line for this context's own parameters, built from `self.params` and `self.get_parameter_source()`. With `include_defaults=False`, parameters whose source is `ParameterSource.DEFAULT` or `ParameterSource.DEFAULT_MAP`, or which have no recorded source, are left out. With `include_defaults=True` they are included. It does not change the context. The docstring carries `.. versionadded:: 8.6`. The method is documented through the existing `Context` autoclass in docs/api.md and gets a bullet in the Unreleased 8.6.0 section of CHANGES.md. Importable from `click`.

## Examples

Normalizing a messy invocation, with and without defaults.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-n", "--name", default="World")
@click.option("-c", "--count", type=int, default=1)
@click.option("--shout/--no-shout", default=False)
@click.option("-t", "--tag", multiple=True)
@click.option("-v", "--verbose", count=True)
@click.argument("src")
@click.argument("rest", nargs=-1)
@click.pass_context
def cli(ctx, **kwargs):
    click.echo(repr(ctx.reconstruct_args()))
    click.echo(repr(ctx.reconstruct_args(include_defaults=True)))

runner = CliRunner()
result = runner.invoke(
    cli, ["a.txt", "-t", "x", "-vv", "--tag=y", "-n", "Bob", "b", "-c", "3"]
)
print(result.output, end="")
result = runner.invoke(cli, ["a.txt"])
print(result.output, end="")
```

Expected output:

```text
['--name', 'Bob', '--count', '3', '--tag', 'x', '--tag', 'y', '--verbose', '--verbose', 'a.txt', 'b']
['--name', 'Bob', '--count', '3', '--no-shout', '--tag', 'x', '--tag', 'y', '--verbose', '--verbose', 'a.txt', 'b']
['a.txt']
['--name', 'World', '--count', '1', '--no-shout', 'a.txt']
```

Environment values are included, default_map values only with include_defaults; feature switches emit only the active spelling.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--port", type=int, envvar="PORT")
@click.option("--upper", "transform", flag_value="upper")
@click.option("--lower", "transform", flag_value="lower")
@click.pass_context
def cli(ctx, **kwargs):
    click.echo(repr(ctx.reconstruct_args()))
    click.echo(repr(ctx.reconstruct_args(include_defaults=True)))

runner = CliRunner()
print(runner.invoke(cli, ["--upper"], env={"PORT": "8080"}).output, end="")
print(runner.invoke(cli, [], default_map={"port": 9000}).output, end="")
```

Expected output:

```text
['--port', '8080', '--upper']
['--port', '8080', '--upper']
[]
['--port', '9000']
```

Argument values that look like options are protected by a '--' separator.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--name")
@click.argument("src")
@click.pass_context
def cli(ctx, name, src):
    click.echo(repr(ctx.reconstruct_args()))

print(CliRunner().invoke(cli, ["--name", "x", "--", "-weird"]).output, end="")
```

Expected output:

```text
['--name', 'x', '--', '-weird']
```

## Edge cases

- Calling `reconstruct_args()` on a context whose parameters have not been parsed yet (for example `click.Context(cli)`, so `ctx.params` is empty) returns `[]` and raises no error.
- A command with no parameters, or invoked with every value left at its default, returns `[]` by default.
- Each call returns a newly created list. Changing it does not affect the context or later calls, and calling the method does not change `ctx.params`, the parameter sources, `ctx.args` or `ctx.protected_args`.
- A parameter that has an entry in `ctx.params` but no recorded source (for example one filled in by `Context.invoke`) is treated as default-sourced: left out unless `include_defaults=True`.
- Entries in `ctx.params` whose key matches no declared parameter of `ctx.command` (for example ones added by a callback) are ignored.
- Longest-name tie: for `@click.option("-n", "--name", "--nick")` the spelling is `--name` (first declared among equal-length names). For an option declared with a single short name `-x` the spelling is `-x`.
- A flag whose required spelling does not exist emits nothing. For example, a value that needs the off spelling on an option declared only as `--on`, or a value that needs the on spelling on an option declared as `" /--off"` (no primary names).
- Hidden options (`hidden=True`) are included like any other option, because they are still accepted on the command line.
- On a `Group` context, only the group's own parameters are reconstructed. The subcommand name, the subcommand's arguments and `ctx.protected_args` are not included. Calling the method on the subcommand's context reconstructs only the subcommand's parameters.
- Extra arguments collected in `ctx.args` (from `allow_extra_args` / `ignore_unknown_options`) are not included.
- An argument that would have to be emitted for positional alignment (R7) but has a value of `None` is skipped, so values that cannot be represented are dropped rather than invented.
- `include_defaults` is keyword-or-positional. Any truthy value means True and any falsy value means False.

## Out of scope

- Reconstructing the full chain: parent contexts, the program name, subcommand names and chained subcommands.
- Faithful round trips for types whose converted value has no meaningful `str()`: `click.File` objects, `click.DateTime` with a non-default format, `Choice` with non-string (for example Enum) choices, custom ParamTypes and values changed by parameter callbacks. These are rendered with `str()` and may not reparse to the same value.
- Shell quoting or joining into a single string (callers may use `shlex.join`).
- Reproducing the user's original spelling, short-option bundling, `--opt=value` form or token order.
- Any change to parsing, help output, error messages, `ParameterSource` members or `get_parameter_source` behaviour.
- Adding a `--` separator for any reason other than R6, or quoting option values that start with `-`.

## Compatibility

- The new method is purely additive. No existing method, attribute, signature or default behaviour of `Context`, `Command`, `Group`, `Parameter`, `Option` or `Argument` changes.
- `Context.params`, `Context.args`, `Context.protected_args` and the recorded parameter sources are not modified by calling `reconstruct_args()`.
- Command-line parsing, help and usage output, and all error messages stay byte-for-byte identical.
- Existing subclasses of `Context` that do not define `reconstruct_args` inherit it without any change, and subclasses may override it.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
