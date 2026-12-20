# Review of the documentation and the explainer videos

Status: done. Written on 2026-12-19 against `main` at `7673d08` (release 0.18.0);
the review changed no page, video or roadmap line. The owner took all thirteen
documentation findings into the 0.19.0 plan the same day, in the order
[the roadmap](../../../ROADMAP.md) gives, and hands the video findings to other
work. This file was committed with that plan.

The question: what should be improved in the documentation and in the explainer
videos, in what order, and which of it belongs to the 0.19.0 plan and which to the
separate work on videos.

How it was done: five read-only reviewers each read a group of pages as a new
reader would and compared doubtful statements with the code; I checked the
findings the report leans on myself. I watched the seven videos as still frames,
one every three seconds, and read their on-screen text. I did not hear the
narration. No test suite was run and no command of a guide was executed.

Each finding is marked **checked** (compared with the code or the other page) or
**impression** (a judgment, not verified).

## 1. Summary

**The documentation is accurate and too hard to enter.** Statements about what the
code does hold up: option tables, limits, log event names, ports, the broker's stop
phrases and the failure tables all matched, and pull request 141 did its job. What
is wrong is mostly of three kinds:

- A handful of small facts went stale on the last day of 0.18.0 or earlier (a count
  of 25 limits where there are 26, a changelog sentence that contradicts the bullet
  above it, summaries that still describe the lab before Windows).
- One procedure can fail for a reader who follows it exactly: the AWS guide assumes
  the Region `us-east-1` without saying so.
- The way in is poor. The root README does not say who it is for or where to start
  until line 146, the index does not link the three run guides, there is no
  reading order, no single threat-model page, and the same things are explained in
  three to six places. The longest pages (`deploy/aws/README.md` at 41 KB,
  `docs/broker-failure-points.md` at 38 KB, the broker and MCP gateway READMEs at
  20 KB each) carry material that belongs elsewhere.

**The videos are well made and falling behind, and nobody but their maker can
fix them.** Seven narrated videos (about 18 minutes in all) are in `docs/media`.
They were last cut on 2026-12-13 for release 0.15.0. Their source is not in the
repository: the files say "Made with Remotion", and no script, narration text or
project folder is here. Three state facts that are no longer true, none mentions
anything from 0.16.0 to 0.18.0, and the files make up nearly all of the
repository's download size.

## 2. Recommendations in priority order

Sizes: small is under a day and wording only; medium is a day or two, or needs a
decision; large is a new page or a restructuring.

### Documentation

**D1. Correct the facts that are wrong today.** Small. All checked.

