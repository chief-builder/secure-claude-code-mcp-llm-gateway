"""The lab's AWS user and the ceiling on the host's role, checked without AWS.

Two policy files decide what a stolen access key could do: operator-policy.json,
what the lab's AWS user may do, and host-boundary.json, the most the host's role
may ever do. AWS alone can say whether they work; these rules say they have not
been loosened.
"""

import copy
import json
from pathlib import Path

import pytest
import yaml

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "aws"
OPERATOR = json.loads((DEPLOY / "operator-policy.json").read_text())
BOUNDARY = json.loads((DEPLOY / "host-boundary.json").read_text())
TEMPLATE = yaml.safe_load((DEPLOY / "template.yaml").read_text())

BOUNDARY_NAME = "secure-claude-lab-host-boundary"
ROLES = "arn:aws:iam::*:role/secure-claude-lab-*"
PROFILES = "arn:aws:iam::*:instance-profile/secure-claude-lab-*"
UNDER_THE_BOUNDARY = {"ArnLike": {"iam:PermissionsBoundary": f"arn:aws:iam::*:policy/{BOUNDARY_NAME}"}}
THROUGH_THE_STACK = {"ForAnyValue:StringEquals": {"aws:CalledVia": "cloudformation.amazonaws.com"}}
TO_EC2 = {"StringEquals": {"iam:PassedToService": "ec2.amazonaws.com"}}
SIZES = {"Effect": "Deny", "Action": "ec2:RunInstances", "Resource": "arn:aws:ec2:*:*:instance/*",
         "Condition": {"StringNotEquals": {"ec2:InstanceType": ["t3.medium", "t3.large"]}}}

# Every IAM action the lab's user has. None creates or edits a policy of its own,
# attaches one, or sets or removes a boundary. Adding one is a decision.
IAM_ACTIONS = {"iam:CreateRole", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:DeleteRole", "iam:GetRole",
               "iam:TagRole", "iam:GetRolePolicy", "iam:CreateInstanceProfile", "iam:DeleteInstanceProfile",
               "iam:GetInstanceProfile", "iam:AddRoleToInstanceProfile", "iam:RemoveRoleFromInstanceProfile",
               "iam:PassRole", "iam:ListRoles", "iam:ListInstanceProfiles"}
# Removing a role's policy must NOT need the boundary: with it, the removal was refused
# for a role that was never made, and a failed stack could not roll back (seen on AWS).
# The lab's user can only make roles under the boundary, so this reaches further only
# for a role an administrator made under the lab's name.
NEED_THE_BOUNDARY = {"iam:CreateRole", "iam:PutRolePolicy"}
STACK_ACTIONS = {"cloudformation:CreateStack", "cloudformation:UpdateStack", "cloudformation:DeleteStack",
                 "cloudformation:DescribeStacks", "cloudformation:DescribeStackEvents",
                 "cloudformation:DescribeStackResources", "cloudformation:ValidateTemplate"}
THE_STACK = "arn:aws:cloudformation:*:*:stack/secure-claude-lab/*"
# Every EC2 action the lab's user has. CloudFormation acts for whoever wrote the
# template, so each action here is one a stolen key could aim at the account.
EC2_READS = {"ec2:DescribeImages", "ec2:DescribeInstances", "ec2:DescribeInstanceStatus", "ec2:DescribeVolumes",
             "ec2:DescribeSecurityGroups", "ec2:DescribeKeyPairs", "ec2:DescribeLaunchTemplates",
             "ec2:DescribeLaunchTemplateVersions", "ec2:DescribeVpcs", "ec2:DescribeSubnets", "ec2:DescribeTags",
             "ec2:GetConsoleOutput"}
EC2_CHANGES = {"ec2:CreateSecurityGroup", "ec2:DeleteSecurityGroup", "ec2:ImportKeyPair", "ec2:DeleteKeyPair",
               "ec2:CreateLaunchTemplate", "ec2:CreateLaunchTemplateVersion", "ec2:DeleteLaunchTemplate",
               "ec2:RunInstances", "ec2:TerminateInstances", "ec2:CreateTags"}
