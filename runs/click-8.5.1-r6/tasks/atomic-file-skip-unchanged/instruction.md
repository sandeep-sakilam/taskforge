# Atomic File writes that leave unchanged files untouched

Add a `skip_unchanged: bool = False` keyword to `click.File` and `click.open_file`. It only works together with `atomic=True`. With the flag on, closing the atomic file compares the bytes of the finished temporary file with the bytes of the existing target file. If they are identical, the temporary file is deleted and the target is left alone, so it keeps its inode, mtime and permissions. If they differ, or the target does not exist, the temporary file replaces the target exactly as it does today. Passing `skip_unchanged=True` without `atomic=True` raises `ValueError('skip_unchanged requires atomic=True.')`.

## Motivation

Code generators and similar CLIs often rewrite output files whose content has not changed. With `atomic=True` the file is always replaced, so its mtime and inode change. That makes make, ninja, watchers and IDEs rebuild or reload for no reason. Issue #1378 asks for a way to keep unchanged outputs untouched. The existing atomic temp-file mechanism already holds the full new content before the target is replaced, so a byte comparison at close time is cheap and fits naturally.

## Required behaviour

1. **R1.** A command with `@click.argument('out', type=click.File('w', atomic=True, skip_unchanged=True))` that writes 'generated\n' is invoked via CliRunner on an existing file 'out.txt' that already contains exactly 'generated\n'. The result has exit_code 0, the file still contains 'generated\n', and `os.stat('out.txt')` gives the same `st_mtime_ns` and `st_ino` as before the invocation. No file whose name starts with '.__atomic-write' is left in the directory.
2. **R2.** The same command is invoked on an existing 'out.txt' whose bytes differ from the new content in any way: different text, a strict prefix such as 'generated' without the newline, a longer file, or the same characters encoded differently. The target is replaced as with plain `atomic=True`: afterwards it contains exactly the newly written bytes, and no '.__atomic-write*' file is left behind.
3. **R3.** When the target file does not exist, `File('w', atomic=True, skip_unchanged=True)` and `open_file(path, 'w', atomic=True, skip_unchanged=True)` create it on close with exactly the written content, just like `atomic=True` alone.
4. **R4.** `with click.open_file(path, 'wb', atomic=True, skip_unchanged=True) as f: f.write(b'\x00data')` on a file that already contains b'\x00data' leaves the file's `st_mtime_ns` and `st_ino` unchanged. Calling `.close()` directly instead of using `with` behaves the same, and a second `.close()` call does nothing and raises no error. The comparison is always on the raw bytes on disk, in text and binary mode alike.
5. **R5.** `click.File('w', skip_unchanged=True)` (atomic left False) raises `ValueError` with the exact message 'skip_unchanged requires atomic=True.' at construction time. `click.open_file(path, 'w', skip_unchanged=True)` raises the same `ValueError` with the same message when called, and `path` is neither created nor modified.
6. **R6.** When skip_unchanged is not passed, behaviour is the same as before for both File and open_file. `click.File('w', atomic=True).skip_unchanged` is False, so an atomic write of identical content still replaces the target, which gets a new inode on POSIX. `click.File('w', atomic=True, skip_unchanged=True).to_info_dict()` returns `{'param_type': 'File', 'name': 'filename', 'mode': 'w', 'encoding': None}`, which is unchanged and does not include the new flag.
7. **R7.** With `atomic=True, skip_unchanged=True`, the filename '-' still means stdout for write modes and no comparison is done. For example, `open_file('-', 'w', atomic=True, skip_unchanged=True)` returns the wrapped stdout stream just like `open_file('-', 'w', atomic=True)`. A lazy File (the default for 'w' mode) that is never written to creates and changes no file, as today.

## Public API

- `File.__init__(self, mode: str = 'r', encoding: str | None = None, errors: str | None = 'strict', lazy: bool | None = None, atomic: bool = False, skip_unchanged: bool = False) -> None`: New keyword `skip_unchanged`. When True (only allowed together with atomic=True), an atomically written file whose final bytes equal the existing target's bytes is not replaced. Raises ValueError('skip_unchanged requires atomic=True.') at construction if skip_unchanged is True and atomic is False. Docstring gets `.. versionchanged:: 8.6` noting the new parameter. Importable from `click`.
- `skip_unchanged: bool`: Instance attribute storing the value passed to the constructor. Defaults to False. Importable from `click`.
- `open_file(filename: str | os.PathLike[str], mode: str = 'r', encoding: str | None = None, errors: str | None = 'strict', lazy: bool = False, atomic: bool = False, skip_unchanged: bool = False) -> t.IO[t.Any]`: New keyword `skip_unchanged` with the same meaning as on File, applied when the returned file object is closed (including via a context manager). Works with lazy=True and lazy=False. Raises ValueError('skip_unchanged requires atomic=True.') when the function is called with skip_unchanged=True and atomic=False, before any file is opened or created. Docstring gets `:param skip_unchanged:` and `.. versionchanged:: 8.6`. Importable from `click`.

