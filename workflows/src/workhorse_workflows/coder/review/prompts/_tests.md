- Write the test in the repository's own style, in one of its test files.
  Change no other file. Leave the files uncommitted. The workflow commits them. A file that already held changes no commit carries is not yours to edit, so put your test in another one.
- Run the repository's linter and type checker on each test file you wrote or edited, and fix every finding in those files before you finish.
- The test states what the app must do. It fails today on an assertion, and passes once the app is right.
- `command` runs that one test from the repository root. The workflow runs it again now and after the repair. It names
  no stack copy, because the workflow sets the one of its `service`.
- Copy into `failure` the assertion line it printed.

What no test shows is an entry in `remarks`: a design concern, a duplicate, a doubt. It sends nothing back.
A defect whose test passes becomes a remark.
