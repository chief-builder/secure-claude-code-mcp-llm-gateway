# Trial: can a stack carry public pieces from one host to the next?

Part of the task [two-host-stack](../spec.md). The owner runs it; nothing here
uses anyone's AWS credentials but theirs. Status: **run on 2026-12-26; all four answers are yes** ([result](#result)).

[`template.yaml`](template.yaml) makes two bare hosts and nothing of the lab on
them. It costs a few cents and takes about five minutes. It answers what the
real template will rely on and what nobody has tried on AWS:

1. **Does the stack carry the pieces?** The first host makes a throwaway SSH
   key and a throwaway certificate, of the kinds and sizes the identity host
   hands over, and signals their public halves to the stack (a CloudFormation
   *wait condition*: a place in a stack that waits for a message from a host
   and keeps the message). The stack writes them into the second host's start-up
   data. The trial compares what was sent with what arrived, by length and
   checksum. AWS's pages give no size limit for such a message.
2. **Can the second host be given its private address in advance?** The
   identity host is made first and must be told where the gateway host will be.
   The trial asks for one fixed address in a default subnet and checks that the
   host got it, and still got a public address.
3. **Does the first host reach the second on the SSH port**, by a firewall rule
   that names the first host's security group, not an address?
4. **Is the lab's AWS user allowed all of it** with
   [`operator-policy.json`](../../../../../deploy/aws/operator-policy.json) as
   it is today?

## Run it

From the repository's folder, on this task's branch, in a terminal where the lab's
AWS user is set up ([how](../../../../../deploy/aws/lab-user.md)). No stack named
`secure-claude-lab` may exist.

```sh
export AWS_PROFILE=secure-claude-lab
trial=workflow/releases/0.20.0/two-host-stack/trial
image_id="$(aws ec2 describe-images --owners amazon \
  --filters 'Name=name,Values=al2023-ami-2023.*-kernel-6.1-x86_64' 'Name=state,Values=available' \
  --query 'sort_by(Images, &CreationDate)[-1].ImageId' --output text)"
subnet_id="$(aws ec2 describe-subnets --filters Name=default-for-az,Values=true \
  --query 'sort_by(Subnets, &AvailabilityZone)[0].SubnetId' --output text)"
subnet_range="$(aws ec2 describe-subnets --subnet-ids "$subnet_id" \
  --query 'Subnets[0].CidrBlock' --output text)"
second_address="$(python3 -c 'import ipaddress, sys; print(ipaddress.ip_network(sys.argv[1])[200])' "$subnet_range")"
echo "Image: $image_id - subnet: $subnet_id ($subnet_range) - second host's address: $second_address"
```

The line must show an image (`ami-…`), a subnet (`subnet-…`) and an address inside
the subnet's range. If it does not, stop and send what it printed.

Check that AWS accepts the template. This creates nothing.

```sh
aws cloudformation validate-template --template-body "file://$trial/template.yaml" \
  --query Description --output text
```

Create the stack and wait:

```sh
aws cloudformation create-stack --stack-name secure-claude-lab \
  --template-body "file://$trial/template.yaml" \
  --parameters "ParameterKey=ImageId,ParameterValue=$image_id" \
  "ParameterKey=SubnetId,ParameterValue=$subnet_id" \
  "ParameterKey=SecondAddress,ParameterValue=$second_address" \
  --tags Key=project,Value=secure-claude-lab
aws cloudformation wait stack-create-complete --stack-name secure-claude-lab \
  && echo "Stack created"
```

If it printed "Stack created", read the three answers:

```sh
aws cloudformation describe-stacks --stack-name secure-claude-lab \
  --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' --output text
```

If the wait failed instead, the stack has removed what it made. Read why:

```sh
aws cloudformation describe-stack-events --stack-name secure-claude-lab \
  --query "StackEvents[?contains(ResourceStatus, 'FAILED')].[LogicalResourceId,ResourceStatusReason]" \
  --output text
```

Either output is the trial's result: paste it into the session. Nothing in it is
secret. The keys are throwaway, only their public halves are shown, and both hosts
are deleted in the next step.

## Delete everything

```sh
aws cloudformation delete-stack --stack-name secure-claude-lab
aws cloudformation wait stack-delete-complete --stack-name secure-claude-lab \
  && echo "Stack deleted"
```

Each of these must print nothing:

```sh
aws ec2 describe-instances --filters Name=tag:project,Values=secure-claude-lab \
  Name=instance-state-name,Values=pending,running,stopping,stopped \
  --query 'Reservations[].Instances[].InstanceId' --output text
aws ec2 describe-volumes --filters Name=tag:project,Values=secure-claude-lab \
  --query 'Volumes[].VolumeId' --output text
aws ec2 describe-security-groups --filters Name=tag:project,Values=secure-claude-lab \
  --query 'SecurityGroups[].GroupId' --output text
```

Both hosts also power themselves off after 30 minutes, whatever happens.

## What a good result looks like

- `FirstSays` and `SecondSays` name the same number of characters and the same
  checksum, and `SecondSays` begins `names pieces`.
- `SecondSays` gives the private address that was asked for, and "has a public
  address".
- `FirstSays` ends "reached at its private address".

## What the trial does not show

The lab's own set-up on either host, the tunnel between them, a laptop's
tunnels, and a role for Bedrock. Those are the rehearsal's (in containers) and
the live run's ([two-host-live-run](../../../../ROADMAP.md)).

## Result

Run by the owner on 2026-12-26 in `us-east-1`, as the lab's AWS user, with the
operator policy as it is on `main`. The stack was created at the first attempt
and nothing was refused. Afterwards the stack was deleted and the three checks
printed nothing.

| Question | Answer | What showed it |
|---|---|---|
| Does the stack carry the pieces? | Yes | The first host sent 1,562 characters; the second was given 1,562 characters with the same checksum (`48c561b1…8f5d03`), under the name `pieces`: an SSH public key and a certificate of 1,472 characters in base64 |
| Can the second host be given its private address in advance? | Yes | Asked for `172.31.0.200` in the default subnet `172.31.0.0/20`, got it, and has a public address |
| Does the first host reach the second on the SSH port? | Yes | Reached at the private address on the fourth attempt, by the rule that names the first host's security group |
| Is the lab's AWS user allowed all of it? | Yes | No permission was added |

What the stack keeps of the message, read from its output `Carried`: JSON text
with one name, `{"pieces":"ssh-ed25519 … lab-link|…"}`, exactly as sent.

One thing met on the way, not about the trial: the first command was refused
with `AuthFailure` by EC2 while `aws sts get-caller-identity` accepted the same
key. Run again a little later, it worked.
