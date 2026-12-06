# Helper to build a completion callback from a static list or mapping

Add `click.shell_completion.static_completer(values, case_sensitive=True)`. It returns a callable you can pass as `shell_complete=` on any `Option` or `Argument`. The callable suggests the given values that start with the incomplete text, in the order given. When `values` is a mapping, each suggestion carries the mapped help text. The parameter's accepted values are not restricted (unlike `click.Choice`), and the parameter's type is not changed.

## Motivation

Many options take free-form values but have a well-known set of common values worth suggesting, such as region codes, profile names or log formats. Today the only built-in way to get completion with help text is `Choice`, which also rejects any other value. Authors who want hints without that restriction have to write the same prefix-filtering callback by hand every time. A small helper covers this common case. It keeps the given order and attaches help from a mapping, so shells that show descriptions (zsh, fish, PowerShell) display it.

## Required behaviour

1. **R1.** `static_completer({'eu': 'Europe', 'us': 'United States', 'us-west': None})` returns a callable `f`. `[(i.value, i.help, i.type) for i in f(ctx, param, 'u')]` equals `[('us', 'United States', 'plain'), ('us-west', None, 'plain')]`, and calling `f` with incomplete `''` returns items for `'eu'`, `'us'` and `'us-west'` in that order. `ctx` and `param` are accepted but never inspected, so passing `None` for both behaves the same.
2. **R2.** With a non-mapping iterable such as `static_completer(['json', 'yaml', 'jsonl'])`, incomplete `'js'` gives item values `['json', 'jsonl']`, each with `help` `None` and `type` `'plain'`. Incomplete `'x'` gives `[]`. A one-shot iterable such as a generator is fully read when `static_completer` is called, so the returned callable gives the same result on every call. Changing the original list or mapping later does not change the results.
3. **R3.** Matching is a case-sensitive `str.startswith` test by default: `static_completer(['Alpha', 'beta', 'ALPHA2'])` with incomplete `'al'` returns `[]`. With `case_sensitive=False`, the same values and the same incomplete return item values `['Alpha', 'ALPHA2']`, keeping their original spelling. Case-insensitive matching compares `value.casefold().startswith(incomplete.casefold())`, so `static_completer(['Straße'], case_sensitive=False)` with incomplete `'STRASS'` returns `['Straße']`.
4. **R4.** For `@click.command()` `def cli(region)` with `@click.option('--region', shell_complete=static_completer({'eu': 'Europe', 'us': 'United States', 'us-west': None}))`: `ShellComplete(cli, {}, 'cli', '_CLI_COMPLETE').get_completions(['--region'], 'u')` returns items with values `['us', 'us-west']` and helps `['United States', None]`. `CliRunner().invoke(cli, ['--region', 'asia'])` exits with code 0 and output `'asia\n'`, because the helper never restricts which values the option accepts.
5. **R5.** End-to-end through zsh completion: invoking the R4 command with `CliRunner().invoke(cli, env={'_CLI_COMPLETE': 'zsh_complete', 'COMP_WORDS': 'cli --region u', 'COMP_CWORD': '2'})` exits with code 0 and output exactly `'plain\nus\nUnited States\nplain\nus-west\n_\n'`.
6. **R6.** Values are de-duplicated when `static_completer` is called, keeping the first occurrence and its position: `static_completer(['b', 'a', 'b', 'c'])` with incomplete `''` returns item values `['b', 'a', 'c']`. Strings that differ only in case are distinct values and are both kept, even with `case_sensitive=False`. An empty input (`[]` or `{}`) produces a callable that always returns `[]`.
7. **R7.** Invalid input raises `TypeError` when `static_completer` is called, not at completion time. Passing a `str` or `bytes` object directly as `values` (for example `static_completer('abc')`) raises `TypeError('static_completer() expects a mapping or an iterable of strings, not a single string.')`. Any value (key, for a mapping) that is not a `str` raises `TypeError('static_completer() values must be strings, got int.')`, with `int` replaced by `type(value).__name__`. Any mapping help that is neither `str` nor `None` raises `TypeError('static_completer() help text must be a string or None, got int.')`, again using `type(help).__name__`.

## Public API

- `def static_completer(values: cabc.Mapping[str, str | None] | cabc.Iterable[str], case_sensitive: bool = True) -> t.Callable[[Context, Parameter, str], list[CompletionItem[str]]]`: Build a completion callback from a static list of values or a mapping from value to help text. The returned callable has the signature `(ctx, param, incomplete)`, matching the `shell_complete` parameter of `Parameter`. It returns a list of `CompletionItem` objects with `type == "plain"`, one for each stored value that starts with `incomplete`, in the order the values were given. Each item's `help` is the mapped value (mapping input) or `None` (non-mapping iterable input). With `case_sensitive=False`, the prefix test compares the `str.casefold()` of both the value and the incomplete text. The returned values keep their original spelling. The values are copied when `static_completer` is called. The docstring carries `.. versionadded:: 8.6`. The function is not exported from the top-level `click` package. Importable from `click.shell_completion`.

