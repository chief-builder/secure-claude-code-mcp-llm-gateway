---
name: verify-properties
description: Property-based tests for this project with the Hypothesis library - write a rule that must hold for every input, test it against generated inputs, and show the test can fail by breaking the code on purpose. Use when adding or changing a validation, parsing or decision rule, when asked to "verify properties" or to run the property tests, or to re-check the rules after a change to a module they judge.
---

# Verify properties

An ordinary test checks an example someone thought of. A property test states a
rule that must hold for **every** input and lets a tool generate thousands of
inputs, many of them awkward on purpose, that try to break it. A pass is good
evidence, not proof: an input that was never generated could still break the rule.

Use this for rules that judge **one request at a time**: validation, parsing,
decision tables, what crosses a boundary. It cannot see two things happening at
once; that is what `verify-tlaplus` is for.

## Where things are

| What | Where |
| --- | --- |
| The rules, in plain words | `workflow/verification/properties/rules.md` |
| The tests | `components/<component>/tests/test_*_properties.py` |
| The deliberate mistakes | `workflow/verification/properties/mutants.toml` |
| The script that applies them | `.claude/skills/verify-properties/scripts/mutants.py` |
| Shared Hypothesis settings | `conftest.py` in the repository root |

## Adding or changing a rule

Do the steps in this order. The order is the point.

1. **Write the rule in `rules.md` first, and commit it before its test exists.**
   One sentence a reader can check against the code: what is accepted, exactly
   when, and which error refuses everything else. Give it the next ID in its
   section. Git history is then the proof that the rule was not bent to fit the
   code. Changing a rule later is allowed; say why in the task's record.
2. **Write the test as a second opinion.** State the rule again in plain Python
   inside the test (the oracle) and compare the real function with it. Never get
   the expected answer by calling the function under test or copying its
   expression: that test can only agree with itself. The test's name starts with
   the rule's ID, `test_p_nonce_1_...` for `P-NONCE-1`.
3. **Generate the awkward inputs on purpose.** Values at each limit and one to
   either side; every JSON kind where one is expected (`true` is not a number
   here); very large integers written out as JSON text; text that is not valid
   UTF-8; repeated fields; deep nesting. For "a correct thing changed in one
   place is refused", build one correct thing and let Hypothesis pick the change.
4. **"Refused" names an error.** An input that raises an error of another kind
   reaches the caller as a 500. That is a finding, not a pass.
5. **Add at least one mutant per rule** to `mutants.toml` (below) and run the
   script. A test that no mistake can make fail checks nothing.
6. **Run the component's suite twice**, once plain and once with `CI=1`, and
   `uv run ruff check`.

## Rules of the house

- No application code changes in a verification task. A rule that fails on the
  real code is a **finding**: keep the test, mark it
  `@pytest.mark.xfail(strict=True, reason="finding: ...")`, add a small test with
  the one smallest failing input, named `test_f_...` and marked the same way, and
  add a variant of the rule's test that leaves the failing kind of input out
  (`..._apart_from_...`), so the rest of the rule is still checked. File the
  finding on the roadmap. The suite stays green while the defect exists; when a
  fix makes the test pass, pytest reports an error until the marker is removed.
- If the test and the code disagree, first ask which one is wrong. If the rule
  misstates what was intended, correct the rule in `rules.md` in its own commit,
  with the reason. Never quietly weaken a test until it passes.
- No literal token, key or credential in a test file. Generate them when the test
  runs; at most one RSA key per file, because making one is slow.
- Inside a `@given` test, do not use `monkeypatch` or `tmp_path`: they are set up
  once per test, not once per generated input. Use `unittest.mock.patch` and
  `tempfile` in the test body. A replay-store folder must have mode `0o700`.
- A stand-in for an HTTP reply is built with `httpx.Response(stream=...)`.
- Keep each property file under about 25 seconds. Lower `max_examples` on a slow
  test before reaching for anything cleverer.
- In continuous integration (`CI` is set) the inputs are the same on every run. On
  your machine they are random, which is how new inputs get found. When a random
  run fails, Hypothesis prints the input and a `@reproduce_failure` line: paste it
  above the test to get the same input again, then turn it into a `test_f_` test.

## Mutants: showing a test can fail

A mutant is the code with one deliberate mistake: a check removed, `<` turned
into `<=`, a limit moved by one. The script makes each mistake in a temporary
copy of `components/`, runs the tests named for it and expects them to fail. The
working tree is never touched.

```bash
uv run python .claude/skills/verify-properties/scripts/mutants.py
```

An entry in `mutants.toml`:

```toml
[[mutant]]
id = "M-NONCE-1a"
rule = "P-NONCE-1"
file = "components/oauth-as/dpop.py"
find = "if (not now - NONCE_AGE < issued <= now + SKEW"
replace = "if (not now - NONCE_AGE <= issued <= now + SKEW"
tests = "components/oauth-as/tests/test_oauth_as_properties.py"
select = "test_p_nonce_1"
```

`find` must occur exactly once in the file. `select` is a pytest `-k` expression.
What the script prints for each mutant:

- `caught`: the tests failed on the mistake, for any reason, a crash included. Good.
- `SURVIVED`: the tests passed with the mistake in. Strengthen the test, usually
  by generating the input at that limit, and run again. If the mistake truly
  cannot change any answer, delete the mutant and say so beside the rule.
- `NOT RUN`, `BAD LIST`, `ERROR`: the list or the test is wrong, not the code.

Pin every limit with a fixed input (`@example`, or a small test beside the
generated one): the value at the limit and one beyond, and for a value that must
equal a pinned one, the near misses: another letter case, a space before or
after, a trailing newline, something added, a float equal to the whole number,
`null` where the field must be absent. The script runs with `CI=1`, where the
generated inputs never change, so a mistake only a lucky random input catches is
not caught at all.

A list in which everything is caught says the tests see those mistakes, not that
they see every mistake. Have someone who did not write the rules make mistakes of
their own: the first time, 22 of 48 got through.

Choose mutants that a careless edit could make: each comparison at a limit, each
condition in a long `or`, each field in a set of required fields. A rule whose
test is an expected failure is given mutants through its `apart_from` variant.

## Running everything

```bash
for c in oauth-as gateway broker; do (cd components/$c && uv run python -m pytest -q tests/test_*properties.py -rx); done
```

`-rx` lists the expected failures, which are the open findings.

## When to run it again

- After any change to a function named in `rules.md`: its rules, and the mutants.
- After a Hypothesis upgrade: every property file, with `CI=1` and without.
- Before a release: the mutant script, once.

## What to record

In the task's `outcome.md`: the rules added or changed and why, the script's last
lines, every finding with its smallest input, and what was not covered.
