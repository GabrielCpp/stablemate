# Changelog

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v8.1.0...workhorse-agent-v9.0.0) (2026-12-19)


### ⚠ BREAKING CHANGES

* **core:** a localInstructions entry without includeReadme no longer folds in the README.md beside it. Set includeReadme: true to keep it.

### Features

* **core:** add groom.workflows list to home config schema ([b62a333](https://github.com/GabrielCpp/stablemate/commit/b62a33324d3bb7a6214a38cfbb061b2c9036742b))
* **core:** add one trunk lookup every tool shares ([4cd2ae6](https://github.com/GabrielCpp/stablemate/commit/4cd2ae6e0c5880c319be71b9bac5ef24cf39311a))
* **core:** ignore each story's spec folder in a new artifacts folder ([6cd978d](https://github.com/GabrielCpp/stablemate/commit/6cd978db2f70d852b5fec264b5049c40e80b31fc))
* **core:** leave the readme out of a local instruction by default ([630ea8c](https://github.com/GabrielCpp/stablemate/commit/630ea8c0648f20abd9d9af08b4734556757b3d99))
* **core:** let a repository list its services in agents.yml ([52cf6f4](https://github.com/GabrielCpp/stablemate/commit/52cf6f43f0ff7054e7d05fbcbb228359b2f5a7a6))
* **farrier:** add portable MCP hints and isolated Antigravity agents ([bef75d1](https://github.com/GabrielCpp/stablemate/commit/bef75d19b852d5a963f430b74b5d4f59fd369354))
* **ostler:** print where a repository's system design pages live ([20aa9ad](https://github.com/GabrielCpp/stablemate/commit/20aa9ad338ba43c1f972f36bf1997de38a4cf4f1))
* **workflows:** walk each work item through the design's owner states ([47c910d](https://github.com/GabrielCpp/stablemate/commit/47c910d0193d3398c118d89d2ddba738071b8f9d))
* **workhorse:** replace --params json with typed per-param cli flags ([6f34768](https://github.com/GabrielCpp/stablemate/commit/6f34768c662d6ce599643aa32410487079b28862))


### Bug Fixes

* **core:** give the groom workflows example a portable path ([eb37d9e](https://github.com/GabrielCpp/stablemate/commit/eb37d9ee885dec9e06feb9d38b6fe62ded707892))
* **core:** refuse a config that still sets compact_window ([6f16dce](https://github.com/GabrielCpp/stablemate/commit/6f16dce353a2bf0f7ff1984ba2cf4b3014bdfbbe))
* **ostler:** drop the path design command ([b1eda6f](https://github.com/GabrielCpp/stablemate/commit/b1eda6fc02877c9c26b13f46a17abf9bfb57bea8))
* **workhorse:** allow workflows to opt out of engine worktrees ([a7b0c7e](https://github.com/GabrielCpp/stablemate/commit/a7b0c7ece8421c04d981a3a6d5d714ad9db9a88b))
* **workhorse:** draw where a state that returns to its caller goes ([2343850](https://github.com/GabrielCpp/stablemate/commit/2343850e2e822796e48e2617eed9cfe11631b237))
* **workhorse:** give copilot an oversized prompt by path, not attachment ([883ece4](https://github.com/GabrielCpp/stablemate/commit/883ece4d4df03b618a8c630eb2d2701dda528745))
* **workhorse:** keep a flow's inherited setting as a launch parameter ([9c0fefb](https://github.com/GabrielCpp/stablemate/commit/9c0fefba84cbdb02b8fbe36d7447d1aa7974842c))
* **workhorse:** let a claude turn inherit the home compaction window ([259b481](https://github.com/GabrielCpp/stablemate/commit/259b481f1e4dca9a418942f2be2e0e48bea8b5ea))
* **workhorse:** read the run's state when a message is sent ([2950869](https://github.com/GabrielCpp/stablemate/commit/2950869304a9977e4ee0fc7f3aab0ae2f173bd75))
* **workhorse:** report empty select choices cleanly in catalog ([dd700f5](https://github.com/GabrielCpp/stablemate/commit/dd700f569eb616b4d4e11142aa64e16c5c339abe))
* **workhorse:** send a closed step's gauge once, not on every export ([04dc461](https://github.com/GabrielCpp/stablemate/commit/04dc461475b79a56d695b2d727c96170d60e4b1c))
* **workhorse:** send no telemetry from a dry run ([9c7c337](https://github.com/GabrielCpp/stablemate/commit/9c7c3377849cb5015f87cd29e2f27ac5d60778ec))
* **workhorse:** stop masking key shapes that sit inside a word ([843cefe](https://github.com/GabrielCpp/stablemate/commit/843cefe5652053160d9e10776b2589ade9c3d6ea))
* **workhorse:** wrap long diagram captions so a box grows down ([6f150a4](https://github.com/GabrielCpp/stablemate/commit/6f150a412ee6f3b4abe123a82c96de2f747e4e56))


### Performance Improvements

* **core:** reuse repo identity cache and read git refs directly ([d49bf12](https://github.com/GabrielCpp/stablemate/commit/d49bf12192ac6b19590e6b9a7ed9dcd88cceff77))

## [8.1.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v8.0.0...workhorse-agent-v8.1.0) (2026-11-30)


### Features

* recover empty copilot turns and support branch stacking ([480d68a](https://github.com/GabrielCpp/stablemate/commit/480d68af69888b4271e52b270805763d83e370bd))
* **workflows:** allow lifting the coder review_minutes deadline ([06386d2](https://github.com/GabrielCpp/stablemate/commit/06386d237a512f90aececd1e454ef629295248ef))
* **workhorse:** add cut_short for nodes cut by their own body ([0449709](https://github.com/GabrielCpp/stablemate/commit/04497096b860aa02a266ef92e29dfa09c3f855aa))
* **workhorse:** record what interrupted a run ([7efe5ab](https://github.com/GabrielCpp/stablemate/commit/7efe5abbefdedbdc0a19ba110355ab5bd669de42))


### Bug Fixes

* **groom:** resolve run blocks live over control sockets ([cfcdd52](https://github.com/GabrielCpp/stablemate/commit/cfcdd5295cb9f8b95d7d08f92c47e234f3fff3c0))
* **workhorse:** bind the copilot prompt to --prompt= ([3f41d40](https://github.com/GabrielCpp/stablemate/commit/3f41d403ab5d4bb58aa02afec062eb6a4b9d55f1))
* **workhorse:** count sub-flow waits once against the run budget ([0f4bad2](https://github.com/GabrielCpp/stablemate/commit/0f4bad2f1e0760fc161b29072858ceb0743720ad))
* **workhorse:** emit block state on heartbeats and clear stale gauges ([dde0aaf](https://github.com/GabrielCpp/stablemate/commit/dde0aaf28fccbf9ce5e1e546ec6d37c8ddaac9fb))
* **workhorse:** record a stop as an interrupted step, not a failure ([5e20a44](https://github.com/GabrielCpp/stablemate/commit/5e20a441aeab811d4ee5432f6b7865eaf099942a))

## [8.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v7.0.0...workhorse-agent-v8.0.0) (2026-11-27)


### ⚠ BREAKING CHANGES

* **farrier:** agents.<harness>.skills_from is refused on every harness but claude, and claude may only name codex, antigravity or pi. Write codex: true and claude: {skills_from: codex} instead.

### Features

* **core:** add the per-user farrier state dir helper ([16bcf6f](https://github.com/GabrielCpp/stablemate/commit/16bcf6fc23f33bd614222e0e7d9e793bdc3915b5))
* **core:** expand environment variables in home config paths ([5060f82](https://github.com/GabrielCpp/stablemate/commit/5060f824957d2b65240548686dc3fbf7898573af))
* **farrier:** land codex repo prompts as name-only skills ([4b9f044](https://github.com/GabrielCpp/stablemate/commit/4b9f044bb92af8fa696416abe158b6734c12d647))
* **farrier:** link only claude skills, to .agents/skills ([339e627](https://github.com/GabrielCpp/stablemate/commit/339e6274401fe51048f412d03f3b871b01787a69))
* **workhorse:** map Antigravity turns into groom transcripts ([aeac748](https://github.com/GabrielCpp/stablemate/commit/aeac748b1587f04feb1e000375c7b169d154d72e))
* **workhorse:** price copilot turns from their AI credits ([69fa1b0](https://github.com/GabrielCpp/stablemate/commit/69fa1b0fff9a042d34ce5bf8f7f0b2ca46a2c316))
* **workhorse:** run workflow turns on Antigravity ([64e2094](https://github.com/GabrielCpp/stablemate/commit/64e2094c76d9dcc5810fc0c954180367175b9f90))


### Bug Fixes

* **workhorse:** import the runner on hosts without SIGKILL ([fbde23e](https://github.com/GabrielCpp/stablemate/commit/fbde23eee5c2e755cfff4ec203c6cdde67183962))
* **workhorse:** keep the claude cli from updating itself mid-run ([7c708b0](https://github.com/GabrielCpp/stablemate/commit/7c708b0b21556cdb225c0ff78c812a1ab0cae04a))
* **workhorse:** leave an answered operator wait out of the run budget ([8120786](https://github.com/GabrielCpp/stablemate/commit/81207860f75b44c97aca965a55c350a06646e61b))
* **workhorse:** leave usage-cap waits out of the run's wall budget ([0acacb8](https://github.com/GabrielCpp/stablemate/commit/0acacb8f8855888ec27e02c781c3ce7c218526fc))
* **workhorse:** name agy's default model so its turns can be priced ([0a9e1d4](https://github.com/GabrielCpp/stablemate/commit/0a9e1d48811a03939e197461bb20d3f1fa59133e))
* **workhorse:** name the home install in the missing-skill refusal ([56dec0d](https://github.com/GabrielCpp/stablemate/commit/56dec0dc8a019e5af7042a2861909929b9933b72))
* **workhorse:** read the reset time from codex's try-again message ([94aed2a](https://github.com/GabrielCpp/stablemate/commit/94aed2a9f8ff92cd8c53a34449a3962fff85344e))
* **workhorse:** start the artifacts repo for a greenfield repo's book ([5fddec2](https://github.com/GabrielCpp/stablemate/commit/5fddec2f74ecec91c41ae5b98610a182e6209f71))


### Code Refactoring

* **farrier:** keep generated machine state out of .agents ([350f01f](https://github.com/GabrielCpp/stablemate/commit/350f01f7f24c71510a01cbc02c66977c72d8ce55))
* **farrier:** leave the Antigravity plugin to the library ([32ca058](https://github.com/GabrielCpp/stablemate/commit/32ca058b4770ca53fca0d191e7ed70a52a2e127d))
* **workhorse:** keep the run writer under its length ceiling ([630df0a](https://github.com/GabrielCpp/stablemate/commit/630df0a2c81c06d0db4f7482152c52e3ddd8b17e))
* **workhorse:** read the render context from agents.yml ([5d9a397](https://github.com/GabrielCpp/stablemate/commit/5d9a397817e87492e0ae957c1eee77332db0ef58))

## [7.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v6.1.0...workhorse-agent-v7.0.0) (2026-11-25)


### ⚠ BREAKING CHANGES

* **workhorse:** workhorse no longer runs turns through cline. A profile or dispatch that names it is refused.

### Features

* **core:** add the harness registry and tie each harness table to it ([5659cdf](https://github.com/GabrielCpp/stablemate/commit/5659cdf6812b3bf37db18321866e40f5c01c93ed))
* **farrier:** add antigravity as a render-only harness ([96cff2c](https://github.com/GabrielCpp/stablemate/commit/96cff2c4974bb1c353f4e266825161a842b3dd56))
* **farrier:** render a shared skill folder once per harness group ([bd90259](https://github.com/GabrielCpp/stablemate/commit/bd902591a43f77604e272a007575fcc7e0efd9c5))
* **workhorse:** add pi as a harness and backend ([73ee80c](https://github.com/GabrielCpp/stablemate/commit/73ee80c9aa2e1dc1d7f7bd864d919a6c1a8af20d))
* **workhorse:** derive backends from the registry, load opencode dirs ([be5476d](https://github.com/GabrielCpp/stablemate/commit/be5476dc851bfc5ab39bebe4eaf36b14ddf8b6bc))
* **workhorse:** retire the cline backend ([12f2df4](https://github.com/GabrielCpp/stablemate/commit/12f2df4040c5ff777778bfc4fb5cfa0b5fb80f85))


### Code Refactoring

* **core:** split value coercers and QA tables out of the schema ([4958775](https://github.com/GabrielCpp/stablemate/commit/49587753f991deeaa53371ac93ff6bed1d829982))
* **farrier:** derive harness lists and paths from the registry ([5649bed](https://github.com/GabrielCpp/stablemate/commit/5649bedd0f505c58b0e67ad619108ba02de8d20c))
* **workhorse:** split the opencode config out of the backend ([b9bedb4](https://github.com/GabrielCpp/stablemate/commit/b9bedb4dd08316314a42d3f820326735e9aa2788))
* **workhorse:** split the session export out of transcript ([6be4fee](https://github.com/GabrielCpp/stablemate/commit/6be4fee8ad73c00b226016fe6d979e5496fc419b))

## [6.1.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v6.0.0...workhorse-agent-v6.1.0) (2026-11-25)


### Features

* **core:** add a portable pid_alive and pid_start_token ([27131bf](https://github.com/GabrielCpp/stablemate/commit/27131bf10221a51c60eea6a78d978a91aabb0a65))
* **workhorse:** record copilot turn tokens ([278bf36](https://github.com/GabrielCpp/stablemate/commit/278bf36acda498d31b3e20d73736985bd06848d3))


### Bug Fixes

* **core:** find a book when the artifacts dir is a linked worktree ([3c341dd](https://github.com/GabrielCpp/stablemate/commit/3c341dd8944fbe0c31e469256b3acb0cc5650835))
* **workflows:** keep a timed tool in the run's process group ([88d2ec0](https://github.com/GabrielCpp/stablemate/commit/88d2ec02dde4c756bc3726d8f268c77100f6cd59))
* **workhorse:** price a codex turn on its own uncached tokens ([0868648](https://github.com/GabrielCpp/stablemate/commit/0868648be1aef94bce53ddf0608675b99e48ff02))
* **workhorse:** probe run liveness without /proc ([f176905](https://github.com/GabrielCpp/stablemate/commit/f1769056985df26263db52435ae9ca6259791616))

## [6.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v5.1.0...workhorse-agent-v6.0.0) (2026-11-24)


### ⚠ BREAKING CHANGES

* **core:** QaTool, QaTable.tools and HomeConfig.qa_tools are removed from the schema.

### Features

* **core:** let a power tier name its compaction window ([0e06e1d](https://github.com/GabrielCpp/stablemate/commit/0e06e1de7fc328a2c4dea65918bffc250995ec99))
* **core:** name the folder of a repository's service books ([1796703](https://github.com/GabrielCpp/stablemate/commit/1796703bf800844e3d0b2b36fb20e08f0f04b80c))
* **core:** open and land a book branch in the artifacts repository ([5a7a818](https://github.com/GabrielCpp/stablemate/commit/5a7a818447780f8d6b9202c6461333cb253d4c7f))
* **core:** resolve the book home from agents.yml and the artifacts repo ([b94c7f9](https://github.com/GabrielCpp/stablemate/commit/b94c7f9609aa52312206f58bc651c73ca791cef4))
* **farrier:** merge library settings files into ~/.claude/settings.json ([3e134f1](https://github.com/GabrielCpp/stablemate/commit/3e134f1d44ab0833e39cd5305b3d909cdc03aaae))
* **farrier:** ship the base library inside the farrier wheel ([9c71dba](https://github.com/GabrielCpp/stablemate/commit/9c71dba3f1a202a3c5fd470c82305e56f4461e6d))
* **ostler:** read product, team and company books beside services ([a5ae8fe](https://github.com/GabrielCpp/stablemate/commit/a5ae8fe2f81ec551a0c6dfe62f1889411ba18f34))
* **workhorse:** cut a lone repository's book worktree beside its own ([eb2e862](https://github.com/GabrielCpp/stablemate/commit/eb2e862b5ceaf4fbcd591bd63654716f447116be))
* **workhorse:** cut an agent turn at a wall-clock deadline ([f9b21f2](https://github.com/GabrielCpp/stablemate/commit/f9b21f2786f6913aa9eebcf5b46ee8631e7bebe2))
* **workhorse:** draw each transition once and say why on the arrow ([53e096f](https://github.com/GabrielCpp/stablemate/commit/53e096ffa48d8b3532ff046b4bece0103b328450))
* **workhorse:** name a native run's worktree in its telemetry resource ([26debf3](https://github.com/GabrielCpp/stablemate/commit/26debf36c92807166a06250df8a4c2558c39d512))
* **workhorse:** report each auto-compaction of a claude turn ([32a34e0](https://github.com/GabrielCpp/stablemate/commit/32a34e0061950669a5639b77e95f2a4929da3dd7))
* **workhorse:** run delegates as the operator's agents, with a proof ([9cce970](https://github.com/GabrielCpp/stablemate/commit/9cce970f2a0110a39f93cfe55d9772557a54ba4a))
* **workhorse:** state each claude turn's compaction window ([6b78771](https://github.com/GabrielCpp/stablemate/commit/6b7877159135c5838e8a059599ea12a48c669104))


### Bug Fixes

* **core:** let a test forget remembered warnings and cached reads ([1bfe2c5](https://github.com/GabrielCpp/stablemate/commit/1bfe2c5557c5968cdbe793c6d9e8615e7b9f47e4))
* **workhorse:** end a run killed by sigterm as interrupted ([bf1f63d](https://github.com/GabrielCpp/stablemate/commit/bf1f63dea455052d2ad71f604e4b3734b574b82d))
* **workhorse:** keep a node stand-in for a registry's own sub-flows ([046815f](https://github.com/GabrielCpp/stablemate/commit/046815f4cc5519cbdb9ba0c66d5f5450c8c7f19b))
* **workhorse:** leave template warnings to the configured logger ([0b13ab0](https://github.com/GabrielCpp/stablemate/commit/0b13ab0c4950829b2a19117fb477683ef3a468d4))
* **workhorse:** pass the effort to codex as written ([06bdd06](https://github.com/GabrielCpp/stablemate/commit/06bdd06e62c48a5d714e7404f8b054e50805deef))
* **workhorse:** zero the compaction count between turns ([cd10987](https://github.com/GabrielCpp/stablemate/commit/cd10987eab4ba454de7a4ccbbe35a1f37aba3f52))


### Performance Improvements

* keep a folder's repository identity while its git layout holds ([0a31568](https://github.com/GabrielCpp/stablemate/commit/0a31568c543351e4b2b2be60b33ca686a3835fa2))


### Code Refactoring

* **core:** drop config.book_home for books.book_home ([5086eb5](https://github.com/GabrielCpp/stablemate/commit/5086eb5268247be2ab8ee7eefe9675ef62d9f0f7))
* **core:** drop the qa tools keys from both config schemas ([bd68e8c](https://github.com/GabrielCpp/stablemate/commit/bd68e8c9f4826cc155bf7c2bb31d7b81ad1a9c93))

## [5.1.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v5.0.0...workhorse-agent-v5.1.0) (2026-10-29)


### Features

* **core:** ignore the untracked artifacts shelves by name ([969c315](https://github.com/GabrielCpp/stablemate/commit/969c31556490dd78f770ab44b676765a76ec328c))
* **core:** name the member of the repository holding a folder ([d7042f8](https://github.com/GabrielCpp/stablemate/commit/d7042f81453365a270d5bcd99ff667d12fa73258))
* **workhorse:** give turns an advisor and let flows render a prompt ([7395975](https://github.com/GabrielCpp/stablemate/commit/73959756aecf5a95534c34640feb2a4b05369545))
* **workhorse:** let a confined shell call sort, list and run xargs ([4537968](https://github.com/GabrielCpp/stablemate/commit/4537968b3519e8e8321d133283fe51240b66b8c1))
* **workhorse:** stop exporting the active workspace ([817191b](https://github.com/GabrielCpp/stablemate/commit/817191b7d040945f10bbf2748b1b36c9a8ed1396))


### Bug Fixes

* **workhorse:** fail fast when the agent's working directory is missing ([328d585](https://github.com/GabrielCpp/stablemate/commit/328d5854ddfa3db0185bd1ca22934cff48c9fd84))
* **workhorse:** give a confined turn the operator's full environment ([6c4fbcd](https://github.com/GabrielCpp/stablemate/commit/6c4fbcde6d9cb50419950d9cf383d09b35b47974))
* **workhorse:** name a claude turn's brief in its system prompt ([adcbb2b](https://github.com/GabrielCpp/stablemate/commit/adcbb2b7cfe5b12ae4115f10478ba337171a362c))
* **workhorse:** resume a run in its own systemd user scope ([7ea52c8](https://github.com/GabrielCpp/stablemate/commit/7ea52c8f7569b04237ec950c6a7b9ad0c9a795e4))

## [5.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v4.0.0...workhorse-agent-v5.0.0) (2026-10-26)


### ⚠ BREAKING CHANGES

* **workhorse:** pipeline() no longer takes a work list and a handler positionally. Call pipeline(kind, to=<state or flow>, n=...).
* .code-workspace files and AGENT_PARAM_WORKSPACE_FILE are no longer read. The docs_path input is gone too.

### Features

* **core:** add a per-user artifacts folder to the home config ([16b7924](https://github.com/GabrielCpp/stablemate/commit/16b79242f1168941efce7548da756021a7fe4e1d))
* **core:** add the paddock_dir home config key ([b00ab00](https://github.com/GabrielCpp/stablemate/commit/b00ab00b98d8cd841219b5c05f1b246f41ffd45c))
* **core:** ignore every session-owned folder in the artifacts repo ([ba13779](https://github.com/GabrielCpp/stablemate/commit/ba137791e26418211a72d07201e72e7161fc2960))
* name multi-repo workspaces in the home config ([bf14ddd](https://github.com/GabrielCpp/stablemate/commit/bf14dddaa308cae4c697e4ba7418e36eced12e62))
* **workhorse:** drain a work list kind into a state or a flow ([7d51d21](https://github.com/GabrielCpp/stablemate/commit/7d51d219a14adfc4ce6bbd62513fd07da63596de))
* **workhorse:** let a work list mark carry a note ([8fb43fe](https://github.com/GabrielCpp/stablemate/commit/8fb43febbf79741483541e913927006ff6bfc35e))
* **workhorse:** name the prompt a resolver-bound local renders ([6128b3c](https://github.com/GabrielCpp/stablemate/commit/6128b3c716afb9799bf919d1e0a79e713b805028))
* **workhorse:** reach added dirs outside the worktree in opencode ([724e452](https://github.com/GabrielCpp/stablemate/commit/724e4526f5e8ecd8cde01db666f8ca37f42cb195))
* **workhorse:** read a local bound to a ternary of prompt resolvers ([a5ddba4](https://github.com/GabrielCpp/stablemate/commit/a5ddba4bb745ae03ab64d04ff02315d0d98b77f4))
* **workhorse:** remove a run's worktree once it lands ([0e4188a](https://github.com/GabrielCpp/stablemate/commit/0e4188acd27ffe499451fca11fc24e2be2853338))
* **workhorse:** stamp a visit's output on its node span ([a50118a](https://github.com/GabrielCpp/stablemate/commit/a50118ad620ececee7634101f0554610671d65ee))
* **workhorse:** tell a workflow whether its agent CLI has subagents ([3effba3](https://github.com/GabrielCpp/stablemate/commit/3effba3d28018d1b1a123d05dec206977a020ebd))


### Bug Fixes

* **workhorse:** fail a dry run at a gate, honour declared node replies ([9894d16](https://github.com/GabrielCpp/stablemate/commit/9894d16657bfe7bb73df6c4d8fb2637a8941cba7))
* **workhorse:** give each gate opening its own wait id ([1abd090](https://github.com/GabrielCpp/stablemate/commit/1abd090a18a72ee6898af51153ac531c88613d2f))
* **workhorse:** keep a node's own type through blueprint.node ([2c6cf64](https://github.com/GabrielCpp/stablemate/commit/2c6cf64469bbba5f25aba5f9488513eaee77f256))
* **workhorse:** render a confined turn's prompt from the skills it loads ([4c08080](https://github.com/GabrielCpp/stablemate/commit/4c0808024b561f009360ca51c076f42e833f41fc))
* **workhorse:** run a flagless start under its default CLI's profile ([1ce283f](https://github.com/GabrielCpp/stablemate/commit/1ce283f45eb107fffbfd00a790c8bec3e85e46d8))

## [4.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v3.0.0...workhorse-agent-v4.0.0) (2026-10-15)


### ⚠ BREAKING CHANGES

* **workflows:** the review lane and its flow are gone, and the old dev, QA, docs and merge prompt files are removed or renamed. A repo flavor that overrides one of those prompts no longer applies, and a run checkpointed by the earlier coder does not resume.

### Features

* **core:** resolve a profile's subagent delegates ([e23e098](https://github.com/GabrielCpp/stablemate/commit/e23e0985759e2f934e1e27b4606b770b7a52b08b))
* **farrier:** fetch the base library at farrier's release tag ([a28fa96](https://github.com/GabrielCpp/stablemate/commit/a28fa969e3fb41c53a46152cf0c1234e0a351b54))
* **workflows:** give each coder story one dev owner ([0860050](https://github.com/GabrielCpp/stablemate/commit/0860050340ffab3aa4aa824415dc445638ffbfe1))
* **workhorse:** declare a dry-run reply on the model it fills ([8d64b2d](https://github.com/GabrielCpp/stablemate/commit/8d64b2d1948238f1221b4ed23676e9c010925607))
* **workhorse:** drain several kinds in strict order and seal each item ([7a51c87](https://github.com/GabrielCpp/stablemate/commit/7a51c871a7458eebe55c46241666e17004083cc2))
* **workhorse:** give each turn the profile's subagent delegates ([f5d4c1a](https://github.com/GabrielCpp/stablemate/commit/f5d4c1a37cc9710bf5335558f340f53c98434051))
* **workhorse:** name the turn's visit on its agent_turn span ([efd684c](https://github.com/GabrielCpp/stablemate/commit/efd684ccbec7a0f1e4e31bf6ef660fbf4308765e))
* **workhorse:** reopen a lost agent session with a rebrief ([a8c1b5a](https://github.com/GabrielCpp/stablemate/commit/a8c1b5a7226b1ddfee8de880b3707ce6cfd6c113))
* **workhorse:** show claude's task list as a live transcript plan ([c82f39a](https://github.com/GabrielCpp/stablemate/commit/c82f39aee43904ffc702d85cbf9ce0179c6ab4c4))
* **workhorse:** write a cline turn's live transcript ([a5d8510](https://github.com/GabrielCpp/stablemate/commit/a5d851040897dbfaa28c855d6a15fc28a6460250))
* **workhorse:** write a codex turn's live transcript ([f998689](https://github.com/GabrielCpp/stablemate/commit/f998689711df01f87a95ff065c0b2435a699b328))
* **workhorse:** write a copilot turn's live transcript ([496cc95](https://github.com/GabrielCpp/stablemate/commit/496cc95c9c9e7f26b8a1b85de3ce0eb49185d3e0))
* **workhorse:** write an opencode turn's live transcript ([b4b71f4](https://github.com/GabrielCpp/stablemate/commit/b4b71f41d7e6f92e425d1b99158156f8a8efc047))
* **workhorse:** write each turn's live transcript as ACP updates ([4b730b6](https://github.com/GabrielCpp/stablemate/commit/4b730b656b39ccc16c335eecd50b589418e7ba9e))


### Bug Fixes

* **workhorse:** keep a claude turn's work inside the turn ([4092e2d](https://github.com/GabrielCpp/stablemate/commit/4092e2dfc4c5176e7400ce0516ffd23cdf1a980f))
* **workhorse:** queue an operator's request behind a dashboard's polls ([f9ef6ec](https://github.com/GabrielCpp/stablemate/commit/f9ef6eccdfb512c378e44f1c53053d55aa2a378f))
* **workhorse:** report a stop a busy run has not read as queued ([5d0b6ad](https://github.com/GabrielCpp/stablemate/commit/5d0b6ad0d9177f97cbc453cbc32e228cd27b9853))
* **workhorse:** resolve a prompt's partials beside it ([1f1c744](https://github.com/GabrielCpp/stablemate/commit/1f1c744abf9e450e5044cd07c2d62b055136b4f5))
* **workhorse:** run a bare --cli under the profile named after it ([396f33b](https://github.com/GabrielCpp/stablemate/commit/396f33b162580cf179fbc18ea3093a509fb92494))
* **workhorse:** start a finished sub-flow fresh when a resume re-enters ([222855c](https://github.com/GabrielCpp/stablemate/commit/222855cf95fb6f315e86a3fb279ae64a57a1aa21))
* **workhorse:** start a rewound run's unfinished sub-flows fresh ([f5fe5ec](https://github.com/GabrielCpp/stablemate/commit/f5fe5ecde596e0afe4528ac779d80c66d9815141))
* **workhorse:** take a liveness probe for no message, not a bad one ([4b0bdb5](https://github.com/GabrielCpp/stablemate/commit/4b0bdb5b2d2f45b17200baa75ee6c619fdee36d9))

## [3.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v2.1.0...workhorse-agent-v3.0.0) (2026-09-11)


### ⚠ BREAKING CHANGES

* **core:** bump stablemate config schema to v2

### Features

* capture full opencode session transcripts ([e03d1bd](https://github.com/GabrielCpp/stablemate/commit/e03d1bdb502473dff76578345168a8ed002432a9))
* **core:** let a power tier scale every wall-clock budget ([50b5081](https://github.com/GabrielCpp/stablemate/commit/50b5081d3930a22e0cae23ed2c989eb56af71d3c))
* **core:** persist a nested config table, and groom's attend settings ([3c51cca](https://github.com/GabrielCpp/stablemate/commit/3c51cca625bf29d50092cbb1cbd2a7399bec8cb3))
* **workhorse:** arm the wake file before a watcher parks on it ([ae808c2](https://github.com/GabrielCpp/stablemate/commit/ae808c273eeb0275be51e57cb8551196f5b7e15f))
* **workhorse:** bound transient provider retries per agent node ([22a0330](https://github.com/GabrielCpp/stablemate/commit/22a0330582845014a0a867e39ab29cd9508f5830))
* **workhorse:** control answer and questions subcommands ([089772b](https://github.com/GabrielCpp/stablemate/commit/089772b221596e082944fc08420db8c519939a4a))
* **workhorse:** draw a Done as an edge to END, never as a green state ([d18d588](https://github.com/GabrielCpp/stablemate/commit/d18d588f8bf880334a393cdd5ab624f9536243b4))
* **workhorse:** draw a handoff as a coloured step, not a cross edge ([89aadb8](https://github.com/GabrielCpp/stablemate/commit/89aadb85ed541622e30c68782526e2837ecbd238))
* **workhorse:** draw a state as the chain of steps it runs ([44ee85f](https://github.com/GabrielCpp/stablemate/commit/44ee85fc72f39e025832dd3ee0f64bddf9f695dd))
* **workhorse:** let a registry declare its own package ([a1c17b4](https://github.com/GabrielCpp/stablemate/commit/a1c17b459ca2308cd91d53210e3a8081a4f154d5))
* **workhorse:** let a transition say why, and print it on the edge ([bed8d77](https://github.com/GabrielCpp/stablemate/commit/bed8d7787b7818f86fdab3fe276f688d60036eae))
* **workhorse:** let an Await say a machine owes it the answer ([b3e33ec](https://github.com/GabrielCpp/stablemate/commit/b3e33ec60b85a44c467cda4f97d9174eae544fff))
* **workhorse:** questions and answer verbs on the control channel ([0debb61](https://github.com/GabrielCpp/stablemate/commit/0debb61da2d9cb0276805687cd3d6c3db6207b93))
* **workhorse:** re-attempt a capped turn every probe interval ([4ac6481](https://github.com/GabrielCpp/stablemate/commit/4ac6481fe0203c3c10a15d2c6574979e95ba78a1))
* **workhorse:** refill the transition budget on forward progress ([780e06c](https://github.com/GabrielCpp/stablemate/commit/780e06c9ea19c775b1d43d86b35be6e089d318c0))
* **workhorse:** resolve control --run through groom on a local miss ([279b6a3](https://github.com/GabrielCpp/stablemate/commit/279b6a3686498ae6e6e81cfe49e14fc813667781))
* **workhorse:** resume re-arms a parked operator wait ([cbe7c58](https://github.com/GabrielCpp/stablemate/commit/cbe7c58cfba14426ccbea570abeed409eac271f0))
* **workhorse:** run a measurement detached under a bounded supervisor ([3c0cb8c](https://github.com/GabrielCpp/stablemate/commit/3c0cb8c64e535353a1a6dfae83b04598f2c2e2b0))
* **workhorse:** stamp repository scopes on telemetry ([0e77048](https://github.com/GabrielCpp/stablemate/commit/0e7704876a84d6c28f2ce059132f54475aeaf760))
* **workhorse:** the operator await answers over the socket ([c5eff11](https://github.com/GabrielCpp/stablemate/commit/c5eff119dc8d908e1fbb9f2efcceb996f670fdb2))


### Bug Fixes

* **workflows:** audit survives a sustained models.dev outage ([60a664e](https://github.com/GabrielCpp/stablemate/commit/60a664ec5edb0fc04b1a7ba142e4394daad747c6))
* **workhorse:** accept the type __package__ actually has ([0e5e3f1](https://github.com/GabrielCpp/stablemate/commit/0e5e3f1ac48ad2bdac832e6698633cecce5a5ac0))
* **workhorse:** add skill_path_ref so prompts cite installed skill files ([f65ff19](https://github.com/GabrielCpp/stablemate/commit/f65ff190132e99ef82b3f88d49304580455e8c64))
* **workhorse:** apply the tier's clock scale, and make the env var work ([c697fed](https://github.com/GabrielCpp/stablemate/commit/c697fedac67992a478f0b1e572bc8813598b35ca))
* **workhorse:** deliver large prompts outside argv ([2814b02](https://github.com/GabrielCpp/stablemate/commit/2814b027f9bf220cd1017a7b2e650beb74e839e1))
* **workhorse:** find the reloaded registry in its composition root ([6df4629](https://github.com/GabrielCpp/stablemate/commit/6df4629f65284c2f34e3eeb02b74c8d6c1efb995))
* **workhorse:** keep a handoff's START in its flow, colour END apart ([eb00514](https://github.com/GabrielCpp/stablemate/commit/eb00514755460c77f4b10ade8d20f9d4fdb503d8))
* **workhorse:** lift opencode's 32k output cap to the model's own limit ([ecb2545](https://github.com/GabrielCpp/stablemate/commit/ecb25454a872fbe5540de3edf131fd33982e256a))
* **workhorse:** match an opencode store lock by class, not statement ([4348c57](https://github.com/GabrielCpp/stablemate/commit/4348c57cbc4d96fadc8ca71f49d39312cf9f7c5e))
* **workhorse:** name every spent agent turn, not just the timeout ([3dae471](https://github.com/GabrielCpp/stablemate/commit/3dae471646f5a0d67fe710609269114f76fe1fe5))
* **workhorse:** pin opencode's title helper to the turn's model ([1786e93](https://github.com/GabrielCpp/stablemate/commit/1786e93efd6cfb1537e2130714693ead70cfc848))
* **workhorse:** promote settled opencode exports ([8322375](https://github.com/GabrielCpp/stablemate/commit/8322375d2b9d29a5c82a62bde6a0724a594b403f))
* **workhorse:** reassemble a control message across packets ([13c34de](https://github.com/GabrielCpp/stablemate/commit/13c34de4e74ae9782fd8c372a5f4c313d2a6c1cd))
* **workhorse:** reread partial opencode session exports ([10aef37](https://github.com/GabrielCpp/stablemate/commit/10aef37557e09cbf0b8a717945e702e45423d7e3))
* **workhorse:** retry opencode project-store contention ([4a35507](https://github.com/GabrielCpp/stablemate/commit/4a35507e7d67df7156f6d8a239eb6f7f34ee8d05))
* **workhorse:** route an exhausted output budget to compaction ([ab094a5](https://github.com/GabrielCpp/stablemate/commit/ab094a5420973cda078ea806ac2f9f1ad263a2a0))
* **workhorse:** stamp previous-process death on resume for groom ([8a87d6e](https://github.com/GabrielCpp/stablemate/commit/8a87d6eac797c94633a435cc946011ef908388cf))
* **workhorse:** stop a machine wait asking for an answer nobody owes ([2d75da8](https://github.com/GabrielCpp/stablemate/commit/2d75da8e2afefeb9a02ff01d6d46cb0239179013))
* **workhorse:** survive long agent CLI replacement gaps ([a6607f7](https://github.com/GabrielCpp/stablemate/commit/a6607f7bcf6fee8f5d1b60752d25c416994fc96d))
* **workhorse:** treat a session id as an opaque string ([7a0c66b](https://github.com/GabrielCpp/stablemate/commit/7a0c66bdf38deb61dfc386cc1a4f24ba2941a175))
* **workhorse:** treat opencode's session-store write race as transient ([133dd06](https://github.com/GabrielCpp/stablemate/commit/133dd06b08a17acd46cdb928db53c796a1699f84))


### Performance Improvements

* parallelize Python test suites ([ee2f9f2](https://github.com/GabrielCpp/stablemate/commit/ee2f9f27152cbdfca029b661cf761e95a3fd2121))
* **workhorse:** reap terminated job leaders promptly ([5ef444e](https://github.com/GabrielCpp/stablemate/commit/5ef444e1e30580b878cb452e40addc7b2e84dc3f))


### Code Refactoring

* **core:** bump stablemate config schema to v2 ([586d593](https://github.com/GabrielCpp/stablemate/commit/586d593134aad89d14d4f21f748a8c83ae6b4ad8))
* **core:** move the clock port into shared plumbing ([fa5a4f5](https://github.com/GabrielCpp/stablemate/commit/fa5a4f5a7323f0740ee775c6b6f40c8da8f6e64a))
* **ostler:** own the durable QA stack, hard-cut workhorse.stack ([6191e5d](https://github.com/GabrielCpp/stablemate/commit/6191e5d5359c1675fd72fda7cf04e51a6e4a5486))
* rename the top power tiers to max and ultra ([66a017d](https://github.com/GabrielCpp/stablemate/commit/66a017d2ae8d7ba3283cb85e676a8904fa56e831))
* **workflows:** drop the coder lanes' session_id parameter ([8db22d9](https://github.com/GabrielCpp/stablemate/commit/8db22d9c1b168bb13ef1b23dd4e9916a27f6d7c3))
* **workhorse:** answer the findings basedpyright reports ([9dba9dd](https://github.com/GabrielCpp/stablemate/commit/9dba9ddee8101d5b557f3648b4c37b3ad26d38ce))
* **workhorse:** inline one-use private helpers ([25c578c](https://github.com/GabrielCpp/stablemate/commit/25c578c1450971bfada8cc5d0a61ecdb96af64f7))
* **workhorse:** share the control and inbox run-target resolver ([f8026d7](https://github.com/GabrielCpp/stablemate/commit/f8026d754b1d6b7b03e3ba433fd7563c3fd83b35))

## [2.1.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v2.0.0...workhorse-agent-v2.1.0) (2026-08-14)


### Features

* **core:** read the fallback agent cli from the shared config ([8cc0836](https://github.com/GabrielCpp/stablemate/commit/8cc0836a7888b6c5942eaf36b5cb950a19148dff))
* **workhorse:** fall back to the configured cli, not always claude ([49f72e2](https://github.com/GabrielCpp/stablemate/commit/49f72e227fd1246388a046db39a80a30f1d57248))
* **workhorse:** keep machine scratch in the cache, not the repo ([0f9c663](https://github.com/GabrielCpp/stablemate/commit/0f9c6638767c2dc71afd8f96f0b54727e2b016d0))
* **workhorse:** let a node set its own retry budget ([c6a9c4a](https://github.com/GabrielCpp/stablemate/commit/c6a9c4a8be16902eced558323442c644b9b94ffd))
* **workhorse:** raise a catchable AgentTimeout from an overrun turn ([e7cb40c](https://github.com/GabrielCpp/stablemate/commit/e7cb40c0031d25af5c3e16b770aa42dc8798a3b7))


### Bug Fixes

* **workhorse:** stop a dead agent CLI escaping as a raw traceback ([1542242](https://github.com/GabrielCpp/stablemate/commit/15422421132744ca08bf003d9da76006caca86d8))

## [2.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v1.0.0...workhorse-agent-v2.0.0) (2026-08-11)


### ⚠ BREAKING CHANGES

* **groom:** groom serve binds 127.0.0.1 instead of 0.0.0.0; pass --host 0.0.0.0 to restore the old reachability for containerized runs.
* **workhorse:** AGENT_USE_DEFAULT_OUTPUTS is removed and an exhausted node raises rather than defaulting to the next node.

### Features

* **farrier:** fetch and update the base library on install ([005f6dc](https://github.com/GabrielCpp/stablemate/commit/005f6dcd7a16b6650b4be17b8993fe8fd1eccc16))
* **farrier:** launch one container per run, with its own run id ([d4a0f87](https://github.com/GabrielCpp/stablemate/commit/d4a0f879b1ae899f42c8f128acbe36e818799238))
* **groom:** bind loopback by default ([33e3f43](https://github.com/GabrielCpp/stablemate/commit/33e3f4367266ecb8934ba11e500b8b5fed90a034))
* **workflows:** give each run its own worktree of one host repo ([1e6c065](https://github.com/GabrielCpp/stablemate/commit/1e6c06541e919e03b9592dbfefecf921ad13d489))
* **workhorse:** add `control reload` for a run already in flight ([104845c](https://github.com/GabrielCpp/stablemate/commit/104845cfab227eb1d69929fce552432a753beb7a))
* **workhorse:** add a control channel port and its socket ([624cc72](https://github.com/GabrielCpp/stablemate/commit/624cc729f21952d85080e6b7f833ef4b1a55709b))
* **workhorse:** add smart and extra-smart power tiers above high ([1dba02d](https://github.com/GabrielCpp/stablemate/commit/1dba02df72ef0015b911709850133d09a8f7bf96))
* **workhorse:** add the reload request and its signal ([8f7a1e5](https://github.com/GabrielCpp/stablemate/commit/8f7a1e5dfacf0dcedc976e811137dba62142bccb))
* **workhorse:** answer control status from the live run ([087f8e3](https://github.com/GabrielCpp/stablemate/commit/087f8e3aec49f5e4d1f65c9ac643b9154399a3ae))
* **workhorse:** bound cumulative recovery waits ([df983f6](https://github.com/GabrielCpp/stablemate/commit/df983f6fbef65d23aa629079923f6e2a93e5306e))
* **workhorse:** capture each turn's transcript into the run dir ([776d3bb](https://github.com/GabrielCpp/stablemate/commit/776d3bb93ef0c5d71fd0ee6722b346f9a101e777))
* **workhorse:** carry reload requests on the control channel ([40f05a2](https://github.com/GabrielCpp/stablemate/commit/40f05a279be2d44092b8e593511a627ccc091c24))
* **workhorse:** cut a streaming turn when a reload is requested ([ffd1654](https://github.com/GabrielCpp/stablemate/commit/ffd16546481fe99bf6c215c32a2f844cca86cdb7))
* **workhorse:** find a session's store when no backend was recorded ([5c25db0](https://github.com/GabrielCpp/stablemate/commit/5c25db04f8ca83643971efc91ae6402435cdd53a))
* **workhorse:** install a bind's copy, never the bind itself ([4e177c3](https://github.com/GabrielCpp/stablemate/commit/4e177c3bbb7302a4fc0b79b0d52bdbb55d41d4ec))
* **workhorse:** keep container output host-usable, and let it log in ([b2432ea](https://github.com/GabrielCpp/stablemate/commit/b2432ea4045b6f67686452106f4c5b1a4e591296))
* **workhorse:** keep every node visit's prompt and output ([d17dc16](https://github.com/GabrielCpp/stablemate/commit/d17dc167dd94160315d2710ff6943b3a9136d1bd))
* **workhorse:** let a reload past the recovery ladder unspent ([ef47b9b](https://github.com/GabrielCpp/stablemate/commit/ef47b9ba83c6c64ac3d7c45b9ff38a75a0921dc8))
* **workhorse:** let a workflow mark its infrastructure nodes ([1f9ca28](https://github.com/GabrielCpp/stablemate/commit/1f9ca28f09cdcf4376857b3f88865a479080077e))
* **workhorse:** let labels() read the state's bound parameters ([7c53b26](https://github.com/GabrielCpp/stablemate/commit/7c53b26c7a41fa53e90dc9ce3baed8beab716752))
* **workhorse:** make the session map addressable per turn ([4dd65f0](https://github.com/GabrielCpp/stablemate/commit/4dd65f097c5c8b8a398aa4dd526c981b70a80303))
* **workhorse:** move a live run onto another agent CLI ([c60a1e8](https://github.com/GabrielCpp/stablemate/commit/c60a1e86ff40fea3a96ab0301a0bd3ab939288c8))
* **workhorse:** observe and record repo state per span and log ([f25956a](https://github.com/GabrielCpp/stablemate/commit/f25956a6e132be3bc79087df1b20d9880727d596))
* **workhorse:** re-enter a run on pushed code without restarting it ([c41e28d](https://github.com/GabrielCpp/stablemate/commit/c41e28d4c528016d5f03b0408100dd6370ce19f7))
* **workhorse:** re-exec the run to reload the engine itself ([9034628](https://github.com/GabrielCpp/stablemate/commit/9034628279d20accf8fd60d6e8266469e34ea7e7))
* **workhorse:** redact secrets and leaked-key shapes from agent output ([7dc3a55](https://github.com/GabrielCpp/stablemate/commit/7dc3a556bc22de58df4b388df601c2f45ab8cb86))
* **workhorse:** replace the aider backend with cline ([7cdf30e](https://github.com/GabrielCpp/stablemate/commit/7cdf30e44563d7af497ee0d341f77d205e989b0b))
* **workhorse:** stamp the class and recovery bucket of a failure ([d977bea](https://github.com/GabrielCpp/stablemate/commit/d977bea4d6860e14fdbf9ec4bde9804491f8575a))
* **workhorse:** tag each run start with a resume generation ([7c34d31](https://github.com/GabrielCpp/stablemate/commit/7c34d3133835d435b786682f1d71e334200d38e4))
* **workhorse:** trace state execution and workflow waits ([0b5c3ee](https://github.com/GabrielCpp/stablemate/commit/0b5c3eec358c8c060235e26bbb2730418cb83fe3))


### Bug Fixes

* **groom:** flag turns that price themselves at exactly zero ([1996ea6](https://github.com/GabrielCpp/stablemate/commit/1996ea65f27ee3a7f4e0bfeafe16ee0be8dc924d))
* rather than docs:, deliberately. The correction only reaches anyone ([7a7d960](https://github.com/GabrielCpp/stablemate/commit/7a7d960a12679c7d1633cf416889bbbb381399a1))
* remove groom wall-clock budget alerts ([79a8dad](https://github.com/GabrielCpp/stablemate/commit/79a8dad16d5900c9d7fdef006fa9e5c7cf4b837d))
* **workhorse:** a failed status answer may not end the run ([b70d293](https://github.com/GabrielCpp/stablemate/commit/b70d2935be12217c306cf04f1eebdc5c3fa1f58e))
* **workhorse:** align a spawned agent's $PWD with its cwd ([4f93cf9](https://github.com/GabrielCpp/stablemate/commit/4f93cf94559a4197bb144449222d91a53004f19f))
* **workhorse:** describe the Python engine, not the retired YAML one ([7a7d960](https://github.com/GabrielCpp/stablemate/commit/7a7d960a12679c7d1633cf416889bbbb381399a1))
* **workhorse:** distinguish interruptions from failures ([59e6379](https://github.com/GabrielCpp/stablemate/commit/59e6379ec49de9c79ec1305dd9405d315a645a76))
* **workhorse:** expose active waits to telemetry ([a14ed02](https://github.com/GabrielCpp/stablemate/commit/a14ed026169327c1ca9fff8cd0e026beff45f3ee))
* **workhorse:** keep the power tier an opaque operator-defined string ([c9f0a87](https://github.com/GabrielCpp/stablemate/commit/c9f0a8702ce99ade54f6bda1cef03f8fe8bdf9e9))
* **workhorse:** let a control request interrupt a cap wait ([e4ead70](https://github.com/GabrielCpp/stablemate/commit/e4ead7030b67af860d5f6deae3d4b026a1ab94c9))
* **workhorse:** make container telemetry actually reach groom ([7bf5f95](https://github.com/GabrielCpp/stablemate/commit/7bf5f95b8bcf7f04519d9619fd9a1560fe014b68))
* **workhorse:** make the otel sdk a required dependency ([9985787](https://github.com/GabrielCpp/stablemate/commit/998578789c97c8e7a974d15f0ff4d222e8dcf6e2))
* **workhorse:** make the params-aware labels hook type-legal ([9fab883](https://github.com/GabrielCpp/stablemate/commit/9fab8835347bf86df688905dab0da2e5c9f72a10))
* **workhorse:** mark the spans a reload closes as cut short ([27939dc](https://github.com/GabrielCpp/stablemate/commit/27939dc9d6ddafb9970ca1b47df6a8c46fa99512))
* **workhorse:** parse operator gate headings as Markdown ([4115255](https://github.com/GabrielCpp/stablemate/commit/4115255551563b82934f540efc59cef2953a5294))
* **workhorse:** reload the libraries a workflow imports too ([4036a2c](https://github.com/GabrielCpp/stablemate/commit/4036a2c478dbd3c52242c2b78b0c3c0092b2a8eb))
* **workhorse:** report a failure on one span, not one per frame ([c7feb26](https://github.com/GabrielCpp/stablemate/commit/c7feb26a2601f275e53078583f6a1049f1e6602d))
* **workhorse:** resolve skill_load_ref, and preflight it as a reference ([d67b436](https://github.com/GabrielCpp/stablemate/commit/d67b43666e99d3c0f99dac53e011d919ce3b60db))
* **workhorse:** retry a turn that never reached the API ([46a3352](https://github.com/GabrielCpp/stablemate/commit/46a3352df5b78ea2c7668327e7873c92531091a9))
* **workhorse:** share one reload policy with the ladder's waits ([79d8aee](https://github.com/GabrielCpp/stablemate/commit/79d8aee56d0de33d4585a63e99afa3227c32b6c6))
* **workhorse:** stamp a successful run terminal, not aborted ([5854c66](https://github.com/GabrielCpp/stablemate/commit/5854c66ded6b4bc61baee32277ac3dfaee45d598))
* **workhorse:** stop a deliberate reload counting as the run's error ([92d2bbf](https://github.com/GabrielCpp/stablemate/commit/92d2bbf6ba9b7c4ff99d558511fdddaa6308c4b0))
* **workhorse:** stop a price table being read as a token count ([e2f5c3c](https://github.com/GabrielCpp/stablemate/commit/e2f5c3c791480bdc5cc82fc8184b36071f433dfb))
* **workhorse:** wait out an outage instead of answering for a node ([1b8bd08](https://github.com/GabrielCpp/stablemate/commit/1b8bd08178a6787f0960fd04b65a16cd799c0b68))


### Code Refactoring

* move the scriptutil helpers from workhorse into workflows' kit ([1360d56](https://github.com/GabrielCpp/stablemate/commit/1360d5610c7e89e0dd5cb44f7d48f92fb8fb8170))
* **workhorse:** drop the unused scriptutil helpers ([c850681](https://github.com/GabrielCpp/stablemate/commit/c850681191140241e1661de735403e1fbc1a6346))
* **workhorse:** supervise the container from Python, not shell ([6de875f](https://github.com/GabrielCpp/stablemate/commit/6de875f4ed47803201c1aedb2a9de676b15f110b))
* **workhorse:** wait for the operator answer, not for a touch ([2ac5db7](https://github.com/GabrielCpp/stablemate/commit/2ac5db7f598cba467dc6e980e7623b9c0b59d9d8))

## [1.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v0.8.0...workhorse-agent-v1.0.0) (2026-08-02)


### Code Refactoring

* vendor stablemate-core into workhorse and farrier ([0bef8ff](https://github.com/GabrielCpp/stablemate/commit/0bef8ff23771bc11992d9f33ae790604359d2804))