## Examples

Calling the returned callback directly. It does not inspect ctx or param.

```python
from click.shell_completion import static_completer

f = static_completer({"eu": "Europe", "us": "United States", "us-west": None})
for item in f(None, None, "u"):
    print(item.value, item.help, item.type)
print([i.value for i in f(None, None, "")])

g = static_completer(["Alpha", "beta", "ALPHA2"], case_sensitive=False)
print([i.value for i in g(None, None, "al")])
```

Expected output:

```text
us United States plain
us-west None plain
['eu', 'us', 'us-west']
['Alpha', 'ALPHA2']
```

Using the helper on an option. Completion suggests the values, but any value is still accepted.

```python
import click
from click.shell_completion import ShellComplete, static_completer
from click.testing import CliRunner

@click.command()
@click.option(
    "--region",
    shell_complete=static_completer(
        {"eu": "Europe", "us": "United States", "us-west": None}
    ),
)
def cli(region):
    click.echo(region)

comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
print([(i.value, i.help) for i in comp.get_completions(["--region"], "u")])

result = CliRunner().invoke(cli, ["--region", "asia"])
print(result.exit_code, repr(result.output))

result = CliRunner().invoke(
    cli,
    env={
        "_CLI_COMPLETE": "zsh_complete",
        "COMP_WORDS": "cli --region u",
        "COMP_CWORD": "2",
    },
)
print(result.exit_code, repr(result.output))
```

Expected output:

```text
[('us', 'United States'), ('us-west', None)]
0 'asia\n'
0 'plain\nus\nUnited States\nplain\nus-west\n_\n'
```

Invalid input is rejected when the helper is called.

```python
from click.shell_completion import static_completer

for bad in ("abc", ["a", 1], {"a": 2}):
    try:
        static_completer(bad)
    except TypeError as e:
        print(e)
```

Expected output:

```text
static_completer() expects a mapping or an iterable of strings, not a single string.
static_completer() values must be strings, got int.
static_completer() help text must be a string or None, got int.
```

## Edge cases

- Empty incomplete text (`''`) matches every stored value, so all values come back in their original order.
- Empty `values` (`[]`, `()`, `{}`, an empty generator) is valid. The callable always returns `[]`.
- Incomplete text that no value starts with gives `[]`. This is never an error.
- An incomplete text equal to a full value still matches that value. For example, `'us'` matches both `'us'` and `'us-west'`.
- An empty-string value `''` is allowed and matches only the incomplete text `''`.
- A mapping help of `''` is kept as `''` on the item (it is not converted to `None`). The existing shell formatters already treat empty help like missing help.
- A mapping help of `None` gives `item.help is None`.
- Help text is used exactly as given: it is not translated, stripped or reformatted.
- Values containing ':' or spaces are returned unchanged. Shell-specific escaping stays the job of the existing `format_completion` methods.
- Passing a single `str` or `bytes` as `values` raises `TypeError` (see R7) instead of being treated as an iterable of characters.
- Non-`str` values or non-`str`/non-`None` help texts raise `TypeError` (see R7). Nothing is converted with `str()`.
- With `case_sensitive=False`, only the comparison is case-folded. The returned `CompletionItem.value` is always the original stored string.
- The returned callable does not use `ctx` or `param`. Calling it directly with `None` for both is supported.

## Out of scope

- Restricting or validating option or argument values. The helper only provides completion suggestions, and conversion and validation by the parameter's type are unchanged.
- Dynamic or lazily computed values, such as callables, environment lookups or context-dependent lists.
- Fuzzy, substring or other non-prefix matching, and sorting results in any order other than the input order.
- Setting a completion `type` other than `'plain'` (for example `'file'` or `'dir'`) or attaching extra `CompletionItem` metadata.
- Exporting `static_completer` from the top-level `click` package.
- Any change to `Choice`, `CompletionItem`, `ShellComplete` or its subclasses, the shell source scripts, or how `Parameter.shell_complete` dispatches to custom callbacks.

## Compatibility

- Parameters without `shell_complete=` complete exactly as before, including `Choice` completion and its case handling.
- Custom `shell_complete` callbacks that return lists of strings or `CompletionItem` objects keep working unchanged.
- The output formats of `BashComplete`, `ZshComplete`, `FishComplete` and `PowerShellComplete` (for example zsh's `type\nvalue\nhelp` lines with the `_` sentinel for missing help) are unchanged.
- Existing names in `click.shell_completion` and in the top-level `click` package keep their signatures and behaviour. The feature only adds the new `click.shell_completion.static_completer` name.
- Importing `click` or `click.shell_completion` has no new side effects.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
