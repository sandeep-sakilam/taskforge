import os
import re
import stat

import pytest

import click

MSG = "skip_unchanged requires atomic=True."
OLD_NS = 1_000_000_000


def _prepare(path, data):
    path.write_bytes(data)
    os.utime(path, ns=(OLD_NS, OLD_NS))
    return os.stat(path)


def _leftovers(directory):
    return [n for n in os.listdir(directory) if n.startswith(".__atomic-write")]


def _assert_untouched(path, before, data):
    after = os.stat(path)
    assert path.read_bytes() == data
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_ino == before.st_ino


def _assert_replaced(path, before, data):
    after = os.stat(path)
    assert path.read_bytes() == data
    assert after.st_ino != before.st_ino
    assert after.st_mtime_ns != before.st_mtime_ns


def _make_gen(**file_kwargs):
    kwargs = {"atomic": True, "skip_unchanged": True}
    kwargs.update(file_kwargs)

    @click.command()
    @click.argument("out", type=click.File("w", **kwargs))
    @click.option("--text", default="generated")
    def gen(out, text):
        out.write(text + "\n")

    return gen


# R1


def test_file_identical_content_keeps_target(runner, tmp_path, monkeypatch):
    """Requirements: R1. Identical output leaves mtime and inode untouched."""
    monkeypatch.chdir(tmp_path)
    gen = _make_gen()
    target = tmp_path / "out.txt"
    before = _prepare(target, b"generated\n")
    result = runner.invoke(gen, ["out.txt"])
    assert result.exit_code == 0
    assert result.exception is None
    after = os.stat("out.txt")
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_ino == before.st_ino
    with open("out.txt") as f:
        assert f.read() == "generated\n"
    assert _leftovers(tmp_path) == []
    assert sorted(os.listdir(tmp_path)) == ["out.txt"]


def test_file_spec_example_rerun_then_change(runner, tmp_path, monkeypatch):
    """Requirements: R1, R2, R3. Example from the specification."""
    monkeypatch.chdir(tmp_path)
    gen = _make_gen()
    result = runner.invoke(gen, ["out.txt"])
    assert result.exit_code == 0
    os.utime("out.txt", ns=(OLD_NS, OLD_NS))
    before = os.stat("out.txt")
    result = runner.invoke(gen, ["out.txt"])
    after = os.stat("out.txt")
    assert result.exit_code == 0
    assert after.st_mtime_ns == before.st_mtime_ns
    assert after.st_ino == before.st_ino
    assert sorted(os.listdir(".")) == ["out.txt"]
    result = runner.invoke(gen, ["out.txt", "--text", "changed"])
    assert result.exit_code == 0
    with open("out.txt") as f:
        assert f.read() == "changed\n"
    assert os.stat("out.txt").st_mtime_ns != before.st_mtime_ns
    assert sorted(os.listdir(".")) == ["out.txt"]


@pytest.mark.parametrize("lazy", [None, True, False])
def test_file_identical_content_lazy_variants(runner, tmp_path, lazy):
    """Requirements: R1. Works for lazy and non-lazy File types."""
    gen = _make_gen(lazy=lazy)
    target = tmp_path / "out.txt"
    before = _prepare(target, b"generated\n")
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    _assert_untouched(target, before, b"generated\n")
    assert _leftovers(tmp_path) == []


@pytest.mark.parametrize("perm", [0o600, 0o640, 0o444])
def test_file_identical_content_keeps_permissions(runner, tmp_path, perm):
    """Requirements: R1. Permissions of an unchanged target are kept."""
    gen = _make_gen()
    target = tmp_path / "out.txt"
    _prepare(target, b"generated\n")
    os.chmod(target, perm)
    os.utime(target, ns=(OLD_NS, OLD_NS))
    before = os.stat(target)
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    _assert_untouched(target, before, b"generated\n")
    assert stat.S_IMODE(os.stat(target).st_mode) == perm
    assert _leftovers(tmp_path) == []
    os.chmod(target, 0o644)


# R2


