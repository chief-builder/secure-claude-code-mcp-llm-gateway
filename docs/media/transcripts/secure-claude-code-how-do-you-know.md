# Transcript: How do you know it works?

The narration of [the video](https://chief-builder.github.io/explainers/secure-claude-code/how-do-you-know-it-works/), word for word. It describes release 0.19.0.

Every security project says that its own checks work. But how do you know? That is the fair question. This lab gives three answers, and then it says what those answers do not prove.

Most tests check an example that someone thought of: this request gets that answer. A test like that can only find what its author expected to go wrong.

So the lab writes each rule down in plain words first. For example: a one-time code from the server is accepted for sixty seconds, and no longer. Then a tool generates thousands of inputs, aimed at the limits, and the real code must agree with the rule on every one. Dozens of rules are checked this way.

But a test that cannot fail checks nothing. So the code is broken on purpose: one small mistake at a time, in a copy that is thrown away. Each time, a test must fail. Hundreds of such mistakes are listed, and every one of them is caught.

Some defects need two things to happen in an unlucky order. For those, the moving parts are described as a small model, and a checker tries every order of events. There are six models, one for each part of the lab where the order matters: a shared store, a sign-in record, a lock, a caller who leaves, a relay, and a session that is renewed. Each model has its own rules about timing.

Here is one thing it found. A caller left at the instant the last piece of a response was ready. The caller received half a response, and the record said success. Nobody got past a check. But the record was wrong, and now it is fixed.

In their first run, the two methods found six defects. All six were of low severity, and all six are fixed. Each fix has a test that failed before it.

Here is what a pass does not prove. The inputs are generated, so they are never complete. The models are small: two processes, and two requests. And when an independent reviewer made forty-eight mistakes of its own, the first tests missed twenty-two of them. Each of those is now covered.

So the claim is not that the lab is proven correct. The claim is that every rule is written down, every test has been shown to fail, and every gap that was found is on the record. Evidence over opinion.
