import pytest

import click
from click.testing import CliRunner


def _make_pair(name="sync"):
    calls = []

    def cb_a():
        calls.append("a")
        click.echo("plugin A sync")

    def cb_b():
        calls.append("b")
        click.echo("plugin B sync")

    a = click.Command(name, callback=cb_a)
    b = click.Command(name, callback=cb_b)
    return a, b, calls


def test_default_replaces_and_explicit_true_replaces():
    """Requirements: R1. Default and explicit True both replace silently."""
    g = click.Group("cli")
    a, b, _ = _make_pair()
    g.add_command(a)
    g.add_command(b)
    assert g.commands["sync"] is b
    assert list(g.commands) == ["sync"]

    c = click.Command("sync")
    g.add_command(c, replace_existing=True)
    assert g.commands["sync"] is c
    assert list(g.commands) == ["sync"]


def test_default_replacement_dispatches_to_later_command():
    """Requirements: R1. Later command wins by default; strict mode still detects the name."""

    @click.group()
    def cli():
        pass

    @click.command("sync")
    def sync_a():
        click.echo("plugin A sync")

    @click.command("sync")
    def sync_b():
        click.echo("plugin B sync")

    cli.add_command(sync_a)
    cli.add_command(sync_b)
    result = CliRunner().invoke(cli, ["sync"])
    assert result.exit_code == 0
    assert result.output == "plugin B sync\n"

    with pytest.raises(ValueError):
        cli.add_command(sync_a, replace_existing=False)
    assert cli.commands["sync"] is sync_b


def test_explicit_name_default_replaces():
    """Requirements: R1. Explicit name with replace_existing=True replaces."""
    g = click.Group("cli")
    a, b, _ = _make_pair()
    g.add_command(a, "s")
    g.add_command(b, "s", replace_existing=True)
    assert g.commands["s"] is b
    assert list(g.commands) == ["s"]


