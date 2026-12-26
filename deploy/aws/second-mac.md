# A second Mac

Part of [the lab's servers on AWS](README.md). Its first two parts come before that
page's step 2, because a host takes a second machine's public values only when it is created.

Optional. A second Mac can use the same two hosts at the same time, with a tunnel key,
a client key and an allowed address of its own. Its person signs in as the lab's
second user, `synthetic-analyst`
([what differs between the two users](../../docs/concepts/two-users.md)). The
person who creates the hosts is called the owner here.

The second Mac's public values are given when the hosts are created, so do the
first two parts below before [step 2](README.md#2-create-the-hosts). Nothing secret
travels in either direction. What matters is that nothing is swapped on the way:
whoever's keys the hosts are given can use the lab. Carry the files by a means you
trust.

**On the second Mac**, with the repository at the same commit and `uv sync` done,
do [step 1](README.md#1-make-the-sessions-keys-on-the-mac) as written, load the paths, and
collect what the owner needs:

```sh
mkdir "$aws_work/for-the-owner"
cp "$aws_work/tunnel.pub" "$aws_work/as-public/exchange-client-jwks.json" "$aws_work/for-the-owner/"
curl --silent --fail https://checkip.amazonaws.com > "$aws_work/for-the-owner/address"
ssh-keygen -l -f "$aws_work/tunnel.pub"
echo "Give the owner the folder $aws_work/for-the-owner"
```

The folder holds the tunnel key's public half, the client key's public file and
this Mac's public address. Run the block on the network the Mac will use for
the session: the address is that network's, and a phone's hotspot can give a
different one each time it is joined. The line starting `256 SHA256:` is the tunnel key's
fingerprint; tell it to the owner separately from the folder.

**On the owner's Mac**, before writing the parameters in step 2, put that folder
in the session's folder under the name `second`, and print the fingerprint of the
key that arrived:

```sh
ssh-keygen -l -f "$aws_work/second/tunnel.pub"
```

It must be the one the second person read out. Give all three values or none:
the folder as it arrived has all three. Two Macs behind one router have the same
public address; that is fine, and each host then keeps its one firewall rule for laptops. Then
do step 2: the parameters
block now ends its line with `second Mac:` and that Mac's address. After
[step 3](README.md#3-check-the-hosts-identities), give the second person both hosts' addresses,
each with the `SHA256:` fingerprint you compared there.

**On the second Mac again**, save the two addresses and ask each host for its
key:

```sh
printf "The identity host's address: "
read -r identity_host
```

Type the identity host's address as the owner gave it and press Return. Then
the same for the gateway host:

```sh
printf "The gateway host's address: "
read -r gateway_host
```

Type it and press Return. Then:

```sh
printf 'export identity_host=%q\nexport gateway_host=%q\n' "$identity_host" "$gateway_host" \
  >> "${LAB_HOME:-$HOME/secure-claude-lab}/aws.env"
ssh-keyscan -t ed25519 "$identity_host" "$gateway_host" 2>/dev/null > "$aws_work/known_hosts"
ssh-keygen -l -f "$aws_work/known_hosts"
```

It prints one line for each host, with the host's address in it. Each line's
`SHA256:` value must be the one the owner gave you for that host. If one is
not, stop. Then
do [step 4](README.md#4-open-the-tunnels) and
[step 5](README.md#5-run-claude-code-through-the-broker) as written, signing in as
`synthetic-analyst`. The broker's run lists two tools for this user:

```text
MCP tools: mcp__lab__lab_add, mcp__lab__lab_echo
MOCK_TOOL_OK — lab_echo returned: {"result":"MOCK_TOOL_CALL"}
```

The second Mac needs no AWS access and runs no `aws` command. When the owner
deletes the stack, remove the session's files there too, with the last block of
[step 6](README.md#6-delete-everything).

A key belongs to a Mac, not to a person: see
[what this does and does not protect](README.md#what-this-does-and-does-not-protect).

The second machine can be a Windows 11 laptop instead:
[A Windows laptop joining the AWS hosts](README-windows.md) has its side in
PowerShell. The owner's side is the one above.
