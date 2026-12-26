"""The AWS template's rules, checked without AWS.

The template is the only thing between the lab's keys and the internet, so the
rules that matter are pinned here: one way in to each host, a role that can do one
thing and that only the gateway host has, an encrypted disk, no secret among the
parameters, and the one path by which anything passes from the identity host to
the gateway host.
"""

import copy
import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "aws"
TEMPLATE = yaml.safe_load((DEPLOY / "template.yaml").read_text())


# The exact text each public value must match before it reaches a root start-up
# script, where it is placed inside double quotes. Loosening one is a decision, not
# an edit: change it here too.
PATTERNS = {'AdminPublicKey': '^$|^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$',
 'ClientPublicKey': '^[A-Za-z0-9+/=]{100,3000}$',
 'Commit': '^[0-9a-f]{40}$',
 'GatewayAddress': '^([0-9]{1,3}\\.){3}[0-9]{1,3}$',
 'OwnerAddress': '^([0-9]{1,3}\\.){3}[0-9]{1,3}/32$',
 'Repository': '^https://github\\.com/[A-Za-z0-9._/-]+\\.git$',
 'TunnelPublicKey': '^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$',
 # A second Mac's three values: each its twin's pattern, or empty.
 'SecondAddress': '^$|^([0-9]{1,3}\\.){3}[0-9]{1,3}/32$',
 'SecondClientPublicKey': '^$|^[A-Za-z0-9+/=]{100,3000}$',
 'SecondTunnelPublicKey': '^$|^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$'}

TYPES = {"OwnerAddress": "String", "TunnelPublicKey": "String", "AdminPublicKey": "String",
         "ClientPublicKey": "String", "Commit": "String", "Repository": "String",
         "ModelArns": "CommaDelimitedList", "InstanceType": "String", "ImageId": "AWS::EC2::Image::Id",
         "SecondAddress": "String", "SecondTunnelPublicKey": "String", "SecondClientPublicKey": "String",
         "SubnetId": "AWS::EC2::Subnet::Id", "GatewayAddress": "String"}

# The two start-up scripts, pinned whole. Each runs as root and decides what the
# stack takes for success, so any change is made on purpose and its value changed
# with it.
START_UP_SHA256 = {"Identity": "20ff2ce9ea912e130998aad326d21b7d9493ad7a6116c2c3102dbfdc005c6875", "Gateway": "18fe837150e02fd72dad71f38d1dfb6ac47d1ec947f7d645269ba1f4fb2b8c87"}

LAUNCH_SETTINGS = ['BlockDeviceMappings',
 'CreditSpecification',
 'ImageId',
 'InstanceInitiatedShutdownBehavior',
 'InstanceType',
 'KeyName',
 'MetadataOptions',
 'TagSpecifications',
 'UserData']

KINDS = {"IdentityGroup": "AWS::EC2::SecurityGroup", "GatewayGroup": "AWS::EC2::SecurityGroup",
         "Role": "AWS::IAM::Role", "InstanceProfile": "AWS::IAM::InstanceProfile", "KeyPair": "AWS::EC2::KeyPair",
         "IdentityLaunchTemplate": "AWS::EC2::LaunchTemplate", "GatewayLaunchTemplate": "AWS::EC2::LaunchTemplate",
         "IdentityInstance": "AWS::EC2::Instance", "GatewayInstance": "AWS::EC2::Instance",
         "PiecesHandle": "AWS::CloudFormation::WaitConditionHandle", "Pieces": "AWS::CloudFormation::WaitCondition"}

# The one place the identity host's message may be used: handed to the gateway
# host's start-up script as base64 the stack makes, so that nothing in the message
# can end a quotation there and run as a command.
MESSAGE = {"Fn::GetAtt": ["Pieces", "Data"]}
MESSAGE_AS_BASE64 = {"IdentityPieces": {"Fn::Base64": MESSAGE}}
# The line that builds the message. The rehearsal builds it with the same text.
# Lines each start-up script must have once: what makes a failed set-up a failed stack.
# The checksum notices any change, and whoever changes the script changes the checksum
# too; these say what must still be there afterwards.
SCRIPT_LINES = {
    "Identity": ["  set -e", 'GATEWAY_ADDRESS="${GatewayAddress}" bash deploy/aws/host-setup.sh identity',
                 "  test -s /opt/lab/public/link-key.pub", "  test -s /opt/lab/public/as-ca.pem",
                 ")\nstatus=$?", 'if [ "$status" = 0 ]; then',
                 """  /opt/aws/bin/cfn-signal --id pieces --data "$pieces" '${PiecesHandle}'\nelse""",
                 """  /opt/aws/bin/cfn-signal --exit-code "$status" --id pieces '${PiecesHandle}'\nfi"""],
    "Gateway": ["  set -e", '  IDENTITY_PIECES="${IdentityPieces}" bash deploy/aws/host-setup.sh gateway', ")\nfinish $?",
                '  /opt/aws/bin/cfn-signal --exit-code "$1" --stack "${AWS::StackName}" --resource GatewayInstance --region "${AWS::Region}"'],
}
MESSAGE_LINE = 'pieces="$(cat /opt/lab/public/link-key.pub)|$(base64 -w 0 /opt/lab/public/as-ca.pem)"'


