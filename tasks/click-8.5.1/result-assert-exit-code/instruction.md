# Result.assert_exit_code with a diagnostic failure message

Add a `Result.assert_exit_code(expected=0)` method to `click.testing.Result`. If `result.exit_code == expected`, it returns the same `Result` object so calls can be chained. Otherwise it raises `AssertionError` with the message `Expected exit code {expected}, got {exit_code}.\nOutput:\n{output}`, where `{output}` is `result.output`. If the invocation caught an exception that is not a `SystemExit`, that exception is set as the `AssertionError`'s `__cause__`.

## Motivation

Most Click test suites write `result = runner.invoke(cli); assert result.exit_code == 0`. When this fails, pytest shows only `assert 1 == 0`. The author then has to rerun the test with print statements to see the CLI's output or the traceback of the exception the runner swallowed. A built-in helper puts the captured output in the failure message and chains the original exception, so its traceback shows up in the test report. It also replaces the small wrapper that many projects copy into their own test helpers.

## Required behaviour

1. **R1.** For a command whose body is `click.echo("hi")`, `r = CliRunner().invoke(cli)` followed by `r.assert_exit_code()` raises nothing and returns `r` itself (`r.assert_exit_code() is r` is True). The same holds for `r.assert_exit_code(0)` and for the keyword form `r.assert_exit_code(expected=0)`.
2. **R2.** For a command whose body is `click.echo("hello")` followed by `ctx.exit(3)` (with `@click.pass_context`), `r.assert_exit_code(0)` raises `AssertionError` and `str(err)` is exactly `"Expected exit code 0, got 3.\nOutput:\nhello\n"`. In the same case, `r.assert_exit_code(3)` returns `r`.
3. **R3.** The `{output}` part of the message is `Result.output`, the mixed stdout and stderr stream in the order the text was written. For a command that runs `click.echo("out")`, then `click.echo("err", err=True)`, then `ctx.exit(1)`, `r.assert_exit_code()` raises `AssertionError` with message exactly `"Expected exit code 0, got 1.\nOutput:\nout\nerr\n"`.
4. **R4.** If the invocation caught a non-SystemExit exception, that exception is the AssertionError's `__cause__`. For a command that runs `click.echo("partial")` and then `raise ValueError("bad")`, invoked with the default `catch_exceptions=True`, `r.assert_exit_code(0)` raises `AssertionError` with message exactly `"Expected exit code 0, got 1.\nOutput:\npartial\n"`, and its `__cause__` is the very object `r.exception` (an instance of `ValueError` with `str()` equal to `"bad"`).
5. **R5.** If the exit came from a `SystemExit`, or no exception was recorded, `__cause__` is None. For a command that raises `click.ClickException("boom")`, `r.exit_code` is 1, `r.exception` is a `SystemExit`, and `r.assert_exit_code(0)` raises `AssertionError` with message exactly `"Expected exit code 0, got 1.\nOutput:\nError: boom\n"` and `__cause__` None. For a successful command, `r.assert_exit_code(5)` raises `AssertionError` with `__cause__` None.
6. **R6.** Only the exit code decides pass or fail; a recorded exception does not. For the `raise ValueError("bad")` command in R4, `r.assert_exit_code(1)` raises nothing and returns `r`.
7. **R7.** When the command printed nothing, the message still ends with the `Output:` line. For a command whose body is only `ctx.exit(2)`, `r.assert_exit_code()` raises `AssertionError` with message exactly `"Expected exit code 0, got 2.\nOutput:\n"`.

## Public API

- `def assert_exit_code(self, expected: int = 0) -> Result`: Check that `self.exit_code == expected`. On a match, return `self` (the same object, unchanged). On a mismatch, raise `AssertionError` with the message `"Expected exit code {expected}, got {exit_code}.\nOutput:\n{output}"`, where `{output}` is `self.output` exactly as the property returns it. If `self.exception` is not None and is not a `SystemExit` instance, the AssertionError is raised with `self.exception` as its `__cause__`; otherwise `__cause__` is None. Docstring uses `:param expected:` and `.. versionadded:: 8.6`. Importable from `click.testing`.

## Examples

On a successful run the method returns the Result, so it can be chained.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    click.echo("hi")