def test_strict_duplicate_raises_value_error_message():
    """Requirements: R2. Duplicate name raises ValueError with exact message."""
    g = click.Group("cli")
    a, b, _ = _make_pair()
    g.add_command(a)
    with pytest.raises(ValueError) as excinfo:
        g.add_command(b, replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert not isinstance(excinfo.value, click.ClickException)


def test_strict_duplicate_after_strict_first_registration():
    """Requirements: R2, R4. First strict registration succeeds, second raises."""
    g = click.Group("cli")
    a, b, _ = _make_pair()
    g.add_command(a, replace_existing=False)
    assert g.commands["sync"] is a
    with pytest.raises(ValueError) as excinfo:
        g.add_command(b, replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."


def test_strict_message_uses_repr_of_name():
    """Requirements: R2, R5. The name is formatted with repr()."""
    g = click.Group("cli")
    g.add_command(click.Command("x"), "it's")
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("y"), "it's", replace_existing=False)
    assert str(excinfo.value) == 'A command named "it\'s" is already registered.'


def test_strict_positional_third_argument():
    """Requirements: R2, R4. replace_existing is the third positional parameter."""
    g = click.Group("cli")
    a, b, _ = _make_pair()
    g.add_command(a, None, False)
    assert g.commands["sync"] is a
    with pytest.raises(ValueError) as excinfo:
        g.add_command(b, None, False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert g.commands["sync"] is a


def test_strict_failure_keeps_original_and_invokes_it():
    """Requirements: R3. The original command stays registered and is invoked."""
    g = click.Group("cli")
    a, b, calls = _make_pair()
    g.add_command(a)
    with pytest.raises(ValueError):
        g.add_command(b, replace_existing=False)
    assert g.commands["sync"] is a
    assert len(g.commands) == 1
    result = CliRunner().invoke(g, ["sync"])
    assert result.exit_code == 0
    assert calls == ["a"]
    assert result.output == "plugin A sync\n"


def test_spec_example_strict_registration():
    """Requirements: R2, R3. Example from the specification."""

    @click.group()
    def cli():
        pass

    @click.command("sync")
    def sync_a():
        click.echo("plugin A sync")

    @click.command("sync")
    def sync_b():
        click.echo("plugin B sync")

    cli.add_command(sync_a, replace_existing=False)
    with pytest.raises(ValueError) as excinfo:
        cli.add_command(sync_b, replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert cli.commands["sync"] is sync_a
    assert CliRunner().invoke(cli, ["sync"]).output == "plugin A sync\n"


def test_strict_failure_leaves_mapping_unchanged():
    """Requirements: R3. Nothing new is added and order is unchanged on failure."""
    g = click.Group("cli")
    first = click.Command("first")
    a, b, _ = _make_pair()
    last = click.Command("last")
    g.add_command(first)
    g.add_command(a)
    g.add_command(last)
    before = dict(g.commands)
    with pytest.raises(ValueError):
        g.add_command(b, replace_existing=False)
    assert dict(g.commands) == before
    assert list(g.commands) == ["first", "sync", "last"]
    assert all(g.commands[k] is v for k, v in before.items())


def test_strict_new_name_registers():
    """Requirements: R4. Strict mode registers commands with new names."""
    g = click.Group("cli")
    g.add_command(click.Command("sync"))
    push = click.Command("push")
    g.add_command(push, replace_existing=False)
    assert "push" in g.commands
    assert g.commands["push"] is push
    assert sorted(g.commands) == ["push", "sync"]


def test_strict_explicit_new_name_even_if_cmd_name_registered():
    """Requirements: R4. Explicit name is used even if cmd.name is taken."""
    g = click.Group("cli")
    a, b, calls = _make_pair()
    g.add_command(a)
    g.add_command(b, "p", replace_existing=False)
    assert g.commands["p"] is b
    assert g.commands["sync"] is a
    result = CliRunner().invoke(g, ["p"])
    assert result.exit_code == 0
    assert calls == ["b"]


def test_strict_registered_command_is_invocable():
    """Requirements: R4. A strictly registered command works normally."""
    g = click.Group("cli")

    @click.command("push")
    def push():
        click.echo("pushed")

    g.add_command(push, replace_existing=False)
    result = CliRunner().invoke(g, ["push"])
    assert result.exit_code == 0
    assert result.output == "pushed\n"


def test_collision_uses_explicit_name():
    """Requirements: R5. Explicit name collides with an existing key."""
    g = click.Group("cli")
    s = click.Command("sync")
    g.add_command(s, "s")
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("other"), "s", replace_existing=False)
    assert str(excinfo.value) == "A command named 's' is already registered."
    assert g.commands["s"] is s
    assert list(g.commands) == ["s"]


def test_spec_example_explicit_name():
    """Requirements: R5, R4. Example from the specification."""
    g = click.Group("cli")
    g.add_command(click.Command("sync"), "s")
    g.add_command(click.Command("sync"), replace_existing=False)
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("status"), "s", replace_existing=False)
    assert str(excinfo.value) == "A command named 's' is already registered."
    assert sorted(g.commands) == ["s", "sync"]


def test_collision_uses_cmd_name_when_no_explicit_name():
    """Requirements: R5. cmd.name is used when no name is given; empty name falls back."""
    g = click.Group("cli")
    orig = click.Command("x")
    g.add_command(orig, "sync")
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("sync"), replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("sync"), "", replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert g.commands["sync"] is orig
    assert list(g.commands) == ["sync"]


def test_collision_is_exact_key_lookup():
    """Requirements: R5. Names differing by case or normalization do not collide."""
    g = click.Group("cli", context_settings={"token_normalize_func": str.lower})
    g.add_command(click.Command("sync"))
    upper = click.Command("SYNC")
    g.add_command(upper, replace_existing=False)
    assert g.commands["SYNC"] is upper
    assert sorted(g.commands) == ["SYNC", "sync"]


def test_same_object_reregistration_raises():
    """Requirements: R6. Re-adding the same object under its name raises."""
    g = click.Group("cli")
    a, _, _ = _make_pair()
    g.add_command(a)
    with pytest.raises(ValueError) as excinfo:
        g.add_command(a, replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert g.commands["sync"] is a
    assert len(g.commands) == 1


def test_same_object_reregistration_explicit_name_raises():
    """Requirements: R6. Same object under same explicit name also raises."""
    g = click.Group("cli")
    a, _, _ = _make_pair()
    g.add_command(a, "s")
    with pytest.raises(ValueError) as excinfo:
        g.add_command(a, "s", replace_existing=False)
    assert str(excinfo.value) == "A command named 's' is already registered."
    # Default still allows re-registration silently.
    g.add_command(a, "s")
    assert g.commands["s"] is a


def test_hidden_and_deprecated_count_as_collisions():
    """Requirements: R6. Hidden or deprecated registered commands still collide."""
    g = click.Group("cli")
    hidden = click.Command("h", hidden=True)
    dep = click.Command("d", deprecated=True)
    g.add_command(hidden)
    g.add_command(dep)
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("h"), replace_existing=False)
    assert str(excinfo.value) == "A command named 'h' is already registered."
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Command("d"), replace_existing=False)
    assert str(excinfo.value) == "A command named 'd' is already registered."
    assert g.commands["h"] is hidden
    assert g.commands["d"] is dep


