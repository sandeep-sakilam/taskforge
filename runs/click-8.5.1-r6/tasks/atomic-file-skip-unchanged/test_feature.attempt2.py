import contextlib
import os
import re
import stat

import pytest

import click

OLD_NS = 1_000_000_000


@contextlib.contextmanager
def _cwd(path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def _make_gen(**file_kwargs):
    @click.command()
    @click.argument("out", type=click.File(**file_kwargs))
    @click.option("--text", default="generated")
    def gen(out, text):
        out.write(text + "\n")

    return gen


def _gen_skip():
    return _make_gen(mode="w", atomic=True, skip_unchanged=True)


def _no_tmp_files(directory="."):
    return [n for n in os.listdir(directory) if n.startswith(".__atomic-write")] == []


def _prepare(path, data):
    with open(path, "wb") as f:
        f.write(data)
    os.utime(path, ns=(OLD_NS, OLD_NS))
    return os.stat(path)


def _assert_untouched(path, before):
    after = os.stat(path)
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_ino == before.st_ino


def _assert_replaced(path, before):
    after = os.stat(path)
    assert after.st_ino != before.st_ino


def test_identical_content_keeps_file(runner, tmp_path):
    """Requirements: R1. Identical output leaves mtime and inode alone."""
    gen = _gen_skip()
    with _cwd(tmp_path):
        before = _prepare("out.txt", b"generated\n")
        result = runner.invoke(gen, ["out.txt"])
        assert result.exception is None
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == b"generated\n"
        _assert_untouched("out.txt", before)
        assert _no_tmp_files()
        assert sorted(os.listdir(".")) == ["out.txt"]


def test_spec_example_rerun_then_change(runner, tmp_path):
    """Requirements: R1, R2. The spec example: rerun keeps, change replaces."""
    gen = _gen_skip()
    with _cwd(tmp_path):
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        os.utime("out.txt", ns=(OLD_NS, OLD_NS))
        before = os.stat("out.txt")
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        _assert_untouched("out.txt", before)
        assert sorted(os.listdir(".")) == ["out.txt"]
        result = runner.invoke(gen, ["out.txt", "--text", "changed"])
        assert result.exit_code == 0
        with open("out.txt") as f:
            assert f.read() == "changed\n"
        assert os.stat("out.txt").st_mtime_ns != before.st_mtime_ns
        assert sorted(os.listdir(".")) == ["out.txt"]


def test_identical_content_keeps_permissions(runner, tmp_path):
    """Requirements: R1. Permissions of an unchanged target stay as they were."""
    gen = _gen_skip()
    with _cwd(tmp_path):
        _prepare("out.txt", b"generated\n")
        os.chmod("out.txt", 0o640)
        before = os.stat("out.txt")
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        _assert_untouched("out.txt", before)
        assert stat.S_IMODE(os.stat("out.txt").st_mode) == 0o640
        assert _no_tmp_files()


def test_identical_binary_file_type_keeps_file(runner, tmp_path):
    """Requirements: R1, R4. Binary File type with identical bytes keeps target."""

    @click.command()
    @click.argument("out", type=click.File("wb", atomic=True, skip_unchanged=True))
    def gen(out):
        out.write(b"\x00data\xff")

    with _cwd(tmp_path):
        before = _prepare("out.bin", b"\x00data\xff")
        result = runner.invoke(gen, ["out.bin"])
        assert result.exit_code == 0
        _assert_untouched("out.bin", before)
        assert _no_tmp_files()


@pytest.mark.parametrize(
    "old",
    [
        b"other\n",
        b"generated",
        b"generated\nmore\n",
        b"generateD\n",
        b"",
    ],
)
def test_different_content_replaces(runner, tmp_path, old):
    """Requirements: R2. Different, prefix, longer, same-length or empty targets
    are replaced."""
    gen = _gen_skip()
    with _cwd(tmp_path):
        before = _prepare("out.txt", old)
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == b"generated\n"
        assert os.stat("out.txt").st_mtime_ns != before.st_mtime_ns
        _assert_replaced("out.txt", before)
        assert _no_tmp_files()
        assert sorted(os.listdir(".")) == ["out.txt"]


def test_different_encoding_counts_as_changed(runner, tmp_path):
    """Requirements: R2, R4. Same characters in another encoding are changed."""

    @click.command()
    @click.argument(
        "out",
        type=click.File("w", encoding="utf-8", atomic=True, skip_unchanged=True),
    )
    def gen(out):
        out.write("g\u00e9n\u00e9r\u00e9\n")

    with _cwd(tmp_path):
        before = _prepare("out.txt", "g\u00e9n\u00e9r\u00e9\n".encode("latin-1"))
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == "g\u00e9n\u00e9r\u00e9\n".encode()
        _assert_replaced("out.txt", before)
        assert _no_tmp_files()


def test_same_encoding_non_default_unchanged(runner, tmp_path):
    """Requirements: R1, R4. Identical encoded bytes in a non-default encoding are
    unchanged."""

    @click.command()
    @click.argument(
        "out",
        type=click.File("w", encoding="latin-1", atomic=True, skip_unchanged=True),
    )
    def gen(out):
        out.write("g\u00e9n\u00e9r\u00e9\n")

    with _cwd(tmp_path):
        before = _prepare("out.txt", "g\u00e9n\u00e9r\u00e9\n".encode("latin-1"))
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        _assert_untouched("out.txt", before)
        assert _no_tmp_files()


def test_changed_content_preserves_permissions(runner, tmp_path):
    """Requirements: R2. Replacing keeps the permission bits like atomic=True."""
    gen = _gen_skip()
    with _cwd(tmp_path):
        _prepare("out.txt", b"old\n")
        os.chmod("out.txt", 0o640)
        before = os.stat("out.txt")
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == b"generated\n"
        _assert_replaced("out.txt", before)
        assert stat.S_IMODE(os.stat("out.txt").st_mode) == 0o640


def test_missing_target_created_by_file_type(runner, tmp_path):
    """Requirements: R3. File type creates a missing target on close."""
    gen = _gen_skip()
    with _cwd(tmp_path):
        result = runner.invoke(gen, ["out.txt", "--text", "fresh"])
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == b"fresh\n"
        assert sorted(os.listdir(".")) == ["out.txt"]


@pytest.mark.parametrize("lazy", [False, True])
def test_missing_target_created_by_open_file(tmp_path, lazy):
    """Requirements: R3. open_file creates a missing target on close."""
    path = tmp_path / "new.txt"
    with click.open_file(
        str(path), "w", lazy=lazy, atomic=True, skip_unchanged=True
    ) as f:
        f.write("hello\nworld")
    assert path.read_bytes() == b"hello\nworld"
    assert os.listdir(tmp_path) == ["new.txt"]


def test_missing_target_empty_content_created(tmp_path):
    """Requirements: R3. Writing nothing to a missing target creates an empty
    file."""
    path = tmp_path / "empty.txt"
    f = click.open_file(str(path), "w", atomic=True, skip_unchanged=True)
    f.close()
    assert path.exists()
    assert path.read_bytes() == b""
    assert os.listdir(tmp_path) == ["empty.txt"]


def test_open_file_binary_unchanged_with_block(tmp_path):
    """Requirements: R4. Binary open_file with identical bytes keeps target."""
    path = tmp_path / "data.bin"
    before = _prepare(path, b"\x00data")
    with click.open_file(str(path), "wb", atomic=True, skip_unchanged=True) as f:
        f.write(b"\x00data")
    _assert_untouched(path, before)
    assert path.read_bytes() == b"\x00data"
    assert os.listdir(tmp_path) == ["data.bin"]


def test_open_file_binary_unchanged_explicit_close_twice(tmp_path):
    """Requirements: R4. Explicit close behaves the same; second close is a no-op."""
    path = tmp_path / "data.bin"
    before = _prepare(path, b"\x00data")
    f = click.open_file(str(path), "wb", atomic=True, skip_unchanged=True)
    f.write(b"\x00data")
    f.close()
    _assert_untouched(path, before)
    assert os.listdir(tmp_path) == ["data.bin"]
    f.close()
    _assert_untouched(path, before)
    assert os.listdir(tmp_path) == ["data.bin"]


def test_open_file_binary_changed_explicit_close_twice(tmp_path):
    """Requirements: R4, R2. Changed bytes replace on first close; second close
    does nothing."""
    path = tmp_path / "data.bin"
    before = _prepare(path, b"\x00datb")
    f = click.open_file(str(path), "wb", atomic=True, skip_unchanged=True)
    f.write(b"\x00data")
    f.close()
    assert path.read_bytes() == b"\x00data"
    _assert_replaced(path, before)
    mid = os.stat(path)
    f.close()
    assert os.stat(path).st_ino == mid.st_ino
    assert path.read_bytes() == b"\x00data"
    assert os.listdir(tmp_path) == ["data.bin"]


def test_open_file_text_unchanged_lazy(tmp_path):
    """Requirements: R4. Text mode, lazy open_file compares bytes on disk."""
    path = tmp_path / "t.txt"
    before = _prepare(path, b"line1\nline2\n")
    with click.open_file(
        str(path), "w", lazy=True, atomic=True, skip_unchanged=True
    ) as f:
        f.write("line1\n")
        f.write("line2\n")
    _assert_untouched(path, before)
    assert os.listdir(tmp_path) == ["t.txt"]


def test_open_file_empty_content(tmp_path):
    """Requirements: R4, R2. Empty to empty is kept; empty to non-empty
    replaces."""
    empty = tmp_path / "empty.txt"
    before = _prepare(empty, b"")
    click.open_file(str(empty), "w", atomic=True, skip_unchanged=True).close()
    _assert_untouched(empty, before)

    full = tmp_path / "full.txt"
    before_full = _prepare(full, b"content")
    click.open_file(str(full), "w", atomic=True, skip_unchanged=True).close()
    assert full.read_bytes() == b""
    _assert_replaced(full, before_full)
    assert sorted(os.listdir(tmp_path)) == ["empty.txt", "full.txt"]


def test_exception_in_with_block_compares(tmp_path):
    """Requirements: R4, R2. An exception inside the with block still runs the
    compare-then-maybe-replace step."""
    same = tmp_path / "same.txt"
    before_same = _prepare(same, b"abc")
    with pytest.raises(RuntimeError):
        with click.open_file(str(same), "w", atomic=True, skip_unchanged=True) as f:
            f.write("abc")
            raise RuntimeError("boom")
    _assert_untouched(same, before_same)

    diff = tmp_path / "diff.txt"
    before_diff = _prepare(diff, b"old")
    with pytest.raises(RuntimeError):
        with click.open_file(str(diff), "w", atomic=True, skip_unchanged=True) as f:
            f.write("new")
            raise RuntimeError("boom")
    assert diff.read_bytes() == b"new"
    _assert_replaced(diff, before_diff)
    assert sorted(os.listdir(tmp_path)) == ["diff.txt", "same.txt"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mode": "w"},
        {"mode": "wb"},
        {"mode": "r"},
        {"mode": "w", "lazy": True},
        {"mode": "w", "lazy": False, "atomic": False},
    ],
)
def test_file_without_atomic_raises(kwargs):
    """Requirements: R5. File rejects skip_unchanged without atomic at
    construction."""
    with pytest.raises(ValueError) as exc_info:
        click.File(skip_unchanged=True, **kwargs)
    assert str(exc_info.value) == "skip_unchanged requires atomic=True."