def start_up(template, host):
    """The host's start-up script, and the values the stack puts into it beyond its parameters."""
    script = template["Resources"][host + "LaunchTemplate"]["Properties"]["LaunchTemplateData"]["UserData"]["Fn::Base64"]["Fn::Sub"]
    return (script, {}) if isinstance(script, str) else (script[0], script[1])


def problems(template):
    """Every rule the template breaks, as a list of short sentences."""
    found = []
    resources, parameters = template["Resources"], template["Parameters"]
    if {name: resource.get("Type") for name, resource in resources.items()} != KINDS:
        found.append("the resources are not exactly the eleven expected, each of its kind")
        return found
    properties = {name: resource.get("Properties", {}) for name, resource in resources.items()}

    way_in = {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "CidrIp": {"Ref": "OwnerAddress"}}
    second_way_in = {"Fn::If": ["HasSecondAddress", {**way_in, "CidrIp": {"Ref": "SecondAddress"}}, {"Ref": "AWS::NoValue"}]}
    from_identity = {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                     "SourceSecurityGroupId": {"Fn::GetAtt": ["IdentityGroup", "GroupId"]}}
    if properties["IdentityGroup"].get("SecurityGroupIngress") != [way_in, second_way_in]:
        found.append("the way in to the identity host is not exactly SSH from the owner's address, and from a second Mac's when one is named")
    if properties["GatewayGroup"].get("SecurityGroupIngress") != [way_in, second_way_in, from_identity]:
        found.append("the way in to the gateway host is not exactly SSH from the laptops' addresses and from the identity host's group")
    for name in ("IdentityGroup", "GatewayGroup"):
        group = properties[name]
        # EC2 refuses a description with any other character, an apostrophe included.
        if not re.fullmatch(r"[a-zA-Z0-9. _\-:/()#,@\[\]+=&;{}!$*]{1,255}", group.get("GroupDescription", "")):
            found.append("a security group's description has a character EC2 refuses")
        if set(group) != {"GroupDescription", "SecurityGroupIngress", "Tags"}:
            found.append("a security group sets something it should leave alone")
    for name in ("SecondAddress", "SecondTunnelPublicKey", "SecondClientPublicKey"):
        if parameters.get(name, {}).get("Default") != "":
            found.append(f"{name} is not optional")
    if not re.fullmatch(r"\^.*/32\$", parameters["OwnerAddress"]["AllowedPattern"]):
        found.append("the owner's address may be wider than one address")

    role = properties["Role"]
    trust = role["AssumeRolePolicyDocument"]["Statement"]
    if trust != [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"}, "Action": "sts:AssumeRole"}]:
        found.append("the role can be taken by something other than EC2")
    statements = [statement for policy in role.get("Policies", []) for statement in policy["PolicyDocument"]["Statement"]]
    invoke = {"Effect": "Allow", "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
              "Resource": {"Ref": "ModelArns"}}
    if statements != [invoke] or "ManagedPolicyArns" in role:
        found.append("the role allows more than calling the named model")
    if properties["InstanceProfile"] != {"Roles": [{"Ref": "Role"}]}:
        found.append("the instance profile does not hold exactly the one role")

    # An administrator's key exists only when one is given. With none, there is no key
    # pair and each host is launched without one, so ec2-user accepts no key.
    given = {"Fn::Not": [{"Fn::Equals": [{"Ref": "AdminPublicKey"}, ""]}]}
    # Two Macs behind one router have one address, and EC2 refuses the same rule twice.
    second = {"Fn::And": [{"Fn::Not": [{"Fn::Equals": [{"Ref": "SecondAddress"}, ""]}]},
                          {"Fn::Not": [{"Fn::Equals": [{"Ref": "SecondAddress"}, {"Ref": "OwnerAddress"}]}]}]}
    if template.get("Conditions") != {"HasAdminKey": given, "HasSecondAddress": second}:
        found.append("the conditions are not 'an administrator's key was given' and 'a second, different address was given'")
    if resources["KeyPair"].get("Condition") != "HasAdminKey":
        found.append("a key pair is made even when no administrator's key is given")
    if properties["KeyPair"].get("PublicKeyMaterial") != {"Ref": "AdminPublicKey"}:
        found.append("the key pair is not made from the administrator's public key")
    if properties["KeyPair"].get("KeyName") != {"Fn::Sub": "${AWS::StackName}-admin"}:
        found.append("the administrator's key pair is not named after the stack")
    if parameters.get("AdminPublicKey", {}).get("Default") != "" or "Default" in parameters.get("TunnelPublicKey", {}):
        found.append("the administrator's key is not optional, or the tunnel key is")

    tagged = [properties["IdentityGroup"], properties["GatewayGroup"], role, properties["KeyPair"]]
    for host, group, extra in (("Identity", "IdentityGroup", {}),
                               ("Gateway", "GatewayGroup", {"PrivateIpAddress": {"Ref": "GatewayAddress"}})):
        launch = properties[host + "LaunchTemplate"]
        data = launch.get("LaunchTemplateData", {})
        disks = data.get("BlockDeviceMappings", [])
        if disks != [{"DeviceName": "/dev/xvda", "Ebs": {"VolumeSize": 16, "VolumeType": "gp3", "Encrypted": True, "DeleteOnTermination": True}}]:
            found.append(f"{host}: the disk is not the image's own, 16 GB, encrypted and deleted with the host")
        if data.get("CreditSpecification") != {"CpuCredits": "standard"}:
            found.append(f"{host}: the host may run up charges for extra processor time")
        project = {"Key": "project", "Value": "secure-claude-lab"}
        name = {"Key": "Name", "Value": {"Fn::Sub": "${AWS::StackName}-" + host.lower()}}
        if data.get("TagSpecifications") != [{"ResourceType": "instance", "Tags": [project, name]}, {"ResourceType": "volume", "Tags": [project]}]:
            found.append(f"{host}: the host and its disk are not tagged as the guide and the check for leftovers expect")
        for line in SCRIPT_LINES[host]:
            if start_up(template, host)[0].count(line + "\n") != 1:
                found.append(f"{host}: the start-up script has no line, or more than one, saying: {line}")
        if data.get("MetadataOptions") != {"HttpEndpoint": "enabled", "HttpTokens": "required", "HttpPutResponseHopLimit": 1}:
            found.append(f"{host}: start-up data and role credentials are not limited to the token method and one hop")
        if data.get("InstanceInitiatedShutdownBehavior") != "stop":
            found.append(f"{host}: a shutdown from inside would not simply stop the host")
        if data.get("KeyName") != {"Fn::If": ["HasAdminKey", {"Ref": "KeyPair"}, {"Ref": "AWS::NoValue"}]}:
            found.append(f"{host}: the host is given a key pair other than the optional administrator's")
        if data.get("ImageId") != {"Ref": "ImageId"} or data.get("InstanceType") != {"Ref": "InstanceType"}:
            found.append(f"{host}: the image or the size is not the one named at creation")
        # Only the gateway host has the role. The identity host has none at all.
        profile = {"IamInstanceProfile": {"Arn": {"Fn::GetAtt": ["InstanceProfile", "Arn"]}}} if host == "Gateway" else {}
        if {key: value for key, value in data.items() if key == "IamInstanceProfile"} != profile:
            found.append(f"{host}: the host's role is not the one it should have: this template's for the gateway host, none for the identity host")
        if sorted(data) != sorted([*LAUNCH_SETTINGS, *profile]):
            found.append(f"{host}: a launch setting was added or removed")
        own = launch.get("TagSpecifications", [])
        if [item.get("ResourceType") for item in own] != ["launch-template"]:
            found.append(f"{host}: the launch template itself is not tagged")
        if set(launch) != {"TagSpecifications", "LaunchTemplateData"}:
            found.append(f"{host}: the launch template has a property beyond its tag and its settings")
        tagged += data.get("TagSpecifications", []) + own
        start, values = start_up(template, host)
        if "shutdown -h +180" not in start.split("(\n")[0].split("finish()")[0]:
            found.append(f"{host}: the power-off is not scheduled before anything else")
        if "set -x" in start or re.search(r"(?i)password|secret|token|private", start):
            found.append(f"{host}: the start-up script may write a secret to the start-up log")
        if hashlib.sha256(start.encode()).hexdigest() != START_UP_SHA256[host]:
            found.append(f"{host}: the start-up script changed")
        if values != (MESSAGE_AS_BASE64 if host == "Gateway" else {}):
            found.append(f"{host}: the stack puts something into the start-up script beyond the parameters and, on the gateway host, the message as base64")
        # The network settings are on the host itself, where the trial of 2026-12-26 set
        # them: one subnet for both, each in its own group, the gateway host at the
        # address the identity host was told.
        wanted = {"LaunchTemplate": {"LaunchTemplateId": {"Ref": host + "LaunchTemplate"},
                                     "Version": {"Fn::GetAtt": [host + "LaunchTemplate", "LatestVersionNumber"]}},
                  "SubnetId": {"Ref": "SubnetId"},
                  "SecurityGroupIds": [{"Fn::GetAtt": [group, "GroupId"]}], **extra}
        if properties[host + "Instance"] != wanted:
            found.append(f"{host}: the host is not made from its own launch settings at their latest version, in the one subnet and its own security group")
    if len(tagged) != 10 or not all({"Key": "project", "Value": "secure-claude-lab"} in item.get("Tags", []) for item in tagged):
        found.append("something the stack makes is not tagged with the project")
    for line in ('CLIENT_PUBLIC_KEY_2="${SecondClientPublicKey}"', 'TUNNEL_PUBLIC_KEY_2="${SecondTunnelPublicKey}"'):
        if line not in start_up(template, "Identity")[0]:
            found.append("a second Mac's key does not reach the identity host's script")

    # What passes from the identity host to the gateway host, and nothing besides.
    if resources["Pieces"] != {"Type": KINDS["Pieces"], "DependsOn": "IdentityInstance",
                               "Properties": {"Handle": {"Ref": "PiecesHandle"}, "Timeout": "1200", "Count": 1}}:
        found.append("the stack does not wait for exactly one message from the identity host, for 20 minutes")
    if resources["PiecesHandle"] != {"Type": KINDS["PiecesHandle"]}:
        found.append("the place the message is sent to is not a plain one of this stack")
    whole = json.dumps(template)
    if whole.count(json.dumps(MESSAGE)) != 1 or whole.count("PiecesHandle") != whole.count("'${PiecesHandle}'") + 2:
        found.append("the message, or the address it is sent to, is used somewhere besides the two start-up scripts")
    if resources["GatewayInstance"].get("CreationPolicy") != {"ResourceSignal": {"Count": 1, "Timeout": "PT20M"}}:
        found.append("the stack does not wait for the gateway host's own signal")

    # Only public material and plain settings may be parameters.
    if set(parameters) != set(TYPES) or any(parameter.get("NoEcho") for parameter in parameters.values()):
        found.append("a parameter was added, removed or hidden")
    for name, pattern in PATTERNS.items():
        if parameters.get(name, {}).get("AllowedPattern") != pattern:
            found.append(f"{name} is not held to its pattern before it reaches a start-up script")
    if "Default" in parameters.get("ModelArns", {}):
        found.append("the model the role may call is not something the operator must name")
    if parameters.get("InstanceType", {}).get("AllowedValues") != ["t3.medium", "t3.large"]:
        found.append("a larger or different kind of host is allowed")
    for name, resource in resources.items():
        allowed = {"GatewayInstance": {"CreationPolicy"}, "KeyPair": {"Condition"}, "Pieces": {"DependsOn"}}.get(name, set())
        if set(resource) - {"Type", "Properties"} - allowed:
            found.append(f"{name} carries a policy or attribute beyond its properties")
    if set(template) != {"AWSTemplateFormatVersion", "Description", "Parameters", "Conditions", "Resources", "Outputs"}:
        found.append("the template has a section it should not, such as a transform")
    if parameters.get("Repository", {}).get("Default") != (
            "https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway.git"):
        found.append("the hosts would clone a different repository by default")
    if {name: parameter.get("Type") for name, parameter in parameters.items()} != TYPES:
        found.append("a parameter changed its type")
    if any("Default" in parameters.get(name, {}) for name in ("ImageId", "Commit", "SubnetId", "GatewayAddress")):
        found.append("the image, the commit, the subnet or the gateway host's address has a default and need not be named")
    outputs = {name: output.get("Value") for name, output in template.get("Outputs", {}).items()}
    if outputs != {"IdentityPublicAddress": {"Fn::GetAtt": ["IdentityInstance", "PublicIp"]},
                   "GatewayPublicAddress": {"Fn::GetAtt": ["GatewayInstance", "PublicIp"]},
                   "IdentityInstanceId": {"Ref": "IdentityInstance"}, "GatewayInstanceId": {"Ref": "GatewayInstance"}}:
        found.append("the outputs are not exactly each host's address and instance")
    return found


def test_the_template_keeps_its_rules():
    assert problems(TEMPLATE) == []


def test_the_rehearsal_builds_the_message_with_the_templates_own_line():
    """The gateway container is given what a gateway host would be: the same line, run on the identity container."""
    assert start_up(TEMPLATE, "Identity")[0].count(MESSAGE_LINE) == 1
    assert (DEPLOY / "rehearse.sh").read_text().count(f"MESSAGE_LINE='{MESSAGE_LINE}'") == 1


def change(path, value):
    def apply(template):
        target = template
        for key in path[:-1]:
            target = target[key]
        if value is DELETE:
            del target[path[-1]]
        elif callable(value):
            target[path[-1]] = value(target[path[-1]])
        else:
            target[path[-1]] = value
    return apply


DELETE = object()
GROUP = ["Resources", "IdentityGroup", "Properties"]
GATEWAY_GROUP = ["Resources", "GatewayGroup", "Properties"]
ROLE = ["Resources", "Role", "Properties"]
DATA = ["Resources", "GatewayLaunchTemplate", "Properties", "LaunchTemplateData"]
IDENTITY_DATA = ["Resources", "IdentityLaunchTemplate", "Properties", "LaunchTemplateData"]
SCRIPT = [*DATA, "UserData", "Fn::Base64", "Fn::Sub", 0]
VALUES = [*DATA, "UserData", "Fn::Base64", "Fn::Sub", 1]
IDENTITY_SCRIPT = [*IDENTITY_DATA, "UserData", "Fn::Base64", "Fn::Sub"]
HOST = ["Resources", "GatewayInstance", "Properties"]
IDENTITY_HOST = ["Resources", "IdentityInstance", "Properties"]
WEB = {"IpProtocol": "tcp", "FromPort": 8081, "ToPort": 8081, "CidrIp": {"Ref": "OwnerAddress"}}
PROFILE = {"Arn": {"Fn::GetAtt": ["InstanceProfile", "Arn"]}}


@pytest.mark.parametrize("break_it", [
    change([*GROUP, "SecurityGroupIngress"], lambda rules: [*rules, WEB]),
    change([*GROUP, "SecurityGroupIngress", 0, "CidrIp"], "0.0.0.0/0"),
    change([*GROUP, "SecurityGroupIngress", 0, "ToPort"], 65535),
    change([*GATEWAY_GROUP, "SecurityGroupIngress"], lambda rules: [*rules, WEB]),
    change([*GATEWAY_GROUP, "SecurityGroupIngress", 0, "CidrIp"], "0.0.0.0/0"),
    change([*GATEWAY_GROUP, "SecurityGroupIngress", 0, "ToPort"], 65535),
    change(["Parameters", "OwnerAddress", "AllowedPattern"], r"^.*$"),
    change([*ROLE, "Policies", 0, "PolicyDocument", "Statement", 0, "Action"], "bedrock:*"),
    change([*ROLE, "Policies", 0, "PolicyDocument", "Statement", 0, "Resource"], "*"),
    change([*ROLE, "ManagedPolicyArns"], ["arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"]),
    change([*ROLE, "AssumeRolePolicyDocument", "Statement", 0, "Principal"], {"AWS": "*"}),
    *[change([*data, *path], value) for data in (DATA, IDENTITY_DATA) for path, value in [
        (["BlockDeviceMappings", 0, "Ebs", "Encrypted"], False),
        (["BlockDeviceMappings", 0, "Ebs", "DeleteOnTermination"], False),
        (["MetadataOptions", "HttpTokens"], "optional"),
        (["MetadataOptions", "HttpPutResponseHopLimit"], 2),
        (["InstanceInitiatedShutdownBehavior"], "terminate"),
        (["KeyName"], {"Ref": "KeyPair"}),
        (["KeyName"], "some-existing-key"),
        (["ImageId"], "ami-0123456789abcdef0"),
        (["SecurityGroups"], ["default"]),
        (["SecurityGroupIds"], ["sg-0123456789abcdef0"]),
        (["NetworkInterfaces"], [{"DeviceIndex": 0, "Groups": ["sg-0123456789abcdef0"]}]),
        (["TagSpecifications", 0, "Tags"], []),
        (["BlockDeviceMappings", 0, "DeviceName"], "/dev/sdf"),
        (["BlockDeviceMappings", 0, "Ebs", "VolumeSize"], 16000),
        (["CreditSpecification", "CpuCredits"], "unlimited"),
        (["TagSpecifications", 1, "ResourceType"], "network-interface"),
        (["TagSpecifications", 0, "Tags", 1, "Value"], "another-name"),
    ]],
    *[change([*script], value) for script in (SCRIPT, IDENTITY_SCRIPT) for value in [
        lambda script: script.replace("shutdown -h +180\n", ""),
        lambda script: script.replace("set -uo", "set -xuo"),
        lambda script: script.replace("bash deploy", "bash -x deploy"),
        lambda script: script.replace("  set -e\n", ""),
        lambda script: script + "shutdown -c\n",
        lambda script: script.replace('TUNNEL_PUBLIC_KEY="${TunnelPublicKey}" ', ""),
        lambda script: script.replace('TUNNEL_PUBLIC_KEY_2="${SecondTunnelPublicKey}"', 'TUNNEL_PUBLIC_KEY_2="${TunnelPublicKey}"'),
    ]],
    change(SCRIPT, lambda script: script.replace("finish $?", "finish 0")),
    change(["Parameters", "SigningKey"], {"Type": "String", "NoEcho": True}),
    change(["Parameters", "ClientPublicKey", "AllowedPattern"], DELETE),
    change(["Resources", "GatewayInstance", "CreationPolicy"], DELETE),
    change(["Resources", "GatewayInstance", "CreationPolicy", "ResourceSignal", "Count"], 0),
    change(["Resources", "Bucket"], {"Type": "AWS::S3::Bucket"}),
    change([*GROUP, "Tags"], []),
    change([*GATEWAY_GROUP, "Tags"], []),
    *[change(["Resources", name, "Properties", *path], value)
      for name in ("GatewayLaunchTemplate", "IdentityLaunchTemplate") for path, value in [
        (["TagSpecifications"], DELETE),
        (["TagSpecifications", 0, "ResourceType"], "instance"),
        (["TagSpecifications", 0, "Tags"], []),
        (["LaunchTemplateName"], "a-fixed-name"),
    ]],
    change([*GROUP, "GroupDescription"], "SSH from the owner's address"),
    change([*GATEWAY_GROUP, "GroupDescription"], "SSH from the owner's address"),
    change([*GROUP, "VpcId"], "vpc-0123456789abcdef0"),
    change([*GATEWAY_GROUP, "SecurityGroupEgress"], []),
    # Found by the verifier: each of these once passed.
    change(["Parameters", "ClientPublicKey", "AllowedPattern"], ".*"),
    change(["Parameters", "Commit", "AllowedPattern"], ".*"),
    change(["Parameters", "Repository", "AllowedPattern"], ".*"),
    change(["Parameters", "TunnelPublicKey", "AllowedPattern"], "^ssh-ed25519 .*"),
    # The tunnel key is placed in the root start-up scripts, so its comment may not hold a quote.
    change(["Parameters", "TunnelPublicKey", "AllowedPattern"], "^ssh-ed25519 [A-Za-z0-9+/=]+( [ -~]*)?$"),
    change(["Parameters", "AdminPublicKey", "AllowedPattern"], "^.*$"),
    change(["Parameters", "AdminPublicKey", "Default"], DELETE),
    change(["Parameters", "AdminPublicKey", "Default"], "ssh-ed25519 AAAA"),
    change(["Parameters", "TunnelPublicKey", "Default"], "ssh-ed25519 AAAA"),
    change(["Resources", "KeyPair", "Condition"], DELETE),
    change(["Resources", "KeyPair", "Properties", "PublicKeyMaterial"], {"Ref": "TunnelPublicKey"}),
    change(["Conditions", "HasAdminKey"], {"Fn::Equals": [{"Ref": "AdminPublicKey"}, ""]}),
    change(["Resources", "IdentityGroup", "Condition"], "HasAdminKey"),
    # Found by the verifier in tunnel-only-ssh-key: each of these once passed.
    *[change([*host, "LaunchTemplate"], value) for host in (HOST, IDENTITY_HOST) for value in [
        {"LaunchTemplateName": "someone-elses", "Version": "1"},
        lambda launch: {**launch, "Version": "1"},
    ]],
    change(["Parameters", "Repository", "Default"], "https://github.com/someone/else.git"),
    change([*DATA, "IamInstanceProfile"], {"Name": "admin-profile"}),
    change(["Parameters", "ImageId", "Default"], "ami-0123456789abcdef0"),
    change(["Parameters", "AdminPublicKey", "Type"], "CommaDelimitedList"),
    change(["Transform"], "SomeMacro"),
    change(["Resources", "KeyPair", "Properties", "KeyName"], "a-fixed-name"),
    change(["Parameters", "OwnerAddress", "AllowedPattern"], r"^0\.0\.0\.0/0|.*/32$"),
    change(["Parameters", "ModelArns", "Default"], "*"),
    change(["Parameters", "InstanceType", "AllowedValues"], ["t3.medium", "p5.48xlarge"]),
    # A second Mac: optional, one address, the same port, and its keys held to their twins' patterns.
    *[change([*group, "SecurityGroupIngress", *path], value) for group in (GROUP, GATEWAY_GROUP) for path, value in [
        ([1], lambda rule: rule["Fn::If"][1]),
        ([1, "Fn::If", 1, "CidrIp"], "0.0.0.0/0"),
        ([1, "Fn::If", 1, "ToPort"], 8083),
        ([1, "Fn::If", 0], "HasAdminKey"),
        ([1, "Fn::If", 2], WEB),
    ]],
    change([*GROUP, "SecurityGroupIngress"], lambda rules: rules[:1]),
    change(["Conditions", "HasSecondAddress"], {"Fn::Equals": [{"Ref": "SecondAddress"}, ""]}),
    change(["Conditions", "HasSecondAddress"], {"Fn::Not": [{"Fn::Equals": [{"Ref": "SecondAddress"}, ""]}]}),
    change(["Conditions", "HasSecondAddress", "Fn::And", 0, "Fn::Not", 0, "Fn::Equals", 0], {"Ref": "SecondTunnelPublicKey"}),
    change(["Conditions", "HasSecondAddress", "Fn::And", 1, "Fn::Not", 0, "Fn::Equals", 1], {"Ref": "SecondAddress"}),
    change(["Parameters", "SecondAddress", "AllowedPattern"], r"^$|^.*$"),
    change(["Parameters", "SecondAddress", "AllowedPattern"], r"^$|^([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]+$"),
    change(["Parameters", "SecondAddress", "Default"], "0.0.0.0/0"),
    change(["Parameters", "SecondAddress", "Default"], DELETE),
    change(["Parameters", "SecondTunnelPublicKey", "AllowedPattern"], "^$|^ssh-ed25519 .*"),
    change(["Parameters", "SecondTunnelPublicKey", "Default"], DELETE),
    change(["Parameters", "SecondClientPublicKey", "AllowedPattern"], ".*"),
    change(["Parameters", "SecondClientPublicKey", "Default"], DELETE),
    change(["Resources", "Role", "DeletionPolicy"], "Retain"),
    change(["Outputs", "Extra"], {"Value": {"Ref": "Role"}}),
    # Two hosts. Only the gateway host has the role.
    change([*IDENTITY_DATA, "IamInstanceProfile"], PROFILE),
    change([*DATA, "IamInstanceProfile"], DELETE),
    change(["Resources", "InstanceProfile", "Properties", "Roles"], lambda roles: [*roles, {"Ref": "Role"}]),
    # The gateway host's port 22 is open to the identity host's group, and to no other group, port or range.
    change([*GATEWAY_GROUP, "SecurityGroupIngress"], lambda rules: rules[:2]),
    change([*GATEWAY_GROUP, "SecurityGroupIngress", 2, "SourceSecurityGroupId"], {"Fn::GetAtt": ["GatewayGroup", "GroupId"]}),
    change([*GATEWAY_GROUP, "SecurityGroupIngress", 2, "ToPort"], 8083),
    change([*GATEWAY_GROUP, "SecurityGroupIngress", 2], lambda rule: {**rule, "CidrIp": "172.31.0.0/16"}),
    change([*GROUP, "SecurityGroupIngress"],
           lambda rules: [*rules, {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22,
                                   "SourceSecurityGroupId": {"Fn::GetAtt": ["GatewayGroup", "GroupId"]}}]),
    # Each host in its own group, both in the one subnet, the gateway host at the address the identity host was told.
    change([*HOST, "SecurityGroupIds"], [{"Fn::GetAtt": ["IdentityGroup", "GroupId"]}]),
    change([*IDENTITY_HOST, "SecurityGroupIds"], [{"Fn::GetAtt": ["GatewayGroup", "GroupId"]}]),
    change([*HOST, "SecurityGroupIds"], lambda groups: [*groups, "sg-0123456789abcdef0"]),
    change([*HOST, "PrivateIpAddress"], DELETE),
    change([*HOST, "PrivateIpAddress"], "172.31.0.200"),
    change([*IDENTITY_HOST, "PrivateIpAddress"], {"Ref": "GatewayAddress"}),
    change([*HOST, "SubnetId"], "subnet-0123456789abcdef0"),
    change([*IDENTITY_HOST, "SubnetId"], DELETE),
    change([*HOST, "IamInstanceProfile"], "admin-profile"),
    change([*IDENTITY_HOST, "IamInstanceProfile"], {"Ref": "InstanceProfile"}),
    change(["Parameters", "GatewayAddress", "AllowedPattern"], ".*"),
    change(["Parameters", "GatewayAddress", "AllowedPattern"], DELETE),
    change(["Parameters", "GatewayAddress", "Default"], "172.31.0.200"),
    change(["Parameters", "SubnetId", "Type"], "String"),
    change(["Parameters", "SubnetId", "Default"], "subnet-0123456789abcdef0"),
    change(IDENTITY_SCRIPT, lambda script: script.replace(' \\\n    GATEWAY_ADDRESS="${GatewayAddress}"', "")),
    change(IDENTITY_SCRIPT, lambda script: script.replace("host-setup.sh identity", "host-setup.sh")),
    change(SCRIPT, lambda script: script.replace("host-setup.sh gateway", "host-setup.sh")),
    # The message: sent once by the identity host, a failure when its set-up failed, and
    # used in one place, as base64 the stack makes.
    change(VALUES, {"IdentityPieces": MESSAGE}),
    change(VALUES, {"IdentityPieces": {"Fn::Base64": {"Ref": "ClientPublicKey"}}}),
    change(VALUES, lambda values: {**values, "More": {"Fn::GetAtt": ["Role", "Arn"]}}),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda parts: parts[0]),
    change(SCRIPT, lambda script: script.replace('IDENTITY_PIECES="${IdentityPieces}"', 'IDENTITY_PIECES="${ClientPublicKey}"')),
    change(IDENTITY_SCRIPT, lambda script: script.replace('--exit-code "$status" ', "")),
    change(IDENTITY_SCRIPT, lambda script: script.replace('if [ "$status" = 0 ]', "if true")),
    change(IDENTITY_SCRIPT, lambda script: script.replace("link-key.pub", "link.key")),
    change(IDENTITY_SCRIPT, lambda script: script.replace("  test -s /opt/lab/public/link-key.pub\n", "")),
    change(IDENTITY_SCRIPT, lambda script: script.replace("  test -s /opt/lab/public/as-ca.pem\n", "")),
    change(IDENTITY_SCRIPT, lambda script: script.replace("'${PiecesHandle}'", '"${PiecesHandle}"')),
    change(["Outputs", "Message"], {"Value": MESSAGE}),
    change(["Outputs", "Handle"], {"Value": {"Ref": "PiecesHandle"}}),
    change(["Outputs", "GatewayPublicAddress", "Value"], {"Ref": "PiecesHandle"}),
    change([*ROLE, "Description"], MESSAGE),
    change(["Resources", "Pieces", "DependsOn"], DELETE),
    change(["Resources", "Pieces", "Properties", "Count"], 0),
    change(["Resources", "Pieces", "Properties", "Timeout"], "43200"),
    change(["Resources", "Pieces", "Properties", "Handle"], "https://example.invalid/somewhere-else"),
    change(["Resources", "Pieces", "DeletionPolicy"], "Retain"),
    change(["Resources", "PiecesHandle", "Properties"], {"Anything": True}),
    change(["Resources", "IdentityInstance", "CreationPolicy"], {"ResourceSignal": {"Count": 1}}),
    change(["Resources", "Second"], {"Type": "AWS::CloudFormation::WaitCondition"}),
])
def test_each_rule_is_really_checked(break_it):
    broken = copy.deepcopy(TEMPLATE)
    break_it(broken)
    assert problems(broken) != []