@pytest.mark.parametrize(
    "existing",
    [
        b"other\n",
        b"generated",
        b"generated\nmore content\n",
        b"generateX\n",
        b"Generated\n",
        "generated\n".encode("utf-16"),
        b"",
    ],
)
def test_file_different_content_replaces(runner, tmp_path, existing):
    """Requirements: R2. Any byte difference causes a normal replace."""
    gen = _make_gen()
    target = tmp_path / "out.txt"
    before = _prepare(target, existing)
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    _assert_replaced(target, before, b"generated\n")
    assert _leftovers(tmp_path) == []


def test_file_same_characters_different_encoding_replaces(runner, tmp_path):
    """Requirements: R2, R4. Comparison uses encoded bytes on disk."""

    @click.command()
    @click.argument(
        "out",
        type=click.File("w", encoding="utf-8", atomic=True, skip_unchanged=True),
    )
    def gen(out):
        out.write("caf\u00e9\n")

    target = tmp_path / "out.txt"
    before = _prepare(target, "caf\u00e9\n".encode("latin-1"))
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    _assert_replaced(target, before, "caf\u00e9\n".encode())
    assert _leftovers(tmp_path) == []

    # Now the bytes match the utf-8 encoding: untouched.
    os.utime(target, ns=(OLD_NS, OLD_NS))
    before = os.stat(target)
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    _assert_untouched(target, before, "caf\u00e9\n".encode())
    assert _leftovers(tmp_path) == []


def test_open_file_different_content_replaces(tmp_path):
    """Requirements: R2. open_file replaces differing content."""
    target = tmp_path / "data.txt"
    before = _prepare(target, b"old content")
    with click.open_file(str(target), "w", atomic=True, skip_unchanged=True) as f:
        f.write("new content")
    _assert_replaced(target, before, b"new content")
    assert _leftovers(tmp_path) == []


def test_open_file_preserves_permissions_when_replacing(tmp_path):
    """Requirements: R2. Replace keeps permission bits like plain atomic."""
    target = tmp_path / "data.txt"
    target.write_bytes(b"old")
    os.chmod(target, 0o640)
    before = os.stat(target)
    with click.open_file(str(target), "w", atomic=True, skip_unchanged=True) as f:
        f.write("new")
    after = os.stat(target)
    assert target.read_bytes() == b"new"
    assert after.st_ino != before.st_ino
    assert stat.S_IMODE(after.st_mode) == 0o640
    assert _leftovers(tmp_path) == []


def test_open_file_empty_content(tmp_path):
    """Requirements: R1, R2. Empty-content edge cases."""
    empty = tmp_path / "empty.txt"
    before = _prepare(empty, b"")
    click.open_file(str(empty), "w", atomic=True, skip_unchanged=True).close()
    _assert_untouched(empty, before, b"")

    full = tmp_path / "full.txt"
    before = _prepare(full, b"something")
    click.open_file(str(full), "w", atomic=True, skip_unchanged=True).close()
    _assert_replaced(full, before, b"")
    assert _leftovers(tmp_path) == []


def test_open_file_unreadable_target_treated_as_changed(tmp_path):
    """Requirements: R2. A target that cannot be read is replaced."""
    target = tmp_path / "data.txt"
    target.write_bytes(b"same")
    os.chmod(target, 0o200)
    os.utime(target, ns=(OLD_NS, OLD_NS))
    before = os.stat(target)
    readable = os.access(target, os.R_OK)
    try:
        with click.open_file(
            str(target), "w", atomic=True, skip_unchanged=True
        ) as f:
            f.write("same")
        after = os.stat(target)
    finally:
        os.chmod(target, 0o644)
    assert target.read_bytes() == b"same"
    if readable:
        # e.g. running as root: the file could be compared.
        assert after.st_ino == before.st_ino
    else:
        assert after.st_ino != before.st_ino
    assert _leftovers(tmp_path) == []


def test_open_file_exception_in_with_block(tmp_path):
    """Requirements: R2, R4. Exceptions keep today's close behaviour."""
    changed = tmp_path / "changed.txt"
    before = _prepare(changed, b"old")
    with pytest.raises(RuntimeError):
        with click.open_file(
            str(changed), "w", atomic=True, skip_unchanged=True
        ) as f:
            f.write("new")
            raise RuntimeError("boom")
    _assert_replaced(changed, before, b"new")

    same = tmp_path / "same.txt"
    before = _prepare(same, b"same")
    with pytest.raises(RuntimeError):
        with click.open_file(str(same), "w", atomic=True, skip_unchanged=True) as f:
            f.write("same")
            raise RuntimeError("boom")
    _assert_untouched(same, before, b"same")
    assert _leftovers(tmp_path) == []


