"""The AWS template's rules, checked without AWS.

The template is the only thing between the lab's keys and the internet, so the
rules that matter are pinned here: one way in, a role that can do one thing, an
encrypted disk, and no secret among the parameters.
"""

import copy
import hashlib
import re
from pathlib import Path

import pytest
import yaml

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "aws"
TEMPLATE = yaml.safe_load((DEPLOY / "template.yaml").read_text())


# The exact text each public value must match before it reaches the root start-up
# script, where it is placed inside double quotes. Loosening one is a decision, not
# an edit: change it here too.
PATTERNS = {'AdminPublicKey': '^$|^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$',
 'ClientPublicKey': '^[A-Za-z0-9+/=]{100,3000}$',
 'Commit': '^[0-9a-f]{40}$',
 'OwnerAddress': '^([0-9]{1,3}\\.){3}[0-9]{1,3}/32$',
 'Repository': '^https://github\\.com/[A-Za-z0-9._/-]+\\.git$',
 'TunnelPublicKey': '^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$',
 # A second Mac's three values: each its twin's pattern, or empty.
 'SecondAddress': '^$|^([0-9]{1,3}\\.){3}[0-9]{1,3}/32$',
 'SecondClientPublicKey': '^$|^[A-Za-z0-9+/=]{100,3000}$',
 'SecondTunnelPublicKey': '^$|^ssh-ed25519 [A-Za-z0-9+/=]+( [A-Za-z0-9@._-]+)?$'}

# The start-up script, pinned whole. It runs as root and decides what CREATE_COMPLETE
# means, so any change to it is made on purpose and this value changed with it.
START_UP_SHA256 = "8b215729abae9287d5b95241233439c1ad6bb7ddc54a682d654d134f792c10f7"

LAUNCH_SETTINGS = ['BlockDeviceMappings',
 'CreditSpecification',
 'IamInstanceProfile',
 'ImageId',
 'InstanceInitiatedShutdownBehavior',
 'InstanceType',
 'KeyName',
 'MetadataOptions',
 'SecurityGroupIds',
 'TagSpecifications',
 'UserData']


