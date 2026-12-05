import pytest

import click
from click.testing import CliRunner


def _define_cli(**type_kwargs):
    @click.command()
    @click.option(
        "-D",
        "define",
        multiple=True,
        type=click.KeyValuePair(int, **type_kwargs),
        help="Define a variable.",
    )
    def cli(define):
        click.echo(repr(define))
        click.echo(repr(dict(define)))

    return cli


# R1


def test_split_at_first_separator_only():
    """Requirements: R1. Only the first separator splits key from value."""
    kv = click.KeyValuePair()
    assert kv("a=b=c") == ("a", "b=c")
    assert kv("a=b") == ("a", "b")
    result = kv("x=1")
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert all(isinstance(part, str) for part in result)


def test_empty_value_allowed_with_string():
    """Requirements: R1. An empty value part is allowed for the default STRING."""
    assert click.KeyValuePair()("name=") == ("name", "")
    assert click.KeyValuePair()("k=") == ("k", "")


def test_custom_separator():
    """Requirements: R1. A custom separator splits only at its first occurrence."""
    kv = click.KeyValuePair(separator=":")
    assert kv.separator == ":"
    assert kv("host:localhost:8080") == ("host", "localhost:8080")
    assert kv("a:b=c") == ("a", "b=c")


def test_multi_character_separator_and_no_stripping():
    """Requirements: R1. Multi-char separators match as a whole; no whitespace strip."""
    assert click.KeyValuePair()(" a = 1") == (" a ", " 1")
    kv = click.KeyValuePair(separator=":=")
    assert kv("a:=b") == ("a", "b")
    assert kv("a:=b:=c") == ("a", "b:=c")
    assert kv.name == "key:=value"


def test_type_basics():
    """Requirements: R1. The type is a public, non-composite ParamType."""
    import click.types

    assert click.types.KeyValuePair is click.KeyValuePair
    kv = click.KeyValuePair()
    assert isinstance(kv, click.ParamType)
    assert kv.is_composite is False
    assert kv.arity == 1
    assert kv.separator == "="
    assert kv.name == "key=value"
    assert kv(None) is None


# R2


def test_nested_int_and_float():
    """Requirements: R2. The value part is converted by the nested type."""
    assert click.KeyValuePair(int)("port=8080") == ("port", 8080)
    assert click.KeyValuePair(click.INT)("port=8080") == ("port", 8080)
    assert click.KeyValuePair(click.FLOAT)("x=1.5") == ("x", 1.5)
    assert click.KeyValuePair(float)("x=2") == ("x", 2.0)


def test_value_type_resolution():
    """Requirements: R2. value_type is resolved like click.option(type=...)."""
    assert click.KeyValuePair().value_type is click.STRING
    assert click.KeyValuePair(None).value_type is click.STRING
    assert click.KeyValuePair(str).value_type is click.STRING
    assert click.KeyValuePair(int).value_type is click.INT
    assert click.KeyValuePair(float).value_type is click.FLOAT
    assert click.KeyValuePair(bool).value_type is click.BOOL
    choice = click.Choice(["a", "b"])
    assert click.KeyValuePair(choice).value_type is choice
    assert click.KeyValuePair(bool)("flag=yes") == ("flag", True)


def test_custom_callable_value_type():
    """Requirements: R2. Any other callable is wrapped as a function type."""

    def shout(value):
        return value.upper() + "!"

    kv = click.KeyValuePair(shout)
    assert isinstance(kv.value_type, click.ParamType)
    assert kv("greet=hi") == ("greet", "HI!")


def test_key_is_never_converted():
    """Requirements: R2. The key stays a str and does not go through the nested type."""
    assert click.KeyValuePair(int)("1=2") == ("1", 2)
    key, value = click.KeyValuePair(int)("abc=3")
    assert key == "abc"
    assert isinstance(key, str)
    assert value == 3


def test_pre_split_pairs_accepted():
    """Requirements: R2. Already split 2-item tuples/lists are accepted."""
    kv = click.KeyValuePair(int)
    assert kv(("a", "1")) == ("a", 1)
    assert kv(["b", "2"]) == ("b", 2)
    assert kv((1, "2")) == ("1", 2)
    assert click.KeyValuePair()(("", "x")) == ("", "x")
    with pytest.raises(click.BadParameter) as exc_info:
        kv(("a", "x"))
    assert exc_info.value.message == "'x' is not a valid integer."


