# A Windows laptop joining the AWS hosts

A Windows 11 laptop can be the lab's second machine: the broker and Claude Code
run on it, natively, from PowerShell, and everything else is on
[the two AWS hosts](README.md) that a Mac created. This page is the Windows form of
[A second Mac](second-mac.md); the owner's side of it is unchanged.
[The laptop side on Windows](../../docs/concepts/windows-laptop.md) shows what is
the same as on a Mac and what differs.

The laptop needs no AWS access and runs no `aws` command. Nothing secret leaves
it or arrives on it: it sends two public keys and its public address, and is
given each host's address and fingerprint.

Last run on 2026-12-13, with the key in the TPM, the mock model and then a real
model on Bedrock
([record](../../workflow/releases/0.15.0/windows-tpm-helper/live-run.md)).
That was with one AWS host. Steps 3 and 4 below are for two, as the stack makes
them since release 0.20.0, and have not been tried on Windows.

Each host turns itself off 3 hours after the owner created it and is not
started again: do every step here in one sitting with the owner.

What Windows does not do: any server component, and creating or deleting the
hosts ([limits](../../docs/limitations.md)). The DPoP key can be kept in the
laptop's Trusted Platform Module (TPM): see
[the key in the TPM](#the-key-in-the-tpm) below.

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
[A second Mac](second-mac.md) from "On the owner's Mac", creates the
hosts, and gives you two addresses, the identity host's and the gateway host's,
each with its `SHA256:` fingerprint.

## 3. Check the hosts' identities

Put the two addresses the owner gave you in place of `IDENTITY-HOST-ADDRESS`
and `GATEWAY-HOST-ADDRESS`:

```powershell
$identityHost = "IDENTITY-HOST-ADDRESS"
$gatewayHost = "GATEWAY-HOST-ADDRESS"
Set-Content -Encoding ascii "$HOME\secure-claude-lab\aws-identity-host.txt" $identityHost
Set-Content -Encoding ascii "$HOME\secure-claude-lab\aws-gateway-host.txt" $gatewayHost
ssh-keyscan -t ed25519 $identityHost $gatewayHost 2>$null | Out-File -Encoding ascii "$work\known_hosts"
ssh-keygen -l -f "$work\known_hosts"
```

It prints one line for each host, with the host's address in it. Each line's
`SHA256:` value must be the one the owner gave you for that host. If one is not,
stop.

## 4. Open the tunnels

Two tunnels, one to each host, each in a PowerShell window of its own, after
loading the paths. Each prints nothing and stays in the foreground; stop it with
Ctrl-C when you are done.

To the identity host, for Keycloak, the authorization server and that host's
public files:

```powershell
$identityHost = Get-Content "$HOME\secure-claude-lab\aws-identity-host.txt"
ssh -N -i "$work\tunnel" -o IdentitiesOnly=yes -o "UserKnownHostsFile=$work\known_hosts" -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:8080:127.0.0.1:8080 -L 127.0.0.1:8081:127.0.0.1:8081 -L 127.0.0.1:8090:127.0.0.1:8090 "lab-tunnel@$identityHost"
```

To the gateway host, for the two gateways and that host's public files, which
the laptop reaches at its port 8091:

```powershell
$gatewayHost = Get-Content "$HOME\secure-claude-lab\aws-gateway-host.txt"
ssh -N -i "$work\tunnel" -o IdentitiesOnly=yes -o "UserKnownHostsFile=$work\known_hosts" -o StrictHostKeyChecking=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -L 127.0.0.1:8082:127.0.0.1:8082 -L 127.0.0.1:8083:127.0.0.1:8083 -L 127.0.0.1:8091:127.0.0.1:8090 "lab-tunnel@$gatewayHost"
```

In a third window, after loading the paths, fetch the four public
certificate-authority files through the tunnels and ask each service whether it is
up:

```powershell
foreach ($name in "keycloak", "as") {
  curl.exe --fail --silent --output "$work\ca\$name-ca.pem" "http://127.0.0.1:8090/$name-ca.pem"
}
foreach ($name in "gateway", "mcp") {
  curl.exe --fail --silent --output "$work\ca\$name-ca.pem" "http://127.0.0.1:8091/$name-ca.pem"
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

### With a real model

When the owner has switched the host to Amazon Bedrock
([how](bedrock.md)), the command above no longer
works as written: add `--text-only --model lab-claude-text`. With the route
set for tool use:

```powershell
uv run python broker.py "$work\exchanger" --keycloak-ca "$work\ca\keycloak-ca.pem" --as-ca "$work\ca\as-ca.pem" --gateway-ca "$work\ca\gateway-ca.pem" --mcp-gateway-ca "$work\ca\mcp-ca.pem" --text-only --model lab-claude-text
```

It ends with the tools and the model's own words, which differ from run to run
but hold `LAB_TOOL_CALL`. `--secure-signer` and `--interactive` are added to
this command as to the other.

## The key in the TPM

Without this step the session's DPoP key is a software key in the broker's
memory. With it, the key is made in the laptop's TPM and cannot be copied off the
laptop. It needs a TPM 2.0, which a Windows 11 laptop has, and nothing installed:
the helper is built with the C# compiler that is part of Windows.

Build the helper once. It prints nothing when it works:

```powershell
cd "$repo\components\broker"
New-Item -ItemType Directory -Force .env.native | Out-Null
uv run python native\build_signer.py -o .env.native\secure-signer.exe
```

Then add one option to the broker's command of step 5:

```powershell
uv run python broker.py "$work\exchanger" --keycloak-ca "$work\ca\keycloak-ca.pem" --as-ca "$work\ca\as-ca.pem" --gateway-ca "$work\ca\gateway-ca.pem" --mcp-gateway-ca "$work\ca\mcp-ca.pem" --secure-signer "$PWD\.env.native\secure-signer.exe"
```

The broker's log then has `event=hardware_signer_selected`. Locking the screen
ends the session, as on a Mac. What the TPM gives, and where it differs from a
Mac's Secure Enclave, is in
[the helper's page](../../components/broker/native/README.md#on-windows-the-tpm).

## 6. Remove the session's files

When the owner has deleted the host:

```powershell
Remove-Item -Recurse -Force $work
Remove-Item "$HOME\secure-claude-lab\aws-repo.txt", "$HOME\secure-claude-lab\aws-work.txt", "$HOME\secure-claude-lab\aws-identity-host.txt", "$HOME\secure-claude-lab\aws-gateway-host.txt"
```

## If something fails

- *The broker ends at once with `event=session_failed`*, before any browser
  opens: the line before it, `The broker stopped: …`, says why. If it is the
  client key, its folder or file is not private as `init-client` made it, or is
  not the one `init-client` made. Make a new one with step 1; do not repair the old.
- *With `--secure-signer`, the broker ends at once with `event=session_failed`*
  and no `hardware_signer_selected` line: the helper did not start. Run it by
  itself, `.env.native\secure-signer.exe`. A helper that can work waits and
  prints nothing: end it by pressing Ctrl-Z and then Enter. Do this in a new
  PowerShell window: in one where a session was ended for you, Ctrl-Z can
  arrive as other characters, and the helper then ends with the same word. One that cannot
  prints `secure_signer_unavailable` at once; the laptop's TPM may be turned
  off in its firmware settings.
- *`ssh` says `Permission denied (publickey)`*: the owner's host was created
  without this laptop's tunnel key, or with another one. Compare the fingerprint
  from step 2 with what the owner saw.
- *Every port looks closed*: the host admits only the address that was in
  `for-the-owner\address`. A laptop that changed network has a new one.