@pytest.mark.parametrize("lazy", [False, True])
@pytest.mark.parametrize("mode", ["w", "wb", "r"])
def test_open_file_without_atomic_raises_missing(tmp_path, lazy, mode):
    """Requirements: R5. open_file rejects skip_unchanged without atomic and
    creates nothing."""
    path = tmp_path / "never-created.txt"
    with pytest.raises(ValueError) as exc_info:
        click.open_file(str(path), mode, lazy=lazy, skip_unchanged=True)
    assert str(exc_info.value) == "skip_unchanged requires atomic=True."
    assert not path.exists()
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize("lazy", [False, True])
def test_open_file_without_atomic_existing_not_modified(tmp_path, lazy):
    """Requirements: R5. open_file raises before touching an existing file."""
    path = tmp_path / "existing.txt"
    before = _prepare(path, b"keep me")
    with pytest.raises(
        ValueError, match=re.escape("skip_unchanged requires atomic=True.")
    ):
        click.open_file(str(path), "w", lazy=lazy, atomic=False, skip_unchanged=True)
    assert path.read_bytes() == b"keep me"
    _assert_untouched(path, before)
    assert os.listdir(tmp_path) == ["existing.txt"]


@pytest.mark.parametrize("lazy", [False, True])
@pytest.mark.parametrize("mode", ["w", "r"])
def test_without_atomic_dash_raises(lazy, mode):
    """Requirements: R5. The invalid combination is rejected even for '-'."""
    with pytest.raises(ValueError) as exc_info:
        click.open_file("-", mode, lazy=lazy, skip_unchanged=True)
    assert str(exc_info.value) == "skip_unchanged requires atomic=True."