# R3


def test_file_missing_target_created(runner, tmp_path):
    """Requirements: R3. File creates a missing target on close."""
    gen = _make_gen()
    target = tmp_path / "out.txt"
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    assert target.read_bytes() == b"generated\n"
    assert sorted(os.listdir(tmp_path)) == ["out.txt"]


@pytest.mark.parametrize("lazy", [False, True])
def test_open_file_missing_target_created(tmp_path, lazy):
    """Requirements: R3. open_file creates a missing target on close."""
    target = tmp_path / "new.txt"
    with click.open_file(
        str(target), "w", lazy=lazy, atomic=True, skip_unchanged=True
    ) as f:
        f.write("hello\n")
    assert target.read_bytes() == b"hello\n"
    assert sorted(os.listdir(tmp_path)) == ["new.txt"]


def test_open_file_missing_target_binary_and_pathlike(tmp_path):
    """Requirements: R3. Binary mode and PathLike filenames create the file."""
    target = tmp_path / "new.bin"
    f = click.open_file(target, "wb", atomic=True, skip_unchanged=True)
    f.write(b"\x00\x01\x02")
    f.close()
    assert target.read_bytes() == b"\x00\x01\x02"
    assert sorted(os.listdir(tmp_path)) == ["new.bin"]


# R4


def test_open_file_binary_identical_with_block(tmp_path):
    """Requirements: R4. Binary identical content via with-block."""
    target = tmp_path / "data.bin"
    before = _prepare(target, b"\x00data")
    with click.open_file(str(target), "wb", atomic=True, skip_unchanged=True) as f:
        f.write(b"\x00data")
    _assert_untouched(target, before, b"\x00data")
    assert os.listdir(tmp_path) == ["data.bin"]


def test_open_file_binary_identical_close_twice(tmp_path):
    """Requirements: R4. Explicit close works and second close is a no-op."""
    target = tmp_path / "data.bin"
    before = _prepare(target, b"\x00data")
    f = click.open_file(str(target), "wb", atomic=True, skip_unchanged=True)
    f.write(b"\x00data")
    f.close()
    _assert_untouched(target, before, b"\x00data")
    f.close()
    _assert_untouched(target, before, b"\x00data")
    assert os.listdir(tmp_path) == ["data.bin"]


def test_open_file_changed_close_twice(tmp_path):
    """Requirements: R4, R2. Second close after a replace raises nothing."""
    target = tmp_path / "data.bin"
    before = _prepare(target, b"\x00data")
    f = click.open_file(str(target), "wb", atomic=True, skip_unchanged=True)
    f.write(b"\x00other")
    f.close()
    _assert_replaced(target, before, b"\x00other")
    after_first = os.stat(target)
    f.close()
    after_second = os.stat(target)
    assert after_second.st_ino == after_first.st_ino
    assert target.read_bytes() == b"\x00other"
    assert os.listdir(tmp_path) == ["data.bin"]


@pytest.mark.parametrize("lazy", [False, True])
def test_open_file_text_identical_lazy_variants(tmp_path, lazy):
    """Requirements: R4. Text mode compares raw bytes, lazy or not."""
    target = tmp_path / "data.txt"
    before = _prepare(target, b"line one\nline two\n")
    with click.open_file(
        str(target), "w", lazy=lazy, atomic=True, skip_unchanged=True
    ) as f:
        f.write("line one\nline two\n")
    _assert_untouched(target, before, b"line one\nline two\n")
    assert os.listdir(tmp_path) == ["data.txt"]


def test_open_file_text_encoding_bytes_compared(tmp_path):
    """Requirements: R4. Text with explicit encoding compares encoded bytes."""
    target = tmp_path / "data.txt"
    data = "\u00fcber\n".encode("utf-16-le")
    before = _prepare(target, data)
    with click.open_file(
        str(target), "w", encoding="utf-16-le", atomic=True, skip_unchanged=True
    ) as f:
        f.write("\u00fcber\n")
    _assert_untouched(target, before, data)

    with click.open_file(
        str(target), "w", encoding="utf-8", atomic=True, skip_unchanged=True
    ) as f:
        f.write("\u00fcber\n")
    _assert_replaced(target, before, "\u00fcber\n".encode())
    assert os.listdir(tmp_path) == ["data.txt"]