result = CliRunner().invoke(cli).assert_exit_code()
print(repr(result.output))
```

Expected output:

```text
'hi\n'
```

On a mismatch the message contains the expected code, the actual code and the captured output.

```python
import click
from click.testing import CliRunner

@click.command()
@click.pass_context
def cli(ctx):
    click.echo("hello")
    ctx.exit(3)

result = CliRunner().invoke(cli)
try:
    result.assert_exit_code(0)
except AssertionError as e:
    print(str(e))
    print(e.__cause__)
```

Expected output:

```text
Expected exit code 0, got 3.
Output:
hello

None
```

An exception the runner swallowed is chained as __cause__.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    click.echo("partial")
    raise ValueError("bad")

result = CliRunner().invoke(cli)
try:
    result.assert_exit_code()
except AssertionError as e:
    print(repr(str(e)))
    print(repr(e.__cause__))
    print(e.__cause__ is result.exception)
```

Expected output:

```text
'Expected exit code 0, got 1.\nOutput:\npartial\n'
ValueError('bad')
True
```

A ClickException exits through SystemExit, so nothing is chained.

```python
import click
from click.testing import CliRunner

@click.command()
def cli():
    raise click.ClickException("boom")

result = CliRunner().invoke(cli)
try:
    result.assert_exit_code()
except AssertionError as e:
    print(repr(str(e)))
    print(e.__cause__)
```

Expected output:

```text
'Expected exit code 0, got 1.\nOutput:\nError: boom\n'
None
```

## Edge cases

- Empty output: the message ends with `"Output:\n"` and nothing follows it (R7).
- Missing argument: `expected` defaults to 0, so `r.assert_exit_code()` behaves exactly like `r.assert_exit_code(0)`.
- Conflicting signals (an exception was recorded but the exit code matches): the call passes and returns `self` (R6). Only `exit_code` decides the result.
- `SystemExit` with a non-integer code such as `sys.exit("fatal")`: the existing runner behaviour sets `exit_code` to 1 and writes `fatal\n` to stdout. So `r.assert_exit_code()` raises with message `"Expected exit code 0, got 1.\nOutput:\nfatal\n"` and `__cause__` None.
- Invalid `expected` values: there is no type check and no extra exception. `expected` is compared to `exit_code` with `==` and inserted into the message with `str.format`. Behaviour for non-int values is otherwise unspecified and will not be tested.
- Output that contains replacement characters or ANSI codes is inserted exactly as `Result.output` returns it. It is not stripped, truncated or indented.
- The method never changes the Result: `exit_code`, `output`, `exception` and the other attributes are the same after the call, whether it passes or fails.
- With `catch_exceptions=False`, `invoke` itself re-raises the exception and no Result exists. This is existing behaviour and is not changed.

## Out of scope

- No other assertion helpers (e.g. on output content, stderr or the exception type) are added.
- `Result.output`, `Result.stdout`, `Result.stderr` and `Result.__repr__` do not change, and no new constructor parameters are added.
- `CliRunner.invoke` and its exit-code or exception capture logic do not change.
- The failure message is not truncated, colourised or reformatted, and it does not include the exception's repr or traceback text. The traceback is reachable only through `__cause__`.
- Nothing is added to the top-level `click` namespace. The method is reached through `click.testing.Result`.

## Compatibility

- Existing code that checks `result.exit_code == 0` directly works as before. The new method is opt-in.
- All existing `Result` attributes and properties (`runner`, `stdout_bytes`, `stderr_bytes`, `output_bytes`, `return_value`, `exit_code`, `exception`, `exc_info`, `output`, `stdout`, `stderr`) keep their current values and behaviour.
- `Result.__init__` keeps its current signature.
- `CliRunner.invoke` keeps setting `exit_code` and `exception` as today: SystemExit(None or 0) gives exit_code 0 and exception None; other exceptions give exit_code 1 when catch_exceptions is true.
- CHANGES.md gets an `Unreleased` 8.6.0 bullet using {meth}`Result.assert_exit_code`; the docs list the method under `click.testing.Result`.
- All existing behaviour not mentioned above must stay the same, and the existing test suite must keep passing.