def test_spec_example_value_errors(tmp_path):
    """Requirements: R5. Both spec example calls print the same message."""
    messages = []
    with _cwd(tmp_path):
        for make in (
            lambda: click.File("w", skip_unchanged=True),
            lambda: click.open_file("never-created.txt", "w", skip_unchanged=True),
        ):
            try:
                make()
            except ValueError as e:
                messages.append(str(e))
    assert messages == ["skip_unchanged requires atomic=True."] * 2
    assert os.listdir(tmp_path) == []


def test_skip_unchanged_attribute():
    """Requirements: R6. skip_unchanged attribute defaults to False and stores
    the value."""
    assert click.File("w", atomic=True).skip_unchanged is False
    assert click.File().skip_unchanged is False
    assert click.File("w", atomic=True, skip_unchanged=True).skip_unchanged is True
    assert click.File("w", atomic=True, skip_unchanged=False).skip_unchanged is False


def test_info_dict_unchanged():
    """Requirements: R6. to_info_dict does not include the new flag."""
    expected = {
        "param_type": "File",
        "name": "filename",
        "mode": "w",
        "encoding": None,
    }
    assert click.File("w", atomic=True, skip_unchanged=True).to_info_dict() == expected
    assert click.File("w", atomic=True).to_info_dict() == expected