def guide():
    """The AWS guide's pages as one text: a block is found by its content, whichever page it is on."""
    pages = ["README.md", "lab-user.md", "second-mac.md", "bedrock.md", "maintaining.md"]
    return "\n".join((DEPLOY / page).read_text() for page in pages)


MODELS = "arn:aws:bedrock:us-east-1:000000000000:inference-profile/us.synthetic-1:0,arn:aws:bedrock:*::foundation-model/synthetic-1:0"
SUBNET = "subnet-0123456789abcdef0"
NOT_MODELS = ["PROFILE_ID,MODEL_ID", MODELS.replace("us-east-1", ""), MODELS.replace("000000000000", ""), MODELS.replace(",", ", "), ""]


def test_the_parameters_block_refuses_models_without_a_region_or_an_account(tmp_path):
    import subprocess
    import sys

    code = re.search(r'"\$image_id" "\$subnet_id" "\$gateway_address" <<\'PY\'\n(.*?)\nPY\n', guide(), re.S).group(1)
    # Everything else the block reads is there, so only the refusal can stop it.
    assert written_parameters(tmp_path, second=False)["ModelArns"] == MODELS
    for not_models in NOT_MODELS:
        (tmp_path / "parameters.json").write_text("left from an earlier try")
        refused = subprocess.run([sys.executable, "-c", code, str(tmp_path), "203.0.113.5", "0" * 40, not_models, "ami-0123456789abcdef0", SUBNET, "172.31.0.200"],
                                 capture_output=True)
        assert refused.returncode != 0 and not (tmp_path / "parameters.json").exists(), not_models
    # The same when the block that finds the subnet was not run, or found none.
    for subnet, address in (("", ""), ("None", "172.31.0.200"), (SUBNET, "")):
        refused = subprocess.run([sys.executable, "-c", code, str(tmp_path), "203.0.113.5", "0" * 40, MODELS, "ami-0123456789abcdef0", subnet, address],
                                 capture_output=True)
        assert refused.returncode != 0 and not (tmp_path / "parameters.json").exists(), (subnet, address)


