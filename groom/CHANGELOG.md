# Changelog

## [3.0.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.4.0...groom-v3.0.0) (2026-12-19)


### ⚠ BREAKING CHANGES

* **workflows:** the coder takes no book_play_minutes setting, and its command takes no --book-play-minutes flag. A recorded run that holds the setting resumes without it.

### Features

* **groom:** add portable await_update queue and watch guard ([bf9a374](https://github.com/GabrielCpp/stablemate/commit/bf9a374a1bb6dd9d734fb645d502639edac57ccc))
* **groom:** browse the history of runs in the terminal ([79aed2f](https://github.com/GabrielCpp/stablemate/commit/79aed2f1bd7184ee167841ae36eeae23e161d5df))
* **groom:** lead a dispatched run's id with its story ([e08a0c0](https://github.com/GabrielCpp/stablemate/commit/e08a0c0a958636a06efb98a4b30c610daa758cc8))
* **groom:** let the dashboard name a run ([75be41d](https://github.com/GabrielCpp/stablemate/commit/75be41d35953681019845ce6ffc04fd855151067))
* **groom:** match the browser on gates, checkouts and branch diffs ([fa1e3ca](https://github.com/GabrielCpp/stablemate/commit/fa1e3ca495586838fe3c6bd302f879c83bab950b))
* **groom:** name a dispatched run with --run-id ([85db91a](https://github.com/GabrielCpp/stablemate/commit/85db91a5c785676b344fd3f24eb89a473582866f))
* **groom:** offer one list of options in both clients ([d500650](https://github.com/GabrielCpp/stablemate/commit/d500650ddeb859403175aad7bbd5f644a59fb4c9))
* **groom:** pick configured workspaces and default dir to artifacts ([9f0f6e6](https://github.com/GabrielCpp/stablemate/commit/9f0f6e699841c17b1e3cf80e1913f81787446faf))
* **groom:** read the activity of a run in the terminal ([bd4e492](https://github.com/GabrielCpp/stablemate/commit/bd4e4921415c228df8674200de58be6df4c156e3))
* **groom:** read the overview of a run in the terminal ([c46f9d4](https://github.com/GabrielCpp/stablemate/commit/c46f9d49b4a9424a5955f92a22ff690549df0dbf))
* **groom:** search the books and pages from the channel server ([e778a96](https://github.com/GabrielCpp/stablemate/commit/e778a96c8c314f662d69852ef1866fcaad26199c))
* **groom:** show the control socket state beside the telemetry node ([d34b68c](https://github.com/GabrielCpp/stablemate/commit/d34b68c3476c2ceba7930413617effc7223ebb54))
* **groom:** support external workflows and typed dispatch params ([f56f68a](https://github.com/GabrielCpp/stablemate/commit/f56f68ad9c3159cabfde20f4f073e815eb75242e))
* **workflows:** wake the qa seat when a scenario overruns ([582c5cb](https://github.com/GabrielCpp/stablemate/commit/582c5cb1917eec1303abe369907388c6a5932928))
* **workflows:** walk each work item through the design's owner states ([47c910d](https://github.com/GabrielCpp/stablemate/commit/47c910d0193d3398c118d89d2ddba738071b8f9d))


### Bug Fixes

* **groom:** confirm before the browser stops an attendant ([19afdc7](https://github.com/GabrielCpp/stablemate/commit/19afdc752640ec19e819fbe4eed27f98179722f8))
* **groom:** find a run's first and last sample without reading them all ([d59bdc7](https://github.com/GabrielCpp/stablemate/commit/d59bdc7771c7dd21186e8020df79afe3c604bede))
* **groom:** import uuid for generated dispatch item ids ([0790943](https://github.com/GabrielCpp/stablemate/commit/079094311da48c6ca879114c9ae15591b92c8e95))
* **groom:** polish dispatch dark ui, modal scroll, a11y, and async locks ([86e54f0](https://github.com/GabrielCpp/stablemate/commit/86e54f0df947fb016c6b63d878846cbc40c7ea8b))
* **groom:** say when the terminal could not read a diff or a file ([ba9b756](https://github.com/GabrielCpp/stablemate/commit/ba9b756c29d17f9d9e52bde11d6f1d6c964bc8a9))
* **groom:** store a level once per change and fold it after events ([1774309](https://github.com/GabrielCpp/stablemate/commit/1774309e0f9dbbd56a76543c2243ee52399408f5))
* **groom:** wait for a slow answer in the terminal ([478f0a5](https://github.com/GabrielCpp/stablemate/commit/478f0a5f41bec103088db32f941510cab65c99ab))
* **workflows:** restore the fixes lost when main was reset ([9939336](https://github.com/GabrielCpp/stablemate/commit/9939336accf34aa5e2abe2001b9ae7b2ce8ba205))


### Code Refactoring

* **groom:** drop the line count only tests read ([6323a96](https://github.com/GabrielCpp/stablemate/commit/6323a9619084ac0d6646b48f26b8b8f4b64f3626))
* **groom:** read the branch diff base from the shared trunk lookup ([021c8f3](https://github.com/GabrielCpp/stablemate/commit/021c8f3386e7f68fcbdbd4d178d032778c2f6661))
* **groom:** use channel only and drop feed, wait and watch guard ([0ad9e59](https://github.com/GabrielCpp/stablemate/commit/0ad9e5941584c4402b063d2a8ac98d7eb12426e4))
* **ostler:** split two long files to meet the length gate ([f2624b0](https://github.com/GabrielCpp/stablemate/commit/f2624b05652c9135efb0c494904846b4fc8bb2ab))
* **workflows:** move launch code into coder launch ([7de3536](https://github.com/GabrielCpp/stablemate/commit/7de3536764b59c4ca8a4bee0bc95b49d43412871))

## [2.4.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.3.0...groom-v2.4.0) (2026-11-30)


### Features

* **groom:** list a turn whose step was stopped as interrupted ([d17397e](https://github.com/GabrielCpp/stablemate/commit/d17397e0fe039ca8c9e0e12da3dc8f89eaf1e9a4))
* **groom:** print each run's ending in recent ([ad7f445](https://github.com/GabrielCpp/stablemate/commit/ad7f44535e17c6bda612fae40b70659d96b33cca))
* **groom:** show a cut-short step as interrupted with its reason ([84ad593](https://github.com/GabrielCpp/stablemate/commit/84ad593678270394f1cc7283d17ec66a92461d7b))
* **groom:** show what interrupted a run ([e20e8c1](https://github.com/GabrielCpp/stablemate/commit/e20e8c1fd261692bfcedde50087c4b3f9583afe9))
* **groom:** show what interrupted a run on its live row ([4137780](https://github.com/GabrielCpp/stablemate/commit/41377807706d4d37073b49e03164108b5f8a6c51))


### Bug Fixes

* **farrier:** ship skills that assume only a pipx install ([0abc1c8](https://github.com/GabrielCpp/stablemate/commit/0abc1c8e07878da5ae635fa34677b5a7b5464543))
* **groom:** count an exited run as finished, not blocked ([60c18ce](https://github.com/GabrielCpp/stablemate/commit/60c18ce09960cf7816414fef473aeccec3ea2057))
* **groom:** key a sidecar by its run when it has no container ([406dc03](https://github.com/GabrielCpp/stablemate/commit/406dc034b6b267b43320e14f363b4d3980df5099))
* **groom:** key pushes by run id and label sidecar-only runs ([3ea3f8e](https://github.com/GabrielCpp/stablemate/commit/3ea3f8e670e846016020440a895c58e4dbf11b88))
* **groom:** resolve run blocks live over control sockets ([cfcdd52](https://github.com/GabrielCpp/stablemate/commit/cfcdd5295cb9f8b95d7d08f92c47e234f3fff3c0))
* **groom:** show a pushed run's wait and progress as it reported them ([7707185](https://github.com/GabrielCpp/stablemate/commit/7707185628462695844d4abf3efd472451fe18c0))
* **groom:** watch surviving orphans and drain pending queues on boot ([168caf2](https://github.com/GabrielCpp/stablemate/commit/168caf2e9c8c0cae912438540e505e304bae5344))

## [2.3.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.2.0...groom-v2.3.0) (2026-11-27)


### Features

* **groom:** read Antigravity tee transcripts ([a3a0e3f](https://github.com/GabrielCpp/stablemate/commit/a3a0e3f0487858ae6b08d15ddf70e491cdb76280))
* **groom:** send a run's activity a window of work items at a time ([2812679](https://github.com/GabrielCpp/stablemate/commit/2812679da9f003319763046fe5ad2bc59cacb4ab))
* **workhorse:** price copilot turns from their AI credits ([69fa1b0](https://github.com/GabrielCpp/stablemate/commit/69fa1b0fff9a042d34ce5bf8f7f0b2ca46a2c316))


### Bug Fixes

* **groom:** clear a resumed run's stale ending ([a8e991f](https://github.com/GabrielCpp/stablemate/commit/a8e991ffa0f84838542b8e34fe5334b7ab33c88c))
* **groom:** price Antigravity turns ([ae51829](https://github.com/GabrielCpp/stablemate/commit/ae5182958f50b1b5767dbd2dfabc3b6ce8d7905a))
* **groom:** price the current Claude models at their list rates ([981e322](https://github.com/GabrielCpp/stablemate/commit/981e322f116fd0564b4a01dda8274301130e441f))
* **groom:** print utf-8 to a windows pipe ([29b9d0f](https://github.com/GabrielCpp/stablemate/commit/29b9d0f8340219a6718af10c5c6326f9b6b230f5))


### Performance Improvements

* **groom:** keep each run's spans and the views built from them ([bdca65b](https://github.com/GabrielCpp/stablemate/commit/bdca65bae767d705ddbeefd3fc7f15acd0e9b149))


### Code Refactoring

* **groom:** bring three files back under their length limits ([f3e42b0](https://github.com/GabrielCpp/stablemate/commit/f3e42b07e1e6699fb4592da47c285ca57b61d357))
* **groom:** move the archive verbs out of cli ([3b027ef](https://github.com/GabrielCpp/stablemate/commit/3b027ef78c2ccc7b395042e476d15db278a95cd9))
* **groom:** split the repo and parity tests out of test_history ([8f17cb9](https://github.com/GabrielCpp/stablemate/commit/8f17cb94f1b583d546ffac2c6aef4b3ae7776f13))

## [2.2.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.1.1...groom-v2.2.0) (2026-11-25)


### Features

* **groom:** offer the registry's harnesses in a dispatch cli select ([52ac51c](https://github.com/GabrielCpp/stablemate/commit/52ac51c17da954e5a8baf6ec4a668ef41ce39d0d))
* **workhorse:** add pi as a harness and backend ([73ee80c](https://github.com/GabrielCpp/stablemate/commit/73ee80c9aa2e1dc1d7f7bd864d919a6c1a8af20d))


### Code Refactoring

* **groom:** split the activity search tests out of test_activity ([f72d933](https://github.com/GabrielCpp/stablemate/commit/f72d933de08e8b17bc39660d9f1224473928d650))

## [2.1.1](https://github.com/GabrielCpp/stablemate/compare/groom-v2.1.0...groom-v2.1.1) (2026-11-25)


### Bug Fixes

* **groom:** probe pids through the shared portable helper ([ea4d8eb](https://github.com/GabrielCpp/stablemate/commit/ea4d8eb5097adf3946b72db26bb5cf9184f1fb7b))


### Code Refactoring

* **groom:** split app.py into route and background modules ([8b24a14](https://github.com/GabrielCpp/stablemate/commit/8b24a1413420fa78266a3d8f203e4400362b70a3))
* **groom:** split the store into a package of focused modules ([302eb61](https://github.com/GabrielCpp/stablemate/commit/302eb61e8210ae70095b70964c80f6260697858e))

## [2.1.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.0.1...groom-v2.1.0) (2026-11-24)


### Features

* **groom:** answer a run's outbox and inbox through the channel ([6261782](https://github.com/GabrielCpp/stablemate/commit/6261782e608e3e75e9ad8b90a6e9584a78b39134))
* **groom:** page when one agent turn keeps compacting ([9ee821c](https://github.com/GabrielCpp/stablemate/commit/9ee821caca385e76eda95827cc292ff5915e25e7))
* **groom:** price the gpt-6.x codex models ([a75d89c](https://github.com/GabrielCpp/stablemate/commit/a75d89ce1ea3a3679760c5debefd81e8703c581e))
* **groom:** purge runs quiet for longer than a number of days ([bbbf9ba](https://github.com/GabrielCpp/stablemate/commit/bbbf9badf58dda5406502eb8e1055cde411a9af3))
* **groom:** push a run's feed into a claude session as a channel ([28aa5a3](https://github.com/GabrielCpp/stablemate/commit/28aa5a3f38bc8c38d3ad381fe803d4d4677d267e))
* **groom:** push the fleet on events instead of a clock ([d0bb1ef](https://github.com/GabrielCpp/stablemate/commit/d0bb1efc0de52c8069c728e8aee15dd523659f9c))
* **groom:** push the open run on events and drop the live clock ([d568feb](https://github.com/GabrielCpp/stablemate/commit/d568feb85ef6e1c0605749ef9454da8b97e6c74a))
* **groom:** refresh diff and files when the workspace changes ([2f28261](https://github.com/GabrielCpp/stablemate/commit/2f282612478bd1321a08e2d395bd5ed54bb09edf))
* **groom:** refresh dispatch and history on revision changes ([6b8f341](https://github.com/GabrielCpp/stablemate/commit/6b8f34107a7ac0ae204952a7c481666698b54d1b))
* **groom:** return the token estimate with a run's turn spans ([b26bb0a](https://github.com/GabrielCpp/stablemate/commit/b26bb0a2cc76dffcd54ea334c03129f0e7ac24de))
* **groom:** send a heartbeat on the dashboard socket ([904bba5](https://github.com/GabrielCpp/stablemate/commit/904bba54ba026819ff3833076e1ca72baa74516b))
* **groom:** show files and diff for a running native run ([c299420](https://github.com/GabrielCpp/stablemate/commit/c2994200beb3c5e8e900a27af789f88d817c42e3))
* **workhorse:** name a native run's worktree in its telemetry resource ([26debf3](https://github.com/GabrielCpp/stablemate/commit/26debf36c92807166a06250df8a4c2558c39d512))


### Bug Fixes

* **groom:** announce a standing gate to a feed that connects with since ([3d46348](https://github.com/GabrielCpp/stablemate/commit/3d4634862029ccfd9921969507e2e8d850f9ba21))
* **groom:** bind the history lock to the loop that serves the app ([4ab1e95](https://github.com/GabrielCpp/stablemate/commit/4ab1e951602d5871fd022988cde6ba1725bc89af))
* **groom:** charge nothing for a claude turn that spent no tokens ([a989506](https://github.com/GabrielCpp/stablemate/commit/a98950676537af760caf1bfd2572dd8db6c40c66))
* **groom:** count a turn that ended on an error as a retry, not a lap ([89528b9](https://github.com/GabrielCpp/stablemate/commit/89528b97382a54844c9b1a24c6669764d9a13760))
* **groom:** count only arrivals after the pause in the problems view ([1fbb4d9](https://github.com/GabrielCpp/stablemate/commit/1fbb4d90c814a8a0f7aa66b167911628c19800bd))
* **groom:** count only the logs the timeline can place in a pass ([0f1d822](https://github.com/GabrielCpp/stablemate/commit/0f1d822ee8b36832fab15ff9f9956dd87370b0ef))
* **groom:** count the runs in By node heading of a run with no peer ([4977ebf](https://github.com/GabrielCpp/stablemate/commit/4977ebfd3fbcd7beab2dcd49da0b7266eb021aac))
* **groom:** drop the summary wake when its loop stops ([077547b](https://github.com/GabrielCpp/stablemate/commit/077547b43de314f529ab83d0c0ede3337a93646f))
* **groom:** follow a transcript when the system refuses the file watch ([bbf6a08](https://github.com/GabrielCpp/stablemate/commit/bbf6a08f72a9fbfbc77f55a4b6f332e635f39c10))
* **groom:** head the unreadable step pane at the level below the page ([3c71158](https://github.com/GabrielCpp/stablemate/commit/3c711581ee279b10caad940c77d38a34ea3426e1))
* **groom:** judge By node against the same comparable runs as the cost ([0746c12](https://github.com/GabrielCpp/stablemate/commit/0746c129a622495ea5e4d07a228cd272b1d5a562))
* **groom:** keep a failed agent turn selected across the problems toggle ([25a20f5](https://github.com/GabrielCpp/stablemate/commit/25a20f5acf97fbdb2cfcfe73b0f0b2b43ffe7bb5))
* **groom:** keep the bordered monospace box around a step's logs ([5409161](https://github.com/GabrielCpp/stablemate/commit/5409161f85b5da603540aab037db0e121c0a90ee))
* **groom:** keep the plain minus on a live run's By node ([877066e](https://github.com/GabrielCpp/stablemate/commit/877066e9c10bd35859937b7f9f0e771a94234b94))
* **groom:** key a pane's norm revision by its own workflow ([122fc47](https://github.com/GabrielCpp/stablemate/commit/122fc473f047623da3c8dfe12345a75ad236dcfb))
* **groom:** leave runs with no workflow out of every median ([0e6c7b7](https://github.com/GabrielCpp/stablemate/commit/0e6c7b7b744176d750e596831a2717fe12ce1e1e))
* **groom:** leave the timeline keys to the run list off the runs screen ([4f39e8f](https://github.com/GabrielCpp/stablemate/commit/4f39e8fc46d001397c19d7c60d3551d714daa299))
* **groom:** lift the no-cost ink on a selected run row to 4.5:1 ([3ab0fe8](https://github.com/GabrielCpp/stablemate/commit/3ab0fe8f2f9577eb9420cdc8b00ab070447fe410))
* **groom:** list an archive whose manifest cannot be read as unreadable ([12e5c8e](https://github.com/GabrielCpp/stablemate/commit/12e5c8edd039528b251de6e1067405c0978d9cca))
* **groom:** log an error when a failure is swallowed or a task dies ([8634372](https://github.com/GabrielCpp/stablemate/commit/863437298104a2e9e846e4072d1c740e10b31cab))
* **groom:** push a detail when the activity request reads new lines ([2d524df](https://github.com/GabrielCpp/stablemate/commit/2d524dfb83e1b2ad496853b64d042dfe1c700389))
* **groom:** read a running turn's result from its joined chunks ([a76432c](https://github.com/GabrielCpp/stablemate/commit/a76432cb38a0cdfa87e12c96290e2aefaa8c58b4))
* **groom:** read only the session lines of a claude turn record ([a90224a](https://github.com/GabrielCpp/stablemate/commit/a90224ada1f672321d6ed77825071fd3e14f1e65))
* **groom:** read the diff again when it opens after a workspace change ([30c27d9](https://github.com/GabrielCpp/stablemate/commit/30c27d9686e0a3f0967b2423995c251036205425))
* **groom:** refuse a records cursor no row can carry ([3bb2bf7](https://github.com/GabrielCpp/stablemate/commit/3bb2bf76b2de78f32e766b142c1bc195fd1100c6))
* **groom:** resume a paused follow only on a scroll that moved down ([a97c891](https://github.com/GabrielCpp/stablemate/commit/a97c8911a88b6b23563745328948c2c4db3208a5))
* **groom:** resume following when a redraw beats the scroll ([28e86ff](https://github.com/GabrielCpp/stablemate/commit/28e86ffd05ade9453f2b00b8c553ed61221a502b))
* **groom:** retry a failed overview refresh until the figures catch up ([399d4ba](https://github.com/GabrielCpp/stablemate/commit/399d4ba56be1a12bb79797999faa4fef2fca2d51))
* **groom:** say a zero median gives no percent and name it ([a2ce70a](https://github.com/GabrielCpp/stablemate/commit/a2ce70ac2763949d1887f0623a27d07594770795))
* **groom:** see a scratch run under a temp folder nested in /tmp ([d7e30dc](https://github.com/GabrielCpp/stablemate/commit/d7e30dcf30ea0163aa94b05b9dc3d65ccafdf497))
* **groom:** send no fleet frame for a change nobody sees ([420a83c](https://github.com/GabrielCpp/stablemate/commit/420a83ca494d3ca7b930a87ffaeb019548ca2291))
* **groom:** share one reader of session lines and tool subjects ([07abf95](https://github.com/GabrielCpp/stablemate/commit/07abf95a1334f4ada8d9022ee2f073c64079b56e))
* **groom:** show a heading's time as the overview shows it ([a295644](https://github.com/GabrielCpp/stablemate/commit/a2956443826eb85338cdc895c564b86488989283))
* **groom:** tick the running turn's duration in the terminal client ([3b88304](https://github.com/GabrielCpp/stablemate/commit/3b88304e67b417770d9615f81b8e48a846ab8986))


### Performance Improvements

* **groom:** compute a run row's figures from a lean span read ([72b6efc](https://github.com/GabrielCpp/stablemate/commit/72b6efc848d7a0db5c2a72ba84cf1c0c3a9bb86e))
* **groom:** hand freed memory back after a large read ([bbc6326](https://github.com/GabrielCpp/stablemate/commit/bbc6326cda11602041954d77f1e6d278ee43e3bb))
* **groom:** stream a run's spans and keep only the fields readers use ([5408949](https://github.com/GabrielCpp/stablemate/commit/540894951528d4bfcb4b0e0b153e4f20e69d273a))


### Code Refactoring

* **groom:** drop turn_passes, which only a test called ([3da976b](https://github.com/GabrielCpp/stablemate/commit/3da976bf0af40e9d2238fcff1259b108228704e5))
* **groom:** read a tool result through the one shared reader ([6960cc8](https://github.com/GabrielCpp/stablemate/commit/6960cc83aa085aca8319830bf3870318cba7e78c))
* **groom:** resolve an archive and drop its bad index in one place ([0947cdf](https://github.com/GabrielCpp/stablemate/commit/0947cdf2927f97aa84912648c2674478c63abc7b))
* **groom:** share the dirty-checkout builder between the diff tests ([8f17af8](https://github.com/GabrielCpp/stablemate/commit/8f17af806b5caba1d7ef009a9b94e5565398f267))

## [2.0.1](https://github.com/GabrielCpp/stablemate/compare/groom-v2.0.0...groom-v2.0.1) (2026-10-29)


### Bug Fixes

* **groom:** charge a resumed session's turns their own share of cost ([7731ebf](https://github.com/GabrielCpp/stablemate/commit/7731ebf5760db9a922ba950416fcc8ba8d843932))

## [2.0.0](https://github.com/GabrielCpp/stablemate/compare/groom-v1.3.0...groom-v2.0.0) (2026-10-26)


### ⚠ BREAKING CHANGES

* books are read from docs/services only. A repository that still has docs/features must run `ostler okf migrate` or rename the folder.

### Features

* **groom:** answer cost, loops and profile for an archived run ([c8f1741](https://github.com/GabrielCpp/stablemate/commit/c8f174130f009c63e3067190ab1b73cfb861aa38))
* **groom:** answer operator gates from a terminal with groom tui ([147b46b](https://github.com/GabrielCpp/stablemate/commit/147b46b16daaf5b286f2772f062a2e3ec7dfa5ed))
* **groom:** attend runs and change the attend setting in groom tui ([5fc7241](https://github.com/GabrielCpp/stablemate/commit/5fc72419975e9a898a2c58166a00d34f70db80fd))
* **groom:** drive the dispatch queues from groom tui ([dfbd732](https://github.com/GabrielCpp/stablemate/commit/dfbd7325bbfe14bc89fcd2b1e637443106648dad))
* **groom:** find a run by filter or command palette in groom tui ([8ebda72](https://github.com/GabrielCpp/stablemate/commit/8ebda726c8f6c28b607e27217d2b974746a00cbe))
* **groom:** push a run's events and a periodic digest over /feed ([70b93d5](https://github.com/GabrielCpp/stablemate/commit/70b93d5d7bfa6d9bc3a2b3e681903dc6f1b2c800))
* **groom:** read a run's trail, transcript and telemetry in groom tui ([faec708](https://github.com/GabrielCpp/stablemate/commit/faec7087610273bf119b52a5c5fb044c9d84d9e7))
* **groom:** show a run's diff and files in groom tui ([41671e4](https://github.com/GabrielCpp/stablemate/commit/41671e423ebb2f9d71d8fe66b23fd6b47864fb42))
* **groom:** show what a run's ending did with its worktree ([a126081](https://github.com/GabrielCpp/stablemate/commit/a126081ed1e928a37ea7033d7de611ad47580d2b))
* **workhorse:** stamp a visit's output on its node span ([a50118a](https://github.com/GabrielCpp/stablemate/commit/a50118ad620ececee7634101f0554610671d65ee))


### Bug Fixes

* **groom:** make the dispatch pane operable by keyboard ([1728512](https://github.com/GabrielCpp/stablemate/commit/17285122a511ca862ec5e7d6de2768fbb41a700c))
* **groom:** put a rejected answer back in its box ([5b84358](https://github.com/GabrielCpp/stablemate/commit/5b8435859d7e1ea47d15505e99e263b9f5ce1efb))
* **groom:** tell the sender why an answer was rejected ([9a09630](https://github.com/GabrielCpp/stablemate/commit/9a0963054fc5e22f10f45960612caa7613fd4534))


### Code Refactoring

* **groom:** share the websocket URL check ([4d90a4f](https://github.com/GabrielCpp/stablemate/commit/4d90a4fe5076d51c27f910b55a17f650d80b4959))
* move the book root from docs/features to docs/services ([9c14166](https://github.com/GabrielCpp/stablemate/commit/9c141662047ead9a9ed398a21477b62223db9ef0))

## [1.3.0](https://github.com/GabrielCpp/stablemate/compare/groom-v1.2.0...groom-v1.3.0) (2026-10-15)


### Features

* **groom:** group each turn's transcript under its turn in the run pane ([ab21eb8](https://github.com/GabrielCpp/stablemate/commit/ab21eb85a5183ee5779893af214b17e55cff4225))
* **groom:** show a container run's live transcript in the run pane ([9cb2ff4](https://github.com/GabrielCpp/stablemate/commit/9cb2ff4c9ab3bd6738cad69f47d8494c6ff55031))
* **groom:** show a native run's live transcript in the run pane ([ac46dfb](https://github.com/GabrielCpp/stablemate/commit/ac46dfb8fc56951860e8c729cb8ce5ff8b206be5))


### Bug Fixes

* **groom:** keep a closed wait closed when its timer replays ([744ce19](https://github.com/GabrielCpp/stablemate/commit/744ce19ce9a8fad1ce98f4498d06de8c2c36972e))
* **groom:** keep a long tool title inside the trail's width ([e4ba432](https://github.com/GabrielCpp/stablemate/commit/e4ba4321ab06c6c9bfd9cabe43cfa345afd4c86a))
* **groom:** rename diagnosis skill to isolating-causes ([6b08544](https://github.com/GabrielCpp/stablemate/commit/6b0854402cc7067cf486f9afd859fdda5a78607d))
* **groom:** time a retried turn across all its attempts ([5c275ed](https://github.com/GabrielCpp/stablemate/commit/5c275edd849a01bd130d9f1e33d2c3efab5086ac))
* **workhorse:** report a stop a busy run has not read as queued ([5d0b6ad](https://github.com/GabrielCpp/stablemate/commit/5d0b6ad0d9177f97cbc453cbc32e228cd27b9853))

## [1.2.0](https://github.com/GabrielCpp/stablemate/compare/groom-v1.1.0...groom-v1.2.0) (2026-09-11)


### Features

* capture full opencode session transcripts ([e03d1bd](https://github.com/GabrielCpp/stablemate/commit/e03d1bdb502473dff76578345168a8ed002432a9))
* **groom:** answer and discover gates over the run socket ([7a24f15](https://github.com/GabrielCpp/stablemate/commit/7a24f15507521a6644b4a38350bb53152c7ff7c6))
* **groom:** archive run telemetry to disk before pruning it ([b4ab404](https://github.com/GabrielCpp/stablemate/commit/b4ab40486cd2400f470f7b61a7edcce78c3f949b))
* **groom:** dispatch an attendant to a run that parked or died ([27dfaf7](https://github.com/GabrielCpp/stablemate/commit/27dfaf7fe2350f9afb294bff7a952d87511c3792))
* **groom:** list the last N runs ordered by telemetry recency ([9e152fd](https://github.com/GabrielCpp/stablemate/commit/9e152fd31ff54f7c6a47f98ec0cc65bc0d26887d))
* **groom:** memory-only liveness and a never-blocked event loop ([8c066af](https://github.com/GabrielCpp/stablemate/commit/8c066af68df679fb89548989f9ae09ad02cef419))
* **groom:** persist repository telemetry scopes ([9540ae0](https://github.com/GabrielCpp/stablemate/commit/9540ae0a574d528df586114466edae65408c169f))
* **groom:** print each live run's control command in status ([b2bff5d](https://github.com/GabrielCpp/stablemate/commit/b2bff5d74a0e27f7acc07181b78644965cd158d3))
* **groom:** record every attendance and show it in an Attendant pane ([5aaee72](https://github.com/GabrielCpp/stablemate/commit/5aaee7297bd84e4d8831c9ecd8f7685d999b9228))
* **groom:** show a gate's full context file in the dashboard ([f0c9a40](https://github.com/GabrielCpp/stablemate/commit/f0c9a4036190cacdf676b84971b85a6863145184))
* **groom:** show a run's whole id in the detail pane, selectable ([ee93ff6](https://github.com/GabrielCpp/stablemate/commit/ee93ff6b2546c823ebfedb058e7a5245c13302ff))
* **groom:** show the stablemate logo as the dashboard favicon ([8dd1c7b](https://github.com/GabrielCpp/stablemate/commit/8dd1c7b6e553e70fdff068f852622f6bfd2261c2))
* **groom:** sidecar getQuestions and answerGate RPCs ([ca5cf2a](https://github.com/GabrielCpp/stablemate/commit/ca5cf2acf715b9595200c64debbea5842029b72e))
* **workhorse:** let an Await say a machine owes it the answer ([b3e33ec](https://github.com/GabrielCpp/stablemate/commit/b3e33ec60b85a44c467cda4f97d9174eae544fff))


### Bug Fixes

* **groom:** answer an empty telemetry batch without the store lock ([1e8f419](https://github.com/GabrielCpp/stablemate/commit/1e8f419d1dc35874ad0976ae7e2c5cf4b9788988))
* **groom:** attend a gate the announcement already put on the row ([d017b69](https://github.com/GabrielCpp/stablemate/commit/d017b69c5c3e722bfe23fb4bfbd575b0b3bfe474))
* **groom:** drop a held gate whose file has flipped to ANSWERED ([2617ff3](https://github.com/GabrielCpp/stablemate/commit/2617ff3fe8e20d7fc66c4685b21b1dbc61a7a420))
* **groom:** extract latest question from rearmed gate ([5e3706f](https://github.com/GabrielCpp/stablemate/commit/5e3706ffa440ff687cedfe6c68939c07a14d76c4))
* **groom:** give the attendant the whole gate and the groom reads ([049dfe2](https://github.com/GabrielCpp/stablemate/commit/049dfe28f72bf6417ea8625fc16f11616d044566))
* **groom:** heal the store connection instead of wedging on it ([880f0ca](https://github.com/GabrielCpp/stablemate/commit/880f0ca5e9c4f3b32d87a14b39ea19d2b89e257b))
* **groom:** log a gate poll the run answered unreadably ([ad4cd71](https://github.com/GabrielCpp/stablemate/commit/ad4cd7116a8bf425d54e20b9d66d041e9f27fde7))
* **groom:** log details when otlp trace payload decoding fails ([32cc6a9](https://github.com/GabrielCpp/stablemate/commit/32cc6a99211fb2996508fbd83b91bda6d390e8b4))
* **groom:** order a node's laps by more than the start instant ([60d2fc6](https://github.com/GabrielCpp/stablemate/commit/60d2fc607f59f44913cb09ea351f3643efbc9d9b))
* **groom:** put settings next to attendant in the activity bar ([4b43f2e](https://github.com/GabrielCpp/stablemate/commit/4b43f2e07e4daccaa78c4e7fa44ccc30367d49d6))
* **groom:** show a native run's whole id in the fleet list ([5ba2f33](https://github.com/GabrielCpp/stablemate/commit/5ba2f335a48eea47f433fbe5a3705a34779e38a4))
* **groom:** stop the row sync erasing a socket-discovered gate ([a5519cc](https://github.com/GabrielCpp/stablemate/commit/a5519cc17ddba15f47f450b5486ff3147196ac46))
* **groom:** surface a native gate outside the run's claimed workspace ([05976fd](https://github.com/GabrielCpp/stablemate/commit/05976fdfca3642d386234496be650d33aa505c39))
* **workhorse:** keep a handoff's START in its flow, colour END apart ([eb00514](https://github.com/GabrielCpp/stablemate/commit/eb00514755460c77f4b10ade8d20f9d4fdb503d8))


### Performance Improvements

* consolidate package test startups ([10a5bf8](https://github.com/GabrielCpp/stablemate/commit/10a5bf88d1dee595514222eba8262ed712e3ba36))
* **groom:** give telemetry ingest its own thread pool ([933c6df](https://github.com/GabrielCpp/stablemate/commit/933c6df184b34bf0bf1fe47ba7edd5ef44832217))
* **groom:** index dashboard telemetry queries ([495cb64](https://github.com/GabrielCpp/stablemate/commit/495cb64ba42bea73e6a30e60ba26a84db17f1c35))
* **groom:** read from a per-thread connection instead of the write lock ([9fc833f](https://github.com/GabrielCpp/stablemate/commit/9fc833fe4ca0fccc996d6cd430efab773e94245c))


### Code Refactoring

* **groom:** answer the findings basedpyright reports ([c7c2f41](https://github.com/GabrielCpp/stablemate/commit/c7c2f4115962fb3a57dff259ac9467ab16d2e774))
* **groom:** ship the attendant prompt with groom ([36d9cf1](https://github.com/GabrielCpp/stablemate/commit/36d9cf1c695732657ea215b960a86abc4519ca0a))

## [1.1.0](https://github.com/GabrielCpp/stablemate/compare/groom-v1.0.0...groom-v1.1.0) (2026-08-14)


### Features

* **groom:** page when a run ends instead of only when it misbehaves ([0c11fe8](https://github.com/GabrielCpp/stablemate/commit/0c11fe8b60a1f29012c4297059284e7cc4204c8a))
* **groom:** page when a run parks on an operator gate ([5d9297d](https://github.com/GabrielCpp/stablemate/commit/5d9297dfdb3a1a335b2bf981b51314249377cb4b))
* **groom:** price the priority-tier variant of gpt-5.6-terra ([6cd13aa](https://github.com/GabrielCpp/stablemate/commit/6cd13aa5a14e679961c5d02be8bfa43bbbbba73d))
* **groom:** rank a loop by the rate card when nothing billed it ([2dbbc70](https://github.com/GabrielCpp/stablemate/commit/2dbbc70e5445ef6b1e5cc3301e86bf88658000cd))

## [1.0.0](https://github.com/GabrielCpp/stablemate/compare/groom-v0.1.0...groom-v1.0.0) (2026-08-11)


### ⚠ BREAKING CHANGES

* **groom:** groom serve binds 127.0.0.1 instead of 0.0.0.0; pass --host 0.0.0.0 to restore the old reachability for containerized runs.

### Features

* **groom:** add `groom cost` — per-node spend and the rework ratio ([c9644c7](https://github.com/GabrielCpp/stablemate/commit/c9644c79faa94bea72d1b14732111bfefdc5ea18))
* **groom:** add retained run profiler ([12c389f](https://github.com/GabrielCpp/stablemate/commit/12c389f8e447221742be2d1a651af13ece9fc9ae))
* **groom:** archive and index run turn records ([1d0bd7f](https://github.com/GabrielCpp/stablemate/commit/1d0bd7f16e314d022fc585768b8b38772fcb5f34))
* **groom:** archive turns from runs older than the visit key ([af9762b](https://github.com/GabrielCpp/stablemate/commit/af9762b5f13e1a76fd36c0f85b539f56bcc9fd0d))
* **groom:** bind loopback by default ([33e3f43](https://github.com/GabrielCpp/stablemate/commit/33e3f4367266ecb8934ba11e500b8b5fed90a034))
* **groom:** count gate decisions, not just the priced ones ([8074a19](https://github.com/GabrielCpp/stablemate/commit/8074a196091e6d70322bbb2afde1caa0ad053db9))
* **groom:** export the archive in the by-node dataset layout ([63ea13c](https://github.com/GabrielCpp/stablemate/commit/63ea13ca51a8fe2d4dd60e5cff8abd10dbf27b30))
* **groom:** price a turn's tokens when the harness reports no money ([29222d8](https://github.com/GabrielCpp/stablemate/commit/29222d8e95f2614ae17293b3a3c1bd467723697e))
* **groom:** price an alias turn from the model its session names ([56e8b2a](https://github.com/GabrielCpp/stablemate/commit/56e8b2a308b59189a436a8d9b8f6b3beae4d9e90))
* **groom:** promote span cost and token fields to real columns ([f4c4208](https://github.com/GabrielCpp/stablemate/commit/f4c42081f0a15d18d3990372e7e1628902c0cd15))
* **groom:** pull container turn records through the sidecar ([e3595a7](https://github.com/GabrielCpp/stablemate/commit/e3595a7720c0bf80919706aeed1b2a1f220c287c))
* **groom:** report which review loops converge and what churn costs ([1627d74](https://github.com/GabrielCpp/stablemate/commit/1627d74e37437e17d0425f61504a3e77a3bd3e35))
* **groom:** show cost per profile group ([9329f44](https://github.com/GabrielCpp/stablemate/commit/9329f443df2fb1c18f7b8f7321be5bed1debe458))
* **groom:** show which agent cli ran the run's last turn ([a5f551d](https://github.com/GabrielCpp/stablemate/commit/a5f551d8eb5e4b90caa7cd1f63a3ee860e954fc1))
* **workhorse:** tag each run start with a resume generation ([7c34d31](https://github.com/GabrielCpp/stablemate/commit/7c34d3133835d435b786682f1d71e334200d38e4))


### Bug Fixes

* **groom:** classify live pyflow waits correctly ([a6c8c8c](https://github.com/GabrielCpp/stablemate/commit/a6c8c8cae4738d717e075439f0cad40a13eb6f08))
* **groom:** distinguish workflow visits from retries ([51fcdc9](https://github.com/GabrielCpp/stablemate/commit/51fcdc9c707d4ce0e723aeab1c4bd6b37818459d))
* **groom:** do not count a reload-cut visit as churn ([20d9f58](https://github.com/GabrielCpp/stablemate/commit/20d9f5811592e4608bfe11938c61915e35f8f301))
* **groom:** flag turns that price themselves at exactly zero ([1996ea6](https://github.com/GabrielCpp/stablemate/commit/1996ea65f27ee3a7f4e0bfeafe16ee0be8dc924d))
* **groom:** hold the pull flag until the staged mirror is gone ([0abb289](https://github.com/GabrielCpp/stablemate/commit/0abb289f1b1b8828b32b45c7e64f16b347d725cc))
* **groom:** keep alert badges true to the run's current state ([3521fca](https://github.com/GabrielCpp/stablemate/commit/3521fca78c16082c93107f5b4dee0decbc20a88b))
* **groom:** say when a run's cost coverage is partial ([31ff864](https://github.com/GabrielCpp/stablemate/commit/31ff8641a54bc806b8d5d1b60f039f3b4f353e59))
* **groom:** watch the filesystem through a portable backend ([e5f6766](https://github.com/GabrielCpp/stablemate/commit/e5f6766bdf412968b74863f6eb874b91c7a22fe2))
* remove groom wall-clock budget alerts ([79a8dad](https://github.com/GabrielCpp/stablemate/commit/79a8dad16d5900c9d7fdef006fa9e5c7cf4b837d))
* **workhorse:** make container telemetry actually reach groom ([7bf5f95](https://github.com/GabrielCpp/stablemate/commit/7bf5f95b8bcf7f04519d9619fd9a1560fe014b68))
* **workhorse:** make the otel sdk a required dependency ([9985787](https://github.com/GabrielCpp/stablemate/commit/998578789c97c8e7a974d15f0ff4d222e8dcf6e2))


### Performance Improvements

* **groom:** expire liveness counters sooner than diagnostic metrics ([d788ecc](https://github.com/GabrielCpp/stablemate/commit/d788eccab5c51caf5cb16ea80417c3fb6bc18075))
* **groom:** stop blocking the event loop on every OTLP write ([1accc55](https://github.com/GabrielCpp/stablemate/commit/1accc55bf5f63fd281f2685223ca070d398d9dc4))
