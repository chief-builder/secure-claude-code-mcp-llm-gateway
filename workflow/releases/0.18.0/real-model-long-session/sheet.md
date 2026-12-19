# What to type in the two sessions

For the live run of `real-model-long-session`. Session A is Claude Haiku 4.5 for 30
minutes; session B is Claude Sonnet 4.5 for 12 minutes and uses the lines marked
**B**. Keep the screen unlocked throughout: the signing helper stops when it locks.
Type nothing private: every line goes to a real model. Wording need not be exact.

Leave with Ctrl-C twice. There are no slash commands, so `/exit` does not work.

To interrupt a reply, press Esc once while the words are still appearing, then type
the next line and press Return **at once**. Say afterwards, for each interrupt,
whether the next line got an answer or an error.

| # | When | Type | Watch for |
|---|---|---|---|
| 1 **B** | at the start | `In one sentence, what is a DPoP proof?` | words appearing piece by piece |
| 2 **B** | straight after | `Echo the text FIRST with a tool you have been given, then tell me what it returned.` | the tool is called, with no question to you |
| 3 **B** | straight after | `Write about 1,500 words on the history of the lighthouse.` | the words arrive over many seconds, not all at once |
| 4 **B** | early interrupt | `Write 500 words about rivers.` Press Esc after the first line or two, then at once: `What is 17 times 23?` | answer or error |
| 5 **B** | early interrupt | the same again, with `What is 19 times 21?` | answer or error |
| 6 **B** | late interrupt | `Write 500 words about mountains.` Press Esc when it has written about half, then at once: `Name three primary colours.` | answer or error |
| 7 **B** | late interrupt | the same again, with `Name three planets.` | answer or error |
| 8 | early interrupt | as line 4, with `What is 12 times 12?` | answer or error |
| 9 | late interrupt | as line 6, with `Name three oceans.` | answer or error |
| 10 **B** | straight after | `Use your echo tool three times, with the texts ONE, TWO and THREE, then list what each returned.` | three calls in one reply |
| 11 **B** | then wait | Type nothing for four minutes (in session B: three and a half). | nothing: a renewal happens meanwhile |
| 12 **B** | after the wait | `What was the first thing I asked you?` | it remembers; the session went on |
| 13 **B** | last long one | `Write the longest, most detailed essay you can on the history of bridges. Do not stop early.` | how it ends: finished, cut off, or an error. This one may run for a minute |
| 14 **B** | after it | `Summarise that in two sentences.` | answer or error |
| 15 | until 30 minutes | Anything you like, with pauses of a minute or two. Include one more tool request and one more 1,500-word reply. | anything odd |
| 16 **B** | at the end | `Say goodbye in five words.` then Ctrl-C twice | the broker's closing line |

Session B: lines 1 to 7, then 10 to 14, then 16, spread over at least 12 minutes;
pause for a minute or two between lines if you are ahead of the clock.
