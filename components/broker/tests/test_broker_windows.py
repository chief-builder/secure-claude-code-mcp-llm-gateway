"""The broker on Windows. The rule for a private file is tested on every machine."""

from hypothesis import given
from hypothesis import strategies as st

from broker_windows import ADMINISTRATORS, SYSTEM, Access, private_to

USER = "S-1-5-21-1111111111-2222222222-3333333333-1001"
OTHER = "S-1-5-21-1111111111-2222222222-3333333333-1002"
EVERYONE = "S-1-1-0"
USERS = "S-1-5-32-545"
AS_MADE = (("allow", USER, False), ("allow", SYSTEM, False), ("allow", ADMINISTRATORS, False))


def access(**changes):
    return Access(**{"owner": USER, "listed": True, "inherits": False, "entries": AS_MADE, **changes})


def test_a_file_as_the_lab_makes_it_is_private():
    assert private_to(access(), USER)
    assert private_to(access(entries=(("allow", USER, False),)), USER)
    # An entry that takes access away from someone lets nobody in.
    assert private_to(access(entries=AS_MADE + (("deny", EVERYONE, False),)), USER)


def test_a_file_owned_by_someone_else_is_not_private():
    assert not private_to(access(owner=OTHER), USER)
    # A file made by a program run "as administrator" belongs to the group.
    assert not private_to(access(owner=ADMINISTRATORS), USER)
    assert not private_to(access(owner=SYSTEM), USER)


def test_a_file_that_takes_entries_from_the_folder_above_is_not_private():
    assert not private_to(access(inherits=True), USER)
    assert not private_to(access(entries=(("allow", USER, True),)), USER)


def test_a_file_with_no_access_list_is_not_private():
    assert not private_to(access(listed=False, entries=()), USER)


def test_an_entry_for_anyone_else_makes_a_file_not_private():
    for who in (OTHER, EVERYONE, USERS, "S-1-5-11"):
        assert not private_to(access(entries=AS_MADE + (("allow", who, False),)), USER)


def test_a_kind_of_entry_the_rule_does_not_know_is_refused():
    assert not private_to(access(entries=AS_MADE + (("allow-with-a-condition", USER, False),)), USER)
    assert not private_to(access(entries=AS_MADE + (("audit", EVERYONE, False),)), USER)


WHO = st.sampled_from([USER, OTHER, SYSTEM, ADMINISTRATORS, EVERYONE, USERS])
ENTRY = st.tuples(st.sampled_from(["allow", "deny", "allow-with-a-condition"]), WHO, st.booleans())
ANY = st.builds(Access, owner=WHO, listed=st.booleans(), inherits=st.booleans(),
                entries=st.lists(ENTRY, max_size=5).map(tuple))


@given(ANY, WHO)
def test_whatever_is_called_private_lets_in_only_the_user_the_system_and_administrators(described, user):
    if private_to(described, user):
        assert described.owner == user and described.listed and not described.inherits
        for kind, who, from_above in described.entries:
            assert not from_above and kind in ("allow", "deny")
            assert kind == "deny" or who in (user, SYSTEM, ADMINISTRATORS)


@given(ANY, WHO, st.sampled_from([OTHER, EVERYONE, USERS]), st.integers(0, 5))
def test_adding_an_entry_for_anyone_else_never_leaves_a_file_private(described, user, stranger, place):
    if stranger == user:
        return
    entries = list(described.entries)
    entries.insert(min(place, len(entries)), ("allow", stranger, False))
    assert not private_to(Access(described.owner, described.listed, described.inherits, tuple(entries)), user)