# A firewall rule may be added or removed only on a group the lab tagged. The rule
# itself is a second resource of the same call, new and so untagged.
FIREWALL = {"ec2:AuthorizeSecurityGroupIngress", "ec2:RevokeSecurityGroupIngress"}
ON_THE_LABS_GROUP = ("arn:aws:ec2:*:*:security-group/*",
                     {**THROUGH_THE_STACK, "StringEquals": {"aws:ResourceTag/project": "secure-claude-lab"}})
THE_RULE_ITSELF = ("arn:aws:ec2:*:*:security-group-rule/*", THROUGH_THE_STACK)
KEY_PAIR_ACTIONS = {"ssm:PutParameter", "ssm:DeleteParameter"}
KEY_PAIR_PATH = "arn:aws:ssm:*:*:parameter/ec2/keypair/*"
BOUNDARY_STATEMENT = {"Effect": "Allow", "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                      "Resource": ["arn:aws:bedrock:*::foundation-model/*", "arn:aws:bedrock:*:*:inference-profile/*"]}


def as_list(value):
    return value if isinstance(value, list) else [value]


def without_sid(statement):
    return {key: value for key, value in statement.items() if key != "Sid"}


def problems(operator, boundary, template):
    """Every rule the two policies and the role break, as a list of short sentences."""
    found = []
    statements = operator["Statement"]
    if any(set(statement) - {"Sid", "Effect", "Action", "Resource", "Condition"} for statement in statements):
        found.append("a statement uses a field beyond the plain five")
        return found
    denies = [statement for statement in statements if statement["Effect"] != "Allow"]
    if [without_sid(statement) for statement in denies] != [SIZES]:
        found.append("the one refusal, of other instance sizes, is missing or changed")
    seen = set()
    for statement in statements:
        if statement["Effect"] != "Allow":
            continue
        actions, resources = as_list(statement["Action"]), as_list(statement["Resource"])
        condition = statement.get("Condition")
        seen.update(actions)
        for action in actions:
            service, _, name = action.partition(":")
            if "*" in action or "?" in action:
                found.append(f"{action} is a pattern, not one action")
            elif service == "iam":
                if action in NEED_THE_BOUNDARY and (condition != UNDER_THE_BOUNDARY or resources != [ROLES]):
                    found.append(f"{action} is allowed for a role without the boundary")
                elif action == "iam:PassRole" and (condition != TO_EC2 or resources != [ROLES]):
                    found.append("a role may be handed to something other than EC2")
                elif action in ("iam:ListRoles", "iam:ListInstanceProfiles"):
                    pass
                elif action == "iam:DeleteRolePolicy" and condition is not None:
                    found.append("removing a role's policy has a condition, so a failed stack cannot roll back")
                elif not set(resources) <= {ROLES, PROFILES}:
                    found.append(f"{action} reaches beyond the lab's own roles")
            elif service == "ec2":
                if action in FIREWALL:
                    if (statement["Resource"], condition) not in (ON_THE_LABS_GROUP, THE_RULE_ITSELF):
                        found.append(f"{action} reaches a security group the lab did not make")
                elif action not in EC2_READS | EC2_CHANGES:
                    found.append(f"{action} is an EC2 action the lab's user did not have")
                elif action in EC2_CHANGES and condition != THROUGH_THE_STACK:
                    found.append(f"{action} is allowed outside the stack")
            elif service == "cloudformation":
                if action != "cloudformation:ValidateTemplate" and resources != [THE_STACK]:
                    found.append(f"{action} reaches a stack other than the lab's")
            elif service == "ssm":
                if resources != [KEY_PAIR_PATH] or condition != THROUGH_THE_STACK:
                    found.append(f"{action} reaches beyond the key pair's own path")
            else:
                found.append(f"{action} is from a service the lab's user does not need")
    by_service = {service: {action for action in seen if action.startswith(service + ":")}
                  for service in ("iam", "cloudformation", "ssm")}
    listing = [(as_list(s["Action"]), s.get("Resource"), s.get("Condition")) for s in statements
               if "iam:ListInstanceProfiles" in as_list(s.get("Action", []))]
    if listing != [(["iam:ListRoles", "iam:ListInstanceProfiles"], "*", None)]:
        found.append("the nothing-left check cannot list roles and instance profiles")
    if "iam:DeleteRolePolicy" not in seen:
        found.append("a role's policy cannot be removed, so a stack cannot be deleted")
    if not by_service["iam"] <= IAM_ACTIONS:
        found.append("an IAM action was added: " + ", ".join(sorted(by_service["iam"] - IAM_ACTIONS)))
    if not by_service["cloudformation"] <= STACK_ACTIONS:
        found.append("a CloudFormation action was added")
    if not by_service["ssm"] <= KEY_PAIR_ACTIONS:
        found.append("a Systems Manager action was added")
    if len("".join(json.dumps(operator).split())) > 6144:
        found.append("the policy is longer than AWS allows")

    if [without_sid(statement) for statement in boundary["Statement"]] != [BOUNDARY_STATEMENT]:
        found.append("the boundary allows something other than calling Bedrock models")
    role = template["Resources"]["Role"]["Properties"]
    if role.get("PermissionsBoundary") != {"Fn::Sub": "arn:aws:iam::${AWS::AccountId}:policy/" + BOUNDARY_NAME}:
        found.append("the host's role does not carry the boundary")
    inside = [action for policy in role.get("Policies", []) for statement in policy["PolicyDocument"]["Statement"]
              for action in as_list(statement["Action"])]
    if not set(inside) <= set(BOUNDARY_STATEMENT["Action"]):
        found.append("the role's own policy asks for something the boundary refuses")
    return found


def test_the_policies_keep_their_rules():
    assert problems(OPERATOR, BOUNDARY, TEMPLATE) == []


def statement(sid):
    index, = [index for index, item in enumerate(OPERATOR["Statement"]) if item["Sid"] == sid]
    return ["operator", "Statement", index]


def change(path, value):
    def apply(files):
        target = files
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
BOUND = statement("ARoleOnlyUnderTheBoundary")
REST = statement("TheRestOfTheHostsRole")
PASS = statement("HandTheRoleToEc2Only")
MAKE = statement("MakeAndRemoveTheHostThroughTheStackOnly")
LOOK = statement("LookAtEc2")
GROUP = statement("FirewallRulesOnTheLabsOwnGroupOnly")
RULE = statement("TheRulesThemselves")
SIZE = statement("OnlyTheLabsInstanceSizes")
STACK = statement("TheStackItself")
KEYS = statement("WhatTheKeyPairResourceAsksFor")
LEFT = statement("TheNothingLeftCheck")
ROLE = ["template", "Resources", "Role", "Properties"]
ANYTHING = {"Sid": "Extra", "Effect": "Allow", "Action": "s3:GetObject", "Resource": "*"}


def add(*actions):
    return lambda existing: [*as_list(existing), *actions]


@pytest.mark.parametrize("break_it", [
    change([*BOUND, "Condition"], DELETE),
    # The nothing-left check must keep working: found missing by a verifier.
    change([*LEFT, "Action"], "iam:ListRoles"),
    change([*LEFT, "Resource"], "arn:aws:iam::*:role/secure-claude-lab-*"),
    change([*LEFT, "Condition"], THROUGH_THE_STACK),
    change([*BOUND, "Condition"], {"ArnLike": {"iam:PermissionsBoundary": "arn:aws:iam::*:policy/*"}}),
    change([*BOUND, "Condition"], {"ArnNotLike": UNDER_THE_BOUNDARY["ArnLike"]}),
    change([*BOUND, "Resource"], "*"),
    change([*BOUND, "Action"], add("iam:AttachRolePolicy")),
    change([*BOUND, "Action"], add("iam:PutRolePermissionsBoundary")),
    change([*BOUND, "Action"], add("iam:DeleteRolePermissionsBoundary")),
    change([*BOUND, "Action"], add("iam:DeleteRolePolicy")),
    change([*REST, "Action"], lambda actions: [action for action in actions if action != "iam:DeleteRolePolicy"]),
    change([*REST, "Condition"], UNDER_THE_BOUNDARY),
    change([*REST, "Action"], add("iam:CreateRole")),
    change([*REST, "Action"], add("iam:PutRolePolicy")),
    change([*REST, "Action"], add("iam:CreatePolicyVersion")),
    change([*REST, "Action"], add("iam:UpdateAssumeRolePolicy")),
    change([*REST, "Action"], add("iam:PutUserPolicy")),
    change([*REST, "Action"], add("iam:*")),
    change([*REST, "Action"], add("iam:Put*")),
    change([*REST, "Resource"], "*"),
    change([*REST, "Resource"], add("arn:aws:iam::*:role/*")),
    change([*PASS, "Condition"], DELETE),
    change([*PASS, "Condition"], {"StringEquals": {"iam:PassedToService": "cloudformation.amazonaws.com"}}),
    change([*PASS, "Resource"], "*"),
    change([*MAKE, "Condition"], DELETE),
    change([*MAKE, "Condition"], {"ForAnyValue:StringEquals": {"aws:CalledVia": "ec2.amazonaws.com"}}),
    change([*MAKE, "Condition"], {"ForAllValues:StringEquals": THROUGH_THE_STACK["ForAnyValue:StringEquals"]}),
    change([*LOOK, "Action"], add("ec2:TerminateInstances")),
    change([*LOOK, "Action"], add("ec2:AuthorizeSecurityGroupIngress")),
    change([*LOOK, "Action"], add("ec2:*")),
    change([*LOOK, "Action"], add("ec2:Get*")),
    change([*MAKE, "Action"], add("ec2:*")),
    change([*MAKE, "Action"], add("ec2:Modify?nstanceAttribute")),
    change([*LOOK, "Action"], add("ec2:DescribeInstanceAttribute")),
    change([*LOOK, "Action"], add("ec2:GetPasswordData")),
    change([*MAKE, "Action"], add("ec2:ModifyInstanceAttribute")),
    change([*MAKE, "Action"], add("ec2:AuthorizeSecurityGroupIngress")),
    change([*MAKE, "Action"], add("ec2:AuthorizeSecurityGroupEgress")),
    change([*GROUP, "Condition", "StringEquals"], DELETE),
    change([*GROUP, "Condition", "StringEquals", "aws:ResourceTag/project"], "*"),
    change([*GROUP, "Condition", "ForAnyValue:StringEquals"], DELETE),
    change([*GROUP, "Resource"], "*"),
    change([*RULE, "Resource"], "*"),
    change([*RULE, "Resource"], "arn:aws:ec2:*:*:security-group/*"),
    change([*RULE, "Condition"], DELETE),
    change([*KEYS, "Condition"], DELETE),
    change(SIZE, DELETE),
    change([*SIZE, "Effect"], "Allow"),
    change([*SIZE, "Condition", "StringNotEquals", "ec2:InstanceType"], add("p5.48xlarge")),
    change([*SIZE, "Condition"], {"StringEquals": SIZES["Condition"]["StringNotEquals"]}),
    change([*SIZE, "Resource"], "arn:aws:ec2:*:*:instance/i-none"),
    change([*STACK, "Resource"], "*"),
    change([*STACK, "Action"], add("cloudformation:CreateChangeSet")),
    change([*STACK, "Action"], add("cloudformation:SetStackPolicy")),
    change([*KEYS, "Resource"], "*"),
    change([*KEYS, "Action"], add("ssm:GetParameter")),
    change([*KEYS, "Action"], add("ssm:SendCommand")),
    change(["operator", "Statement"], lambda existing: [*existing, ANYTHING]),
    change(["operator", "Statement"], lambda existing: [*existing, {**ANYTHING, "Action": "*"}]),
    change([*REST, "NotAction"], "iam:DeleteUser"),
    change([*REST, "NotResource"], "arn:aws:iam::*:user/*"),
    change(["operator", "Statement"], lambda existing: [*existing, {"Sid": "Pad", "Effect": "Allow",
           "Action": ["ec2:Describe" + "A" * 40 + str(n) for n in range(80)], "Resource": "*"}]),
    change(["boundary", "Statement", 0, "Action"], "*"),
    change(["boundary", "Statement", 0, "Action"], add("iam:PassRole")),
    change(["boundary", "Statement", 0, "Resource"], "*"),
    change(["boundary", "Statement"], lambda existing: [*existing, ANYTHING]),
    change([*ROLE, "PermissionsBoundary"], DELETE),
    change([*ROLE, "PermissionsBoundary"], "arn:aws:iam::aws:policy/AdministratorAccess"),
    change([*ROLE, "Policies", 0, "PolicyDocument", "Statement", 0, "Action"], add("s3:GetObject")),
])
def test_each_rule_is_really_checked(break_it):
    files = copy.deepcopy({"operator": OPERATOR, "boundary": BOUNDARY, "template": TEMPLATE})
    break_it(files)
    assert problems(files["operator"], files["boundary"], files["template"]) != []
