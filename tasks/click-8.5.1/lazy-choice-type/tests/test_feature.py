import click
import click.types
from click.testing import CliRunner

INVALID_PREFIX = "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n"


def _recording_profiles(calls):
    def profiles(ctx):
        calls.append(ctx)
        return ctx.obj["profiles"]

    return profiles


def _make_cli(type_, calls=None, **option_kwargs):
    @click.command()
    @click.option("--profile", type=type_, **option_kwargs)
    def cli(profile):
        click.echo(f"profile={profile}")

    return cli


# R1


def test_factory_not_called_at_construction_decoration_or_absent_option():
    """Requirements: R1. The factory is never called unless choices are needed."""
    calls = []

    def factory(ctx):
        calls.append(ctx)
        return ["a", "b"]

    lazy = click.LazyChoice(factory)
    assert calls == []

    @click.command()
    @click.option("--x", type=lazy)
    def cli(x):
        click.echo(f"x={x}")

    assert calls == []
    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0
    assert result.output == "x=None\n"
    assert calls == []


def test_factory_not_called_when_option_absent_with_profiles():
    """Requirements: R1. Absent option, no default: runs with None, zero calls."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)))
    assert calls == []
    result = CliRunner().invoke(cli, [], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 0
    assert result.output == "profile=None\n"
    assert len(calls) == 0


def test_default_not_validated_at_decoration_time():
    """Requirements: R1. A default is not validated or computed when decorating."""
    calls = []

    def factory(ctx):
        calls.append(ctx)
        return ["a", "b"]

    @click.command()
    @click.option("--x", type=click.LazyChoice(factory), default="zz")
    def cli(x):
        click.echo(f"x={x}")

    assert calls == []
    assert isinstance(cli.params[0].type, click.LazyChoice)
    assert calls == []


# R2


def test_valid_conversion_from_ctx_obj():
    """Requirements: R2. Choices come from ctx.obj at invocation time."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)))
    obj = {"profiles": ["dev", "prod"]}
    result = CliRunner().invoke(cli, ["--profile", "prod"], obj=obj)
    assert result.exit_code == 0
    assert result.output == "profile=prod\n"
    assert len(calls) >= 1
    for ctx in calls:
        assert isinstance(ctx, click.Context)
        assert ctx.obj is obj
        assert ctx.command is cli


