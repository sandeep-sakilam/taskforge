# Helper to build a validating parameter callback from a predicate

Add `click.value_validator(check, message)`, which returns a parameter callback (the `callback=` argument of `click.option` / `click.argument`). The callback calls `check` on the parameter's converted value and returns the value unchanged when `check` returns a truthy result. When `check` returns a falsy result, the callback raises `click.BadParameter(message)`, so the user sees Click's standard error, e.g. `Error: Invalid value for '--n': must be even`. A `None` value is never checked. For parameters with `multiple=True` and/or `nargs != 1`, `check` runs on each individual item.

## Motivation

Rejecting values that a type cannot express (even numbers, non-empty strings, existing user names, ...) currently needs a hand-written callback. That callback has to handle `None`, loop over `multiple`/`nargs` tuples, and raise `BadParameter` itself. This boilerplate is repeated in many CLIs and is easy to get wrong, for example crashing on `None` when the option was not given, or validating the tuple instead of its items. A small helper produces the standard `BadParameter` error with correct parameter hints in a single expression.

## Required behaviour

1. **R1.** Given `@click.command()` / `@click.option("--n", type=int, callback=click.value_validator(lambda v: v % 2 == 0, "must be even"))` on `def cli(n): click.echo(repr(n))`, invoking `CliRunner().invoke(cli, ["--n", "3"])` gives exit code 2, empty stdout, and stderr exactly "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: Invalid value for '--n': must be even\n".
2. **R2.** With the same command, invoking with `["--n", "4"]` gives exit code 0 and stdout "4\n". `check` receives the value after type conversion (the int 4, not the string "4"), and the callback returns the identical object it was given, so the command function receives that object unchanged.
3. **R3.** When the value passed to the callback is None (e.g. invoking the R1 command with `[]`, where `--n` has no default), `check` is not called and the callback returns None. The command prints "None\n" with exit code 0.
4. **R4.** For `@click.option("--n", type=int, multiple=True, callback=click.value_validator(lambda v: v % 2 == 0, "must be even"))`, `check` is called on each element: `["--n", "2", "--n", "4"]` passes the tuple `(2, 4)` to the command (repr output "(2, 4)\n", exit 0). `["--n", "2", "--n", "3"]` exits with code 2 and stderr ending in "Error: Invalid value for '--n': must be even\n". `[]` passes `()` without calling `check` (output "()\n", exit 0).
5. **R5.** For a parameter with `nargs != 1`, `check` is called on each item of the value tuple, not on the tuple. When `multiple=True` is also set, it is called on each item of each inner tuple. So `@click.option("--p", nargs=2, type=int, multiple=True, callback=click.value_validator(lambda v: v > 0, "must be positive"))` invoked with `["--p", "1", "2", "--p", "3", "-4"]` exits with code 2 and stderr ending in "Error: Invalid value for '--p': must be positive\n". Likewise `@click.argument("nums", nargs=-1, type=int, callback=click.value_validator(lambda v: v > 0, "must be positive"))` invoked with `["1", "0"]` exits with code 2 and stderr ending in "Error: Invalid value for '[NUMS]...': must be positive\n".
6. **R6.** Calling the returned callback directly, as `cb(ctx, param, 3)` with `cb = click.value_validator(lambda v: v % 2 == 0, "must be even")`, raises `click.BadParameter`. The exception's `.message` is "must be even", `.ctx is ctx` and `.param is param`. `cb(ctx, param, 4)` returns 4.
7. **R7.** `click.value_validator(42, "msg")` (a non-callable `check`) raises `TypeError` with the message "'check' must be callable." at the time `value_validator` is called, before any command is built or invoked.
8. **R8.** `check` results are judged by truthiness, so a check returning 0, "" or None fails and one returning 1 or a non-empty string passes. Any exception raised inside `check` itself (e.g. `ValueError`, or a `BadParameter` with a custom message) propagates unchanged and is not turned into the `message` error. When items are checked in order, items after the first failing one are not checked.

## Public API

- `def value_validator(check: t.Callable[[t.Any], bool], message: str) -> t.Callable[[Context, Parameter, t.Any], t.Any]`: Return a callback usable as `callback=` on any Option or Argument. The returned callback has the signature `(ctx, param, value)`. If `value` is None it returns None without calling `check`. If `param.multiple` is true, it iterates the outer tuple. If `param.nargs != 1`, it iterates each value tuple. It calls `check` once per individual item, in order, and stops at the first falsy result by raising `BadParameter(message, ctx=ctx, param=param)`. Otherwise it returns `value` itself, the same object unchanged. `message` is used verbatim: no formatting, translation or placeholder substitution. Raises `TypeError("'check' must be callable.")` immediately if `check` is not callable. Docstring carries `.. versionadded:: 8.6`. Also exported from `click/__init__.py`, documented in docs/api.md and listed in CHANGES.md under an unreleased version section. Importable from `click (also click.decorators)`.