## Examples

Re-running a generator with identical output keeps the file's mtime and inode; changed output replaces it.

```python
import os

import click
from click.testing import CliRunner

@click.command()
@click.argument("out", type=click.File("w", atomic=True, skip_unchanged=True))
@click.option("--text", default="generated")
def gen(out, text):
    out.write(text + "\n")

runner = CliRunner()
with runner.isolated_filesystem():
    runner.invoke(gen, ["out.txt"])
    os.utime("out.txt", ns=(1_000_000_000, 1_000_000_000))
    before = os.stat("out.txt")
    result = runner.invoke(gen, ["out.txt"])
    after = os.stat("out.txt")
    print(result.exit_code, after.st_mtime_ns == before.st_mtime_ns, after.st_ino == before.st_ino)
    print(sorted(os.listdir(".")))
    runner.invoke(gen, ["out.txt", "--text", "changed"])
    with open("out.txt") as f:
        print(repr(f.read()), os.stat("out.txt").st_mtime_ns == before.st_mtime_ns)
```

Expected output:

```text
0 True True
['out.txt']
'changed\n' False
```

open_file with skip_unchanged in binary mode.

```python
import os
import tempfile

import click

d = tempfile.mkdtemp()
path = os.path.join(d, "data.bin")
with open(path, "wb") as f:
    f.write(b"\x00data")
os.utime(path, ns=(1_000_000_000, 1_000_000_000))
before = os.stat(path)
with click.open_file(path, "wb", atomic=True, skip_unchanged=True) as f:
    f.write(b"\x00data")
after = os.stat(path)
print(after.st_mtime_ns == before.st_mtime_ns, after.st_ino == before.st_ino, os.listdir(d))
```

Expected output:

```text
True True ['data.bin']
```

skip_unchanged without atomic is rejected.

```python
import click

for make in (
    lambda: click.File("w", skip_unchanged=True),
    lambda: click.open_file("never-created.txt", "w", skip_unchanged=True),
):
    try:
        make()
    except ValueError as e:
        print(e)
```

Expected output:

```text
skip_unchanged requires atomic=True.
skip_unchanged requires atomic=True.
```

## Edge cases

- Empty content: writing nothing to an existing empty file leaves it untouched (mtime and inode kept). Writing nothing to a non-empty file replaces it with an empty file.
- Missing target: the temporary file is moved into place, creating the target (same as atomic=True today).
- Target exists but cannot be read for comparison (any OSError while reading it): it is treated as changed and the normal replace runs, with whatever result replace gives today.
- Same length but different bytes: treated as changed and replaced.
- Text mode with a non-default encoding: the comparison uses the encoded bytes on disk, so identical characters in a different encoding count as changed.
- Invalid combination: skip_unchanged=True with atomic=False raises ValueError('skip_unchanged requires atomic=True.'), whatever the mode or filename (including '-'). For File this happens at construction; for open_file it happens at call time.
- Invalid modes with atomic=True (append 'a', exclusive 'x', read-only) keep raising the same ValueError messages as today. skip_unchanged does not add new mode handling.
- An exception raised inside a `with` block or command body does not change today's atomic close behaviour. With skip_unchanged=True the same compare-then-maybe-replace step runs on close.
- After an unchanged close, the temporary '.__atomic-write*' file is deleted, so it never stays in the directory.
- Permissions of an unchanged target are left exactly as they were.

## Out of scope

- No change to atomic writes when skip_unchanged is False, including the existing behaviour of replacing the target even when the with-block raised.
- No hashing, mtime or size heuristics: equality is decided only by comparing the full bytes.
- No support for skip_unchanged on non-atomic writes, append mode or exclusive-create mode.
- No changes to click.Path, to the File help or metavar output, or to File.to_info_dict / FileInfoDict.
- No new CLI-visible error messages; the ValueError is a programmer error raised at definition or call time.
- No changes to how '-' (stdin/stdout) is handled.

## Compatibility

- Default is skip_unchanged=False, so all existing calls to File(...) and open_file(...) behave exactly as before.
- Existing positional argument order for File.__init__ and open_file is kept; skip_unchanged is added as the last parameter.
- File('w', atomic=True) and open_file(..., atomic=True) still always replace the target on close, preserving the existing target's permission bits on the new file as today.
- File.to_info_dict() output is unchanged.
- Existing ValueError messages for atomic with 'a', 'x' or non-'w' modes are unchanged.
- click exports are unchanged: no new top-level names, only new keyword parameters and the File.skip_unchanged attribute.
- CHANGES.md gets a bullet under a new '## Version 8.6.0' / 'Unreleased' section, and docstrings use '.. versionchanged:: 8.6'.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