def test_positional_order_kept(tmp_path):
    """Requirements: R6. skip_unchanged is the last parameter; positional order
    unchanged."""
    ft = click.File("w", "utf-8", "strict", False, True, True)
    assert ft.mode == "w"
    assert ft.encoding == "utf-8"
    assert ft.errors == "strict"
    assert ft.lazy is False
    assert ft.atomic is True
    assert ft.skip_unchanged is True

    path = tmp_path / "p.txt"
    before = _prepare(path, b"x")
    f = click.open_file(str(path), "w", None, "strict", False, True, True)
    f.write("x")
    f.close()
    _assert_untouched(path, before)


def test_default_atomic_still_replaces_identical(runner, tmp_path):
    """Requirements: R6. Without skip_unchanged an identical atomic write still
    replaces the target."""
    first = tmp_path / "first"
    first.mkdir()
    gen = _make_gen(mode="w", atomic=True)
    with _cwd(first):
        before = _prepare("out.txt", b"generated\n")
        result = runner.invoke(gen, ["out.txt"])
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == b"generated\n"
        _assert_replaced("out.txt", before)
        assert os.stat("out.txt").st_mtime_ns != OLD_NS
        assert sorted(os.listdir(".")) == ["out.txt"]

    second = tmp_path / "second"
    second.mkdir()
    gen_skip = _gen_skip()
    with _cwd(second):
        before = _prepare("out.txt", b"generated\n")
        result = runner.invoke(gen_skip, ["out.txt"])
        assert result.exit_code == 0
        _assert_untouched("out.txt", before)


@pytest.mark.parametrize("lazy", [False, True])
def test_default_open_file_atomic_still_replaces_identical(tmp_path, lazy):
    """Requirements: R6. open_file atomic without skip_unchanged and with
    skip_unchanged=False always replaces."""
    a = tmp_path / "a.bin"
    before_a = _prepare(a, b"same")
    with click.open_file(str(a), "wb", lazy=lazy, atomic=True) as f:
        f.write(b"same")
    _assert_replaced(a, before_a)

    b = tmp_path / "b.bin"
    before_b = _prepare(b, b"same")
    with click.open_file(
        str(b), "wb", lazy=lazy, atomic=True, skip_unchanged=False
    ) as f:
        f.write(b"same")
    _assert_replaced(b, before_b)

    c = tmp_path / "c.bin"
    before_c = _prepare(c, b"same")
    with click.open_file(
        str(c), "wb", lazy=lazy, atomic=True, skip_unchanged=True
    ) as f:
        f.write(b"same")
    _assert_untouched(c, before_c)
    assert sorted(os.listdir(tmp_path)) == ["a.bin", "b.bin", "c.bin"]


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        (
            "a",
            "Appending to an existing file is not supported, because that"
            " would involve an expensive `copy`-operation to a temporary"
            " file. Open the file in normal `w`-mode and copy explicitly"
            " if that's what you're after.",
        ),
        ("x", "Use the `overwrite`-parameter instead."),
        ("r", "Atomic writes only make sense with `w`-mode."),
    ],
)
def test_invalid_atomic_modes_keep_messages(tmp_path, mode, message):
    """Requirements: R6. Invalid atomic modes keep their existing errors with
    skip_unchanged."""
    path = tmp_path / "m.txt"
    path.write_text("content")
    with pytest.raises(ValueError) as exc_info:
        click.open_file(str(path), mode, atomic=True, skip_unchanged=True)
    assert str(exc_info.value) == message
    assert path.read_text() == "content"