| Where | What is wrong | Checked against |
|---|---|---|
| `README.md`, Known limitations | "cover all 25 limits"; both lists have 26. The 15-second item was added without the count | counted both lists |
| `CHANGELOG.md`, 0.18.0, "For someone running the lab" | "no command of the quickstart or of the guides changed", just after a bullet that tells the reader to rerun the MCP guide's tool policy line, which did change | `git diff v0.17.0 v0.18.0` of `README-mcp.md` |
| `README.md`, Running the lab | each component README "covers running and testing that part on its own"; only the two mocks can. The others assume the quickstart's lab paths, and the table order is not a run order | the "Run it" opening of each README |
| `workflow/PROJECT.md`, Commands | "Run locally: follow the component READMEs in the order the root README lists"; the README no longer lists one | `README.md` |
| `components/gateway/README.md`, Limits | "The address, audience and scope are fixed in code"; the address comes from `--addresses`, which neither gateway README mentions | `main` in `gateway.py` |
| `components/broker/README.md` | "What it is" names only the Secure Enclave; "How it works" omits `TpmSigner.cs`, `broker_windows.py`, `broker_reasons.py`; the options table omits the three required certificate options; a real model's tool call is dated 2026-12-07 only; Limits has no line for the 15-second quiet reply | `main` in `broker.py`, `docs/limitations.md` |
| `components/broker/native/README.md`, On a Mac | builds with `xcrun swiftc`, while the broker's own message says to use `native/build_signer.py` | `broker.py` |
| `SECURITY.md` | "a password for a synthetic Keycloak user": there are two; the GitHub token exception is not mentioned | `realm.json` |
| `docs/limitations.md` | does not say the one-hour end has never been reached live (longest run 53 minutes); "No mutual TLS" lacks the README's point that servers never check a client certificate | broker README, the 0.18.0 run's outcome |
| `docs/limitations.md` and `README.md` | one limit is in neither list: the broker takes one request at a time, and one person can keep the Bedrock adapter busy for everyone. It is only in the broker README | `session.lock` in `broker.py` |
| `docs/broker-failure-points.md` | no row for the 15-second gap that ends a Bedrock reply with 504; says all phrases are in `broker_reasons.py`, four are in `broker.py` | `bedrock.py`, `broker.py` |
| `docs/concepts/interactive-session.md`, lock diagram | replies drawn from the gateway straight to Claude Code; they go through the broker | relay path in `broker.py` |
| `docs/concepts/mcp-gateway.md`, Who holds what | draws one tool server and repeats twice in prose that there can be two | the page |
| `docs/concepts/servers-on-aws.md`, first diagram | shows four tunnel ports where the text says five (8090 is missing); says "the owner's address only" where a second is possible | `host-setup.sh`, `template.yaml` |
| `deploy/aws/README.md` | "six services" means three different sets in three places | `host-setup.sh` |
| AWS pages and `two-users.md` | nothing says GitHub's tool server is not on the AWS host; the host's policy names the mock only | `host-setup.sh` |

**D2. Make the AWS guide safe to follow from the top.** Medium. Checked.

- `deploy/aws/README.md`, "2. Create the host": the block that builds the model
  permissions writes `us-east-1`, while `use-bedrock.sh` builds the route from the
  host's own Region. A host made in another Region gets a role for the wrong
  Region and every Bedrock call is refused. "Before you start" asks only for "a
  Region set". Either say `us-east-1` there or build the value from the Region.
- There is no step for changing which models a running host may call. This is the
  backlog line `aws-change-models-step`; the page also gives only Claude Haiku
  4.5's values although 0.18.0 ran Claude Sonnet 4.6. One caution for whoever adds
  it: `tools/tests/test_deploy_template.py` finds the first `update-stack` block on
  the page, so a new block above the existing one changes what that test checks.
- The order on the page is not the order of use. "A second Mac" has parts that
  must happen before step 2 and sits after the Bedrock section; step 6 (delete
  everything) comes after two optional sections. That a powered-off host cannot be
  started again is near the end, not in the opening box.
- `deploy/aws/README-windows.md` says its last run used a real model and gives
  only the mock model's command; it does not mention the three-hour power-off; its
  step 3 has a `HOST-ADDRESS` to replace by hand, the kind of placeholder the
  project's own pitfalls warn about.

Proposed shape (impression): keep steps 1 to 6 together in `README.md` with the
cost, the power-off and "one sitting per host" at the top; move the lab's AWS
user, the switch to Bedrock (with tool calls and changing models), the second
machine, and "Changing the host scripts" (which is for maintainers) to pages of
their own.

**D3. Write one threat-model page.** Large. The gap is checked; the design is an
impression.

`workflow/PRODUCT.md` promises security architects "the threat model". What exists
is eight bullets in the root README and pieces in five other places: two bullets of
`docs/limitations.md`, the table "What stands behind the broker" in
`docs/concepts/broker-failure-map.md` (the best mapping of controls in the
repository), the thief tables in three concept pages, and frozen design specs under
`docs/component-01` and `docs/component-02`. No page says who the attackers are
(someone with a copied token, the model, text a tool returns from GitHub, other
code running as the user, a changed broker), which control stops each, and what is
out of scope. Text from GitHub reaching the model is in the limitations and missing
from the README's "does not defend against" list. A `docs/threat-model.md` with one
trust-boundary diagram would also give the three thief tables one home.

