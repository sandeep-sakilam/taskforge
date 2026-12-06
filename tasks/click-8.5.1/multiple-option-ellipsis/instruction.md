# Append an ellipsis to the metavar of options that accept multiple uses

Adds a new opt-in Context setting, `show_multiple_ellipsis`. It works like `show_default`: if it is not set, the value comes from the parent context. When the setting is true, the help entry for an option declared with `multiple=True` puts "..." after its metavar, e.g. `-t, --tag TEXT...`, so users can see the option may be given more than once. If the setting is missing, None or False, help output is exactly the same as today.

## Motivation

Users have asked many times (#3652, #2778) for help screens to show which options can be repeated. Right now `-t, --tag TEXT` reads the same whether the option takes one value or can be repeated. Following the usual CLI convention of a trailing "...", and making it an opt-in context setting that child contexts inherit, lets CLI authors turn it on once for a whole command tree without changing anyone else's help output.

## Required behaviour

1. **R1.** Given `@click.command(context_settings={"show_multiple_ellipsis": True})` on `def cli(tag, name)` with `@click.option("-t", "--tag", multiple=True, help="Add a tag.")` and `@click.option("--name", help="A name.")`, `CliRunner().invoke(cli, ["--help"]).output` is exactly "Usage: cli [OPTIONS]\n\nOptions:\n  -t, --tag TEXT...  Add a tag.\n  --name TEXT        A name.\n  --help             Show this message and exit.\n". Only the multiple option gets "...", and column alignment uses the longer spec as usual.
2. **R2.** If the same command has no `show_multiple_ellipsis` setting, or has it set to None or False, the `--help` output is the same as it is today: "Usage: cli [OPTIONS]\n\nOptions:\n  -t, --tag TEXT  Add a tag.\n  --name TEXT     A name.\n  --help          Show this message and exit.\n".
3. **R3.** The setting is inherited: given `@click.group(context_settings={"show_multiple_ellipsis": True})` on `cli` with subcommand `sub` declared via `@cli.command()` and `@click.option("--tag", multiple=True)`, `CliRunner().invoke(cli, ["sub", "--help"]).output` is exactly "Usage: cli sub [OPTIONS]\n\nOptions:\n  --tag TEXT...\n  --help         Show this message and exit.\n". Also, `click.Context(sub, parent=click.Context(cli, show_multiple_ellipsis=True)).show_multiple_ellipsis` is True, `click.Context(sub, parent=click.Context(cli, show_multiple_ellipsis=True), show_multiple_ellipsis=False).show_multiple_ellipsis` is False, and `click.Context(cli).show_multiple_ellipsis` is None.
4. **R4.** With `ctx = click.Context(cmd, show_multiple_ellipsis=True)`, where `cmd` has the option `click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")`, `opt.get_help_record(ctx)` returns `("-t, --tag TEXT...", "Add a tag.")` and `opt.get_help_spec(ctx)` returns "-t, --tag TEXT...". `opt.make_metavar(ctx)` still returns "TEXT", so the ellipsis is added only to the help spec.
5. **R5.** When the setting is true, the ellipsis goes after whatever metavar would otherwise be shown. A multiple option with an explicit `metavar="NAME"` shows "--tag NAME...". A multiple option with `type=click.Choice(["a", "b"])` shows "--mode [a|b]...". A multiple option of type `click.Path()` shows "--path PATH...".
6. **R6.** When the setting is true, "..." is not added again if the metavar already ends with "...". A multiple option with `nargs=2` shows "--point TEXT..." (not "TEXT......"). A multiple option with explicit `metavar="FILES..."` shows "--f FILES...".
7. **R7.** When the setting is true, options that do not show a metavar are unchanged: `click.Option(["-v", "--verbose"], count=True)` shows "-v, --verbose", `click.Option(["--flag"], is_flag=True, multiple=True)` shows "--flag", and an option without `multiple=True`, such as `click.Option(["--name"])`, shows "--name TEXT".

## Public API

- `Context(command: Command, parent: Context | None = None, ..., color: bool | None = None, show_default: bool | None = None, show_multiple_ellipsis: bool | None = None) -> None`: New keyword parameter added after `show_default`. When true, the help spec of every option with `multiple=True` that shows a metavar gets "..." appended after the metavar. If it is None and a parent context exists, the parent's value is used. Can also be passed through `context_settings={"show_multiple_ellipsis": True}` on a command or group. Documented with `.. versionadded:: 8.6`. Importable from `click`.
- `show_multiple_ellipsis: bool | None`: The resolved setting for this context. It holds the explicitly passed value, or the parent's value if None was passed and a parent exists, or None for a root context with no explicit value. None is treated the same as False. Importable from `click`.

## Examples

Turn the setting on for a single command through context_settings.

```python
import click
from click.testing import CliRunner

@click.command(context_settings={"show_multiple_ellipsis": True})
@click.option("-t", "--tag", multiple=True, help="Add a tag.")
@click.option("--name", help="A name.")
def cli(tag, name):
    pass

print(CliRunner().invoke(cli, ["--help"]).output, end="")
```

Expected output:

```text
Usage: cli [OPTIONS]

Options:
  -t, --tag TEXT...  Add a tag.
  --name TEXT        A name.
  --help             Show this message and exit.
```

Without the setting, help output stays the same as before.

```python
import click
from click.testing import CliRunner

@click.command()
@click.option("-t", "--tag", multiple=True, help="Add a tag.")
@click.option("--name", help="A name.")
def cli(tag, name):
    pass

print(CliRunner().invoke(cli, ["--help"]).output, end="")
```

Expected output:

```text
Usage: cli [OPTIONS]

Options:
  -t, --tag TEXT  Add a tag.
  --name TEXT     A name.
  --help          Show this message and exit.
```

A subcommand inherits the setting from its group.

```python
import click
from click.testing import CliRunner

@click.group(context_settings={"show_multiple_ellipsis": True})
def cli():
    pass

@cli.command()
@click.option("--tag", multiple=True)
def sub(tag):
    pass

print(CliRunner().invoke(cli, ["sub", "--help"]).output, end="")
```

Expected output:

```text
Usage: cli sub [OPTIONS]

Options:
  --tag TEXT...
  --help         Show this message and exit.
```

Read help records directly through the Context parameter.

```python
import click

opt = click.Option(["-t", "--tag"], multiple=True, help="Add a tag.")
cmd = click.Command("cmd", params=[opt])
ctx = click.Context(cmd, show_multiple_ellipsis=True)
print(opt.get_help_record(ctx))
print(opt.make_metavar(ctx))
print(click.Context(cmd).show_multiple_ellipsis)
```

Expected output:

```text
('-t, --tag TEXT...', 'Add a tag.')
TEXT
None
```

## Edge cases

- Setting missing at the root context, or set to None or False: no ellipsis anywhere, and help output is byte-for-byte the same as before.
- Child context with explicit False under a parent with True: the child shows no ellipsis, because an explicit value always beats the inherited one.
- Child context with explicit True under a parent with no setting: only that child and its own descendants show the ellipsis.
- Hidden option (`hidden=True`) with `multiple=True`: `get_help_record` still returns None, and `get_help_spec(ctx)` still includes the ellipsis when the setting is true.
- Metavar already ending in "..." (from nargs != 1 or an explicit metavar): exactly one trailing "..." is kept.
- Bool flags with secondary options (e.g. `--x/--no-x`), count options, and flag options with `multiple=True` show no metavar, so no ellipsis is added.
- Arguments (including `nargs=-1`) and the usage line (`Usage: cli [OPTIONS] ...`) are not affected by the setting.
- Error messages, missing-parameter hints and prompts that mention the option are not affected by the setting.

## Out of scope

- Changing help output when the setting is not enabled. Default behaviour must not change.
- Adding a per-option override parameter (for example on `click.Option` or `@click.option`).
- Changing `Parameter.make_metavar`, `Option.make_metavar` or `Argument.make_metavar` return values.
- Changing how arguments, usage lines, subcommand metavars or error messages are rendered.
- Adding the setting to `Context.to_info_dict()` or `Option.to_info_dict()`.
- Changing shell completion output.

## Compatibility

- `Context.__init__` keeps all existing parameters in the same positions. `show_multiple_ellipsis` is a new keyword parameter placed last, with default None.
- Help screens for every command that does not opt in stay exactly the same, including column widths and alignment.
- `show_default` inheritance and behaviour are unchanged.
- `Option.get_help_spec` and `Option.get_help_record` return exactly what they did before for contexts where the setting is not true.
- `Context.to_info_dict()` output is unchanged.
- Parsing of options with `multiple=True` (values collected into a tuple) is unchanged.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
