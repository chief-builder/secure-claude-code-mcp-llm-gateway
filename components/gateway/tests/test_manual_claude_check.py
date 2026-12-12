"""Which check the offline Claude Code script runs for the arguments it is given."""

import pytest

import manual_claude_check


@pytest.mark.parametrize("arguments,mode", [
    ([], None), (["--mcp"], "--mcp"), (["--bedrock-mcp"], "--bedrock-mcp"),
    (["--addresses", "FILE"], None),
    (["--mcp", "--addresses", "FILE"], "--mcp"), (["--addresses", "FILE", "--mcp"], "--mcp"),
    (["--addresses=FILE", "--bedrock-mcp"], "--bedrock-mcp"),
])
def test_the_mode_does_not_depend_on_the_other_arguments(arguments, mode):
    assert manual_claude_check.chosen(arguments) == mode


@pytest.mark.parametrize("arguments", [
    ["--mcp", "--bedrock-mcp"], ["--mc"], ["--mcp", "extra"], ["--bedrock"], ["--mcp=1"], ["mcp"],
])
def test_arguments_it_does_not_know_stop_it(arguments):
    """Before, anything but exactly one known option ran the plain check and reported success."""
    with pytest.raises(SystemExit) as stopped:
        manual_claude_check.chosen(arguments)
    assert stopped.value.code == 2


@pytest.mark.parametrize("arguments,ran", [
    ([], ("check", "claude")), (["--addresses", "FILE"], ("check", "claude")),
    (["--mcp"], ("check_mcp", "claude", False)), (["--mcp", "--addresses", "FILE"], ("check_mcp", "claude", False)),
    (["--bedrock-mcp"], ("check_mcp", "claude", True)),
    (["--addresses", "FILE", "--bedrock-mcp"], ("check_mcp", "claude", True)),
])
def test_the_check_that_runs_is_the_one_asked_for(monkeypatch, arguments, ran):
    calls = []

    async def check(*given):
        calls.append(("check", *given))

    async def check_mcp(*given):
        calls.append(("check_mcp", *given))

    monkeypatch.setattr(manual_claude_check, "check", check)
    monkeypatch.setattr(manual_claude_check, "check_mcp", check_mcp)
    monkeypatch.setattr(manual_claude_check.shutil, "which", lambda name: name)
    manual_claude_check.main(arguments)
    assert calls == [ran]


def test_a_check_that_cannot_finish_ends_with_exit_code_1(monkeypatch, capsys):
    monkeypatch.setattr(manual_claude_check.shutil, "which", lambda name: None)
    with pytest.raises(SystemExit) as stopped:
        manual_claude_check.main(["--mcp"])
    assert stopped.value.code == 1 and "incomplete" in capsys.readouterr().err