**D4. Rebuild the front door: README, index, quickstart's last step.** Medium.
The missing links are checked; the order is an impression.

- `README.md`: the first screen explains the idea and never names the readers; the
  first link to the quickstart is at line 146. The warning box spends two lines on
  the optional GitHub token exception before the basics. Add one sentence on who
  it is for and a "start here" line.
- `README.md` is 22 KB. Its Documentation section repeats the index; its Tests
  section repeats counts that are also in `workflow/PROJECT.md` and the component
  READMEs; "How this was built" carries tool version strings. The Known
  limitations items run to three and four sentences each, against the project's
  rule of one line each, and are about a fifth of the page.
- `docs/README.md` has no link to the MCP guide, the AWS guide or the Windows
  guide, so a reader who starts there cannot find how to add tools or run on AWS.
  It is one table with videos in the middle and the two code walkthroughs last.
  Split it into Run, Understand, Watch and Evidence, and give a reading order (the
  concept pages already say what each builds on; the index lists them against it).
- `docs/quickstart.md`, "Where to go next": no pointer to `--interactive`, the
  AWS guide, `other-addresses.md` or the Windows guide; "If something goes wrong"
  does not link `docs/broker-failure-points.md`.

**D5. Order the limitations by how much they matter.** Medium. Impression.

`docs/limitations.md` is roughly in the order the limits were found, and the README
copies it. "On AWS, one host holds everything" is 19th; the stop-sequence detail of
a streamed reply is 12th. Group them (who can get a key or token; trust in a server
or host; what was and was not verified; scope of features; Windows) with the
security groups first, and keep the README in the same groups.

**D6. One name for each thing, and a fuller glossary.** Small to medium. Checked.

The model gateway is "LLM gateway" about 15 times, "model gateway" about 16 times
and plain "Gateway" elsewhere, sometimes two of them in one page's diagrams; the
glossary has only "Gateway". Terms the README and quickstart use that the glossary
lacks: session secret, tool server, signing helper, exchange client and its key,
model token and MCP token, fixed prompt against interactive session, Bedrock route,
stop sequence, SSH tunnel, addresses file. Every glossary entry that was checked
agrees with the code.

**D7. One picture of the whole lab, and one "who holds what".** Medium. Checked.

The only whole-lab diagram is in `README.md`, Architecture. It leaves out GitHub's
tool server and the browser, shows no trust boundary as a box (laptop, server side,
outside), and nothing under `docs/` links to it. Separately, a "who holds what"
diagram is drawn six times (four concept pages, `windows-laptop.md` and the
README), and one copy is out of date (see D1). Redraw the big picture with the
boundaries, link it from the top of the index, and let the pages point at one
holder diagram.

**D8. Bring the two code walkthroughs up to today.** Medium. Checked.

`docs/concepts/authorization-server-walkthrough.md` and `gateway-walkthrough.md`
name the caller "Integration test client" and speak of "the Component 5 lab". The
caller today is the broker. The gateway walkthrough shows only the mock model and
leaves out the Bedrock adapter's request check, which runs before the proof is
recorded. These are the pages the README sends an engineer to first.

**D9. Shorten the long component pages and remove repeats.** Medium. The repeats
are checked; where things should go is an impression.

- `components/gateway/README-mcp.md`: its Limits has 19 bullets; the `Mcp-Param`
  headers are explained twice there and again in the broker README; the one-event
  stream rule three times; the GitHub token risks twice. "Add GitHub's tool
  server" (about 130 lines) could be its own page or join
  `docs/concepts/two-tool-servers.md`, which itself repeats much of
  `mcp-gateway.md`.
- `components/broker/README.md`: "What is different from a fixed prompt" says the
  same as a table in `interactive-session.md`; "What it costs in time" is a
  measurement record.
- No README but the broker's has an options table. `--github-token-dir`,
  `MCP_GATEWAY_UPSTREAM_TOKEN`, the authorization server's `init-keys` and
  `lab_exchange.py init-client` appear only inside command blocks.
