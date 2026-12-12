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
