# mutually_exclusive decorator for options

Add `click.mutually_exclusive(*param_names, required=False)`, a decorator that marks two or more options of a command as mutually exclusive. When the command parses its arguments and more than one of them got an explicit value (from the command line, an environment variable or a prompt), Click raises a `UsageError` naming those options. Values from the option's `default` or from `Context.default_map` do not count. With `required=True`, Click also raises a `UsageError` when none of the options got an explicit value.

## Motivation

Rules like "--json and --yaml cannot be used together" are common. Today authors either repeat a manual check in every callback or install a third-party package such as click-option-group or cloup. A small built-in decorator handles this common case, gives the same error format as Click's other usage errors (usage line, help hint, `Error: ` prefix, exit code 2), and correctly ignores values that came only from defaults.

## Required behaviour

1. **R1.** Given `@click.command()` / `@click.mutually_exclusive("json", "yaml")` / `@click.option("--json", is_flag=True)` / `@click.option("--yaml", is_flag=True)` on `def cli(json, yaml): click.echo(f"json={json} yaml={yaml}")`, `CliRunner().invoke(cli, ["--json", "--yaml"])` has exit_code 2, does not run the callback, raises a `click.UsageError` whose `ctx` is the command's context (not a BadParameter/BadOptionUsage subclass), and has output exactly "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: Options '--json' and '--yaml' are mutually exclusive.\n".
2. **R2.** With the same command, `invoke(cli, ["--json"])` outputs "json=True yaml=False\n", `invoke(cli, ["--yaml"])` outputs "json=False yaml=True\n" and `invoke(cli, [])` outputs "json=False yaml=False\n", all with exit_code 0. An option counts as given only if `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE`, `ParameterSource.ENVIRONMENT` or `ParameterSource.PROMPT`. So `invoke(cli, ["--yaml"], default_map={"json": True})` outputs "json=True yaml=True\n" with exit_code 0, and the same holds for a non-falsy `default=` on the option. But if `--json` is declared with `envvar="APP_JSON"`, then `invoke(cli, ["--yaml"], env={"APP_JSON": "1"})` fails with the R1 error message and exit_code 2.
3. **R3.** When more than two options of a group are given, the message lists exactly the given options in the order their names appear in the `mutually_exclusive` call, joined by ", " except for the last two, which are joined by " and ". For example, with `@click.mutually_exclusive("json", "yaml", "toml")` and three flags, `invoke(cli, ["--toml", "--yaml", "--json"])` ends with "Error: Options '--json', '--yaml' and '--toml' are mutually exclusive.\n", and `invoke(cli, ["--toml", "--json"])` ends with "Error: Options '--json' and '--toml' are mutually exclusive.\n".
4. **R4.** Each option in a message is written as its primary option strings (`Option.opts`, without `secondary_opts`, and without any env-var suffix), each in single quotes and joined by " / ". For example, an option declared `@click.option("-j", "--json", is_flag=True)` is shown as "'-j' / '--json'", so passing `-j --yaml` ends with "Error: Options '-j' / '--json' and '--yaml' are mutually exclusive.\n". A boolean flag declared `"--json/--no-json"` is shown as "'--json'", and passing `--no-json` explicitly counts as given.
5. **R5.** With `@click.mutually_exclusive("json", "yaml", required=True)` on the R1 command, `invoke(cli, [])` has exit_code 2 and output exactly "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: One of the options '--json', '--yaml' is required.\n". Here all options of the group are listed in the order given to the decorator, joined by ", ", formatted as in R4. `invoke(cli, ["--json"])` still succeeds, `invoke(cli, ["--json", "--yaml"])` still fails with the R1 message, and `invoke(cli, [], default_map={"json": True})` still fails with the required message because defaults do not count.
6. **R6.** The decorator works the same whether it is placed above or below `@click.command()` / `@click.group()`, and above or below the `@click.option` decorators it refers to. It also works on a `click.Group`: there the check runs when the group parses its own options, before any subcommand is resolved, so `invoke(grp, ["--json", "--yaml", "sub"])` fails with the R1 message and the subcommand does not run. When a command has several `mutually_exclusive` groups, they are checked in the order the decorators appear in the source, top to bottom, and only the first violated group is reported.
7. **R7.** The constraint is checked after all of the command's parameters have been processed (so a missing required option, a type conversion error or an eager option such as `--help` or `--version` takes precedence) and before the unexpected-extra-arguments check. It is skipped completely when `ctx.resilient_parsing` is true, e.g. during shell completion.
8. **R8.** Invalid declarations raise `TypeError`. `click.mutually_exclusive("json")` and `click.mutually_exclusive()` raise immediately with message "mutually_exclusive() requires at least two parameter names.". `click.mutually_exclusive("json", "json")` raises immediately with message "mutually_exclusive() got duplicate parameter name 'json'.". A name that does not match the name of any `click.Option` of the command (including a name that matches only an `Argument`) raises, when the command parses its arguments, `TypeError` with message "mutually_exclusive(): no option named 'xml' on command 'cli'." (where 'xml' is the name and 'cli' is the command's `name`). Under `CliRunner` this appears as `result.exception`, not as a usage error.

## Public API

- `def mutually_exclusive(*param_names: str, required: bool = False) -> t.Callable[[FC], FC]`: Decorator that records a mutual-exclusion constraint over the options whose parameter names (the `Parameter.name` value, e.g. "json" for `--json`, the same key used in `ctx.params`) are given in `param_names`. It can go anywhere in a command's decorator stack: above or below `@click.command()` / `@click.group()`, and before or after the `@click.option` decorators it refers to. It can be used more than once on the same command, and each use is an independent group. `required=True` additionally requires that at least one option of the group gets an explicit value. Returns the decorated object unchanged in kind: a function stays a function and a Command stays the same Command. Documented in docs/api.md next to the other decorators, with `.. versionadded:: 8.6`. Listed in CHANGES.md under a new `## Version 8.6.0` / `Unreleased` section. Importable from `click (also click.decorators)`.

## Examples

Conflicting flags are rejected; a single flag works.

```python
import click
from click.testing import CliRunner

@click.command()
@click.mutually_exclusive("json", "yaml")
@click.option("--json", is_flag=True)
@click.option("--yaml", is_flag=True)
def cli(json, yaml):
    click.echo(f"json={json} yaml={yaml}")

runner = CliRunner()
result = runner.invoke(cli, ["--json", "--yaml"])
print(result.exit_code)
print(result.output, end="")
result = runner.invoke(cli, ["--json"])
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Options '--json' and '--yaml' are mutually exclusive.
0
json=True yaml=False
```

required=True demands one of the options; default_map values do not satisfy it.

```python
import click
from click.testing import CliRunner

@click.mutually_exclusive("json", "yaml", required=True)
@click.command()
@click.option("--json", is_flag=True)
@click.option("--yaml", is_flag=True)
def cli(json, yaml):
    click.echo(f"json={json} yaml={yaml}")

runner = CliRunner()
result = runner.invoke(cli, [], default_map={"json": True})
print(result.exit_code)
print(result.output, end="")
result = runner.invoke(cli, ["--yaml"])
print(result.output, end="")
```

Expected output:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: One of the options '--json', '--yaml' is required.
json=False yaml=True
```

Three-way group with short options; only the options actually given are named.

```python
import click
from click.testing import CliRunner

@click.command()
@click.mutually_exclusive("json", "yaml", "toml")
@click.option("-j", "--json", is_flag=True)
@click.option("--yaml", is_flag=True)
@click.option("--toml", is_flag=True)
def cli(json, yaml, toml):
    pass

result = CliRunner().invoke(cli, ["--toml", "-j", "--yaml"])
print(result.output.splitlines()[-1])
```

Expected output:

```text
Error: Options '-j' / '--json', '--yaml' and '--toml' are mutually exclusive.
```

Invalid declarations raise TypeError.

```python
import click

try:
    click.mutually_exclusive("json")
except TypeError as e:
    print(e)
try:
    click.mutually_exclusive("json", "json")
except TypeError as e:
    print(e)
```

Expected output:

```text
mutually_exclusive() requires at least two parameter names.
mutually_exclusive() got duplicate parameter name 'json'.
```

## Edge cases

- Values from the option's own `default` (ParameterSource.DEFAULT) or from `Context.default_map` (ParameterSource.DEFAULT_MAP) never count as given, whether for the conflict check or for `required=True`.
- An explicit value equal to the default still counts: passing `--no-json` for a `--json/--no-json` flag whose default is False is a COMMANDLINE value and counts as given.
- Repeating the same option (e.g. `--json --json`, or `multiple=True` options passed twice) counts as one given option, so there is no conflict.
- Options with `expose_value=False` or `hidden=True` can still take part in a group; the check uses the recorded parameter source, not `ctx.params`.
- If several options share one parameter name (feature-switch style, e.g. `--json` and `--xml` both with name `fmt`), that name counts as given when its recorded source is COMMANDLINE/ENVIRONMENT/PROMPT. It is shown using the first option declared with that name.
- An option that gets a value through a prompt (source PROMPT) counts as given.
- With `required=True` and a required option missing elsewhere on the command, the existing "Missing option" error is raised first (see R7).
- `ctx.invoke(other_command)` and `ctx.forward(...)` do not parse arguments, so no constraint is checked for the invoked command.
- Using the decorator on a command that has no parameters, or naming a non-existent option, raises the R8 TypeError at parse time and not at decoration time, because options declared later in the decorator stack are not known yet when the decorator runs.

## Out of scope

- No change to help output: `--help` does not mention mutual exclusion and option help records are unchanged.
- No constraints between positional arguments, and no other constraint kinds ("all or none", "requires", "at most N", option groups with titles).
- No new constructor parameter or public attribute on `Command`, `Group`, `Option` or `Context`. Constraints can be declared only with the decorator.
- No change to `to_info_dict()` output.
- No change to shell completion behaviour or completion candidates.
- No new exception class; the existing `click.UsageError` is used.

## Compatibility

- Commands that do not use `mutually_exclusive` parse, process and report errors exactly as before. The order of parameter processing, `ctx.params` contents and parameter sources are unchanged.
- The existing error texts ("Missing option", "Got unexpected extra argument(s)", "No such option", etc.) and their exit code 2 are unchanged.
- `UsageError` display stays the same: usage line, then the "Try '<command path> --help' for help." hint, a blank line, and `Error: <message>`.
- The decorators `click.option`, `click.argument`, `click.command` and `click.group` keep their signatures and behaviour; in particular decorated params are still attached in source order.
- `copy.deepcopy()` and `pickle` of a `Command` keep working, including commands that carry a mutual-exclusion constraint.
- Existing top-level exports of `click` are unchanged; `mutually_exclusive` is only added.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
