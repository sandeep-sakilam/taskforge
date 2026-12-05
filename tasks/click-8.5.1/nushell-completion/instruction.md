# Nushell completion support

Add a built-in `NushellComplete` shell completion class, registered under the name `nu`. `_FOO_COMPLETE=nu_source foo` prints a Nushell script that installs an external completer for `foo`. `_FOO_COMPLETE=nu_complete foo` reads `COMP_WORDS`/`COMP_CWORD` the same way the bash/zsh/PowerShell completers do and prints one line per completion: `type,value`, or `type,value<TAB>help` when the item has help text.

## Motivation

Click ships completers for bash, zsh, fish and PowerShell (PowerShell was added in 8.5.0), but Nushell users have to write their own `ShellComplete` subclass. Nushell supports external completers: a closure that receives the command-line spans and returns suggestions. This fits the existing `ShellComplete` extension point. The candidate proposed lines of the form `value` / `value<TAB>help`. That is refined here to `type,value` / `type,value<TAB>help`, the same framing the fish completer uses. Without the type, the script could not tell a `file`/`dir` item (whose value is just the incomplete text) from a real suggestion, and could not fall back to Nushell's own path completion.

## Required behaviour

1. **R1.** `from click.shell_completion import NushellComplete, ShellComplete, get_completion_class` works, `issubclass(NushellComplete, ShellComplete)` is True, `NushellComplete.name == "nu"`, `get_completion_class("nu") is NushellComplete`, and `get_completion_class("nushell")` returns `None`.
2. **R2.** `CliRunner().invoke(Group("cli", commands=[Command("a"), Command("b")]), env={"_CLI_COMPLETE": "nu_source"})` exits with code 0. Its output contains each of the substrings `$env.config.completions.external.completer`, `_CLI_COMPLETE`, `nu_complete`, `COMP_WORDS`, `COMP_CWORD` and `cli`; it contains no `%(` and no `\r`; and it ends with `\n`.
3. **R3.** With environment `COMP_WORDS="cli sub --opt "` and `COMP_CWORD="3"`, `NushellComplete(Command("cli"), {}, "cli", "_CLI_COMPLETE").get_completion_args()` returns `(["sub", "--opt"], "")`. With `COMP_WORDS="cli b"` and `COMP_CWORD="1"` it returns `([], "b")`. With `COMP_WORDS='cli "a b'` (unclosed quote) and `COMP_CWORD="1"` it returns `([], "a b")`.
4. **R4.** For `nc = NushellComplete(Command("x"), {}, "x", "_X_COMPLETE")`: `nc.format_completion(CompletionItem("a"))` returns `"plain,a"`; `nc.format_completion(CompletionItem("b", help="bee"))` returns `"plain,b\tbee"`; `nc.format_completion(CompletionItem("src", type="dir"))` returns `"dir,src"`; `nc.format_completion(CompletionItem("a", help=""))` returns `"plain,a"`; and `nc.format_completion(CompletionItem("k,v", help="h"))` returns `"plain,k,v\th"`.
5. **R5.** `nc.format_completion(CompletionItem("v", help="line1\nline2\tx\r\ny"))` returns `"plain,v\tline1 line2 x  y"`. Every `\r`, `\n` and `\t` in the help is replaced by exactly one space, and nothing is stripped or collapsed.
6. **R6.** With `cli = Group("cli", commands=[Command("a"), Command("b", help="bee")])`, `CliRunner().invoke(cli, env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "", "COMP_CWORD": "0"}).output` equals `"plain,a\nplain,b\tbee\n"`. With `COMP_WORDS="a b"` and `COMP_CWORD="1"`, the output equals `"plain,b\tbee\n"`.
7. **R7.** With `cli = Command("cli", params=[Option(["--f"], type=Path())])`, `CliRunner().invoke(cli, env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "cli --f ", "COMP_CWORD": "2"}).output` equals `"file,\n"`. With `COMP_WORDS="cli --f src/m"` and `COMP_CWORD="2"`, the output equals `"file,src/m\n"`.

## Public API

- `class NushellComplete(ShellComplete)`: Shell completion for Nushell. Class attribute `name: t.ClassVar[str] = "nu"` and a `source_template` holding the Nushell script. Registered under "nu" by default, so `get_completion_class("nu")` returns it. Not exported from the top-level `click` package, matching the other completion classes. Docstring carries `.. versionadded:: 8.6`. Importable from `click.shell_completion`.
- `def get_completion_args(self) -> tuple[list[str], str]`: Splits the `COMP_WORDS` environment variable with `split_arg_string` and reads the integer word index from `COMP_CWORD`. Returns `(words[1:cword], words[cword])`, using `""` as the incomplete value when `cword` is past the end of the list. This is the same behaviour as `BashComplete`/`ZshComplete`/`PowerShellComplete`. Importable from `click.shell_completion`.
- `def format_completion(self, item: CompletionItem[str]) -> str`: Returns `f"{item.type},{item.value}"` when `item.help` is falsy (None or empty). Otherwise returns `f"{item.type},{item.value}\t{help}"`, where `help` is `item.help` with every `\r`, `\n` and `\t` character replaced by a single space. The value is written verbatim. Importable from `click.shell_completion`.