def test_the_model_permissions_are_built_from_the_region_in_force():
    """A literal Region here gives a host made elsewhere a role that lets no request through."""
    lines = re.findall(r'^model_arns="(.*)"$', guide(), re.M)
    assert len(lines) == 2
    assert all(line.startswith("arn:aws:bedrock:$region:$account:inference-profile/") for line in lines)
    assert guide().count('region="${AWS_REGION:-${AWS_DEFAULT_REGION:-$(aws configure get region)}}"') == 2


def written_parameters(tmp_path, second):
    """Run the README's own parameters block on made-up public files and return what it writes."""
    import json
    import subprocess
    import sys

    code = re.search(r'"\$image_id" "\$subnet_id" "\$gateway_address" <<\'PY\'\n(.*?)\nPY\n', guide(), re.S).group(1)
    jwks = json.dumps({"keys": [{"kty": "RSA", "n": "A" * 342, "e": "AQAB", "kid": "made-up", "alg": "RS256", "use": "sig"}]})
    (tmp_path / "as-public").mkdir(exist_ok=True)
    (tmp_path / "as-public" / "exchange-client-jwks.json").write_text(jwks)
    (tmp_path / "tunnel.pub").write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFirst secure-claude-lab-tunnel\n")
    if second:
        (tmp_path / "second").mkdir()
        (tmp_path / "second" / "exchange-client-jwks.json").write_text(jwks.replace("made-up", "made-up-2"))
        (tmp_path / "second" / "tunnel.pub").write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAISecond secure-claude-lab-tunnel\n")
        (tmp_path / "second" / "address").write_text("198.51.100.7\n")
    subprocess.run([sys.executable, "-c", code, str(tmp_path), "203.0.113.5\n", "0" * 40, MODELS, "ami-0123456789abcdef0", SUBNET, "172.31.0.200"],
                   check=True, capture_output=True)
    return {item["ParameterKey"]: item["ParameterValue"] for item in json.loads((tmp_path / "parameters.json").read_text())}


