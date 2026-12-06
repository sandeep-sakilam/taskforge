import contextlib
import os
import tempfile
import types
import warnings

import pytest

import click
from click.testing import CliRunner

DEPRECATION_MESSAGE = (
    "'isolated_filesystem' is deprecated and will be removed in Click"
    " 9.0. Use 'tempfile.TemporaryDirectory' or pytest's 'tmp_path'"
    " fixture with absolute paths instead."
)


@contextlib.contextmanager
def _quiet():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        yield


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _assert_rejected(files, exc_type, message, base, runner=None):
    """Check that ``files`` is rejected with nothing created and cwd unchanged."""
    runner = runner or CliRunner()
    base.mkdir()
    cwd = os.getcwd()
    ran = []

    with _quiet():
        with pytest.raises(exc_type) as excinfo:
            with runner.isolated_filesystem(temp_dir=base, initial_files=files):
                ran.append(True)

    assert str(excinfo.value) == message
    assert ran == []
    assert os.listdir(base) == []
    assert os.getcwd() == cwd


# R1


def test_nested_file_created_with_parents():
    """Requirements: R1. A nested key creates its parent directory and exact bytes."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(
            initial_files={"cfg/app.toml": "name = 'demo'\n"}
        ) as d:
            assert isinstance(d, str)
            assert os.path.samefile(os.getcwd(), d)
            assert os.path.isdir("cfg")
            assert _read("cfg/app.toml") == b"name = 'demo'\n"
            assert b"\r" not in _read(os.path.join(d, "cfg", "app.toml"))
            assert sorted(os.listdir(d)) == ["cfg"]
            assert os.listdir(os.path.join(d, "cfg")) == ["app.toml"]


def test_deeply_nested_file_creates_every_parent():
    """Requirements: R1. Every missing parent directory of 'a/b/c/d.txt' is created."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(
            initial_files={"a/b/c/d.txt": "deep", "a/top.txt": "top"}
        ) as d:
            assert os.path.isdir(os.path.join(d, "a"))
            assert os.path.isdir(os.path.join(d, "a", "b"))
            assert os.path.isdir(os.path.join(d, "a", "b", "c"))
            assert _read(os.path.join(d, "a", "b", "c", "d.txt")) == b"deep"
            assert _read("a/top.txt") == b"top"


def test_seeded_files_readable_by_command():
    """Requirements: R1, R2. The spec example: a command reads the seeded file."""

    @click.command()
    @click.argument("path", type=click.File("r"))
    def show(path):
        click.echo(path.read(), nl=False)

    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(
            initial_files={"cfg/app.toml": "name = 'demo'\n", "data.bin": b"\x00\x01"}
        ):
            result = runner.invoke(show, ["cfg/app.toml"])
            assert result.exit_code == 0
            assert result.output == "name = 'demo'\n"
            assert _read("data.bin") == b"\x00\x01"


def test_str_newlines_not_translated():
    """Requirements: R1, R2. str content is written with no newline translation."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(initial_files={"lines.txt": "a\nb\r\nc\rd\n"}):
            assert _read("lines.txt") == b"a\nb\r\nc\rd\n"


def test_dot_and_double_slash_are_normalised():
    """Requirements: R1. './a.txt' and 'a//b.txt' are accepted and normalised."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(
            initial_files={"./a.txt": "one", "a//b.txt": "two"}
        ) as d:
            assert _read(os.path.join(d, "a.txt")) == b"one"
            assert os.path.isdir(os.path.join(d, "a"))
            assert _read(os.path.join(d, "a", "b.txt")) == b"two"