# R5


@pytest.mark.parametrize(
    "kwargs",
    [
        {"mode": "w"},
        {"mode": "wb"},
        {"mode": "r"},
        {"mode": "w", "lazy": False},
        {"mode": "w", "lazy": True},
        {"mode": "w", "atomic": False},
    ],
)
def test_file_skip_unchanged_without_atomic_raises(kwargs):
    """Requirements: R5. File rejects skip_unchanged without atomic."""
    with pytest.raises(ValueError) as excinfo:
        click.File(skip_unchanged=True, **kwargs)
    assert str(excinfo.value) == MSG


def test_file_skip_unchanged_without_atomic_raises_at_definition():
    """Requirements: R5. The error happens when defining the command."""
    with pytest.raises(ValueError) as excinfo:

        @click.command()
        @click.argument("out", type=click.File("w", skip_unchanged=True))
        def cli(out):
            pass

    assert str(excinfo.value) == MSG


@pytest.mark.parametrize("lazy", [False, True])
def test_open_file_skip_unchanged_without_atomic_missing_path(tmp_path, lazy):
    """Requirements: R5. open_file raises and does not create the file."""
    target = tmp_path / "never-created.txt"
    with pytest.raises(ValueError) as excinfo:
        click.open_file(str(target), "w", lazy=lazy, skip_unchanged=True)
    assert str(excinfo.value) == MSG
    assert not target.exists()
    assert os.listdir(tmp_path) == []


def test_open_file_skip_unchanged_without_atomic_existing_path(tmp_path):
    """Requirements: R5. open_file raises and does not modify the file."""
    target = tmp_path / "existing.txt"
    before = _prepare(target, b"keep me")
    with pytest.raises(ValueError) as excinfo:
        click.open_file(str(target), "w", skip_unchanged=True)
    assert str(excinfo.value) == MSG
    _assert_untouched(target, before, b"keep me")
    with pytest.raises(ValueError) as excinfo:
        click.open_file(target, "wb", atomic=False, skip_unchanged=True)
    assert str(excinfo.value) == MSG
    _assert_untouched(target, before, b"keep me")
    assert os.listdir(tmp_path) == ["existing.txt"]


@pytest.mark.parametrize("mode", ["w", "r", "wb"])
def test_skip_unchanged_without_atomic_dash_raises(mode):
    """Requirements: R5. The check also applies to the '-' filename."""
    with pytest.raises(ValueError) as excinfo:
        click.open_file("-", mode, skip_unchanged=True)
    assert str(excinfo.value) == MSG
    with pytest.raises(ValueError) as excinfo:
        click.File(mode, skip_unchanged=True)
    assert str(excinfo.value) == MSG


# R6


def test_skip_unchanged_attribute():
    """Requirements: R6. The attribute stores the constructor value."""
    assert click.File("w", atomic=True).skip_unchanged is False
    assert click.File().skip_unchanged is False
    assert click.File("w", atomic=True, skip_unchanged=True).skip_unchanged is True
    assert (
        click.File("w", atomic=True, skip_unchanged=False).skip_unchanged is False
    )


def test_file_default_atomic_still_replaces_identical(runner, tmp_path):
    """Requirements: R6. Without skip_unchanged identical content is replaced."""
    assert click.File("w", atomic=True).skip_unchanged is False
    gen = _make_gen(skip_unchanged=False)
    target = tmp_path / "out.txt"
    before = _prepare(target, b"generated\n")
    result = runner.invoke(gen, [str(target)])
    assert result.exit_code == 0
    _assert_replaced(target, before, b"generated\n")
    assert _leftovers(tmp_path) == []

    # Explicit skip_unchanged=True on the same content keeps the file.
    os.utime(target, ns=(OLD_NS, OLD_NS))
    before = os.stat(target)
    result = runner.invoke(_make_gen(), [str(target)])
    assert result.exit_code == 0
    _assert_untouched(target, before, b"generated\n")