## Examples

Completing the subcommands of a group through the `nu_complete` instruction.

```python
import click
from click.testing import CliRunner

@click.group()
def cli():
    pass

@cli.command()
def a():
    pass

@cli.command(help="bee")
def b():
    pass

result = CliRunner().invoke(
    cli,
    env={"_CLI_COMPLETE": "nu_complete", "COMP_WORDS": "cli ", "COMP_CWORD": "1"},
)
print(repr(result.output))
```

Expected output:

```text
'plain,a\nplain,b\tbee\n'
```

Formatting single completion items directly.

```python
from click import Command
from click.shell_completion import CompletionItem, NushellComplete

nc = NushellComplete(Command("x"), {}, "x", "_X_COMPLETE")
print(repr(nc.format_completion(CompletionItem("a"))))
print(repr(nc.format_completion(CompletionItem("b", help="two\nlines"))))
print(repr(nc.format_completion(CompletionItem("", type="file"))))
```

Expected output:

```text
'plain,a'
'plain,b\ttwo lines'
'file,'
```

Generating the Nushell script and checking that it is registered under `nu`.

```python
from click import Command, Group
from click.shell_completion import NushellComplete, get_completion_class
from click.testing import CliRunner

print(get_completion_class("nu") is NushellComplete)
cli = Group("cli", commands=[Command("a")])
result = CliRunner().invoke(cli, env={"_CLI_COMPLETE": "nu_source"})
print(result.exit_code, "nu_complete" in result.output, "$env.config.completions.external.completer" in result.output)
```

Expected output:

```text
True
0 True True
```

## Edge cases

- Empty COMP_WORDS (`""`) with COMP_CWORD `"0"`: args are `[]` and the incomplete value is `""`, so every top-level completion is listed (see R6).
- A trailing space in COMP_WORDS, i.e. COMP_CWORD equal to the number of split words: the incomplete value is `""` and is not an error.
- Unclosed quote in COMP_WORDS: handled by `split_arg_string` with no error (see R3).
- If COMP_WORDS or COMP_CWORD is missing, or COMP_CWORD is not an integer, the instruction `nu_complete` is not handled specially. It raises the same exception as `BashComplete` does in that situation (`KeyError` for a missing variable, `ValueError` for a non-integer COMP_CWORD).
- Help that is None or the empty string: no tab and no description are written (`type,value` only).
- Multi-line help or help containing tabs: each `\r`, `\n` and `\t` becomes one space, so every completion stays on exactly one line with at most one tab (see R5).
- A value containing a comma is written verbatim. The script splits a line at the first comma only, so `plain,k,v` means type `plain`, value `k,v`.
- Values containing tabs or newlines are written verbatim and are not escaped; Nushell's behaviour for such values is unspecified.
- No completions: `nu_complete` prints just `"\n"` (an empty join plus the trailing newline), the same as the other shells.
- An unknown instruction such as `_CLI_COMPLETE=nu_foo`, or an unknown shell such as `_CLI_COMPLETE=nushell_source`, still prints nothing and exits with code 1.
- `nu_source` output is written as bytes with LF line endings only, even on Windows, like the other shells' source output.
- The generated script only handles commands whose first span is the program name. For other commands it calls the external completer that was configured before the script was sourced, or returns null if there was none. If the response contains a `file` or `dir` item, it returns null so that Nushell's own path completion is used. Otherwise it returns records with `value` and, when present, `description`. This script behaviour is not checked offline beyond the substrings in R2.

## Out of scope

- No change to `BashComplete`, `ZshComplete`, `FishComplete` or `PowerShellComplete`, their source templates, or their output formats.
- No change to `ShellComplete`, `CompletionItem`, `add_completion_class`, `get_completion_class` (beyond the new `nu` entry), `shell_complete` or `split_arg_string`.
- `NushellComplete` is not exported from the top-level `click` package.
- No alias names such as `nushell`: only `nu` is registered.
- No escaping of tabs or newlines in completion values.
- No automatic installation into Nushell config files, and no detection of the Nushell version.
- No runtime tests that run a real Nushell binary; the script text is only checked for the substrings in R2.

## Compatibility

- The outputs of `bash_source`/`bash_complete`, `zsh_source`/`zsh_complete`, `fish_source`/`fish_complete` and `powershell_source`/`powershell_complete` stay byte-for-byte identical.
- `get_completion_class("bash"|"zsh"|"fish"|"powershell")` still returns the same classes, and unregistered names still return `None`.
- Calling `add_completion_class(MyCls, "nu")` still overrides the built-in `nu` entry, as registering under an existing name does today.
- Programs that do not set the completion environment variable behave exactly as before; the feature is opt-in via `_PROG_COMPLETE=nu_source` / `nu_complete`.
- The changelog gets a bullet under a new `## Version 8.6.0` / `Unreleased` section, and `docs/shell-completion.md` lists `nu` among the built-in shells (documentation only, no behaviour change).
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