def test_backslash_handling():
    """Requirements: R1. On POSIX a backslash is an ordinary filename character."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(initial_files={"x\\y.txt": "v"}) as d:
            if os.name == "nt":
                assert _read(os.path.join(d, "x", "y.txt")) == b"v"
            else:
                assert os.listdir(d) == ["x\\y.txt"]
                assert _read(os.path.join(d, "x\\y.txt")) == b"v"


# R2


def test_charset_latin1_and_bytes_and_empty():
    """Requirements: R2. str uses the runner charset, bytes verbatim, '' is empty."""
    runner = CliRunner(charset="latin-1")
    with _quiet():
        with runner.isolated_filesystem(
            initial_files={"t.txt": "\u00e9", "b.bin": b"\x00\xff\r\n", "empty.txt": ""}
        ):
            assert _read("t.txt") == b"\xe9"
            assert _read("b.bin") == b"\x00\xff\r\n"
            assert os.path.isfile("empty.txt")
            assert _read("empty.txt") == b""


def test_default_charset_is_utf8():
    """Requirements: R2. The default runner encodes str values as UTF-8."""
    runner = CliRunner()
    assert runner.charset == "utf-8"
    with _quiet():
        with runner.isolated_filesystem(initial_files={"t.txt": "\u00e9", "e.bin": b""}):
            assert _read("t.txt") == b"\xc3\xa9"
            assert os.path.isfile("e.bin")
            assert _read("e.bin") == b""


def test_charset_utf16_exact_encoding():
    """Requirements: R2. The bytes on disk are exactly value.encode(runner.charset)."""
    runner = CliRunner(charset="utf-16-le")
    with _quiet():
        with runner.isolated_filesystem(initial_files={"u.txt": "h\u00e9\n"}):
            assert _read("u.txt") == "h\u00e9\n".encode("utf-16-le")


def test_unencodable_str_propagates_and_cleans_up(tmp_path, monkeypatch):
    """Requirements: R2, R8. UnicodeEncodeError propagates; cwd restored, dir removed."""
    base = tmp_path / "tmproot"
    base.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(base))
    runner = CliRunner(charset="ascii")
    cwd = os.getcwd()
    ran = []

    with _quiet():
        with pytest.raises(UnicodeEncodeError):
            with runner.isolated_filesystem(initial_files={"e.txt": "\u20ac"}):
                ran.append(True)

    assert ran == []
    assert os.getcwd() == cwd
    assert os.listdir(base) == []


# R3


def test_absolute_path_rejected(tmp_path):
    """Requirements: R3. An absolute key raises ValueError, nothing created."""
    _assert_rejected(
        {"/etc/app.toml": "x"},
        ValueError,
        "initial_files path '/etc/app.toml' is absolute; paths must be relative"
        " to the isolated directory.",
        tmp_path / "base",
    )


def test_absolute_path_rejected_after_valid_entry(tmp_path):
    """Requirements: R3. A valid earlier entry is not written when a later one fails."""
    _assert_rejected(
        {"ok.txt": "x", "sub/ok.txt": "y", "/abs.txt": "z"},
        ValueError,
        "initial_files path '/abs.txt' is absolute; paths must be relative"
        " to the isolated directory.",
        tmp_path / "base",
    )


def test_absolute_checked_before_escape(tmp_path):
    """Requirements: R3, R4. An absolute key with '..' reports the absolute error."""
    _assert_rejected(
        {"/../x.txt": "x"},
        ValueError,
        "initial_files path '/../x.txt' is absolute; paths must be relative"
        " to the isolated directory.",
        tmp_path / "base",
    )


def test_absolute_rejected_without_temp_dir(tmp_path, monkeypatch):
    """Requirements: R3. With temp_dir None no temporary directory is created."""
    base = tmp_path / "tmproot"
    base.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(base))
    runner = CliRunner()
    cwd = os.getcwd()
    ran = []
    with _quiet():
        with pytest.raises(ValueError) as excinfo:
            with runner.isolated_filesystem(initial_files={"/etc/app.toml": "x"}):
                ran.append(True)
    assert str(excinfo.value) == (
        "initial_files path '/etc/app.toml' is absolute; paths must be relative"
        " to the isolated directory."
    )
    assert ran == []
    assert os.listdir(base) == []
    assert os.getcwd() == cwd


# R4


def test_escaping_path_rejected(tmp_path):
    """Requirements: R4. '../outside.txt' escapes the isolated directory."""
    _assert_rejected(
        {"../outside.txt": "x"},
        ValueError,
        "initial_files path '../outside.txt' escapes the isolated directory.",
        tmp_path / "base",
    )
    assert not (tmp_path / "outside.txt").exists()


def test_dotdot_rejected(tmp_path):
    """Requirements: R4. '..' escapes the isolated directory."""
    _assert_rejected(
        {"..": "x"},
        ValueError,
        "initial_files path '..' escapes the isolated directory.",
        tmp_path / "base",
    )


def test_collapsed_escape_rejected(tmp_path):
    """Requirements: R4. 'a/../../x.txt' escapes after collapsing components."""
    _assert_rejected(
        {"a/../../x.txt": "x"},
        ValueError,
        "initial_files path 'a/../../x.txt' escapes the isolated directory.",
        tmp_path / "base",
    )


def test_escape_checked_before_not_a_file(tmp_path):
    """Requirements: R4, R5. '../' reports the escape error, not the file error."""
    _assert_rejected(
        {"../": "x"},
        ValueError,
        "initial_files path '../' escapes the isolated directory.",
        tmp_path / "base",
    )


def test_collapsed_inside_path_accepted():
    """Requirements: R4. 'a/../b.txt' is accepted and creates b.txt."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(initial_files={"a/../b.txt": "bee"}) as d:
            assert _read(os.path.join(d, "b.txt")) == b"bee"
            assert _read("b.txt") == b"bee"