- The `--text-only` profile is explained in three pages; what the lab's AWS user
  can still do, in three places; "a key belongs to a Mac, not a person", in three.

**D10. A page of messages and what to do, for every service.** Medium. The gap is
checked.

`docs/broker-failure-points.md` covers every broker message, but it is a test
inventory as much as help: its Test and Proof columns dominate.
`docs/concepts/when-a-request-fails.md` lists event names by status and does not say
"if you see this, do that". The gateways and the authorization server have no such
page; the MCP gateway's one start-up line for four causes (backlog line
`mcp-gateway-start-says-which`) is explained nowhere. One confusing case found: when
a Bedrock reply goes quiet after it began, the gateway logs `bedrock_failed` (502)
while Claude Code shows the broker's 504.

**D11. Concept pages that are missing.** Medium each. Checked against the
capability map.

- The signing helper's protocol. Today the Mac's is a section at the end of an MCP
  page and the Windows one is in `windows-laptop.md`.
- Text streaming in the Bedrock adapter: one worker at a time, naming the matched
  stop sequence, a throttle mid-stream. `tool-call-on-bedrock.md` covers only a
  streamed tool call.
- The replay stores: what each database records and for how long. It is spread
  over three pages.
- The exchange client's key on the laptop: drawn in the README, explained nowhere.

Already covered well: Bearer mode as the comparison, session renewal, the tool
policy file.

**D12. Changelog: dates and tag links.** Small. Checked.

No release heading has a date or a link to its tag. The file is 67 KB on one page;
releases before 0.10.0 could move to an archive file. Its "For someone running the
lab" sections are clear and honest.

**D13. Keep history out of current pages.** Small. Impression.

`when-a-request-fails.md` has "Before release 0.5.0…" and "until release 0.6.0"
passages. `deploy/aws/README.md` step 2 sends the reader into a 0.18.0 task record
for why models are refused, without saying what it found. `docs/limitations.md`
uses a frozen Component 6 design spec as the current word on where the client key
belongs in production. Two diagrams are crowded: "How a session ends" in
`interactive-session.md` (8 states, 13 transitions) and the policy flowchart in
`two-tool-servers.md`.

**In good shape, leave alone:** `docs/quickstart.md`, `docs/other-addresses.md`,
`docs/demo.md`, `AGENTS.md`, the READMEs of the two mocks, `oauth-lab` and the
recorded replies, and the concept pages `mcp-request.md`, `property-tests.md`,
`model-checking.md`, `claude-code-release-check.md`, `addresses.md`, `two-users.md`
and `windows-laptop.md`.

### Videos

What exists (checked: file properties, git history, frames):

| File in `docs/media` | Length | Last cut | What it covers |
|---|---|---|---|
| `…-explainer.mp4` (in the README) | 3:22 | 2026-12-13 | A thief copies a token and fails; a credits list maps the story to the standards |
| `…-overview.mp4` | 1:54 | 2026-12-13 | Three ideas, for someone new |
| `…-for-architects.mp4` | 3:29 | 2026-12-13 | Token exchange, the proof on each request, key custody, the MCP gateway, stated limits |
| `…-for-product-and-risk.mp4` | 2:38 | 2026-12-13 | Four controls, evidence, residual risk, a status board |
| `…-how-do-you-know.mp4` | 2:30 | 2026-12-13 | Property tests, deliberate mistakes, model checking, what a pass does not prove |
| `…-two-people-one-gate.mp4` | 1:42 | 2026-12-11 | Two users, each with their own tools |
| `…-watch-it-run.mp4` | 2:54 | 2026-12-11 | The recorded run of 2026-12-08, narrated over screenshots |

All are 1920×1080 with narration and the narration's words on screen. The lengths
in `docs/README.md` match the files. They were made with Remotion (a tool that
renders video from code); the files say so. Where that project is, I do not know.

**V1. Put the videos' source where the project can reach it.** Medium. Checked:
no script, narration text or Remotion project is in the repository, and no page
says how the videos are made. Everything else below depends on this. Until it is
done a video cannot be corrected by anyone else, a release cannot check one
except by watching it, and release 0.15.0's record already says "the spoken
narration was not checked".

