   A gate that fails on one run and passes on the next is a race. Find whose race it is before
   you change any code for it. Check out the commit this story started from in a worktree of its
   own, and repeat the failing test there as many times as it took to fail here, on a machine
   as busy as it was then.
   - **It fails there too.** The race was there before this story. File it with `ostler backlog
     add`, giving `--repo`, `--area`, the test, what it showed and how often it failed on each
     side. Take back what you changed for it, name the record in `notes`, and go on. That one
     test no longer holds the gate. Every other test still does.
   - **It passes there.** The race is this story's{% if has_skill("testing-races") %}: load {{ skill_command("testing-races") }}, and rerun nothing until it is fixed{% else %}. Rerun nothing until it is fixed{% endif %}.
   Remove the worktree when you are done.