@pytest.mark.parametrize("lazy", [False, True])
def test_dash_is_stdout_with_open_file(runner, tmp_path, lazy):
    """Requirements: R7. '-' still means stdout with atomic and skip_unchanged."""

    @click.command()
    def cli():
        f = click.open_file("-", "w", lazy=lazy, atomic=True, skip_unchanged=True)
        with f:
            f.write("to stdout\n")
        click.echo("after")

    with _cwd(tmp_path):
        result = runner.invoke(cli)
        assert result.exception is None
        assert result.output == "to stdout\nafter\n"
        assert os.listdir(".") == []


def test_dash_same_as_atomic_only(runner, tmp_path):
    """Requirements: R7. open_file('-') with skip_unchanged returns the same kind
    of wrapped stdout as atomic alone."""

    @click.command()
    def cli():
        a = click.open_file("-", "w", atomic=True)
        b = click.open_file("-", "w", atomic=True, skip_unchanged=True)
        click.echo(type(a) is type(b))
        with b:
            b.write("x")
        click.echo(b.closed)
        click.echo("ok")

    with _cwd(tmp_path):
        result = runner.invoke(cli)
        assert result.exception is None
        assert result.output == "True\nxFalse\nok\n"
        assert os.listdir(".") == []


@pytest.mark.parametrize("lazy", [None, False, True])
def test_dash_is_stdout_with_file_type(runner, tmp_path, lazy):
    """Requirements: R7. File type with '-' still writes to stdout."""

    @click.command()
    @click.argument(
        "out", type=click.File("w", lazy=lazy, atomic=True, skip_unchanged=True)
    )
    def cli(out):
        out.write("hello\n")

    with _cwd(tmp_path):
        result = runner.invoke(cli, ["-"])
        assert result.exception is None
        assert result.output == "hello\n"
        assert os.listdir(".") == []


def test_dash_binary_with_file_type(runner):
    """Requirements: R7. Binary File type with '-' writes to stdout."""

    @click.command()
    @click.argument("out", type=click.File("wb", atomic=True, skip_unchanged=True))
    def cli(out):
        out.write(b"bytes\n")

    result = runner.invoke(cli, ["-"])
    assert result.exception is None
    assert result.stdout_bytes == b"bytes\n"


def test_lazy_unwritten_creates_nothing(runner, tmp_path):
    """Requirements: R7. A lazy File that is never written creates no file."""

    @click.command()
    @click.argument("out", type=click.File("w", atomic=True, skip_unchanged=True))
    def cli(out):
        click.echo("nothing written")

    with _cwd(tmp_path):
        result = runner.invoke(cli, ["out.txt"])
        assert result.exit_code == 0
        assert result.output == "nothing written\n"
        assert os.listdir(".") == []


def test_lazy_unwritten_leaves_existing_file(runner, tmp_path):
    """Requirements: R7. A lazy File never written does not touch an existing
    file."""

    @click.command()
    @click.argument("out", type=click.File("w", atomic=True, skip_unchanged=True))
    def cli(out):
        click.echo("nothing written")

    with _cwd(tmp_path):
        before = _prepare("out.txt", b"old content")
        result = runner.invoke(cli, ["out.txt"])
        assert result.exit_code == 0
        with open("out.txt", "rb") as f:
            assert f.read() == b"old content"
        _assert_untouched("out.txt", before)
        assert os.listdir(".") == ["out.txt"]