# R5


def test_trailing_separator_rejected(tmp_path):
    """Requirements: R5. 'cfg/' does not name a file."""
    _assert_rejected(
        {"cfg/": "x"},
        ValueError,
        "initial_files path 'cfg/' does not name a file.",
        tmp_path / "base",
    )


def test_empty_key_rejected(tmp_path):
    """Requirements: R5. The empty string does not name a file."""
    _assert_rejected(
        {"": "x"},
        ValueError,
        "initial_files path '' does not name a file.",
        tmp_path / "base",
    )


@pytest.mark.parametrize("key", [".", "a/..", "./", "a/b/../.."])
def test_key_collapsing_to_directory_rejected(tmp_path, key):
    """Requirements: R5. Keys that collapse to the isolated directory are rejected."""
    _assert_rejected(
        {key: "x"},
        ValueError,
        f"initial_files path {key!r} does not name a file.",
        tmp_path / "base",
    )


def test_not_a_file_checked_before_conflict(tmp_path):
    """Requirements: R5, R6. 'a.txt/' after 'a.txt' reports the file error."""
    _assert_rejected(
        {"a.txt": "1", "a.txt/": "2"},
        ValueError,
        "initial_files path 'a.txt/' does not name a file.",
        tmp_path / "base",
    )


# R6


def test_parent_conflict_rejected(tmp_path):
    """Requirements: R6. A file key that is a parent of another key conflicts."""
    _assert_rejected(
        {"cfg": "x", "cfg/app.toml": "y"},
        ValueError,
        "initial_files paths 'cfg' and 'cfg/app.toml' conflict.",
        tmp_path / "base",
    )


def test_parent_conflict_reversed_order(tmp_path):
    """Requirements: R6. The earlier key in iteration order is quoted first."""
    _assert_rejected(
        {"cfg/app.toml": "y", "cfg": "x"},
        ValueError,
        "initial_files paths 'cfg/app.toml' and 'cfg' conflict.",
        tmp_path / "base",
    )


def test_same_file_conflict(tmp_path):
    """Requirements: R6. Two keys resolving to the same file conflict."""
    _assert_rejected(
        {"a.txt": "1", "./a.txt": "2"},
        ValueError,
        "initial_files paths 'a.txt' and './a.txt' conflict.",
        tmp_path / "base",
    )