def test_choices_reevaluated_on_every_invocation():
    """Requirements: R2. The same command uses new choices on each invocation."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)))
    runner = CliRunner()
    result = runner.invoke(cli, ["--profile", "prod"], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 0
    assert result.output == "profile=prod\n"
    n = len(calls)
    assert n >= 1

    result = runner.invoke(cli, ["--profile", "qa"], obj={"profiles": ["qa"]})
    assert result.exit_code == 0
    assert result.output == "profile=qa\n"
    assert len(calls) > n

    result = runner.invoke(cli, ["--profile", "prod"], obj={"profiles": ["qa"]})
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--profile': 'prod' is not 'qa'.\n"
    )


def test_default_converted_at_runtime():
    """Requirements: R2. A default is converted with the factory at run time."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)), default="dev")
    assert calls == []
    result = CliRunner().invoke(cli, [], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 0
    assert result.output == "profile=dev\n"
    assert len(calls) >= 1

    cli2 = _make_cli(click.LazyChoice(_recording_profiles([])), default="zz")
    result = CliRunner().invoke(cli2, [], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--profile': 'zz' is not one of 'dev', 'prod'.\n"
    )


# R3


def test_invalid_value_error_message():
    """Requirements: R3. Invalid values produce the standard Choice error."""
    cli = _make_cli(click.LazyChoice(_recording_profiles([])))
    result = CliRunner().invoke(
        cli, ["--profile", "qa"], obj={"profiles": ["dev", "prod"]}
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == (
        INVALID_PREFIX
        + "Error: Invalid value for '--profile': 'qa' is not one of 'dev', 'prod'.\n"
    )


def test_invalid_value_single_choice_message():
    """Requirements: R3. A single choice uses the singular message."""
    cli = _make_cli(click.LazyChoice(_recording_profiles([])))
    result = CliRunner().invoke(cli, ["--profile", "qa"], obj={"profiles": ["dev"]})
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == (
        INVALID_PREFIX + "Error: Invalid value for '--profile': 'qa' is not 'dev'.\n"
    )


def test_empty_factory_result_rejects_everything():
    """Requirements: R3. An empty result rejects values with the empty-tuple text."""
    cli = _make_cli(click.LazyChoice(lambda ctx: []))
    result = CliRunner().invoke(cli, ["--profile", "x"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--profile': 'x' is not one of .\n"
    )

    def empty_gen(ctx):
        yield from ()

    cli = _make_cli(click.LazyChoice(empty_gen))
    result = CliRunner().invoke(cli, ["--profile", "x"])
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Invalid value for '--profile': 'x' is not one of .\n"
    )
    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "  --profile []\n" in result.output


def test_generator_factory_works_repeatedly():
    """Requirements: R3, R2. A generator factory works on repeated use."""

    def gen(ctx):
        yield "a"
        yield "b"

    cli = _make_cli(click.LazyChoice(gen))
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(cli, ["--profile", "b"])
        assert result.exit_code == 0
        assert result.output == "profile=b\n"
    for _ in range(2):
        result = runner.invoke(cli, ["--profile", "c"])
        assert result.exit_code == 2
        assert result.stderr.endswith(
            "Error: Invalid value for '--profile': 'c' is not one of 'a', 'b'.\n"
        )
    lazy = click.LazyChoice(gen)
    assert lazy.choices == ("a", "b")
    assert lazy.choices == ("a", "b")


def test_factory_exception_propagates():
    """Requirements: R3. Exceptions from the factory are not wrapped."""
    cli = _make_cli(click.LazyChoice(_recording_profiles([])))
    result = CliRunner().invoke(cli, ["--profile", "dev"], obj={})
    assert isinstance(result.exception, KeyError)
    assert not isinstance(result.exception, click.ClickException)
    assert result.exit_code == 1

    lazy = click.LazyChoice(_recording_profiles([]))
    ctx = click.Context(cli, obj={})
    try:
        lazy.convert("dev", cli.params[0], ctx)
    except KeyError:
        pass
    else:
        raise AssertionError("KeyError was not raised")


# R4


def test_help_shows_choices():
    """Requirements: R4. Help shows the choices computed at render time."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)))
    result = CliRunner().invoke(cli, ["--help"], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 0
    assert result.output == (
        "Usage: cli [OPTIONS]\n\nOptions:\n  --profile [dev|prod]\n"
        "  --help                Show this message and exit.\n"
    )
    assert len(calls) >= 1

    result = CliRunner().invoke(cli, ["--help"], obj={"profiles": ["a", "b", "c"]})
    assert result.exit_code == 0
    assert "  --profile [a|b|c]" in result.output


def test_required_argument_usage_line():
    """Requirements: R4. A required argument uses curly braces in usage."""

    def profiles(ctx):
        return ctx.obj["profiles"]

    @click.command()
    @click.argument("profile", type=click.LazyChoice(profiles))
    def cli(profile):
        click.echo(f"profile={profile}")

    result = CliRunner().invoke(cli, ["--help"], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 0
    assert result.output.startswith("Usage: cli [OPTIONS] {dev|prod}\n")

    result = CliRunner().invoke(cli, ["dev"], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 0
    assert result.output == "profile=dev\n"


def test_required_option_missing_message():
    """Requirements: R4. Missing required option lists the current choices."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)), required=True)
    assert calls == []
    result = CliRunner().invoke(cli, [], obj={"profiles": ["dev", "prod"]})
    assert result.exit_code == 2
    assert result.stderr.endswith(
        "Error: Missing option '--profile'. Choose from:\n\tdev,\n\tprod\n"
    )
    assert len(calls) >= 1


def test_get_metavar_and_missing_message_use_given_ctx():
    """Requirements: R4. get_metavar/get_missing_message pass the given ctx."""
    calls = []
    lazy = click.LazyChoice(_recording_profiles(calls))
    cli = _make_cli(lazy)
    param = cli.params[0]
    ctx = click.Context(cli, obj={"profiles": ["dev", "prod"]})
    assert lazy.get_metavar(param, ctx) == "[dev|prod]"
    assert lazy.get_missing_message(param, ctx) == "Choose from:\n\tdev,\n\tprod"
    assert len(calls) >= 2
    assert all(c is ctx for c in calls)


# R5


def test_shell_complete_prefix():
    """Requirements: R5. Completion uses the factory with the given ctx."""
    calls = []
    profiles = _recording_profiles(calls)
    cli = _make_cli(click.LazyChoice(profiles))
    ctx = click.Context(cli, obj={"profiles": ["dev", "prod", "demo"]})
    param = cli.params[0]
    items = click.LazyChoice(profiles).shell_complete(ctx, param, "d")
    assert [c.value for c in items] == ["dev", "demo"]
    assert len(calls) >= 1
    assert all(c is ctx for c in calls)


def test_shell_complete_empty_incomplete():
    """Requirements: R5. Empty incomplete returns all choices in factory order."""
    cli = _make_cli(click.LazyChoice(_recording_profiles([])))
    ctx = click.Context(cli, obj={"profiles": ["dev", "prod", "demo"]})
    param = cli.params[0]
    items = param.type.shell_complete(ctx, param, "")
    assert [c.value for c in items] == ["dev", "prod", "demo"]

    ctx2 = click.Context(cli, obj={"profiles": ["x1", "x2"]})
    items = param.type.shell_complete(ctx2, param, "")
    assert [c.value for c in items] == ["x1", "x2"]


def test_shell_complete_case_sensitive_default():
    """Requirements: R5. Default case-sensitive completion does not match case."""
    cli = _make_cli(click.LazyChoice(_recording_profiles([])))
    ctx = click.Context(cli, obj={"profiles": ["dev", "prod", "demo"]})
    param = cli.params[0]
    assert param.type.shell_complete(ctx, param, "D") == []
    assert [c.value for c in param.type.shell_complete(ctx, param, "p")] == ["prod"]


# R6


def test_case_insensitive_conversion_returns_original():
    """Requirements: R6. Case-insensitive match returns the factory's string."""
    lazy = click.LazyChoice(_recording_profiles([]), case_sensitive=False)
    assert lazy.case_sensitive is False
    cli = _make_cli(lazy)
    result = CliRunner().invoke(
        cli, ["--profile", "PROD"], obj={"profiles": ["dev", "prod"]}
    )
    assert result.exit_code == 0
    assert result.output == "profile=prod\n"


def test_case_insensitive_shell_complete():
    """Requirements: R6. Case-insensitive completion matches regardless of case."""
    lazy = click.LazyChoice(_recording_profiles([]), case_sensitive=False)
    cli = _make_cli(lazy)
    param = cli.params[0]
    ctx = click.Context(cli, obj={"profiles": ["dev", "prod"]})
    assert [c.value for c in lazy.shell_complete(ctx, param, "P")] == ["prod"]

    ctx = click.Context(cli, obj={"profiles": ["dev", "prod", "demo"]})
    assert [c.value for c in lazy.shell_complete(ctx, param, "D")] == ["dev", "demo"]
    assert lazy.convert("PROD", param, ctx) == "prod"


def test_case_sensitive_default_rejects_other_case():
    """Requirements: R6. Default case_sensitive=True rejects different case."""
    lazy = click.LazyChoice(_recording_profiles([]))
    assert lazy.case_sensitive is True
    cli = _make_cli(lazy)
    result = CliRunner().invoke(
        cli, ["--profile", "PROD"], obj={"profiles": ["dev", "prod"]}
    )
    assert result.exit_code == 2
    assert result.stdout == ""
    assert result.stderr == (
        INVALID_PREFIX
        + "Error: Invalid value for '--profile': 'PROD' is not one of 'dev', 'prod'.\n"
    )


def test_duplicates_return_first_matching_original():
    """Requirements: R6. Duplicates behave as in Choice: first match wins."""
    lazy = click.LazyChoice(lambda ctx: ["Dev", "DEV", "prod"], case_sensitive=False)
    assert lazy.convert("dev", None, None) == "Dev"
    assert click.Choice(["Dev", "DEV", "prod"], case_sensitive=False).convert(
        "dev", None, None
    ) == "Dev"


def test_token_normalize_func_applied():
    """Requirements: R6. ctx.token_normalize_func is applied as in Choice."""

    def profiles(ctx):
        return ["Prod", "dev"]

    @click.command(context_settings={"token_normalize_func": str.lower})
    @click.option("--profile", type=click.LazyChoice(profiles))
    def cli(profile):
        click.echo(f"profile={profile}")

    result = CliRunner().invoke(cli, ["--profile", "PROD"])
    assert result.exit_code == 0
    assert result.output == "profile=Prod\n"


# R7


def test_convert_without_context():
    """Requirements: R7. convert with ctx None calls factory with None."""
    calls = []

    def factory(ctx):
        calls.append(ctx)
        return ["a", "b", "dev"]

    lazy = click.LazyChoice(factory)
    assert calls == []
    assert lazy.convert("dev", None, None) == "dev"
    assert len(calls) >= 1
    assert all(c is None for c in calls)


def test_convert_without_context_invalid():
    """Requirements: R7. Invalid value without context raises BadParameter."""
    calls = []

    def factory(ctx):
        calls.append(ctx)
        return ["a", "b"]

    lazy = click.LazyChoice(factory)
    try:
        lazy.convert("dev", None, None)
    except click.BadParameter as exc:
        assert str(exc) == "'dev' is not one of 'a', 'b'."
    else:
        raise AssertionError("BadParameter was not raised")
    assert len(calls) >= 1
    assert all(c is None for c in calls)

    assert lazy.get_invalid_choice_message("x", None) == "'x' is not one of 'a', 'b'."


def test_invalid_choice_message_uses_given_ctx():
    """Requirements: R7. get_invalid_choice_message passes the given ctx."""
    lazy = click.LazyChoice(_recording_profiles([]))
    cli = _make_cli(lazy)
    ctx = click.Context(cli, obj={"profiles": ["dev"]})
    assert lazy.get_invalid_choice_message("x", ctx) == "'x' is not 'dev'."
    ctx = click.Context(cli, obj={"profiles": ["dev", "prod"]})
    assert (
        lazy.get_invalid_choice_message("x", ctx) == "'x' is not one of 'dev', 'prod'."
    )
    assert lazy.convert("prod", cli.params[0], ctx) == "prod"


def test_choices_property_outside_and_inside_context():
    """Requirements: R7. .choices uses the current context or None, no caching."""
    calls = []
    result_holder = {"value": ["a", "b"]}

    def factory(ctx):
        calls.append(ctx)
        return iter(result_holder["value"])

    lazy = click.LazyChoice(factory)
    assert calls == []
    choices = lazy.choices
    assert choices == ("a", "b")
    assert isinstance(choices, tuple)
    assert calls[-1] is None

    result_holder["value"] = ["c"]
    assert lazy.choices == ("c",)

    cli = _make_cli(lazy)
    ctx = click.Context(cli)
    with ctx:
        assert lazy.choices == ("c",)
        assert calls[-1] is ctx
    assert lazy.choices == ("c",)
    assert calls[-1] is None


def test_choices_property_read_only():
    """Requirements: R7. Assigning to .choices raises AttributeError."""
    lazy = click.LazyChoice(lambda ctx: ["a"])
    try:
        lazy.choices = ("b",)
    except AttributeError:
        pass
    else:
        raise AssertionError("AttributeError was not raised")
    assert lazy.choices == ("a",)


def test_to_info_dict():
    """Requirements: R7. to_info_dict reports current choices and type info."""
    calls = []

    def factory(ctx):
        calls.append(ctx)
        return ["a", "b"]

    info = click.LazyChoice(factory).to_info_dict()
    assert info == {
        "choices": ("a", "b"),
        "case_sensitive": True,
        "param_type": "LazyChoice",
        "name": "choice",
    }
    assert len(calls) >= 1
    info = click.LazyChoice(factory, case_sensitive=False).to_info_dict()
    assert info["case_sensitive"] is False
    assert info["choices"] == ("a", "b")


def test_public_api_and_subclassing():
    """Requirements: R7. LazyChoice is exported, a Choice, and stores attributes."""

    def factory(ctx):
        return ["a"]

    assert click.types.LazyChoice is click.LazyChoice
    lazy = click.LazyChoice(factory)
    assert isinstance(lazy, click.Choice)
    assert isinstance(lazy, click.ParamType)
    assert lazy.name == "choice"
    assert lazy.choices_factory is factory
    assert lazy.case_sensitive is True
    lazy2 = click.LazyChoice(factory, case_sensitive=False)
    assert lazy2.case_sensitive is False

    # Choice stays eager and unchanged.
    consumed = []

    def gen():
        consumed.append(True)
        yield "x"

    eager = click.Choice(gen())
    assert consumed == [True]
    assert eager.choices == ("x",)
    assert eager.get_invalid_choice_message("y", None) == "'y' is not 'x'."


# R8


def test_repr_does_not_call_factory():
    """Requirements: R8. repr is LazyChoice(<repr of factory>) without calling it."""
    calls = []

    def factory(ctx):
        calls.append(ctx)
        return ["a"]

    lazy = click.LazyChoice(factory)
    assert repr(lazy) == "LazyChoice(" + repr(factory) + ")"
    assert calls == []
    lazy2 = click.LazyChoice(factory, case_sensitive=False)
    assert repr(lazy2) == "LazyChoice(" + repr(factory) + ")"
    assert calls == []


def test_prompt_shows_lazy_choices():
    """Requirements: R8. The prompt shows the choices from the factory."""
    calls = []
    cli = _make_cli(click.LazyChoice(_recording_profiles(calls)), prompt=True)
    obj = {"profiles": ["dev", "prod"]}
    result = CliRunner().invoke(cli, [], input="dev\n", obj=obj)
    assert result.exit_code == 0
    assert result.output.startswith("Profile (dev, prod): ")
    assert "profile=dev\n" in result.output
    assert result.output == "Profile (dev, prod): dev\nprofile=dev\n"
    assert len(calls) >= 1
    for ctx in calls:
        assert isinstance(ctx, click.Context)
        assert ctx.obj is obj


def test_prompt_reprompts_on_invalid_value():
    """Requirements: R8. Invalid prompt input is rejected using current choices."""
    cli = _make_cli(click.LazyChoice(_recording_profiles([])), prompt=True)
    result = CliRunner().invoke(
        cli, [], input="qa\nprod\n", obj={"profiles": ["dev", "prod"]}
    )
    assert result.exit_code == 0
    assert result.output.startswith("Profile (dev, prod): ")
    assert "'qa' is not one of 'dev', 'prod'." in result.output
    assert result.output.endswith("profile=prod\n")
