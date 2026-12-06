# Seed the isolated filesystem with files

Add an optional `initial_files` keyword parameter to `CliRunner.isolated_filesystem()`. It maps relative file paths to contents. Before the context body runs, each file is created inside the new temporary directory, along with any missing parent directories. `str` contents are encoded with the runner's `charset` and written without newline translation. `bytes` contents are written as-is. All keys and values are checked before the temporary directory is created. An invalid mapping raises `ValueError` or `TypeError` with a fixed message, and nothing is created.

## Motivation

Tests that use `isolated_filesystem()` almost always start by writing input files by hand: making directories, opening files and picking an encoding. That setup is repeated in every test and easy to get subtly wrong, for example by relying on the platform's default encoding or newline translation. Passing a mapping of paths to contents makes the setup a single declarative argument. Rejecting absolute and escaping paths stops a test from writing outside the isolated directory by accident.

## Required behaviour

1. **R1.** Inside `with CliRunner().isolated_filesystem(initial_files={'cfg/app.toml': "name = 'demo'\n"}) as d:`, `os.path.isdir('cfg')` is True and `open('cfg/app.toml', 'rb').read() == b"name = 'demo'\n"` (the file is at `os.path.join(d, 'cfg', 'app.toml')` and contains no '\r', even on Windows); a nested key such as `'a/b/c/d.txt'` creates every missing parent directory.
2. **R2.** `str` values are encoded with the runner's charset and `bytes` values are written verbatim: with `CliRunner(charset='latin-1')` and `initial_files={'t.txt': 'é', 'b.bin': b'\x00\xff\r\n', 'empty.txt': ''}`, the files read in binary mode contain `b'\xe9'`, `b'\x00\xff\r\n'` and `b''` respectively; with the default `CliRunner()` the same `'t.txt'` contains `b'\xc3\xa9'`.
3. **R3.** A key that is an absolute path raises `ValueError` when the `with` block is entered, with the exact message `initial_files path '/etc/app.toml' is absolute; paths must be relative to the isolated directory.` for the key `'/etc/app.toml'` (the key is formatted with `repr()`). In that case no temporary directory is created (none appears under a given `temp_dir`), the current working directory is unchanged and the `with` body does not run.
4. **R4.** A key that, after collapsing '.' and 'name/..' components, points outside the isolated directory raises `ValueError` with the exact message `initial_files path '../outside.txt' escapes the isolated directory.` for the key `'../outside.txt'`. The same message (with the key's repr) is used for `'..'` and `'a/../../x.txt'`, while `'a/../b.txt'` is accepted and creates `b.txt` in the isolated directory.
5. **R5.** A key that does not name a file raises `ValueError` with the exact message `initial_files path 'cfg/' does not name a file.` for the key `'cfg/'`. This covers a key that ends with a path separator, the empty string `''` (message `initial_files path '' does not name a file.`) and keys that collapse to the directory itself, such as `'.'` or `'a/..'`.
6. **R6.** Two keys that resolve to the same file, or where one resolves to a parent directory of the other, raise `ValueError` with the exact message `initial_files paths 'cfg' and 'cfg/app.toml' conflict.`, where the first quoted key is the one that comes earlier in the mapping's iteration order. So `{'cfg': 'x', 'cfg/app.toml': 'y'}` gives that message, and `{'a.txt': '1', './a.txt': '2'}` gives `initial_files paths 'a.txt' and './a.txt' conflict.`
7. **R7.** A non-`str` key raises `TypeError` with the exact message `initial_files keys must be str, not 'int'.` for the key `1`, and a value that is neither `str` nor `bytes` raises `TypeError` with the exact message `initial_files values must be str or bytes, not 'int'.` for the value `5` (the type name is formatted with `repr()`). As with R3, nothing is created and the working directory is unchanged.
8. **R8.** Without `initial_files`, or with `initial_files=None` or `initial_files={}`, the method behaves exactly as before: it emits the same DeprecationWarning, yields an empty new temporary directory and removes it on exit when `temp_dir` is None. Seeded files are removed with the directory on exit when `temp_dir` is None, and are kept on disk when `temp_dir` is given.

## Public API

- `CliRunner.isolated_filesystem(self, temp_dir: str | os.PathLike[str] | None = None, initial_files: cabc.Mapping[str, str | bytes] | None = None) -> cabc.Generator[str]`: New optional parameter `initial_files`. It maps relative paths (using '/' as the separator on every platform; '\\' is also accepted on Windows) to file contents. Each entry is written inside the isolated directory before the `with` body runs, and missing parent directories are created. `str` values are encoded with `CliRunner.charset` and written with no newline translation, so the bytes on disk are exactly `value.encode(runner.charset)`. `bytes` values are written exactly as given. `None` (the default) and an empty mapping create no files. The method is still a context manager that yields the temporary directory path as a `str`, and it still emits its existing DeprecationWarning. The docstring gets a `:param initial_files:` entry and a `.. versionchanged:: 8.6` note saying `Added the initial_files parameter.` Importable from `click.testing`.

## Examples

Seed a config file and read it through a command that takes a relative path.

```python
import warnings

import click
from click.testing import CliRunner

@click.command()
@click.argument("path", type=click.File("r"))
def show(path):
    click.echo(path.read(), nl=False)

runner = CliRunner()
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    with runner.isolated_filesystem(
        initial_files={"cfg/app.toml": "name = 'demo'\n", "data.bin": b"\x00\x01"}
    ):
        result = runner.invoke(show, ["cfg/app.toml"])
        print(repr(result.output))
        with open("data.bin", "rb") as f:
            print(f.read())
```

Expected output:

```text
"name = 'demo'\n"
b'\x00\x01'
```

str contents use the runner's charset.

```python
import warnings

from click.testing import CliRunner

runner = CliRunner(charset="latin-1")
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    with runner.isolated_filesystem(initial_files={"t.txt": "\u00e9"}):
        with open("t.txt", "rb") as f:
            print(f.read())
```

Expected output:

```text
b'\xe9'
```

Absolute and escaping paths are rejected before anything is created.

```python
import os
import warnings

from click.testing import CliRunner

runner = CliRunner()
cwd = os.getcwd()
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    for files in ({"/etc/app.toml": "x"}, {"../outside.txt": "x"}, {"cfg": "x", "cfg/app.toml": "y"}):
        try:
            with runner.isolated_filesystem(initial_files=files):
                print("not reached")
        except ValueError as e:
            print(e)
print(os.getcwd() == cwd)
```

Expected output:

```text
initial_files path '/etc/app.toml' is absolute; paths must be relative to the isolated directory.
initial_files path '../outside.txt' escapes the isolated directory.
initial_files paths 'cfg' and 'cfg/app.toml' conflict.
True
```

## Edge cases

- `initial_files=None` and `initial_files={}` behave the same as leaving the argument out: no files are created.
- Empty contents (`''` or `b''`) create an empty file.
- The whole mapping is checked before anything is created. Entries are checked in iteration order, and each entry is checked in this order: key type, value type, absolute path (R3), escaping path (R4), does not name a file (R5), conflict with an earlier key (R6). The first failure is raised.
- The DeprecationWarning ('isolated_filesystem' is deprecated ...) is still emitted on every call, before any ValueError or TypeError. Because the project's pytest configuration turns warnings into errors, callers must filter that warning.
- Paths are absolute when they start with '/'. On Windows, paths that start with '\\' or have a drive (such as 'C:\\x' or 'C:x') are also absolute. On POSIX a backslash is an ordinary filename character.
- `'./a.txt'` and `'a//b.txt'` are accepted and normalised to `'a.txt'` and `'a/b.txt'`.
- If a `str` value cannot be encoded with the runner's charset (for example '€' with `charset='ascii'`), the `UnicodeEncodeError` propagates when the block is entered. The working directory is restored first, and the temporary directory is removed if `temp_dir` is None.
- Any `cabc.Mapping` is accepted (dict, MappingProxyType and so on), and the mapping is never modified.
- The yielded value is still the temporary directory path as a `str`, and the working directory is that directory while the body runs.

## Out of scope

- Creating empty directories without files, setting file permissions or modes, creating symlinks, or accepting `os.PathLike` keys.
- Adding `initial_files` to `CliRunner.invoke()`, `CliRunner.isolation()` or the `CliRunner` constructor.
- Removing or changing the deprecation of `isolated_filesystem()` or its warning text.
- Making `isolated_filesystem()` thread-safe or changing how it uses `os.chdir`.
- Checking file contents (for example TOML syntax). Contents are written opaquely.
- No new top-level `click` exports and no changes to `click/__init__.py`.

## Compatibility

- Existing positional and keyword calls `isolated_filesystem()`, `isolated_filesystem(tmp_path)` and `isolated_filesystem(temp_dir=tmp_path)` behave exactly as before. `initial_files` is the second parameter and defaults to None.
- The DeprecationWarning message, category and stacklevel are unchanged.
- When `temp_dir` is None the temporary directory is still removed on exit (OSError during removal is ignored), and when `temp_dir` is given it is still kept. The original working directory is always restored.
- `CliRunner.charset` keeps its default of 'utf-8'. Its use for stdin and stdout is unchanged.
- A CHANGES.md bullet is added under a new `## Version 8.6.0` / `Unreleased` section mentioning {meth}`CliRunner.isolated_filesystem`; no other public API changes.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