def problems(template):
    """Every rule the template breaks, as a list of short sentences."""
    found = []
    resources, parameters = template["Resources"], template["Parameters"]
    by_type = {}
    for name, resource in resources.items():
        by_type.setdefault(resource["Type"], []).append(resource.get("Properties", {}))

    allowed_types = {"AWS::EC2::SecurityGroup", "AWS::IAM::Role", "AWS::IAM::InstanceProfile",
                     "AWS::EC2::KeyPair", "AWS::EC2::LaunchTemplate", "AWS::EC2::Instance"}
    if set(by_type) != allowed_types or any(len(items) != 1 for items in by_type.values()):
        found.append("resources are not exactly one each of the six expected kinds")
        return found

    group, = by_type["AWS::EC2::SecurityGroup"]
    way_in = {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "CidrIp": {"Ref": "OwnerAddress"}}
    second_way_in = {"Fn::If": ["HasSecondAddress", {**way_in, "CidrIp": {"Ref": "SecondAddress"}}, {"Ref": "AWS::NoValue"}]}
    if group.get("SecurityGroupIngress") != [way_in, second_way_in]:
        found.append("the way in is not exactly SSH from the owner's address, and from a second Mac's when one is named")
    for name in ("SecondAddress", "SecondTunnelPublicKey", "SecondClientPublicKey"):
        if parameters.get(name, {}).get("Default") != "":
            found.append(f"{name} is not optional")
    for line in ('CLIENT_PUBLIC_KEY_2="${SecondClientPublicKey}"', 'TUNNEL_PUBLIC_KEY_2="${SecondTunnelPublicKey}"'):
        if line not in by_type["AWS::EC2::LaunchTemplate"][0]["LaunchTemplateData"]["UserData"]["Fn::Base64"]["Fn::Sub"]:
            found.append("a second Mac's key does not reach the host script")
    # EC2 refuses a description with any other character, an apostrophe included.
    if not re.fullmatch(r"[a-zA-Z0-9. _\-:/()#,@\[\]+=&;{}!$*]{1,255}", group.get("GroupDescription", "")):
        found.append("the security group's description has a character EC2 refuses")
    if "SecurityGroupEgress" in group or "VpcId" in group:
        found.append("the security group sets something it should leave alone")
    if not re.fullmatch(r"\^.*/32\$", parameters["OwnerAddress"]["AllowedPattern"]):
        found.append("the owner's address may be wider than one address")

    role, = by_type["AWS::IAM::Role"]
    trust = role["AssumeRolePolicyDocument"]["Statement"]
    if trust != [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"}, "Action": "sts:AssumeRole"}]:
        found.append("the role can be taken by something other than EC2")
    statements = [statement for policy in role.get("Policies", []) for statement in policy["PolicyDocument"]["Statement"]]
    invoke = {"Effect": "Allow", "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
              "Resource": {"Ref": "ModelArns"}}
    if statements != [invoke] or "ManagedPolicyArns" in role:
        found.append("the role allows more than calling the named model")
    if by_type["AWS::IAM::InstanceProfile"][0].get("Roles") != [{"Ref": "Role"}]:
        found.append("the instance profile does not hold exactly the one role")

    data = by_type["AWS::EC2::LaunchTemplate"][0]["LaunchTemplateData"]
    disks = data.get("BlockDeviceMappings", [])
    if len(disks) != 1 or disks[0]["Ebs"].get("Encrypted") is not True or disks[0]["Ebs"].get("DeleteOnTermination") is not True:
        found.append("the disk is not one encrypted disk that is deleted with the host")
    if data.get("MetadataOptions") != {"HttpEndpoint": "enabled", "HttpTokens": "required", "HttpPutResponseHopLimit": 1}:
        found.append("role credentials are not limited to the token method and one hop")
    if data.get("SecurityGroupIds") != [{"Fn::GetAtt": ["SecurityGroup", "GroupId"]}] or "NetworkInterfaces" in data:
        found.append("the host is not in exactly the one security group")
    if data.get("InstanceInitiatedShutdownBehavior") != "stop":
        found.append("a shutdown from inside would not simply stop the host")
    # An administrator's key exists only when one is given. With none, there is no key
    # pair and the host is launched without one, so ec2-user accepts no key.
    given = {"Fn::Not": [{"Fn::Equals": [{"Ref": "AdminPublicKey"}, ""]}]}
    # Two Macs behind one router have one address, and EC2 refuses the same rule twice.
    second = {"Fn::And": [{"Fn::Not": [{"Fn::Equals": [{"Ref": "SecondAddress"}, ""]}]},
                          {"Fn::Not": [{"Fn::Equals": [{"Ref": "SecondAddress"}, {"Ref": "OwnerAddress"}]}]}]}
    if template.get("Conditions") != {"HasAdminKey": given, "HasSecondAddress": second}:
        found.append("the conditions are not 'an administrator's key was given' and 'a second, different address was given'")
    if resources["KeyPair"].get("Condition") != "HasAdminKey":
        found.append("a key pair is made even when no administrator's key is given")
    if by_type["AWS::EC2::KeyPair"][0].get("PublicKeyMaterial") != {"Ref": "AdminPublicKey"}:
        found.append("the key pair is not made from the administrator's public key")
    if data.get("KeyName") != {"Fn::If": ["HasAdminKey", {"Ref": "KeyPair"}, {"Ref": "AWS::NoValue"}]}:
        found.append("the host is given a key pair other than the optional administrator's")
    if parameters.get("AdminPublicKey", {}).get("Default") != "" or "Default" in parameters.get("TunnelPublicKey", {}):
        found.append("the administrator's key is not optional, or the tunnel key is")
    start = data["UserData"]["Fn::Base64"]["Fn::Sub"]
    if "shutdown -h +180" not in start.split("finish()")[0]:
        found.append("the power-off is not scheduled before anything else")
    if "set -x" in start or re.search(r"(?i)password|secret|token|private", start):
        found.append("the start-up script may write a secret to the start-up log")

    instance, = by_type["AWS::EC2::Instance"]
    if set(instance) != {"LaunchTemplate"} or resources["Instance"].get("CreationPolicy", {}).get(
            "ResourceSignal", {}).get("Count") != 1:
        found.append("the host is not made from the launch template alone, or does not wait for its signal")

    # Only public material and plain settings may be parameters.
    expected = {"OwnerAddress", "TunnelPublicKey", "AdminPublicKey", "ClientPublicKey", "Commit", "Repository",
                "ModelArns", "InstanceType", "ImageId", "SecondAddress", "SecondTunnelPublicKey",
                "SecondClientPublicKey"}
    if set(parameters) != expected or any(parameter.get("NoEcho") for parameter in parameters.values()):
        found.append("a parameter was added, removed or hidden")
    for name, pattern in PATTERNS.items():
        if parameters.get(name, {}).get("AllowedPattern") != pattern:
            found.append(f"{name} is not held to its pattern before it reaches the start-up script")
    if "Default" in parameters.get("ModelArns", {}) or parameters.get("ModelArns", {}).get("Type") != "CommaDelimitedList":
        found.append("the model the role may call is not something the operator must name")
    if parameters.get("InstanceType", {}).get("AllowedValues") != ["t3.medium", "t3.large"]:
        found.append("a larger or different kind of host is allowed")
    if hashlib.sha256(start.encode()).hexdigest() != START_UP_SHA256:
        found.append("the start-up script changed")
    if sorted(data) != LAUNCH_SETTINGS:
        found.append("a launch setting was added or removed")
    for name, resource in resources.items():
        allowed = {"Instance": {"CreationPolicy"}, "KeyPair": {"Condition"}}.get(name, set())
        if set(resource) - {"Type", "Properties"} - allowed:
            found.append(f"{name} carries a policy or attribute beyond its properties")
    # The pieces that tie the pinned parts together. Without these, the host could be
    # launched from other settings, another image, another role or another repository.
    if set(template) != {"AWSTemplateFormatVersion", "Description", "Parameters", "Conditions", "Resources", "Outputs"}:
        found.append("the template has a section it should not, such as a transform")
    if instance.get("LaunchTemplate") != {"LaunchTemplateId": {"Ref": "LaunchTemplate"},
                                          "Version": {"Fn::GetAtt": ["LaunchTemplate", "LatestVersionNumber"]}}:
        found.append("the host is not launched from this template's own launch settings, at their latest version")
    if data.get("IamInstanceProfile") != {"Arn": {"Fn::GetAtt": ["InstanceProfile", "Arn"]}}:
        found.append("the host is given a role other than this template's own")
    if data.get("ImageId") != {"Ref": "ImageId"} or data.get("InstanceType") != {"Ref": "InstanceType"}:
        found.append("the image or the size is not the one named at creation")
    if parameters.get("Repository", {}).get("Default") != (
            "https://github.com/chief-builder/secure-claude-code-mcp-llm-gateway.git"):
        found.append("the host would clone a different repository by default")
    types = {name: parameter.get("Type") for name, parameter in parameters.items()}
    if types != {"OwnerAddress": "String", "TunnelPublicKey": "String", "AdminPublicKey": "String",
                 "ClientPublicKey": "String", "Commit": "String", "Repository": "String",
                 "ModelArns": "CommaDelimitedList", "InstanceType": "String", "ImageId": "AWS::EC2::Image::Id",
                 "SecondAddress": "String", "SecondTunnelPublicKey": "String", "SecondClientPublicKey": "String"}:
        found.append("a parameter changed its type")
    if {"Default"} & set(parameters.get("ImageId", {})) or {"Default"} & set(parameters.get("Commit", {})):
        found.append("the image or the commit has a default and need not be named")
    if by_type["AWS::EC2::KeyPair"][0].get("KeyName") != {"Fn::Sub": "${AWS::StackName}-admin"}:
        found.append("the administrator's key pair is not named after the stack")
    if set(template.get("Outputs", {})) != {"PublicAddress", "InstanceId"}:
        found.append("the outputs are not exactly the address and the instance")

    own = by_type["AWS::EC2::LaunchTemplate"][0].get("TagSpecifications", [])
    if [item.get("ResourceType") for item in own] != ["launch-template"]:
        found.append("the launch template itself is not tagged")
    if set(by_type["AWS::EC2::LaunchTemplate"][0]) != {"TagSpecifications", "LaunchTemplateData"}:
        found.append("the launch template has a property beyond its tag and its settings")
    tagged = [group, role, by_type["AWS::EC2::KeyPair"][0]] + data.get("TagSpecifications", []) + own
    if len(tagged) != 6 or not all({"Key": "project", "Value": "secure-claude-lab"} in item.get("Tags", []) for item in tagged):
        found.append("something the stack makes is not tagged with the project")
    return found


def test_the_template_keeps_its_rules():
    assert problems(TEMPLATE) == []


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
GROUP = ["Resources", "SecurityGroup", "Properties"]
ROLE = ["Resources", "Role", "Properties"]
DATA = ["Resources", "LaunchTemplate", "Properties", "LaunchTemplateData"]
WEB = {"IpProtocol": "tcp", "FromPort": 8081, "ToPort": 8081, "CidrIp": {"Ref": "OwnerAddress"}}


@pytest.mark.parametrize("break_it", [
    change([*GROUP, "SecurityGroupIngress"], lambda rules: [*rules, WEB]),
    change([*GROUP, "SecurityGroupIngress", 0, "CidrIp"], "0.0.0.0/0"),
    change([*GROUP, "SecurityGroupIngress", 0, "ToPort"], 65535),
    change(["Parameters", "OwnerAddress", "AllowedPattern"], r"^.*$"),
    change([*ROLE, "Policies", 0, "PolicyDocument", "Statement", 0, "Action"], "bedrock:*"),
    change([*ROLE, "Policies", 0, "PolicyDocument", "Statement", 0, "Resource"], "*"),
    change([*ROLE, "ManagedPolicyArns"], ["arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"]),
    change([*ROLE, "AssumeRolePolicyDocument", "Statement", 0, "Principal"], {"AWS": "*"}),
    change([*DATA, "BlockDeviceMappings", 0, "Ebs", "Encrypted"], False),
    change([*DATA, "BlockDeviceMappings", 0, "Ebs", "DeleteOnTermination"], False),
    change([*DATA, "MetadataOptions", "HttpTokens"], "optional"),
    change([*DATA, "MetadataOptions", "HttpPutResponseHopLimit"], 2),
    change([*DATA, "InstanceInitiatedShutdownBehavior"], "terminate"),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda script: script.replace("shutdown -h +180\n", "")),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda script: script.replace("set -uo", "set -xuo")),
    change(["Parameters", "SigningKey"], {"Type": "String", "NoEcho": True}),
    change(["Parameters", "ClientPublicKey", "AllowedPattern"], DELETE),
    change(["Resources", "Instance", "CreationPolicy"], DELETE),
    change(["Resources", "Instance", "Properties", "SecurityGroups"], ["default"]),
    change(["Resources", "Bucket"], {"Type": "AWS::S3::Bucket"}),
    change([*GROUP, "Tags"], []),
    change(["Resources", "LaunchTemplate", "Properties", "TagSpecifications"], DELETE),
    change(["Resources", "LaunchTemplate", "Properties", "TagSpecifications", 0, "ResourceType"], "instance"),
    change(["Resources", "LaunchTemplate", "Properties", "TagSpecifications", 0, "Tags"], []),
    change(["Resources", "LaunchTemplate", "Properties", "LaunchTemplateName"], "a-fixed-name"),
    change([*GROUP, "GroupDescription"], "SSH from the owner's address"),
    # Found by the verifier: each of these once passed.
    change(["Parameters", "ClientPublicKey", "AllowedPattern"], ".*"),
    change(["Parameters", "Commit", "AllowedPattern"], ".*"),
    change(["Parameters", "Repository", "AllowedPattern"], ".*"),
    change(["Parameters", "TunnelPublicKey", "AllowedPattern"], "^ssh-ed25519 .*"),
    # The tunnel key is placed in the root start-up script, so its comment may not hold a quote.
    change(["Parameters", "TunnelPublicKey", "AllowedPattern"], "^ssh-ed25519 [A-Za-z0-9+/=]+( [ -~]*)?$"),
    change(["Parameters", "AdminPublicKey", "AllowedPattern"], "^.*$"),
    change(["Parameters", "AdminPublicKey", "Default"], DELETE),
    change(["Parameters", "AdminPublicKey", "Default"], "ssh-ed25519 AAAA"),
    change(["Parameters", "TunnelPublicKey", "Default"], "ssh-ed25519 AAAA"),
    change(["Resources", "KeyPair", "Condition"], DELETE),
    change(["Resources", "KeyPair", "Properties", "PublicKeyMaterial"], {"Ref": "TunnelPublicKey"}),
    change([*DATA, "KeyName"], {"Ref": "KeyPair"}),
    change([*DATA, "KeyName"], "some-existing-key"),
    change(["Conditions", "HasAdminKey"], {"Fn::Equals": [{"Ref": "AdminPublicKey"}, ""]}),
    change(["Resources", "SecurityGroup", "Condition"], "HasAdminKey"),
    # Found by the verifier in tunnel-only-ssh-key: each of these once passed.
    change(["Resources", "Instance", "Properties", "LaunchTemplate"], {"LaunchTemplateName": "someone-elses", "Version": "1"}),
    change(["Resources", "Instance", "Properties", "LaunchTemplate", "Version"], "1"),
    change(["Parameters", "Repository", "Default"], "https://github.com/someone/else.git"),
    change([*DATA, "IamInstanceProfile"], {"Name": "admin-profile"}),
    change([*DATA, "ImageId"], "ami-0123456789abcdef0"),
    change(["Parameters", "ImageId", "Default"], "ami-0123456789abcdef0"),
    change(["Parameters", "AdminPublicKey", "Type"], "CommaDelimitedList"),
    change(["Transform"], "SomeMacro"),
    change(["Resources", "KeyPair", "Properties", "KeyName"], "a-fixed-name"),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"],
           lambda script: script.replace('TUNNEL_PUBLIC_KEY="${TunnelPublicKey}" ', "")),
    change(["Parameters", "OwnerAddress", "AllowedPattern"], r"^0\.0\.0\.0/0|.*/32$"),
    change(["Parameters", "ModelArns", "Default"], "*"),
    change(["Parameters", "InstanceType", "AllowedValues"], ["t3.medium", "p5.48xlarge"]),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda script: script.replace("bash deploy", "bash -x deploy")),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda script: script.replace("finish $?", "finish 0")),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda script: script.replace("  set -e\n", "")),
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"], lambda script: script + "shutdown -c\n"),
    change([*DATA, "SecurityGroups"], ["default"]),
    # A second Mac: optional, one address, the same port, and its keys held to their twins' patterns.
    change([*GROUP, "SecurityGroupIngress", 1], lambda rule: rule["Fn::If"][1]),
    change([*GROUP, "SecurityGroupIngress", 1, "Fn::If", 1, "CidrIp"], "0.0.0.0/0"),
    change([*GROUP, "SecurityGroupIngress", 1, "Fn::If", 1, "ToPort"], 8083),
    change([*GROUP, "SecurityGroupIngress", 1, "Fn::If", 0], "HasAdminKey"),
    change([*GROUP, "SecurityGroupIngress", 1, "Fn::If", 2], WEB),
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
    change([*DATA, "UserData", "Fn::Base64", "Fn::Sub"],
           lambda script: script.replace('TUNNEL_PUBLIC_KEY_2="${SecondTunnelPublicKey}"', 'TUNNEL_PUBLIC_KEY_2="${TunnelPublicKey}"')),
    change(["Resources", "Role", "DeletionPolicy"], "Retain"),
    change(["Outputs", "Extra"], {"Value": {"Ref": "Role"}}),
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
NOT_MODELS = ["PROFILE_ID,MODEL_ID", MODELS.replace("us-east-1", ""), MODELS.replace("000000000000", ""), MODELS.replace(",", ", "), ""]