def test_no_name_type_error_strict():
    """Requirements: R7. Unnamed command raises TypeError regardless of the flag."""
    g = click.Group("cli")
    with pytest.raises(TypeError) as excinfo:
        g.add_command(click.Command(None), replace_existing=False)
    assert str(excinfo.value) == "Command has no name."
    with pytest.raises(TypeError) as excinfo:
        g.add_command(click.Command(None), replace_existing=True)
    assert str(excinfo.value) == "Command has no name."
    with pytest.raises(TypeError) as excinfo:
        g.add_command(click.Command(None))
    assert str(excinfo.value) == "Command has no name."
    assert len(g.commands) == 0


def test_chain_duplicate_group_replace_true_runtime_error():
    """Requirements: R7. Chain mode RuntimeError is unchanged with replace_existing=True."""
    g = click.Group("cli", chain=True)
    orig = click.Command("sub")
    g.add_command(orig)
    with pytest.raises(RuntimeError) as excinfo:
        g.add_command(click.Group("sub"), replace_existing=True)
    assert str(excinfo.value) == (
        "It is not possible to add the group 'sub' to another"
        " group 'cli' that is in chain mode."
    )
    assert g.commands["sub"] is orig


def test_chain_duplicate_group_strict_value_error_first():
    """Requirements: R7. Duplicate check runs before chain-mode check."""
    g = click.Group("cli", chain=True)
    orig = click.Command("sub")
    g.add_command(orig)
    with pytest.raises(ValueError) as excinfo:
        g.add_command(click.Group("sub"), replace_existing=False)
    assert str(excinfo.value) == "A command named 'sub' is already registered."
    assert g.commands["sub"] is orig


def test_chain_new_group_strict_runtime_error():
    """Requirements: R7. A new group name in chain mode still raises RuntimeError."""
    g = click.Group("cli", chain=True)
    with pytest.raises(RuntimeError) as excinfo:
        g.add_command(click.Group("sub"), replace_existing=False)
    assert str(excinfo.value) == (
        "It is not possible to add the group 'sub' to another"
        " group 'cli' that is in chain mode."
    )
    assert "sub" not in g.commands


def test_command_collection_sources_not_considered():
    """Requirements: R4, R5. CommandCollection checks only its own commands."""
    src = click.Group("src")
    src.add_command(click.Command("sync"))
    coll = click.CommandCollection("coll", sources=[src])
    own = click.Command("sync")
    coll.add_command(own, replace_existing=False)
    assert coll.commands["sync"] is own
    with pytest.raises(ValueError) as excinfo:
        coll.add_command(click.Command("sync"), replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert coll.commands["sync"] is own


def test_decorators_still_replace_but_strict_detects():
    """Requirements: R1, R2. Group.command keeps replacing; strict add_command detects."""
    g = click.Group("cli")

    @g.command("sync")
    def first():
        click.echo("first")

    @g.command("sync")
    def second():
        click.echo("second")

    assert g.commands["sync"] is second
    assert CliRunner().invoke(g, ["sync"]).output == "second\n"
    with pytest.raises(ValueError) as excinfo:
        g.add_command(first, replace_existing=False)
    assert str(excinfo.value) == "A command named 'sync' is already registered."
    assert g.commands["sync"] is second


def test_init_commands_not_checked_but_strict_add_is():
    """Requirements: R1, R6. Group.__init__ commands are not checked; later strict add is."""
    a, b, _ = _make_pair()
    g = click.Group("cli", commands=[a, b])
    assert g.commands["sync"] is b
    with pytest.raises(ValueError):
        g.add_command(a, replace_existing=False)
    assert g.commands["sync"] is b


def test_value_error_not_handled_as_click_error_in_invoke():
    """Requirements: R2. The ValueError propagates, not shown as a usage error."""

    @click.group()
    def cli():
        pass

    @cli.command("register")
    def register():
        cli.add_command(click.Command("register"), replace_existing=False)

    result = CliRunner().invoke(cli, ["register"])
    assert isinstance(result.exception, ValueError)
    assert str(result.exception) == "A command named 'register' is already registered."
    assert "Error:" not in result.output
    assert "Usage:" not in result.output