def test_grandparent_conflict(tmp_path):
    """Requirements: R6. A key naming a grandparent directory of another conflicts."""
    _assert_rejected(
        {"a/b/c.txt": "1", "a": "2"},
        ValueError,
        "initial_files paths 'a/b/c.txt' and 'a' conflict.",
        tmp_path / "base",
    )


def test_normalised_duplicate_conflict(tmp_path):
    """Requirements: R6. Keys equal only after collapsing components conflict."""
    _assert_rejected(
        {"x/y.txt": "1", "x//z.txt": "2", "x/q/../y.txt": "3"},
        ValueError,
        "initial_files paths 'x/y.txt' and 'x/q/../y.txt' conflict.",
        tmp_path / "base",
    )


def test_name_prefixes_do_not_conflict():
    """Requirements: R6. Keys sharing only a string prefix do not conflict."""
    runner = CliRunner()
    files = {
        "a": "1",
        "ab/c.txt": "2",
        "a.txt": "3",
        "d/e.txt": "4",
        "d/f.txt": "5",
    }
    with _quiet():
        with runner.isolated_filesystem(initial_files=files) as d:
            assert _read(os.path.join(d, "a")) == b"1"
            assert _read(os.path.join(d, "ab", "c.txt")) == b"2"
            assert _read(os.path.join(d, "a.txt")) == b"3"
            assert _read(os.path.join(d, "d", "e.txt")) == b"4"
            assert _read(os.path.join(d, "d", "f.txt")) == b"5"


# R7


def test_non_str_key_rejected(tmp_path):
    """Requirements: R7. A non-str key raises TypeError with the type repr."""
    _assert_rejected(
        {1: "x"},
        TypeError,
        "initial_files keys must be str, not 'int'.",
        tmp_path / "base",
    )


def test_bytes_key_rejected(tmp_path):
    """Requirements: R7. A bytes key is not a str key."""
    _assert_rejected(
        {"ok.txt": "x", b"k.txt": "x"},
        TypeError,
        "initial_files keys must be str, not 'bytes'.",
        tmp_path / "base",
    )


def test_bad_value_rejected(tmp_path):
    """Requirements: R7. A value that is neither str nor bytes raises TypeError."""
    _assert_rejected(
        {"v.txt": 5},
        TypeError,
        "initial_files values must be str or bytes, not 'int'.",
        tmp_path / "base",
    )


def test_none_and_bytearray_values_rejected(tmp_path):
    """Requirements: R7. None and bytearray values are rejected."""
    _assert_rejected(
        {"v.txt": None},
        TypeError,
        "initial_files values must be str or bytes, not 'NoneType'.",
        tmp_path / "one",
    )
    _assert_rejected(
        {"v.txt": bytearray(b"x")},
        TypeError,
        "initial_files values must be str or bytes, not 'bytearray'.",
        tmp_path / "two",
    )


def test_check_order_key_value_absolute(tmp_path):
    """Requirements: R7, R3. Key type before value type before absolute path."""
    _assert_rejected(
        {1: 5},
        TypeError,
        "initial_files keys must be str, not 'int'.",
        tmp_path / "one",
    )
    _assert_rejected(
        {"/abs.txt": 5},
        TypeError,
        "initial_files values must be str or bytes, not 'int'.",
        tmp_path / "two",
    )
    _assert_rejected(
        {"/abs.txt": "x", "v.txt": 5},
        ValueError,
        "initial_files path '/abs.txt' is absolute; paths must be relative"
        " to the isolated directory.",
        tmp_path / "three",
    )


# R8


