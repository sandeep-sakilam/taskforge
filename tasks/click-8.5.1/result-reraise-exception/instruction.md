# Re-raise the exception captured by CliRunner

Add `Result.reraise_exception()` to `click.testing.Result`. If the invoked command raised an exception that `CliRunner.invoke` caught (any exception other than `SystemExit`), calling the method raises that same exception object again, with the original traceback attached. If there was no exception, or the exception is a `SystemExit`, the method does nothing and returns `None`, so it is safe to call after every invoke.

## Motivation

When `catch_exceptions=True` (the default), a crashing command only shows up as `result.exit_code == 1`. pytest then reports an exit-code mismatch, not the real error. Test authors work around this with `if result.exception: raise result.exception`, but that drops the original traceback when the exc_info tuple is not used, and it wrongly re-raises `SystemExit` for normal non-zero exits. A single built-in call that re-raises the real exception with its traceback, and ignores clean or `SystemExit` exits, makes test failures readable.

## Required behaviour

1. **R1.** For `@click.command() def cli(): raise ValueError("boom")` and `result = CliRunner().invoke(cli)`, `result.exit_code` is 1 and `result.reraise_exception()` raises `ValueError` whose `str()` is `boom` and which is the same object as `result.exception` (`raised is result.exception` is True).
2. **R2.** The exception raised by `reraise_exception()` keeps the original traceback: walking its `__traceback__` (for example with `traceback.extract_tb`) finds a frame whose function name is the command callback's name (`cli` in R1), and the last extracted frame is the frame where the exception was originally raised.
3. **R3.** If the command finishes normally (e.g. `@click.command() def cli(): click.echo("hi")`, so `result.exception is None` and `result.exit_code == 0`), `result.reraise_exception()` returns `None` and raises nothing. This also holds when `result.exc_info` is set but `result.exception` is None, as for an exit with code 0 (e.g. `ctx.exit(0)`).
4. **R4.** If the captured exception is a `SystemExit` (e.g. a command calling `ctx.exit(3)` gives `result.exit_code == 3` and `isinstance(result.exception, SystemExit)`, or a command raising `click.ClickException("bad")` in standalone mode gives exit code 1 and stderr `Error: bad\n`), `result.reraise_exception()` returns `None` and raises nothing.
5. **R5.** With `standalone_mode=False` passed through invoke (`runner.invoke(cli, standalone_mode=False)`), a command raising `click.ClickException("bad")` leaves a captured `ClickException` in `result.exception`, and `result.reraise_exception()` raises that same `ClickException` instance.
6. **R6.** Calling `reraise_exception()` does not change the Result: after one or more calls, `exception`, `exc_info`, `exit_code`, `return_value`, `output`, `stdout` and `stderr` are unchanged, and each further call raises the same exception object again (R1 case) or again returns `None` (R3/R4 cases).
7. **R7.** For a manually constructed `Result(runner, b"", b"", b"", None, 1, RuntimeError("x"))` (no `exc_info`), `reraise_exception()` raises that same `RuntimeError` instance. For one constructed with `exception=None`, it returns `None`.

## Public API

- `def reraise_exception(self) -> None`: Re-raise the exception captured during invoke if there is one and it is not a SystemExit. The raised object is `self.exception` itself (identity preserved). The traceback stored in `self.exc_info` is attached when available; otherwise the exception is raised as it is. It does nothing and returns None when `self.exception` is None or is an instance of SystemExit (including subclasses). It never changes any attribute of the Result. The docstring carries `.. versionadded:: 8.6`. Importable from `click.testing`.

## Examples

Re-raise a crash that CliRunner caught; identity and the original traceback are kept.

```python
import traceback

import click
from click.testing import CliRunner

@click.command()
def cli():
    raise ValueError("boom")

result = CliRunner().invoke(cli)
print(result.exit_code)
try:
    result.reraise_exception()
except ValueError as e:
    print(repr(e), e is result.exception)
    print(traceback.extract_tb(e.__traceback__)[-1].name)
```

Expected output:

```text
1
ValueError('boom') True
cli
```

No-op for a successful run and for SystemExit exits.

```python
import click
from click.testing import CliRunner

@click.command()
def ok():
    click.echo("hi")

@click.command()
@click.pass_context
def quits(ctx):
    ctx.exit(3)

@click.command()
def fails():
    raise click.ClickException("bad")

runner = CliRunner()
r1 = runner.invoke(ok)
print(r1.output, end="")
print(r1.reraise_exception())
r2 = runner.invoke(quits)
print(r2.exit_code, type(r2.exception).__name__, r2.reraise_exception())
r3 = runner.invoke(fails)
print(r3.exit_code, repr(r3.stderr), r3.reraise_exception())
```

Expected output:

```text
hi
None
3 SystemExit None
1 'Error: bad\n' None
```

With standalone_mode=False the ClickException itself is captured and re-raised.

```python
import click
from click.testing import CliRunner

@click.command()
def fails():
    raise click.ClickException("bad")

result = CliRunner().invoke(fails, standalone_mode=False)
try:
    result.reraise_exception()
except click.ClickException as e:
    print(type(e).__name__, e.message, e is result.exception)
```

Expected output:

```text
ClickException bad True
```

## Edge cases

- Empty or missing exception: if `result.exception is None`, the method returns None. Whether `exc_info` is set does not matter (it is set for SystemExit with code 0 or None).
- SystemExit and its subclasses: always a no-op, whatever the exit code (0, non-zero int, or a non-int code such as a string).
- Missing traceback: if `exc_info` is None but `exception` is set to something that is not a SystemExit, the exception object is raised as it is, with whatever `__traceback__` it already has.
- Conflicting data: the decision to raise is based only on `self.exception`. When `exc_info` is present, its traceback is attached to `self.exception` before raising.
- A non-Exception BaseException other than SystemExit stored in `exception` (only possible with a manually built Result) is re-raised like any other exception.
- With `catch_exceptions=False`, invoke itself propagates the exception, so no Result exists. This method does not change that behaviour.
- The method takes no arguments. Calling it with arguments is a normal Python TypeError.

## Out of scope

- No change to how `CliRunner.invoke` catches exceptions or sets `exit_code`, `exception` or `exc_info`.
- No new `CliRunner` or `invoke` parameter (e.g. no auto-reraise option).
- No re-raising of SystemExit, and no conversion of non-zero exit codes into exceptions.
- No changes to `Result.__repr__`, `output`, `stdout` or `stderr`.
- No export from the top-level `click` package; the method is reached through `click.testing.Result`.
- No exception wrapping or chaining: the original exception object is raised, not a new one.

## Compatibility

- Default `CliRunner.invoke` behaviour is unchanged: exceptions are still caught when `catch_exceptions=True`, and `exit_code` is 1 for caught non-SystemExit exceptions.
- The `Result.__init__` signature and its attributes (`runner`, `stdout_bytes`, `stderr_bytes`, `output_bytes`, `return_value`, `exit_code`, `exception`, `exc_info`) are unchanged.
- `repr(result)` still prints `<Result okay>` or `<Result {exception!r}>`.
- Existing tests that inspect `result.exception` or `result.exc_info` directly keep working.
- The change is additive: a CHANGES.md bullet goes under an Unreleased section, and the method is documented with `.. versionadded:: 8.6`.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
