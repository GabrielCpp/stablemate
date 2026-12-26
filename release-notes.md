:robot: I have created a release *beep* *boop*
---


<details><summary>workhorse-agent: 8.2.0</summary>

## [8.2.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v8.1.0...workhorse-agent-v8.2.0) (2026-12-26)


### Features

* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **workhorse:** draw each if of a state as a choice between its steps ([1b4295b](https://github.com/GabrielCpp/stablemate/commit/1b4295b8e5f9ddc8af69adafa51e126292aac2c9))
* **workhorse:** promote churn_detector into pyflow ([f78ccd4](https://github.com/GabrielCpp/stablemate/commit/f78ccd49f314e3e17a96a4917aa68ee9685d84a0))
* **workhorse:** show in a diagram which session each turn uses ([62c6655](https://github.com/GabrielCpp/stablemate/commit/62c6655b4cd7f9bbd470572f3c78cd95118aef7a))


### Bug Fixes

* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** keep a member's own folder in a run's worktree ([b79b022](https://github.com/GabrielCpp/stablemate/commit/b79b022af6953653920602e5f8a5bd7fd5ed534b))
* **workhorse:** answer a dry run's list with an empty list ([c2ee114](https://github.com/GabrielCpp/stablemate/commit/c2ee11483b8ea25865d64fc325ffc67d41394b5d))
* **workhorse:** answer and act on a control request at any moment ([03a60c1](https://github.com/GabrielCpp/stablemate/commit/03a60c1b70aa521d71ec829fb067c95a36c2df9e))
* **workhorse:** draw the steps a state runs through a shared function ([3a08c0b](https://github.com/GabrielCpp/stablemate/commit/3a08c0b36c708d421b0918739bf1751963edb672))
* **workhorse:** export log lines on an install with the newest SDK ([ef3e966](https://github.com/GabrielCpp/stablemate/commit/ef3e9667866ad5a106d0bfb04c05014143a8b7b1))
* **workhorse:** look at a checkout without taking its index lock ([d5f8c54](https://github.com/GabrielCpp/stablemate/commit/d5f8c54390223494b935751d0e7a31ab85595d7c))
* **workhorse:** say on the diagram why a churn gate is taken ([6f84c03](https://github.com/GabrielCpp/stablemate/commit/6f84c03859f8301ca50b4c77e783c4e5282f6d74))


### Code Refactoring

* **workhorse:** expose NullTelemetry and OtelTelemetry ([60e3a93](https://github.com/GabrielCpp/stablemate/commit/60e3a9320f7404d22994ef95f31be9b3e5c3251e))
* **workhorse:** rename WorkListStore and consolidate branching ([00bd95b](https://github.com/GabrielCpp/stablemate/commit/00bd95b0101ec1f9a51e5dd212bf17d4df395e14))
</details>

<details><summary>workhorse-workflows: 6.0.0</summary>

## [6.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-workflows-v5.3.0...workhorse-workflows-v6.0.0) (2026-12-26)


###   BREAKING CHANGES

* **workflows:** the okf-book workflow has one flow. Runs that named python_book or catch_up name no flow and pass the services to keep.
* **workflows:** a run stopped in the old qa or review state cannot resume on this version. Start the story again.
* **workflows:** the prompt overrides dev-implement, dev-repair, dev-fix and dev-redesign are replaced by dev-build.

### Features

* **workflows:** add rule-of-two split and glossary check to author ([b71e540](https://github.com/GabrielCpp/stablemate/commit/b71e540e630e6d2ba83916314c19bb013e7dd784))
* **workflows:** audit a green book against the app's code ([45993e9](https://github.com/GabrielCpp/stablemate/commit/45993e99cca2ad97ac77abc860c4088ffbe2420c))
* **workflows:** author names what each story delivers ([6e3b362](https://github.com/GabrielCpp/stablemate/commit/6e3b3621b24058a40a897cae489ef7a9e41591c5))
* **workflows:** bring up every stack a story's services need ([10b6ff2](https://github.com/GabrielCpp/stablemate/commit/10b6ff2eb639f68a95ff12c91756cae1e4b01ae8))
* **workflows:** build a story from every case it must hold ([abdaec4](https://github.com/GabrielCpp/stablemate/commit/abdaec4260b0fea617c9ed21ccbebe076df8872f))
* **workflows:** build one named milestone per coder run ([113a8d8](https://github.com/GabrielCpp/stablemate/commit/113a8d8880d62c71c5404401613d6b2dbcb1271f))
* **workflows:** check a story once with one fresh checker ([2792360](https://github.com/GabrielCpp/stablemate/commit/2792360749f8e5ddde8816c96658c1a7722c0043))
* **workflows:** coder builds and judges only what a story delivers ([2bbe378](https://github.com/GabrielCpp/stablemate/commit/2bbe37837d0dd02748ce9d3099ee49241f48dd81))
* **workflows:** have the code no play ran read as an area of its own ([12d8567](https://github.com/GabrielCpp/stablemate/commit/12d8567c6233fda18b7b59754d451611c8dfed4c))
* **workflows:** inject shape contracts into coder dev and review ([5076785](https://github.com/GabrielCpp/stablemate/commit/507678559b3791f683bcffc23757b0b2a00555a4))
* **workflows:** keep a book only when no hole is left ([02e4c59](https://github.com/GabrielCpp/stablemate/commit/02e4c592df977058b7ceafa5988d09b1ea2fbed9))
* **workflows:** keep one session owning a book from start to commit ([bcf5d6a](https://github.com/GabrielCpp/stablemate/commit/bcf5d6a20202c6b0d56612a7d8d3f3fa31fb3c9c))
* **workflows:** keep service books with one agent ([1654bde](https://github.com/GabrielCpp/stablemate/commit/1654bde39c62716a1542b56cde8593412d3736ea))
* **workflows:** keep the book's writer out of the tool's own source ([bbbe101](https://github.com/GabrielCpp/stablemate/commit/bbbe10149e7ff45b7e0f0f36867d1a39c1e1649c))
* **workflows:** let a book's decision answer the audit ([5bd6a27](https://github.com/GabrielCpp/stablemate/commit/5bd6a27d6f56ddf4b7df309df1d5a102905f6bee))
* **workflows:** let a person start a review alone ([7150471](https://github.com/GabrielCpp/stablemate/commit/71504719a6fe7c025e25af7e3d3955fa72dd20e4))
* **workflows:** make the review of a story its own subflow ([c499226](https://github.com/GabrielCpp/stablemate/commit/c4992267ccc8e715dbb3542fdbddd264745b5e42))
* **workflows:** order the causes of debt by what comes next ([acf7e45](https://github.com/GabrielCpp/stablemate/commit/acf7e457b1d297186947e06c2e570c999a7c4cd3))
* **workflows:** prove a finished branch on what landed meanwhile ([495dfa3](https://github.com/GabrielCpp/stablemate/commit/495dfa33114c1dafcee9843ae28e2ff21e8fcd0a))
* **workflows:** prove a story by one happy path in QA ([e07e16c](https://github.com/GabrielCpp/stablemate/commit/e07e16c19e02f0d985a08b317ddd2266494c758e))
* **workflows:** reason a returned build down to its cause ([9a30925](https://github.com/GabrielCpp/stablemate/commit/9a30925b5984d0fa4702524d6556be548e2f9a9f))
* **workflows:** run a repository's checks once after the build ([bd664b2](https://github.com/GabrielCpp/stablemate/commit/bd664b2474733c5c9548b44d5a41c5bc742c6a9d))
* **workflows:** say which review comments were kept ([d24a7cc](https://github.com/GabrielCpp/stablemate/commit/d24a7cc4fe44bf0b31c988c4acbae18a1399d67f))
* **workflows:** stamp a layered book and keep its shared stack ([1f733bf](https://github.com/GabrielCpp/stablemate/commit/1f733bff675233dcc8e7684c58a1f65a8e6cd8e3))
* **workflows:** state a tradeoff instead of a far-fetched case ([6ee3757](https://github.com/GabrielCpp/stablemate/commit/6ee375705a7f5e1f931525aa3a451be7e9265a03))
* **workflows:** tell the operator when two rules contradict ([d14dabf](https://github.com/GabrielCpp/stablemate/commit/d14dabf8900b7c835fec78195ea2967eae83e30b))
* **workflows:** write and play the entries of a three-layer book ([5031f33](https://github.com/GabrielCpp/stablemate/commit/5031f3396f552608cfd48ec2ed63a1b8cae193e0))


### Bug Fixes

* **workflows:** ask for unread claims before the play, not after it ([b0ceb4d](https://github.com/GabrielCpp/stablemate/commit/b0ceb4dc9e37fec3ae8acf15cafb97e56aaffa20))
* **workflows:** ask who would meet a case before writing code for it ([c71f85f](https://github.com/GabrielCpp/stablemate/commit/c71f85fa99fe099938a2304e3f1cf01603c5aa2c))
* **workflows:** catch a file a QA turn left before the next play ([33f1cc5](https://github.com/GabrielCpp/stablemate/commit/33f1cc547a9cee313eff5526e4752aec1af477a4))
* **workflows:** check a specified book without the code it asks for ([c0673cf](https://github.com/GabrielCpp/stablemate/commit/c0673cf6eca24701df7f5983c35b3b2793eaa678))
* **workflows:** check every book before any of them is played ([d471b74](https://github.com/GabrielCpp/stablemate/commit/d471b74a084fca177ca17ecab715cf4f1803ea19))
* **workflows:** count a state's entry only once the state returns ([d2edbb6](https://github.com/GabrielCpp/stablemate/commit/d2edbb631a63aa199e28a55793312413746414b7))
* **workflows:** draw where a red check goes, and redraw the diagrams ([ae7c36a](https://github.com/GabrielCpp/stablemate/commit/ae7c36ade9dd4ef762c331b66927c08d3921bfed))
* **workflows:** file a race the story did not make instead of chasing it ([01413cc](https://github.com/GabrielCpp/stablemate/commit/01413cc3cc00a6a2449f80d3938b692ec2986772))
* **workflows:** find the book of a service named with a hyphen ([d079987](https://github.com/GabrielCpp/stablemate/commit/d07998716c577a2c408c01beea90a2d8ac308722))
* **workflows:** fold a story from its own commits after a rebase ([4f21638](https://github.com/GabrielCpp/stablemate/commit/4f21638d14ad53bcf78f748a5c4519a462c896a2))
* **workflows:** give QA the book mistakes the build found ([e4d10b5](https://github.com/GabrielCpp/stablemate/commit/e4d10b58c2c9fe8fa171f3cee83011b9209edf3c))
* **workflows:** hand a book mistake to QA instead of blocking the build ([da6578a](https://github.com/GabrielCpp/stablemate/commit/da6578a4a1b63f72772944c81c822fa7edf1d1fa))
* **workflows:** hand a build the operator's answer, not the whole gate ([2bfbd69](https://github.com/GabrielCpp/stablemate/commit/2bfbd6926d8529fc3947fae0d538ad00235f3306))
* **workflows:** hand a later reader only the decisions that changed ([510ec34](https://github.com/GabrielCpp/stablemate/commit/510ec34036f1d651b9219d9733b7b57af403d949))
* **workflows:** hand each service the plan of its own book ([2607b8d](https://github.com/GabrielCpp/stablemate/commit/2607b8da9e0503e737106d9a86da81cfbb7418d4))
* **workflows:** hand the first reader the decisions a story wrote ([fb6ba45](https://github.com/GabrielCpp/stablemate/commit/fb6ba45158bc14572d3e7f7f9fbf64158fcb1b08))
* **workflows:** hand the last red plays to a returning book turn ([878ccb1](https://github.com/GabrielCpp/stablemate/commit/878ccb149c1e317f5bb5dbe9abdb0b48c8f795bf))
* **workflows:** hold every copy a turn starts for the life of the run ([92234c8](https://github.com/GabrielCpp/stablemate/commit/92234c843c8f4e39c962a24ab548b1fcf4945d69))
* **workflows:** hold the checker's tests, not the files around them ([8668ac9](https://github.com/GabrielCpp/stablemate/commit/8668ac96f31bae435487643d735be6f528ac9c70))
* **workflows:** install the agent files in every code worktree ([c4280b3](https://github.com/GabrielCpp/stablemate/commit/c4280b314db25c2d52a08323223e053d13dfce2d))
* **workflows:** judge a far-fetched input by one bar in build and review ([b41a50d](https://github.com/GabrielCpp/stablemate/commit/b41a50dedf30adba291c70eebe8e7970c449d677))
* **workflows:** keep a gap a later story owns out of the repair loop ([7353c8b](https://github.com/GabrielCpp/stablemate/commit/7353c8b599629377b4d768b734e0731d824c28f6))
* **workflows:** keep a rare wrong answer as debt, not another build ([3749e8d](https://github.com/GabrielCpp/stablemate/commit/3749e8d527d5181c605fc892072e2a9cea18a6ed))
* **workflows:** keep an operator's answer in the run's folder ([71f8618](https://github.com/GabrielCpp/stablemate/commit/71f8618a6a7477afe4361ab1169f7e3c4ba0a96f))
* **workflows:** keep test orders out of an operator answer ([6ed16b6](https://github.com/GabrielCpp/stablemate/commit/6ed16b680382582177d6d8e9e0a20add7a0deb34))
* **workflows:** keep the agent files' setup out of what is reviewed ([d0ec177](https://github.com/GabrielCpp/stablemate/commit/d0ec17769bf069147dc03278277fab07c7428a45))
* **workflows:** keep the play listing out of the code checkout ([d2ba042](https://github.com/GabrielCpp/stablemate/commit/d2ba042a3dfce19d906d2881660330989d683998))
* **workflows:** keep why a book play was refused in the base play ([774931f](https://github.com/GabrielCpp/stablemate/commit/774931fcb9dd3c836406dc406e80712c2a7d086e))
* **workflows:** leave a book's stack in place when the book moves ([005edbc](https://github.com/GabrielCpp/stablemate/commit/005edbc2488fe903f7d50aa595f99a00607172a3))
* **workflows:** leave farrier's files out of what the review reads ([bb27f33](https://github.com/GabrielCpp/stablemate/commit/bb27f33ca95cead0e84c5b616a090a82474b6d39))
* **workflows:** leave the agent files' commit out of a story's work ([1f1df71](https://github.com/GabrielCpp/stablemate/commit/1f1df7163ba1a0ab3f7427fdc32dc41d177a1999))
* **workflows:** let a coder turn's command run as long as it needs ([6d11033](https://github.com/GabrielCpp/stablemate/commit/6d11033004012871bf050779f4da032b6671266f))
* **workflows:** let a resume read a story corrected after a refusal ([1d3b22d](https://github.com/GabrielCpp/stablemate/commit/1d3b22d9cc28adab19fed5712f9ab20126c8bd2e))
* **workflows:** let a story's claims point at unbuilt code ([0d2e3cc](https://github.com/GabrielCpp/stablemate/commit/0d2e3cc05db664c3fa2722b8ae147cef68028944))
* **workflows:** let no story approve the rules it is judged by ([e1ce4c1](https://github.com/GabrielCpp/stablemate/commit/e1ce4c10c0717271c570b3def65a2d35c1941d84))
* **workflows:** let qa repair a step its book had wrong from the start ([f366cc6](https://github.com/GabrielCpp/stablemate/commit/f366cc67b2eee33fbd83b0a7a85825f97d803cd2))
* **workflows:** let review block only on a failing test ([ec0e59c](https://github.com/GabrielCpp/stablemate/commit/ec0e59c3ef899a6402d13485da811a892a845ca0))
* **workflows:** let the builder add a test between the checker's ([25ebaa2](https://github.com/GabrielCpp/stablemate/commit/25ebaa201796eb09b31ac62d37ff43438df37ce6))
* **workflows:** let the builder correct its own story's decision page ([a775139](https://github.com/GabrielCpp/stablemate/commit/a775139850153dfdec30b134c6d42b444d086a1b))
* **workflows:** let the resolver settle a changed test of the checker ([ccae00e](https://github.com/GabrielCpp/stablemate/commit/ccae00ed3e6e851d7f767952036305f5ff627d6b))
* **workflows:** list every case in the question a stuck story asks ([955db8d](https://github.com/GabrielCpp/stablemate/commit/955db8d925376ff502ddaafb627434371a3856b9))
* **workflows:** list the book files a specify turn committed itself ([57271b7](https://github.com/GabrielCpp/stablemate/commit/57271b75c0d45f30f6d206e6ac8450fa92a6fe0f))
* **workflows:** make a case only of a finding whose input a source rules ([144a0b7](https://github.com/GabrielCpp/stablemate/commit/144a0b786686deb549b1dae625a74768d94939d5))
* **workflows:** name each repo of the workspace in the builder's brief ([556c264](https://github.com/GabrielCpp/stablemate/commit/556c264e88a53023d8fb943d1fc76d2a005e8d28))
* **workflows:** name the comments file when a review ends ([13ae75f](https://github.com/GabrielCpp/stablemate/commit/13ae75f3c9f4960d7e0ed2f0de9abef1bc762064))
* **workflows:** name the one stack of a repository to a nested book ([38452dd](https://github.com/GabrielCpp/stablemate/commit/38452dd9311c2aa8ea27a82c7d74234718df0e1e))
* **workflows:** name the story when specify and build read its services ([6c00dfa](https://github.com/GabrielCpp/stablemate/commit/6c00dfa4a35e38735a70474ce459ede098082cec))
* **workflows:** order an answered task once, not on every repair ([9b9ec4a](https://github.com/GabrielCpp/stablemate/commit/9b9ec4a3ab42a8e761dce9880cefa34d5c47b470))
* **workflows:** owe a calling book's play that ended without a verdict ([29fe717](https://github.com/GabrielCpp/stablemate/commit/29fe71785b4802ae9f23bbcf3a13b19f296315b8))
* **workflows:** owe no play when the base gained only planning ([642081c](https://github.com/GabrielCpp/stablemate/commit/642081c31d90191743e71c061958706899892e49))
* **workflows:** play a three-layer book's selected calls once ([06946eb](https://github.com/GabrielCpp/stablemate/commit/06946eb7eff5bf1eaa1f2d1b5ed5ff57acdb5f2f))
* **workflows:** play each journey the QA pass wrote or edited ([c43cf65](https://github.com/GabrielCpp/stablemate/commit/c43cf6564d004b39122ed39a57cd51d132c77e5a))
* **workflows:** play the cells of a story's decisions in its base play ([83f4da7](https://github.com/GabrielCpp/stablemate/commit/83f4da7d513f7aff2ef4e0f6ccd6a388901f6ad4))
* **workflows:** read a blank service type from the repo's own list ([784f0c2](https://github.com/GabrielCpp/stablemate/commit/784f0c26c51a146fa39f39a8b5cee48051041076))
* **workflows:** read every build of a story, from the last reading on ([e2e1bb3](https://github.com/GabrielCpp/stablemate/commit/e2e1bb38590990d96b8c60ffeda31e7c014db50a))
* **workflows:** refuse a book commit that leaves an ignored page out ([f2c5271](https://github.com/GabrielCpp/stablemate/commit/f2c527108b15bee643d6efb6ec405e334256416a))
* **workflows:** refuse a book whose pictures the ignore file holds back ([68555d4](https://github.com/GabrielCpp/stablemate/commit/68555d4096ca71de282e97802117377c74aac453))
* **workflows:** reload the data before a story's second replay ([fb0cdb7](https://github.com/GabrielCpp/stablemate/commit/fb0cdb7f96e36a0f9846b49ca785f2e6487146bb))
* **workflows:** repair what the first review of a requeued story finds ([c284dc7](https://github.com/GabrielCpp/stablemate/commit/c284dc7d4ef52455dd4515945f7acc8ca3b42d90))
* **workflows:** replay the played cases after a qa refix ([01de9ac](https://github.com/GabrielCpp/stablemate/commit/01de9ac48648fbd9b5f7886cdf8f282ab8e5f9b5))
* **workflows:** review only the story's own commits on a shared branch ([7b18166](https://github.com/GabrielCpp/stablemate/commit/7b1816631eaa68e1359502c90bd1904ff1a35e19))
* **workflows:** say each hole and app bug a book run leaves behind ([28dadee](https://github.com/GabrielCpp/stablemate/commit/28dadeebc337006168c4686c2767d1df375cb5de))
* **workflows:** say on the diagram why each dev step is taken ([5d4e8ad](https://github.com/GabrielCpp/stablemate/commit/5d4e8ad6fd59bc4c8e6664aeb7cedd4429dae0aa))
* **workflows:** send a story back only for a loss a real user meets ([98400a5](https://github.com/GabrielCpp/stablemate/commit/98400a563b29de2536fdb95e70846b5ab9317a6f))
* **workflows:** send a story back only for losses of ordinary use ([9d52832](https://github.com/GabrielCpp/stablemate/commit/9d52832349789c849bab8e421ab09fbdbf528376))
* **workflows:** settle a fault of the play tool on the running service ([afbc379](https://github.com/GabrielCpp/stablemate/commit/afbc37957774cb1790c1f4edba72d9ae19beef49))
* **workflows:** start a story after the last commit of another story ([e6f484e](https://github.com/GabrielCpp/stablemate/commit/e6f484e78a49077f41a2977e58d700923ce50b4d))
* **workflows:** stop a story's own decision excusing its criterion ([d881543](https://github.com/GabrielCpp/stablemate/commit/d881543b9735aa591ec3ed0828e5da52e28be85f))
* **workflows:** stop asking the builder to plan the book as a service ([8c0fba5](https://github.com/GabrielCpp/stablemate/commit/8c0fba566a6b8b4437a774b2826b8d1e3d56840a))
* **workflows:** take the passed stamp off a story that goes back to dev ([8b9d88d](https://github.com/GabrielCpp/stablemate/commit/8b9d88d99f0abe16cbb2918961d0a9fe36dcba23))
* **workflows:** tell the builder a helper holds its turn ([8b860a2](https://github.com/GabrielCpp/stablemate/commit/8b860a219cc3da10f651d33f4ba7cd10481d76bd))
* **workflows:** tell the verifying turn where the approved pages are ([5ae29fc](https://github.com/GabrielCpp/stablemate/commit/5ae29fc14f101018c6ff07c964da639c44b6be36))


### Performance Improvements

* **workflows:** have the builder play the journeys it wrote ([b6aa7a6](https://github.com/GabrielCpp/stablemate/commit/b6aa7a68970e7b20fbedb43b9a7f73887c86da49))
* **workflows:** read a story's books in one process ([fc1a470](https://github.com/GabrielCpp/stablemate/commit/fc1a47025a659bebba8da907ae7eb766f88fcd11))
* **workflows:** replay only what a book repair can have changed ([63a5e54](https://github.com/GabrielCpp/stablemate/commit/63a5e5411b01a88719458465c28e12dbed585d85))
* **workflows:** return everything QA found red in one answer ([7262e84](https://github.com/GabrielCpp/stablemate/commit/7262e84dce726e7440ae206806e9c3f4fa22e1e0))
* **workflows:** run a story's checks once, after it is proven ([d9283dd](https://github.com/GabrielCpp/stablemate/commit/d9283dd24f449a844e51e20fe134cf2b6ea32e3c))
* **workflows:** send every failed check back to the build at once ([f5cc70e](https://github.com/GabrielCpp/stablemate/commit/f5cc70e09fae07e6ea80f40b7fcbac9f50b588b4))
* **workflows:** stop a coder turn's command after two minutes ([dab286d](https://github.com/GabrielCpp/stablemate/commit/dab286df37bcecfb5ddf1512a1e4573bffe80d01))


### Code Refactoring

* **workflows:** build a story in one turn ([ab59a45](https://github.com/GabrielCpp/stablemate/commit/ab59a45ab69ef1282c907f3156157f1caacb0044))
* **workflows:** hand the repair turn only what its prompt reads ([6b32b5e](https://github.com/GabrielCpp/stablemate/commit/6b32b5eb5bc58d9a75b58a5d81e9fb17ca4bb089))
* **workflows:** let each coder subflow commit its own files ([aa21a59](https://github.com/GabrielCpp/stablemate/commit/aa21a5976ba8f839c7c35491b6bf7fa2c7aad7cb))
* **workflows:** let farrier run the declared checks ([8aa3fbb](https://github.com/GabrielCpp/stablemate/commit/8aa3fbb1e4e678809ffe393a42c1bc0bc7d6e3ad))
* **workflows:** name the time limit and the proof after the design ([4c88518](https://github.com/GabrielCpp/stablemate/commit/4c88518294d753cf2dc8b0a6a8749556c3e1fc05))
* **workflows:** point coder book prompt at ostler skill ([c8897c9](https://github.com/GabrielCpp/stablemate/commit/c8897c994c4868ad9901cc8e447703a1e425a951))
* **workflows:** point okf-book at consolidated ostler skill ([06694c7](https://github.com/GabrielCpp/stablemate/commit/06694c70af23460111f2f827978f0581570529fa))
* **workflows:** point race and clone messages at testing skill ([18d5053](https://github.com/GabrielCpp/stablemate/commit/18d5053e3a203dacc6ef9113a73eb39f5afe8675))
* **workflows:** replace scattered manifest branching with registry ([c1465df](https://github.com/GabrielCpp/stablemate/commit/c1465df89b77e7d8be3e5cb3f96a8b134e250c45))
* **workflows:** use workhorse churn_detector ([bdead62](https://github.com/GabrielCpp/stablemate/commit/bdead62511b322f4f442cadef17fcb5c11877789))
</details>

<details><summary>farrier: 9.0.0</summary>

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/farrier-v8.1.0...farrier-v9.0.0) (2026-12-26)


###   BREAKING CHANGES

* **farrier:** `farrier checks` prints one command per line with no budget, and a `budget` key is ignored.

### Features

* **base-library:** audit a service book with a skill a subagent loads ([3f44850](https://github.com/GabrielCpp/stablemate/commit/3f44850e9d1e734b2ff1cd145ae713b3d018160c))
* **base-library:** say how to diagnose a run that spent its limit ([ea975e1](https://github.com/GabrielCpp/stablemate/commit/ea975e11d1b6cc0bc9002d96af44f952c16e5840))
* **base-library:** start pursue-goal bets from known practice ([7027b70](https://github.com/GabrielCpp/stablemate/commit/7027b7039ad3f9623870e90557d73ffa10a11b9c))
* **base-library:** teach the loop that holds every case at once ([f84d5f9](https://github.com/GabrielCpp/stablemate/commit/f84d5f9c826497da43418e14317c9814c351748b))
* **base-library:** tell book writers what a phone scenario can do ([43ce3fd](https://github.com/GabrielCpp/stablemate/commit/43ce3fd764aa3c3b0659c8bfc443882fe3f6af72))
* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **farrier:** run every check at once over finished work ([dc75cb9](https://github.com/GabrielCpp/stablemate/commit/dc75cb9419f3176777204605e1dbe83337259eff))
* **ostler:** check a book before its code is built ([c6dcf26](https://github.com/GabrielCpp/stablemate/commit/c6dcf2626b7bbc086494882720137f1475a2c611))
* **ostler:** count calls, judge contrast and lock the secret store ([1e91424](https://github.com/GabrielCpp/stablemate/commit/1e9142463f282615f780b1c8c68af4f968ccbba1))
* **ostler:** find a secret that an app or a service prints ([02f85cc](https://github.com/GabrielCpp/stablemate/commit/02f85ccbabd9ef96158959308436e531e32ffaff))
* **ostler:** hold what a call carried ([49d4299](https://github.com/GabrielCpp/stablemate/commit/49d429954cab163bdc98d38118527937ffb35153))
* **ostler:** hold what a counted call asks in its query ([027b019](https://github.com/GabrielCpp/stablemate/commit/027b019465b8b8d6d91740c4e53bc51f1483ee8c))
* **ostler:** let a journey step name the case it expects ([353ee29](https://github.com/GabrielCpp/stablemate/commit/353ee295005dd0de779cdd79aad3fe9f9d6a793d))
* **ostler:** let an act press a heading that opens for editing ([d461bad](https://github.com/GabrielCpp/stablemate/commit/d461bad841eb3edbb64834ef1b2ca3cfa4e1f25b))
* **ostler:** play the redirects a page makes and a dropped file ([3986335](https://github.com/GabrielCpp/stablemate/commit/398633561385920627b78b2359aa32e1aecd2be6))
* **ostler:** press a repeated control in the card a step names ([c5fb3fb](https://github.com/GabrielCpp/stablemate/commit/c5fb3fb7554b5eb4a7374e139c0a79ab6409fee3))
* **ostler:** read a desktop app's files for secrets and its shared ids ([1b6b74c](https://github.com/GabrielCpp/stablemate/commit/1b6b74c18012c9a0671d3fbf86f83b9773dea876))
* **ostler:** read a picture a program wrote from a folder entry ([11db724](https://github.com/GabrielCpp/stablemate/commit/11db7241b5051cf4b66427ce2c189dd5ef1144c9))
* **ostler:** read a saved workbook and compare two saved files ([35c13c0](https://github.com/GabrielCpp/stablemate/commit/35c13c0e7ed5c0d996515b4cb303d99f4b685cc8))
* **ostler:** read the records a page keeps in the browser ([9d7b59e](https://github.com/GabrielCpp/stablemate/commit/9d7b59edd9d9b3e6ab2a75791264ed0c5ea99032))
* **ostler:** read what a desktop control says beside its name ([1a2d016](https://github.com/GabrielCpp/stablemate/commit/1a2d01689fef1b8e473d05902ccaa3072c1089d6))
* **ostler:** scroll a desktop list to the row a step presses ([ee7f13a](https://github.com/GabrielCpp/stablemate/commit/ee7f13addfe4d343079df906f4d5b56f371453fa))
* **ostler:** sign a person in for a setting that carries their token ([1850881](https://github.com/GabrielCpp/stablemate/commit/1850881bad70d1a7fbd3b915f8a84f762e7aaa1b))
* **ostler:** state a page that waits and the words in a saved file ([d4a679a](https://github.com/GabrielCpp/stablemate/commit/d4a679aa12ba68417f0b0864a5dde568d97db68a))
* **ostler:** state a text an action raises again ([10ff72a](https://github.com/GabrielCpp/stablemate/commit/10ff72a865f03c3cfff3cce7e9fd70c9fe9098e3))
* **ostler:** state an answer that may give null ([fa40793](https://github.com/GabrielCpp/stablemate/commit/fa407935138918ca572e0ec264d6e13578349de5))
* **ostler:** state an answer whose keys are ids ([b9554c4](https://github.com/GabrielCpp/stablemate/commit/b9554c49a05f3543ad621bccbb9cfe2f3933a02a))
* **ostler:** stop a server another book describes ([9b7e183](https://github.com/GabrielCpp/stablemate/commit/9b7e183a7bfe45eea01d3a8f8e840a0e143812bf))
* **workflows:** state a tradeoff instead of a far-fetched case ([6ee3757](https://github.com/GabrielCpp/stablemate/commit/6ee375705a7f5e1f931525aa3a451be7e9265a03))


### Bug Fixes

* **base-library:** install the book skill's stack page ([d5105d0](https://github.com/GabrielCpp/stablemate/commit/d5105d020621feb2c986460b59c0241d5ed69e7d))
* **base-library:** let no page written during the work approve a case ([82c2380](https://github.com/GabrielCpp/stablemate/commit/82c2380714e54030dc873959a732b581933cd5fd))
* **base-library:** read each later pass, not only the first ([195e207](https://github.com/GabrielCpp/stablemate/commit/195e2071cd26d5d98d399516bdfdd51eae561ac4))
* **base-library:** teach the book words a writer never used ([99fda14](https://github.com/GabrielCpp/stablemate/commit/99fda14d160c7bee2f0f1cec80ec91a144627001))
* **base-library:** teach the pull and the blank and double refusals ([c2ad5f3](https://github.com/GabrielCpp/stablemate/commit/c2ad5f3c8915f7c4195f22b4137ae65b49a4cf9f))
* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** keep a member's own folder in a run's worktree ([b79b022](https://github.com/GabrielCpp/stablemate/commit/b79b022af6953653920602e5f8a5bd7fd5ed534b))
* **farrier:** pass check paths as shell args to avoid E2BIG ([97d6f6f](https://github.com/GabrielCpp/stablemate/commit/97d6f6f945ae71032eb8c0618c4b8765f9c4b85b))
* **farrier:** stamp the library that holds the last skill change ([3cfdc5d](https://github.com/GabrielCpp/stablemate/commit/3cfdc5d7792824f38c0fa6aecce696151afde043))
* **ostler:** count a call its service never answers ([eb71e39](https://github.com/GabrielCpp/stablemate/commit/eb71e3984a5398520a08991376a89e8a810801ef))
* **ostler:** count the action a page's reads name as reached ([6a4e5fb](https://github.com/GabrielCpp/stablemate/commit/6a4e5fb92c605becb62338baf62dede8f38e9dc2))
* **ostler:** fill the reader's address in a part of a screen ([c48440c](https://github.com/GabrielCpp/stablemate/commit/c48440c8014f756358c681bf60dc1a5961bf9049))
* **ostler:** hold an answer to a header the book says is absent ([61cec31](https://github.com/GabrielCpp/stablemate/commit/61cec315127ec6955f550f86e3d560f813d2b829))
* **ostler:** let a vendor's book state its address on the web ([c4fa26e](https://github.com/GabrielCpp/stablemate/commit/c4fa26edfc8154d42d98177dba0a98af45d07def))
* **ostler:** name a control that carries no accessibility id ([0f76de9](https://github.com/GabrielCpp/stablemate/commit/0f76de9288227e3b2c4f6a18ba367928ce1435f5))
* **ostler:** play the journeys a named screen or act is part of ([e625a66](https://github.com/GabrielCpp/stablemate/commit/e625a666886c2b37da5e99062f8a9784ba3e6575))
* **ostler:** prove code that features share once ([4efe8f7](https://github.com/GabrielCpp/stablemate/commit/4efe8f7b38e53f442679c9eac35254cb8f6c6be5))
* **ostler:** read what lies over a phone's page before it goes ([ab276b7](https://github.com/GabrielCpp/stablemate/commit/ab276b728e1d65734beb3de00da9a90e9a747824))
* **ostler:** refuse a page that names a secret no stack makes ([a2f1e53](https://github.com/GabrielCpp/stablemate/commit/a2f1e535e66140a0bf433cd277a3cfe02a549832))
* **ostler:** rest the pointer on a plain text in a browser play ([b4e8853](https://github.com/GabrielCpp/stablemate/commit/b4e8853d0969e70022b0881fe423ab2078b880c0))
* **ostler:** say where a page should have gone and spare a held call ([93c29e9](https://github.com/GabrielCpp/stablemate/commit/93c29e9cd0d7d46e30b91c577825ec5dabde3e0f))
* **ostler:** say which program a stray command line started ([3f52b20](https://github.com/GabrielCpp/stablemate/commit/3f52b2019a519e5eb7526eda19617bbb8c8d6a83))
* **ostler:** spare a call that the action making it may skip ([5cc954b](https://github.com/GabrielCpp/stablemate/commit/5cc954b17b75027133f288b63800ff96f6a16752))
* **ostler:** tell the book which unknown words were typed ([cba1155](https://github.com/GabrielCpp/stablemate/commit/cba115540f83b7370a550ffbbd41833e0358b32a))
* **workflows:** ask who would meet a case before writing code for it ([c71f85f](https://github.com/GabrielCpp/stablemate/commit/c71f85fa99fe099938a2304e3f1cf01603c5aa2c))
* **workflows:** keep a rare wrong answer as debt, not another build ([3749e8d](https://github.com/GabrielCpp/stablemate/commit/3749e8d527d5181c605fc892072e2a9cea18a6ed))
* **workflows:** send a story back only for a loss a real user meets ([98400a5](https://github.com/GabrielCpp/stablemate/commit/98400a563b29de2536fdb95e70846b5ab9317a6f))
* **workflows:** send a story back only for losses of ordinary use ([9d52832](https://github.com/GabrielCpp/stablemate/commit/9d52832349789c849bab8e421ab09fbdbf528376))


### Code Refactoring

* **farrier:** reuse stablemate_core frontmatter and git runner ([c946f7f](https://github.com/GabrielCpp/stablemate/commit/c946f7fb5b7a63503abc04ceb85925a5c28036d6))
</details>

<details><summary>ostler: 8.2.0</summary>

## [8.2.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v8.1.0...ostler-v8.2.0) (2026-12-26)


### Features

* **base-library:** judge the copies and blobs of a whole change ([cecb020](https://github.com/GabrielCpp/stablemate/commit/cecb020b222f3f447abb7b03b6f6c7fb94bb5e9e))
* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **ostler:** add hosted sign-in and gate-aware picking ([2df4f54](https://github.com/GabrielCpp/stablemate/commit/2df4f54c42489fb31b4ce764a6311120e9eaebd2))
* **ostler:** answer every book command for a layered book ([8ad7c45](https://github.com/GabrielCpp/stablemate/commit/8ad7c4509ecc11834f5587b420af9156f7eec091))
* **ostler:** approve several milestones and mark technical ones ([7876688](https://github.com/GabrielCpp/stablemate/commit/787668848484a1bf49fcba94f05fd646f3b9a0b0))
* **ostler:** ask each book for the part its entries share ([87d4c9d](https://github.com/GabrielCpp/stablemate/commit/87d4c9da48efcd24d04f816bbd037ce9a1d783be))
* **ostler:** carry a record's id inside a request body ([de18df5](https://github.com/GabrielCpp/stablemate/commit/de18df5450394a0496e02d3ef7faf40ec7383001))
* **ostler:** check a book before its code is built ([c6dcf26](https://github.com/GabrielCpp/stablemate/commit/c6dcf2626b7bbc086494882720137f1475a2c611))
* **ostler:** check a service book written in three layers ([165c335](https://github.com/GabrielCpp/stablemate/commit/165c335cc4ade713bf83d45dda966c8ec48f4ea8))
* **ostler:** click with keys held, and press a key during a drag ([9bb7652](https://github.com/GabrielCpp/stablemate/commit/9bb76521fd8336728a1862e22036b9ede55fa288))
* **ostler:** count calls, judge contrast and lock the secret store ([1e91424](https://github.com/GabrielCpp/stablemate/commit/1e9142463f282615f780b1c8c68af4f968ccbba1))
* **ostler:** explain what a page leads to and what calls chain ([2a519a4](https://github.com/GabrielCpp/stablemate/commit/2a519a46d22940a0b42d994f4a567899a5925d68))
* **ostler:** find a secret that an app or a service prints ([02f85cc](https://github.com/GabrielCpp/stablemate/commit/02f85ccbabd9ef96158959308436e531e32ffaff))
* **ostler:** hold a part to a dark or a light ground ([dabc645](https://github.com/GabrielCpp/stablemate/commit/dabc6453564d070d461e5a0382e24b4b2733b190))
* **ostler:** hold what a call carried ([49d4299](https://github.com/GabrielCpp/stablemate/commit/49d429954cab163bdc98d38118527937ffb35153))
* **ostler:** hold what a counted call asks in its query ([027b019](https://github.com/GabrielCpp/stablemate/commit/027b019465b8b8d6d91740c4e53bc51f1483ee8c))
* **ostler:** keep the look of each web page in its book ([4f33f62](https://github.com/GabrielCpp/stablemate/commit/4f33f62bc27892b3de458f4ae91280c00949ceca))
* **ostler:** let a journey step name the case it expects ([353ee29](https://github.com/GabrielCpp/stablemate/commit/353ee295005dd0de779cdd79aad3fe9f9d6a793d))
* **ostler:** let a part of one page keep its values and acts ([e1eb90a](https://github.com/GabrielCpp/stablemate/commit/e1eb90a29849951e0b210b542feaef25419417e6))
* **ostler:** let a phone lose its network, pick a photo and be left ([e23b7bd](https://github.com/GabrielCpp/stablemate/commit/e23b7bd3919710265826badadd7352e52b3af940))
* **ostler:** let an act press a heading that opens for editing ([d461bad](https://github.com/GabrielCpp/stablemate/commit/d461bad841eb3edbb64834ef1b2ca3cfa4e1f25b))
* **ostler:** name the interactions no journey takes in missing ([6bef907](https://github.com/GabrielCpp/stablemate/commit/6bef907b3aaf99d988f6bf18180f19c1dfd38a6e))
* **ostler:** name the journeys that passed and mark what each uses ([24dda67](https://github.com/GabrielCpp/stablemate/commit/24dda67f88e91e1ea0a9684e6ef97fe1b4546488))
* **ostler:** play a book's pages in a real browser ([e2726d9](https://github.com/GabrielCpp/stablemate/commit/e2726d9832dfde87bd97d3e25d958973ac6774c2))
* **ostler:** play a file that an app adds lines to ([b35ad43](https://github.com/GabrielCpp/stablemate/commit/b35ad43839a059c1cfd39b92d18e804474184378))
* **ostler:** play a page while a dialog or a menu lies over it ([c0dd957](https://github.com/GabrielCpp/stablemate/commit/c0dd95777f5c63f5324dc5b6dc45f17d458fe01c))
* **ostler:** play a three-layer book on a running app ([6b2ebf6](https://github.com/GabrielCpp/stablemate/commit/6b2ebf60f08840d26983705b55c568aa70fa18c0))
* **ostler:** play the log, standard input and the app's own code ([9f491d5](https://github.com/GabrielCpp/stablemate/commit/9f491d5d92edb715dc3c1f55d4e422b670b82165))
* **ostler:** play the redirects a page makes and a dropped file ([3986335](https://github.com/GabrielCpp/stablemate/commit/398633561385920627b78b2359aa32e1aecd2be6))
* **ostler:** play the tabs, keys and part links of a book's page ([de57c95](https://github.com/GabrielCpp/stablemate/commit/de57c95a3087cdcd26213ca8e2d63402773268ad))
* **ostler:** press a repeated control in the card a step names ([c5fb3fb](https://github.com/GabrielCpp/stablemate/commit/c5fb3fb7554b5eb4a7374e139c0a79ab6409fee3))
* **ostler:** pull a phone's screen down to refresh it ([4471c54](https://github.com/GabrielCpp/stablemate/commit/4471c540531c1694c4d828b62817a43a6b7b3002))
* **ostler:** read a desktop app's files for secrets and its shared ids ([1b6b74c](https://github.com/GabrielCpp/stablemate/commit/1b6b74c18012c9a0671d3fbf86f83b9773dea876))
* **ostler:** read a picture a program wrote from a folder entry ([11db724](https://github.com/GabrielCpp/stablemate/commit/11db7241b5051cf4b66427ce2c189dd5ef1144c9))
* **ostler:** read a saved workbook and compare two saved files ([35c13c0](https://github.com/GabrielCpp/stablemate/commit/35c13c0e7ed5c0d996515b4cb303d99f4b685cc8))
* **ostler:** read the records a page keeps in the browser ([9d7b59e](https://github.com/GabrielCpp/stablemate/commit/9d7b59edd9d9b3e6ab2a75791264ed0c5ea99032))
* **ostler:** read what a desktop control says beside its name ([1a2d016](https://github.com/GabrielCpp/stablemate/commit/1a2d01689fef1b8e473d05902ccaa3072c1089d6))
* **ostler:** refuse a book file longer than 400 lines ([d831bd5](https://github.com/GabrielCpp/stablemate/commit/d831bd57dccb2dfe59b1d8182f0bba925547f085))
* **ostler:** say which story owns each gap between page and app ([6fff04d](https://github.com/GabrielCpp/stablemate/commit/6fff04d8827fabb1f4f82449786f0c3fc9a82332))
* **ostler:** scroll a desktop list to the row a step presses ([ee7f13a](https://github.com/GabrielCpp/stablemate/commit/ee7f13addfe4d343079df906f4d5b56f371453fa))
* **ostler:** search every page that states behaviour ([b36f2ac](https://github.com/GabrielCpp/stablemate/commit/b36f2ac69d49a5c491c38601532d3cead18e7511))
* **ostler:** sign a person in for a setting that carries their token ([1850881](https://github.com/GabrielCpp/stablemate/commit/1850881bad70d1a7fbd3b915f8a84f762e7aaa1b))
* **ostler:** stand in for the companies a book names ([660e9cd](https://github.com/GabrielCpp/stablemate/commit/660e9cdfd1c5b59fba5421a037dd7edb1494fd66))
* **ostler:** state a page that waits and the words in a saved file ([d4a679a](https://github.com/GabrielCpp/stablemate/commit/d4a679aa12ba68417f0b0864a5dde568d97db68a))
* **ostler:** state a text an action raises again ([10ff72a](https://github.com/GabrielCpp/stablemate/commit/10ff72a865f03c3cfff3cce7e9fd70c9fe9098e3))
* **ostler:** state an answer that may give null ([fa40793](https://github.com/GabrielCpp/stablemate/commit/fa407935138918ca572e0ec264d6e13578349de5))
* **ostler:** state an answer whose keys are ids ([b9554c4](https://github.com/GabrielCpp/stablemate/commit/b9554c49a05f3543ad621bccbb9cfe2f3933a02a))
* **ostler:** state titles, outside links and listed parts ([9b9ef81](https://github.com/GabrielCpp/stablemate/commit/9b9ef8155a5fdc555e0a03aa374813cb16612b0f))
* **ostler:** stop a server another book describes ([9b7e183](https://github.com/GabrielCpp/stablemate/commit/9b7e183a7bfe45eea01d3a8f8e840a0e143812bf))
* **ostler:** tell a story what other open stories deliver beside it ([53d1e35](https://github.com/GabrielCpp/stablemate/commit/53d1e353f88d0af257b06565572c70b9d7c6abd7))
* **ostler:** verify shape patterns, glossary, ceilings, and outcomes ([e6f4837](https://github.com/GabrielCpp/stablemate/commit/e6f48375290abd26436d4b4e04fc00dd5b8fa74c))


### Bug Fixes

* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** keep a member's own folder in a run's worktree ([b79b022](https://github.com/GabrielCpp/stablemate/commit/b79b022af6953653920602e5f8a5bd7fd5ed534b))
* **ostler:** accept a dockerfile the stack renders into its copy ([f26e2e4](https://github.com/GabrielCpp/stablemate/commit/f26e2e4d2c6d0b194ed228020d96d4e404e2117c))
* **ostler:** accept a page that skips a call its case does not need ([2e6456b](https://github.com/GabrielCpp/stablemate/commit/2e6456b641c606d74f582d783fae76ad83a03bc3))
* **ostler:** admit somebody who signs in as the admitted person does ([f07c799](https://github.com/GabrielCpp/stablemate/commit/f07c799342559bd7a13c368f5ed7437dcdcb9519))
* **ostler:** ask a case about the record its fixture made ([ef25d68](https://github.com/GabrielCpp/stablemate/commit/ef25d6882fa686558cab58dd7cafd35eb68e312f))
* **ostler:** ask a screen whose actor a shared part names ([55f15c4](https://github.com/GabrielCpp/stablemate/commit/55f15c4a77a9ec2168112b476cc8460e6ee2f72a))
* **ostler:** ask no desktop book to name the box its options are in ([e55870e](https://github.com/GabrielCpp/stablemate/commit/e55870e228679fb56b48d9f496c4971404df062b))
* **ostler:** ask no name for a call from outside the stack ([469aabf](https://github.com/GabrielCpp/stablemate/commit/469aabf6a4122c4819f07140ea6bd5a6b51af8e4))
* **ostler:** blame no app for a request the play left incomplete ([2ebaec6](https://github.com/GabrielCpp/stablemate/commit/2ebaec64031bc87d11f1058f270df9d016ccd8a4))
* **ostler:** blame no repeat on a text that is gone at the look ([897fc7c](https://github.com/GabrielCpp/stablemate/commit/897fc7c609bc7db3fa104e5a001b28c5918e1ea3))
* **ostler:** bring a phone's screen back to its very top ([c3003d8](https://github.com/GabrielCpp/stablemate/commit/c3003d8e572854011c34b685021f22943bed9595))
* **ostler:** click a control beside what is drawn inside it ([73f4fc5](https://github.com/GabrielCpp/stablemate/commit/73f4fc5374e297cdcf7a846156b44877a93f3e1b))
* **ostler:** close an outside tab that arrives late ([9cc9520](https://github.com/GabrielCpp/stablemate/commit/9cc9520b117bae78e52a89b79768d4c6d352a667))
* **ostler:** compare a book whose stamped commit is gone ([52dd8fb](https://github.com/GabrielCpp/stablemate/commit/52dd8fb5c093692bd71ab7d7a6d4c6de876d8f02))
* **ostler:** count a call an element names by its operation as stated ([3f5a697](https://github.com/GabrielCpp/stablemate/commit/3f5a6975ae6213eaa91bb52d5da59a7eb242e3a9))
* **ostler:** count a call its service never answers ([eb71e39](https://github.com/GabrielCpp/stablemate/commit/eb71e3984a5398520a08991376a89e8a810801ef))
* **ostler:** count a call that a gateway passes on with its prefix ([5f60bd9](https://github.com/GabrielCpp/stablemate/commit/5f60bd9a7f2568cd9425a554f171dbd27109b746))
* **ostler:** count a held call let go to a stopped service as lost ([b69358a](https://github.com/GabrielCpp/stablemate/commit/b69358a4f8792c099d35eeb43fefcaaabb37f8d8))
* **ostler:** count a page a click lands on as part of a journey ([10ff09f](https://github.com/GabrielCpp/stablemate/commit/10ff09f711f28cc6270ba366fb1a891fa3d85edb))
* **ostler:** count a text a desktop app says just after the look ([78170b6](https://github.com/GabrielCpp/stablemate/commit/78170b68103fbb920836a8e0066a5922ebbb8fdd))
* **ostler:** count a text gone before the look with its own step ([bbd2d80](https://github.com/GabrielCpp/stablemate/commit/bbd2d807204a72385208c1188b06f66601a31616))
* **ostler:** count no font a page fetches as a service call ([9cd8d85](https://github.com/GabrielCpp/stablemate/commit/9cd8d8559f1d6595ec8cc40ba3a80bb0adba44dc))
* **ostler:** count the action a page's reads name as reached ([6a4e5fb](https://github.com/GabrielCpp/stablemate/commit/6a4e5fb92c605becb62338baf62dede8f38e9dc2))
* **ostler:** count the calls the player's own sign-in sends ([d5c6ce6](https://github.com/GabrielCpp/stablemate/commit/d5c6ce6d0d7d8b350ba42b268e91605c6c795c9d))
* **ostler:** count what the keyboard scrolls on a phone ([13e2f40](https://github.com/GabrielCpp/stablemate/commit/13e2f4044c914459b38bb7fde616ae8c0ca12ba4))
* **ostler:** expect a refusal for somebody who signs in another way ([6a2dae0](https://github.com/GabrielCpp/stablemate/commit/6a2dae074a3947261b8c54cde714ad5e4b83845e))
* **ostler:** explain an element of a book whose calls name a class ([b651b6f](https://github.com/GabrielCpp/stablemate/commit/b651b6faf86cac3e6f44261e3a75ddb58f6be3ce))
* **ostler:** fill the reader's address in a part of a screen ([c48440c](https://github.com/GabrielCpp/stablemate/commit/c48440c8014f756358c681bf60dc1a5961bf9049))
* **ostler:** find a desktop control again when its window redrew ([b255996](https://github.com/GabrielCpp/stablemate/commit/b255996f1ce20af61a2ed9ab25dfa07ec7a08991))
* **ostler:** find a folded value a book looks up in a set ([37894ec](https://github.com/GabrielCpp/stablemate/commit/37894ece360b227f4ae2f7649da8a5e779c0d0c0))
* **ostler:** find a phone's box by the label that stands over it ([370b2c5](https://github.com/GabrielCpp/stablemate/commit/370b2c5b8612637f7c91136ecb1d85f94b7e46eb))
* **ostler:** fix Record variation, same-page nav, rollback, table text ([75b24e7](https://github.com/GabrielCpp/stablemate/commit/75b24e76265e53fa8d6275a640019078fa5d91af))
* **ostler:** follow the code of a Flutter app ([346d2be](https://github.com/GabrielCpp/stablemate/commit/346d2bebba2135cfe0a7d0efd80ef4cd41a66378))
* **ostler:** give a desktop play a screen that holds wide windows ([7f36689](https://github.com/GabrielCpp/stablemate/commit/7f36689f674559fb10c01ece46ce63eb37cb6d19))
* **ostler:** give a page its full wait when the first look is slow ([52a3c2b](https://github.com/GabrielCpp/stablemate/commit/52a3c2b619603d8dfe2ac9f8da55bbc6fee556d7))
* **ostler:** give a phone app its port on a copy that runs without it ([ab35dd9](https://github.com/GabrielCpp/stablemate/commit/ab35dd99c1edfb1a5864d5e4d26691b512f115a4))
* **ostler:** give a stack copy the same ports each time it starts ([4b334dd](https://github.com/GabrielCpp/stablemate/commit/4b334dd11549471340bfa4350bb0aaf04a5c0a38))
* **ostler:** give the phone's reader its own time to start ([54df973](https://github.com/GabrielCpp/stablemate/commit/54df973e6fc2a88cadfe310ecec98b04c871d50c))
* **ostler:** hand a core the value of a setting its entry takes ([af32b4d](https://github.com/GabrielCpp/stablemate/commit/af32b4dd45d03174db969072510e4c0480b23156))
* **ostler:** hand a service the address the caller wrote ([9b31c8f](https://github.com/GabrielCpp/stablemate/commit/9b31c8fd5be226b678594326b43f16acbd10b33e))
* **ostler:** hear a phone's answers with their headers ([456af75](https://github.com/GabrielCpp/stablemate/commit/456af755590d1676f57d5b1e16985e90ca584a06))
* **ostler:** hear a raised text once for each part that states it ([294f8d1](https://github.com/GabrielCpp/stablemate/commit/294f8d1320781a77f1192aa048d7be4337a5c379))
* **ostler:** hold a file written whole as the play goes on ([19eab90](https://github.com/GabrielCpp/stablemate/commit/19eab90c7d4e901feb6e9d6b38aa1e6e919ce7b4))
* **ostler:** hold a frame to what its own calls were answered ([aa3d9f6](https://github.com/GabrielCpp/stablemate/commit/aa3d9f62e107bca7e888163c787b4de06829ff0a))
* **ostler:** hold a reply to its own fields beside its record ([f2b26e1](https://github.com/GabrielCpp/stablemate/commit/f2b26e1bb86eeb5f8ed8b7fa6c9c1df730301d6f))
* **ostler:** hold a stranger who signs in by a page to the barred case ([e7c61b6](https://github.com/GabrielCpp/stablemate/commit/e7c61b6e16fa00f77fa02915cc188c1e0de1d28e))
* **ostler:** hold a wait to the case its request expects ([abed1d2](https://github.com/GabrielCpp/stablemate/commit/abed1d2d199ac3da32ed15cb0c872950bb058e63))
* **ostler:** hold an answer to a header the book says is absent ([61cec31](https://github.com/GabrielCpp/stablemate/commit/61cec315127ec6955f550f86e3d560f813d2b829))
* **ostler:** honour the named holder when no lease is set ([7c760af](https://github.com/GabrielCpp/stablemate/commit/7c760afd65bcbe8308ba722972b9b85ea240b61f))
* **ostler:** judge a call by the route that spells it out ([d3d073c](https://github.com/GabrielCpp/stablemate/commit/d3d073c15aa1b3a4162509988c291017d4e28a15))
* **ostler:** judge a call whose answer shows more than itself ([51f15a7](https://github.com/GabrielCpp/stablemate/commit/51f15a7ed1a2d372dadfed3f008729d2af3990b2))
* **ostler:** judge a page's call with the headers it got ([0679323](https://github.com/GabrielCpp/stablemate/commit/0679323a64e1a6af408e827c9f0e09d77249ced8))
* **ostler:** judge a page's calls before its stack moves ([c36d5af](https://github.com/GabrielCpp/stablemate/commit/c36d5af20dd4736632d9fc12c0b70edb2d9c2584))
* **ostler:** judge a page's own call by all its request may be ([e80e8d4](https://github.com/GabrielCpp/stablemate/commit/e80e8d41c31067a9067020abfe9b637e29952c0c))
* **ostler:** judge a record that sits inside another record ([6f4a54b](https://github.com/GabrielCpp/stablemate/commit/6f4a54b82f7f0b0990cda949f5ce633eb82c7705))
* **ostler:** judge a screen on the reading that found it ([fd2ad75](https://github.com/GabrielCpp/stablemate/commit/fd2ad751c39b35742cf9e1c3a6e93a0cb5a1dbe0))
* **ostler:** keep a copy's ports when its data is loaded again ([6f6b412](https://github.com/GabrielCpp/stablemate/commit/6f6b412baf7cda15674bfe9cfbced293febd05d4))
* **ostler:** keep a drag off the phone's bottom edge ([5cf42a9](https://github.com/GabrielCpp/stablemate/commit/5cf42a96da317c9d22575df57dcf634e287accfb))
* **ostler:** keep a play going when the focused control goes away ([dcb2942](https://github.com/GabrielCpp/stablemate/commit/dcb294204a718ef6bea84e8f0c400acc1a73c258))
* **ostler:** keep a play's stand-in clock off the times the app drew ([0d80201](https://github.com/GabrielCpp/stablemate/commit/0d802011a0448b347061d48d2ab5d07a1e975e11))
* **ostler:** keep a ready stack's data when a refresh fails ([edcbcbd](https://github.com/GabrielCpp/stablemate/commit/edcbcbdd8ec67ac1c5f947bce7397485679cda22))
* **ostler:** keep a record that stands inside a stored row ([0e233a8](https://github.com/GabrielCpp/stablemate/commit/0e233a8c0d68aecff82eda3a431db594b9844e18))
* **ostler:** keep claims unread before a story off its reading list ([307c6b7](https://github.com/GabrielCpp/stablemate/commit/307c6b7355fd268f7101cbd61471a455727ff63a))
* **ostler:** keep one value for a secret a journey makes once ([2024d25](https://github.com/GabrielCpp/stablemate/commit/2024d25a7ab709abbc7542d943a636e546c2eb36))
* **ostler:** keep the status of an answer whose body has a code field ([8d2c216](https://github.com/GabrielCpp/stablemate/commit/8d2c216cd918211c2e55e3846ea3f4648f42377b))
* **ostler:** keep what a frame or a screen inherits ([66a660e](https://github.com/GabrielCpp/stablemate/commit/66a660e0487ab7d4fa1a5259c5fd6bf8a782f080))
* **ostler:** know a worker's untyped file by its name ([305f811](https://github.com/GabrielCpp/stablemate/commit/305f811629fd3fcbb3aa03d9875f7c66572610de))
* **ostler:** leave a desktop app the time to draw between two keys ([cadc2c8](https://github.com/GabrielCpp/stablemate/commit/cadc2c887b76e786aba472b03de7847f2df1ebb5))
* **ostler:** leave a list's own text to the list that holds it ([814ac07](https://github.com/GabrielCpp/stablemate/commit/814ac07dc04e5c264f55a2b696fea2552e8522c5))
* **ostler:** leave out what a page's worker stores for later ([54c4eda](https://github.com/GabrielCpp/stablemate/commit/54c4eda6cf31b05fb84aab8c882452c882ebca11))
* **ostler:** let a freed value differ when a layered book is played ([2e6e217](https://github.com/GabrielCpp/stablemate/commit/2e6e21785ebfa8aa8d9fbf33e9196b2445d10793))
* **ostler:** let a play know a kept value that is a list ([c5b5971](https://github.com/GabrielCpp/stablemate/commit/c5b5971a23807c26fb71db30a59e8cf8bb133571))
* **ostler:** let a text be heard once in each place it shows ([eeadda1](https://github.com/GabrielCpp/stablemate/commit/eeadda133f6eae0c577f3e77949b82471c98a187))
* **ostler:** let a vendor's book state its address on the web ([c4fa26e](https://github.com/GabrielCpp/stablemate/commit/c4fa26edfc8154d42d98177dba0a98af45d07def))
* **ostler:** let go of a large file over a page without a hang ([277b605](https://github.com/GabrielCpp/stablemate/commit/277b60511193220b1218d2e49d3c26e1c048741b))
* **ostler:** list moved files when only a book with no code changed ([09cb1f0](https://github.com/GabrielCpp/stablemate/commit/09cb1f07bdd90d7775449069a25b007f45f32098))
* **ostler:** list only the cells the selection plays ([d87bbb7](https://github.com/GabrielCpp/stablemate/commit/d87bbb78c4a73437e32a3e3f16963c65d91bce87))
* **ostler:** load the linux helper's own module on an isolated python ([58cecb1](https://github.com/GabrielCpp/stablemate/commit/58cecb13c23fe980d1d460f55447d3e2a33da4bc))
* **ostler:** make a stack's folders before a container mounts them ([ea4971d](https://github.com/GabrielCpp/stablemate/commit/ea4971d5c7f883051a06c606507381f083c2babb))
* **ostler:** match a call a gateway passed on with its prefix ([d860ef2](https://github.com/GabrielCpp/stablemate/commit/d860ef204c85e2294d3fea0ec409cb6ddd754de9))
* **ostler:** match a gate to the start of an address only ([ee12781](https://github.com/GabrielCpp/stablemate/commit/ee1278112306878728515db46f8b5591d7449e80))
* **ostler:** measure all that shapes a look ([916d2a5](https://github.com/GabrielCpp/stablemate/commit/916d2a52213a39a6b6b616710e18d19cfaad84cb))
* **ostler:** name a control that carries no accessibility id ([0f76de9](https://github.com/GabrielCpp/stablemate/commit/0f76de9288227e3b2c4f6a18ba367928ce1435f5))
* **ostler:** name only a dependent book's own elements to play ([b42bf9a](https://github.com/GabrielCpp/stablemate/commit/b42bf9a434f63537a4ca5c663e5f4ae0c6bc1a29))
* **ostler:** name only the files that moved in a stale report ([e369d97](https://github.com/GabrielCpp/stablemate/commit/e369d97d4ff2f4c957fdcebcec12829b184e1aab))
* **ostler:** name the cause when a book or its stack cannot load ([f80d02a](https://github.com/GabrielCpp/stablemate/commit/f80d02a49b27785a874306a1b8b332c5e0bb4c1a))
* **ostler:** name the entry an address does not find ([153ea31](https://github.com/GabrielCpp/stablemate/commit/153ea3137df9617e9f516293761bc607280e65ed))
* **ostler:** name the missing control, not a line of the player ([ee71870](https://github.com/GabrielCpp/stablemate/commit/ee7187029f99bad1baa6749bd0735ae00d3097ed))
* **ostler:** name the parsed-file store in the index's shape rule ([32b5f14](https://github.com/GabrielCpp/stablemate/commit/32b5f141edd57021f9885d463fbeb1474310d93f))
* **ostler:** name what a phone shows by its most exact part ([cf36b34](https://github.com/GabrielCpp/stablemate/commit/cf36b341255c754ae175b4ad3f163059697ca142))
* **ostler:** name what holds the focus when a stated part does not ([67273ca](https://github.com/GabrielCpp/stablemate/commit/67273cafafc4437cc74063c47a8378655cfe8965))
* **ostler:** narrow Go interface arity, mocks, and TS class methods ([59128a1](https://github.com/GabrielCpp/stablemate/commit/59128a1a0f10551c3fd5b2ebbf2a4bb324ed6b6a))
* **ostler:** open a browser nobody used for each journey ([f18abcd](https://github.com/GabrielCpp/stablemate/commit/f18abcdabc90162ed67bdb1c0319f8cfcbefc2d8))
* **ostler:** pass back an answer given before the body is read ([1c7b18f](https://github.com/GabrielCpp/stablemate/commit/1c7b18fadae475d3ae385418e078df3f0aeb37d1))
* **ostler:** place a part a page tells by its text alone ([1555f6b](https://github.com/GabrielCpp/stablemate/commit/1555f6b1be407c0232932a29e42f690b451ba2c1))
* **ostler:** play a layered command on the ids the app holds ([f4fd5d2](https://github.com/GabrielCpp/stablemate/commit/f4fd5d25c047da0b74d72c6cfb94822c0f66499c))
* **ostler:** play a page part shown under joined conditions ([b1c4aad](https://github.com/GabrielCpp/stablemate/commit/b1c4aad8647601740f67fd7bf3043da75452b447))
* **ostler:** play a shell whose calls show nothing of their answer ([ff31bc1](https://github.com/GabrielCpp/stablemate/commit/ff31bc13e6fcc63c0234e2786d0e71d70a39e6d0))
* **ostler:** play the cases that need no setting the stack lacks ([bf1d15e](https://github.com/GabrielCpp/stablemate/commit/bf1d15e50cc94e00a1b8d665d11d0c755d63160b))
* **ostler:** play the journeys a named screen or act is part of ([e625a66](https://github.com/GabrielCpp/stablemate/commit/e625a666886c2b37da5e99062f8a9784ba3e6575))
* **ostler:** play the state a page's part keeps in its own file ([5fdc6b1](https://github.com/GabrielCpp/stablemate/commit/5fdc6b1e669808ab15fd1e5d522613d68be4db10))
* **ostler:** play whole bodies and tell inputs it cannot pick ([0a424ee](https://github.com/GabrielCpp/stablemate/commit/0a424ee10aadbf3d7bb7c6ed8c7da2235fd7d70c))
* **ostler:** press a control beside the chip drawn in its middle ([30f270c](https://github.com/GabrielCpp/stablemate/commit/30f270ce6b22497a80a5081431eb61d7a4d8cbe1))
* **ostler:** press a punctuation key on Linux by the name X has for it ([388fd6d](https://github.com/GabrielCpp/stablemate/commit/388fd6d73b669f4d8f60a3fa937a67c5e5a37116))
* **ostler:** prove code that features share once ([4efe8f7](https://github.com/GabrielCpp/stablemate/commit/4efe8f7b38e53f442679c9eac35254cb8f6c6be5))
* **ostler:** prove shared code by the least walked element ([ae7fb67](https://github.com/GabrielCpp/stablemate/commit/ae7fb67cd637ff4b0faa07090d65a693c03595ab))
* **ostler:** read a manual split into a folder of parts ([ae53768](https://github.com/GabrielCpp/stablemate/commit/ae537685b6666d355b1a55b648ffede85ff28c86))
* **ostler:** read a manual step broken into a sublist ([446417c](https://github.com/GabrielCpp/stablemate/commit/446417cf162011ab251fecd01af8ddfbe75014b0))
* **ostler:** read a note and an untold state from a linux window ([6ec2bae](https://github.com/GabrielCpp/stablemate/commit/6ec2bae12a99102a6f594daa3cf1d33b3bba60aa))
* **ostler:** read a phone text by the name that says most of it ([050b3d8](https://github.com/GabrielCpp/stablemate/commit/050b3d883fa388f12467a5a6908ac3b843123f8d))
* **ostler:** read a phone's screen from its real top ([8357525](https://github.com/GabrielCpp/stablemate/commit/8357525745751e44dbce7930f7c5e7d40139cf3f))
* **ostler:** read a thin text at the colour its strokes give together ([69a8c3c](https://github.com/GabrielCpp/stablemate/commit/69a8c3cfd95f64508bbc359018b6b873c23b58e7))
* **ostler:** read an answer a page took as a file by its size ([3217317](https://github.com/GabrielCpp/stablemate/commit/3217317692245b7ce0db9b425f5256790ace8774))
* **ostler:** read an option that offers no press as disabled ([26cd308](https://github.com/GabrielCpp/stablemate/commit/26cd30857e65b3084538c04c6dc5babf0c804adf))
* **ostler:** read no body from the answer to a HEAD request ([4a05d8b](https://github.com/GabrielCpp/stablemate/commit/4a05d8b61515a0512d9e82d738283afaa1d2befb))
* **ostler:** read the calls a shell makes and an action sends ([57a0cdf](https://github.com/GabrielCpp/stablemate/commit/57a0cdf2049e9eb9d43f29d1ec616bcc77714e3e))
* **ostler:** read the full colour of a text drawn on coloured subpixels ([c382e84](https://github.com/GabrielCpp/stablemate/commit/c382e841f080b30e06e2ced22d70de75e81f4b15))
* **ostler:** read the text an empty desktop box shows ([62f58f6](https://github.com/GabrielCpp/stablemate/commit/62f58f6841a687d5d0f1d869e72b91948062fd37))
* **ostler:** read the words a named banner says under its title ([d30fca2](https://github.com/GabrielCpp/stablemate/commit/d30fca2cf4e87bafd48ad345114336b1a433fa6c))
* **ostler:** read what a desktop text box holds ([67d0c5e](https://github.com/GabrielCpp/stablemate/commit/67d0c5e11ba26a142fcbd7724ef45b42e9657f77))
* **ostler:** read what a field with a placeholder holds ([7d5c2bb](https://github.com/GabrielCpp/stablemate/commit/7d5c2bbb7e81f0554977933575e0f73f28d5b26e))
* **ostler:** read what lies over a phone's page before it goes ([ab276b7](https://github.com/GabrielCpp/stablemate/commit/ab276b728e1d65734beb3de00da9a90e9a747824))
* **ostler:** refuse --env and cases on a layered book ([f3724a1](https://github.com/GabrielCpp/stablemate/commit/f3724a1928d91e32fc6b47b8b3ad1a60e16277c4))
* **ostler:** refuse a home folder before a journey opens the app ([bab3666](https://github.com/GabrielCpp/stablemate/commit/bab3666225f32800ff687fda97790e468ae48cf0))
* **ostler:** refuse a page that names a secret no stack makes ([a2f1e53](https://github.com/GabrielCpp/stablemate/commit/a2f1e535e66140a0bf433cd277a3cfe02a549832))
* **ostler:** refuse a read of a missing file where the book refuses it ([7dd381f](https://github.com/GabrielCpp/stablemate/commit/7dd381f0e80d29ae6e023ab72ee3f5852a7bcda2))
* **ostler:** refuse a running stack that lacks a book's service ([4195db5](https://github.com/GabrielCpp/stablemate/commit/4195db5d2cc58ee06890cc28c1ee5517c459c8de))
* **ostler:** refuse a stack with a key nothing reads ([107199d](https://github.com/GabrielCpp/stablemate/commit/107199d0f484703aa9c2ea1aac250f11253e0505))
* **ostler:** refuse a text whose blank is written in curly braces ([f467fff](https://github.com/GabrielCpp/stablemate/commit/f467fff93cf6e269b18254b9b668601cfdf160dd))
* **ostler:** report a picture opened where a book says a page is ([f55ce89](https://github.com/GabrielCpp/stablemate/commit/f55ce890103b675d885fef32eadecbb4ee383549))
* **ostler:** rest the pointer on a plain text in a browser play ([b4e8853](https://github.com/GabrielCpp/stablemate/commit/b4e8853d0969e70022b0881fe423ab2078b880c0))
* **ostler:** run a program as its stack service starts it ([7ef3a56](https://github.com/GabrielCpp/stablemate/commit/7ef3a566a2a08c46b4a243773d8d80df340bb330))
* **ostler:** say in the verdict how much a play never tried ([eccdc4c](https://github.com/GabrielCpp/stablemate/commit/eccdc4cd1422be07e8ff13057b7571f4f041475a))
* **ostler:** say what became of a request a page never got answered ([6131d3c](https://github.com/GabrielCpp/stablemate/commit/6131d3cbe3827d21a38258ac6c385098bb49a705))
* **ostler:** say what the page showed when a journey's claim fails ([e0891c6](https://github.com/GabrielCpp/stablemate/commit/e0891c69628fc668dc6a231a554e916b26bc9be4))
* **ostler:** say where a page should have gone and spare a held call ([93c29e9](https://github.com/GabrielCpp/stablemate/commit/93c29e9cd0d7d46e30b91c577825ec5dabde3e0f))
* **ostler:** say which program a stray command line started ([3f52b20](https://github.com/GabrielCpp/stablemate/commit/3f52b2019a519e5eb7526eda19617bbb8c8d6a83))
* **ostler:** say which rule is still busy on a value it allows ([48ffe91](https://github.com/GabrielCpp/stablemate/commit/48ffe9114b73e40d7e472ce0f9c11de6f4cfbf2c))
* **ostler:** select a page's journeys when a call behind it changes ([b57bba9](https://github.com/GabrielCpp/stablemate/commit/b57bba90fef56f0ba8c5e0447bfc56ac8ec11db2))
* **ostler:** send a phone's calls to a stack started again ([7bd097f](https://github.com/GabrielCpp/stablemate/commit/7bd097f02ae0350ced6a8b410ba31c21f43c250c))
* **ostler:** send a sign-in only what it takes ([203d0f9](https://github.com/GabrielCpp/stablemate/commit/203d0f96f7fb003628c247251cbb3a4dc4400355))
* **ostler:** send no query field that a call leaves out ([bf73f60](https://github.com/GabrielCpp/stablemate/commit/bf73f60b6db128dcc322648c81b2d894527eac2d))
* **ostler:** send no real id when a case says no record is there ([9788edb](https://github.com/GabrielCpp/stablemate/commit/9788edbf65a5d29a50328b3fbf5a4f6aef56854a))
* **ostler:** send the usual value a book gives for an unnamed input ([b9b6bc6](https://github.com/GabrielCpp/stablemate/commit/b9b6bc63f2d3b6be263a28b7a4965eb36af5b997))
* **ostler:** sign a role in again when its token nearly ends ([00ab677](https://github.com/GabrielCpp/stablemate/commit/00ab677cf7caa7e43df3f3d18ea7520b50c4b8dc))
* **ostler:** skip anything-else in looks and expand list args ([18cd86b](https://github.com/GabrielCpp/stablemate/commit/18cd86be6ea52686bca51cb39f9c225bb1e6f478))
* **ostler:** spare a call that the action making it may skip ([5cc954b](https://github.com/GabrielCpp/stablemate/commit/5cc954b17b75027133f288b63800ff96f6a16752))
* **ostler:** state a request's length once at the stack's gate ([e57ee93](https://github.com/GabrielCpp/stablemate/commit/e57ee9307e31576a71e0d14a88b91df0c524a300))
* **ostler:** take back the short epic and milestone ids it prints ([70abf14](https://github.com/GabrielCpp/stablemate/commit/70abf14d36cdaa6aa520965cebf3be78dfeb1997))
* **ostler:** take no screen at the same address for a sign-in ([9abd808](https://github.com/GabrielCpp/stablemate/commit/9abd8082447e9a0b9ea3051a636b5562006953d8))
* **ostler:** teach a record the id its shaped answer gave ([25caab2](https://github.com/GabrielCpp/stablemate/commit/25caab23f363c5458d05d4c71ec438e8a87e4445))
* **ostler:** tell a disabled option by the list that holds it ([d366ee4](https://github.com/GabrielCpp/stablemate/commit/d366ee40ab14c1ec9c551e22dff72fd8ee3d1071))
* **ostler:** tell a missed screen by the look nearest its case ([fff4ed1](https://github.com/GabrielCpp/stablemate/commit/fff4ed1b3eaca87046a424e52a43939216376208))
* **ostler:** tell a play that judged nothing from a red one ([5e82688](https://github.com/GabrielCpp/stablemate/commit/5e826885444af8ed65df886c7ae3b9b3255bee28))
* **ostler:** tell the book which unknown words were typed ([cba1155](https://github.com/GabrielCpp/stablemate/commit/cba115540f83b7370a550ffbbd41833e0358b32a))
* **ostler:** tell the dialog that asks from an alert in a window ([f817c36](https://github.com/GabrielCpp/stablemate/commit/f817c3690b32aad0069ac93e7f3c794d96f30a49))
* **ostler:** tell what a window's list holds by the window's tree ([2b48fca](https://github.com/GabrielCpp/stablemate/commit/2b48fca2b664ebb0ec352070c3ecdaa2d397ce58))
* **ostler:** tell when a layered book is silent on a refused address ([5264589](https://github.com/GabrielCpp/stablemate/commit/52645897c34486012b10da54fdc8c93d2bbd7699))
* **ostler:** try a hundred, not a thousand, as the large odd value ([63fd3e0](https://github.com/GabrielCpp/stablemate/commit/63fd3e02df9585563448418d0b72aece447b2888))
* **ostler:** wait for a held call a page asks after a pause ([93495a3](https://github.com/GabrielCpp/stablemate/commit/93495a3fb89f4303463674f58b52f77abdcfd973))
* **ostler:** wait for a phone's photo without swiping ([1b1af0f](https://github.com/GabrielCpp/stablemate/commit/1b1af0fb348a6211ec99fc5b438d2f6f33064495))
* **ostler:** wait for the sign-in page behind a page that flashes ([7f44993](https://github.com/GabrielCpp/stablemate/commit/7f44993d062f2bc02836402b38e15ad7adfce33f))


### Performance Improvements

* **ostler:** answer many book questions from one process ([8f689f0](https://github.com/GabrielCpp/stablemate/commit/8f689f0c24b80fdfd70c32fff514073eb21a353c))
* **ostler:** count a layered book's names once when checking it ([32d32b8](https://github.com/GabrielCpp/stablemate/commit/32d32b8d6e4dd8f28927957dc10db481f2796ebf))
* **ostler:** hash each symbol once per book command ([5866c20](https://github.com/GabrielCpp/stablemate/commit/5866c201a75d7e70847de4c88817ee4a2cc4d7fd))
* **ostler:** keep parsed source files between book commands ([dcc6093](https://github.com/GabrielCpp/stablemate/commit/dcc60939b18b2eb614ff60f542a17e021e84b090))
* **ostler:** read a large linux window in a third of the questions ([40c9f2e](https://github.com/GabrielCpp/stablemate/commit/40c9f2e33b731f0a96c6baf56e895ed623662506))
* **ostler:** read back only what a change can touch ([5374785](https://github.com/GabrielCpp/stablemate/commit/5374785e339638b38937aa9d267c808d4d266b2e))
* **ostler:** try odd values once per input of a book's outer rules ([b5d7247](https://github.com/GabrielCpp/stablemate/commit/b5d7247962a3ff0cd702f3be2ca2a61785bb4746))
* **ostler:** wait once for a control the book does not name ([c107d7e](https://github.com/GabrielCpp/stablemate/commit/c107d7ed4744e08d3428cd66ca60d7e35b8ad436))
* **ostler:** work out no call's cases when a play asks for none ([4a76d3e](https://github.com/GabrielCpp/stablemate/commit/4a76d3edb1f3410152d43ea0f30f3c350b884f0c))


### Code Refactoring

* **ostler:** end the search where a file passes no name on ([5cc8450](https://github.com/GabrielCpp/stablemate/commit/5cc845034084ea2c504a99b1e81fca6f94f97bb7))
* **ostler:** keep the milestone commands inside their size limits ([3b4a119](https://github.com/GabrielCpp/stablemate/commit/3b4a1194981b7fe163c9283b603cba7edb52e03f))
* **ostler:** keep the unsent and kept lookups with the case parts ([b9f05e1](https://github.com/GabrielCpp/stablemate/commit/b9f05e1afba34e92b2d3d8fb85961f8f2efb31b8))
* **ostler:** move a book's service and entries to their own file ([5557b49](https://github.com/GabrielCpp/stablemate/commit/5557b49608393813ece5e12e982cf88453950a39))
* **ostler:** reuse stablemate_core frontmatter and cli_errors ([1fb25d0](https://github.com/GabrielCpp/stablemate/commit/1fb25d0072dad2a1d208f6711b2a5c646dac046c))
</details>

<details><summary>groom: 2.5.0</summary>

## [2.5.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.4.0...groom-v2.5.0) (2026-12-26)


### Features

* **groom:** run a workflow on another machine and follow it here ([ca2098e](https://github.com/GabrielCpp/stablemate/commit/ca2098e7846fcbb8f41e8585aa80baf45cfb9eab))
* **groom:** unfold a work item into its steps in the terminal ([4d34fb1](https://github.com/GabrielCpp/stablemate/commit/4d34fb157e58d5001f662c886ddcc5c15f178bd8))
* **groom:** unfold a work item into its steps on the run page ([c15c8fe](https://github.com/GabrielCpp/stablemate/commit/c15c8fe5fce8ba4e877b46d2b652a7a25fd3d9a5))


### Bug Fixes

* **groom:** keep the terminal up on a server that sends no item steps ([7362265](https://github.com/GabrielCpp/stablemate/commit/73622653785fea30d99c7a8eeb37268ddb84b356))
* **groom:** tell a search that broke from one that found nothing ([db6e407](https://github.com/GabrielCpp/stablemate/commit/db6e407fd0503769ac5a39daa4e3d3c64333ff59))
* **workhorse:** answer and act on a control request at any moment ([03a60c1](https://github.com/GabrielCpp/stablemate/commit/03a60c1b70aa521d71ec829fb067c95a36c2df9e))
</details>

<details><summary>saddlebag: 5.1.0</summary>

## [5.1.0](https://github.com/GabrielCpp/stablemate/compare/saddlebag-v5.0.0...saddlebag-v5.1.0) (2026-12-26)


### Features

* **core:** let a manifest name behaviour pages and words of one meaning ([771222f](https://github.com/GabrielCpp/stablemate/commit/771222f2b3d3d8fb85b9983e2f75d17967da2f86))
* **saddlebag:** serve kept SSH keys to ssh from the keyring or Vault ([ffa85b9](https://github.com/GabrielCpp/stablemate/commit/ffa85b9a9aacd0415ef52fce318047186a242db2))
* **saddlebag:** set up a device to log in with the kept SSH key ([7ab5d8c](https://github.com/GabrielCpp/stablemate/commit/7ab5d8c6e8ace427dd03a3badea1df0b95439cc1))


### Bug Fixes

* **core:** give a nested service its own book folder ([9becac8](https://github.com/GabrielCpp/stablemate/commit/9becac8f9cd306069d4dffd6374a8de448c70e6d))
* **core:** keep a member's own folder in a run's worktree ([b79b022](https://github.com/GabrielCpp/stablemate/commit/b79b022af6953653920602e5f8a5bd7fd5ed534b))
* **saddlebag:** finish every device change that was cut short ([8440ff3](https://github.com/GabrielCpp/stablemate/commit/8440ff3788ee1828d14fcb5de38ec2b5c9fa722e))
* **saddlebag:** have doctor name an SSH key the keyring lost ([60c514f](https://github.com/GabrielCpp/stablemate/commit/60c514f1e9bc479501b6d8fe0b39f92aac02b141))
* **saddlebag:** keep the newest word on each device ([8df519a](https://github.com/GabrielCpp/stablemate/commit/8df519a9ebe9978f1e92f68ff8c6124ff8327ca3))
* **saddlebag:** renew a vault token before what is left of it ends ([b22b245](https://github.com/GabrielCpp/stablemate/commit/b22b245e8177d8a5ab5023d5f582470a315f4d5d))


### Code Refactoring

* **saddlebag:** reuse stablemate_core cli_errors runner ([4b47c43](https://github.com/GabrielCpp/stablemate/commit/4b47c430a573963f789d2672d05b497d4b65b25a))
</details>

---
This PR was generated with [Release Please](https://github.com/googleapis/release-please). See [documentation](https://github.com/googleapis/release-please#release-please).