# KEY=VALUE parameter type

Add a new parameter type, `click.KeyValuePair`. It turns a single command line value such as `name=value` into a `(key, value)` tuple. The text is split at the first occurrence of a configurable separator (default `=`). The key stays a `str`, and the value is converted by a nested type that is resolved the same way as the `type=` argument of `click.option` (`None` means STRING, `int` means INT, and so on). When used with `multiple=True`, the result is a tuple of pairs, which can be passed straight to `dict()`.

## Motivation

Many tools take define-style options (`-D name=value`, `--set key=value`, `-e VAR=value`). Today every Click author writes their own callback or ParamType for this, and these usually split on every separator, convert the value inconsistently and produce non-standard error messages. A built-in type keeps the splitting rule (first separator only), the value conversion, the help metavar, the error text and the `to_info_dict` output consistent with the rest of Click's types.

## Required behaviour

1. **R1.** Calling `click.KeyValuePair()` on a string splits it at the first separator only and returns a 2-tuple of strings: `click.KeyValuePair()("a=b=c")` returns `('a', 'b=c')`, `click.KeyValuePair()("name=")` returns `('name', '')`, and `click.KeyValuePair(separator=":")("host:localhost:8080")` returns `('host', 'localhost:8080')`; the key and value are not whitespace-stripped (`click.KeyValuePair()(" a = 1")` returns `(' a ', ' 1')`).
2. **R2.** The value part is converted by the nested type, which is resolved like `click.option(type=...)`: `click.KeyValuePair(int)("port=8080")` returns `('port', 8080)`, `click.KeyValuePair(click.FLOAT)("x=1.5")` returns `('x', 1.5)`, and `click.KeyValuePair()` / `click.KeyValuePair(None)` uses `click.STRING`; the key is always a `str` and is never passed through the nested type.
3. **R3.** A command with `@click.option("-D", "define", multiple=True, type=click.KeyValuePair(int))` that is invoked with `-D a=1 -D b=2` receives `define == (('a', 1), ('b', 2))`, so `dict(define) == {'a': 1, 'b': 2}`; if the option is not given, `define == ()`.
4. **R4.** An input with no separator, or with an empty key, fails with `click.BadParameter` and the message `{value!r} is not a valid key{separator}value pair.`, where the value is the full input string. For example, invoking the R3 command (named `cli`) with `-D foo` exits with code 2 and prints `Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: Invalid value for '-D': 'foo' is not a valid key=value pair.\n`. Likewise `-D =1` gives `Error: Invalid value for '-D': '=1' is not a valid key=value pair.`, and `click.KeyValuePair(separator=":")("a=b")` raises BadParameter whose `message` is `'a=b' is not a valid key:value pair.`.
5. **R5.** If the nested type rejects the value, its own BadParameter propagates unchanged: invoking the R3 command with `-D a=x` exits with code 2, and the output ends with `Error: Invalid value for '-D': 'x' is not a valid integer.\n`.
6. **R6.** `click.KeyValuePair(int).to_info_dict()` equals `{'param_type': 'KeyValuePair', 'name': 'key=value', 'value_type': {'param_type': 'Int', 'name': 'integer'}, 'separator': '='}`, and `click.KeyValuePair(separator=':').to_info_dict()` equals `{'param_type': 'KeyValuePair', 'name': 'key:value', 'value_type': {'param_type': 'String', 'name': 'text'}, 'separator': ':'}`.
7. **R7.** In option help the default metavar is the upper-cased type name: `--help` for a command named `cli` whose only option is `@click.option("-D", "define", multiple=True, type=click.KeyValuePair(int), help="Define a variable.")` prints exactly `Usage: cli [OPTIONS]\n\nOptions:\n  -D KEY=VALUE  Define a variable.\n  --help        Show this message and exit.\n`. With `separator=":"` the metavar is `KEY:VALUE`.
8. **R8.** Invalid constructor arguments raise `ValueError` straight away: `click.KeyValuePair(separator="")` raises `ValueError("separator must not be empty.")`, and passing a composite nested type, e.g. `click.KeyValuePair(click.Tuple([int, int]))`, raises `ValueError("value_type must not be a composite type.")`.

## Public API

- `class KeyValuePair(ParamType[tuple[str, t.Any]]):
    def __init__(self, value_type: ParamType[t.Any] | t.Any | None = None, separator: str = "=") -> None`: Parameter type that converts `KEY<sep>VALUE` text into a `(key, value)` tuple. `value_type` is resolved the same way as the `type=` argument of `click.option` (None -> click.STRING, int -> click.INT, float -> click.FLOAT, bool -> click.BOOL, a ParamType instance is used as is, any other callable is wrapped as a function type). `separator` is the non-empty string that splits key from value; only its first occurrence counts. Also defined in `click.types` (`click.types.KeyValuePair is click.KeyValuePair`). It is not composite (`is_composite` is False, `arity` is 1). Docstring carries `.. versionadded:: 8.6`. Importable from `click`.
