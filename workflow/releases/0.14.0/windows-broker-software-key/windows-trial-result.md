# What the Windows trial showed

Run by the owner on 2026-12-12 on a Windows 11 laptop (64-bit Intel or AMD), with
Python 3.14.11 from `uv` and Claude Code 2.1.341, by the steps in
[windows-trial.md](windows-trial.md). The script is
[windows_trial.py](windows_trial.py); it ran `claude` four times against a stand-in
model server on `127.0.0.1`, with the arguments and variables the broker uses.
The same script passed all four runs on the Mac with Claude Code 2.1.337.

**The question: does Claude Code on Windows obey the broker's settings? Yes.**
With Windows' own variables passed on (runs B and D):

- it sent its one request to the address it was given, with the throwaway token
  and no other credential;
- it offered the model no tools and listed none, and listed no MCP server;
- it asked for 10,000 output tokens and no thinking, as the text-only profile says;
- it kept its files in the private configuration folder it was given and made none
  elsewhere in the working folder;
- it answered with the stand-in's text and exit code 0, and the session report
  (`stream-json`) had the two lines the broker reads, the list of tools and the
  reply.

The laptop had never been signed in to Claude Code, so the person's own settings
did not exist; the trial shows none were made, not that existing ones are left
alone.

**Four things that differ from the Mac.**

1. *The variables.* With only the names the broker passes on today (run A),
   Claude Code ends with exit code 1 before any request: "The %SystemRoot%
   environment variable is not set." The broker's list is a Mac's. Run B passed
   eighteen Windows names; which of them are needed is not known beyond
   `SystemRoot`.
2. *The program file* is `claude.EXE`, a real program and not a script, so it can
   be started directly.
3. *The pipe.* The broker makes the pipe for Claude Code's report itself
   (`os.pipe`) and hands the reading end to the event loop. On Windows that run
   (C) failed; the error that was printed is the one from clearing up, "the file
   is being used by another process", and the first error was cut off. A pipe that
   Python's own process code makes (run D) worked, on the Windows event loop
   (`ProactorEventLoop`). Why the broker owns the pipe on a Mac, a child's exit
   not reported while something it started holds the pipe, has to be tried again
   on Windows.
4. *The request names the user.* The words of the request held the Windows user
   name, which they did not on the Mac. The likely reason, not confirmed: Claude
   Code tells the model its working folder, the broker makes that folder under the
   temporary folder, and on Windows the temporary folder is inside the user's
   profile (`C:\Users\<name>\AppData\Local\Temp`), where on a Mac it is not.

Also seen: a working folder cannot be removed on Windows while a process still
runs in it, where a Mac allows it. Claude Code made a file `sessions\<number>.<long
name>.key` in its configuration folder in run A and not in B or D; what it is was
not looked at.

Not tried: MCP mode, an interactive session, stopping Claude Code from outside, a
laptop that is signed in to Claude Code, a laptop without Git for Windows (this
one has `git` and `bash`), and Windows on ARM.
