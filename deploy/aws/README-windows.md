# A Windows laptop joining the AWS host

A Windows 11 laptop can be the lab's second machine: the broker and Claude Code
run on it, natively, from PowerShell, and everything else is on
[the AWS host](README.md) that a Mac created. This page is the Windows form of
[A second Mac](README.md#a-second-mac); the owner's side of it is unchanged.
[The laptop side on Windows](../../docs/concepts/windows-laptop.md) shows what is
the same as on a Mac and what differs.

The laptop needs no AWS access and runs no `aws` command. Nothing secret leaves
it or arrives on it: it sends two public keys and its public address, and is
given the host's address and a fingerprint.

What Windows does not do yet: the hardware signer (`--secure-signer` is refused),
any server component, and creating or deleting the host
([limits](../../docs/limitations.md)).

## Before you start

- Windows 11, with an ordinary PowerShell window, not one opened as administrator.
- `git`, [`uv`](https://docs.astral.sh/uv/) and Claude Code installed, so that
  `git --version`, `uv --version` and `claude --version` each print a version.
- The OpenSSH client that comes with Windows 11: `ssh -V` prints a version.
- The repository at the same commit as the owner's Mac, with `uv sync` done in it.
- A user folder whose path has no space in it. One with a space was not tried,
  and the tunnel command below would need its file names quoted differently.

Run every block from the repository's folder unless it says otherwise.

## 1. Make the session's keys

Two key pairs, as on a Mac: an SSH key for the tunnels and the broker's client
key. Only their public halves leave the laptop.

```powershell
$repo = (Get-Location).Path
$lab = Join-Path $HOME "secure-claude-lab"
$work = Join-Path $lab ("aws." + (Get-Date -Format "yyyyMMdd-HHmmss"))
New-Item -ItemType Directory -Force "$work\as-public", "$work\ca" | Out-Null
Set-Content -Encoding utf8 "$lab\aws-repo.txt" $repo
Set-Content -Encoding utf8 "$lab\aws-work.txt" $work
ssh-keygen -q -t ed25519 -C secure-claude-lab-tunnel -f "$work\tunnel"
```

`ssh-keygen` asks for a passphrase twice. Press Enter both times: the key lives
for one session and is deleted with it. Then the client key:

```powershell
cd "$repo\components\oauth-as"
uv run python lab_exchange.py init-client "$work\exchanger" "$work\as-public"
cd $repo
```

`init-client` makes the folder `exchanger` and the key in it private to you: the
only entries on their access lists are you, the system and the Administrators
group, and nothing is taken from the folder above. The broker refuses a key that
is not kept this way.

In every new PowerShell window you open for the steps below, load the two paths:

```powershell
$repo = Get-Content "$HOME\secure-claude-lab\aws-repo.txt"
$work = Get-Content "$HOME\secure-claude-lab\aws-work.txt"
cd $repo
```

## 2. Give the owner the public values

Run this on the network the laptop will use for the session: the address is that
network's.

```powershell
New-Item -ItemType Directory "$work\for-the-owner" | Out-Null
Copy-Item "$work\tunnel.pub", "$work\as-public\exchange-client-jwks.json" "$work\for-the-owner"
curl.exe --silent --fail --output "$work\for-the-owner\address" https://checkip.amazonaws.com
ssh-keygen -l -f "$work\tunnel.pub"
echo "Give the owner the folder $work\for-the-owner"
```

Carry the folder to the owner by a means you trust, and tell them the line
starting `256 SHA256:` separately. The owner then follows
[A second Mac](README.md#a-second-mac) from "On the owner's Mac", creates the
host, and gives you the host's address and its `SHA256:` fingerprint.

## 3. Check the host's identity

Put the address the owner gave you in place of `HOST-ADDRESS`:

```powershell
$hostAddress = "HOST-ADDRESS"
Set-Content -Encoding ascii "$HOME\secure-claude-lab\aws-host.txt" $hostAddress
ssh-keyscan -t ed25519 $hostAddress 2>$null | Out-File -Encoding ascii "$work\known_hosts"
ssh-keygen -l -f "$work\known_hosts"
```

The `SHA256:` value must be the one the owner gave you. If it is not, stop.

## 4. Open the tunnels

In a PowerShell window of its own, after loading the paths. It prints nothing and
stays in the foreground; stop it with Ctrl-C when you are done.

```powershell
$hostAddress = Get-Content "$HOME\secure-claude-lab\aws-host.txt"
ssh -N -i "$work\tunnel" -o IdentitiesOnly=yes -o "UserKnownHostsFile=$work\known_hosts" -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:8080:127.0.0.1:8080 -L 127.0.0.1:8081:127.0.0.1:8081 -L 127.0.0.1:8082:127.0.0.1:8082 -L 127.0.0.1:8083:127.0.0.1:8083 -L 127.0.0.1:8090:127.0.0.1:8090 "lab-tunnel@$hostAddress"
```

In another window, after loading the paths, fetch the four public
certificate-authority files through the tunnel and ask each service whether it is
up:

```powershell
foreach ($name in "keycloak", "as", "gateway", "mcp") {
  curl.exe --fail --silent --output "$work\ca\$name-ca.pem" "http://127.0.0.1:8090/$name-ca.pem"
}
Get-ChildItem "$work\ca" -Name
curl.exe --fail --silent --output NUL --ssl-no-revoke --cacert "$work\ca\keycloak-ca.pem" https://127.0.0.1:8080/realms/claude-security-lab/.well-known/openid-configuration
if ($?) { echo "Keycloak is ready" }
curl.exe --fail --silent --ssl-no-revoke --cacert "$work\ca\as-ca.pem" https://127.0.0.1:8081/.well-known/oauth-authorization-server
curl.exe --fail --silent --ssl-no-revoke --cacert "$work\ca\gateway-ca.pem" https://127.0.0.1:8082/health
curl.exe --fail --silent --ssl-no-revoke --cacert "$work\ca\mcp-ca.pem" https://127.0.0.1:8083/health
```

Write `curl.exe`, not `curl`: in Windows PowerShell the short name is another
command. `--ssl-no-revoke` is there because Windows' own `curl.exe` otherwise asks
whether each certificate was revoked, and the lab's certificates name nowhere to
ask.

## 5. Run Claude Code through the broker

Sign in as `synthetic-analyst` with password `synthetic-local-only` when the
browser opens.

```powershell
cd "$repo\components\broker"
uv run python broker.py "$work\exchanger" --keycloak-ca "$work\ca\keycloak-ca.pem" --as-ca "$work\ca\as-ca.pem" --gateway-ca "$work\ca\gateway-ca.pem" --mcp-gateway-ca "$work\ca\mcp-ca.pem"
```

After the broker's log lines, it ends with:

```text
MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

Leave out `--mcp-gateway-ca` and its file for the model alone; the run then ends
with `MOCK_OK — Local inference working`. Add `--interactive` to either command
to type to Claude Code yourself; the broker's log then goes to a file if you end
the command with `2> "$work\broker.log"`. Windows PowerShell 5.1 wraps the
file's first line in an error report; the rest is the log as written. Leave a session with Ctrl-C twice, or
close the window: either way the broker ends Claude Code and everything it
started, and removes the session's folder.

## 6. Remove the session's files

When the owner has deleted the host:

```powershell
Remove-Item -Recurse -Force $work
Remove-Item "$HOME\secure-claude-lab\aws-repo.txt", "$HOME\secure-claude-lab\aws-work.txt", "$HOME\secure-claude-lab\aws-host.txt"
```

## If something fails

- *The broker ends at once with `event=session_failed`*, before any browser
  opens: it prints no reason, as on a Mac. The likely one is that the client
  key's folder or file is not private as `init-client` made it, or is not the
  one `init-client` made. Make a new one with step 1; do not repair the old.
- *`--secure-signer is not available on Windows yet`*: leave the option out.
- *`ssh` says `Permission denied (publickey)`*: the owner's host was created
  without this laptop's tunnel key, or with another one. Compare the fingerprint
  from step 2 with what the owner saw.
- *Every port looks closed*: the host admits only the address that was in
  `for-the-owner\address`. A laptop that changed network has a new one.