def test_non_string_input_converted_to_text():
    """Requirements: R2. Bytes are decoded and other objects go through str()."""
    assert click.KeyValuePair(int)(b"a=1") == ("a", 1)

    class Obj:
        def __str__(self):
            return "k=v"

    assert click.KeyValuePair()(Obj()) == ("k", "v")


# R3


def test_multiple_option_collects_pairs():
    """Requirements: R3. multiple=True gives a tuple of pairs usable with dict()."""
    seen = {}

    @click.command()
    @click.option("-D", "define", multiple=True, type=click.KeyValuePair(int))
    def cli(define):
        seen["define"] = define
        click.echo(dict(define))

    result = CliRunner().invoke(cli, ["-D", "a=1", "-D", "b=2"])
    assert result.exit_code == 0, result.output
    assert seen["define"] == (("a", 1), ("b", 2))
    assert result.output == "{'a': 1, 'b': 2}\n"


def test_multiple_option_not_given():
    """Requirements: R3. Without the option the value is an empty tuple."""
    seen = {}

    @click.command()
    @click.option("-D", "define", multiple=True, type=click.KeyValuePair(int))
    def cli(define):
        seen["define"] = define

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert seen["define"] == ()


def test_multiple_duplicates_kept_in_order():
    """Requirements: R3. Duplicate keys are kept in order in the result tuple."""
    result = CliRunner().invoke(_define_cli(), ["-D", "a=1", "-D", "a=2"])
    assert result.exit_code == 0, result.output
    assert result.output == "(('a', 1), ('a', 2))\n{'a': 2}\n"


def test_multiple_from_envvar_and_default():
    """Requirements: R3. Envvar values split on whitespace; Python defaults convert."""
    seen = {}

    @click.command()
    @click.option(
        "-D", "define", multiple=True, type=click.KeyValuePair(int), envvar="DEFS"
    )
    @click.option(
        "-E",
        "extra",
        multiple=True,
        type=click.KeyValuePair(int),
        default=[("a", "1"), ("b", "2")],
    )
    def cli(define, extra):
        seen["define"] = define
        seen["extra"] = extra

    result = CliRunner().invoke(cli, [], env={"DEFS": "a=1 b=2"})
    assert result.exit_code == 0, result.output
    assert seen["define"] == (("a", 1), ("b", 2))
    assert seen["extra"] == (("a", 1), ("b", 2))


def test_single_option_and_custom_separator():
    """Requirements: R3. Works without multiple and with a custom separator."""
    seen = {}

    @click.command()
    @click.option("--set", "setting", type=click.KeyValuePair(separator=":"))
    def cli(setting):
        seen["setting"] = setting

    result = CliRunner().invoke(cli, ["--set", "host:a:b"])
    assert result.exit_code == 0, result.output
    assert seen["setting"] == ("host", "a:b")


# R4


def test_no_separator_cli_error():
    """Requirements: R4. Missing separator is a standard BadParameter usage error."""
    result = CliRunner().invoke(_define_cli(), ["-D", "foo"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '-D': 'foo' is not a valid key=value pair.\n"
    )


def test_empty_key_cli_error():
    """Requirements: R4. An empty key is rejected."""
    result = CliRunner().invoke(_define_cli(), ["-D", "=1"])
    assert result.exit_code == 2
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '-D': '=1' is not a valid key=value pair.\n"
    )


def test_error_messages_direct():
    """Requirements: R4. Direct calls raise BadParameter with the exact message."""
    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair(separator=":")("a=b")
    assert exc_info.value.message == "'a=b' is not a valid key:value pair."

    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair()("")
    assert exc_info.value.message == "'' is not a valid key=value pair."

    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair()("it's")
    assert exc_info.value.message == "\"it's\" is not a valid key=value pair."

    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair(int)("=5")
    assert exc_info.value.message == "'=5' is not a valid key=value pair."


def test_multi_char_separator_error():
    """Requirements: R4. Multi-char separator must match as a whole string."""
    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair(separator=":=")("a=b")
    assert exc_info.value.message == "'a=b' is not a valid key:=value pair."

    with pytest.raises(click.BadParameter):
        click.KeyValuePair(separator=":=")(":=b")


# R5


