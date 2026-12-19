# A new Claude Code release, checked every day

The lab's own code changes only when someone changes it. Claude Code does not:
it updates itself, often several times a week, and the broker depends on
details of it that no contract fixes. This page shows what the broker depends
on, how a job tries the newest Claude Code against the broker every day, how
that job was itself tested, and what a green run does and does not tell you.

## Why the lab can break without anyone touching it

The broker starts Claude Code as a child program and stands between it and the
gateways. Each arrow below is something the broker expects of Claude Code, and
a release can change any of them.

```mermaid
flowchart LR
    B["The broker"]
    C["Claude Code<br/>(updates itself)"]
    B -->|"1 · options it is started with<br/>--print, --tools, --mcp-config,<br/>--allowedTools, --output-format"| C
    B -->|"2 · variables it is given<br/>the broker's address, a disposable secret,<br/>its own traffic turned off"| C
    C -->|"3 · model requests<br/>in the Anthropic Messages form,<br/>within the text-only limits"| B
    C -->|"4 · tool requests<br/>with the Mcp-Method header"| B
    C -->|"5 · its report of the session<br/>(stream-json): the tools it listed<br/>and its reply"| B
    classDef lab fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef other fill:#7c2d12,stroke:#fb923c,color:#fff
    class B lab
    class C other
```

None of these is promised to stay the same. The report format in particular is
described by Claude Code as it is today, not as a fixed interface. Before this
job existed, three checks tried all five by hand, and two of them once failed
for a week without anyone knowing.

## What the job does

The workflow [`claude-code.yml`](../../.github/workflows/claude-code.yml) runs on
one of GitHub's Linux machines. It uses no account and no secret: the model is
the lab's mock, or a stand-in for Amazon Bedrock, so Claude Code never needs
Anthropic.

```mermaid
flowchart TD
    T["Started by:<br/>the daily schedule · any push · a person"]
    I["Install the newest Claude Code from npm<br/>and write its version to the summary page"]
    T --> I
    I --> A & M & X
    subgraph checks["Three checks, each the real Claude Code with a fixed prompt"]
        A["Text-only check<br/>broker → model gateway →<br/>Bedrock adapter → stand-in for Bedrock"]
        M["MCP check<br/>broker → both gateways →<br/>mock model, mock tool server and<br/>a stand-in for GitHub's server"]
        X["MCP check with the Bedrock adapter<br/>broker → both gateways →<br/>stand-in for Bedrock and mock tool server"]
    end
    A & M & X --> V{"All three<br/>passed?"}
    V -->|yes| G["Green<br/>this version works with the broker,<br/>for what the checks try"]
    V -->|no| R["Red<br/>the step that failed says which path broke;<br/>GitHub can email the owner"]
    classDef tool fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef lab fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class T,I,V tool
    class A,M,X lab
    class G good
    class R bad
```

What each check proves when it passes:

| Check | It passes only if |
|---|---|
| Text-only | Claude Code starts with the broker's options and variables, and sends a request that the gateway's strictest route accepts: no thinking, no tools, within the output limit. |
| MCP | Claude Code lists exactly the two tools the user is allowed, one of the mock's and one of GitHub's, calls each through the broker and the MCP gateway, and prints both results. The stand-in for GitHub's server was sent that user's GitHub token and nothing else was asked of it. The broker reads all of that from Claude Code's report. |
| MCP with the Bedrock adapter | Claude Code lists exactly one tool, the mock's `lab_echo`, calls it and prints its result; GitHub's server is not part of this check. The adapter was offered exactly that one tool and was sent the tool's result in a form it can translate for Bedrock. |

The three are the same commands a person can run:
[how](../../components/gateway/README.md#the-real-claude-code-cli-offline).

## Why it is not required for a merge

The job runs on every push as well, so a change to the broker is tried with
the newest Claude Code before it merges. It is deliberately left out of the
checks that `main` requires. A Claude Code release can turn it red on a pull
request that changed nothing about Claude Code, and a required check would
then block every merge, the fix included, until the fix passed.

So a red line from this job has two possible causes, and the first thing to
find out is which.

```mermaid
flowchart TD
    R["The Claude Code job is red"]
    Q{"Is the newest run<br/>on main red too?"}
    N["A new Claude Code release<br/>broke something.<br/>Compare the version on the summary page<br/>with the last green run's"]
    P["This branch's change broke it.<br/>Fix the change"]
    D{"What changed<br/>in Claude Code?"}
    F["The broker adapts<br/>(a bug-fix task, with a plan<br/>if it touches the local boundary)"]
    L["Nothing the lab can adapt to:<br/>a listed limitation, and the last<br/>version that works is named"]
    R --> Q
    Q -->|yes| N --> D
    Q -->|no| P
    D -->|"an option, a variable,<br/>the report, a request's shape"| F
    D -->|"something the lab<br/>relies on is gone"| L
    classDef tool fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class Q,D tool
    class R,N,L bad
    class P,F good
```

## Testing the check

A check that cannot fail tells you nothing. Before the job was accepted, the
broker was broken on purpose twice, each on a branch that was deleted
afterwards
([record](../../workflow/releases/0.17.0/claude-code-release-check/outcome.md)).

| What was changed | What it stands for | Text-only | MCP | MCP with Bedrock adapter |
|---|---|---|---|---|
| An option the broker passes was misspelt | Claude Code no longer accepts an option | passed | failed | failed |
| The broker was made to look for another name in the report | Claude Code changed its report's format | passed | failed | failed |

The text-only check passed both times because it uses neither that option nor
the report. That is why there are three checks and each is its own step: the
step that fails points at the path that broke.

## What a green run does not tell you

- **A session a person types in.** The three checks use fixed prompts. With
  `--interactive` the broker also writes Claude Code's first-run configuration
  and answers its question about trusting the folder; a release can change
  both, and nothing automatic tries them.
- **Windows.** The checks start the gateway in the same process, and the
  gateway does not run on Windows. Claude Code on Windows is tried by hand.
- **An option that is silently ignored.** If Claude Code stopped honouring
  `--setting-sources ""` or `--strict-mcp-config` without refusing them, the
  job would still pass: GitHub's machine has a clean home folder, so there is
  nothing for those options to keep out.
- **Claude Code's own traffic.** The broker turns off telemetry, updates and
  error reports for its child. Nothing in the job watches for a connection to
  the internet, so it would not notice if a release ignored those variables.
- **That the schedule is still running.** GitHub can delay or skip a daily
  run, and stops them after 60 days in which nothing changes in the
  repository. Nothing turns red when it does; the Actions page shows the date
  of the last run.
- **A real model.** The model here is scripted. What a real model does with
  the same requests is shown only by a live run on AWS.

The first two have their own lines on the
[roadmap's backlog](../../workflow/ROADMAP.md#backlog); the next two are
accepted there as known gaps.