## Examples

A failing value produces the standard BadParameter usage error on stderr with exit code 2.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option(
    "--n",
    type=int,
    callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
)
def cli(n):
    click.echo(repr(n))

result = CliRunner().invoke(cli, ["--n", "3"])
print(result.exit_code)
print(result.stderr, end="")
```

Expected output:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '--n': must be even
```

A passing value is returned unchanged, and None (option not given) is not checked.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option(
    "--n",
    type=int,
    callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
)
def cli(n):
    click.echo(repr(n))

runner = CliRunner()
print(runner.invoke(cli, ["--n", "4"]).stdout, end="")
print(runner.invoke(cli, []).stdout, end="")
```

Expected output:

```text
4
None
```

With multiple=True, each item is checked; no values means no check.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option(
    "--n",
    type=int,
    multiple=True,
    callback=click.value_validator(lambda v: v % 2 == 0, "must be even"),
)
def cli(n):
    click.echo(repr(n))

runner = CliRunner()
print(runner.invoke(cli, ["--n", "2", "--n", "4"]).stdout, end="")
print(runner.invoke(cli, []).stdout, end="")
bad = runner.invoke(cli, ["--n", "2", "--n", "3"])
print(bad.exit_code)
print(bad.stderr.splitlines()[-1])
```

Expected output:

```text
(2, 4)
()
2
Error: Invalid value for '--n': must be even
```

Arguments with nargs=-1 use the metavar hint.

```python
import click
from click.testing import CliRunner

@click.command()
@click.argument(
    "nums",
    nargs=-1,
    type=int,
    callback=click.value_validator(lambda v: v > 0, "must be positive"),
)
def cli(nums):
    click.echo(repr(nums))

result = CliRunner().invoke(cli, ["1", "0"])
print(result.exit_code)
print(result.stderr.splitlines()[-1])
```

Expected output:

```text
2
Error: Invalid value for '[NUMS]...': must be positive
```

A non-callable check is rejected immediately.

```python
import click

try:
    click.value_validator(42, "msg")
except TypeError as e:
    print(e)
```

Expected output:

```text
'check' must be callable.
```

## Edge cases

- Value None (option not given and no default): `check` is not called and None is returned.
- Empty tuple (multiple=True or nargs=-1 with no values): `check` is never called and `()` is returned unchanged.
- Defaults are validated too: a non-None default goes through the callback like any other value, because Click calls callbacks for defaults. E.g. `default=3` with the 'must be even' check fails at invocation with the same error message.
- Boolean flags: the value False/True is not None, so it is passed to `check`.
- Options with several names use Click's standard joined hint, e.g. "Invalid value for '-n' / '--num': must be even". An Argument uses its metavar hint, e.g. "'N'" or "'[NUMS]...'".
- Empty `message` string: it is still used verbatim, giving "Error: Invalid value for '--n': " with nothing after the colon and space. No error is raised for an empty message.
- `message` containing braces such as "{value}" is not formatted. It appears literally.
- Non-callable `check`: TypeError("'check' must be callable.") raised by value_validator itself.
- Exceptions raised by `check` propagate unchanged. With `ctx.resilient_parsing` (e.g. during shell completion), Click's existing behaviour of swallowing callback errors still applies.
- Composite types (e.g. `type=(int, str)`, where nargs is 2): `check` is called on each element of the tuple, because nargs != 1.

## Out of scope

- No changes to BadParameter, its message format, or how Click attaches ctx/param to errors.
- No change to how existing callbacks are invoked, or to when they are invoked.
- No placeholder substitution, gettext translation or pluralisation of `message`. Authors translate their own message if needed.
- No support for combining several validators, or for chaining with an existing user callback.
- No new ParamType and no new Option/Argument constructor parameter (e.g. no `validate=` keyword).
- No transformation of the value. The helper only validates.

## Compatibility

- Purely additive: parameters without this callback behave exactly as before.
- Existing hand-written callbacks raising BadParameter keep producing identical output.
- Error output format stays "Usage: ...\nTry '<cmd> --help' for help.\n\nError: Invalid value for <hint>: <message>" with exit code 2, as produced by BadParameter today.
- All existing names exported from `click` remain unchanged. `value_validator` is added to the alphabetical block of decorators exports.
- Callbacks still receive None for unset values (legacy UNSET-to-None conversion) and are still called for default values.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
