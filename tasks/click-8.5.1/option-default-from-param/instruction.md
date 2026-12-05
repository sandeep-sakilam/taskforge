# Default an option to another parameter's value

Add a `default_from_param` keyword to `click.Option` (and so to `@click.option`). It takes the name of another parameter of the same command. If the option gets no value from the command line, an environment variable or the context's `default_map`, it uses the processed value of the named parameter. That value then goes through the option's own type conversion, required check and callback. Its parameter source is still `ParameterSource.DEFAULT`. The named parameter is always processed before the option. Unknown names, circular references and combining the keyword with `prompt` raise `TypeError`.

## Motivation

A common CLI pattern is "`--output-dir` defaults to whatever `--input-dir` is". Today the author has to write a callback that reads `ctx.params`. That callback only works if the other parameter happens to be processed first, which depends on command-line order and eagerness. It also cannot tell an explicit value apart from a default without calling `ctx.get_parameter_source`. Declaring the dependency once on the option links the value sources to processing order in one place, and the result is reported and treated like any other default.

## Required behaviour

1. **R1.** Given `@click.command()`, `@click.option("--output-dir", default_from_param="input_dir")`, `@click.option("--input-dir", default=".")` and a callback that echoes `f"{input_dir} -> {output_dir}"` and then `ctx.get_parameter_source("output_dir").name`: invoking with `["--input-dir", "src"]` prints `src -> src\nDEFAULT\n`, and invoking with `[]` prints `. -> .\nDEFAULT\n`. Exit code is 0 in both cases.
2. **R2.** The derived value is used only if every other value source is missing. With the same command as R1 plus `envvar="OUT"` on `--output-dir`: `["--input-dir", "src", "--output-dir", "build"]` gives `src -> build` with source `COMMANDLINE`. `["--input-dir", "src"]` with env `{"OUT": "env"}` gives `src -> env` with source `ENVIRONMENT`. `["--input-dir", "src"]` with `default_map={"output_dir": "dm"}` gives `src -> dm` with source `DEFAULT_MAP`.
3. **R3.** If the named parameter's final value is `None` (not given and no default of its own), the option falls back to its own `default` and the source is still `DEFAULT`. `@click.option("--output-dir", default_from_param="input_dir", default="out")` with `@click.option("--input-dir")` and `[]` gives `output_dir == "out"`. Without `default="out"` it gives `output_dir is None`. If the option is also `required=True` and the fallback is missing, the usual error is shown: `Error: Missing option '--output-dir'.` with exit code 2.
4. **R4.** The named parameter is always processed (type conversion and callback) before the option that names it, whatever the declaration order, command-line order or `is_eager` setting. This holds even when the option itself was given on the command line. With a callback `log` that echoes `f"processing {param.name}={value}"` and returns the value, `@click.option("--b", default_from_param="a", callback=log)` declared before `@click.option("--a", callback=log)`: invoking with `["--b", "x", "--a", "y"]` prints exactly `processing a=y\nprocessing b=x\n`. Chains are processed in dependency order: `--c` from `b` and `--b` from `a`, all `default=None` except `--a` with `default="1"`, invoked with `[]` gives `a == b == c == "1"`.
5. **R5.** The value taken from the named parameter is its final processed value (after that parameter's own type conversion and callback). It is then treated exactly like a default of the option: converted with the option's own `type`, then passed to the option's callback. `@click.option("--a")` (string) with `@click.option("--b", type=int, default_from_param="a")` and `["--a", "5"]` gives `a == "5"` and `b == 5` (an `int`). With `["--a", "x"]` the output ends with `Error: Invalid value for '--b': 'x' is not a valid integer.` and the exit code is 2.
6. **R6.** If `default_from_param` names no exposed parameter (`expose_value=True`) of the same command (this includes the empty string and names that exist only on a parent group), a `TypeError` is raised when the command parses its arguments, before any parameter is processed, even when only `--help` is passed. The message is exactly `Option 'output_dir' sets default_from_param='input', but no parameter named 'input' exists on the command.` (for option name `output_dir` and value `"input"`). Under `CliRunner.invoke` this shows up as `result.exception` being that `TypeError`, with `result.exit_code == 1`.
7. **R7.** A circular reference raises `TypeError` when the command parses its arguments, before any parameter is processed. The message is exactly `Circular default_from_param reference involving option 'a'.`, where `'a'` is the name of the first option in the command's parameter order (as returned by `Command.get_params`) that is part of the cycle. This applies to self-reference (`@click.option("--a", default_from_param="a")`) and to longer cycles (`--a` from `b`, `--b` from `a`, declared with `--a` first).
8. **R8.** Constructing an option with both a non-`None` `default_from_param` and a truthy `prompt` raises `TypeError` straight away, with the exact message `'default_from_param' is not valid with 'prompt'.` For example `click.Option(["--b"], prompt=True, default_from_param="a")` raises it.

## Public API

- `Option.__init__(self, param_decls: cabc.Sequence[str] | None = None, ..., deprecated: bool | str = False, default_from_param: str | None = None, **attrs: t.Any) -> None`: Keyword-only in practice (passed by name, also through `@click.option(..., default_from_param=...)`). It holds the parameter *name*, i.e. the key used in `ctx.params` and the callback keyword (e.g. "input_dir"), not an option flag like "--input-dir". `None` (the default) turns the feature off. Docstring gets `:param default_from_param:` and `.. versionadded:: 8.6`. Importable from `click`.
- `Option.default_from_param: str | None`: Stores the value passed to the constructor unchanged (`None` when not given). Importable from `click`.

## Examples

Output directory defaults to the input directory; source is still DEFAULT. Declaring --output-dir first shows that processing order is handled automatically.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--output-dir", default_from_param="input_dir")
@click.option("--input-dir", default=".")
@click.pass_context
def cli(ctx, output_dir, input_dir):
    click.echo(f"{input_dir} -> {output_dir}")
    click.echo(ctx.get_parameter_source("output_dir").name)

runner = CliRunner()
print(runner.invoke(cli, ["--input-dir", "src"]).output, end="")
print(runner.invoke(cli, []).output, end="")
print(runner.invoke(cli, ["--input-dir", "src", "--output-dir", "build"]).output, end="")
```

Expected output:

```text
src -> src
DEFAULT
. -> .
DEFAULT
src -> build
COMMANDLINE
```

The named parameter is processed first, and the derived value goes through the option's own type.

```python
import click
from click.testing import CliRunner

def log(ctx, param, value):
    click.echo(f"processing {param.name}={value!r}")
    return value

@click.command()
@click.option("--b", type=int, default_from_param="a", callback=log)
@click.option("--a", callback=log)
def cli(b, a):
    pass

runner = CliRunner()
print(runner.invoke(cli, ["--a", "5"]).output, end="")
result = runner.invoke(cli, ["--a", "x"])
print(result.exit_code)
print(result.output.splitlines()[-1])
```

Expected output:

```text
processing a='5'
processing b=5
2
Error: Invalid value for '--b': 'x' is not a valid integer.
```

Fallback to the option's own default when the named parameter's value is None.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--input-dir")
@click.option("--output-dir", default_from_param="input_dir", default="out")
def cli(input_dir, output_dir):
    click.echo(f"{input_dir!r} {output_dir!r}")

print(CliRunner().invoke(cli, []).output, end="")
```

Expected output:

```text
None 'out'
```

An unknown name raises TypeError when arguments are parsed.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("--output-dir", default_from_param="input")
@click.option("--input-dir")
def cli(output_dir, input_dir):
    pass

result = CliRunner().invoke(cli, [])
print(type(result.exception).__name__, result.exit_code)
print(result.exception)
```

Expected output:

```text
TypeError 1
Option 'output_dir' sets default_from_param='input', but no parameter named 'input' exists on the command.
```

Combining with prompt is rejected at construction.

```python
import click

try:
    click.Option(["--b"], prompt=True, default_from_param="a")
except TypeError as e:
    print(e)
```

Expected output:

```text
'default_from_param' is not valid with 'prompt'.
```

## Edge cases

- `default_from_param=None` (the default): behaviour is identical to today.
- Missing named parameter: TypeError per R6, raised at parse time and not at `Option` construction, because the option does not know its command until then. Constructing the option and the command never raises for an unknown name.
- Empty string `default_from_param=""`: treated as a name that matches no parameter, so TypeError per R6 with `default_from_param=''` and `no parameter named ''` in the message.
- Named parameter has `expose_value=False` (including the automatic help option): treated as unknown, so TypeError per R6.
- Named parameter is an `Argument`: allowed. The argument's processed value is used, and the argument is processed before the option.
- Several parameters share the named storage name (feature-switch options): all of them are processed before the option. The value used is the one that wins the existing arbitration, as stored in `ctx.params`.
- Only a final value of `None` triggers the fallback to the option's own `default` (R3). Other falsy values such as `False`, `0`, `""` or `()` are used as they are. For example, a boolean flag `--quiet-log` with `default_from_param="quiet"` gets `False` when `--quiet` (a boolean flag) is not given.
- `default_map` containing the option's own key, even with value `None`, takes precedence over the derived value, just as it does over `default` today.
- If the named parameter's value fails conversion in `resilient_parsing` mode, it is treated as `None` (the existing behaviour) and the fallback rule in R3 applies.
- Errors from converting the derived value are reported against the deriving option (R5), not against the named parameter.
- Mismatched shapes (e.g. deriving a non-`multiple` option from a `multiple` parameter) are not specially validated. The value just goes through the option's normal type conversion.
- Help output is unchanged: `[default: ...]` reflects only the option's own `default` and `show_default` rules. `default_from_param` adds nothing to the help text.

## Out of scope

- Deriving defaults from parameters of a parent or child command/context.
- Computing a transformed default (e.g. `input_dir + "/out"`). Only the exact processed value is forwarded; callbacks remain the tool for transformations.
- Combining with `prompt` (rejected per R8); no prompt-default integration.
- Showing the dependency in `--help` output, shell completion or `to_info_dict()`. The info dict keys must not change.
- A new `ParameterSource` member. The source stays `DEFAULT`.
- Adding `default_from_param` to `Argument` or to `Parameter`. Passing it to `click.Argument` keeps failing with the existing unexpected-keyword `TypeError`.
- Changing `iter_params_for_processing` signature or its behaviour for commands that do not use the feature.

## Compatibility

- Commands that do not use `default_from_param` process parameters in exactly the same order as before (eager first, then invocation order, then declaration order), with identical values, sources and errors.
- Value precedence is unchanged for all existing sources: command line > environment variable (including `auto_envvar_prefix`) > `default_map` > default. The derived value sits just before the option's own `default`.
- `ParameterSource` members and their ordering are unchanged; derived values report `ParameterSource.DEFAULT`.
- `Option.get_default()` and `Option.to_info_dict()` return the same results as before. The derived value is resolved during processing, not by those methods.
- Help text, usage lines and existing error message formats (`Error: Missing option ...`, `Error: Invalid value for ...`) are unchanged.
- All existing `Option.__init__` parameters keep their positions and defaults; `default_from_param` is only accepted by keyword.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