**V2. Correct what the videos say that is no longer true.** Small each, once V1
is done. Checked on screen against the code and `workflow/PROJECT.md`.

- Explainer, credits: "A real model calling a tool was shown with one model so
  far." Since 2026-12-19 it is two (Claude Haiku 4.5 and Claude Sonnet 4.6).
- How do you know it works: "45 rules"; there are 48. "261 deliberate mistakes"
  needs a recount (the list has grown since 0.15.0; I did not establish the
  number). Six models and 24 timing rules still hold.
- For architects: the broker is "on the developer Mac" (it also runs on Windows,
  and the same video names the Windows TPM); the MCP section shows one tool server
  with the gateway's "own tool-server credential", where there can now be two
  servers and a GitHub token for each user.
- For product and risk: the status board's "Newest" column is sessions renewed and
  Windows hardware keys, both several releases old; nothing from 0.16.0 to 0.18.0
  is on it. "Planned: identity services on their own host" is still true.
- Two people, one gate: "two small tools" and "no roles or groups yet" are still
  true of the mock; GitHub's server is not mentioned.
- Watch it run: it is the 2026-12-08 run, where the session ends after five
  minutes, with a caption added later saying sessions are now renewed. It is
  honest and it shows an older lab.

**V3. Subjects with no video.** Medium to large each. Impression on which matter.

In rough order of value: a new recorded run from 0.18.0 (a typed session with a
real model that is renewed, replacing or joining "Watch it run"); two tool servers
with GitHub's own; the server side on AWS reached by tunnels; a Windows laptop;
what a person sees when something fails. The overview and explainer need no new
subject.

**V4. Stop keeping the videos in git.** Medium; needs the owner's decision.
Checked: the 24 video files in history add up to 146 MiB and the whole repository
is 133 MB on disk, so nearly all of a clone is video, and each new cut adds about
7 MB for good. GitHub also does not play them from a repository link: the README
has to tell the reader to "select the picture, then View raw to download". Release
assets or a video host would play in the browser and keep clones small. Removing
the old cuts from history would be a force-push, which is the owner's call; not
adding more is the cheap half.

**V5. A transcript beside each video.** Small, once V1 is done. Checked: there is
no caption or transcript file. The words are burned into the picture, which helps a
viewer and not a search or a reviewer. A text file for each video lets a release
compare it with the code, as the docs check does for pages.

**V6. Say which release a video describes.** Small. Checked: no video names a
release, and `docs/README.md` does not either. An end card and a column in the
index would tell a viewer how old a statement is.

**V7. Fewer numbers on screen, and a list of the ones that remain.** Small.
Impression. Every count in a video (45 rules, 261 mistakes, 6 models) is a
future correction. Where a number is the point, keep a short list of "facts this
video states" with the source, so a release can check them in a minute.

**V8. The slide deck.** `docs/media/secure-claude-code-deck.pdf` shows the same
2026-12-08 run as "Watch it run" and will age with it. I did not open it.

## 3. The two lists

### For the work on videos

In order: V1 (source and how it is made), V2 (corrections), V5 and V6
(transcripts, release named), V4 (where the files live; owner decides), V3 (new
videos, starting with a 0.18.0 recorded run), V7 (numbers), V8 (deck). V4 and V6
each need a small change to `README.md` and `docs/README.md`, which the
documentation tasks below should leave room for.

### Candidate tasks for the 0.19.0 plan

Names are suggestions. None is on the roadmap.

1. **docs-stale-facts** — Correct the sixteen checked errors listed under D1, among
   them the count of limits, the 0.18.0 changelog sentence, the gateway README's
   "fixed in code", the broker README's missing Windows parts and the three
   diagrams that no longer match. Wording only. Small. (Documentation)
2. **aws-guide-region-and-models** — The AWS guide states the Region it needs or
   builds the model permissions from it, gains the step for changing models on a
   running host (takes in backlog line `aws-change-models-step`), and the Windows
   page gains the Bedrock command and the power-off. Changes a documented
   procedure, so it gets a verifier pass and a host rehearsal. Medium. D2.
   (Hosted identity services)
