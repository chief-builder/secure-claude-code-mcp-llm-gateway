# Rules checked on generated inputs

Most of the lab's tests check an example that someone thought of: this request
gets that answer. This page is about a second kind, the property test, which
checks a rule on thousands of inputs that nobody wrote down. It shows how a rule
becomes a test, how the test is itself tested, and what a pass does and does not
tell you. How to add one is in
[the `verify-properties` skill](../../.claude/skills/verify-properties/SKILL.md).

## From a rule to a verdict

```mermaid
flowchart TD
    R["1 · A rule in plain words<br/>'a nonce is accepted from 5 seconds before<br/>it was made until 60 seconds after'<br/>written and committed first"]
    O["2 · The rule again, as a few lines of Python<br/>inside the test (the second opinion)"]
    G["3 · Hypothesis generates inputs<br/>values at each limit, wrong kinds,<br/>huge numbers, broken text"]
    C{"4 · Real code and<br/>second opinion agree<br/>on every input?"}
    P["Pass<br/>good evidence, not proof"]
    S["Hypothesis shrinks the input<br/>to the smallest one that disagrees"]
    Q{"5 · Which one<br/>is wrong?"}
    F["The code: a finding<br/>test kept, marked 'expected to fail',<br/>filed on the roadmap"]
    W["The rule: corrected in its own commit,<br/>with the reason"]
    R --> O --> G --> C
    C -->|yes| P
    C -->|no| S --> Q
    Q -->|the code| F
    Q -->|the rule| W --> O
    classDef rule fill:#1e3a8a,stroke:#60a5fa,color:#fff
    classDef tool fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class R,O,W rule
    class G,S,C,Q tool
    class P good
    class F bad
```

Three things in this picture matter more than the rest.

- **The rule comes first.** It is written in
  [`rules.md`](../../workflow/verification/properties/rules.md) and committed
  before its test exists. The history then shows that the rule was not shaped to
  fit whatever the code already did.
- **The test holds a second opinion.** It states the rule again in plain Python
  and compares the real function with that. A test that got its expected answer
  by calling the function under test could only agree with itself.
- **A disagreement has two possible causes.** Sometimes the code is wrong, and
  sometimes the rule said more than was meant. The first run of this method
  corrected about half of its rules, in commits that say why, and found five
  low-severity defects in the code as well.

## Testing the test

A test that cannot fail checks nothing. So each rule also has at least one
**mutant**: the code with one deliberate mistake, such as `<` turned into `<=` or
a check removed.

```mermaid
flowchart LR
    L["mutants.toml<br/>one deliberate mistake per entry"] --> K["A temporary copy<br/>of the components"]
    K --> M["The mistake is made<br/>in the copy"]
    M --> T["The rule's tests run<br/>against the copy"]
    T -->|"tests fail"| A["caught<br/>the test can see this mistake"]
    T -->|"tests pass"| B["SURVIVED<br/>the test is too weak here:<br/>generate the input at that limit"]
    classDef tool fill:#3f3f46,stroke:#a1a1aa,color:#fff
    classDef good fill:#14532d,stroke:#4ade80,color:#fff
    classDef bad fill:#7c2d12,stroke:#fb923c,color:#fff
    class L,K,M,T tool
    class A good
    class B bad
```

The working tree is never changed: every mistake is made in a copy that is thrown
away. A list of mistakes that are all caught is not a measure of completeness:
when an independent verifier made 48 mistakes of its own, the first version of
these tests missed 22, and each of those became a fixed input or a new rule. The same step done by hand, for the example tests, is the project's rule
that a task which adds a security check shows the check is really tested.

## What a pass means

| | Example test | Property test |
|---|---|---|
| Checks | The inputs someone wrote | Thousands of generated inputs, aimed at the limits |
| Finds | What the author expected could go wrong | Also what the author did not think of |
| A pass says | These inputs behave | No generated input broke the rule |
| Cannot see | Any other input | An input that was never generated, and anything that depends on two things happening at once |

In continuous integration the generated inputs are the same on every run, so a
pull request does not fail by chance. On a developer's machine they are random,
and that is where a new input is found.

## What the rules cover

The rules judge one request at a time, in six areas: DPoP proofs and nonces; the
token and time checks of the exchange, with its replay store in one process; the
three strict JSON readers; the gateways' credential, token and tool rules;
the Bedrock request translation and the broker's local boundary, with the
Windows signing helper; and the lab's addresses file. Two requests
racing each other are outside what this method can see.