@pytest.mark.parametrize("second", [False, True])
def test_the_readme_writes_parameters_the_template_accepts(tmp_path, second):
    values = written_parameters(tmp_path, second)
    parameters = TEMPLATE["Parameters"]
    assert set(values) <= set(parameters)
    assert {name for name, parameter in parameters.items() if "Default" not in parameter} <= set(values)
    for name, value in values.items():
        pattern = parameters[name].get("AllowedPattern")
        assert pattern is None or re.search(pattern, value), name
    given = [values[name] != "" for name in ("SecondAddress", "SecondTunnelPublicKey", "SecondClientPublicKey")]
    assert given == [second] * 3
    assert values["SecondAddress"] == ("198.51.100.7/32" if second else "")
    assert values["OwnerAddress"] == "203.0.113.5/32"
    assert (values["SubnetId"], values["GatewayAddress"]) == (SUBNET, "172.31.0.200")
    if second:
        assert values["SecondTunnelPublicKey"] != values["TunnelPublicKey"]
        assert values["SecondClientPublicKey"] != values["ClientPublicKey"]


def test_the_address_command_names_every_parameter():
    """update-stack resets a parameter it does not name to its default: a second Mac would lose its
    way in, and a host made larger would be replaced by a smaller one."""
    commands = re.findall(r"aws cloudformation update-stack.*?\n```", guide(), re.S)
    [command] = [found for found in commands if "ParameterKey=OwnerAddress,ParameterValue" in found]
    named = set(re.findall(r"ParameterKey=(\w+)", command))
    assert named == set(TEMPLATE["Parameters"])


def test_the_models_command_names_every_parameter_and_changes_only_the_models(tmp_path):
    """The same rule for the block that changes which models a running host may call."""
    import json
    import subprocess
    import sys

    code = re.search(r'"\$aws_work" "\$model_arns" <<\'PY\'\n(.*?)\nPY\n', guide(), re.S).group(1)
    models = MODELS
    subprocess.run([sys.executable, "-c", code, str(tmp_path), models], check=True, capture_output=True)
    written = json.loads((tmp_path / "models.json").read_text())
    assert {entry["ParameterKey"] for entry in written} == set(TEMPLATE["Parameters"])
    assert [entry for entry in written if "ParameterValue" in entry] == [
        {"ParameterKey": "ModelArns", "ParameterValue": models}]
    assert all(entry.get("UsePreviousValue") is True for entry in written if entry["ParameterKey"] != "ModelArns")
    for not_arns in NOT_MODELS:
        (tmp_path / "models.json").write_text("left from an earlier try")
        refused = subprocess.run([sys.executable, "-c", code, str(tmp_path), not_arns], capture_output=True)
        assert refused.returncode != 0 and not (tmp_path / "models.json").exists(), not_arns