3. **aws-guide-reorder** — The AWS guide in the order it is used, with the lab's
   AWS user, Bedrock, the second machine and the maintainer's section on pages of
   their own. Medium; best after task 2 or with it. D2. (Hosted identity services)
4. **threat-model-page** — One page that names the attackers, the control that
   stops each with a link to its test, and what is out of scope, with a
   trust-boundary diagram; the three thief tables and the README's section point
   to it. Large. D3, part of D7. (Verification evidence)
5. **docs-front-door** — The README says who it is for and where to start, loses
   what repeats the index, and holds each limitation to one line; the index is
   split into Run, Understand, Watch and Evidence with a reading order and links to
   the three guides; the quickstart's last section points onward. Medium. D4.
   (Documentation)
6. **limitations-by-importance** — The limitations grouped, security first, the
   same groups in the README. Medium; do with task 5, since both rewrite the
   README's list. D5. (Documentation)
7. **one-name-and-glossary** — One name for the model gateway in every page and
   diagram, and the missing glossary entries. Small to medium. D6. (Documentation)
8. **lab-big-picture** — The whole-lab diagram redrawn with GitHub's server, the
   browser and the trust boundaries, linked from the index, and one "who holds
   what" diagram that the others point to. Medium. D7. (Documentation)
9. **walkthroughs-today** — The authorization server and gateway walkthroughs name
   the broker as the caller and show the Bedrock branch. Medium. D8.
   (Documentation)
10. **component-pages-trimmed** — The broker and MCP gateway READMEs lose what a
    concept page already says, repeated limits are merged, and each README gets an
    options table. Medium. D9. (Documentation)
11. **messages-and-what-to-do** — One page of each service's messages with what to
    do, apart from the evidence tables. Medium; pairs with backlog line
    `mcp-gateway-start-says-which`, which changes the messages themselves. D10.
    (Local credential broker; MCP gateway)
12. **missing-concept-pages** — The signing helper, text streaming on Bedrock, and
    the replay stores, each with a diagram. Medium each; could be three tasks.
    D11. (Sender-constrained access; Gateway and inference)
13. **changelog-dates** — A date and tag link on every release heading; older
    releases in an archive file. Small. D12. Fold D13's small items into task 1.
    (Documentation)

If only part fits: tasks 1 and 2 fix what is wrong, and 4 and 5 are what a new
reader and a security architect gain most from. Tasks 5 to 10 touch overlapping
pages, so they are better done one after another than side by side.

One thing to settle first: `workflow/PRODUCT.md` lists Documentation as "done".
Most of these tasks reopen it; the plan should say so in that line.

## 4. What was not reviewed, and why

- **The narration.** No speech-to-text tool is on this Mac and I did not download
  one. The on-screen words appear to follow the narration; that was not confirmed.
- **Frames between the samples.** One frame every three seconds; a statement shown
  for less could have been missed.
- **The slide deck (PDF).** Not opened.
- **Frozen history:** `docs/component-NN/` and `workflow/releases/`, except where a
  current page leans on them.
- **`CHANGELOG.md` below its top three releases**, and the decision records.
- **Counts of tests** in the READMEs: no suite was run, by the task's rule.
- **Whether the guides work when followed.** Commands were compared with the code
  as text and not run. The Region finding in D2 is from reading the scripts, not
  from a failed host.
- **How the Mermaid diagrams render on GitHub.** They were read as source.
- **Parts of the AWS scripts** (`rehearse.sh`, most of `rehearse-checks.sh`, parts
  of `host-setup.sh`), the cost figure and the counts of rehearsal checks.
- **The areas pull request 141 covered**, except where something there was still
  wrong (`mcp-gateway.md`'s diagram).
- **The number of deliberate mistakes today**, needed for V2.

Needed from the owner to finish the video review: where the Remotion project and
the narration scripts are.
