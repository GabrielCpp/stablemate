:robot: I have created a release *beep* *boop*
---


<details><summary>workhorse-agent: 9.0.0</summary>

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-agent-v8.1.0...workhorse-agent-v9.0.0) (2026-12-19)


###   BREAKING CHANGES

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
</details>

<details><summary>workhorse-workflows: 6.0.0</summary>

## [6.0.0](https://github.com/GabrielCpp/stablemate/compare/workhorse-workflows-v5.3.0...workhorse-workflows-v6.0.0) (2026-12-19)


###   BREAKING CHANGES

* **workflows:** the catch_up flow takes no play_minutes setting.
* **workflows:** the coder takes no book_play_minutes setting, and its command takes no --book-play-minutes flag. A recorded run that holds the setting resumes without it.
* **workflows:** the flows epic-edit, story-edit, epic-author, story-author, finalize, draft, pm-review and gap-answer are gone, and a milestone whose outcome holds no numbered request line is refused.

### Features

* **ostler:** read a book's stack from its stack folder ([f3b8639](https://github.com/GabrielCpp/stablemate/commit/f3b863900fdb3f9e7756df2a98de80ea9eb03675))
* **ostler:** report a stale three-layer book as catch-up reads it ([659b30b](https://github.com/GabrielCpp/stablemate/commit/659b30b152ac16bf40dd71e5d1dc1a0601c2b1fd))
* **workflows:** add settle and run it at every coder launch ([bfe1879](https://github.com/GabrielCpp/stablemate/commit/bfe1879d8b800872bc5a01dae0cf6ed359ce5196))
* **workflows:** answer every coder question through one resolve subflow ([6bbd1eb](https://github.com/GabrielCpp/stablemate/commit/6bbd1eb13648a0f6519f9618c42f7adc3e99ffd0))
* **workflows:** catch a book up claim by claim from its stamps ([ceaf7e1](https://github.com/GabrielCpp/stablemate/commit/ceaf7e15c1124b10d958e9ffe363bbb37deb936d))
* **workflows:** catch up the listed books in the order they are listed ([ba53b91](https://github.com/GabrielCpp/stablemate/commit/ba53b91ae5905371c689d0a3a2e31afb3785eb94))
* **workflows:** commit each work item the author finishes ([65ba662](https://github.com/GabrielCpp/stablemate/commit/65ba6624f4224f703bc117399719fa4d7658c339))
* **workflows:** compare repair readings against the official review ([d808097](https://github.com/GabrielCpp/stablemate/commit/d8080975ad48487c3b01ec1e8ab1df956e708e86))
* **workflows:** count each entry of a coder state against a churn limit ([03e872f](https://github.com/GabrielCpp/stablemate/commit/03e872ff6c38084bea14d2471043e2eb6601d304))
* **workflows:** cut one branch per coder run and drop the merge stage ([adeb176](https://github.com/GabrielCpp/stablemate/commit/adeb1762e47f3570170a427c10803ba5e3db7b84))
* **workflows:** end the play limit of the book catch-up ([573ea00](https://github.com/GabrielCpp/stablemate/commit/573ea0078de4f3899affbe4d92cd0f1e1430fc30))
* **workflows:** fall back to the gh login without a token secret ([9a0cb16](https://github.com/GabrielCpp/stablemate/commit/9a0cb161f0092d60fa3a4a251d363a5fa1ec000a))
* **workflows:** find a branch's newest PR and push with a lease ([d9f9910](https://github.com/GabrielCpp/stablemate/commit/d9f9910f0995a6f974ef411f64cb019296507121))
* **workflows:** gate the book lane on the decisions a story touched ([dead91f](https://github.com/GabrielCpp/stablemate/commit/dead91fb2dff923e14b243ac7615a2afd5d10fc3))
* **workflows:** hand catch-up's old-form books to python_book ([98c7165](https://github.com/GabrielCpp/stablemate/commit/98c71657644ebd896d19ffc759ca438b226d1e8a))
* **workflows:** have the book QA seat play held values and failed loads ([4e128c5](https://github.com/GabrielCpp/stablemate/commit/4e128c57ac46836213c4f11413e45d61c5db2971))
* **workflows:** keep review candidates whose failure inputs occur ([60b4812](https://github.com/GabrielCpp/stablemate/commit/60b481233c17de48d833d3c0496bc39f3a125901))
* **workflows:** launch and relaunch a stacked coder branch ([2371b33](https://github.com/GabrielCpp/stablemate/commit/2371b33a982976467fafabf7f82ea838567a60b7))
* **workflows:** let a story move the watermarks of the books it changes ([761c2ea](https://github.com/GabrielCpp/stablemate/commit/761c2ea13bd4f1d4c6aa766713b798f97408cb2f))
* **workflows:** let the resolver answer a story's first spent limit ([6cc5fb1](https://github.com/GabrielCpp/stablemate/commit/6cc5fb1f53c37dd019ff79043686edae675202e9))
* **workflows:** play every book that reaches the story's changed call ([06aad4e](https://github.com/GabrielCpp/stablemate/commit/06aad4e64f5dfbc516bd0d9bf8267917e116e529))
* **workflows:** play the other apps that ask a changed endpoint ([0d7d565](https://github.com/GabrielCpp/stablemate/commit/0d7d5657b948a3e073394f8c0e29f1731934bec2))
* **workflows:** play the unedited books before the book QA seat edits ([d2b6a1f](https://github.com/GabrielCpp/stablemate/commit/d2b6a1f2383410ba506ab2012e1a85498f9f8932))
* **workflows:** prove a story through the design's book qa subflow ([e93c501](https://github.com/GabrielCpp/stablemate/commit/e93c501e258f187a12bec026f22a5879cdaad1f1))
* **workflows:** prove a story through the design's scenario qa subflow ([b66a853](https://github.com/GabrielCpp/stablemate/commit/b66a853ba7ff7381e8f66490e2428d2082f14691))
* **workflows:** read a milestone cut by product area ([189ed6d](https://github.com/GabrielCpp/stablemate/commit/189ed6d81040081e784469f45453ca4755a3d6ec))
* **workflows:** read the outcomes of a milestone as plain points ([b9d27da](https://github.com/GabrielCpp/stablemate/commit/b9d27dad3150afadcc8a8c05d9519cd8d1d45ff8))
* **workflows:** review superseded writes, stale caches and fakes ([8c80722](https://github.com/GabrielCpp/stablemate/commit/8c8072251976c36da86d08553fc856d7d84a6434))
* **workflows:** settle held branches by the design's settle contract ([0d6ccb4](https://github.com/GabrielCpp/stablemate/commit/0d6ccb4aafa9ed57c668f3675b0b9e6a40035f7c))
* **workflows:** ship a run branch through the design's ship subflow ([6c53e7c](https://github.com/GabrielCpp/stablemate/commit/6c53e7cded8824e5deccabf1d853887d30ff5ddb))
* **workflows:** specify a story through the design's spec subflow ([e3c53b9](https://github.com/GabrielCpp/stablemate/commit/e3c53b905e31ab24b351b74032220f9d1a5c1b27))
* **workflows:** split dev and review into the design's two subflows ([ab40e0e](https://github.com/GabrielCpp/stablemate/commit/ab40e0e87939987beee85f96899f705a2efc6095))
* **workflows:** tell a repair where an earlier round already repaired ([10d0977](https://github.com/GabrielCpp/stablemate/commit/10d097726befbf92721d59245938c02171a5193b))
* **workflows:** type workflow parameters with literals and coder mode ([f221723](https://github.com/GabrielCpp/stablemate/commit/f22172385031e54bf0fc32f077b1e1f98a45fe3f))
* **workflows:** upgrade an old-form book to three layers in python_book ([a393240](https://github.com/GabrielCpp/stablemate/commit/a3932409fadfbf924171b95f425f76a6261f0377))
* **workflows:** wake the qa seat when a scenario overruns ([582c5cb](https://github.com/GabrielCpp/stablemate/commit/582c5cb1917eec1303abe369907388c6a5932928))
* **workflows:** walk each work item through the design's owner states ([47c910d](https://github.com/GabrielCpp/stablemate/commit/47c910d0193d3398c118d89d2ddba738071b8f9d))
* **workflows:** walk review changes through repeated calls in a turn ([5c856fb](https://github.com/GabrielCpp/stablemate/commit/5c856fb748d34f70b0f73c6e07e544c96911d2b9))
* **workflows:** walk the behaviour model and write a coverage plan ([c08524f](https://github.com/GabrielCpp/stablemate/commit/c08524ff7034fa9695d1e00a9ee13024c217c501))
* **workflows:** write a three-part story from the linked design pages ([638d636](https://github.com/GabrielCpp/stablemate/commit/638d636076287abcc502dbc9939be19535be816b))


### Bug Fixes

* **ostler:** name the failed step and leased copy in the gate ([8ffc21b](https://github.com/GabrielCpp/stablemate/commit/8ffc21b98178c9e0d32a8593aa6d770718d2cca5))
* **workflows:** allow ostler 9.x ([3009cac](https://github.com/GabrielCpp/stablemate/commit/3009cacf88f038b893787699e229b214532cc178))
* **workflows:** allow workhorse-agent 9.x ([f3a38e4](https://github.com/GabrielCpp/stablemate/commit/f3a38e461f9d6da00f070d13dd6381780afc0dc4))
* **workflows:** allow workhorse-agent 9.x ([34659a8](https://github.com/GabrielCpp/stablemate/commit/34659a8fc7841118cb4e2f20a0d7f4d8c6877721))
* **workflows:** base an unnamed launch and its pull requests on trunk ([10e3fe9](https://github.com/GabrielCpp/stablemate/commit/10e3fe9d13948408f1c1ad1d20d3aa1a067103f2))
* **workflows:** bend the book to the code in the okf-book prompts ([d2067be](https://github.com/GabrielCpp/stablemate/commit/d2067beed22a81d517df8150db5578ff2582870a))
* **workflows:** check the run branch after every handoff ([10c1a55](https://github.com/GabrielCpp/stablemate/commit/10c1a55192e47f2f4ecd710bd5d882bd1e148ed9))
* **workflows:** commit the shared folders a three-layer book reads ([7d1d137](https://github.com/GabrielCpp/stablemate/commit/7d1d13756d704162fc1b96afe696c48549c18fae))
* **workflows:** count a coder run whose process ended as stopped ([1a09512](https://github.com/GabrielCpp/stablemate/commit/1a09512f5f0e689d56876658cce27ead63f52134))
* **workflows:** cut an epic as a large customer flow ([a65ee52](https://github.com/GabrielCpp/stablemate/commit/a65ee52e430108a34e626b533ed42e9c6bd110b8))
* **workflows:** hand the repair's reading the findings it repairs ([d685d06](https://github.com/GabrielCpp/stablemate/commit/d685d06b711dfcd5f50e143ed75fd043e9eadbdb))
* **workflows:** judge a story by its one criteria section ([8f2ad18](https://github.com/GabrielCpp/stablemate/commit/8f2ad18c63e1fe956868d5993a5f5c4f5a7d972a))
* **workflows:** keep a verify candidate the change's own tests excuse ([9c74b68](https://github.com/GabrielCpp/stablemate/commit/9c74b681cfb1790ce796a073aa13b2e71c11d128))
* **workflows:** keep earlier dirt out of spec and replan commits ([d7eb529](https://github.com/GabrielCpp/stablemate/commit/d7eb529fea5a829e729a3941a383186960faf443))
* **workflows:** keep the protections the dev and review split dropped ([1e52fb5](https://github.com/GabrielCpp/stablemate/commit/1e52fb577505db2570e95450151d5017e2c95ae3))
* **workflows:** lease the stack a repository's services share ([547be5e](https://github.com/GabrielCpp/stablemate/commit/547be5e5e63498a193874d449437c0ddee44f742))
* **workflows:** let a story cite a file its design page places ([37d66b4](https://github.com/GabrielCpp/stablemate/commit/37d66b4c83acb8f4c7410182fab1aa13beddd33a))
* **workflows:** let catch-up play the elements of a three-layer book ([140a75f](https://github.com/GabrielCpp/stablemate/commit/140a75fb7a7e1e061960ffaa8aa15403c1d7fe17))
* **workflows:** look a story's code pointer up in the code repository ([d556d12](https://github.com/GabrielCpp/stablemate/commit/d556d120b9e1fccc9f8be0c570d9cf62542ea06b))
* **workflows:** mint a split's ids against the code repository ([b837e67](https://github.com/GabrielCpp/stablemate/commit/b837e679f02e8b4caf22101eaaabdc443ab94d43))
* **workflows:** name a mode all coder run's branch run/ID ([7ad3c7c](https://github.com/GabrielCpp/stablemate/commit/7ad3c7c7e536ed1c7693b60618931fd7ccfa9d73))
* **workflows:** name the answering call's code in a catch-up turn ([6526baa](https://github.com/GabrielCpp/stablemate/commit/6526baa14c08ff47e71f4a7cb3664e796ee6098b))
* **workflows:** name the stack folder stack/ in the book prompts ([ed8b9d2](https://github.com/GabrielCpp/stablemate/commit/ed8b9d2e01eeaafb9bf0f57c4558f4f55a283bce))
* **workflows:** pass a story and a base only to old-form books ([5fa048d](https://github.com/GabrielCpp/stablemate/commit/5fa048d4e9bc4d8d8d2cbe656aa289aa72dd416b))
* **workflows:** play a new journey of a feature folder on its own ([e6b3d1f](https://github.com/GabrielCpp/stablemate/commit/e6b3d1f9c5ab771c5911fca09508d4b202c2b251))
* **workflows:** play the book run against the copy the run brought up ([2d99e2c](https://github.com/GabrielCpp/stablemate/commit/2d99e2cb3dcd9dab82060d5bba1083500f5e532a))
* **workflows:** read every commit made after the story's last reading ([6d072d1](https://github.com/GabrielCpp/stablemate/commit/6d072d1e2eb3998c100357163148785131988ecd))
* **workflows:** read the repair of the review's findings before closing ([bdf9004](https://github.com/GabrielCpp/stablemate/commit/bdf9004d5c03c4cf2093cf5ef55970bbd575f014))
* **workflows:** rebase a refused epic branch instead of merging its base ([ee61dab](https://github.com/GabrielCpp/stablemate/commit/ee61dab7047970b1650f2791638e2a663134cdf9))
* **workflows:** refuse a contradicting coder launch in a dry run ([36ef8bf](https://github.com/GabrielCpp/stablemate/commit/36ef8bf0904323fb96061c5b76c13c92b9a01425))
* **workflows:** refuse a contradicting launch before settle runs ([54ed13d](https://github.com/GabrielCpp/stablemate/commit/54ed13d7aa4b5e32a55eaa2d55d643fa99e21a37))
* **workflows:** refuse a split thinner than two journeys an epic ([0cb8d0d](https://github.com/GabrielCpp/stablemate/commit/0cb8d0d0636743c752104a17f0a9a9f8a5ba7111))
* **workflows:** refuse a story or epic named under coder mode all ([14d5c37](https://github.com/GabrielCpp/stablemate/commit/14d5c37fab4809ce251da3ab959b864d34bcfb23))
* **workflows:** refuse another base once a stacked parent merged ([0720da3](https://github.com/GabrielCpp/stablemate/commit/0720da36a0c4620d2a60f0e69a3ba3c9caab94ae))
* **workflows:** restore the fixes lost when main was reset ([9939336](https://github.com/GabrielCpp/stablemate/commit/9939336accf34aa5e2abe2001b9ae7b2ce8ba205))
* **workflows:** reuse active story worktrees across coder and qa ([3337d1c](https://github.com/GabrielCpp/stablemate/commit/3337d1cee2abfd46be390c172e8e5642ca9efe0f))
* **workflows:** run a skill reviewer's whole procedure on the range ([f9b42fb](https://github.com/GabrielCpp/stablemate/commit/f9b42fbe1ba9f953e6bc443280ede4004cc473fe))
* **workflows:** run the book tools from the run's book root ([511c7e5](https://github.com/GabrielCpp/stablemate/commit/511c7e533c05be228732f789e9a35a07fa544651))
* **workflows:** send a red play with a reported defect to the developer ([84b70cd](https://github.com/GabrielCpp/stablemate/commit/84b70cd6a6f42c4bedb6bf5a42bc0cc8cdab2a32))
* **workflows:** send the epic split to the system design pages ([45ef2cb](https://github.com/GabrielCpp/stablemate/commit/45ef2cb363485d089b63360e85bbde2f45249362))
* **workflows:** size a story as one thing the actor can newly do ([f7202ce](https://github.com/GabrielCpp/stablemate/commit/f7202ce41331ec400bf2d447a41456f0a17d7292))
* **workflows:** skip the agent-file render when no harness is on ([ed27da7](https://github.com/GabrielCpp/stablemate/commit/ed27da789c29c5c8823ea346a854c3c1a7fb99f5))
* **workflows:** split a milestone into the fewest epics ([40b84f3](https://github.com/GabrielCpp/stablemate/commit/40b84f3f12c0b2dec81a5aa398adaf20c3e7a461))
* **workflows:** stop the split review asking for epic prose ([b68eca6](https://github.com/GabrielCpp/stablemate/commit/b68eca6df6aed4c3d52f8f6faadfa2097ecb51bb))
* **workflows:** take the run branch from the launch check in a dry run ([f9ba2d4](https://github.com/GabrielCpp/stablemate/commit/f9ba2d435a64944c99379f2e0528ef899ffce449))
* **workflows:** work a named story or epic when coder mode is all ([ae05148](https://github.com/GabrielCpp/stablemate/commit/ae051485ca13a8776d7d0ed2f72743746e2baaa5))
* **workflows:** write one book for a service with several entry points ([beaf016](https://github.com/GabrielCpp/stablemate/commit/beaf016c9d05f4b4669ddfed6f8f5f3cd8f1ffef))


### Performance Improvements

* **workflows:** verify a story's repairs in one turn, skip no mockup ([39401b2](https://github.com/GabrielCpp/stablemate/commit/39401b2c77d3ddd39716bdbb857128140dfa7114))


### Code Refactoring

* **base-library:** run make lint from one lint policy ([609f29a](https://github.com/GabrielCpp/stablemate/commit/609f29ae007ce88d4e9bccee647b97dcbe91a546))
* **workflows:** delete coder code nothing calls ([a94366f](https://github.com/GabrielCpp/stablemate/commit/a94366fbdeff62b477617a3a2a7e5c504d37338a))
* **workflows:** drop the follow-up kind the run never files ([0ab2918](https://github.com/GabrielCpp/stablemate/commit/0ab29182c7f398825e069b47e7b56a6f8e96c5eb))
* **workflows:** drop the replan subflow of the coder ([46d5e17](https://github.com/GabrielCpp/stablemate/commit/46d5e17f6dbcc3cc631c5f05e89f3994aa25b835))
* **workflows:** drop the unused merge_ref kit helper ([b009fd4](https://github.com/GabrielCpp/stablemate/commit/b009fd4f5d62d9812a9bc512201b859664d2c327))
* **workflows:** fold scenario qa and the proof base into one qa ([6f15c25](https://github.com/GabrielCpp/stablemate/commit/6f15c2598373f76777467a1c48e76015d766c0d2))
* **workflows:** mirror the coder packages in the test tree ([0feed0b](https://github.com/GabrielCpp/stablemate/commit/0feed0bc79f7560ac5bc693be0517b3f542c7faf))
* **workflows:** move coder role code into the coder role package ([04c7a16](https://github.com/GabrielCpp/stablemate/commit/04c7a165d6d2c6664cc5136778a38586c8fd0f28))
* **workflows:** move dev, resolve and value code to their pages ([6dfb446](https://github.com/GabrielCpp/stablemate/commit/6dfb44648708dd0ba68f71af56ebbad82643b4c6))
* **workflows:** move launch code into coder launch ([7de3536](https://github.com/GabrielCpp/stablemate/commit/7de3536764b59c4ca8a4bee0bc95b49d43412871))
* **workflows:** move qa code into proof and scenario_qa ([fe8fe8b](https://github.com/GabrielCpp/stablemate/commit/fe8fe8bcf234611c4a2bf5b57ba12d722c9244e5))
* **workflows:** move run branch code into coder run_branch ([0a8c0fc](https://github.com/GabrielCpp/stablemate/commit/0a8c0fce17580ed5c7164806e33592dacd055ec4))
* **workflows:** move the replan turn out of the owner ([ad7f14a](https://github.com/GabrielCpp/stablemate/commit/ad7f14ac0e27e28af9f348e328f79a764a8c20b5))
* **workflows:** move work item code into coder work_item ([1174fd6](https://github.com/GabrielCpp/stablemate/commit/1174fd64cb4b39d1de50f74a1c968f61dad9db5c))
* **workflows:** rebuild author as two judged splits ([ddfab3f](https://github.com/GabrielCpp/stablemate/commit/ddfab3f9af791c84290939d20836c4a4ca6fd4ec))
* **workflows:** remove the fix and genesis flows the design lacks ([a5c3c18](https://github.com/GabrielCpp/stablemate/commit/a5c3c1880020ee189dc02f7bc270556851a0cd31))
* **workflows:** remove the fix_ci flow ship replaced ([c07bb29](https://github.com/GabrielCpp/stablemate/commit/c07bb29c0be828044a5ec0b803fb89c672eb72d7))
* **workflows:** remove what the dev and review split left unused ([d92088e](https://github.com/GabrielCpp/stablemate/commit/d92088efc828c6d9844669bbd30037c5a5335930))
* **workflows:** remove what the subflow split left unused ([847ad95](https://github.com/GabrielCpp/stablemate/commit/847ad9508a443e704d54bbb20aa6c23421f9ad4d))
* **workflows:** replay a stacked branch through one catch-up ([73d7076](https://github.com/GabrielCpp/stablemate/commit/73d70765798aa24f779277b5c52787a6dcee1c6f))
* **workflows:** send the owner's churn gate through resolve ([514d413](https://github.com/GabrielCpp/stablemate/commit/514d4134c47c5f0c3e44eb4f40d4d3d0dbff8011))
* **workflows:** share one defect item shape across review and qa ([6303746](https://github.com/GabrielCpp/stablemate/commit/6303746e71ec9d5edcfecdeb0f2310e1837c0af2))
</details>

<details><summary>farrier: 9.0.0</summary>

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/farrier-v8.1.0...farrier-v9.0.0) (2026-12-19)


###   BREAKING CHANGES

* **core:** a localInstructions entry without includeReadme no longer folds in the README.md beside it. Set includeReadme: true to keep it.

### Features

* **base-library:** add a method that keeps engineering off a contract ([57df433](https://github.com/GabrielCpp/stablemate/commit/57df4335fa94f70b10d2e57a68c1573074b17b18))
* **base-library:** add self-grill, a swarm that grills a design's links ([6aa0d38](https://github.com/GabrielCpp/stablemate/commit/6aa0d38101d2a46e3f29dda189bca14b9509e917))
* **base-library:** ask a design to link each concept it borrows ([9ab2ae0](https://github.com/GabrielCpp/stablemate/commit/9ab2ae0cb526003d48bf4d7fd230e35339bcb58a))
* **base-library:** ask for an index in a system's design folder too ([9f0950f](https://github.com/GabrielCpp/stablemate/commit/9f0950f2708499d557094f7253e946058facb523))
* **base-library:** ask for an index in each group folder of a design ([0789141](https://github.com/GabrielCpp/stablemate/commit/0789141ff72fc340d4234034dd686cff91f15194))
* **base-library:** bind self-grill to the goal, today and simple fixes ([4a24e7a](https://github.com/GabrielCpp/stablemate/commit/4a24e7a75465327d7a741331d7ab3c15242311c7))
* **base-library:** bound a milestone to the owner's quoted request ([d65d0c3](https://github.com/GabrielCpp/stablemate/commit/d65d0c3e5c8d7d94140cc3c75c2544c818a7a3b1))
* **base-library:** bound design-lenses to the request and let it accept ([d16a988](https://github.com/GabrielCpp/stablemate/commit/d16a9887fa30ec962d10fad6c6d35cb40a5e97c0))
* **base-library:** bound what a self-grill reader is sent ([b0aad43](https://github.com/GabrielCpp/stablemate/commit/b0aad43c70789845d3eb36aca265738af035f44a))
* **base-library:** brief the owner on why a design changed ([3aba9f7](https://github.com/GabrielCpp/stablemate/commit/3aba9f70b2e63b03f113828384f1fe66fc735a9f))
* **base-library:** charge each track of a pursued goal to a written bet ([53d267b](https://github.com/GabrielCpp/stablemate/commit/53d267bb4612e673611863f19c2252bd38e35eb0))
* **base-library:** draw each design pattern as a uml example ([ea91005](https://github.com/GabrielCpp/stablemate/commit/ea910059c0784bdbac4b988a93d21208e89a4277))
* **base-library:** end a design that ended bets share in pursue-goal ([0a8f187](https://github.com/GabrielCpp/stablemate/commit/0a8f18725c06ad362dc11d012c5a3de0b12620e4))
* **base-library:** find the root cause of a design, not only of a part ([a589f37](https://github.com/GabrielCpp/stablemate/commit/a589f37578045ad1173d5fa0138d49e034ebec26))
* **base-library:** fold a design's rules into its contract ([c901683](https://github.com/GabrielCpp/stablemate/commit/c901683b49203f185ce09b1cdc4b55fe7319d303))
* **base-library:** gate forks and spend routes in pursue-goal ([4ffe457](https://github.com/GabrielCpp/stablemate/commit/4ffe457a1d0a1816e6da056556283c336a179c52))
* **base-library:** give each contract item its own section ([e92b0a0](https://github.com/GabrielCpp/stablemate/commit/e92b0a0d196b26a15043b1031063faabaf0d6d8a))
* **base-library:** give milestones one writing style ([3ecc7b9](https://github.com/GabrielCpp/stablemate/commit/3ecc7b97c676ed2116732c1de5fff2f599e2e9c8))
* **base-library:** grill a design one component at a time ([aa0ceb7](https://github.com/GabrielCpp/stablemate/commit/aa0ceb7cf777e00ec694a7a81d30d575ccbfb04a))
* **base-library:** grill features as the business, then mechanisms ([86265c8](https://github.com/GabrielCpp/stablemate/commit/86265c862d5b706b3bfe90921cf017ea59554b5b))
* **base-library:** grill seats reason as the business and read no code ([4a25c0f](https://github.com/GabrielCpp/stablemate/commit/4a25c0f2f1957fd22ae2d641fd306581bad9a767))
* **base-library:** group a system's concept pages in folders of seven ([1ff34b6](https://github.com/GabrielCpp/stablemate/commit/1ff34b671e9830466a5988030b73b47b3371222d))
* **base-library:** hold a story to three parts in contract-writing ([aab1f7d](https://github.com/GabrielCpp/stablemate/commit/aab1f7d40ed985fa11f58010919a41dc529a5551))
* **base-library:** hold a system design to its interfaces ([ab3ec3c](https://github.com/GabrielCpp/stablemate/commit/ab3ec3c0f36f2f3615c2d802b9c2be224b7e1565))
* **base-library:** hold tasks, locks and shared state to one owner ([93f8aa2](https://github.com/GabrielCpp/stablemate/commit/93f8aa2e85aae47ca969e0717da9c5cf77c92d3d))
* **base-library:** land one module for each part a design page claims ([a196971](https://github.com/GabrielCpp/stablemate/commit/a1969718d0c2e1839e1a3a80366ca2afefd56761))
* **base-library:** let every design page bind the code, with no status ([fc56a84](https://github.com/GabrielCpp/stablemate/commit/fc56a84b8c103bc2ad0e85cb5c5c6cbd91cd55f7))
* **base-library:** let the pass settle which side of a book is true ([073f7d3](https://github.com/GabrielCpp/stablemate/commit/073f7d35e95d8e9e9391352c84d1e55d4dcb8b1d))
* **base-library:** open the http skill with a table of shapes to scan ([4fe090d](https://github.com/GabrielCpp/stablemate/commit/4fe090de277323611f2561adee2cc8a9399a1132))
* **base-library:** place a design page in go, rust and typescript ([0d8ce76](https://github.com/GabrielCpp/stablemate/commit/0d8ce760514adf848895d7f1ca6b12a0aea5d2b1))
* **base-library:** refuse pixel strings and raw font sizes in jsx ([2c52186](https://github.com/GabrielCpp/stablemate/commit/2c52186fc3b6d9229c90ebb7ece426d864996cde))
* **base-library:** review a change with one reader per kind of defect ([5e2bb40](https://github.com/GabrielCpp/stablemate/commit/5e2bb4063e16db1296d6b7675ff5484c11f095cb))
* **base-library:** run the grill seats as the product-grill agent ([46eb87f](https://github.com/GabrielCpp/stablemate/commit/46eb87fad40bb04ed17ef6342f1e0cf0b62a1cc3))
* **base-library:** say when code may catch, retry and log a failure ([ebef7ef](https://github.com/GabrielCpp/stablemate/commit/ebef7efa6b2b8a53bb276397d656dd29e7c98883))
* **base-library:** ship lint rules with the skills that can state them ([0c5bd08](https://github.com/GabrielCpp/stablemate/commit/0c5bd08f37d25f899366c97a6884d7d27db367bd))
* **base-library:** state a design boundary and a failure once ([ac80774](https://github.com/GabrielCpp/stablemate/commit/ac8077426faad83219bab7f07c442b649cf432ea))
* **base-library:** teach milestones cut by product area ([284cf15](https://github.com/GabrielCpp/stablemate/commit/284cf1518ac839c6d38da90902e92175915d30e3))
* **base-library:** teach one book per listed service ([13cbdc6](https://github.com/GabrielCpp/stablemate/commit/13cbdc6ff63b4d3027ac39f759a9e38b6ffbb65f))
* **base-library:** trace every mockup element to a rule and a field ([28c792d](https://github.com/GabrielCpp/stablemate/commit/28c792d6af6e684235a1a6c23c251e1f0931be2e))
* **base-library:** write a book by feature and keep it by its stamps ([ea5608e](https://github.com/GabrielCpp/stablemate/commit/ea5608e625e6f06bb9c9cb17898cab46d78957a5))
* **base-library:** write a design into the system design book ([1acd750](https://github.com/GabrielCpp/stablemate/commit/1acd7506df8c7301c1630b8792f9e9f0c3ebad7f))
* **base-library:** write a milestone as prose about intent ([9b168b5](https://github.com/GabrielCpp/stablemate/commit/9b168b50b9f8fd6d15de3ad6630cc1bb35807ca1))
* **core:** add groom.workflows list to home config schema ([b62a333](https://github.com/GabrielCpp/stablemate/commit/b62a33324d3bb7a6214a38cfbb061b2c9036742b))
* **core:** add one trunk lookup every tool shares ([4cd2ae6](https://github.com/GabrielCpp/stablemate/commit/4cd2ae6e0c5880c319be71b9bac5ef24cf39311a))
* **core:** ignore each story's spec folder in a new artifacts folder ([6cd978d](https://github.com/GabrielCpp/stablemate/commit/6cd978db2f70d852b5fec264b5049c40e80b31fc))
* **core:** leave the readme out of a local instruction by default ([630ea8c](https://github.com/GabrielCpp/stablemate/commit/630ea8c0648f20abd9d9af08b4734556757b3d99))
* **core:** let a repository list its services in agents.yml ([52cf6f4](https://github.com/GabrielCpp/stablemate/commit/52cf6f43f0ff7054e7d05fbcbb228359b2f5a7a6))
* **farrier:** add portable MCP hints and isolated Antigravity agents ([bef75d1](https://github.com/GabrielCpp/stablemate/commit/bef75d19b852d5a963f430b74b5d4f59fd369354))
* **farrier:** expand Antigravity guard bridge to cover all hooks ([8f5ad54](https://github.com/GabrielCpp/stablemate/commit/8f5ad54d7f20f2e19926c1e145a1bfb8653db6bc))
* **farrier:** install MCP servers that are an http url ([0a5fa74](https://github.com/GabrielCpp/stablemate/commit/0a5fa741790b3b1ea8786ceeb9b8f2790d7098ae))
* **farrier:** let a guard folder stage files through a build command ([da566a5](https://github.com/GabrielCpp/stablemate/commit/da566a5c514aa09797c583b12ec0585a266414e9))
* **farrier:** let a helper agent hold only its session tools ([6936fcf](https://github.com/GabrielCpp/stablemate/commit/6936fcfc2629c7a470bfb26075420903bdcdf8a2))
* **farrier:** let one lint rule name several languages ([dd4c696](https://github.com/GabrielCpp/stablemate/commit/dd4c696f312c6cc44537522654a22979284870b2))
* **farrier:** lint an agent's commit with the rules its skills ship ([d4888af](https://github.com/GabrielCpp/stablemate/commit/d4888af404b552478ad8105667ad3dabe6c71bbd))
* **farrier:** render the model a power stands for into a skill ([9e52a18](https://github.com/GabrielCpp/stablemate/commit/9e52a18b35a15d7f67f26843108b683055ec9001))
* **farrier:** run a guard after each watched tool call ([dbb3287](https://github.com/GabrielCpp/stablemate/commit/dbb3287d421d35a48a0893e65eaf6b0bd35b0c9f))
* **farrier:** start a project from an empty folder with init --service ([e221f67](https://github.com/GabrielCpp/stablemate/commit/e221f67cb72d614ed9411c3ee98f194be2b50259))
* **farrier:** support multi-hook list entries in hook.yml ([6acb910](https://github.com/GabrielCpp/stablemate/commit/6acb910644e78a65cddba49cc1d7fbec48b735d0))
* **ostler:** audit a book with no stamps one element at a time ([dfd1c1b](https://github.com/GabrielCpp/stablemate/commit/dfd1c1b83fd05e8c2c1f59b3c16d64ee425832bd))
* **ostler:** film a desktop play and keep a frame of its failing step ([dc77a3b](https://github.com/GabrielCpp/stablemate/commit/dc77a3b1963dfd0f307274857cf02f38b34491c6))
* **ostler:** give each journey of a play its own time limit ([5b2767b](https://github.com/GabrielCpp/stablemate/commit/5b2767b05e3a989f8b40bc9c85f364aac388f938))
* **ostler:** judge a desktop phase's states from AT-SPI ([0548df8](https://github.com/GabrielCpp/stablemate/commit/0548df828caa727aada1689614eb01fd2bc0dcb6))
* **ostler:** let a book read the name its stack gives a service ([3fe65cc](https://github.com/GabrielCpp/stablemate/commit/3fe65cc502ac84227c3683f9f997fe0ace7313b3))
* **ostler:** name the request a list was derived from in its note ([9df5839](https://github.com/GabrielCpp/stablemate/commit/9df58391c01d500293dc515d5a8ab2a7d05cca9b))
* **ostler:** print where a repository's system design pages live ([20aa9ad](https://github.com/GabrielCpp/stablemate/commit/20aa9ad338ba43c1f972f36bf1997de38a4cf4f1))
* **ostler:** read the product pages a book sorts by feature ([96221c3](https://github.com/GabrielCpp/stablemate/commit/96221c3bb737a9daf6076527f59b60f9721b7fc7))
* **ostler:** resolve a foreign record named in its owner's book ([1e51b63](https://github.com/GabrielCpp/stablemate/commit/1e51b63d304afaa62ba270ed4b13d5b34e38f65c))
* **ostler:** state an object an app gives back as its sender wrote it ([e6102b3](https://github.com/GabrielCpp/stablemate/commit/e6102b32dd794c40eb6181d5afdd0650ed39efee))
* **workflows:** prove a story through the design's book qa subflow ([e93c501](https://github.com/GabrielCpp/stablemate/commit/e93c501e258f187a12bec026f22a5879cdaad1f1))
* **workflows:** prove a story through the design's scenario qa subflow ([b66a853](https://github.com/GabrielCpp/stablemate/commit/b66a853ba7ff7381e8f66490e2428d2082f14691))
* **workflows:** review superseded writes, stale caches and fakes ([8c80722](https://github.com/GabrielCpp/stablemate/commit/8c8072251976c36da86d08553fc856d7d84a6434))


### Bug Fixes

* **base-library:** accept the non-goals title of a milestone page ([f164fa2](https://github.com/GabrielCpp/stablemate/commit/f164fa23b6c0a1f363831a50436d5917f429492b))
* **base-library:** make a page title name a subject a stranger can parse ([2e6fd4f](https://github.com/GabrielCpp/stablemate/commit/2e6fd4fd9389f567b205cd1aa462460887c31b00))
* **base-library:** open a story's context on the whole problem ([90017b5](https://github.com/GabrielCpp/stablemate/commit/90017b5056afda430ed42f04d196d8fd45610a76))
* **base-library:** quote a screen label a contract page names ([a7acf3c](https://github.com/GabrielCpp/stablemate/commit/a7acf3c06ac93baa8c0d61f8bb56b1419bc91b0f))
* **base-library:** rebase onto the base in the coder-fix-ci command ([0a29205](https://github.com/GabrielCpp/stablemate/commit/0a292052ac590fee75d583a92a93cd16dfa22e4e))
* **base-library:** refuse a criterion that says what stays the same ([af6eaba](https://github.com/GabrielCpp/stablemate/commit/af6eaba34a5d8dcee89aff3175cc626aec47c45e))
* **base-library:** send the grill seats their brief inside the prompt ([f8dda02](https://github.com/GabrielCpp/stablemate/commit/f8dda021cd580e1cb30eabb9d102b3970ea11ce4))
* **core:** give the groom workflows example a portable path ([eb37d9e](https://github.com/GabrielCpp/stablemate/commit/eb37d9ee885dec9e06feb9d38b6fe62ded707892))
* **core:** refuse a config that still sets compact_window ([6f16dce](https://github.com/GabrielCpp/stablemate/commit/6f16dce353a2bf0f7ff1984ba2cf4b3014bdfbbe))
* **farrier:** add declarative capabilities and fix Antigravity MCP tools ([4af1cc3](https://github.com/GabrielCpp/stablemate/commit/4af1cc3850de93a25384f3267600d172df788d22))
* **farrier:** keep the power out of the text a skill renders ([1d1cdf0](https://github.com/GabrielCpp/stablemate/commit/1d1cdf0a366405e10e3fd5b803fefb1766bff9a1))
* **farrier:** print an empty glob's warning on stderr ([dd22973](https://github.com/GabrielCpp/stablemate/commit/dd229739b86580bbce9cd9dd07f5d43bc68e8333))
* **farrier:** render a local instruction without its readme by default ([9c3d491](https://github.com/GabrielCpp/stablemate/commit/9c3d4911827cb1b7a672c9f428bb4d721d793a79))
* **farrier:** restamp the vendored base-library digest ([cf1f78d](https://github.com/GabrielCpp/stablemate/commit/cf1f78d12785838c1218085e9f69db7da34cb95a))
* **groom:** store a level once per change and fold it after events ([1774309](https://github.com/GabrielCpp/stablemate/commit/1774309e0f9dbbd56a76543c2243ee52399408f5))
* **ostler:** drop the path design command ([b1eda6f](https://github.com/GabrielCpp/stablemate/commit/b1eda6fc02877c9c26b13f46a17abf9bfb57bea8))
* **workflows:** restore the fixes lost when main was reset ([9939336](https://github.com/GabrielCpp/stablemate/commit/9939336accf34aa5e2abe2001b9ae7b2ce8ba205))


### Performance Improvements

* **core:** reuse repo identity cache and read git refs directly ([d49bf12](https://github.com/GabrielCpp/stablemate/commit/d49bf12192ac6b19590e6b9a7ed9dcd88cceff77))


### Code Refactoring

* **base-library:** gather the page-writing skills under docs ([8b06288](https://github.com/GabrielCpp/stablemate/commit/8b0628806bdccfc564c8cbc0863eec3d6a453df3))
* **base-library:** name the docs skills after their subject ([52f847c](https://github.com/GabrielCpp/stablemate/commit/52f847c6a52dfb51d27eb6a281e4aee4e6b0b8bd))
* **base-library:** run make lint from one lint policy ([609f29a](https://github.com/GabrielCpp/stablemate/commit/609f29ae007ce88d4e9bccee647b97dcbe91a546))
</details>

<details><summary>ostler: 9.0.0</summary>

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v8.1.0...ostler-v9.0.0) (2026-12-19)


###   BREAKING CHANGES

* **ostler:** sort a book by feature and hold it to the listed services
* **ostler:** ostler.book no longer exports Defect, and the verdict line of a run reads N pass, N fail.
* **core:** a localInstructions entry without includeReadme no longer folds in the README.md beside it. Set includeReadme: true to keep it.
* **workflows:** the flows epic-edit, story-edit, epic-author, story-author, finalize, draft, pm-review and gap-answer are gone, and a milestone whose outcome holds no numbered request line is refused.
* **ostler:** the aws extra is gone. Install boto3 beside ostler, for example with pipx inject ostler boto3.
* **ostler:** ostler book check now fails (exit 1) on screens missing sends or sends_none, unrouted asks, unlinked dependencies, and non-standalone books disconnected from the product graph.

### Features

* **base-library:** land one module for each part a design page claims ([a196971](https://github.com/GabrielCpp/stablemate/commit/a1969718d0c2e1839e1a3a80366ca2afefd56761))
* **base-library:** place a design page in go, rust and typescript ([0d8ce76](https://github.com/GabrielCpp/stablemate/commit/0d8ce760514adf848895d7f1ca6b12a0aea5d2b1))
* **core:** add groom.workflows list to home config schema ([b62a333](https://github.com/GabrielCpp/stablemate/commit/b62a33324d3bb7a6214a38cfbb061b2c9036742b))
* **core:** add one trunk lookup every tool shares ([4cd2ae6](https://github.com/GabrielCpp/stablemate/commit/4cd2ae6e0c5880c319be71b9bac5ef24cf39311a))
* **core:** ignore each story's spec folder in a new artifacts folder ([6cd978d](https://github.com/GabrielCpp/stablemate/commit/6cd978db2f70d852b5fec264b5049c40e80b31fc))
* **core:** leave the readme out of a local instruction by default ([630ea8c](https://github.com/GabrielCpp/stablemate/commit/630ea8c0648f20abd9d9af08b4734556757b3d99))
* **core:** let a repository list its services in agents.yml ([52cf6f4](https://github.com/GabrielCpp/stablemate/commit/52cf6f43f0ff7054e7d05fbcbb228359b2f5a7a6))
* **farrier:** add portable MCP hints and isolated Antigravity agents ([bef75d1](https://github.com/GabrielCpp/stablemate/commit/bef75d19b852d5a963f430b74b5d4f59fd369354))
* **ostler:** accept an epic and a story that name request lines ([ca77152](https://github.com/GabrielCpp/stablemate/commit/ca771528cd7156ed20e789570dfa36b65e043c03))
* **ostler:** add standalone ostler mcp business search server ([2e3034c](https://github.com/GabrielCpp/stablemate/commit/2e3034cf21d17f4183f699a731c114d07d5a07ca))
* **ostler:** add statically typed outcomes and generic State/Listed ([e384486](https://github.com/GabrielCpp/stablemate/commit/e38448611b2d3e73aa9c674afa2dfe2618064746))
* **ostler:** answer a page's request in the play ([5b9c351](https://github.com/GabrielCpp/stablemate/commit/5b9c351a0d6df1029b830ba2468c1dc2c853ac98))
* **ostler:** audit a book with no stamps one element at a time ([dfd1c1b](https://github.com/GabrielCpp/stablemate/commit/dfd1c1b83fd05e8c2c1f59b3c16d64ee425832bd))
* **ostler:** cut a milestone by product area ([61242f9](https://github.com/GabrielCpp/stablemate/commit/61242f9a106c16e9666f7f374070b2071be26027))
* **ostler:** extract the decisions a screen's source takes ([66371ad](https://github.com/GabrielCpp/stablemate/commit/66371ad3851d1bec9a15fec9f218ed8b2387f9e9))
* **ostler:** fail a run on a command the book leaves out ([fe2c66c](https://github.com/GabrielCpp/stablemate/commit/fe2c66cf95e1d7ddde7e597421b4464f63f2d97d))
* **ostler:** film a desktop play and keep a frame of its failing step ([dc77a3b](https://github.com/GabrielCpp/stablemate/commit/dc77a3b1963dfd0f307274857cf02f38b34491c6))
* **ostler:** find a flag the app reads through a function of its own ([a0d48bd](https://github.com/GabrielCpp/stablemate/commit/a0d48bdb2f7fa54791e44f82549fabaef6b35a55))
* **ostler:** find callers of a product book in other products ([3d7a7bf](https://github.com/GabrielCpp/stablemate/commit/3d7a7bfa0111eec4a18ddb6274a228ab1f92ebb6))
* **ostler:** gather a book's elements from one folder per feature ([490dc8e](https://github.com/GabrielCpp/stablemate/commit/490dc8e5562765433e2aa28f7a8d75da77ad177d))
* **ostler:** give a book its stand-in, bus and CLI proof unbound ([f49f7eb](https://github.com/GabrielCpp/stablemate/commit/f49f7ebc32738efb947e2afcebf6404d2a78e9ed))
* **ostler:** give a story three written sections ([a3a44dd](https://github.com/GabrielCpp/stablemate/commit/a3a44dd744bf45ea6e5e53aee27f46855eb041a5))
* **ostler:** give each journey of a play its own time limit ([5b2767b](https://github.com/GabrielCpp/stablemate/commit/5b2767b05e3a989f8b40bc9c85f364aac388f938))
* **ostler:** give each search hit its whole section with --full ([811b875](https://github.com/GabrielCpp/stablemate/commit/811b875eea00921baf4c0433e8f9fc8e73282aae))
* **ostler:** implement remediated service book format v1 ([5cfeca2](https://github.com/GabrielCpp/stablemate/commit/5cfeca289b409a082fe46c1e135efd6c2a4a586f))
* **ostler:** instantiate book elements for def result(self) ([2cc294e](https://github.com/GabrielCpp/stablemate/commit/2cc294e79ce0084c24a5bba7487417b3e00b71e6))
* **ostler:** judge a desktop phase's states from AT-SPI ([0548df8](https://github.com/GabrielCpp/stablemate/commit/0548df828caa727aada1689614eb01fd2bc0dcb6))
* **ostler:** judge the gates of a flag the app's own service holds ([93a9a21](https://github.com/GabrielCpp/stablemate/commit/93a9a21cc8c350a5eacc357f6a658a43cd1de74e))
* **ostler:** judge what a desktop app tells a screen reader ([d1014c3](https://github.com/GabrielCpp/stablemate/commit/d1014c3ea26be195ab52e36f41d4936257dd828f))
* **ostler:** judge what a flag changes by playing a cell off and on ([cf913d6](https://github.com/GabrielCpp/stablemate/commit/cf913d6bd86742ad98486ad8846c266699dee88d))
* **ostler:** keep a story's spec in its own story folder ([872e0b3](https://github.com/GabrielCpp/stablemate/commit/872e0b31f67de2d39682e9f55d3ed347d0a6070a))
* **ostler:** let a book read the name its stack gives a service ([3fe65cc](https://github.com/GabrielCpp/stablemate/commit/3fe65cc502ac84227c3683f9f997fe0ace7313b3))
* **ostler:** let a command state its answer to an unknown flag ([3a21a80](https://github.com/GabrielCpp/stablemate/commit/3a21a801ce9099a3de460313a6d50d70417bf44d))
* **ostler:** let a rule name the code it enforces ([629ae85](https://github.com/GabrielCpp/stablemate/commit/629ae8577322ee36c74cee9871d228d60de90ade))
* **ostler:** link service books into a connected cross-book graph ([6325099](https://github.com/GabrielCpp/stablemate/commit/632509931a990ff12e3beec24ba6c1c68a19158a))
* **ostler:** list inputs a screen decides on that no condition reads ([f45d63e](https://github.com/GabrielCpp/stablemate/commit/f45d63e90734a83896770cc6417b3c9eb704a76b))
* **ostler:** list outages apart from the cases to test ([bf3d30a](https://github.com/GabrielCpp/stablemate/commit/bf3d30aea12d3005412015c929decbb549446457))
* **ostler:** list the books whose screens ask a changed endpoint ([6d27449](https://github.com/GabrielCpp/stablemate/commit/6d27449bf0e7b84eefbbb9f8b9e421d41a8e57a7))
* **ostler:** list the cases of a change from what a book declares ([b609481](https://github.com/GabrielCpp/stablemate/commit/b609481c69f57bd3efb39f90df6d6d8c0efde433))
* **ostler:** list the files no element of a three-layer book reaches ([b600767](https://github.com/GabrielCpp/stablemate/commit/b6007677882b35b0c03860de6f38cf7aecb2ffc4))
* **ostler:** list what a change reaches in a three-layer book ([bfd6183](https://github.com/GabrielCpp/stablemate/commit/bfd61836546b17495a9f55029325acf258602e7e))
* **ostler:** list where a system's code tree and its pages disagree ([543a104](https://github.com/GabrielCpp/stablemate/commit/543a104418b881eb0aee241d83db35c30f2d1427))
* **ostler:** move a book into feature folders with migrate ([75cd319](https://github.com/GabrielCpp/stablemate/commit/75cd31955af0d63b54fb903731a1975c40464b0c))
* **ostler:** name a design system no folder maps to ([b683ce3](https://github.com/GabrielCpp/stablemate/commit/b683ce32416b1ca44a40faf09dce99e761dc7be8))
* **ostler:** name each line of hand wiring a book should delete ([f2ff3d9](https://github.com/GabrielCpp/stablemate/commit/f2ff3d90ef08c24daf892248ab22a5431f1f94a0))
* **ostler:** name the request a list was derived from in its note ([9df5839](https://github.com/GabrielCpp/stablemate/commit/9df58391c01d500293dc515d5a8ab2a7d05cca9b))
* **ostler:** open a page at the address its app was built for ([c7cc53e](https://github.com/GabrielCpp/stablemate/commit/c7cc53ef43a36cafa5a260ad4ad8b2efabefab36))
* **ostler:** pick in a list box the window already shows ([610fc17](https://github.com/GabrielCpp/stablemate/commit/610fc172c2d56433a469ee74842012d9944f1110))
* **ostler:** play a book that says its outcomes with result ([953ab9b](https://github.com/GabrielCpp/stablemate/commit/953ab9b4447386ddbc9297b6e9a08d7876c8114f))
* **ostler:** play a desktop app book over AT-SPI in its own session ([5bef78c](https://github.com/GabrielCpp/stablemate/commit/5bef78cadf502ef2d136e0a8ed0198d7766586b0))
* **ostler:** play a desktop book on Windows and macOS ([b86294d](https://github.com/GabrielCpp/stablemate/commit/b86294deff8d04352eda46e477fac60732e9b742))
* **ostler:** play a service's program beside its API in one book ([be63d1a](https://github.com/GabrielCpp/stablemate/commit/be63d1a3bf209bce4e0c46ee1194f7a2bc366380))
* **ostler:** play remote calls and request headers in new-form books ([141d89d](https://github.com/GabrielCpp/stablemate/commit/141d89d239df142fd10801d49d6b7f9300e9ff1a))
* **ostler:** print what a system design page demands of its code ([299abc9](https://github.com/GabrielCpp/stablemate/commit/299abc93b1a3e8207a651291259ac4e9d3e750ee))
* **ostler:** print where a repository's system design pages live ([20aa9ad](https://github.com/GabrielCpp/stablemate/commit/20aa9ad338ba43c1f972f36bf1997de38a4cf4f1))
* **ostler:** read a book in three layers and carry its side effects ([04056c8](https://github.com/GabrielCpp/stablemate/commit/04056c8642b8de9abbf901570fe3335cb365b61c))
* **ostler:** read a book's stack from its stack folder ([f3b8639](https://github.com/GabrielCpp/stablemate/commit/f3b863900fdb3f9e7756df2a98de80ea9eb03675))
* **ostler:** read the decisions of a Go endpoint and its book gaps ([d2ad501](https://github.com/GabrielCpp/stablemate/commit/d2ad5010913d893bf7bd39a0fb1af489e8e9582e))
* **ostler:** read the product pages a book sorts by feature ([96221c3](https://github.com/GabrielCpp/stablemate/commit/96221c3bb737a9daf6076527f59b60f9721b7fc7))
* **ostler:** read, check and play books in the new form ([0ab1221](https://github.com/GabrielCpp/stablemate/commit/0ab12216e55058738e70a7c82eb5fff2f8fdc3d9))
* **ostler:** record what a desktop app's hosts answer it ([38af7c5](https://github.com/GabrielCpp/stablemate/commit/38af7c54128862da0ceb64798a2825aa90109c73))
* **ostler:** report a stale three-layer book as catch-up reads it ([659b30b](https://github.com/GabrielCpp/stablemate/commit/659b30b152ac16bf40dd71e5d1dc1a0601c2b1fd))
* **ostler:** resolve a foreign record named in its owner's book ([1e51b63](https://github.com/GabrielCpp/stablemate/commit/1e51b63d304afaa62ba270ed4b13d5b34e38f65c))
* **ostler:** say which calls bring a state about and chain their ids ([1d27521](https://github.com/GabrielCpp/stablemate/commit/1d27521694f23e529ea297b0b9e514d94675568a))
* **ostler:** select the cells of the decisions a change touched ([553e3e9](https://github.com/GabrielCpp/stablemate/commit/553e3e98e210ffaac1284d9c29055a3e72b608d2))
* **ostler:** set an app's own flag through the book's arrangement ([5748fb4](https://github.com/GabrielCpp/stablemate/commit/5748fb4394ddf59b4d0b856404b271f66b500b2b))
* **ostler:** sort a book by feature and hold it to the listed services ([35993c0](https://github.com/GabrielCpp/stablemate/commit/35993c08c884f23b93cab00904d66e7644f4c59f))
* **ostler:** stamp a claim on the code of the answer it shows ([f464573](https://github.com/GabrielCpp/stablemate/commit/f4645731ffaca52fb75469821e04866aa45100d4))
* **ostler:** stamp each book claim against the code it reaches ([8ddf520](https://github.com/GabrielCpp/stablemate/commit/8ddf520cc533e21cd475ee0217c3d32c9436f153))
* **ostler:** state an object an app gives back as its sender wrote it ([e6102b3](https://github.com/GabrielCpp/stablemate/commit/e6102b32dd794c40eb6181d5afdd0650ed39efee))
* **ostler:** stop recreating containers and admit by budget ([e288c93](https://github.com/GabrielCpp/stablemate/commit/e288c9320406759ca1d669cb129aab18be23e3f9))
* **ostler:** type Actor.by calls and Answer classes in Request.expect ([ee3fa5e](https://github.com/GabrielCpp/stablemate/commit/ee3fa5eadb582f0b861fdf061c1384d3db8fc7ce))
* **ostler:** wait for room before a copy comes up beside another ([42828e4](https://github.com/GabrielCpp/stablemate/commit/42828e4a32c9a72caf99613a615c70a6afc0f01f))
* **paddock:** run benchmarks from a repo of plain-file fixtures ([73be69e](https://github.com/GabrielCpp/stablemate/commit/73be69e960e99fc17b0e35c64e9d4c14db4ef254))
* **workflows:** write a three-part story from the linked design pages ([638d636](https://github.com/GabrielCpp/stablemate/commit/638d636076287abcc502dbc9939be19535be816b))


### Bug Fixes

* **core:** give the groom workflows example a portable path ([eb37d9e](https://github.com/GabrielCpp/stablemate/commit/eb37d9ee885dec9e06feb9d38b6fe62ded707892))
* **core:** refuse a config that still sets compact_window ([6f16dce](https://github.com/GabrielCpp/stablemate/commit/6f16dce353a2bf0f7ff1984ba2cf4b3014bdfbbe))
* **ostler:** accept a command book's program as a part at bring-up ([02018d0](https://github.com/GabrielCpp/stablemate/commit/02018d0f64994bd3c20df0b3ffb661e7c4c7e1e4))
* **ostler:** accept a cover that belongs to the target's own control ([b261fb4](https://github.com/GabrielCpp/stablemate/commit/b261fb4f91ae88c2233d2c9243558dac60d7f046))
* **ostler:** allow typed OneOf words attribute on Command ([f39a5a2](https://github.com/GabrielCpp/stablemate/commit/f39a5a230d6eaa2d5e7d56b6448b9b1bcd6e762a))
* **ostler:** ask no good call of a command that only refuses ([42dff80](https://github.com/GabrielCpp/stablemate/commit/42dff809317b55c8ac60287e258bdde2d7eda376))
* **ostler:** ask no milestone of a superseded epic ([51dbe0c](https://github.com/GabrielCpp/stablemate/commit/51dbe0c177b99522a7a64f7bdd9658a7f8211a72))
* **ostler:** ask the user to install the AWS client beside ostler ([534a687](https://github.com/GabrielCpp/stablemate/commit/534a68726f6dc8364206389498d092e286aaa2bd))
* **ostler:** build without attestations to keep image ids stable ([824ac73](https://github.com/GabrielCpp/stablemate/commit/824ac73fc1caf1834252ce7c5c534910d915c5bb))
* **ostler:** do not demand a flag value a skipped journey plays ([17bc0cd](https://github.com/GabrielCpp/stablemate/commit/17bc0cd3443840dfeec70fd44fc252e8c14a2c10))
* **ostler:** draw the video pointer outside the document an app owns ([c1e87a6](https://github.com/GabrielCpp/stablemate/commit/c1e87a60891bdf49d9bdbd3d66e537aa4d1f9987))
* **ostler:** drop the path design command ([b1eda6f](https://github.com/GabrielCpp/stablemate/commit/b1eda6fc02877c9c26b13f46a17abf9bfb57bea8))
* **ostler:** end a desktop film that the system never gives ([59a3656](https://github.com/GabrielCpp/stablemate/commit/59a36568bae375c70f84bd0dc182d3532e4c1214))
* **ostler:** end a page run on Ctrl-C instead of hanging ([5a86519](https://github.com/GabrielCpp/stablemate/commit/5a86519a86199701695aca5af8d420b2e062341d))
* **ostler:** fail a run of named calls that skips a flag value they read ([48357ff](https://github.com/GabrielCpp/stablemate/commit/48357ffcd2f99aa138525547809dc8d3f3cfe461))
* **ostler:** give a run's copy to every env verb through its environment ([a588b3c](https://github.com/GabrielCpp/stablemate/commit/a588b3c9ea541cd15ad9241f2c7d83ab5863776c))
* **ostler:** give each test its own pass-times home ([540e05c](https://github.com/GabrielCpp/stablemate/commit/540e05c33d7d37f6caefb4d9260d7467672f8a9a))
* **ostler:** hear a Mac app through a plain function ([2fccf2f](https://github.com/GabrielCpp/stablemate/commit/2fccf2f3dfa5475034d4b7d88e4602435a06f23e))
* **ostler:** honor symbol ignore patterns in book affected ([ce9aab3](https://github.com/GabrielCpp/stablemate/commit/ce9aab303659af28efc85fb36669ce298190d8ab))
* **ostler:** judge a passed-on call as its owner would answer it ([09eff63](https://github.com/GabrielCpp/stablemate/commit/09eff63c5413fd2134c51e7e475a1ae08773aa25))
* **ostler:** judge an emitted event whose id a stranger chose ([0ff1190](https://github.com/GabrielCpp/stablemate/commit/0ff1190d0eb3b669063bfca76cd98cb4ff083cbc))
* **ostler:** keep a {name} slot as written in a case twin ([315e7fa](https://github.com/GabrielCpp/stablemate/commit/315e7fa472a83f7112693c3c8ad21a9d93837333))
* **ostler:** keep the design check to what the pages place ([8a6ef8a](https://github.com/GabrielCpp/stablemate/commit/8a6ef8a7f92ea0f868811eb0cc22ac4f8e61baf9))
* **ostler:** keep the prompt settings of a program the stack also runs ([219e43d](https://github.com/GabrielCpp/stablemate/commit/219e43d802a9f6f08c2cc1724f8726db56552554))
* **ostler:** leave the resources of a book to the infrastructure tool ([8372509](https://github.com/GabrielCpp/stablemate/commit/837250900b944aae15efe689ee16d8f5f95d913f))
* **ostler:** let a book run's browser wait be set from its environment ([3c46d6e](https://github.com/GabrielCpp/stablemate/commit/3c46d6e1cdff9dc8646bbb09d3a66cba04bb43fa))
* **ostler:** let a page read the date the stand-in answers with ([56cd756](https://github.com/GabrielCpp/stablemate/commit/56cd756689bbd7900114613329676fff5a132d8e))
* **ostler:** let a scene be reached by a page's answer ([342b9a5](https://github.com/GabrielCpp/stablemate/commit/342b9a59e633745b5788348e0c702d1e9ea66ce6))
* **ostler:** link a hostless endpoint to every host of its book ([89a71f9](https://github.com/GabrielCpp/stablemate/commit/89a71f98d4b2b5d3f6238a749d58b04da5cf63fe))
* **ostler:** link a list to the table that keeps its records ([e9a4c35](https://github.com/GabrielCpp/stablemate/commit/e9a4c35f68175df4b76330f5bd957cfda91d1125))
* **ostler:** list each case at the address its element's kind names ([2404fd8](https://github.com/GabrielCpp/stablemate/commit/2404fd82ff6cb85b01047d650749491efb56be7c))
* **ostler:** load the book on Windows, which has no os.uname ([62f6752](https://github.com/GabrielCpp/stablemate/commit/62f675210fdc93a5d37006cc2061b890a424e1b1))
* **ostler:** mint an id from the member repository's prefix ([794f39d](https://github.com/GabrielCpp/stablemate/commit/794f39d8ce35ea43c01882e71a83f8bf6e15b93f))
* **ostler:** name the failed step and leased copy in the gate ([8ffc21b](https://github.com/GabrielCpp/stablemate/commit/8ffc21b98178c9e0d32a8593aa6d770718d2cca5))
* **ostler:** note resources a play cannot compare off AWS ([da78dc8](https://github.com/GabrielCpp/stablemate/commit/da78dc8c6c097bad53915e60473d7beac226254f))
* **ostler:** owe no accepted play to an action every answer refuses ([c70713b](https://github.com/GabrielCpp/stablemate/commit/c70713b2ac9f6ce21d703c9d88b17044bec0827f))
* **ostler:** press a Mac's modifier keys as a keyboard does ([7a85e2b](https://github.com/GabrielCpp/stablemate/commit/7a85e2ba480178b9dc1ab3ade8a898f2b0285045))
* **ostler:** press Windows keys by place and keep the listener alive ([9933c60](https://github.com/GabrielCpp/stablemate/commit/9933c60881f3de0b0be87193f6ee662c59db9bfc))
* **ostler:** print a book's refusal as an error, not an ostler defect ([dfe5d6f](https://github.com/GabrielCpp/stablemate/commit/dfe5d6feb54069430b71b2b8f11554c90cf4565a))
* **ostler:** read each element's text by its kind in book search ([6f93366](https://github.com/GabrielCpp/stablemate/commit/6f933662d521a9e608dad7179a6f6b143725cb80))
* **ostler:** read only handler decisions in the Go endpoint pass ([839cf0d](https://github.com/GabrielCpp/stablemate/commit/839cf0d33e8c5e518a63a7cb8202f431d2dfd0a9))
* **ostler:** refuse a book's missing import at the line that imports it ([41172f9](https://github.com/GabrielCpp/stablemate/commit/41172f9c6448102ad61bf060c72b0778a117bb74))
* **ostler:** refuse dependency settings that env up never reads ([27c41b9](https://github.com/GabrielCpp/stablemate/commit/27c41b909f1367b11a799a9e809a37cfc3a271ad))
* **ostler:** refuse the flags a new-form book does not read ([4e85757](https://github.com/GabrielCpp/stablemate/commit/4e8575701669fb7558ebf00f43a829bc43e38edb))
* **ostler:** report a stack that is not up as an error, not a defect ([51dd22c](https://github.com/GabrielCpp/stablemate/commit/51dd22c564dd4407eb4bffdc5523ee2465efd21c))
* **ostler:** say once that no folder maps to a system ([5caed74](https://github.com/GabrielCpp/stablemate/commit/5caed7482fb151f0eb26e2767c53c21a679b9219))
* **ostler:** scan for flags only under the book's roots ([5578b59](https://github.com/GabrielCpp/stablemate/commit/5578b5970e5b980c28082184799f7d7c5577a2a1))
* **ostler:** scroll a covered target to the centre before judging it ([86e8501](https://github.com/GabrielCpp/stablemate/commit/86e8501dcf1dcfcac033855c98b3cb44a2d5793f))
* **ostler:** search the milestones of every product ([4765d20](https://github.com/GabrielCpp/stablemate/commit/4765d200e94e495c1d2f4e5a6d92e18997df10f0))
* **ostler:** see changes to files a rule's source names outside roots ([c370923](https://github.com/GabrielCpp/stablemate/commit/c370923468993dbb765c2e2783ac2ec4eddacfd7))
* **ostler:** select a journey by a named action-free interaction ([fb883bc](https://github.com/GabrielCpp/stablemate/commit/fb883bc5ace0a369d54840c98652248c05b4c518))
* **ostler:** sign a recorded journey's page back in as its person ([14ab504](https://github.com/GabrielCpp/stablemate/commit/14ab504ece6281991ee554dd296309b90519cb36))
* **ostler:** start an owner's book with its own backstage ([c4d425c](https://github.com/GabrielCpp/stablemate/commit/c4d425caf5747abb387539be724ae34ecf17d760))
* **ostler:** stop noting the shared files a book imports ([852c370](https://github.com/GabrielCpp/stablemate/commit/852c37035b73a475cf33af8ce655f2f0a25973ed))
* **ostler:** stream compose stderr live while keeping its tail ([967935e](https://github.com/GabrielCpp/stablemate/commit/967935e2d1091f58731c53a5eed0aa6548a1f8aa))
* **ostler:** sweep labelled leftovers after compose down ([6b6722d](https://github.com/GabrielCpp/stablemate/commit/6b6722d700009fcbb1fb3f20bf0b8c0deb5da699))
* **ostler:** wait for a passing cover before calling a target covered ([1332b8c](https://github.com/GabrielCpp/stablemate/commit/1332b8cf122959ee3ac09cf625cec072eaf819ca))
* tweak devices ([cc37ce0](https://github.com/GabrielCpp/stablemate/commit/cc37ce0c0ff8f450724697ed396134eed14e75e4))


### Performance Improvements

* **core:** reuse repo identity cache and read git refs directly ([d49bf12](https://github.com/GabrielCpp/stablemate/commit/d49bf12192ac6b19590e6b9a7ed9dcd88cceff77))
* **ostler:** read a desktop window in batches ([f858f1e](https://github.com/GabrielCpp/stablemate/commit/f858f1ec4f417b2c8a01236e557d2d811ca6a18c))
* **ostler:** reuse urllib opener across book HTTP requests ([49aeb03](https://github.com/GabrielCpp/stablemate/commit/49aeb03cb32fdacde6539424049750950d053861))


### Code Refactoring

* **ostler:** drop the known defect from the book format ([4e32556](https://github.com/GabrielCpp/stablemate/commit/4e32556151bde20ab8dae29598f6d3d40f8320ba))
* **ostler:** keep one dependent-books field in the affected report ([629a2f7](https://github.com/GabrielCpp/stablemate/commit/629a2f715c39b9c4e3e4e9bcea687d4d8ea42d3e))
* **ostler:** move shared run helpers out of conftest ([2c7e7c0](https://github.com/GabrielCpp/stablemate/commit/2c7e7c0f11a0d5421d81c01444150eb8b987a392))
* **ostler:** move the frontmatter value reads out of the model ([0ea65cd](https://github.com/GabrielCpp/stablemate/commit/0ea65cd4033e537001317f74277f379399b1b16d))
* **ostler:** read a repository's base from the shared trunk lookup ([505ba52](https://github.com/GabrielCpp/stablemate/commit/505ba52b9e2481eef49612ef9d0e52af5a0a15a8))
* **ostler:** share the node driver between device and desktop books ([7b04a19](https://github.com/GabrielCpp/stablemate/commit/7b04a195824f9e5b110d61cf216fcbb82a3213c4))
* **ostler:** split two long files to meet the length gate ([f2624b0](https://github.com/GabrielCpp/stablemate/commit/f2624b05652c9135efb0c494904846b4fc8bb2ab))
* **workflows:** rebuild author as two judged splits ([ddfab3f](https://github.com/GabrielCpp/stablemate/commit/ddfab3f9af791c84290939d20836c4a4ca6fd4ec))
</details>

<details><summary>groom: 3.0.0</summary>

## [3.0.0](https://github.com/GabrielCpp/stablemate/compare/groom-v2.4.0...groom-v3.0.0) (2026-12-19)


###   BREAKING CHANGES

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
</details>

<details><summary>saddlebag: 6.0.0</summary>

## [6.0.0](https://github.com/GabrielCpp/stablemate/compare/saddlebag-v5.0.0...saddlebag-v6.0.0) (2026-12-19)


###   BREAKING CHANGES

* **core:** a localInstructions entry without includeReadme no longer folds in the README.md beside it. Set includeReadme: true to keep it.

### Features

* **core:** add groom.workflows list to home config schema ([b62a333](https://github.com/GabrielCpp/stablemate/commit/b62a33324d3bb7a6214a38cfbb061b2c9036742b))
* **core:** add one trunk lookup every tool shares ([4cd2ae6](https://github.com/GabrielCpp/stablemate/commit/4cd2ae6e0c5880c319be71b9bac5ef24cf39311a))
* **core:** ignore each story's spec folder in a new artifacts folder ([6cd978d](https://github.com/GabrielCpp/stablemate/commit/6cd978db2f70d852b5fec264b5049c40e80b31fc))
* **core:** leave the readme out of a local instruction by default ([630ea8c](https://github.com/GabrielCpp/stablemate/commit/630ea8c0648f20abd9d9af08b4734556757b3d99))
* **core:** let a repository list its services in agents.yml ([52cf6f4](https://github.com/GabrielCpp/stablemate/commit/52cf6f43f0ff7054e7d05fbcbb228359b2f5a7a6))
* **farrier:** add portable MCP hints and isolated Antigravity agents ([bef75d1](https://github.com/GabrielCpp/stablemate/commit/bef75d19b852d5a963f430b74b5d4f59fd369354))
* **ostler:** print where a repository's system design pages live ([20aa9ad](https://github.com/GabrielCpp/stablemate/commit/20aa9ad338ba43c1f972f36bf1997de38a4cf4f1))


### Bug Fixes

* **core:** give the groom workflows example a portable path ([eb37d9e](https://github.com/GabrielCpp/stablemate/commit/eb37d9ee885dec9e06feb9d38b6fe62ded707892))
* **core:** refuse a config that still sets compact_window ([6f16dce](https://github.com/GabrielCpp/stablemate/commit/6f16dce353a2bf0f7ff1984ba2cf4b3014bdfbbe))
* **ostler:** drop the path design command ([b1eda6f](https://github.com/GabrielCpp/stablemate/commit/b1eda6fc02877c9c26b13f46a17abf9bfb57bea8))


### Performance Improvements

* **core:** reuse repo identity cache and read git refs directly ([d49bf12](https://github.com/GabrielCpp/stablemate/commit/d49bf12192ac6b19590e6b9a7ed9dcd88cceff77))
* **saddlebag:** wake daemon accept loop immediately on stop ([161e291](https://github.com/GabrielCpp/stablemate/commit/161e291dfd66c28bc939070e94cd485effe441b5))
</details>

<details><summary>stablemate: 1.0.0</summary>

## [1.0.0](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.3.1...stablemate-v1.0.0) (2026-12-19)


###   BREAKING CHANGES

* **workflows:** the flows epic-edit, story-edit, epic-author, story-author, finalize, draft, pm-review and gap-answer are gone, and a milestone whose outcome holds no numbered request line is refused.

### Bug Fixes

* **stablemate:** require ostler 9.0.0 ([eacdd1c](https://github.com/GabrielCpp/stablemate/commit/eacdd1ca7547b201729d4349ea4eb37997e1d516))
* **stablemate:** require stablemate-groom 3.0.0 ([0802da2](https://github.com/GabrielCpp/stablemate/commit/0802da2b71d89f40f7295582d4159f675ff01b17))
* **stablemate:** require the newest release of each tool ([40c6307](https://github.com/GabrielCpp/stablemate/commit/40c6307096d65349cd6ef7917564af6667c6fbce))


### Code Refactoring

* **workflows:** move launch code into coder launch ([7de3536](https://github.com/GabrielCpp/stablemate/commit/7de3536764b59c4ca8a4bee0bc95b49d43412871))
* **workflows:** rebuild author as two judged splits ([ddfab3f](https://github.com/GabrielCpp/stablemate/commit/ddfab3f9af791c84290939d20836c4a4ca6fd4ec))
</details>

---
This PR was generated with [Release Please](https://github.com/googleapis/release-please). See [documentation](https://github.com/googleapis/release-please#release-please).