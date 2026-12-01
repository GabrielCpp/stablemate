## The obligations

The change answers to a story. Read the story's `## Acceptance Criteria`, its `## Non-Functional Acceptance Criteria` and `plan.md` in the spec dir.

- Story: `{{ workhorse_var('story_path') }}`
- Spec dir: `{{ workhorse_var('spec_dir') }}`

Report a functional or non-functional Acceptance Criterion the code does not meet, including any refactoring, consolidation, compatibility or performance bar in `## Non-Functional Acceptance Criteria`, and behaviour the plan promises and the code does not deliver. Check each entry under `## Acceptance Walk`: report one whose Observed line the code or its tests do not bear out. Each candidate is a defect of the change against an obligation, with the criterion or promise quoted in its `issue`.