def test_deprecation_warning_still_emitted_with_initial_files():
    """Requirements: R8. The same DeprecationWarning is emitted, from the caller."""
    runner = CliRunner()
    with pytest.warns(DeprecationWarning) as record:
        with runner.isolated_filesystem(initial_files={"a.txt": "x"}):
            assert _read("a.txt") == b"x"
    matching = [w for w in record if str(w.message) == DEPRECATION_MESSAGE]
    assert matching
    assert os.path.normcase(matching[0].filename) == os.path.normcase(__file__)


def test_deprecation_warning_emitted_before_error():
    """Requirements: R8, R4. The warning is emitted even when the mapping is invalid."""
    runner = CliRunner()
    with pytest.warns(DeprecationWarning) as record:
        with pytest.raises(ValueError):
            with runner.isolated_filesystem(initial_files={"../x": "x"}):
                pass
    assert DEPRECATION_MESSAGE in [str(w.message) for w in record]


@pytest.mark.parametrize("files", [None, {}])
def test_none_or_empty_creates_nothing(files, tmp_path, monkeypatch):
    """Requirements: R8. None or {} yields an empty dir that is removed on exit."""
    base = tmp_path / "tmproot"
    base.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(base))
    runner = CliRunner()
    cwd = os.getcwd()
    with pytest.warns(DeprecationWarning, match="isolated_filesystem"):
        with runner.isolated_filesystem(initial_files=files) as d:
            assert isinstance(d, str)
            assert os.path.isdir(d)
            assert os.listdir(d) == []
            assert os.path.samefile(os.getcwd(), d)
    assert not os.path.exists(d)
    assert os.listdir(base) == []
    assert os.getcwd() == cwd


def test_empty_mapping_with_temp_dir_kept(tmp_path):
    """Requirements: R8. initial_files={} with temp_dir keeps the empty directory."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(temp_dir=tmp_path, initial_files={}) as d:
            assert os.listdir(d) == []
    assert os.path.isdir(d)
    assert os.listdir(d) == []


def test_seeded_files_removed_without_temp_dir():
    """Requirements: R8. Seeded files are removed with the directory on exit."""
    runner = CliRunner()
    cwd = os.getcwd()
    with _quiet():
        with runner.isolated_filesystem(
            temp_dir=None, initial_files={"a/b.txt": "x", "c.bin": b"y"}
        ) as d:
            assert os.path.isfile(os.path.join(d, "a", "b.txt"))
    assert not os.path.exists(d)
    assert os.getcwd() == cwd


def test_seeded_files_kept_with_temp_dir(tmp_path):
    """Requirements: R8. With temp_dir given, seeded files stay on disk."""
    runner = CliRunner()
    cwd = os.getcwd()
    with _quiet():
        with runner.isolated_filesystem(
            temp_dir=tmp_path, initial_files={"a/b.txt": "x", "c.bin": b"y"}
        ) as d:
            pass
    assert os.getcwd() == cwd
    assert os.path.dirname(os.path.realpath(d)) == os.path.realpath(tmp_path)
    assert _read(os.path.join(d, "a", "b.txt")) == b"x"
    assert _read(os.path.join(d, "c.bin")) == b"y"


def test_initial_files_is_second_positional_parameter(tmp_path):
    """Requirements: R8, R1. initial_files may be passed positionally after temp_dir."""
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(str(tmp_path), {"p.txt": "pos"}) as d:
            assert _read("p.txt") == b"pos"
    assert _read(os.path.join(d, "p.txt")) == b"pos"


def test_mapping_proxy_accepted_and_not_modified():
    """Requirements: R8, R1. Any Mapping is accepted and never modified."""
    data = {"m/one.txt": "1", "two.bin": b"2"}
    snapshot = dict(data)
    proxy = types.MappingProxyType(data)
    runner = CliRunner()
    with _quiet():
        with runner.isolated_filesystem(initial_files=proxy):
            assert _read("m/one.txt") == b"1"
            assert _read("two.bin") == b"2"
    assert data == snapshot
    assert list(data) == list(snapshot)