def test_nested_type_error_cli():
    """Requirements: R5. The nested type's error propagates unchanged."""
    result = CliRunner().invoke(_define_cli(), ["-D", "a=x"])
    assert result.exit_code == 2
    assert result.output.endswith(
        "Error: Invalid value for '-D': 'x' is not a valid integer.\n"
    )
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "Try 'cli --help' for help.\n"
        "\n"
        "Error: Invalid value for '-D': 'x' is not a valid integer.\n"
    )


def test_nested_type_error_direct():
    """Requirements: R5. Empty value goes to the nested type, which rejects it."""
    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair(int)("k=")
    assert exc_info.value.message == "'' is not a valid integer."

    with pytest.raises(click.BadParameter) as exc_info:
        click.KeyValuePair(click.FLOAT)("x=abc")
    assert exc_info.value.message == "'abc' is not a valid float."


def test_nested_type_error_later_item():
    """Requirements: R5. A bad value after good ones still reports nested error."""
    result = CliRunner().invoke(_define_cli(), ["-D", "a=1", "-D", "b=2.5"])
    assert result.exit_code == 2
    assert result.output.splitlines()[-1] == (
        "Error: Invalid value for '-D': '2.5' is not a valid integer."
    )


# R6


def test_info_dict_int():
    """Requirements: R6. to_info_dict includes nested type info and separator."""
    assert click.KeyValuePair(int).to_info_dict() == {
        "param_type": "KeyValuePair",
        "name": "key=value",
        "value_type": {"param_type": "Int", "name": "integer"},
        "separator": "=",
    }


def test_info_dict_custom_separator():
    """Requirements: R6. to_info_dict with custom separator and default STRING."""
    assert click.KeyValuePair(separator=":").to_info_dict() == {
        "param_type": "KeyValuePair",
        "name": "key:value",
        "value_type": {"param_type": "String", "name": "text"},
        "separator": ":",
    }


def test_info_dict_via_command():
    """Requirements: R6. Command info dict includes the KeyValuePair type info."""

    @click.command()
    @click.option("-D", "define", multiple=True, type=click.KeyValuePair(float))
    def cli(define):
        pass

    ctx = click.Context(cli)
    info = ctx.to_info_dict()
    params = {p["name"]: p for p in info["command"]["params"]}
    assert params["define"]["type"] == {
        "param_type": "KeyValuePair",
        "name": "key=value",
        "value_type": {"param_type": "Float", "name": "float"},
        "separator": "=",
    }


# R7


def test_help_metavar_default():
    """Requirements: R7. Help shows the KEY=VALUE metavar."""
    result = CliRunner().invoke(_define_cli(), ["--help"])
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli [OPTIONS]\n"
        "\n"
        "Options:\n"
        "  -D KEY=VALUE  Define a variable.\n"
        "  --help        Show this message and exit.\n"
    )


def test_help_metavar_custom_separator():
    """Requirements: R7. Help shows KEY:VALUE for separator ':'."""
    result = CliRunner().invoke(_define_cli(separator=":"), ["--help"])
    assert result.exit_code == 0
    assert "-D KEY:VALUE" in result.output
    assert "KEY=VALUE" not in result.output


def test_argument_keeps_name_metavar():
    """Requirements: R7. On an argument, the name-based metavar is kept."""
    seen = {}

    @click.command()
    @click.argument("pair", type=click.KeyValuePair(int))
    def cli(pair):
        seen["pair"] = pair

    kv = cli.params[0].type
    ctx = click.Context(cli)
    assert kv.get_metavar(param=cli.params[0], ctx=ctx) is None

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert result.output.startswith("Usage: cli [OPTIONS] PAIR\n")
    assert "KEY=VALUE" not in result.output

    result = CliRunner().invoke(cli, ["x=3"])
    assert result.exit_code == 0, result.output
    assert seen["pair"] == ("x", 3)


# R8


def test_empty_separator_rejected():
    """Requirements: R8. An empty separator raises ValueError."""
    with pytest.raises(ValueError) as exc_info:
        click.KeyValuePair(separator="")
    assert str(exc_info.value) == "separator must not be empty."
    assert not isinstance(exc_info.value, click.BadParameter)


def test_composite_value_type_rejected():
    """Requirements: R8. A composite nested type raises ValueError."""
    with pytest.raises(ValueError) as exc_info:
        click.KeyValuePair(click.Tuple([int, int]))
    assert str(exc_info.value) == "value_type must not be a composite type."

    with pytest.raises(ValueError) as exc_info:
        click.KeyValuePair(int, separator="")
    assert str(exc_info.value) == "separator must not be empty."