def test_the_parameters_block_refuses_models_without_a_region_or_an_account(tmp_path):
    import subprocess
    import sys

    code = re.search(r'"\$model_arns" "\$image_id" <<\'PY\'\n(.*?)\nPY\n', guide(), re.S).group(1)
    # Everything else the block reads is there, so only the refusal can stop it.
    assert written_parameters(tmp_path, second=False)["ModelArns"] == MODELS
    for not_models in NOT_MODELS:
        (tmp_path / "parameters.json").write_text("left from an earlier try")
        refused = subprocess.run([sys.executable, "-c", code, str(tmp_path), "203.0.113.5", "0" * 40, not_models, "ami-0123456789abcdef0"],
                                 capture_output=True)
        assert refused.returncode != 0 and not (tmp_path / "parameters.json").exists(), not_models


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

    code = re.search(r'"\$model_arns" "\$image_id" <<\'PY\'\n(.*?)\nPY\n', guide(), re.S).group(1)
    jwks = json.dumps({"keys": [{"kty": "RSA", "n": "A" * 342, "e": "AQAB", "kid": "made-up", "alg": "RS256", "use": "sig"}]})
    (tmp_path / "as-public").mkdir(exist_ok=True)
    (tmp_path / "as-public" / "exchange-client-jwks.json").write_text(jwks)
    (tmp_path / "tunnel.pub").write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFirst secure-claude-lab-tunnel\n")
    if second:
        (tmp_path / "second").mkdir()
        (tmp_path / "second" / "exchange-client-jwks.json").write_text(jwks.replace("made-up", "made-up-2"))
        (tmp_path / "second" / "tunnel.pub").write_text("ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAISecond secure-claude-lab-tunnel\n")
        (tmp_path / "second" / "address").write_text("198.51.100.7\n")
    subprocess.run([sys.executable, "-c", code, str(tmp_path), "203.0.113.5\n", "0" * 40, MODELS, "ami-0123456789abcdef0"],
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