- `value_type: ParamType[t.Any]`: The resolved nested ParamType instance used to convert the value part (e.g. `click.KeyValuePair().value_type is click.STRING`, `click.KeyValuePair(int).value_type is click.INT`). Importable from `click`.
- `separator: str`: The separator string passed to the constructor. Importable from `click`.
- `name: str`: The descriptive type name `"key" + separator + "value"`, e.g. `"key=value"` for the default and `"key:value"` for `separator=":"`. Option help therefore shows the metavar as the upper-cased name, e.g. `KEY=VALUE`. Importable from `click`.
- `def to_info_dict(self) -> KeyValuePairInfoDict`: Returns the base ParamType info (`param_type` is "KeyValuePair", `name` is the type name) plus `"value_type"` (the nested type's `to_info_dict()`) and `"separator"` (the separator string). `KeyValuePairInfoDict` is a TypedDict subclass of `ParamTypeInfoDict` in `click.types` with keys `value_type: ParamTypeInfoDict` and `separator: str`. Importable from `click`.

## Examples

Build a dict from a repeatable define option with integer values.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-D", "define", multiple=True, type=click.KeyValuePair(int), help="Define a variable.")
def cli(define):
    click.echo(dict(define))

result = CliRunner().invoke(cli, ["-D", "a=1", "-D", "b=2"])
print(result.output, end="")
```

Expected output:

```text
{'a': 1, 'b': 2}
```

A value without a separator is rejected with a standard BadParameter error (exit code 2).

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-D", "define", multiple=True, type=click.KeyValuePair(int), help="Define a variable.")
def cli(define):
    click.echo(dict(define))

result = CliRunner().invoke(cli, ["-D", "foo"])
print(result.exit_code)
print(result.output, end="")
```

Expected output:

```text
2
Usage: cli [OPTIONS]
Try 'cli --help' for help.

Error: Invalid value for '-D': 'foo' is not a valid key=value pair.
```

The nested type's error is reported unchanged.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-D", "define", multiple=True, type=click.KeyValuePair(int))
def cli(define):
    click.echo(dict(define))

result = CliRunner().invoke(cli, ["-D", "a=x"])
print(result.output.splitlines()[-1])
```

Expected output:

```text
Error: Invalid value for '-D': 'x' is not a valid integer.
```

Help output shows the KEY=VALUE metavar.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-D", "define", multiple=True, type=click.KeyValuePair(int), help="Define a variable.")
def cli(define):
    pass

print(CliRunner().invoke(cli, ["--help"]).output, end="")
```

Expected output:

```text
Usage: cli [OPTIONS]

Options:
  -D KEY=VALUE  Define a variable.
  --help        Show this message and exit.
```

Direct conversion, a custom separator and the info dict.

```python
import click

print(click.KeyValuePair()("a=b=c"))
print(click.KeyValuePair(separator=":")("host:localhost:8080"))
print(click.KeyValuePair(int).to_info_dict() == {
    "param_type": "KeyValuePair",
    "name": "key=value",
    "value_type": {"param_type": "Int", "name": "integer"},
    "separator": "=",
})
```

Expected output:

```text
('a', 'b=c')
('host', 'localhost:8080')
True
```

## Edge cases

- Empty input string `""` has no separator and fails with `'' is not a valid key=value pair.`
- Empty value is allowed and is passed to the nested type: with the default STRING, `"k="` -> `('k', '')`; with INT, `"k="` fails with the INT message `'' is not a valid integer.`
- Several separators: only the first one splits, and the rest stay in the value (`"a=b=c"` -> `('a', 'b=c')`).
- A multi-character separator such as `":="` is matched as a whole string: `click.KeyValuePair(separator=":=")("a:=b")` -> `('a', 'b')`, and `"a=b"` fails with `'a=b' is not a valid key:=value pair.`
- Values that are already split (a `tuple` or `list` of exactly 2 items, e.g. from a Python `default=[("a", "1")]`) are accepted. The key becomes `str(item0)` and item1 goes through the nested type: `click.KeyValuePair(int)(("a", "1"))` -> `('a', 1)`. No separator or empty-key check is applied to such pairs.
- Any other non-string input is first turned into text the same way `click.STRING` does it (bytes are decoded, anything else goes through `str()`), then parsed as a string.
- The error message uses `repr()` of the input, so a value containing a single quote is shown in double quotes (e.g. `"it's" is not a valid key=value pair.`).
- Duplicate keys under `multiple=True` are all kept in order in the result tuple (`-D a=1 -D a=2` -> `(('a', 1), ('a', 2))`). Resolving duplicates is left to the caller (e.g. with `dict()`, where the last one wins).
- When a value comes from an environment variable with `multiple=True`, it is split on whitespace by the default `envvar_list_splitter` (None) before each item is parsed: `"a=1 b=2"` -> `(('a', 1), ('b', 2))` for `KeyValuePair(int)`.
- Calling the type with `None` returns `None`, as for every ParamType.
- Used on an `@click.argument`, the type does not supply a metavar (`get_metavar` returns None), so the argument's usual metavar based on its name is kept.

## Out of scope

- No automatic conversion of a `multiple=True` result into a `dict`. The parameter value stays a tuple of `(key, value)` tuples.
- No conversion or validation of the key through a separate key type, and no stripping of whitespace or quotes.
- No shell completion for keys or values. `shell_complete` keeps the base behaviour and returns `[]`.
- No changes to `convert_type`, `Tuple`, `Option`, `Argument`, the parser, or how existing types are inferred from defaults. Python `dict` defaults are not detected as KeyValuePair.
- No support for escaping the separator inside keys.

## Compatibility

- Purely additive: all existing ParamTypes, their names, messages and `to_info_dict` output stay unchanged.
- `click.Tuple`, `click.STRING`, `click.INT` and type inference through `convert_type` behave exactly as before.
- Error formatting is unchanged: `KeyValuePair` failures are ordinary `click.BadParameter` errors. They are shown as `Error: Invalid value for '<opt>': <message>` with the usual usage and help-hint lines, and exit code 2.
- The new name is added to `click/__init__.py` in the alphabetical `from .types import ...` block, documented in `docs/api.md` next to `Tuple`, and recorded in a new `## Version 8.6.0` / `Unreleased` section of `CHANGES.md`.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
