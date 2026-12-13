"""Private files on Windows. The rule is tested on every machine; what reads Windows, only there."""

import os
import subprocess
import sys

import pytest
from hypothesis import given
from hypothesis import strategies as st

import windows_private
from windows_private import ADMINISTRATORS, SYSTEM, Access, private_to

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


# --- real files, on Windows only ---

ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="asks Windows about real files")


def icacls(path, *change):
    subprocess.run(["icacls", str(path), *change], check=True, capture_output=True)


@pytest.fixture
def client(tmp_path):
    """A client folder and key file as the lab makes them."""
    folder = windows_private.make_private_folder(tmp_path / "client")
    with windows_private.create_private_file(folder / "assertion.key") as file:
        file.write(b"KEY")
    return folder


def refused(folder):
    with pytest.raises(ValueError):
        windows_private.read_private(folder, "assertion.key", 100)
    return True


@ON_WINDOWS
def test_windows_names_the_signed_in_user():
    assert windows_private.current_user().startswith("S-1-5-21-")


@ON_WINDOWS
def test_each_thing_the_reader_asks_of_a_key_file_holds_for_one_the_lab_made(client):
    kernel = windows_private._windows()[0]
    folder, _ = windows_private._open(client, folder=True)
    file, information = windows_private._open(client / "assertion.key", folder=False)
    try:
        assert not information.attributes & 0x410, hex(information.attributes)
        assert information.links == 1
        assert private_to(windows_private.describe(file), windows_private.current_user()), \
            (windows_private.describe(file), windows_private.current_user())
        assert os.path.normcase(windows_private._where(file)) == os.path.normcase(
            os.path.join(windows_private._where(folder), "assertion.key"))
    finally:
        kernel.CloseHandle(file)
        kernel.CloseHandle(folder)


@ON_WINDOWS
def test_what_the_lab_makes_is_private_and_can_be_read(client):
    user = windows_private.current_user()
    assert windows_private.read_private(client, "assertion.key", 100) == b"KEY"
    assert windows_private.read_private(client, "assertion.key", 2) == b"KE"
    assert windows_private.is_private(client, folder=True)
    assert windows_private.is_private(client / "assertion.key", folder=False)
    handle, _ = windows_private._open(client / "assertion.key", folder=False)
    try:
        described = windows_private.describe(handle)
    finally:
        windows_private._windows()[0].CloseHandle(handle)
    assert described.owner == user and described.listed and not described.inherits
    assert sorted(described.entries) == sorted(
        ("allow", who, False) for who in (user, SYSTEM, ADMINISTRATORS))


@ON_WINDOWS
def test_a_folder_made_the_ordinary_way_is_not_private(tmp_path):
    folder = tmp_path / "client"
    folder.mkdir()
    (folder / "assertion.key").write_bytes(b"KEY")
    assert not windows_private.is_private(folder, folder=True)
    assert not windows_private.is_private(folder / "assertion.key", folder=False)
    assert refused(folder)


@ON_WINDOWS
@pytest.mark.parametrize("what", ["folder", "file"])
def test_an_entry_for_everyone_is_refused(client, what):
    icacls(client if what == "folder" else client / "assertion.key", "/grant", "*S-1-1-0:R")
    assert refused(client)


@ON_WINDOWS
@pytest.mark.parametrize("what", ["folder", "file"])
def test_entries_taken_from_the_folder_above_are_refused(client, what):
    icacls(client if what == "folder" else client / "assertion.key", "/inheritance:e")
    assert refused(client)


@ON_WINDOWS
@pytest.mark.parametrize("what", ["folder", "file"])
def test_another_owner_is_refused(client, what):
    try:
        icacls(client if what == "folder" else client / "assertion.key", "/setowner", "*S-1-5-32-544")
    except subprocess.CalledProcessError:
        pytest.skip("this user may not give a file away")
    assert refused(client)


@ON_WINDOWS
def test_a_key_file_with_a_second_name_is_refused(client, tmp_path):
    os.link(client / "assertion.key", tmp_path / "second-name")
    assert refused(client)


@ON_WINDOWS
def test_a_junction_to_a_private_folder_is_refused(client, tmp_path):
    link = tmp_path / "link"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(client)], check=True, capture_output=True)
    assert refused(link)
    # Through its own name the folder is still accepted.
    assert windows_private.read_private(client, "assertion.key", 100) == b"KEY"


@ON_WINDOWS
def test_a_key_file_that_is_a_link_is_refused(client, tmp_path):
    with windows_private.create_private_file(tmp_path / "elsewhere.key") as file:
        file.write(b"OTHER")
    (client / "assertion.key").unlink()
    try:
        os.symlink(tmp_path / "elsewhere.key", client / "assertion.key")
    except OSError:
        pytest.skip("this user may not make symbolic links")
    # The link itself is made as private as a key, so that being a link is all that is wrong with it.
    user = "*" + windows_private.current_user()
    icacls(client / "assertion.key", "/L", "/setowner", user)
    icacls(client / "assertion.key", "/L", "/inheritance:r", "/grant:r", f"{user}:F")
    handle, _ = windows_private._open(client / "assertion.key", folder=False)
    try:
        assert private_to(windows_private.describe(handle), windows_private.current_user())
    finally:
        windows_private._windows()[0].CloseHandle(handle)
    assert refused(client)


@ON_WINDOWS
def test_a_missing_folder_or_key_is_refused(client, tmp_path):
    assert refused(tmp_path / "absent")
    (client / "assertion.key").unlink()
    assert refused(client)
    windows_private.make_private_folder(client / "assertion.key")
    assert refused(client)


@ON_WINDOWS
def test_a_private_file_is_never_made_over_something_that_is_there(client, tmp_path):
    with pytest.raises(FileExistsError):
        windows_private.create_private_file(client / "assertion.key")
    with pytest.raises(FileExistsError):
        windows_private.make_private_folder(client)
    assert (client / "assertion.key").read_bytes() == b"KEY"


@ON_WINDOWS
def test_the_key_set_up_makes_a_folder_the_reader_accepts(tmp_path):
    import lab_exchange
    public = tmp_path / "public"
    public.mkdir()
    lab_exchange.provision(tmp_path / "exchanger", public)
    assert lab_exchange.read_client_key(tmp_path / "exchanger").startswith(b"-----BEGIN PRIVATE KEY-----")
    listed = subprocess.run(["icacls", str(tmp_path / "exchanger" / "assertion.key")],
                            check=True, capture_output=True, text=True).stdout
    assert "(I)" not in listed and listed.count("(F)") == 3
