# Agent rules for this project

## Always scan the skills list first

The user set this rule for every prompt, in every session.

Before the first tool call that touches the project:

1. Read the full list of available skills: every name and description, not only the obvious ones.
2. Pick each skill whose description fits any part of the task. This includes the review, audit, critique, polish, design, debugging, testing and planning skills, not only the coding ones.
3. Read each chosen skill in full, then follow it.
4. Name the skills used in the reply, in one short line.
5. If two skills conflict, say so and pick one. Never skip a skill that could apply without saying why.

## Project facts

- Branch `testing` is the working branch. Do not push, tag, publish or merge unless the user says so.
- Checks: `python dev/run_tests.py` must pass. UI harness: `APEX_UI_WIDTH=<w> python dev/harness/run_ui_check.py <dir>` must exit 0 at 460, 768 and 1440 px.
- No new dependency, no model download, and no new backend route without the user's agreement.
- New node inputs go last and stay optional, so an older workflow still loads and runs.
