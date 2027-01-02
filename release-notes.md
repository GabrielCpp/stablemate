:robot: I have created a release *beep* *boop*
---


<details><summary>workhorse-agent: 8.2.0</summary>

## [8.2.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v8.1.0...workhorse-agent-v8.2.0) (2027-01-02)


### Features

* **core:** add attendant profile field to home schema ([2de7d35](https://github.com/GabrielCpp/stablemate/commit/2de7d356c8a09acbed411caa47eb4125e344a126))
* **core:** bind repositories to products and track epics ([9a69924](https://github.com/GabrielCpp/stablemate/commit/9a6992437c4563e859e0304d46eeb65568f3b693))
* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **workhorse:** draw each if of a state as a choice between its steps ([1b4295b](https://github.com/GabrielCpp/stablemate/commit/1b4295b8e5f9ddc8af69adafa51e126292aac2c9))
* **workhorse:** promote churn_detector into pyflow ([f78ccd4](https://github.com/GabrielCpp/stablemate/commit/f78ccd49f314e3e17a96a4917aa68ee9685d84a0))
* **workhorse:** show in a diagram which session each turn uses ([62c6655](https://github.com/GabrielCpp/stablemate/commit/62c6655b4cd7f9bbd470572f3c78cd95118aef7a))


### Bug Fixes

* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** initialize artifacts repo with main branch ([aa2833b](https://github.com/GabrielCpp/stablemate/commit/aa2833b3573f55478a60f2f1996a38b4ef5165f2))
* **workhorse:** answer a dry run's list with an empty list ([c2ee114](https://github.com/GabrielCpp/stablemate/commit/c2ee11483b8ea25865d64fc325ffc67d41394b5d))
* **workhorse:** answer and act on a control request at any moment ([03a60c1](https://github.com/GabrielCpp/stablemate/commit/03a60c1b70aa521d71ec829fb067c95a36c2df9e))
* **workhorse:** draw the steps a state runs through a shared function ([3a08c0b](https://github.com/GabrielCpp/stablemate/commit/3a08c0b36c708d421b0918739bf1751963edb672))
* **workhorse:** emit per-turn usage deltas for antigravity ([0f3c3aa](https://github.com/GabrielCpp/stablemate/commit/0f3c3aa79bfaf5c2ba278307b4c64552ac88a5c6))
* **workhorse:** escape embedded null bytes in argv prompts ([6adfbc7](https://github.com/GabrielCpp/stablemate/commit/6adfbc7d6b3d89e2ada4dc500cf83ded30242335))
* **workhorse:** export log lines on an install with the newest SDK ([ef3e966](https://github.com/GabrielCpp/stablemate/commit/ef3e9667866ad5a106d0bfb04c05014143a8b7b1))
* **workhorse:** prevent duplicate stop interrupt from skipping reap ([8523765](https://github.com/GabrielCpp/stablemate/commit/85237657ba06d85ef97618609ab764f7f731fd51))
* **workhorse:** resolve trunk type and file-length checks ([f9dd13a](https://github.com/GabrielCpp/stablemate/commit/f9dd13abf1c47159756d1748f2c7a47101aae6b6))
* **workhorse:** say on the diagram why a churn gate is taken ([6f84c03](https://github.com/GabrielCpp/stablemate/commit/6f84c03859f8301ca50b4c77e783c4e5282f6d74))


### Code Refactoring

* **workhorse:** expose NullTelemetry and OtelTelemetry ([60e3a93](https://github.com/GabrielCpp/stablemate/commit/60e3a9320f7404d22994ef95f31be9b3e5c3251e))
* **workhorse:** move turn deadline helpers to waits module ([97478fa](https://github.com/GabrielCpp/stablemate/commit/97478fae13bb545f745b9762bd7c79fd2acc6af6))
* **workhorse:** rename WorkListStore and consolidate branching ([00bd95b](https://github.com/GabrielCpp/stablemate/commit/00bd95b0101ec1f9a51e5dd212bf17d4df395e14))
</details>

<details><summary>workhorse-workflows: 6.0.0</summary>

## [6.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-workflows-v5.3.0...workhorse-workflows-v6.0.0) (2027-01-02)


###   BREAKING CHANGES

* **workflows:** the okf-book workflow has one flow. Runs that named python_book or catch_up name no flow and pass the services to keep.
* **workflows:** a run stopped in the old qa or review state cannot resume on this version. Start the story again.

### Features

* **workflows:** add coder health gate, unconditional join, and amend ([1e608aa](https://github.com/GabrielCpp/stablemate/commit/1e608aa7f5682e546b975539a9507ea345d36dbe))
* **workflows:** add rule-of-two split and glossary check to author ([b71e540](https://github.com/GabrielCpp/stablemate/commit/b71e540e630e6d2ba83916314c19bb013e7dd784))
* **workflows:** allow resolve-operator to fix tooling and reload ([52244d5](https://github.com/GabrielCpp/stablemate/commit/52244d51a5bded0b47ad330be26ed799c66cb523))
* **workflows:** author names what each story delivers ([6e3b362](https://github.com/GabrielCpp/stablemate/commit/6e3b3621b24058a40a897cae489ef7a9e41591c5))
* **workflows:** bring up every stack a story's services need ([10b6ff2](https://github.com/GabrielCpp/stablemate/commit/10b6ff2eb639f68a95ff12c91756cae1e4b01ae8))
* **workflows:** build one named milestone per coder run ([113a8d8](https://github.com/GabrielCpp/stablemate/commit/113a8d8880d62c71c5404401613d6b2dbcb1271f))
* **workflows:** check a story once with one fresh checker ([2792360](https://github.com/GabrielCpp/stablemate/commit/2792360749f8e5ddde8816c96658c1a7722c0043))
* **workflows:** coder builds and judges only what a story delivers ([2bbe378](https://github.com/GabrielCpp/stablemate/commit/2bbe37837d0dd02748ce9d3099ee49241f48dd81))
* **workflows:** gate layered QA on proof completeness ([82a07ae](https://github.com/GabrielCpp/stablemate/commit/82a07aeed7de81ec79d1abc5845528cc35109b5f))
* **workflows:** have the code no play ran read as an area of its own ([12d8567](https://github.com/GabrielCpp/stablemate/commit/12d8567c6233fda18b7b59754d451611c8dfed4c))
* **workflows:** inject shape contracts into coder dev and review ([5076785](https://github.com/GabrielCpp/stablemate/commit/507678559b3791f683bcffc23757b0b2a00555a4))
* **workflows:** keep a book only when no hole is left ([02e4c59](https://github.com/GabrielCpp/stablemate/commit/02e4c592df977058b7ceafa5988d09b1ea2fbed9))
* **workflows:** keep one session owning a book from start to commit ([bcf5d6a](https://github.com/GabrielCpp/stablemate/commit/bcf5d6a20202c6b0d56612a7d8d3f3fa31fb3c9c))
* **workflows:** keep service books with one agent ([1654bde](https://github.com/GabrielCpp/stablemate/commit/1654bde39c62716a1542b56cde8593412d3736ea))
* **workflows:** let a person start a review alone ([7150471](https://github.com/GabrielCpp/stablemate/commit/71504719a6fe7c025e25af7e3d3955fa72dd20e4))
* **workflows:** make the review of a story its own subflow ([c499226](https://github.com/GabrielCpp/stablemate/commit/c4992267ccc8e715dbb3542fdbddd264745b5e42))
* **workflows:** order the causes of debt by what comes next ([acf7e45](https://github.com/GabrielCpp/stablemate/commit/acf7e457b1d297186947e06c2e570c999a7c4cd3))
* **workflows:** play full affected surface for layered QA ([2cf9534](https://github.com/GabrielCpp/stablemate/commit/2cf95343fc5002990e67772bc96bc2b5bf0f9299))
* **workflows:** play full journey surface and gate QA on proof ([56ce228](https://github.com/GabrielCpp/stablemate/commit/56ce2283551de1dbb7baf5faf2db8ad03e9a98e8))
* **workflows:** prove a finished branch on what landed meanwhile ([495dfa3](https://github.com/GabrielCpp/stablemate/commit/495dfa33114c1dafcee9843ae28e2ff21e8fcd0a))
* **workflows:** prove a story by one happy path in QA ([e07e16c](https://github.com/GabrielCpp/stablemate/commit/e07e16c19e02f0d985a08b317ddd2266494c758e))
* **workflows:** reason a returned build down to its cause ([9a30925](https://github.com/GabrielCpp/stablemate/commit/9a30925b5984d0fa4702524d6556be548e2f9a9f))
* **workflows:** run a repository's checks once after the build ([bd664b2](https://github.com/GabrielCpp/stablemate/commit/bd664b2474733c5c9548b44d5a41c5bc742c6a9d))
* **workflows:** say which review comments were kept ([d24a7cc](https://github.com/GabrielCpp/stablemate/commit/d24a7cc4fe44bf0b31c988c4acbae18a1399d67f))
* **workflows:** stamp a layered book and keep its shared stack ([1f733bf](https://github.com/GabrielCpp/stablemate/commit/1f733bff675233dcc8e7684c58a1f65a8e6cd8e3))
* **workflows:** state a tradeoff instead of a far-fetched case ([6ee3757](https://github.com/GabrielCpp/stablemate/commit/6ee375705a7f5e1f931525aa3a451be7e9265a03))
* **workflows:** support target milestones, check-split and amend ([1d00580](https://github.com/GabrielCpp/stablemate/commit/1d0058091f16321e76f6906303096efe95cd8d21))
* **workflows:** tell the operator when two rules contradict ([d14dabf](https://github.com/GabrielCpp/stablemate/commit/d14dabf8900b7c835fec78195ea2967eae83e30b))
* **workflows:** write and play the entries of a three-layer book ([5031f33](https://github.com/GabrielCpp/stablemate/commit/5031f3396f552608cfd48ec2ed63a1b8cae193e0))


### Bug Fixes

* **workflows:** align book check staleness and run in dev build ([010a29c](https://github.com/GabrielCpp/stablemate/commit/010a29ca273254bcd51412744f36c9838efae19f))
* **workflows:** ask who would meet a case before writing code for it ([c71f85f](https://github.com/GabrielCpp/stablemate/commit/c71f85fa99fe099938a2304e3f1cf01603c5aa2c))
* **workflows:** block agent clone waivers and skip checker tests ([2266351](https://github.com/GabrielCpp/stablemate/commit/22663517326d22d8be42188080585fd7077aed28))
* **workflows:** catch a file a QA turn left before the next play ([33f1cc5](https://github.com/GabrielCpp/stablemate/commit/33f1cc547a9cee313eff5526e4752aec1af477a4))
* **workflows:** check every book before any of them is played ([d471b74](https://github.com/GabrielCpp/stablemate/commit/d471b74a084fca177ca17ecab715cf4f1803ea19))
* **workflows:** close passing review cases and persist accepted hashes ([0f232a8](https://github.com/GabrielCpp/stablemate/commit/0f232a81d27b219dc99d7eab8f4c987548d68ee7))
* **workflows:** draw where a red check goes, and redraw the diagrams ([ae7c36a](https://github.com/GabrielCpp/stablemate/commit/ae7c36ade9dd4ef762c331b66927c08d3921bfed))
* **workflows:** drop unrelated journey fallback in happy_path ([057ec76](https://github.com/GabrielCpp/stablemate/commit/057ec76ff1fbaa2046890525a20543573508799c))
* **workflows:** enforce root-cause discipline in resolve-operator ([936964e](https://github.com/GabrielCpp/stablemate/commit/936964eea1883a848bfd9639935589ca3420ca73))
* **workflows:** fail on non-stale book errors and reuse keeps_stamps ([423382a](https://github.com/GabrielCpp/stablemate/commit/423382aa9b4f49a92fca186b090eb38a9443bb91))
* **workflows:** find the book of a service named with a hyphen ([d079987](https://github.com/GabrielCpp/stablemate/commit/d07998716c577a2c408c01beea90a2d8ac308722))
* **workflows:** fold a story from its own commits after a rebase ([4f21638](https://github.com/GabrielCpp/stablemate/commit/4f21638d14ad53bcf78f748a5c4519a462c896a2))
* **workflows:** give QA the book mistakes the build found ([e4d10b5](https://github.com/GabrielCpp/stablemate/commit/e4d10b58c2c9fe8fa171f3cee83011b9209edf3c))
* **workflows:** hand a book mistake to QA instead of blocking the build ([da6578a](https://github.com/GabrielCpp/stablemate/commit/da6578a4a1b63f72772944c81c822fa7edf1d1fa))
* **workflows:** hand a build the operator's answer, not the whole gate ([2bfbd69](https://github.com/GabrielCpp/stablemate/commit/2bfbd6926d8529fc3947fae0d538ad00235f3306))
* **workflows:** hand a later reader only the decisions that changed ([510ec34](https://github.com/GabrielCpp/stablemate/commit/510ec34036f1d651b9219d9733b7b57af403d949))
* **workflows:** hand the first reader the decisions a story wrote ([fb6ba45](https://github.com/GabrielCpp/stablemate/commit/fb6ba45158bc14572d3e7f7f9fbf64158fcb1b08))
* **workflows:** hand the last red plays to a returning book turn ([878ccb1](https://github.com/GabrielCpp/stablemate/commit/878ccb149c1e317f5bb5dbe9abdb0b48c8f795bf))
* **workflows:** hold the checker's tests, not the files around them ([8668ac9](https://github.com/GabrielCpp/stablemate/commit/8668ac96f31bae435487643d735be6f528ac9c70))
* **workflows:** increment escalation number from prior context ([b7eaded](https://github.com/GabrielCpp/stablemate/commit/b7eaded352c3830ff0c7ab6b83f6f974a526178c))
* **workflows:** install the agent files in every code worktree ([c4280b3](https://github.com/GabrielCpp/stablemate/commit/c4280b314db25c2d52a08323223e053d13dfce2d))
* **workflows:** judge a far-fetched input by one bar in build and review ([b41a50d](https://github.com/GabrielCpp/stablemate/commit/b41a50dedf30adba291c70eebe8e7970c449d677))
* **workflows:** keep a gap a later story owns out of the repair loop ([7353c8b](https://github.com/GabrielCpp/stablemate/commit/7353c8b599629377b4d768b734e0731d824c28f6))
* **workflows:** keep a rare wrong answer as debt, not another build ([3749e8d](https://github.com/GabrielCpp/stablemate/commit/3749e8d527d5181c605fc892072e2a9cea18a6ed))
* **workflows:** keep an operator's answer in the run's folder ([71f8618](https://github.com/GabrielCpp/stablemate/commit/71f8618a6a7477afe4361ab1169f7e3c4ba0a96f))
* **workflows:** keep test orders out of an operator answer ([6ed16b6](https://github.com/GabrielCpp/stablemate/commit/6ed16b680382582177d6d8e9e0a20add7a0deb34))
* **workflows:** keep the agent files' setup out of what is reviewed ([d0ec177](https://github.com/GabrielCpp/stablemate/commit/d0ec17769bf069147dc03278277fab07c7428a45))
* **workflows:** keep the play listing out of the code checkout ([d2ba042](https://github.com/GabrielCpp/stablemate/commit/d2ba042a3dfce19d906d2881660330989d683998))
* **workflows:** leave a book's stack in place when the book moves ([005edbc](https://github.com/GabrielCpp/stablemate/commit/005edbc2488fe903f7d50aa595f99a00607172a3))
* **workflows:** leave farrier's files out of what the review reads ([bb27f33](https://github.com/GabrielCpp/stablemate/commit/bb27f33ca95cead0e84c5b616a090a82474b6d39))
* **workflows:** leave the agent files' commit out of a story's work ([1f1df71](https://github.com/GabrielCpp/stablemate/commit/1f1df7163ba1a0ab3f7427fdc32dc41d177a1999))
* **workflows:** let a coder turn's command run as long as it needs ([6d11033](https://github.com/GabrielCpp/stablemate/commit/6d11033004012871bf050779f4da032b6671266f))
* **workflows:** let a story's claims point at unbuilt code ([0d2e3cc](https://github.com/GabrielCpp/stablemate/commit/0d2e3cc05db664c3fa2722b8ae147cef68028944))
* **workflows:** let no story approve the rules it is judged by ([e1ce4c1](https://github.com/GabrielCpp/stablemate/commit/e1ce4c10c0717271c570b3def65a2d35c1941d84))
* **workflows:** let review block only on a failing test ([ec0e59c](https://github.com/GabrielCpp/stablemate/commit/ec0e59c3ef899a6402d13485da811a892a845ca0))
* **workflows:** let the builder add a test between the checker's ([25ebaa2](https://github.com/GabrielCpp/stablemate/commit/25ebaa201796eb09b31ac62d37ff43438df37ce6))
* **workflows:** let the builder correct its own story's decision page ([a775139](https://github.com/GabrielCpp/stablemate/commit/a775139850153dfdec30b134c6d42b444d086a1b))
* **workflows:** let the resolver settle a changed test of the checker ([ccae00e](https://github.com/GabrielCpp/stablemate/commit/ccae00ed3e6e851d7f767952036305f5ff627d6b))
* **workflows:** lint checker-authored test files before review ends ([d903444](https://github.com/GabrielCpp/stablemate/commit/d9034449e05a5670ed44d7a64776471a2b184d8b))
* **workflows:** list the book files a specify turn committed itself ([57271b7](https://github.com/GabrielCpp/stablemate/commit/57271b75c0d45f30f6d206e6ac8450fa92a6fe0f))
* **workflows:** name each repo of the workspace in the builder's brief ([556c264](https://github.com/GabrielCpp/stablemate/commit/556c264e88a53023d8fb943d1fc76d2a005e8d28))
* **workflows:** name the comments file when a review ends ([13ae75f](https://github.com/GabrielCpp/stablemate/commit/13ae75f3c9f4960d7e0ed2f0de9abef1bc762064))
* **workflows:** name the one stack of a repository to a nested book ([38452dd](https://github.com/GabrielCpp/stablemate/commit/38452dd9311c2aa8ea27a82c7d74234718df0e1e))
* **workflows:** name the story when specify and build read its services ([6c00dfa](https://github.com/GabrielCpp/stablemate/commit/6c00dfa4a35e38735a70474ce459ede098082cec))
* **workflows:** order an answered task once, not on every repair ([9b9ec4a](https://github.com/GabrielCpp/stablemate/commit/9b9ec4a3ab42a8e761dce9880cefa34d5c47b470))
* **workflows:** owe a calling book's play that ended without a verdict ([29fe717](https://github.com/GabrielCpp/stablemate/commit/29fe71785b4802ae9f23bbcf3a13b19f296315b8))
* **workflows:** owe no play when the base gained only planning ([642081c](https://github.com/GabrielCpp/stablemate/commit/642081c31d90191743e71c061958706899892e49))
* **workflows:** persist checker test hashes only when edits remain ([44ec205](https://github.com/GabrielCpp/stablemate/commit/44ec205b01c5939a9d29f0d1205a068a0b270ce3))
* **workflows:** play a three-layer book's selected calls once ([06946eb](https://github.com/GabrielCpp/stablemate/commit/06946eb7eff5bf1eaa1f2d1b5ed5ff57acdb5f2f))
* **workflows:** re-review repaired stories and match unmet verdicts ([beb0580](https://github.com/GabrielCpp/stablemate/commit/beb0580dacea3920462fc97e35678fa37c6efefe))
* **workflows:** read a blank service type from the repo's own list ([784f0c2](https://github.com/GabrielCpp/stablemate/commit/784f0c26c51a146fa39f39a8b5cee48051041076))
* **workflows:** refuse a book commit that leaves an ignored page out ([f2c5271](https://github.com/GabrielCpp/stablemate/commit/f2c527108b15bee643d6efb6ec405e334256416a))
* **workflows:** refuse a book whose pictures the ignore file holds back ([68555d4](https://github.com/GabrielCpp/stablemate/commit/68555d4096ca71de282e97802117377c74aac453))
* **workflows:** reload the data before a story's second replay ([fb0cdb7](https://github.com/GabrielCpp/stablemate/commit/fb0cdb7f96e36a0f9846b49ca785f2e6487146bb))
* **workflows:** repair pre-existing coder workflow and test failures ([3275974](https://github.com/GabrielCpp/stablemate/commit/327597420be9ae9b926c6e2f35a07d966ccdf6be))
* **workflows:** require screenshot and video for mobile/desktop QA ([d5e071d](https://github.com/GabrielCpp/stablemate/commit/d5e071de34d97aee79f042bea06f095d680d44c1))
* **workflows:** reuse read_check result when ending qa pass ([19554c8](https://github.com/GabrielCpp/stablemate/commit/19554c8288341b272e6304a08ade1ad84ce742f5))
* **workflows:** say on the diagram why each dev step is taken ([5d4e8ad](https://github.com/GabrielCpp/stablemate/commit/5d4e8ad6fd59bc4c8e6664aeb7cedd4429dae0aa))
* **workflows:** scope layered book_check to story changes ([83780a0](https://github.com/GabrielCpp/stablemate/commit/83780a0c334e1838989ab07774d5fdd2cf455780))
* **workflows:** send a story back only for a loss a real user meets ([98400a5](https://github.com/GabrielCpp/stablemate/commit/98400a563b29de2536fdb95e70846b5ab9317a6f))
* **workflows:** send a story back only for losses of ordinary use ([9d52832](https://github.com/GabrielCpp/stablemate/commit/9d52832349789c849bab8e421ab09fbdbf528376))
* **workflows:** settle a fault of the play tool on the running service ([afbc379](https://github.com/GabrielCpp/stablemate/commit/afbc37957774cb1790c1f4edba72d9ae19beef49))
* **workflows:** stamp stale books after final code commits in dev ([a8c7fbc](https://github.com/GabrielCpp/stablemate/commit/a8c7fbc84ab588ad4564b4a8759087c21daa6340))
* **workflows:** start a story after the last commit of another story ([e6f484e](https://github.com/GabrielCpp/stablemate/commit/e6f484e78a49077f41a2977e58d700923ce50b4d))
* **workflows:** stop a story's own decision excusing its criterion ([d881543](https://github.com/GabrielCpp/stablemate/commit/d881543b9735aa591ec3ed0828e5da52e28be85f))
* **workflows:** stop asking the builder to plan the book as a service ([8c0fba5](https://github.com/GabrielCpp/stablemate/commit/8c0fba566a6b8b4437a774b2826b8d1e3d56840a))
* **workflows:** take the passed stamp off a story that goes back to dev ([8b9d88d](https://github.com/GabrielCpp/stablemate/commit/8b9d88d99f0abe16cbb2918961d0a9fe36dcba23))
* **workflows:** tell the builder a helper holds its turn ([8b860a2](https://github.com/GabrielCpp/stablemate/commit/8b860a219cc3da10f651d33f4ba7cd10481d76bd))
* **workflows:** tell the verifying turn where the approved pages are ([5ae29fc](https://github.com/GabrielCpp/stablemate/commit/5ae29fc14f101018c6ff07c964da639c44b6be36))
* **workflows:** unify multi-module QA proof and skip covered dependents ([b1c567b](https://github.com/GabrielCpp/stablemate/commit/b1c567ba06dcc538729fb681664cd0e5e034b4bb))


### Performance Improvements

* **workflows:** have the builder play the journeys it wrote ([b6aa7a6](https://github.com/GabrielCpp/stablemate/commit/b6aa7a68970e7b20fbedb43b9a7f73887c86da49))
* **workflows:** lower coder follow-up, ship, and settle power tiers ([ffa8767](https://github.com/GabrielCpp/stablemate/commit/ffa8767b43baeac4b1f30f9b80793bb4131f09a2))
* **workflows:** lower okf-book keep-book power tier to medium ([0b8ff68](https://github.com/GabrielCpp/stablemate/commit/0b8ff682d8f09b7eca1a2551aea98f724b27b471))
* **workflows:** read a story's books in one process ([fc1a470](https://github.com/GabrielCpp/stablemate/commit/fc1a47025a659bebba8da907ae7eb766f88fcd11))
* **workflows:** replay only what a book repair can have changed ([63a5e54](https://github.com/GabrielCpp/stablemate/commit/63a5e5411b01a88719458465c28e12dbed585d85))
* **workflows:** return everything QA found red in one answer ([7262e84](https://github.com/GabrielCpp/stablemate/commit/7262e84dce726e7440ae206806e9c3f4fa22e1e0))
* **workflows:** reuse dev coverage and batch book stale commands ([97d14a7](https://github.com/GabrielCpp/stablemate/commit/97d14a7cd07223af7c36680f4855d4d6ff096b62))
* **workflows:** route mechanical follow-ups to fresh medium sessions ([8db4dc5](https://github.com/GabrielCpp/stablemate/commit/8db4dc5553629d5f1a9d9a3292e4c63fb6b87466))
* **workflows:** run a story's checks once, after it is proven ([d9283dd](https://github.com/GabrielCpp/stablemate/commit/d9283dd24f449a844e51e20fe134cf2b6ea32e3c))
* **workflows:** run deterministic gates in dev build and align prompts ([f9c0e62](https://github.com/GabrielCpp/stablemate/commit/f9c0e62540286c592ee21b0ae8a483680080d799))
* **workflows:** send every failed check back to the build at once ([f5cc70e](https://github.com/GabrielCpp/stablemate/commit/f5cc70e09fae07e6ea80f40b7fcbac9f50b588b4))
* **workflows:** stop a coder turn's command after two minutes ([dab286d](https://github.com/GabrielCpp/stablemate/commit/dab286df37bcecfb5ddf1512a1e4573bffe80d01))


### Code Refactoring

* **workflows:** build a story in one turn ([ab59a45](https://github.com/GabrielCpp/stablemate/commit/ab59a45ab69ef1282c907f3156157f1caacb0044))
* **workflows:** clean trunk lint and split oversized tests ([6279231](https://github.com/GabrielCpp/stablemate/commit/627923116168ca36b7db96affedcbc421afc2d0f))
* **workflows:** hand the repair turn only what its prompt reads ([6b32b5e](https://github.com/GabrielCpp/stablemate/commit/6b32b5eb5bc58d9a75b58a5d81e9fb17ca4bb089))
* **workflows:** let each coder subflow commit its own files ([aa21a59](https://github.com/GabrielCpp/stablemate/commit/aa21a5976ba8f839c7c35491b6bf7fa2c7aad7cb))
* **workflows:** let farrier run the declared checks ([8aa3fbb](https://github.com/GabrielCpp/stablemate/commit/8aa3fbb1e4e678809ffe393a42c1bc0bc7d6e3ad))
* **workflows:** name the time limit and the proof after the design ([4c88518](https://github.com/GabrielCpp/stablemate/commit/4c88518294d753cf2dc8b0a6a8749556c3e1fc05))
* **workflows:** point coder book prompt at ostler skill ([c8897c9](https://github.com/GabrielCpp/stablemate/commit/c8897c994c4868ad9901cc8e447703a1e425a951))
* **workflows:** point okf-book at consolidated ostler skill ([06694c7](https://github.com/GabrielCpp/stablemate/commit/06694c70af23460111f2f827978f0581570529fa))
* **workflows:** point race and clone messages at testing skill ([18d5053](https://github.com/GabrielCpp/stablemate/commit/18d5053e3a203dacc6ef9113a73eb39f5afe8675))
* **workflows:** replace scattered manifest branching with registry ([c1465df](https://github.com/GabrielCpp/stablemate/commit/c1465df89b77e7d8be3e5cb3f96a8b134e250c45))
* **workflows:** use workhorse churn_detector ([bdead62](https://github.com/GabrielCpp/stablemate/commit/bdead62511b322f4f442cadef17fcb5c11877789))


### Reverts

* **workflows:** drop book check from dev build ([d488cb6](https://github.com/GabrielCpp/stablemate/commit/d488cb68c410147f996c83b1af2c9edb7d7dea40))
* **workflows:** drop declared gates from dev build ([fb873e5](https://github.com/GabrielCpp/stablemate/commit/fb873e5ab9c24acb2ed4c9669eb5ae888d25d632))
* **workflows:** drop fresh medium routing for dev follow-ups ([72fb3ff](https://github.com/GabrielCpp/stablemate/commit/72fb3ffe4e2802f1d128a5aeba606dfdc3731f1e))
</details>

<details><summary>farrier: 9.0.0</summary>

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/farrier-v8.1.0...farrier-v9.0.0) (2027-01-02)


###   BREAKING CHANGES

* **farrier:** `farrier checks` prints one command per line with no budget, and a `budget` key is ignored.

### Features

* **base-library:** add bottleneck resolution to pursue-goal ([90bc67a](https://github.com/GabrielCpp/stablemate/commit/90bc67ab17920136458ac50b36eb6ffffdd9812d))
* **base-library:** add drive-plan skill for single-agent plan execution ([3b71793](https://github.com/GabrielCpp/stablemate/commit/3b71793e59b5630781162873943f890b1e18f6af))
* **base-library:** add perf-tune method skill ([b5a2fed](https://github.com/GabrielCpp/stablemate/commit/b5a2fed51d2cd212df812228eeed8b1b088ff545))
* **base-library:** audit a service book with a skill a subagent loads ([3f44850](https://github.com/GabrielCpp/stablemate/commit/3f44850e9d1e734b2ff1cd145ae713b3d018160c))
* **base-library:** start pursue-goal bets from known practice ([7027b70](https://github.com/GabrielCpp/stablemate/commit/7027b7039ad3f9623870e90557d73ffa10a11b9c))
* **core:** add attendant profile field to home schema ([2de7d35](https://github.com/GabrielCpp/stablemate/commit/2de7d356c8a09acbed411caa47eb4125e344a126))
* **core:** bind repositories to products and track epics ([9a69924](https://github.com/GabrielCpp/stablemate/commit/9a6992437c4563e859e0304d46eeb65568f3b693))
* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **farrier:** run every check at once over finished work ([dc75cb9](https://github.com/GabrielCpp/stablemate/commit/dc75cb9419f3176777204605e1dbe83337259eff))
* **farrier:** support glob patterns in commit-lint allowlist ([332ca50](https://github.com/GabrielCpp/stablemate/commit/332ca50874001eb3ac215b6821c51fa71cab8735))
* **ostler:** check a book before its code is built ([c6dcf26](https://github.com/GabrielCpp/stablemate/commit/c6dcf2626b7bbc086494882720137f1475a2c611))
* **ostler:** hold what a counted call asks in its query ([027b019](https://github.com/GabrielCpp/stablemate/commit/027b019465b8b8d6d91740c4e53bc51f1483ee8c))
* **ostler:** let a journey step name the case it expects ([353ee29](https://github.com/GabrielCpp/stablemate/commit/353ee295005dd0de779cdd79aad3fe9f9d6a793d))
* **ostler:** let an act press a heading that opens for editing ([d461bad](https://github.com/GabrielCpp/stablemate/commit/d461bad841eb3edbb64834ef1b2ca3cfa4e1f25b))
* **ostler:** play the redirects a page makes and a dropped file ([3986335](https://github.com/GabrielCpp/stablemate/commit/398633561385920627b78b2359aa32e1aecd2be6))
* **ostler:** read a desktop app's files for secrets and its shared ids ([1b6b74c](https://github.com/GabrielCpp/stablemate/commit/1b6b74c18012c9a0671d3fbf86f83b9773dea876))
* **ostler:** read a saved workbook and compare two saved files ([35c13c0](https://github.com/GabrielCpp/stablemate/commit/35c13c0e7ed5c0d996515b4cb303d99f4b685cc8))
* **ostler:** read the records a page keeps in the browser ([9d7b59e](https://github.com/GabrielCpp/stablemate/commit/9d7b59edd9d9b3e6ab2a75791264ed0c5ea99032))
* **ostler:** read what a desktop control says beside its name ([1a2d016](https://github.com/GabrielCpp/stablemate/commit/1a2d01689fef1b8e473d05902ccaa3072c1089d6))
* **workflows:** state a tradeoff instead of a far-fetched case ([6ee3757](https://github.com/GabrielCpp/stablemate/commit/6ee375705a7f5e1f931525aa3a451be7e9265a03))


### Bug Fixes

* **base-library:** install the book skill's stack page ([d5105d0](https://github.com/GabrielCpp/stablemate/commit/d5105d020621feb2c986460b59c0241d5ed69e7d))
* **base-library:** let no page written during the work approve a case ([82c2380](https://github.com/GabrielCpp/stablemate/commit/82c2380714e54030dc873959a732b581933cd5fd))
* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** initialize artifacts repo with main branch ([aa2833b](https://github.com/GabrielCpp/stablemate/commit/aa2833b3573f55478a60f2f1996a38b4ef5165f2))
* **farrier:** pass check paths as shell args to avoid E2BIG ([97d6f6f](https://github.com/GabrielCpp/stablemate/commit/97d6f6f945ae71032eb8c0618c4b8765f9c4b85b))
* **farrier:** refresh base_library vendored digest ([8bdb26d](https://github.com/GabrielCpp/stablemate/commit/8bdb26d92152fa8ee7836b8c79d9881210df5117))
* **farrier:** refresh base_library vendored digest ([a329640](https://github.com/GabrielCpp/stablemate/commit/a3296408eab8f803ddb2a30d2b8949194d723787))
* **farrier:** stamp the library that holds the last skill change ([3cfdc5d](https://github.com/GabrielCpp/stablemate/commit/3cfdc5d7792824f38c0fa6aecce696151afde043))
* **ostler:** count a call its service never answers ([eb71e39](https://github.com/GabrielCpp/stablemate/commit/eb71e3984a5398520a08991376a89e8a810801ef))
* **ostler:** hold an answer to a header the book says is absent ([61cec31](https://github.com/GabrielCpp/stablemate/commit/61cec315127ec6955f550f86e3d560f813d2b829))
* **ostler:** let a vendor's book state its address on the web ([c4fa26e](https://github.com/GabrielCpp/stablemate/commit/c4fa26edfc8154d42d98177dba0a98af45d07def))
* **ostler:** name a control that carries no accessibility id ([0f76de9](https://github.com/GabrielCpp/stablemate/commit/0f76de9288227e3b2c4f6a18ba367928ce1435f5))
* **ostler:** prove code that features share once ([4efe8f7](https://github.com/GabrielCpp/stablemate/commit/4efe8f7b38e53f442679c9eac35254cb8f6c6be5))
* **ostler:** rest the pointer on a plain text in a browser play ([b4e8853](https://github.com/GabrielCpp/stablemate/commit/b4e8853d0969e70022b0881fe423ab2078b880c0))
* **ostler:** say which program a stray command line started ([3f52b20](https://github.com/GabrielCpp/stablemate/commit/3f52b2019a519e5eb7526eda19617bbb8c8d6a83))
* **ostler:** tell the book which unknown words were typed ([cba1155](https://github.com/GabrielCpp/stablemate/commit/cba115540f83b7370a550ffbbd41833e0358b32a))
* **workflows:** ask who would meet a case before writing code for it ([c71f85f](https://github.com/GabrielCpp/stablemate/commit/c71f85fa99fe099938a2304e3f1cf01603c5aa2c))
* **workflows:** keep a rare wrong answer as debt, not another build ([3749e8d](https://github.com/GabrielCpp/stablemate/commit/3749e8d527d5181c605fc892072e2a9cea18a6ed))
* **workflows:** send a story back only for a loss a real user meets ([98400a5](https://github.com/GabrielCpp/stablemate/commit/98400a563b29de2536fdb95e70846b5ab9317a6f))
* **workflows:** send a story back only for losses of ordinary use ([9d52832](https://github.com/GabrielCpp/stablemate/commit/9d52832349789c849bab8e421ab09fbdbf528376))


### Code Refactoring

* **farrier:** reuse stablemate_core frontmatter and git runner ([c946f7f](https://github.com/GabrielCpp/stablemate/commit/c946f7fb5b7a63503abc04ceb85925a5c28036d6))
</details>

<details><summary>ostler: 8.2.0</summary>

## [8.2.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v8.1.0...ostler-v8.2.0) (2027-01-02)


### Features

* **base-library:** judge the copies and blobs of a whole change ([cecb020](https://github.com/GabrielCpp/stablemate/commit/cecb020b222f3f447abb7b03b6f6c7fb94bb5e9e))
* **core:** add attendant profile field to home schema ([2de7d35](https://github.com/GabrielCpp/stablemate/commit/2de7d356c8a09acbed411caa47eb4125e344a126))
* **core:** bind repositories to products and track epics ([9a69924](https://github.com/GabrielCpp/stablemate/commit/9a6992437c4563e859e0304d46eeb65568f3b693))
* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **ostler:** add hosted sign-in and gate-aware picking ([2df4f54](https://github.com/GabrielCpp/stablemate/commit/2df4f54c42489fb31b4ce764a6311120e9eaebd2))
* **ostler:** add Kotlin and Swift source analysis and reachability ([ec3c329](https://github.com/GabrielCpp/stablemate/commit/ec3c329a1a9da7fdfad30e87d01dc62a6db2deb4))
* **ostler:** add root-crawling milestone check-docs completeness gate ([b6d7150](https://github.com/GabrielCpp/stablemate/commit/b6d71501ac35ac84413568165eeb6e138f395315))
* **ostler:** add target milestones, check-split, impact, strict runs ([349afe3](https://github.com/GabrielCpp/stablemate/commit/349afe3bd84b3c32a452d8f2d6b620642926dd17))
* **ostler:** add target/systems milestone pillar and system parity ([90cb7d0](https://github.com/GabrielCpp/stablemate/commit/90cb7d027ecda15047588252e638a55237c37461))
* **ostler:** allow raising rules in examples, awkward check, and beside ([1c49c57](https://github.com/GabrielCpp/stablemate/commit/1c49c579c8daa48725d1006b6c2f6ee4f85bff73))
* **ostler:** answer every book command for a layered book ([8ad7c45](https://github.com/GabrielCpp/stablemate/commit/8ad7c4509ecc11834f5587b420af9156f7eec091))
* **ostler:** approve several milestones and mark technical ones ([7876688](https://github.com/GabrielCpp/stablemate/commit/787668848484a1bf49fcba94f05fd646f3b9a0b0))
* **ostler:** ask each book for the part its entries share ([87d4c9d](https://github.com/GabrielCpp/stablemate/commit/87d4c9da48efcd24d04f816bbd037ce9a1d783be))
* **ostler:** check a book before its code is built ([c6dcf26](https://github.com/GabrielCpp/stablemate/commit/c6dcf2626b7bbc086494882720137f1475a2c611))
* **ostler:** check a service book written in three layers ([165c335](https://github.com/GabrielCpp/stablemate/commit/165c335cc4ade713bf83d45dda966c8ec48f4ea8))
* **ostler:** click with keys held, and press a key during a drag ([9bb7652](https://github.com/GabrielCpp/stablemate/commit/9bb76521fd8336728a1862e22036b9ede55fa288))
* **ostler:** emit QA proof artifacts from servicebook runner ([95e9012](https://github.com/GabrielCpp/stablemate/commit/95e90124a964912d03ce8e8247d6c18b26fac10f))
* **ostler:** emit QaSession ledger and evidence from layered runner ([028452d](https://github.com/GabrielCpp/stablemate/commit/028452d6de2065942c6988e4f79ee872cfb30204))
* **ostler:** emit QaSession proof artifacts from journey runner ([320dd1b](https://github.com/GabrielCpp/stablemate/commit/320dd1be20beea90378e3727cf445cbc6cbdaa8a))
* **ostler:** explain what a page leads to and what calls chain ([2a519a4](https://github.com/GabrielCpp/stablemate/commit/2a519a46d22940a0b42d994f4a567899a5925d68))
* **ostler:** hold what a counted call asks in its query ([027b019](https://github.com/GabrielCpp/stablemate/commit/027b019465b8b8d6d91740c4e53bc51f1483ee8c))
* **ostler:** keep the look of each web page in its book ([4f33f62](https://github.com/GabrielCpp/stablemate/commit/4f33f62bc27892b3de458f4ae91280c00949ceca))
* **ostler:** let a journey step name the case it expects ([353ee29](https://github.com/GabrielCpp/stablemate/commit/353ee295005dd0de779cdd79aad3fe9f9d6a793d))
* **ostler:** let a part of one page keep its values and acts ([e1eb90a](https://github.com/GabrielCpp/stablemate/commit/e1eb90a29849951e0b210b542feaef25419417e6))
* **ostler:** let an act press a heading that opens for editing ([d461bad](https://github.com/GabrielCpp/stablemate/commit/d461bad841eb3edbb64834ef1b2ca3cfa4e1f25b))
* **ostler:** lift layered player CLI, body, Around.free, and Emit gaps ([0a0823a](https://github.com/GabrielCpp/stablemate/commit/0a0823afc857ff8608ff12e781f1693237657555))
* **ostler:** name the journeys that passed and mark what each uses ([24dda67](https://github.com/GabrielCpp/stablemate/commit/24dda67f88e91e1ea0a9684e6ef97fe1b4546488))
* **ostler:** play a book's pages in a real browser ([e2726d9](https://github.com/GabrielCpp/stablemate/commit/e2726d9832dfde87bd97d3e25d958973ac6774c2))
* **ostler:** play a file that an app adds lines to ([b35ad43](https://github.com/GabrielCpp/stablemate/commit/b35ad43839a059c1cfd39b92d18e804474184378))
* **ostler:** play a page while a dialog or a menu lies over it ([c0dd957](https://github.com/GabrielCpp/stablemate/commit/c0dd95777f5c63f5324dc5b6dc45f17d458fe01c))
* **ostler:** play a three-layer book on a running app ([6b2ebf6](https://github.com/GabrielCpp/stablemate/commit/6b2ebf60f08840d26983705b55c568aa70fa18c0))
* **ostler:** play the log, standard input and the app's own code ([9f491d5](https://github.com/GabrielCpp/stablemate/commit/9f491d5d92edb715dc3c1f55d4e422b670b82165))
* **ostler:** play the redirects a page makes and a dropped file ([3986335](https://github.com/GabrielCpp/stablemate/commit/398633561385920627b78b2359aa32e1aecd2be6))
* **ostler:** play the tabs, keys and part links of a book's page ([de57c95](https://github.com/GabrielCpp/stablemate/commit/de57c95a3087cdcd26213ca8e2d63402773268ad))
* **ostler:** read a desktop app's files for secrets and its shared ids ([1b6b74c](https://github.com/GabrielCpp/stablemate/commit/1b6b74c18012c9a0671d3fbf86f83b9773dea876))
* **ostler:** read a saved workbook and compare two saved files ([35c13c0](https://github.com/GabrielCpp/stablemate/commit/35c13c0e7ed5c0d996515b4cb303d99f4b685cc8))
* **ostler:** read the records a page keeps in the browser ([9d7b59e](https://github.com/GabrielCpp/stablemate/commit/9d7b59edd9d9b3e6ab2a75791264ed0c5ea99032))
* **ostler:** read what a desktop control says beside its name ([1a2d016](https://github.com/GabrielCpp/stablemate/commit/1a2d01689fef1b8e473d05902ccaa3072c1089d6))
* **ostler:** record video, trace, and screenshots in layered browser ([196732c](https://github.com/GabrielCpp/stablemate/commit/196732cc5120e1a41fe596e96444dd9a362d0dfa))
* **ostler:** refuse a book file longer than 400 lines ([d831bd5](https://github.com/GabrielCpp/stablemate/commit/d831bd57dccb2dfe59b1d8182f0bba925547f085))
* **ostler:** require captioned markdown links for manual use-case refs ([34f9b15](https://github.com/GabrielCpp/stablemate/commit/34f9b1547a7058fe71016f51e2b5c93f3c1e6ebd))
* **ostler:** say which story owns each gap between page and app ([6fff04d](https://github.com/GabrielCpp/stablemate/commit/6fff04d8827fabb1f4f82449786f0c3fc9a82332))
* **ostler:** search every page that states behaviour ([b36f2ac](https://github.com/GabrielCpp/stablemate/commit/b36f2ac69d49a5c491c38601532d3cead18e7511))
* **ostler:** stand in for the companies a book names ([660e9cd](https://github.com/GabrielCpp/stablemate/commit/660e9cdfd1c5b59fba5421a037dd7edb1494fd66))
* **ostler:** tell a story what other open stories deliver beside it ([53d1e35](https://github.com/GabrielCpp/stablemate/commit/53d1e353f88d0af257b06565572c70b9d7c6abd7))
* **ostler:** verify shape patterns, glossary, ceilings, and outcomes ([e6f4837](https://github.com/GabrielCpp/stablemate/commit/e6f48375290abd26436d4b4e04fc00dd5b8fa74c))
* **workflows:** play full affected surface for layered QA ([2cf9534](https://github.com/GabrielCpp/stablemate/commit/2cf95343fc5002990e67772bc96bc2b5bf0f9299))


### Bug Fixes

* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** initialize artifacts repo with main branch ([aa2833b](https://github.com/GabrielCpp/stablemate/commit/aa2833b3573f55478a60f2f1996a38b4ef5165f2))
* **ostler:** accept a dockerfile the stack renders into its copy ([f26e2e4](https://github.com/GabrielCpp/stablemate/commit/f26e2e4d2c6d0b194ed228020d96d4e404e2117c))
* **ostler:** ask no name for a call from outside the stack ([469aabf](https://github.com/GabrielCpp/stablemate/commit/469aabf6a4122c4819f07140ea6bd5a6b51af8e4))
* **ostler:** auto-boot emulator and reverse ports in servicebook phones ([a09c7e9](https://github.com/GabrielCpp/stablemate/commit/a09c7e9c2ff3729270142e62520717ab23cb4716))
* **ostler:** check typed list elements and repeat CLI list options ([ed4c157](https://github.com/GabrielCpp/stablemate/commit/ed4c1574a3d951d00e9097f4b2d83a202a90d190))
* **ostler:** close an outside tab that arrives late ([9cc9520](https://github.com/GabrielCpp/stablemate/commit/9cc9520b117bae78e52a89b79768d4c6d352a667))
* **ostler:** count a call its service never answers ([eb71e39](https://github.com/GabrielCpp/stablemate/commit/eb71e3984a5398520a08991376a89e8a810801ef))
* **ostler:** count a text a desktop app says just after the look ([78170b6](https://github.com/GabrielCpp/stablemate/commit/78170b68103fbb920836a8e0066a5922ebbb8fdd))
* **ostler:** count a text gone before the look with its own step ([bbd2d80](https://github.com/GabrielCpp/stablemate/commit/bbd2d807204a72385208c1188b06f66601a31616))
* **ostler:** default Entry.gives to None on fallback entries ([fbdb51f](https://github.com/GabrielCpp/stablemate/commit/fbdb51fcef09ce9de0ed522adb12e551135f6eea))
* **ostler:** defer open after PageSurface.finish ends recording ([16bc293](https://github.com/GabrielCpp/stablemate/commit/16bc2933d1fd863d7cd0d04302e8c5943ecd08c5))
* **ostler:** defer ostler.model import in path helpers ([0d25b37](https://github.com/GabrielCpp/stablemate/commit/0d25b37f8ca5a3a7212e869df7d40dea81617a5e))
* **ostler:** defer ostler.path imports in qa plan and session ([4fac39c](https://github.com/GabrielCpp/stablemate/commit/4fac39c5b7a4795e9b583a734a6a875107f52812))
* **ostler:** find a folded value a book looks up in a set ([37894ec](https://github.com/GabrielCpp/stablemate/commit/37894ece360b227f4ae2f7649da8a5e779c0d0c0))
* **ostler:** fix CLI option twice, starts=None, and list bounds ([ac42d23](https://github.com/GabrielCpp/stablemate/commit/ac42d23dc340dcb9a690a3d942a97ca1cc77ed29))
* **ostler:** fix Record variation, same-page nav, rollback, table text ([75b24e7](https://github.com/GabrielCpp/stablemate/commit/75b24e76265e53fa8d6275a640019078fa5d91af))
* **ostler:** give a desktop play a screen that holds wide windows ([7f36689](https://github.com/GabrielCpp/stablemate/commit/7f36689f674559fb10c01ece46ce63eb37cb6d19))
* **ostler:** give a page its full wait when the first look is slow ([52a3c2b](https://github.com/GabrielCpp/stablemate/commit/52a3c2b619603d8dfe2ac9f8da55bbc6fee556d7))
* **ostler:** give a phone app its port on a copy that runs without it ([ab35dd9](https://github.com/GabrielCpp/stablemate/commit/ab35dd99c1edfb1a5864d5e4d26691b512f115a4))
* **ostler:** give a stack copy the same ports each time it starts ([4b334dd](https://github.com/GabrielCpp/stablemate/commit/4b334dd11549471340bfa4350bb0aaf04a5c0a38))
* **ostler:** hand a core the value of a setting its entry takes ([af32b4d](https://github.com/GabrielCpp/stablemate/commit/af32b4dd45d03174db969072510e4c0480b23156))
* **ostler:** hand a service the address the caller wrote ([9b31c8f](https://github.com/GabrielCpp/stablemate/commit/9b31c8fd5be226b678594326b43f16acbd10b33e))
* **ostler:** hash upstream element AST instead of whole file ([47ea8e4](https://github.com/GabrielCpp/stablemate/commit/47ea8e4c7486563b586e36af772789536e64b0f9))
* **ostler:** hold a file written whole as the play goes on ([19eab90](https://github.com/GabrielCpp/stablemate/commit/19eab90c7d4e901feb6e9d6b38aa1e6e919ce7b4))
* **ostler:** hold a wait to the case its request expects ([abed1d2](https://github.com/GabrielCpp/stablemate/commit/abed1d2d199ac3da32ed15cb0c872950bb058e63))
* **ostler:** hold an answer to a header the book says is absent ([61cec31](https://github.com/GabrielCpp/stablemate/commit/61cec315127ec6955f550f86e3d560f813d2b829))
* **ostler:** honour stamps in book stale under --story and --since ([2779c75](https://github.com/GabrielCpp/stablemate/commit/2779c75117dcad146b6c86e35521dbb21f3b6390))
* **ostler:** judge a call whose answer shows more than itself ([51f15a7](https://github.com/GabrielCpp/stablemate/commit/51f15a7ed1a2d372dadfed3f008729d2af3990b2))
* **ostler:** judge a page's own call by all its request may be ([e80e8d4](https://github.com/GabrielCpp/stablemate/commit/e80e8d41c31067a9067020abfe9b637e29952c0c))
* **ostler:** judge a record that sits inside another record ([6f4a54b](https://github.com/GabrielCpp/stablemate/commit/6f4a54b82f7f0b0990cda949f5ce633eb82c7705))
* **ostler:** keep a copy's ports when its data is loaded again ([6f6b412](https://github.com/GabrielCpp/stablemate/commit/6f6b412baf7cda15674bfe9cfbced293febd05d4))
* **ostler:** keep a play going when the focused control goes away ([dcb2942](https://github.com/GabrielCpp/stablemate/commit/dcb294204a718ef6bea84e8f0c400acc1a73c258))
* **ostler:** keep a play's stand-in clock off the times the app drew ([0d80201](https://github.com/GabrielCpp/stablemate/commit/0d802011a0448b347061d48d2ab5d07a1e975e11))
* **ostler:** keep a record that stands inside a stored row ([0e233a8](https://github.com/GabrielCpp/stablemate/commit/0e233a8c0d68aecff82eda3a431db594b9844e18))
* **ostler:** keep Android video segments on empty trailing pull ([9776190](https://github.com/GabrielCpp/stablemate/commit/977619073a84643710f7990b8faf098d973f1617))
* **ostler:** keep largest video segment when ffmpeg is absent ([19941a1](https://github.com/GabrielCpp/stablemate/commit/19941a19795e8af3d0e54d8705f16c48114ecd2b))
* **ostler:** let a freed value differ when a layered book is played ([2e6e217](https://github.com/GabrielCpp/stablemate/commit/2e6e21785ebfa8aa8d9fbf33e9196b2445d10793))
* **ostler:** let a play know a kept value that is a list ([c5b5971](https://github.com/GabrielCpp/stablemate/commit/c5b5971a23807c26fb71db30a59e8cf8bb133571))
* **ostler:** let a vendor's book state its address on the web ([c4fa26e](https://github.com/GabrielCpp/stablemate/commit/c4fa26edfc8154d42d98177dba0a98af45d07def))
* **ostler:** let go of a large file over a page without a hang ([277b605](https://github.com/GabrielCpp/stablemate/commit/277b60511193220b1218d2e49d3c26e1c048741b))
* **ostler:** list each recorded journey video once in qa reports ([6069c38](https://github.com/GabrielCpp/stablemate/commit/6069c389c409784a1346a4fc6f1cc5d87dd96a5d))
* **ostler:** list only the cells the selection plays ([d87bbb7](https://github.com/GabrielCpp/stablemate/commit/d87bbb78c4a73437e32a3e3f16963c65d91bce87))
* **ostler:** match a gate to the start of an address only ([ee12781](https://github.com/GabrielCpp/stablemate/commit/ee1278112306878728515db46f8b5591d7449e80))
* **ostler:** match Compose Android buttons, textboxes, masked passwords ([457f445](https://github.com/GabrielCpp/stablemate/commit/457f4455182da6b54e412415e435df4837453f81))
* **ostler:** measure all that shapes a look ([916d2a5](https://github.com/GabrielCpp/stablemate/commit/916d2a52213a39a6b6b616710e18d19cfaad84cb))
* **ostler:** name a control that carries no accessibility id ([0f76de9](https://github.com/GabrielCpp/stablemate/commit/0f76de9288227e3b2c4f6a18ba367928ce1435f5))
* **ostler:** name the entry an address does not find ([153ea31](https://github.com/GabrielCpp/stablemate/commit/153ea3137df9617e9f516293761bc607280e65ed))
* **ostler:** name the parsed-file store in the index's shape rule ([32b5f14](https://github.com/GabrielCpp/stablemate/commit/32b5f141edd57021f9885d463fbeb1474310d93f))
* **ostler:** narrow Go interface arity, mocks, and TS class methods ([59128a1](https://github.com/GabrielCpp/stablemate/commit/59128a1a0f10551c3fd5b2ebbf2a4bb324ed6b6a))
* **ostler:** pace Android input text chunks to prevent dropped keys ([1aa9165](https://github.com/GabrielCpp/stablemate/commit/1aa91658fd8b3160ffaa82206c24f429ccd1f18a))
* **ostler:** pass stack runner into shell container helpers ([3e5c48e](https://github.com/GabrielCpp/stablemate/commit/3e5c48e2cfc32aaa3c566e02e4fd3a5a37ad7307))
* **ostler:** place a part a page tells by its text alone ([1555f6b](https://github.com/GabrielCpp/stablemate/commit/1555f6b1be407c0232932a29e42f690b451ba2c1))
* **ostler:** play a layered command on the ids the app holds ([f4fd5d2](https://github.com/GabrielCpp/stablemate/commit/f4fd5d25c047da0b74d72c6cfb94822c0f66499c))
* **ostler:** play a page part shown under joined conditions ([b1c4aad](https://github.com/GabrielCpp/stablemate/commit/b1c4aad8647601740f67fd7bf3043da75452b447))
* **ostler:** play the state a page's part keeps in its own file ([5fdc6b1](https://github.com/GabrielCpp/stablemate/commit/5fdc6b1e669808ab15fd1e5d522613d68be4db10))
* **ostler:** play whole bodies and tell inputs it cannot pick ([0a424ee](https://github.com/GabrielCpp/stablemate/commit/0a424ee10aadbf3d7bb7c6ed8c7da2235fd7d70c))
* **ostler:** preserve Field and States owner when reused across classes ([110216d](https://github.com/GabrielCpp/stablemate/commit/110216de11f778b5f6c3429927cb22515d885183))
* **ostler:** probe rules and bound rule fuzzing in beside ([54eb0d2](https://github.com/GabrielCpp/stablemate/commit/54eb0d208b34ba85894210e01792ea578720baea))
* **ostler:** prove code that features share once ([4efe8f7](https://github.com/GabrielCpp/stablemate/commit/4efe8f7b38e53f442679c9eac35254cb8f6c6be5))
* **ostler:** prove shared code by the least walked element ([ae7fb67](https://github.com/GabrielCpp/stablemate/commit/ae7fb67cd637ff4b0faa07090d65a693c03595ab))
* **ostler:** prune transient Android autofill and toolbar overlays ([c523110](https://github.com/GabrielCpp/stablemate/commit/c52311070154e70f938ec876d889bbdc703a931b))
* **ostler:** read a manual split into a folder of parts ([ae53768](https://github.com/GabrielCpp/stablemate/commit/ae537685b6666d355b1a55b648ffede85ff28c86))
* **ostler:** read a manual step broken into a sublist ([446417c](https://github.com/GabrielCpp/stablemate/commit/446417cf162011ab251fecd01af8ddfbe75014b0))
* **ostler:** read an option that offers no press as disabled ([26cd308](https://github.com/GabrielCpp/stablemate/commit/26cd30857e65b3084538c04c6dc5babf0c804adf))
* **ostler:** read no body from the answer to a HEAD request ([4a05d8b](https://github.com/GabrielCpp/stablemate/commit/4a05d8b61515a0512d9e82d738283afaa1d2befb))
* **ostler:** read the text an empty desktop box shows ([62f58f6](https://github.com/GabrielCpp/stablemate/commit/62f58f6841a687d5d0f1d869e72b91948062fd37))
* **ostler:** recognize KMP, Android, JVM and Swift test source paths ([767b095](https://github.com/GabrielCpp/stablemate/commit/767b0958c7844a5f00fccc7ed502507640eeaf5e))
* **ostler:** record mobile and desktop PNG/MP4 QA proofs ([d13da69](https://github.com/GabrielCpp/stablemate/commit/d13da693a45d4b4c5bc3ae74408e4d2ff427059f))
* **ostler:** refuse --env and cases on a layered book ([f3724a1](https://github.com/GabrielCpp/stablemate/commit/f3724a1928d91e32fc6b47b8b3ad1a60e16277c4))
* **ostler:** refuse a read of a missing file where the book refuses it ([7dd381f](https://github.com/GabrielCpp/stablemate/commit/7dd381f0e80d29ae6e023ab72ee3f5852a7bcda2))
* **ostler:** refuse a running stack that lacks a book's service ([4195db5](https://github.com/GabrielCpp/stablemate/commit/4195db5d2cc58ee06890cc28c1ee5517c459c8de))
* **ostler:** refuse a stack with a key nothing reads ([107199d](https://github.com/GabrielCpp/stablemate/commit/107199d0f484703aa9c2ea1aac250f11253e0505))
* **ostler:** reject optional input when check returns none ([c05d047](https://github.com/GabrielCpp/stablemate/commit/c05d047005e6a06a4e3ee843fc73830b0b3a28c6))
* **ostler:** remove unused Line import in layered changes ([74fb661](https://github.com/GabrielCpp/stablemate/commit/74fb661264b011d6179e02809b3d3ea0cd9e2a3d))
* **ostler:** report a picture opened where a book says a page is ([f55ce89](https://github.com/GabrielCpp/stablemate/commit/f55ce890103b675d885fef32eadecbb4ee383549))
* **ostler:** report gone pointers in story-scoped layered stale checks ([46f2f96](https://github.com/GabrielCpp/stablemate/commit/46f2f969a832fe28c173f8a10b3a944352e7d1d2))
* **ostler:** resolve basedpyright errors in browser play and tests ([9b03003](https://github.com/GabrielCpp/stablemate/commit/9b03003e7950d8cdfcc013567a5ac5e4b65ee37a))
* **ostler:** resolve Kotlin extensions, expect/actual, skip gradle.kts ([b6c4135](https://github.com/GabrielCpp/stablemate/commit/b6c4135831f298d1909ad10aeb81d3fcbe9983f3))
* **ostler:** rest the pointer on a plain text in a browser play ([b4e8853](https://github.com/GabrielCpp/stablemate/commit/b4e8853d0969e70022b0881fe423ab2078b880c0))
* **ostler:** run a program as its stack service starts it ([7ef3a56](https://github.com/GabrielCpp/stablemate/commit/7ef3a566a2a08c46b4a243773d8d80df340bb330))
* **ostler:** run seed jobs without a reused exec container ([36424a1](https://github.com/GabrielCpp/stablemate/commit/36424a1e57360d7a650501fcba3b1657c31cb63b))
* **ostler:** say in the verdict how much a play never tried ([eccdc4c](https://github.com/GabrielCpp/stablemate/commit/eccdc4cd1422be07e8ff13057b7571f4f041475a))
* **ostler:** say which program a stray command line started ([3f52b20](https://github.com/GabrielCpp/stablemate/commit/3f52b2019a519e5eb7526eda19617bbb8c8d6a83))
* **ostler:** say which rule is still busy on a value it allows ([48ffe91](https://github.com/GabrielCpp/stablemate/commit/48ffe9114b73e40d7e472ce0f9c11de6f4cfbf2c))
* **ostler:** scope layered play fillers to requested entries ([2a051f1](https://github.com/GabrielCpp/stablemate/commit/2a051f1bf7dc34f9eea530281707bc3d82413725))
* **ostler:** send no query field that a call leaves out ([bf73f60](https://github.com/GabrielCpp/stablemate/commit/bf73f60b6db128dcc322648c81b2d894527eac2d))
* **ostler:** skip anything-else in looks and expand list args ([18cd86b](https://github.com/GabrielCpp/stablemate/commit/18cd86be6ea52686bca51cb39f9c225bb1e6f478))
* **ostler:** skip layered and new-form books in eventmap ([2284fb3](https://github.com/GabrielCpp/stablemate/commit/2284fb379a793f701ed59a9087ec341a0afaaeb6))
* **ostler:** start book recordings after state reset ([b7884a8](https://github.com/GabrielCpp/stablemate/commit/b7884a8e80c4e57c9fb22900a2450f25335c398c))
* **ostler:** support iOS simulator screenshots and swipes in QA harness ([5338e54](https://github.com/GabrielCpp/stablemate/commit/5338e547a5c677c758e903979c43c0f462acfeca))
* **ostler:** take back the short epic and milestone ids it prints ([70abf14](https://github.com/GabrielCpp/stablemate/commit/70abf14d36cdaa6aa520965cebf3be78dfeb1997))
* **ostler:** tell a disabled option by the list that holds it ([d366ee4](https://github.com/GabrielCpp/stablemate/commit/d366ee40ab14c1ec9c551e22dff72fd8ee3d1071))
* **ostler:** tell a play that judged nothing from a red one ([5e82688](https://github.com/GabrielCpp/stablemate/commit/5e826885444af8ed65df886c7ae3b9b3255bee28))
* **ostler:** tell the book which unknown words were typed ([cba1155](https://github.com/GabrielCpp/stablemate/commit/cba115540f83b7370a550ffbbd41833e0358b32a))
* **ostler:** tell when a layered book is silent on a refused address ([5264589](https://github.com/GabrielCpp/stablemate/commit/52645897c34486012b10da54fdc8c93d2bbd7699))
* **ostler:** track deferred open across lang switch and resets ([cfb5672](https://github.com/GabrielCpp/stablemate/commit/cfb56729affc0b8aff13d14462553125b5220a41))
* **ostler:** try a hundred, not a thousand, as the large odd value ([63fd3e0](https://github.com/GabrielCpp/stablemate/commit/63fd3e02df9585563448418d0b72aece447b2888))
* **ostler:** use numeric cli starts and bound fresh ints in picker ([f8e6bb2](https://github.com/GabrielCpp/stablemate/commit/f8e6bb2480958457eb385d3104628080e74d3582))
* **ostler:** wait for a held call a page asks after a pause ([93495a3](https://github.com/GabrielCpp/stablemate/commit/93495a3fb89f4303463674f58b52f77abdcfd973))
* **ostler:** wait for IME hide in dismiss_keyboard to avoid double-back ([72dd73e](https://github.com/GabrielCpp/stablemate/commit/72dd73e7baaf0b83cf21a6fd9f210195cebfe49e))
* **ostler:** wait for the sign-in page behind a page that flashes ([7f44993](https://github.com/GabrielCpp/stablemate/commit/7f44993d062f2bc02836402b38e15ad7adfce33f))


### Performance Improvements

* **ostler:** answer many book questions from one process ([8f689f0](https://github.com/GabrielCpp/stablemate/commit/8f689f0c24b80fdfd70c32fff514073eb21a353c))
* **ostler:** count a layered book's names once when checking it ([32d32b8](https://github.com/GabrielCpp/stablemate/commit/32d32b8d6e4dd8f28927957dc10db481f2796ebf))
* **ostler:** hash each symbol once per book command ([5866c20](https://github.com/GabrielCpp/stablemate/commit/5866c201a75d7e70847de4c88817ee4a2cc4d7fd))
* **ostler:** keep parsed source files between book commands ([dcc6093](https://github.com/GabrielCpp/stablemate/commit/dcc60939b18b2eb614ff60f542a17e021e84b090))
* **ostler:** read back only what a change can touch ([5374785](https://github.com/GabrielCpp/stablemate/commit/5374785e339638b38937aa9d267c808d4d266b2e))
* **ostler:** reuse container via docker exec in Stack.run ([6e0dac5](https://github.com/GabrielCpp/stablemate/commit/6e0dac5bc75fbbd1ca0a5674c43acd5abc977e21))
* **ostler:** try odd values once per input of a book's outer rules ([b5d7247](https://github.com/GabrielCpp/stablemate/commit/b5d7247962a3ff0cd702f3be2ca2a61785bb4746))
* **ostler:** wait once for a control the book does not name ([c107d7e](https://github.com/GabrielCpp/stablemate/commit/c107d7ed4744e08d3428cd66ca60d7e35b8ad436))
* **ostler:** work out no call's cases when a play asks for none ([4a76d3e](https://github.com/GabrielCpp/stablemate/commit/4a76d3edb1f3410152d43ea0f30f3c350b884f0c))


### Code Refactoring

* **ostler:** end the search where a file passes no name on ([5cc8450](https://github.com/GabrielCpp/stablemate/commit/5cc845034084ea2c504a99b1e81fca6f94f97bb7))
* **ostler:** extract markdown link helpers from milestone_docs ([83e6ca9](https://github.com/GabrielCpp/stablemate/commit/83e6ca99d7b06d1f560ea82835555afc53edd224))
* **ostler:** extract qa recording helpers from report ([97509f1](https://github.com/GabrielCpp/stablemate/commit/97509f175dc6836c5109a4e8125958f91f25766b))
* **ostler:** keep the milestone commands inside their size limits ([3b4a119](https://github.com/GabrielCpp/stablemate/commit/3b4a1194981b7fe163c9283b603cba7edb52e03f))
* **ostler:** resolve trunk lint, type, and file-length checks ([e77ec6d](https://github.com/GabrielCpp/stablemate/commit/e77ec6d90518f6c42eb9a17a0aebf782cef685e1))
* **ostler:** reuse stablemate_core frontmatter and cli_errors ([1fb25d0](https://github.com/GabrielCpp/stablemate/commit/1fb25d0072dad2a1d208f6711b2a5c646dac046c))
</details>

<details><summary>groom: 2.5.0</summary>

## [2.5.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.4.0...groom-v2.5.0) (2027-01-02)


### Features

* **groom:** add DELETE /api/runs to clear persisted and live runs ([e71ecb7](https://github.com/GabrielCpp/stablemate/commit/e71ecb7749d3f07cc8fbbd70e41ac4eafe734bb1))
* **groom:** forward remote control requests over machine link ([3cb6a05](https://github.com/GabrielCpp/stablemate/commit/3cb6a055caa0e3a6be949bf33432956519e69847))
* **groom:** run a workflow on another machine and follow it here ([ca2098e](https://github.com/GabrielCpp/stablemate/commit/ca2098e7846fcbb8f41e8585aa80baf45cfb9eab))
* **groom:** support any agent harness and profile for attendants ([ad68150](https://github.com/GabrielCpp/stablemate/commit/ad68150c47608509b9c3142c87ba945bb08345cb))
* **groom:** sync dashboard navigation state with url query params ([a52b379](https://github.com/GabrielCpp/stablemate/commit/a52b3790819a88ddd5defa3b6cc7548152bdf8ab))
* **groom:** unfold a work item into its steps in the terminal ([4d34fb1](https://github.com/GabrielCpp/stablemate/commit/4d34fb157e58d5001f662c886ddcc5c15f178bd8))
* **groom:** unfold a work item into its steps on the run page ([c15c8fe](https://github.com/GabrielCpp/stablemate/commit/c15c8fe5fce8ba4e877b46d2b652a7a25fd3d9a5))


### Bug Fixes

* **groom:** allow turning off misconfigured attendant ([b6b7c38](https://github.com/GabrielCpp/stablemate/commit/b6b7c386855ba7351c80ce9304cfd9715cc2a1d9))
* **groom:** clear turn work cursor and pending beats on run reset ([f2a47f4](https://github.com/GabrielCpp/stablemate/commit/f2a47f4f9d799f04a8f7a8ba64304a6f75e9cabb))
* **groom:** deduplicate antigravity tokens and normalize model names ([9d806d9](https://github.com/GabrielCpp/stablemate/commit/9d806d90833f1c87a547e1a39a117b1905d410c4))
* **groom:** fix attendant recovery, start race, resume quoting, toggle ([6b0e817](https://github.com/GabrielCpp/stablemate/commit/6b0e817566f7c1875d11b3d62ea26a6ccc75a63d))
* **groom:** keep recovery pid and drop ghost claude session id ([9b9b13d](https://github.com/GabrielCpp/stablemate/commit/9b9b13da796c2213d39cbc38ceea6ed42b00c310))
* **groom:** keep the terminal up on a server that sends no item steps ([7362265](https://github.com/GabrielCpp/stablemate/commit/73622653785fea30d99c7a8eeb37268ddb84b356))
* **groom:** keep validate_attend_choice messages for non-strings ([8b8583b](https://github.com/GabrielCpp/stablemate/commit/8b8583bb15a1001e82a0a76c7c3d0a514536a4c5))
* **groom:** kill late attendant pid and ignore updates after stop ([532e526](https://github.com/GabrielCpp/stablemate/commit/532e5265763272a90f7a369f995a2e04ac64d69d))
* **groom:** open telemetry sink before spawning remote run ([b88074e](https://github.com/GabrielCpp/stablemate/commit/b88074e193fb3b088aa398851d83b32902f450d4))
* **groom:** reject non-string cli and profile in attend settings ([454365d](https://github.com/GabrielCpp/stablemate/commit/454365d55e442ceaaaba97986057d46c7894f732))
* **groom:** resolve trunk lint, type, and test-harness checks ([abbbb7e](https://github.com/GabrielCpp/stablemate/commit/abbbb7e93ea8de503a5dd93ba59dd3c3fcfda276))
* **groom:** show estimated cost in breakdown, models and fleet row ([818941b](https://github.com/GabrielCpp/stablemate/commit/818941b0969f24ea904c5b9ddff6bd1b812544a8))
* **groom:** show estimated cost per item without reported price ([3249541](https://github.com/GabrielCpp/stablemate/commit/324954145601e1a13e54fd1545b85a2f4eaf157d))
* **groom:** subscribe dashboard islands before first socket state ([e176382](https://github.com/GabrielCpp/stablemate/commit/e176382f9b4deb10b60f503067ab5bbe0da6b75c))
* **groom:** tell a search that broke from one that found nothing ([db6e407](https://github.com/GabrielCpp/stablemate/commit/db6e407fd0503769ac5a39daa4e3d3c64333ff59))
* **groom:** use agy resume binary and lowercase attend cli ([cc7c53a](https://github.com/GabrielCpp/stablemate/commit/cc7c53aee5a9acb1d86a3c43b843aa059484d9f1))
* **groom:** use antigravity token deltas in breakdown queries ([4d40a8d](https://github.com/GabrielCpp/stablemate/commit/4d40a8ddecf0423511b40c897e22306fb45429c6))
* **groom:** write only mode and last_mode when turning attendant off ([0a11d86](https://github.com/GabrielCpp/stablemate/commit/0a11d862d432663f774e120a92c5ecb83ec4cf37))
* **workhorse:** answer and act on a control request at any moment ([03a60c1](https://github.com/GabrielCpp/stablemate/commit/03a60c1b70aa521d71ec829fb067c95a36c2df9e))


### Code Refactoring

* **groom:** extract shared attend ledger and settings helpers ([de7b79a](https://github.com/GabrielCpp/stablemate/commit/de7b79a81d1836d16b36b4c1b6a9dbd3edecea2d))
</details>

<details><summary>saddlebag: 5.1.0</summary>

## [5.1.0](https://github.com/GabrielCpp/stablemate/compare/saddlebag-v5.0.0...saddlebag-v5.1.0) (2027-01-02)


### Features

* **core:** add attendant profile field to home schema ([2de7d35](https://github.com/GabrielCpp/stablemate/commit/2de7d356c8a09acbed411caa47eb4125e344a126))
* **core:** bind repositories to products and track epics ([9a69924](https://github.com/GabrielCpp/stablemate/commit/9a6992437c4563e859e0304d46eeb65568f3b693))
* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **saddlebag:** self-manage SSH keys with in-memory vault ([5ef237e](https://github.com/GabrielCpp/stablemate/commit/5ef237e58c2154d18fa41b4d0e3e8103a3c2d438))
* **saddlebag:** serve kept SSH keys to ssh from the keyring or Vault ([ffa85b9](https://github.com/GabrielCpp/stablemate/commit/ffa85b9a9aacd0415ef52fce318047186a242db2))
* **saddlebag:** set up a device to log in with the kept SSH key ([7ab5d8c](https://github.com/GabrielCpp/stablemate/commit/7ab5d8c6e8ace427dd03a3badea1df0b95439cc1))


### Bug Fixes

* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** initialize artifacts repo with main branch ([aa2833b](https://github.com/GabrielCpp/stablemate/commit/aa2833b3573f55478a60f2f1996a38b4ef5165f2))
* **saddlebag:** finish every device change that was cut short ([8440ff3](https://github.com/GabrielCpp/stablemate/commit/8440ff3788ee1828d14fcb5de38ec2b5c9fa722e))
* **saddlebag:** handle Windows OpenSSH pipes, keyscan, and config ACLs ([4672ca6](https://github.com/GabrielCpp/stablemate/commit/4672ca616bcedcf37a4d9f5790cc22b53845a74d))
* **saddlebag:** have doctor name an SSH key the keyring lost ([60c514f](https://github.com/GabrielCpp/stablemate/commit/60c514f1e9bc479501b6d8fe0b39f92aac02b141))
* **saddlebag:** keep the newest word on each device ([8df519a](https://github.com/GabrielCpp/stablemate/commit/8df519a9ebe9978f1e92f68ff8c6124ff8327ca3))
* **saddlebag:** renew a vault token before what is left of it ends ([b22b245](https://github.com/GabrielCpp/stablemate/commit/b22b245e8177d8a5ab5023d5f582470a315f4d5d))


### Code Refactoring

* **saddlebag:** reuse stablemate_core cli_errors runner ([4b47c43](https://github.com/GabrielCpp/stablemate/commit/4b47c430a573963f789d2672d05b497d4b65b25a))
</details>

---
This PR was generated with [Release Please](https://github.com/googleapis/release-please). See [documentation](https://github.com/googleapis/release-please#release-please).