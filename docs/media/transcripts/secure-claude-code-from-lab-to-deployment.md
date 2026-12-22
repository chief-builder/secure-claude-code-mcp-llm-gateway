# Transcript: From lab to deployment

The narration of [`secure-claude-code-from-lab-to-deployment.mp4`](../secure-claude-code-from-lab-to-deployment.mp4), word for word. It describes release 0.19.0.

The lab shows a design on one machine, with two test users. An organization with a thousand developers would keep the design, and replace most of the parts. This video says which is which.

One caution first. This is advice, not a tested procedure. Nothing said here about a larger deployment was built or run in this project.

Five rules are worth keeping. First, the coding tool holds nothing worth stealing. Second, a token is short-lived, and tied to a key. Third, one token for each destination. Fourth, a secret for something downstream stays at its gateway. Fifth, each person's tools are decided in one place, and written down. Each rule rests on a published standard, so none depends on the lab's own code.

Now, what to replace. Start with identity. In place of Keycloak and two test users, use the organization's own identity provider, with its groups and its multi-factor sign-in. In place of the lab's small authorization server, use the identity provider's own token exchange, or a hardened service that keeps its signing key in a key management service.

Next, the lab's first listed limitation. The broker's client key is a file on the laptop. Replace it with a credential for each device, issued by device management. Or move the exchange to a service off the laptop.

Then, make the gateways a real service. Several instances, behind a load balancer. A shared store for used proofs. Central logs, with alerts. Tool rules taken from directory groups. And tool server tokens in a secrets manager. Certificates from the organization's own authority. And at the gateways, a proof of the device, such as mutual TLS.

Then, reach every laptop. Package the broker and the signing helper as one signed installer, pushed by device management. Make the hardware key the rule, which needs the device to prove it. And enforce on the servers every rule that matters, because a person can run a changed broker. Roll out in rings, starting with a pilot team. And set Claude Code's managed settings, for what a person may do in the tool.

The lab leaves some questions open. It was never measured under load. A person who is disabled keeps a running session for up to five minutes. An unlocked laptop in the wrong hands is not defended. And there is no spending limit, and no rule on what may be sent to a model. And images, thinking, and prompt caching are not carried to Bedrock.

A reasonable order of work. One: run the lab as it is. Two: put in your own identity provider. Three: move the keys off files. Four: make the gateways a service. Five: take the tool rules from directory groups. Six: package the laptop side, and pilot with one team.

Keep the five rules. Replace the parts. And check each step the way the lab does: break the rule on purpose, and see a test fail.