def test_open_file_default_atomic_still_replaces_identical(tmp_path):
    """Requirements: R6. open_file atomic without the flag still replaces."""
    target = tmp_path / "data.txt"
    before = _prepare(target, b"same")
    with click.open_file(str(target), "w", atomic=True) as f:
        f.write("same")
    _assert_replaced(target, before, b"same")

    os.utime(target, ns=(OLD_NS, OLD_NS))
    before = os.stat(target)
    with click.open_file(
        str(target), "w", atomic=True, skip_unchanged=False
    ) as f:
        f.write("same")
    _assert_replaced(target, before, b"same")

    os.utime(target, ns=(OLD_NS, OLD_NS))
    before = os.stat(target)
    with click.open_file(str(target), "w", atomic=True, skip_unchanged=True) as f:
        f.write("same")
    _assert_untouched(target, before, b"same")
    assert _leftovers(tmp_path) == []


def test_to_info_dict_unchanged():
    """Requirements: R6. to_info_dict does not include the new flag."""
    expected = {
        "param_type": "File",
        "name": "filename",
        "mode": "w",
        "encoding": None,
    }
    assert click.File("w", atomic=True, skip_unchanged=True).to_info_dict() == expected
    assert click.File("w", atomic=True).to_info_dict() == expected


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
    """Requirements: R6. Existing atomic mode errors are unchanged."""
    target = tmp_path / "data.txt"
    target.write_bytes(b"x")
    with pytest.raises(ValueError, match=f"^{re.escape(message)}$"):
        click.open_file(str(target), mode, atomic=True, skip_unchanged=True)
    assert target.read_bytes() == b"x"
    assert _leftovers(tmp_path) == []


def test_file_positional_order_kept():
    """Requirements: R6. Positional arguments keep their order."""
    ft = click.File("wb", "utf-8", "ignore", False, True, True)
    assert ft.mode == "wb"
    assert ft.encoding == "utf-8"
    assert ft.errors == "ignore"
    assert ft.lazy is False
    assert ft.atomic is True
    assert ft.skip_unchanged is True


# R7


def test_open_file_dash_stdout(runner):
    """Requirements: R7. '-' still means stdout with skip_unchanged."""

    @click.command()
    def cli():
        plain = click.open_file("-", "w", atomic=True)
        f = click.open_file("-", "w", atomic=True, skip_unchanged=True)
        assert type(f) is type(plain)
        with f:
            f.write("hello\n")
            f.flush()
        click.echo("after")

    result = runner.invoke(cli, [])
    assert result.exception is None
    assert result.exit_code == 0
    assert result.output == "hello\nafter\n"


def test_open_file_dash_stdout_binary(runner):
    """Requirements: R7. '-' in binary mode is stdout, no comparison."""

    @click.command()
    def cli():
        with click.open_file("-", "wb", atomic=True, skip_unchanged=True) as f:
            f.write(b"bytes\n")
            f.flush()
        click.echo("after")

    result = runner.invoke(cli, [])
    assert result.exception is None
    assert result.output == "bytes\nafter\n"


def test_file_dash_stdout(runner, tmp_path, monkeypatch):
    """Requirements: R7. File argument '-' writes to stdout, no file created."""
    monkeypatch.chdir(tmp_path)
    gen = _make_gen()
    result = runner.invoke(gen, ["-"])
    assert result.exit_code == 0
    assert result.output == "generated\n"
    assert os.listdir(tmp_path) == []


def test_lazy_file_never_written(runner, tmp_path):
    """Requirements: R7. A lazy File that is never written changes nothing."""

    @click.command()
    @click.argument(
        "out", type=click.File("w", atomic=True, skip_unchanged=True)
    )
    def cli(out):
        pass

    missing = tmp_path / "missing.txt"
    result = runner.invoke(cli, [str(missing)])
    assert result.exit_code == 0
    assert not missing.exists()
    assert os.listdir(tmp_path) == []

    existing = tmp_path / "existing.txt"
    before = _prepare(existing, b"content")
    result = runner.invoke(cli, [str(existing)])
    assert result.exit_code == 0
    _assert_untouched(existing, before, b"content")
    assert os.listdir(tmp_path) == ["existing.txt"]
