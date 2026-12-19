# Changelog

## [9.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v8.1.0...ostler-v9.0.0) (2026-12-19)


### ⚠ BREAKING CHANGES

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

## [8.1.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v8.0.0...ostler-v8.1.0) (2026-11-30)


### Features

* **ostler:** forbid hardcoded ids and cloud resources in books ([131f4dd](https://github.com/GabrielCpp/stablemate/commit/131f4dddd79152e396d2e762b7ef761e6e3378c9))
* **ostler:** judge conditional action emissions on pre-action state ([4147cf7](https://github.com/GabrielCpp/stablemate/commit/4147cf7fb2b258b91324b4be2bc187edb180ab5f))
* **ostler:** list publishes no action emits in book missing ([1f5e5de](https://github.com/GabrielCpp/stablemate/commit/1f5e5de130c90eea82760171662710f8d26ba5df))
* **ostler:** search books, pages and docs from one index ([030a5c6](https://github.com/GabrielCpp/stablemate/commit/030a5c667aa09ed1e086e7a634fe47b5fe553f13))


### Bug Fixes

* **ostler:** canonicalize buffered tap events against their own event schema ([9f8ac14](https://github.com/GabrielCpp/stablemate/commit/9f8ac14fa7a951faccfc252fb0442fc29f37fa69))
* **ostler:** count citation uses across book files in the url rule ([54fc337](https://github.com/GabrielCpp/stablemate/commit/54fc3377762582cbf7c2e12bc076e1b3a53f7c81))
* **ostler:** import Event where the runner names it ([770fdf7](https://github.com/GabrielCpp/stablemate/commit/770fdf76c0cb8525c89357adf4599df131e19801))
* **ostler:** scope action discovery to package boundary and skip emits_when on refusals ([fd8f8aa](https://github.com/GabrielCpp/stablemate/commit/fd8f8aabf09935db9b1121ddb45d368c8b53004f))
* **ostler:** skip XML namespaces in the hardcoded-url rule ([8333bb4](https://github.com/GabrielCpp/stablemate/commit/8333bb4113bf89d32f9e7c45e64c8646ad5b45f8))

## [8.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v7.0.0...ostler-v8.0.0) (2026-11-27)


### ⚠ BREAKING CHANGES

* **farrier:** agents.<harness>.skills_from is refused on every harness but claude, and claude may only name codex, antigravity or pi. Write codex: true and claude: {skills_from: codex} instead.

### Features

* **base-library:** give book writers one whole worked example ([7b9d695](https://github.com/GabrielCpp/stablemate/commit/7b9d695ce40a0bbad7e08ef816b78ca8feea4c1a))
* **core:** add the per-user farrier state dir helper ([16bcf6f](https://github.com/GabrielCpp/stablemate/commit/16bcf6fc23f33bd614222e0e7d9e793bdc3915b5))
* **core:** expand environment variables in home config paths ([5060f82](https://github.com/GabrielCpp/stablemate/commit/5060f824957d2b65240548686dc3fbf7898573af))
* **farrier:** land codex repo prompts as name-only skills ([4b9f044](https://github.com/GabrielCpp/stablemate/commit/4b9f044bb92af8fa696416abe158b6734c12d647))
* **farrier:** link only claude skills, to .agents/skills ([339e627](https://github.com/GabrielCpp/stablemate/commit/339e6274401fe51048f412d03f3b871b01787a69))
* **ostler:** find a tab and an image on a screen by role ([e973d2d](https://github.com/GabrielCpp/stablemate/commit/e973d2dd7290074de533f7c77b07fe730a024c5f))
* **ostler:** judge a screen's phases under a condition and a viewport ([da57f89](https://github.com/GabrielCpp/stablemate/commit/da57f8907c97360727c3a3e49568fd673fb29db4))
* **ostler:** let a select state why its choices are unlisted ([e762706](https://github.com/GabrielCpp/stablemate/commit/e762706867c582b41cd2c6bf09d0b6ad14bc1da0))
* **ostler:** let a stack address carry its own host name ([328b2e1](https://github.com/GabrielCpp/stablemate/commit/328b2e1361021a4695bfe1a7f0567606b13775ce))
* **ostler:** play the stack environment under a lease ([be0a85e](https://github.com/GabrielCpp/stablemate/commit/be0a85e5f37adf9b6886b4ff194c00c78237e23c))
* **workhorse:** run workflow turns on Antigravity ([64e2094](https://github.com/GabrielCpp/stablemate/commit/64e2094c76d9dcc5810fc0c954180367175b9f90))


### Bug Fixes

* add static checks for hardcoded environment ([fd049e7](https://github.com/GabrielCpp/stablemate/commit/fd049e748ea135b026e182ae8bd4fbe138174329))
* **ostler:** ask no answer of a surface for an outside event ([622b79e](https://github.com/GabrielCpp/stablemate/commit/622b79e168f2a301746c9e221f6b8fa4409091b6))
* **ostler:** judge only requests to the environment's own hosts ([d8fcd6a](https://github.com/GabrielCpp/stablemate/commit/d8fcd6a89a031dea638e2d90be7d4a759f7d6fd9))
* **ostler:** keep the active python interpreter under saddlebag ([5720e74](https://github.com/GabrielCpp/stablemate/commit/5720e7470cce46e43f630486a3745488375d1997))
* **ostler:** lock the shared browser without fcntl on windows ([3e0c93c](https://github.com/GabrielCpp/stablemate/commit/3e0c93c123cda47e6b125e0e48d4d69c45e9f6e4))
* **ostler:** read a redirect as an answer instead of following it ([e7fef49](https://github.com/GabrielCpp/stablemate/commit/e7fef49048e6e26507ee021b01cf3910c1913afe))
* **ostler:** read a split book's shared decisions from every surface ([bf762a8](https://github.com/GabrielCpp/stablemate/commit/bf762a8f2dd24239143d51ccccb862cce25a53c5))
* **ostler:** read maestro mcp inspect_screen schema replies ([40989cc](https://github.com/GabrielCpp/stablemate/commit/40989cc4d3a442dcc47377452c07722df2b3063e))
* **ostler:** report a milestone the checkout's product does not read ([9f74ed0](https://github.com/GabrielCpp/stablemate/commit/9f74ed08d163de20a9c5bd601c60e73f87c5a40e))
* **ostler:** start both values of an input pair from a fresh world ([8a4339d](https://github.com/GabrielCpp/stablemate/commit/8a4339da73a9cffaa7b0b348c628b449409cf531))
* **ostler:** type the inert book parts in the lease test ([16ea938](https://github.com/GabrielCpp/stablemate/commit/16ea93819380b01199bface68301eed645ba26c1))


### Code Refactoring

* **farrier:** stop writing the agents-context manifests ([7769eb1](https://github.com/GabrielCpp/stablemate/commit/7769eb1cd896acd9babc6bb404d1992b584417db))
* **ostler:** bring eight files back under their length ceilings ([e37b8c0](https://github.com/GabrielCpp/stablemate/commit/e37b8c0477269d176f1b94c20c7f4e2762ea4975))
* **ostler:** keep the runner and twins tests under length limits ([0420bdd](https://github.com/GabrielCpp/stablemate/commit/0420bddca4287c8c51393a6df6662d7582360ccf))

## [7.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v6.1.0...ostler-v7.0.0) (2026-11-25)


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

## [6.1.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v6.0.0...ostler-v6.1.0) (2026-11-25)


### Features

* **core:** add a portable pid_alive and pid_start_token ([27131bf](https://github.com/GabrielCpp/stablemate/commit/27131bf10221a51c60eea6a78d978a91aabb0a65))


### Bug Fixes

* **core:** find a book when the artifacts dir is a linked worktree ([3c341dd](https://github.com/GabrielCpp/stablemate/commit/3c341dd8944fbe0c31e469256b3acb0cc5650835))
* **ostler:** merge same-named elements and skip deleted files in stale ([3161066](https://github.com/GabrielCpp/stablemate/commit/31610663807e38b60a2535d0787be97cbf7614a3))
* **ostler:** name child books and scope book checks to one product ([e2012af](https://github.com/GabrielCpp/stablemate/commit/e2012aff579584472a71a221aca812d960cae236))
* **ostler:** probe holders and stack owners without /proc ([93d8091](https://github.com/GabrielCpp/stablemate/commit/93d809178256ac64d84eaead2acd9001add1a34d))
* **ostler:** replay outside steps when finding an input base ([45deda9](https://github.com/GabrielCpp/stablemate/commit/45deda90a330a95d3bc0877536123b5ed63ddf15))
* **workflows:** keep a timed tool in the run's process group ([88d2ec0](https://github.com/GabrielCpp/stablemate/commit/88d2ec02dde4c756bc3726d8f268c77100f6cd59))


### Code Refactoring

* **ostler:** split book http into focused modules ([2a4a081](https://github.com/GabrielCpp/stablemate/commit/2a4a081c61e0001d5ed0e8de25040b068e4c58a7))
* **ostler:** split the qa harness into sibling modules ([b46b7d4](https://github.com/GabrielCpp/stablemate/commit/b46b7d42fadd9ec3a517c911aa647b1a485f5db3))

## [6.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v5.0.0...ostler-v6.0.0) (2026-11-24)


### ⚠ BREAKING CHANGES

* **ostler:** the decisions add command, the ADR store and the API methods decision_add and propose_decision are removed with no replacement. Write the decision file or the product page by hand.
* **ostler:** book run --fresh-data exits 1 where the book states no reload and runs on no managed copy. It used to warn and play on the old data.
* **ostler:** Screen.reached_from is removed. State leads_to on the interaction that opens the screen, or inside on a screen another one hosts.
* **core:** QaTool, QaTable.tools and HomeConfig.qa_tools are removed from the schema.
* **ostler:** ostler qa tools list is removed, and the qa tools preflight no longer runs.
* **ostler:** `ostler todo` and Ostler.todo, todo_add, todo_prune, todo_reorder and epics_index are gone. ostler no longer reads or writes docs/epics/index.md, and layout apply no longer repoints it.
* **ostler:** a shelf holding `NNNN-slug` epic folders refuses every command until `ostler layout apply` renames them.

### Features

* **core:** let a power tier name its compaction window ([0e06e1d](https://github.com/GabrielCpp/stablemate/commit/0e06e1de7fc328a2c4dea65918bffc250995ec99))
* **core:** name the folder of a repository's service books ([1796703](https://github.com/GabrielCpp/stablemate/commit/1796703bf800844e3d0b2b36fb20e08f0f04b80c))
* **core:** open and land a book branch in the artifacts repository ([5a7a818](https://github.com/GabrielCpp/stablemate/commit/5a7a818447780f8d6b9202c6461333cb253d4c7f))
* **core:** resolve the book home from agents.yml and the artifacts repo ([b94c7f9](https://github.com/GabrielCpp/stablemate/commit/b94c7f9609aa52312206f58bc651c73ca791cef4))
* **farrier:** merge library settings files into ~/.claude/settings.json ([3e134f1](https://github.com/GabrielCpp/stablemate/commit/3e134f1d44ab0833e39cd5305b3d909cdc03aaae))
* **farrier:** ship the base library inside the farrier wheel ([9c71dba](https://github.com/GabrielCpp/stablemate/commit/9c71dba3f1a202a3c5fd470c82305e56f4461e6d))
* **ostler:** add Watched, the model row of a watched file ([ab62dcc](https://github.com/GabrielCpp/stablemate/commit/ab62dcc035aca74b442d282cab5718056eb1bf49))
* **ostler:** fail a play on what a book states and never plays ([0f93c00](https://github.com/GabrielCpp/stablemate/commit/0f93c00b8bc5d5d90cff13fb6b8b4fad8cf129d3))
* **ostler:** filter list by the repo that minted the epics ([5263bd7](https://github.com/GabrielCpp/stablemate/commit/5263bd732d4907efec99e87cdb48ad21c0bfb4ec))
* **ostler:** follow which code mentions a change to name its plays ([9f570e2](https://github.com/GabrielCpp/stablemate/commit/9f570e2e3b59741f587d66b402b5793a9d009791))
* **ostler:** give a QA scenario a wall-clock ceiling ([b30ed4d](https://github.com/GabrielCpp/stablemate/commit/b30ed4d938cab14effceff7fe0ebe02ed907ec60))
* **ostler:** keep milestones and designs under their product ([036f150](https://github.com/GabrielCpp/stablemate/commit/036f15033dc2f39649f63c604a55f8f755ed9639))
* **ostler:** let a book describe a system outside the repository ([2982938](https://github.com/GabrielCpp/stablemate/commit/2982938d2105be0b54cf47edd331f911ee63e30e))
* **ostler:** let a stack fixture name the code repository ([bf09b71](https://github.com/GabrielCpp/stablemate/commit/bf09b710b4e9ee13631d6c8dcfb3c6c7c0db9510))
* **ostler:** let a stack's secrets file name the code repository ([ad95b9a](https://github.com/GabrielCpp/stablemate/commit/ad95b9ad92a33631611ad60ee883b78c18a89142))
* **ostler:** let an object hold itself with Itself ([a348290](https://github.com/GabrielCpp/stablemate/commit/a3482909113677e30737c18b8faa09bd264f903d))
* **ostler:** list milestone epics by id and refuse incomplete epics ([967a24d](https://github.com/GabrielCpp/stablemate/commit/967a24d8ca24bb108cfd04f361e470caa4e09994))
* **ostler:** list the fields a play saw with one value only ([1186efd](https://github.com/GabrielCpp/stablemate/commit/1186efd5a5cc8b17aaa3c57b2331225a07a4ef5f))
* **ostler:** list the files a book needs to load ([8c9793f](https://github.com/GabrielCpp/stablemate/commit/8c9793f555e2384c0876f7bfc781251bc76a1a08))
* **ostler:** list the product book per product ([f3327f6](https://github.com/GabrielCpp/stablemate/commit/f3327f620c1412f6278df9a6f37fd4d6dbd45860))
* **ostler:** list what a book states and no play exercised ([caa1b9b](https://github.com/GabrielCpp/stablemate/commit/caa1b9b4751f7624a7d36a55dec3547a87837e4c))
* **ostler:** move a book into its repository folder ([e75062b](https://github.com/GabrielCpp/stablemate/commit/e75062b70937ffd7def181cd113b3b65861b3af6))
* **ostler:** name epic and story folders by their ids ([136ae76](https://github.com/GabrielCpp/stablemate/commit/136ae7630fd458b586c2bd7c415f906451c34b88))
* **ostler:** name the plays a code change calls for ([b6d70a6](https://github.com/GabrielCpp/stablemate/commit/b6d70a6694f317979eb460d289261f575f216d5b))
* **ostler:** open and land a book branch from the command line ([2c497b9](https://github.com/GabrielCpp/stablemate/commit/2c497b954c2e79ea73cb6ade6b354f746dd82734))
* **ostler:** order the work by milestones and drop the epics queue ([be9527d](https://github.com/GabrielCpp/stablemate/commit/be9527d144416db14a5ee2b85d0d30416ff0973f))
* **ostler:** read product, team and company books beside services ([a5ae8fe](https://github.com/GabrielCpp/stablemate/commit/a5ae8fe2f81ec551a0c6dfe62f1889411ba18f34))
* **ostler:** read stale and verified from a story's own commits ([94ba52c](https://github.com/GabrielCpp/stablemate/commit/94ba52ca923c74c633a58c2218dca37f01a2ad94))
* **ostler:** record who owns an environment copy and prune strays ([a1b1eb0](https://github.com/GabrielCpp/stablemate/commit/a1b1eb01688ec3d33ad248cc09628a5b4896c140))
* **ostler:** reload a book's data before a play that asks for it ([e671920](https://github.com/GabrielCpp/stablemate/commit/e671920d0760c64e7cd99c14225d3135e6102058))
* **ostler:** render environments with the code checkout ([a9cab2a](https://github.com/GabrielCpp/stablemate/commit/a9cab2a7f5c3321bde5530b3dba55619760de589))
* **ostler:** reset a copy to the data it started with ([d4ccfc9](https://github.com/GabrielCpp/stablemate/commit/d4ccfc941e83de3880fe5db683a33c4ffd6dc4f0))
* **ostler:** resolve the book home through core, keep this repo in repo ([bfec193](https://github.com/GabrielCpp/stablemate/commit/bfec193f768b7bdffa7753a6ccc29da18c29f823))
* **ostler:** say progress on stderr and end a run on its verdict ([73ba625](https://github.com/GabrielCpp/stablemate/commit/73ba6257d4e2d50b813a00760cb9c17af34dfb7d))
* **ostler:** search business pages beside the service books ([660e488](https://github.com/GabrielCpp/stablemate/commit/660e488a7185c5ffbefae1e528a9d193b6474008))
* **ostler:** select a story's plays from its own commits ([b25e5e0](https://github.com/GabrielCpp/stablemate/commit/b25e5e089f72c8998555e887bdd0bd00728801b9))
* **ostler:** select plays from the book changes a story makes ([bf10409](https://github.com/GabrielCpp/stablemate/commit/bf10409d242bdde9c85225f44fda40d1f8c44efd))
* **ostler:** select the plays of what uses a changed book name ([7056a0f](https://github.com/GabrielCpp/stablemate/commit/7056a0f247c8b1c9b6cdd35ab5f508b3ee0b1b9b))
* **ostler:** share one headless chromium across a machine's runs ([1615695](https://github.com/GabrielCpp/stablemate/commit/161569587ed05c98216189de696ed8918ce1d3a6))
* **ostler:** state how each screen is reached and play it ([cab53d2](https://github.com/GabrielCpp/stablemate/commit/cab53d2ee36b431ead01afae4c553ef83a19e240))
* **ostler:** tell what a story plays from what its change reaches ([813a23a](https://github.com/GabrielCpp/stablemate/commit/813a23a607e0010c461a1f88b4234afd571f9a57))
* **ostler:** try each input on an endpoint that passes the call on ([c9c4213](https://github.com/GabrielCpp/stablemate/commit/c9c42131943d5c78598a80bb2eab6be3b91eba5e))
* **ostler:** type a page token and compare it by presence ([750a25b](https://github.com/GabrielCpp/stablemate/commit/750a25b99032457e13e2d0fee5fcc5ea80f943d5))


### Bug Fixes

* **core:** let a test forget remembered warnings and cached reads ([1bfe2c5](https://github.com/GabrielCpp/stablemate/commit/1bfe2c5557c5968cdbe793c6d9e8615e7b9f47e4))
* **ostler:** bind a mentioned name to the file that defines it ([07ac7f0](https://github.com/GabrielCpp/stablemate/commit/07ac7f06535151fec7a1985a7d346b7cd81cff16))
* **ostler:** file decisions and ADRs in the artifacts folder ([2a04f82](https://github.com/GabrielCpp/stablemate/commit/2a04f8286b3de0f0cf50ab2005b2f51dc77cf831))
* **ostler:** judge a linked worktree's old layout by its main checkout ([1cfbad8](https://github.com/GabrielCpp/stablemate/commit/1cfbad8f5f4aa5509c94a03dfeb22ea58581a76d))
* **ostler:** judge only the epics the repo minted in doctor ([5ca5e61](https://github.com/GabrielCpp/stablemate/commit/5ca5e61be80378dd0074dc28ca7991568895d0fa))
* **ostler:** keep one blank line under a rewritten section ([df2d1d7](https://github.com/GabrielCpp/stablemate/commit/df2d1d7817cbb365c84f1dc9ae99c2f3526f01a5))
* **ostler:** keep the addresses of a copy across a reset ([d6e4187](https://github.com/GabrielCpp/stablemate/commit/d6e41877c607427bfa2e920585bc229f9d4d21c0))
* **ostler:** keep the book index in the user cache ([32fd21d](https://github.com/GabrielCpp/stablemate/commit/32fd21d18bdcd771638a672f246e6ebe776b8a67))
* **ostler:** keep the witness report's never-seen list bounded ([b6b5ea4](https://github.com/GabrielCpp/stablemate/commit/b6b5ea472b80c24b1c83a8ad4626465c850f5b1b))
* **ostler:** leave out actions an earlier import of the book left behind ([a21fbb8](https://github.com/GabrielCpp/stablemate/commit/a21fbb8edb306661807d636b6fe6a5c6301a8a03))
* **ostler:** let a record call for the whole book only when touched ([1fb04fc](https://github.com/GabrielCpp/stablemate/commit/1fb04fca51546212d54e3a5d9c4c7020086c1dcb))
* **ostler:** list a copy with finished one-shot jobs as running ([c243063](https://github.com/GabrielCpp/stablemate/commit/c243063c880307c7d2a8a4ac6cc03afe36d5c52f))
* **ostler:** list an element no play reaches, keep the plan narrow ([a31844c](https://github.com/GabrielCpp/stablemate/commit/a31844cc3844bcc6d96ec088af0b74474f3997cb))
* **ostler:** load only the stacks of the repositories a command knows ([1b17877](https://github.com/GabrielCpp/stablemate/commit/1b178777c4a351836c7eb0fce03bd58015fffe27))
* **ostler:** match a form action a screen sends without a crash ([1121017](https://github.com/GabrielCpp/stablemate/commit/1121017f05ad0003cec8e4029ed9590b7fd95651))
* **ostler:** name a stack copy after its code repository ([3c65e8f](https://github.com/GabrielCpp/stablemate/commit/3c65e8ff84bc5acac6ac84f30d80d0d067761a68))
* **ostler:** read a milestone's books from the known repositories ([c0196f8](https://github.com/GabrielCpp/stablemate/commit/c0196f835ad298e6aa63617305b04d198b4175fd))
* **ostler:** read a repo secrets file from the main checkout ([c0d06fa](https://github.com/GabrielCpp/stablemate/commit/c0d06fa834c89a54956a023bccc45f6f0cf25023))
* **ostler:** read no book from a book root with no services folder ([cf2b855](https://github.com/GabrielCpp/stablemate/commit/cf2b855496717e41795a012669c51e00189bcf9a))
* **ostler:** read product pages from the book branch ([16034db](https://github.com/GabrielCpp/stablemate/commit/16034dbf7e6310c9c66d0518dcfbc7f669999b57))
* **ostler:** read service books one repository folder deep ([a4803d3](https://github.com/GabrielCpp/stablemate/commit/a4803d3e2722cdd4deec99e45736b5756261b4eb))
* **ostler:** read stacks and milestone books per repository folder ([31dea3a](https://github.com/GabrielCpp/stablemate/commit/31dea3ae08b109992dc1d56265a31651f43ccbad))
* **ostler:** read the code checkout when a book's root is its own tree ([49afcac](https://github.com/GabrielCpp/stablemate/commit/49afcac60219eb0e8d3fa4843deb27619831d605))
* **ostler:** register the reader's exit hook on first use, not on load ([65b85cd](https://github.com/GabrielCpp/stablemate/commit/65b85cd6098c5d0fd9a6560a2ea1787a6794b41e))
* **ostler:** report a screen component named name as a finding ([9b6d810](https://github.com/GabrielCpp/stablemate/commit/9b6d81015d349326a4f658448b7114568b764c86))
* **ostler:** report a step that crashed with an empty message ([ad7daae](https://github.com/GabrielCpp/stablemate/commit/ad7daae36fdff19ac75b886748a3149d97531b79))
* **ostler:** report shelf files in doctor --path instead of crashing ([3622e3e](https://github.com/GabrielCpp/stablemate/commit/3622e3e7a10ef8647a88462abcbef95072f6da03))
* **ostler:** return to the caller's folder after book -C ([2db2e6a](https://github.com/GabrielCpp/stablemate/commit/2db2e6aca188b6e2622928ff2251ac218bce9b41))
* **ostler:** say what shows that a book of an outside system still holds ([facdc45](https://github.com/GabrielCpp/stablemate/commit/facdc4543f3a1ad6b7aaa4e3fccd7c7ad27e0178))
* **ostler:** take back the short story ids ostler prints ([958bd35](https://github.com/GabrielCpp/stablemate/commit/958bd35ff4c22fa7dd7c87b8292bc9cb3bd315b6))
* **ostler:** write a book report to a temp folder by default ([597119a](https://github.com/GabrielCpp/stablemate/commit/597119a812b0a4d42c29961b91da11b5bb43ae13))


### Performance Improvements

* keep a folder's repository identity while its git layout holds ([0a31568](https://github.com/GabrielCpp/stablemate/commit/0a31568c543351e4b2b2be60b33ca686a3835fa2))
* **ostler:** compute the index epoch's fixed inputs once per process ([24c02ac](https://github.com/GabrielCpp/stablemate/commit/24c02ac045e4923b0125a9ceaff2afc46cb6c855))
* **ostler:** place frozen callers before playwright walks the stack ([1170bd4](https://github.com/GabrielCpp/stablemate/commit/1170bd4fe1fccc0028d3e1b3b70c4af92b4fcc18))
* **ostler:** search a large book by decoding only the rows a term hits ([d6a99a5](https://github.com/GabrielCpp/stablemate/commit/d6a99a5d9f4a1063528d0873e8ead99c46629f06))


### Code Refactoring

* **core:** drop config.book_home for books.book_home ([5086eb5](https://github.com/GabrielCpp/stablemate/commit/5086eb5268247be2ab8ee7eefe9675ef62d9f0f7))
* **core:** drop the qa tools keys from both config schemas ([bd68e8c](https://github.com/GabrielCpp/stablemate/commit/bd68e8c9f4826cc155bf7c2bb31d7b81ad1a9c93))
* **ostler:** keep one decision store, the service book ([a3e6785](https://github.com/GabrielCpp/stablemate/commit/a3e6785abec79a52c2ee0a239944671b7e6b5bf4))
* **ostler:** run a qa tool from PATH with no opt-in ([ed25516](https://github.com/GabrielCpp/stablemate/commit/ed255169adf5e83fa17d775f8c56ad23192cb464))

## [5.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v4.0.0...ostler-v5.0.0) (2026-10-29)


### ⚠ BREAKING CHANGES

* **ostler:** an artifacts dir holding backlog/ or adr/, or a docs home holding docs/epics/, is refused until it is moved. For an artifacts dir holding backlog/ only, ostler prints:   git -C <artifacts> mv backlog backlogs   git -C <artifacts> rm -r --cached backlogs Epics print mkdir -p <artifacts>/epics then a move of each docs/epics/<name> to <artifacts>/epics/<name>, and each adr/<file> prints a move to <docs home>/docs/adrs/<slug>/adr.md. ostler register close, import and file no longer commit, and Ostler.propose_decision takes a slug.

### Features

* **core:** ignore the untracked artifacts shelves by name ([969c315](https://github.com/GabrielCpp/stablemate/commit/969c31556490dd78f770ab44b676765a76ec328c))
* **core:** name the member of the repository holding a folder ([d7042f8](https://github.com/GabrielCpp/stablemate/commit/d7042f81453365a270d5bcd99ff667d12fa73258))
* **ostler:** describe outside systems as resources a scenario borrows ([812158a](https://github.com/GabrielCpp/stablemate/commit/812158a6ed8f17266d6aa7d3a5e946979b50c88f))
* **ostler:** file decisions by name with decisions add ([c229e90](https://github.com/GabrielCpp/stablemate/commit/c229e904d91a3e968ba282cbd9f5f7d786a89581))
* **ostler:** hold back scenarios whose fixture keeps failing to build ([66734c7](https://github.com/GabrielCpp/stablemate/commit/66734c7f75c1c0c2a1890b7f23b9b8b33208a163))
* **ostler:** move a dotenv onto its environment page ([98c2a02](https://github.com/GabrielCpp/stablemate/commit/98c2a02e48cd3d40811dd34f52bc4e741eb92084))
* **ostler:** move the register, ADRs and epics out of tracked paths ([6d6a2b7](https://github.com/GabrielCpp/stablemate/commit/6d6a2b7f756efb3645253b2651c6bec98b4072e8))
* **ostler:** rank search hits with a full-text index over every root ([a112c6d](https://github.com/GabrielCpp/stablemate/commit/a112c6df331211159e840a01fa2710c93d2f5b67))
* **ostler:** read provenance checkouts from every workspace ([3fd81e9](https://github.com/GabrielCpp/stablemate/commit/3fd81e937493a410add9efc6ee22d0c27c60ab39))
* **ostler:** rebuild a qa packet from the inputs it recorded ([35174d9](https://github.com/GabrielCpp/stablemate/commit/35174d9364255ffc063d21b2ba251f1878e56bec))
* **ostler:** refuse a text check on a field in doctor ([40710f2](https://github.com/GabrielCpp/stablemate/commit/40710f2e852ccb3724846a1c2e30ea6ce0a99d0d))
* **ostler:** run a command under an environment page's variables ([7bcaa6f](https://github.com/GabrielCpp/stablemate/commit/7bcaa6f128f5fff173387e0588a5fcdebec76a81))
* **ostler:** show what the phone drew when a check fails ([7df71f5](https://github.com/GabrielCpp/stablemate/commit/7df71f5eef5aaa98a2ea201d3f989547cbf6da81))
* **ostler:** stamp a symbol citation on its declaration, not its file ([320980e](https://github.com/GabrielCpp/stablemate/commit/320980e2ef7f7697bbc826bd1c93fbaf006e1cac))
* **ostler:** state a story's fixtures from its qa plan ([b914f4a](https://github.com/GabrielCpp/stablemate/commit/b914f4a63dd8d76faf8ff4091ed04b36acaa4236))


### Bug Fixes

* **ostler:** check what a phone field holds ([e1803aa](https://github.com/GabrielCpp/stablemate/commit/e1803aa30e4fe016dc898fb6b880c2e7c8fd7bfd))
* **ostler:** find a phone control by the first part of its reading ([6b78982](https://github.com/GabrielCpp/stablemate/commit/6b78982c203ed7d8758ad5beb5b571cdb0c48685))
* **ostler:** find a phone element in any part of a merged reading ([1c1b0cc](https://github.com/GabrielCpp/stablemate/commit/1c1b0cc5931ca5ba1efd57587f0edcf972d0c3b0))
* **ostler:** judge a phone state over the whole scrollable screen ([76ba09e](https://github.com/GabrielCpp/stablemate/commit/76ba09e7d701615497f218ea7bd3c24e61d13bce))
* **ostler:** keep a phone drag exact where a row is unique ([5f1b118](https://github.com/GabrielCpp/stablemate/commit/5f1b118bbb864e956447b3fa6cd0308bb6c76b10))
* **ostler:** kill a scenario whole when it passes the memory cap ([2588a2a](https://github.com/GabrielCpp/stablemate/commit/2588a2aba00dc93b4763e67c5d690697f19e588e))
* **ostler:** let a name template hole match empty text ([ae121ee](https://github.com/GabrielCpp/stablemate/commit/ae121ee22b94ac58fcf36bd923a0521c7d928378))
* **ostler:** let the phone finish a recording before pulling it ([e22eb94](https://github.com/GabrielCpp/stablemate/commit/e22eb94d0450338d3769742f60a58a620929a5a1))
* **ostler:** measure a phone drag from rows that share a name ([7072a45](https://github.com/GabrielCpp/stablemate/commit/7072a45ec5162bf48f712006a32b906165b05a24))
* **ostler:** name the plan as the repair for a stale-plan finding ([05a9d8e](https://github.com/GabrielCpp/stablemate/commit/05a9d8e18c39b1a89f6de7705d9e005181f90b2f))
* **ostler:** perform a phone interaction's acts and then its trigger ([13ab7da](https://github.com/GabrielCpp/stablemate/commit/13ab7dafee51bb79fc89db182d7e923854a82052))
* **ostler:** read book values on the phone the way the browser does ([faa1958](https://github.com/GabrielCpp/stablemate/commit/faa195894cac29151cffd8810d6d4185347bfaab))
* **ostler:** record a crashed scenario's stop line, not its stack ([d11b267](https://github.com/GabrielCpp/stablemate/commit/d11b267f73c652bb09b04e8f7d9c323a995ea962))
* **ostler:** release the device before a maestro flow runs ([bebcd51](https://github.com/GabrielCpp/stablemate/commit/bebcd5130e0fcfee2e2997fef4816d1ad83094e9))
* **ostler:** search a phone control above the viewport too ([8124539](https://github.com/GabrielCpp/stablemate/commit/812453940ad45676d60efe8761fee0dc6b2af906))
* **ostler:** stamp the lease holder only on the copy the lease names ([48b98a0](https://github.com/GabrielCpp/stablemate/commit/48b98a0697b2032cb286036e1dd06b7747df0ece))
* **ostler:** stop stale-context findings from ordering a hand rebuild ([c5591ff](https://github.com/GabrielCpp/stablemate/commit/c5591ff75c1af1ad3d8f23a729fb141831483121))
* **ostler:** treat repo-root dotfiles as tooling in qa context ([de805c3](https://github.com/GabrielCpp/stablemate/commit/de805c3f6c3e93061ce986cc63d3dc5bb6e8255a))
* **ostler:** wait for the app to draw before the first phone scroll ([e779212](https://github.com/GabrielCpp/stablemate/commit/e7792123dae2c96c143ff30017070c7e18fb23f6))


### Performance Improvements

* **ostler:** read a scanned phone screen through the resident maestro ([8a09eef](https://github.com/GabrielCpp/stablemate/commit/8a09eef66e138937698cc1d08cb5e40c9b7aa976))
* **ostler:** read the phone screen through one resident maestro ([3674f22](https://github.com/GabrielCpp/stablemate/commit/3674f221ddac2144736e74a6e1381f7aececae3d))

## [4.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v3.0.0...ostler-v4.0.0) (2026-10-26)


### ⚠ BREAKING CHANGES

* **ostler:** `path spec`, `path story`, `path branch`, `create spec`, `update story`, `delete story`, `set-status`, `conflict`, `unblock`, `edit settle-review` and `vet --story` take the story id. `path story` takes one argument. `Ostler.story_path(story)`, `Ostler.branch(ref, epic=)` and `Ostler.story(story_id)` change signature, and a slug given to any of them returns an error.
* **ostler:** the `externalKey` story frontmatter field is no longer read; write the tracker key as the story's `id` instead.
* **ostler:** Ostler.backlog, Ostler.backlog_file, Ostler.backlog_adopt, path.backlog_path and path.backlog_path_in are removed, and so is the --source-bullet seed flag. A seed that still carries a sourceBullet line parses, and nothing writes one.
* **ostler:** a flat docs/milestones/<slug>.md file is not loaded. Doctor reports it as legacy-milestone-file. Move it to docs/milestones/<slug>/milestone.md.
* docRoots is not read. Ostler doctor reports removed-doc-roots for a config that still carries the key.
* .code-workspace files and AGENT_PARAM_WORKSPACE_FILE are no longer read. The docs_path input is gone too.
* books are read from docs/services only. A repository that still has docs/features must run `ostler okf migrate` or rename the folder.
* **ostler:** a repository with specs under docs/specs and no docRoots.specs config no longer finds them. Move them to <artifacts_dir>/specs/<story id>/, or set docRoots.specs to docs/specs. Slug-named spec folders are no longer read.

### Features

* **core:** add a per-user artifacts folder to the home config ([16b7924](https://github.com/GabrielCpp/stablemate/commit/16b79242f1168941efce7548da756021a7fe4e1d))
* **core:** add the paddock_dir home config key ([b00ab00](https://github.com/GabrielCpp/stablemate/commit/b00ab00b98d8cd841219b5c05f1b246f41ffd45c))
* **core:** ignore every session-owned folder in the artifacts repo ([ba13779](https://github.com/GabrielCpp/stablemate/commit/ba137791e26418211a72d07201e72e7161fc2960))
* name multi-repo workspaces in the home config ([bf14ddd](https://github.com/GabrielCpp/stablemate/commit/bf14dddaa308cae4c697e4ba7418e36eced12e62))
* **ostler:** add an intercept flow bullet that rewrites a response ([517568c](https://github.com/GabrielCpp/stablemate/commit/517568cb99113b6457d2e499ab3bd0e9d90fccb5))
* **ostler:** add the grpc-server and rpc node types ([5a8ed4f](https://github.com/GabrielCpp/stablemate/commit/5a8ed4f9f2d5059f7d6ae6d292af4c449efe9f36))
* **ostler:** bring a mobile runbook's device up beside a served copy ([f50bb5c](https://github.com/GabrielCpp/stablemate/commit/f50bb5c257331e24345948a3c13913a3408f49a8))
* **ostler:** call an rpc from a qa scenario through grpcurl ([5f032ca](https://github.com/GabrielCpp/stablemate/commit/5f032ca83106a8a33f5c8930a11a10e810658d52))
* **ostler:** cap each qa scenario's memory and cpu ([2171f5a](https://github.com/GabrielCpp/stablemate/commit/2171f5aa90bcbdd848b385742e382e8940f6b35c))
* **ostler:** capture network at the browser context with an initiator ([f671150](https://github.com/GabrielCpp/stablemate/commit/f671150e723a7a2ea3fdc98a4d7d2be9ddc56674))
* **ostler:** check a fixture file only when its set is loaded ([ae167e9](https://github.com/GabrielCpp/stablemate/commit/ae167e9d8a0e49d8a97b0cd3efa462992be22659))
* **ostler:** check a grpc book's rpc pages against its proto contract ([cae2b80](https://github.com/GabrielCpp/stablemate/commit/cae2b8043ae7c961a9d6a02417a011cf2c18c43c))
* **ostler:** check a server's endpoints against its proto routes ([1ce44f1](https://github.com/GabrielCpp/stablemate/commit/1ce44f18c382660af6d52fb0b690d78d8c2c3701))
* **ostler:** check each command-line step where it runs ([604eff5](https://github.com/GabrielCpp/stablemate/commit/604eff5eb1e36408bdedaffbc372c4331e107b1c))
* **ostler:** close debt records with a status and a reason ([a746137](https://github.com/GabrielCpp/stablemate/commit/a74613740377a731b9e4a7aa950c6353ee5cfa04))
* **ostler:** file records by hand and import an old backlog list ([44a8feb](https://github.com/GabrielCpp/stablemate/commit/44a8febd53f91cbad38c29adc80726610263cc69))
* **ostler:** keep a seed's sourceRecord key ([5a96389](https://github.com/GabrielCpp/stablemate/commit/5a963892d2861c6735845ef14666667d7052ef31))
* **ostler:** keep other books' services when env up names one book ([7d58e53](https://github.com/GabrielCpp/stablemate/commit/7d58e53f46cae66ab8c632e9b725e392110df26c))
* **ostler:** keep story specs in the user's artifacts folder ([c95c726](https://github.com/GabrielCpp/stablemate/commit/c95c7260af8c72bfb7ae617f7f725ca1d5b252bc))
* **ostler:** let a path filter compare a number with &lt; &lt;= &gt; &gt;= and != ([d81ac4a](https://github.com/GabrielCpp/stablemate/commit/d81ac4a3f64f7859abe9ac4f018b97176c4455c0))
* **ostler:** let a runbook drive a grpc server ([c8cd1b5](https://github.com/GabrielCpp/stablemate/commit/c8cd1b5c7231a09150deefaff5af00e8ec570318))
* **ostler:** let invoke set the command's environment ([76e6d0c](https://github.com/GabrielCpp/stablemate/commit/76e6d0c8acf4e09bb083b56e32788e450fda5636))
* **ostler:** load milestones from a folder and check their readiness ([1f92b8d](https://github.com/GabrielCpp/stablemate/commit/1f92b8d73f38dc8dec92a169a32265de9fb8fab0))
* **ostler:** name the launch screen of a signed-in mobile fixture ([8fa176d](https://github.com/GabrielCpp/stablemate/commit/8fa176df3ee04dc58f1111cb78bbf69ee75079e1))
* **ostler:** name what holds a shared copy's fixed host port ([d6767cb](https://github.com/GabrielCpp/stablemate/commit/d6767cbec68492e0e780ff343a7e4a7bcdb9ed61))
* **ostler:** propose decisions that bind their evidence records ([066bde9](https://github.com/GabrielCpp/stablemate/commit/066bde9790a0b62b43bb25628926a8aa165019bf))
* **ostler:** prove what a server stream delivers ([73df4a0](https://github.com/GabrielCpp/stablemate/commit/73df4a0510b5c29dbb1e08d4b5486f87e01b4243))
* **ostler:** read a claim's condition back before its checks ([6872b3c](https://github.com/GabrielCpp/stablemate/commit/6872b3c67aea632a1d5f3bd75710bfcf80714c02))
* **ostler:** read a claim's condition in interactions and journeys ([d3025b5](https://github.com/GabrielCpp/stablemate/commit/d3025b5986a8fbb133c6471bb73ae3c6856220e5))
* **ostler:** read a story's services and name the UI books ([2496c1d](https://github.com/GabrielCpp/stablemate/commit/2496c1d7cc018d6e07df259e5d3a575ce6e5b15b))
* **ostler:** read stack secrets through saddlebag ([0dbdd12](https://github.com/GabrielCpp/stablemate/commit/0dbdd127c912ad7948702973117216547181da99))
* **ostler:** read which book claims each qa scenario covers ([fbe34ab](https://github.com/GabrielCpp/stablemate/commit/fbe34ab0432dc70b620c8ea6849109508ac6dc4d))
* **ostler:** resolve a repo:// working directory through the workspace ([a902ed8](https://github.com/GabrielCpp/stablemate/commit/a902ed8b8f24abc4ced88b1b5451f0928c65c55d))
* **ostler:** shelve debt records in the artifacts repo ([d89cd1b](https://github.com/GabrielCpp/stablemate/commit/d89cd1b5f5bd62daae37da4f04971bd9451c24d6))
* **ostler:** show a template the fixture sets a bring-up loads ([119577d](https://github.com/GabrielCpp/stablemate/commit/119577dd43828c5182b1a289f311247a0e861d0a))
* **ostler:** take the story id, never the slug, in every command ([9b3b71a](https://github.com/GabrielCpp/stablemate/commit/9b3b71a66325e8fb6204b67bc0106d4e3b068d6c))
* **ostler:** treat a story id as an opaque string and drop externalKey ([441c06e](https://github.com/GabrielCpp/stablemate/commit/441c06eb39f1b8e90a671aae29555a9e89582975))
* **ostler:** wait for a grpc server and mint its secrets at bring-up ([7de81ae](https://github.com/GabrielCpp/stablemate/commit/7de81ae006c40a8b6d3d413ecb44e44d3ba9bb30))


### Bug Fixes

* **ostler:** ask a timed-out scenario's group to stop before killing it ([8d81d6d](https://github.com/GabrielCpp/stablemate/commit/8d81d6d992816d2534e06d82b6a262d3d3c6f9b4))
* **ostler:** count a key that leaves the page as activating its control ([035c50b](https://github.com/GabrielCpp/stablemate/commit/035c50b9957028e4e73491a62eec0f2ed493692f))
* **ostler:** count a key that opens the next page as activating it ([469ef16](https://github.com/GabrielCpp/stablemate/commit/469ef16a1cabeca135922042371538a564f13600))
* **ostler:** drop the milestone excuses the census corpus outgrew ([6d9f51d](https://github.com/GabrielCpp/stablemate/commit/6d9f51da930fd53d74d7c3109544257aa76e0ed0))
* **ostler:** file each vet's photograph under its own name ([4146ae6](https://github.com/GabrielCpp/stablemate/commit/4146ae6dc403a7f8c6667de97971a777bf433c40))
* **ostler:** find a role selector by the element that owns the role ([9d6cd05](https://github.com/GabrielCpp/stablemate/commit/9d6cd0558980940728665b635d7a5979ecf16367))
* **ostler:** find a status or alert by the label it carries ([bbdd46d](https://github.com/GabrielCpp/stablemate/commit/bbdd46da232fe54ca8cb3cb17b13c840074ef983))
* **ostler:** find a worktree-only book's fixture in the main checkout ([9d446a6](https://github.com/GabrielCpp/stablemate/commit/9d446a62791bae8c3900c5c0a7cca74b50d57d06))
* **ostler:** give a journey step on a cli page the cli driver ([d92e6a8](https://github.com/GabrielCpp/stablemate/commit/d92e6a8805da0747e83787062cad457b7498b7fb))
* **ostler:** give a repository on the empty tree no base commit ([2d10540](https://github.com/GabrielCpp/stablemate/commit/2d10540e60d1b0211fbe47dfa65c4817128b4a00))
* **ostler:** judge a settle's ceiling from the last reading it got ([064f894](https://github.com/GabrielCpp/stablemate/commit/064f8944c1af6254d1efc0785a93435af5179677))
* **ostler:** keep full ids inside printed paths ([994d130](https://github.com/GabrielCpp/stablemate/commit/994d1304edca9cae5681ef0904c2d0bc292de096))
* **ostler:** keep git in scenario copies and name a missing address book ([8335fc9](https://github.com/GabrielCpp/stablemate/commit/8335fc9c1f0ebff51732912a91afe8a6a89613f0))
* **ostler:** keep the screen a sign-in left past a data-only fixture ([fd942ff](https://github.com/GabrielCpp/stablemate/commit/fd942ff23348f01c6f85ef809a99a08fca9370bc))
* **ostler:** let a fixture's launch screen win over those it needs ([c44ba33](https://github.com/GabrielCpp/stablemate/commit/c44ba33db8d84ceff9033ead017b5334facb8649))
* **ostler:** let a screen's own sign-in replace one from a screen before ([ea58bee](https://github.com/GabrielCpp/stablemate/commit/ea58bee40f0f6cc44019de21badbecf7859eb007))
* **ostler:** match a testID address against the bare id a device mints ([6590104](https://github.com/GabrielCpp/stablemate/commit/65901040a1e271007a084ef961c88b57fd5b93cf))
* **ostler:** name the shared copy to commands run against it ([e6d45e7](https://github.com/GabrielCpp/stablemate/commit/e6d45e7121237cc1775f0345759c50fbe26136a8))
* **ostler:** read a device flow's hidden verdict as the subject's absence ([2dd8cfe](https://github.com/GabrielCpp/stablemate/commit/2dd8cfec5d01867ac1ef87a435f0eec190fb8cc0))
* **ostler:** read a response's status without needing its body ([68122dc](https://github.com/GabrielCpp/stablemate/commit/68122dc0538dbec49e9fa4eaaf6174587e8586b3))
* **ostler:** read qa tool opt-ins across a workspace's members ([0ffa4b1](https://github.com/GabrielCpp/stablemate/commit/0ffa4b1fd66dec593e7a052160f6235401cbb472))
* **ostler:** record the name a device node announces in its census ([4f6df71](https://github.com/GabrielCpp/stablemate/commit/4f6df71926ba3ee15c74a5140dd3e98105b527de))
* **ostler:** retire the maestro session a killed scenario leaves behind ([f797eaa](https://github.com/GabrielCpp/stablemate/commit/f797eaaf6c530f72c38f33a607d6b2811f5d4822))
* **ostler:** run a backend-less mobile runbook's prepare steps ([752f6e5](https://github.com/GabrielCpp/stablemate/commit/752f6e597c87c24de1abb8e1be4b9f0a26660bf5))
* **ostler:** say no android device is attached before probing the app ([1e92302](https://github.com/GabrielCpp/stablemate/commit/1e9230202df042a2d85427a25e0023ddae104842))
* **ostler:** scroll a device control into view before tapping or asserting it ([b363a9c](https://github.com/GabrielCpp/stablemate/commit/b363a9c70d4c1289acb92aa842b5ff02c42d8259))
* **ostler:** send a check on a cli node to the command it belongs on ([5f4e26c](https://github.com/GabrielCpp/stablemate/commit/5f4e26ce554ea9e92c311fbb81e462124cd0b616))
* **ostler:** share one decoded copy of each file a tree read holds ([d503571](https://github.com/GabrielCpp/stablemate/commit/d5035714e7dc78411c40d91336c321883f3fca51))
* **ostler:** skip epic-without-milestone for an epic of follow-ups ([63288fd](https://github.com/GabrielCpp/stablemate/commit/63288fd6df694188e631189fa62824d0f3eac4ae))
* **ostler:** stop a settle waiting on a request the browser gave up on ([eecafaf](https://github.com/GabrielCpp/stablemate/commit/eecafaf747f24ddadeea04189000ff58313f65aa))
* **ostler:** stop requiring a mockup for every ui journey ([b8d68ee](https://github.com/GabrielCpp/stablemate/commit/b8d68ee503b18b29dc94ba1fc14231880ce921a1))
* **ostler:** take a device flow's verdict as its visible reading ([24f9f87](https://github.com/GabrielCpp/stablemate/commit/24f9f87092fc8db40fc60b00bdf8c94292f34e11))
* **ostler:** time a scenario out on silence, not on wall time ([f0ca5bf](https://github.com/GabrielCpp/stablemate/commit/f0ca5bfc3512f918808dc3b29359dba2daa0e9f3))
* **ostler:** vet the screen a state walk settles on ([9c456b7](https://github.com/GabrielCpp/stablemate/commit/9c456b7601fb700fb3fa7cc11abeb4d9c2d8461d))
* **ostler:** wait for a launch to finish when its address is held ([585c577](https://github.com/GabrielCpp/stablemate/commit/585c577ba9cad3c56878418d209e26414e9ff3da))
* **workhorse:** render a confined turn's prompt from the skills it loads ([4c08080](https://github.com/GabrielCpp/stablemate/commit/4c0808024b561f009360ca51c076f42e833f41fc))


### Performance Improvements

* **ostler:** parse each source and page text once per doctor pass ([5263997](https://github.com/GabrielCpp/stablemate/commit/526399731755a90bf69be43730ba36cbbbbd8b4f))


### Code Refactoring

* fix document locations and drop docRoots ([66fc17c](https://github.com/GabrielCpp/stablemate/commit/66fc17c7e3ea82ba72e0d052e5b06a072558ec11))
* move the book root from docs/features to docs/services ([9c14166](https://github.com/GabrielCpp/stablemate/commit/9c141662047ead9a9ed398a21477b62223db9ef0))
* **ostler:** delete the bullet-list backlog grammar ([ff5e0ae](https://github.com/GabrielCpp/stablemate/commit/ff5e0aef7f04d04dfb196b916e60df4a4e481dba))
* **ostler:** keep the shared test plumbing in a testing package ([ca90ee3](https://github.com/GabrielCpp/stablemate/commit/ca90ee3f079117faa771a94218e1b4d8701b6db4))

## [3.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v2.0.0...ostler-v3.0.0) (2026-10-15)


### ⚠ BREAKING CHANGES

* **ostler:** a stack.yml outside ops/, a book-level secrets: naming a saddlebag environment and render: are refused. `env check` names the new shape for each.

### Features

* **core:** resolve a profile's subagent delegates ([e23e098](https://github.com/GabrielCpp/stablemate/commit/e23e0985759e2f934e1e27b4606b770b7a52b08b))
* **farrier:** fetch the base library at farrier's release tag ([a28fa96](https://github.com/GabrielCpp/stablemate/commit/a28fa969e3fb41c53a46152cf0c1234e0a351b54))
* **ostler:** answer a browser dialog an interaction declares ([d19a91a](https://github.com/GabrielCpp/stablemate/commit/d19a91a53a7e038f16b84b11a5579161bfa131b4))
* **ostler:** arrange a chosen file with the upload act ([724d0b7](https://github.com/GabrielCpp/stablemate/commit/724d0b74578b73183d2b1e107902529ea6c79db8))
* **ostler:** arrange the fixture a screen's guard links ([ef1ebc3](https://github.com/GabrielCpp/stablemate/commit/ef1ebc3f2c5cb97f48812de0c4cdd2074da90589))
* **ostler:** block a run at the scenario after the app stops serving ([5cadb6f](https://github.com/GabrielCpp/stablemate/commit/5cadb6fcf6c1648ce1c8b1d89b9009ff029f3c60))
* **ostler:** bring a book's stack.yml copy up through qa stack ([9f295f4](https://github.com/GabrielCpp/stablemate/commit/9f295f4299b89965b192d51e94b9b08cf7a6bf7d))
* **ostler:** carve a page past 64 KiB onto fragment pages ([f8604e2](https://github.com/GabrielCpp/stablemate/commit/f8604e2a66067df3da5bd3611b1e6f5553ace282))
* **ostler:** check a downloaded file and perform an upload trigger ([bcd15a6](https://github.com/GabrielCpp/stablemate/commit/bcd15a652af294b3f016a2f9d79d7a5c4ba4357e))
* **ostler:** check an element's attribute and where keyboard focus sits ([db44dad](https://github.com/GabrielCpp/stablemate/commit/db44dad53c0709abd7e64be65f83386e32fbbe34))
* **ostler:** check every declared screen state no flow stops at ([e2688f3](https://github.com/GabrielCpp/stablemate/commit/e2688f3097a5f634c958a46137d2ad53d4f87315))
* **ostler:** check every http step's answer before the next request ([dee98cb](https://github.com/GabrielCpp/stablemate/commit/dee98cb00b93724a99fa3052e6f8c52678f2123d))
* **ostler:** check that a page no longer shows a control ([e9068ad](https://github.com/GabrielCpp/stablemate/commit/e9068ad835e11a476f5e98ec5c03472c3e902a35))
* **ostler:** check what a form field holds ([26e34c7](https://github.com/GabrielCpp/stablemate/commit/26e34c72bd6838ab1bb068aa5bbdd21425f8b3a1))
* **ostler:** count the shown elements in a visible claim ([ea5291b](https://github.com/GabrielCpp/stablemate/commit/ea5291b7b57a395d2219a01d6b6bc60b9465d471))
* **ostler:** flag a fixture that arranges an element's identity alone ([83ca77d](https://github.com/GabrielCpp/stablemate/commit/83ca77d439a1a0dfaf1b9cf1864bd9fee63b3685))
* **ostler:** flag stateless screens and acts with no stop after ([8790668](https://github.com/GabrielCpp/stablemate/commit/87906683b32453368d972af0bd82d72157974a70))
* **ostler:** give each endpoint a page of its own beside its server ([2861f04](https://github.com/GabrielCpp/stablemate/commit/2861f041cb8e101fd6256e9f954882507695855e))
* **ostler:** hold a screen state to the data its walk arranged ([8df0a3b](https://github.com/GabrielCpp/stablemate/commit/8df0a3bdaa5d1afd41971d176238a76148edc054))
* **ostler:** hold a stack's lease from the book a run's story cites ([fd01907](https://github.com/GabrielCpp/stablemate/commit/fd01907e8b05bed712f173a57b89555f76304708))
* **ostler:** hold steps, outcomes and writes to what a walk checks ([82f2b78](https://github.com/GabrielCpp/stablemate/commit/82f2b78b788d7a47159dca810098c93f6e4e4d1f))
* **ostler:** let a book lap prove a real web and api app ([f8d44d6](https://github.com/GabrielCpp/stablemate/commit/f8d44d67522b5993a670ec7449a202ccb6d5ca53))
* **ostler:** let a book send a POST with no body ([9de2ebc](https://github.com/GabrielCpp/stablemate/commit/9de2ebcae36a539a0c20d01245ffeeeb5282ac5d))
* **ostler:** let a scenario fixture start the server it talks to ([8c5398a](https://github.com/GabrielCpp/stablemate/commit/8c5398a908981ed71de07453211d863d3846b732))
* **ostler:** let an http walk step expect a refusal case it links ([f60d69e](https://github.com/GabrielCpp/stablemate/commit/f60d69e401dc004ae789f61f688d18db4db96df8))
* **ostler:** list an epic's open stories and settle a lead's answers ([d5d660a](https://github.com/GabrielCpp/stablemate/commit/d5d660aa98559fff4af4c4ebc03fc24b05083352))
* **ostler:** open an address as a flow step or an arranged act ([61554ad](https://github.com/GabrielCpp/stablemate/commit/61554ad57dccff69f820b24ed366af3c9c52acdd))
* **ostler:** perform a back or print trigger on the browser itself ([1b5ebde](https://github.com/GabrielCpp/stablemate/commit/1b5ebdef7ad1bc09ae574e00d608309f30e69670))
* **ostler:** perform a load or navigate trigger by arriving ([5833f2b](https://github.com/GabrielCpp/stablemate/commit/5833f2b82ec50963ed26f0d40690b76b1fae525c))
* **ostler:** perform a paste or a drop trigger with its payload ([2fd78a9](https://github.com/GabrielCpp/stablemate/commit/2fd78a9f9da14f048e1f827a92d3fbe0937cba7a))
* **ostler:** read a record back after a route moves it ([a1b74e2](https://github.com/GabrielCpp/stablemate/commit/a1b74e2a98ed02df9e937af2b4a7d5fa6da89d56))
* **ostler:** read a run's stack addresses from its address book ([606feb3](https://github.com/GabrielCpp/stablemate/commit/606feb316440d32e29b88898d3833239a8119279))
* **ostler:** read the address, browser storage and clipboard in claims ([cd5e44f](https://github.com/GabrielCpp/stablemate/commit/cd5e44fb2e83247ca4e5a5670958999a629c1f0d))
* **ostler:** read the page title, console and requests in claims ([d19cfd2](https://github.com/GabrielCpp/stablemate/commit/d19cfd28b891433f1d0af1d9bfee9982bd4451ac))
* **ostler:** read the stack from ops/ with one secret source ([f848ad5](https://github.com/GabrielCpp/stablemate/commit/f848ad5093b7d4f51d7039eacdca6a7b2337e282))
* **ostler:** reclaim a copy whose holding run is gone ([6a7261c](https://github.com/GabrielCpp/stablemate/commit/6a7261c67c32ce5364dacb944c9c65c431fe1f69))
* **ostler:** record how long each book fixture took to build ([32d6db6](https://github.com/GabrielCpp/stablemate/commit/32d6db6035c449dbeae32994130d721b8ca2efcb))
* **ostler:** refuse a fixture probe that asks about this machine ([ec3cf9b](https://github.com/GabrielCpp/stablemate/commit/ec3cf9b0e607dd7fbec661a3699d93b667e6f15d))
* **ostler:** render and run a local copy of the books' stack ([97ff8f0](https://github.com/GabrielCpp/stablemate/commit/97ff8f0e7fadf14abbc1a67a95aec3b941e65d46))
* **ostler:** report a claim a writer hid inside an html comment ([8588b72](https://github.com/GabrielCpp/stablemate/commit/8588b72a80150dc506cc4ba11fc9ed0492bb07dd))
* **ostler:** report an endpoint written inline on its server page ([c60abf5](https://github.com/GabrielCpp/stablemate/commit/c60abf5f3486049e269a6009f107bd5104ee33fd))
* **ostler:** report one check pinned under several claims ([d04668a](https://github.com/GabrielCpp/stablemate/commit/d04668a014e28627ce7f3b2cb8c8ab0515c4b2e8))
* **ostler:** report stack.yml problems in doctor ([c9e75c8](https://github.com/GabrielCpp/stablemate/commit/c9e75c8d11453f0cdfa11f1d18b5a8578c3003fd))
* **ostler:** report two stacks serving one address ([591d9f1](https://github.com/GabrielCpp/stablemate/commit/591d9f16f10dbf7836abf89202c4df9290bd0c6d))
* **ostler:** resolve fixture references in the values a web act types ([b3405b1](https://github.com/GabrielCpp/stablemate/commit/b3405b13cdefc4efd2159dc0f31652b680b3843d))
* **ostler:** send the key or text a press or fill trigger names ([7f92229](https://github.com/GabrielCpp/stablemate/commit/7f9222967be48eebe8288a78bc4a8af542310a6c))
* **ostler:** share passages of api calls across http flows ([d5d29a5](https://github.com/GabrielCpp/stablemate/commit/d5d29a5b8897bdb4b3ff3d333e912a66fc15a1d8))
* **ostler:** sign a browser in from a fixture's steps ([5513970](https://github.com/GabrielCpp/stablemate/commit/5513970a147f7be833846a90c5853ea9bde19330))
* **ostler:** state what each check observes in a plan ([70e813e](https://github.com/GabrielCpp/stablemate/commit/70e813e16a99f632efe11916089354c8fc39c9a9))
* **ostler:** stop a run when one failure repeats across pages ([eb27e6b](https://github.com/GabrielCpp/stablemate/commit/eb27e6bbe5bd2605923418db13bc9975b5d50c13))
* **ostler:** wait for and check a screen state at a device flow stop ([277c012](https://github.com/GabrielCpp/stablemate/commit/277c01257807287d2ec2c34b128578160be1a05a))
* **ostler:** wait for and check a screen state where a web flow stops ([286ead7](https://github.com/GabrielCpp/stablemate/commit/286ead71079380f79591b3b45e7b1fa8a63fad36))
* **ostler:** walk every move and data state a book declares ([08f2988](https://github.com/GabrielCpp/stablemate/commit/08f2988b164d32cba853ca7051e5e2fdbf9373fa))
* **ostler:** walk passages between screen states and check joints ([84e699e](https://github.com/GabrielCpp/stablemate/commit/84e699ef396fe9da178bcebbfb93a408c1acf42b))


### Bug Fixes

* **ostler:** accept a fixture under a when guard as its arrangement ([8bae65c](https://github.com/GabrielCpp/stablemate/commit/8bae65c077db30ced21d533a78032e7dab760f4b))
* **ostler:** accept a status check whose route states a query string ([875483f](https://github.com/GabrielCpp/stablemate/commit/875483f92fe5bd714eef0e40396673f64a6445ef))
* **ostler:** accept the plan the compiler writes in qa validate ([f47ca4a](https://github.com/GabrielCpp/stablemate/commit/f47ca4a8c08ad9231e4ce3f80a338d0cf652df3a))
* **ostler:** address a per-item control by its name template ([754d25c](https://github.com/GabrielCpp/stablemate/commit/754d25c6dba4ce00025df1bd9321d9e415298a50))
* **ostler:** address a role by its whole name, never a longer one ([ef1b04e](https://github.com/GabrielCpp/stablemate/commit/ef1b04e31a160cad8c982f3bbf4e44646212bd75))
* **ostler:** arrange a parent's fixture for the fields inside it ([9f0e23d](https://github.com/GabrielCpp/stablemate/commit/9f0e23d0499720c4b558589b3d82468c1544783e))
* **ostler:** arrange an interaction's fixture in its does scenario ([88852ec](https://github.com/GabrielCpp/stablemate/commit/88852ecd07f11677032cd9e1ecac49cecf1f8349))
* **ostler:** ask no moves of a case that only refuses ([85ac034](https://github.com/GabrielCpp/stablemate/commit/85ac034d73060b217b619af2adcda7ab95ffcc5d))
* **ostler:** ask whether a book serves anything of one surface ([d3d4d2f](https://github.com/GabrielCpp/stablemate/commit/d3d4d2fa70989f71dd428c1ee6681d7d85619547))
* **ostler:** bind past a bullet that states there is no claim ([0068913](https://github.com/GabrielCpp/stablemate/commit/0068913f5bafdf9b470276afae89514ca7dac2ce))
* **ostler:** blame the book for a server error on an id it made up ([6fd4871](https://github.com/GabrielCpp/stablemate/commit/6fd48714769fad4af3d7564da02111c3f5c9b05e))
* **ostler:** bring up a run's own copy when the bring-up holds a lease ([082aced](https://github.com/GabrielCpp/stablemate/commit/082aced22446168be471de513b116dba543a61b3))
* **ostler:** bring up the environment serving the address checks target ([69d49d6](https://github.com/GabrielCpp/stablemate/commit/69d49d6e0ae56230344e8bbbbad11725bda84708))
* **ostler:** carve linked runs past one fragment and follow locators ([1133d6c](https://github.com/GabrielCpp/stablemate/commit/1133d6cf5f6c1d39fca8b6fcebbf6ca3085cfe7f))
* **ostler:** click a fixture's row control by its name template ([e90e0ec](https://github.com/GabrielCpp/stablemate/commit/e90e0eccb595d3e56f787a91909a4da6fa2f24ff))
* **ostler:** count an enter a control's handler consumes as activation ([66933a4](https://github.com/GabrielCpp/stablemate/commit/66933a4e6b4d192a31c6ded0e10b45df531fd752))
* **ostler:** count e2e, fixtures, mocks and runner setup as test source ([f1961f2](https://github.com/GabrielCpp/stablemate/commit/f1961f2ea396aba88d3340359c20630c93a5bf4e))
* **ostler:** credit a refusal case's body check to its error status ([354d567](https://github.com/GabrielCpp/stablemate/commit/354d5677e47155cbd31131f102260cac3b65bbbc))
* **ostler:** drop unnamed-control findings on an unexercised surface ([e29e7b7](https://github.com/GabrielCpp/stablemate/commit/e29e7b7e7d04e385eec9193b3e209b2ddc757cb8))
* **ostler:** enter a named entry url at the path after its name ([4dd4d0d](https://github.com/GabrielCpp/stablemate/commit/4dd4d0d058edb6ddce09ebeec556b7d255eb42f5))
* **ostler:** escape a slash in a role name pattern ([65ba1f7](https://github.com/GabrielCpp/stablemate/commit/65ba1f782101047cc4e21c71672b4c8ba5c5bcd4))
* **ostler:** expect the status a same-request sibling claim states ([bff59ad](https://github.com/GabrielCpp/stablemate/commit/bff59ad1c2add71aba1de5067435b3cb780b854b))
* **ostler:** fail a check on a control the page never rendered ([8a0c893](https://github.com/GabrielCpp/stablemate/commit/8a0c89366e02851386fb304553977c3f2d8c30e3))
* **ostler:** file a layout failure on the component it judged ([9318530](https://github.com/GabrielCpp/stablemate/commit/9318530d4ea2b611d9b8297ecc399a82dc5a0c9f))
* **ostler:** find a click target that sits on another page ([6e44163](https://github.com/GabrielCpp/stablemate/commit/6e44163068a492522e8ccc89d2fe104d95c27068))
* **ostler:** find a page to carve in the book, not the working directory ([6689f65](https://github.com/GabrielCpp/stablemate/commit/6689f65fbde139aa1e607ba6f946d19b699e0833))
* **ostler:** find an alert or status by the text it announces ([f8fc310](https://github.com/GabrielCpp/stablemate/commit/f8fc310e6efb0501bf783e0d293698fa02e49df3))
* **ostler:** flag a name written as a key, a call or a description ([0969591](https://github.com/GabrielCpp/stablemate/commit/0969591c33f0609fd20e5e4251822118c3a5c42a))
* **ostler:** flag setup written under a control's keyboard claim ([093c075](https://github.com/GabrielCpp/stablemate/commit/093c0754be76ccd6bb332bf8fbd3c54cf5577406))
* **ostler:** follow a redirect on load without clicking it ([353f69e](https://github.com/GabrielCpp/stablemate/commit/353f69e4c8ef9ee8e94ab88492137896b079c0fa))
* **ostler:** hand a per-scenario fixture's page to its scenario ([ae3c5e2](https://github.com/GabrielCpp/stablemate/commit/ae3c5e2fdf6f5d2f82fb3726544261c386f547fb))
* **ostler:** hand a scenario its context on stdin ([a03efc9](https://github.com/GabrielCpp/stablemate/commit/a03efc94535000fa1cddecf7c3d174b6d628748e))
* **ostler:** judge a browser sign-in by the runner, not the driver name ([7ee3317](https://github.com/GabrielCpp/stablemate/commit/7ee3317cfd9064f6d1d59ae35ba5ce5b81ff6f99))
* **ostler:** keep a foreign step's visit to its own screen ([c907dce](https://github.com/GabrielCpp/stablemate/commit/c907dce85754894cb95223913e16eef0edb71d32))
* **ostler:** keep a lease-less qa stack call on the runbook's stack ([40660be](https://github.com/GabrielCpp/stablemate/commit/40660be5a7a0840e906de6486145d867c8355054))
* **ostler:** keep a screen's arrival off a sibling's literal route ([998dca8](https://github.com/GabrielCpp/stablemate/commit/998dca8857ee2808ff498c78c89c7802fbfa5ebc))
* **ostler:** keep a step one claim repeats in the node's acts ([2390e63](https://github.com/GabrielCpp/stablemate/commit/2390e63f1786d4cee1835377fc0e3669facf7d6c))
* **ostler:** keep an arrange step a claim repeats ([7106e71](https://github.com/GabrielCpp/stablemate/commit/7106e710571969050a948a0e610b6b9a2a301f35))
* **ostler:** keep hidden folders out of the book ([0d799c4](https://github.com/GabrielCpp/stablemate/commit/0d799c4236a006d96305547fd9c2d16e96c54c52))
* **ostler:** keep the reason a step echoed to stdout ([6e0ee59](https://github.com/GabrielCpp/stablemate/commit/6e0ee5955d79a626de25624a8e0ae99d3a146e42))
* **ostler:** keep the screen a fixture's browser steps left open ([38e7adb](https://github.com/GabrielCpp/stablemate/commit/38e7adbd4c061a1ef0ffe4dcfa4a5595c66d17dd))
* **ostler:** keep the vet of a claim whose own component is gone ([9b76a1c](https://github.com/GabrielCpp/stablemate/commit/9b76a1c4bf53ecae9cadfbf2ac1d205bd5fbe3ab))
* **ostler:** let a fixture's page load before its next browser step ([29eaacf](https://github.com/GabrielCpp/stablemate/commit/29eaacff88e354cdd0f2a68314b1294dcd490f9d))
* **ostler:** let a host's interaction prove its fragment's component ([6c45eda](https://github.com/GabrielCpp/stablemate/commit/6c45eda96a1f5142b77d73c685406cbdf19ffb83))
* **ostler:** let a journey's claim pick its last pattern step's address ([1da46c7](https://github.com/GabrielCpp/stablemate/commit/1da46c70e43083636e824ac5621443ee9d93f574))
* **ostler:** let a node's own sign-in replace one its walk arranges ([6378ede](https://github.com/GabrielCpp/stablemate/commit/6378ede617a5073e26382ed957d8ba752364a99a))
* **ostler:** let a page report its new address while a check waits ([3735ae8](https://github.com/GabrielCpp/stablemate/commit/3735ae8c8786dae59509d8d5a38e518a4ce2b44f))
* **ostler:** let a scenario's visit wait for a save still in flight ([520781d](https://github.com/GabrielCpp/stablemate/commit/520781d088b96688110228a4ccdd5c70c764b96b))
* **ostler:** let a state's own sign-in replace its component's ([c55f726](https://github.com/GabrielCpp/stablemate/commit/c55f726956572560782df1a882334bbffac38ea1))
* **ostler:** let an absence check name no screen to vet ([50952c1](https://github.com/GabrielCpp/stablemate/commit/50952c162070ddfcff4ac57b122c9196dbb3a93b))
* **ostler:** let one check prove claims that send different requests ([bd450a9](https://github.com/GabrielCpp/stablemate/commit/bd450a90db6852ca0b7c2f0a79618fa7a9cb48c2))
* **ostler:** match a declared check's references to the values sent ([6daa523](https://github.com/GabrielCpp/stablemate/commit/6daa523129f0a5784e57b8263bb834507bd0a6f5))
* **ostler:** match a missing component in its json-encoded form ([b6509fe](https://github.com/GabrielCpp/stablemate/commit/b6509fe47e052f0b3a8e9e9ae72764d6255e9ed0))
* **ostler:** match a templated name's holes against any text on screen ([f972786](https://github.com/GabrielCpp/stablemate/commit/f9727866eee74e453c755b880f6dc39f98f81e8c))
* **ostler:** name no page for a qa tool a run could not invoke ([e97540d](https://github.com/GabrielCpp/stablemate/commit/e97540dc2c033e394113a4b72ea784508e308d18))
* **ostler:** name the component a placement check found nowhere ([3f59444](https://github.com/GabrielCpp/stablemate/commit/3f59444e287cf845c0fceaf116efd8224725db8c))
* **ostler:** name the missing qa tool as the cause of a stopped scenario ([99118e6](https://github.com/GabrielCpp/stablemate/commit/99118e62182d0af4a0cd53bd055d5dab3a4428d1))
* **ostler:** name the node that owns a navigation gap ([e14d2ff](https://github.com/GabrielCpp/stablemate/commit/e14d2ff145259aed157b90ea795d56e5a22966b2))
* **ostler:** name the observation that stopped a run early ([a8db455](https://github.com/GabrielCpp/stablemate/commit/a8db45584e37a53018b399b02924262d1d880751))
* **ostler:** name the page a browser fixture stalled on ([08ddb85](https://github.com/GabrielCpp/stablemate/commit/08ddb857cca3f978bf270b482391c0e4612cfd9b))
* **ostler:** name the trigger and absence claims the harness cannot run ([63d56c0](https://github.com/GabrielCpp/stablemate/commit/63d56c01dedf8e39e0c466b4bd1e81eb2a968572))
* **ostler:** number every scenario check from one counter ([46a4167](https://github.com/GabrielCpp/stablemate/commit/46a4167b939a4cbaed54a2a97b094ff77c98e258))
* **ostler:** open a screen by the entry path its page states ([d6ea37e](https://github.com/GabrielCpp/stablemate/commit/d6ea37e51024edbcbdbfb0baf072bde3217084c8))
* **ostler:** open a screen whose entry states a query string ([f91e616](https://github.com/GabrielCpp/stablemate/commit/f91e616ec13b52baa87c8333d5e52725dbd3c328))
* **ostler:** open an arrival step's screen by its entry, not the root ([281f402](https://github.com/GabrielCpp/stablemate/commit/281f402def0f3b14b134624fef0a5260b826f961))
* **ostler:** owe every flow of a whole-book run ([3a065c7](https://github.com/GabrielCpp/stablemate/commit/3a065c70d9545ac288e10249f9aacd9d6477dcf7))
* **ostler:** owe no obligation on a book declared unexercised ([821bb6f](https://github.com/GabrielCpp/stablemate/commit/821bb6fd38df25c3a3512cb60be3781285ea1473))
* **ostler:** pick a role's whole-name match after the page renders ([d57efc3](https://github.com/GabrielCpp/stablemate/commit/d57efc37c8ccd50d1ba2d284ccece2c60112014d))
* **ostler:** place a selector on an element that carries more classes ([7206368](https://github.com/GabrielCpp/stablemate/commit/720636895caa8cdfea3f581cddc71baca09f92f3))
* **ostler:** point a prose name on a repeated control at one-per ([7ba9de1](https://github.com/GabrielCpp/stablemate/commit/7ba9de12481657c3fdd71bbb332ecf5586925832))
* **ostler:** put qa.capture values on the run ledger and the report ([8a5c0c9](https://github.com/GabrielCpp/stablemate/commit/8a5c0c9bc48d20f3b60dba7d21ba7563f54c33aa))
* **ostler:** quote the guard an interaction leaves unarranged ([f534819](https://github.com/GabrielCpp/stablemate/commit/f534819a45df0d8f0a1c9c931c2cd3c6b4c8a65d))
* **ostler:** reach a fragment's claims through the screen it continues ([a54faf6](https://github.com/GabrielCpp/stablemate/commit/a54faf662cddccec3e1ddea9e0c70593cf87598d))
* **ostler:** read a caller's own record back as that caller ([4ef97c7](https://github.com/GabrielCpp/stablemate/commit/4ef97c72f532604cba94d9354b2da31751477d0f))
* **ostler:** read a data state's record as its fixture's caller ([7aebd96](https://github.com/GabrielCpp/stablemate/commit/7aebd9655b34dd7382cbdaa821e389a47ce3abfa))
* **ostler:** read a fragment's components as its host screen's ([5d41ed9](https://github.com/GabrielCpp/stablemate/commit/5d41ed9ee182db08811ed99b645bdcffcc671b61))
* **ostler:** read a sensitivity trial's counted screens without waiting ([d265ef1](https://github.com/GabrielCpp/stablemate/commit/d265ef1bcc1df62e831d9f65a36e316dc99a3712))
* **ostler:** refuse a delete that removes a fixture other pages share ([183a54f](https://github.com/GabrielCpp/stablemate/commit/183a54f793d14b727e8b73840ac2bc0c20df6424))
* **ostler:** refuse a flow whose step is a sentence, not walk it short ([43a777c](https://github.com/GabrielCpp/stablemate/commit/43a777c882bad490681d4012b7e03e2749aeecd2))
* **ostler:** refuse a keyboard check naming a key no browser has ([8da5c2c](https://github.com/GabrielCpp/stablemate/commit/8da5c2c00e2b3e24dc12d3495a3b37a2ef7e6447))
* **ostler:** refuse a launch onto an address a leftover server holds ([0274708](https://github.com/GabrielCpp/stablemate/commit/02747081c886749da80d05b8e4142528ad17e92f))
* **ostler:** refuse a name that describes the label instead of naming it ([cd71961](https://github.com/GabrielCpp/stablemate/commit/cd719612f1effcb32e0827c51a3f4f8f51bf8601))
* **ostler:** refuse a walk that would replace a fixture's session ([10af184](https://github.com/GabrielCpp/stablemate/commit/10af184f576e56b807d2fb4e5eb24acdcc26e7e7))
* **ostler:** refuse two fixture files that share a name ([8cdfd65](https://github.com/GabrielCpp/stablemate/commit/8cdfd6524d5f56ced66eed1ce16103764b9f6c9f))
* **ostler:** register the download listener as a wrappable method ([f922aa7](https://github.com/GabrielCpp/stablemate/commit/f922aa7911f22b24229990e2c735f99ddd109869))
* **ostler:** reload the open page after a fixture writes data ([a40f89e](https://github.com/GabrielCpp/stablemate/commit/a40f89e6ff1fc87d838af1cb3e8a33424426660a))
* **ostler:** render a book's secrets from the main checkout's project ([a5f3168](https://github.com/GabrielCpp/stablemate/commit/a5f3168105bc6dcc5f270addb1b316f3926d1b43))
* **ostler:** reopen the route's last entry after an off-route fixture ([2df5c2e](https://github.com/GabrielCpp/stablemate/commit/2df5c2ef0fccad7289eaaee8e65b57346611d5d6))
* **ostler:** report a copy's entry url once its health gates pass ([23aa51f](https://github.com/GabrielCpp/stablemate/commit/23aa51fc9dae21dbb91c385b73a7609f8768b444))
* **ostler:** report a nameless control collision as the app's fault ([1a89dc7](https://github.com/GabrielCpp/stablemate/commit/1a89dc74375ddd816025306c6c28c47aaa572d08))
* **ostler:** report a repeat stop apart from the runner's errors ([f948d1c](https://github.com/GabrielCpp/stablemate/commit/f948d1c90dc09e9e2f4bd1817f9c4d369960932c))
* **ostler:** request the checked address of a journey's pattern step ([7667725](https://github.com/GabrielCpp/stablemate/commit/7667725166f881fcbc6cebfdd3cbcf236bd61f04))
* **ostler:** resolve a reference in the address a web visit opens ([a75e5f8](https://github.com/GabrielCpp/stablemate/commit/a75e5f82e8620d7ae7aeedb32d235edb3dc418a8))
* **ostler:** route a journey to the screen hosting a carved page ([1639619](https://github.com/GabrielCpp/stablemate/commit/163961948f44e887b7fa0dbd436e269ad00d9857))
* **ostler:** run named scenarios in the order the caller names them ([170a8e2](https://github.com/GabrielCpp/stablemate/commit/170a8e276a642e4ad72721b7915726ce2d7b695d))
* **ostler:** say a claim's node has no locator, naming its check ([59b2f5e](https://github.com/GabrielCpp/stablemate/commit/59b2f5ed49679191227e63b5ddef1f8e9cf8d746))
* **ostler:** say how to write a step when a flow names none ([75ab83d](https://github.com/GabrielCpp/stablemate/commit/75ab83dfc11b68421b4cd368ddb289facae359be))
* **ostler:** say what a launch printed when it dies during startup ([d5ceccd](https://github.com/GabrielCpp/stablemate/commit/d5ceccde7a4843ee3493b6b614985db494363f9e))
* **ostler:** say where a state's missing check and fixture go ([88126ae](https://github.com/GabrielCpp/stablemate/commit/88126ae4a1571145d420e07ee507bc7372048394))
* **ostler:** say why two rows clash when their name binds nothing ([4e7507a](https://github.com/GabrielCpp/stablemate/commit/4e7507ac52ff7c7319eab4666d8b569319458fb4))
* **ostler:** send a credential arranged under a claim with no check ([b6e3af3](https://github.com/GabrielCpp/stablemate/commit/b6e3af3c252ebbe81aed0129b74a0f37d2740034))
* **ostler:** send a dotted body field as a nested member ([9ba7d58](https://github.com/GabrielCpp/stablemate/commit/9ba7d58f9697a84629374dce6f587e9a6941640a))
* **ostler:** send a flow step its endpoint's success body ([d6dc215](https://github.com/GabrielCpp/stablemate/commit/d6dc21586bd19585c7507b542592ebde024b8dcf))
* **ostler:** send a vet that never reached its screen to the book ([4e0228b](https://github.com/GabrielCpp/stablemate/commit/4e0228ba8b06b06558ff485b45c78b6122c352af))
* **ostler:** send a walk a guard turned away to the screen's requires ([d84bdd6](https://github.com/GabrielCpp/stablemate/commit/d84bdd6a523a238807568d709385924803acd94b))
* **ostler:** send an endpoint's checks to the server it names ([7326d46](https://github.com/GabrielCpp/stablemate/commit/7326d461232d93f7e32c1bf499694e527a8e049e))
* **ostler:** send an object fixture fact as an object in a request body ([e7a41ed](https://github.com/GabrielCpp/stablemate/commit/e7a41ed2fc2ed106037e6659282822d9306e960e))
* **ostler:** settle a same-screen stop without its arrival requests ([4080ff5](https://github.com/GabrielCpp/stablemate/commit/4080ff58b7f0486e495d9e39140ca6664411bae3))
* **ostler:** sign in for every screen a scenario walks through ([19d21d5](https://github.com/GabrielCpp/stablemate/commit/19d21d5e34318beefb35e5ac44a1bbc816d16d6f))
* **ostler:** skip a hop arm that reaches its button from another screen ([51ee0b5](https://github.com/GabrielCpp/stablemate/commit/51ee0b5b29e722e261f0c1cf134a4121c86b0a27))
* **ostler:** skip another fixture's navigation in a journey step ([4886942](https://github.com/GabrielCpp/stablemate/commit/48869427bbb96063e7be27c86d29e4505c723d4f))
* **ostler:** skip the root walk when a scenario visits its own screen ([4d2463a](https://github.com/GabrielCpp/stablemate/commit/4d2463a99d4b59810990938676d17c41ce05fec2))
* **ostler:** skip the walk when a keyboard claim visits its screen ([8f29080](https://github.com/GabrielCpp/stablemate/commit/8f2908057ad1b2ce5a3717ec51c9c6fa7117be4c))
* **ostler:** start a journey where its fixture left the browser ([0da44e4](https://github.com/GabrielCpp/stablemate/commit/0da44e487ab67bad2d07b0876a97c9a056f6d703))
* **ostler:** start a web walk at the runbook entry-url path ([13515f7](https://github.com/GabrielCpp/stablemate/commit/13515f7b0e9048adb63fdae4b8620661b7fd080c))
* **ostler:** stop a failed boot's container, not only its client ([0d642b9](https://github.com/GabrielCpp/stablemate/commit/0d642b9b31a1459d1dc84b16126e4e1d6c045c26))
* **ostler:** stop a scoped run on a failure every scenario repeats ([3363ab2](https://github.com/GabrielCpp/stablemate/commit/3363ab2568a44c0d99011ed3261f753616c67975))
* **ostler:** stop a scoped run on a repeat on any one of its pages ([61368cf](https://github.com/GabrielCpp/stablemate/commit/61368cf484cbed3573a0494cbad8fa6181c2dbe9))
* **ostler:** stop a template of holes alone clashing with every name ([e58d8f7](https://github.com/GabrielCpp/stablemate/commit/e58d8f7ca9469b6e47637439684e146b77593f3e))
* **ostler:** take a sign-in's session when a ping never answers ([0ed06ca](https://github.com/GabrielCpp/stablemate/commit/0ed06cafdcb67bee572e77695c6a926c4ac3ae7b))
* **ostler:** tell a writer how to turn a prose trigger into a click ([af2ecba](https://github.com/GabrielCpp/stablemate/commit/af2ecba26a115c6502f6be2837ad45153a08f156))
* **ostler:** tell a writer which page check replaces a subject check ([9dba4d5](https://github.com/GabrielCpp/stablemate/commit/9dba4d5b398c2eefc21e5e6e4934616fb2935994))
* **ostler:** tell an absent control apart from a hidden one ([69213b2](https://github.com/GabrielCpp/stablemate/commit/69213b2d892905ebe9892452223b865cc48a583c))
* **ostler:** tell apart the elements a stopped run found absent ([c1d3837](https://github.com/GabrielCpp/stablemate/commit/c1d38378929c799c3467e9b95ed2fab7f3ae883b))
* **ostler:** tell unnamed controls apart by their selector ([a0cc36b](https://github.com/GabrielCpp/stablemate/commit/a0cc36bd3bf116ed2eba68eb629d09f4e77efb2e))
* **ostler:** trace a fixture's screen through the fixtures it needs ([55638a6](https://github.com/GabrielCpp/stablemate/commit/55638a66c863afb8a6fb5f2e0ade29f5cd908b3b))
* **ostler:** treat __fixtures__ folders as test code in the qa packet ([bbb00ed](https://github.com/GabrielCpp/stablemate/commit/bbb00edb78150406a366c4d9ad1d50c4c3b3314e))
* **ostler:** vet a fragment's scenario against its host screen's route ([29c31a3](https://github.com/GabrielCpp/stablemate/commit/29c31a3abe93261c67efc9673537e44434150c3a))
* **ostler:** vet no screen for a check that its component is absent ([c48fa1f](https://github.com/GabrielCpp/stablemate/commit/c48fa1f73581821d305f2b2291e7bd68c4a0492a))
* **ostler:** vet the screen a click leaves when no element is claimed ([1281dd0](https://github.com/GabrielCpp/stablemate/commit/1281dd01e0468c917b49f6e58fe26be87d43e087))
* **ostler:** vet the screen a keyboard arrival's control is on ([1515ca0](https://github.com/GabrielCpp/stablemate/commit/1515ca01fb6f5f657606b9beca27fc0a24f1cc0e))
* **ostler:** wait as long for a late address as for a late element ([b854295](https://github.com/GabrielCpp/stablemate/commit/b85429517f183282a57457ec5306f69a0da42b70))
* **ostler:** wait for a named element, not for an idle network ([5329665](https://github.com/GabrielCpp/stablemate/commit/53296656be93865e39dfc38689ec241ef7ff3480))
* **ostler:** wait out a bring-up whose entry url is not known yet ([97aea47](https://github.com/GabrielCpp/stablemate/commit/97aea47160ab290916917399a8f6d8689de08f77))
* **ostler:** walk a flow step's action, not the places beside it ([e2ca9af](https://github.com/GabrielCpp/stablemate/commit/e2ca9afca9152f27751fc0cd12ae0883a721eb6b))
* **ostler:** walk a mock-server journey at its server's address ([6dcde19](https://github.com/GabrielCpp/stablemate/commit/6dcde19804dd726f44637e94a977ba8d51e81a4a))
* **ostler:** walk on from the screen a sign-in fixture leaves ([9c471e4](https://github.com/GabrielCpp/stablemate/commit/9c471e485a866e1f9dc4564fd8d66feebfe261f0))
* **ostler:** withdraw the claims a refused act was arranging ([5dbe4e6](https://github.com/GabrielCpp/stablemate/commit/5dbe4e6da7e3a6efc4f96919600f6a10ae2303ee))
* **workflows:** rerun a check once the qa tools it may invoke change ([425798b](https://github.com/GabrielCpp/stablemate/commit/425798b157a59021fcdf3235343e633bcc18ea88))


### Code Refactoring

* **ostler:** load each harness module once in ostler's interpreter ([422a4a6](https://github.com/GabrielCpp/stablemate/commit/422a4a61779dc3b54f489e1d8f7ab60b9c546ffd))
* **ostler:** move the selector forms out of vet/placement.py ([3915fad](https://github.com/GabrielCpp/stablemate/commit/3915fadb6254f8b3fef182af8e661b8738a04cac))

## [2.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v1.1.0...ostler-v2.0.0) (2026-09-11)


### ⚠ BREAKING CHANGES

* **core:** bump stablemate config schema to v2
* **ostler:** `ostler.waivers`, `Okf.add_doctor_waiver`, the `waived` field on doctor findings and the `waivers` epoch input are gone; a `docs/doctor-waivers.json` file is no longer read. Coverage waivers (`coverage --waivers`) are a different concern and stay.

### Features

* **core:** let a power tier scale every wall-clock budget ([50b5081](https://github.com/GabrielCpp/stablemate/commit/50b5081d3930a22e0cae23ed2c989eb56af71d3c))
* **core:** persist a nested config table, and groom's attend settings ([3c51cca](https://github.com/GabrielCpp/stablemate/commit/3c51cca625bf29d50092cbb1cbd2a7399bec8cb3))
* **ostler:** add known-defect, a code-fault record with two exits ([8654c88](https://github.com/GabrielCpp/stablemate/commit/8654c88551d99a7494b15535c828a187d878994c))
* **ostler:** add story-for-node query over code-ref trailers ([9f89954](https://github.com/GabrielCpp/stablemate/commit/9f89954175690edb907732fc56266f457e8ac8e9))
* **ostler:** admit mixed candidate status for internal-and-relevant ([b3e6d18](https://github.com/GabrielCpp/stablemate/commit/b3e6d18f6624e62e3ab485ea36367b5bc580deb8))
* **ostler:** advance one file's watermark without rewriting the catalog ([9ceae73](https://github.com/GabrielCpp/stablemate/commit/9ceae73474e9ee90bf86306b6b300261316477f7))
* **ostler:** ask one question about what a book owes its code ([8c9d53b](https://github.com/GabrielCpp/stablemate/commit/8c9d53b7b25bef49af3191750f8e436ef6750781))
* **ostler:** audit tier-1 candidates by default ([6ed3e36](https://github.com/GabrielCpp/stablemate/commit/6ed3e36790f1582f2d6b385a1fd0eef0d71a0c87))
* **ostler:** autofix a null equals into an absent check ([d97e6aa](https://github.com/GabrielCpp/stablemate/commit/d97e6aa3abe62337cea4d0fcfd11e8c53063013c))
* **ostler:** autofix drifted verify: test citations into tests: ([51b83cd](https://github.com/GabrielCpp/stablemate/commit/51b83cdb42b166bbe3422a217984e1902630b267))
* **ostler:** carry a story-conflict finding for the operator gate ([cb894a6](https://github.com/GabrielCpp/stablemate/commit/cb894a6bc5f3a4800ef43c8a0d73e9fa77493233))
* **ostler:** classify seed visual design ([b582ed2](https://github.com/GabrielCpp/stablemate/commit/b582ed299bfb06c18cc4d3b48b76353fb2bb79e0))
* **ostler:** classify story acceptance criteria ([1496a39](https://github.com/GabrielCpp/stablemate/commit/1496a39867139084ff6841e7754175776f4f05de))
* **ostler:** compile repeated families into qa obligations and plans ([111a749](https://github.com/GabrielCpp/stablemate/commit/111a74987d806deeda849014471908a664f4b77b))
* **ostler:** concept judgment keys — rule:, prefers:, deprecates: ([bba5372](https://github.com/GabrielCpp/stablemate/commit/bba5372732fe2df0f407a0b2d79a2346459bb9f1))
* **ostler:** declare detail: on every implementation-bearing node type ([c09a13d](https://github.com/GabrielCpp/stablemate/commit/c09a13d98b5fad5fdffe2e2379756d9a75ed880c))
* **ostler:** delete the doctor waiver register ([7f427d6](https://github.com/GabrielCpp/stablemate/commit/7f427d610abbbeb4f962af818ee485fe15e01ce2))
* **ostler:** derive candidate links instead of echoing them in verdicts ([188c7cd](https://github.com/GabrielCpp/stablemate/commit/188c7cdd1c6adae8766927dc9024e7960a943316))
* **ostler:** derive owning keys from the registry ([1f402e1](https://github.com/GabrielCpp/stablemate/commit/1f402e14dda921df072974ddaa154416f2bd84ef))
* **ostler:** doctor checks for the judgment gap ([b965a1b](https://github.com/GabrielCpp/stablemate/commit/b965a1b30e017b88efb862b99d138fceb7185685))
* **ostler:** exempt field nodes from undeclared-obligation ([df451fc](https://github.com/GabrielCpp/stablemate/commit/df451fc4779f00405d197102df30d01b40807fa5))
* **ostler:** extract PHP behavior candidates ([1174c85](https://github.com/GabrielCpp/stablemate/commit/1174c8549682d76fb46d08c79ef3aa7348f2e686))
* **ostler:** extract TypeScript and TSX behavior candidates ([fb73043](https://github.com/GabrielCpp/stablemate/commit/fb730436b79798060c2f1d7764207668d8a5196a))
* **ostler:** give every declaration a content watermark ([9368d3c](https://github.com/GabrielCpp/stablemate/commit/9368d3c0772a3c6bdb29f14984292a96b6649956))
* **ostler:** identify stories in QA context packets ([ec654da](https://github.com/GabrielCpp/stablemate/commit/ec654da56f5b8df20d8092572081f12c68fd3bab))
* **ostler:** judgment and unspecified reach the qa context packet ([ed75eee](https://github.com/GabrielCpp/stablemate/commit/ed75eee9d5768d9ff5fab0701c4ca024b99f5f84))
* **ostler:** key spec dirs and story identity by the minted id ([14664ea](https://github.com/GabrielCpp/stablemate/commit/14664ea57359340a25d0173ffe52ac0356db52de))
* **ostler:** let a config: bullet own a declared configuration file ([d87ad6f](https://github.com/GabrielCpp/stablemate/commit/d87ad6f45e1b12012c9b15848ca48af53f67178e))
* **ostler:** let a surface declare itself not exercised ([a7af68a](https://github.com/GabrielCpp/stablemate/commit/a7af68a2f18eef05669c99fb72c80bc768b44d92))
* **ostler:** map diffs across source repositories ([dea798f](https://github.com/GabrielCpp/stablemate/commit/dea798f02fdbf5a397c93ef4869f8e06329f35a6))
* **ostler:** memoize behavior verdicts in the index ([d762fb3](https://github.com/GabrielCpp/stablemate/commit/d762fb320dcacd4b20d0a96d2c6066ebe87d9a6f))
* **ostler:** migrate legacy stories on demand ([c46c914](https://github.com/GabrielCpp/stablemate/commit/c46c914cefef20fa0f3a1f631beb198cee684075))
* **ostler:** name the port holder when a stack bring-up fails ([cd0b008](https://github.com/GabrielCpp/stablemate/commit/cd0b00895f7e0bd046a4e4b2d37a711042f73ecf))
* **ostler:** parse the one-per repeat grammar for generated elements ([3a08fbb](https://github.com/GabrielCpp/stablemate/commit/3a08fbb3cff0c372498ccf42b41547ef1ba2d40f))
* **ostler:** place each step in the recording and pull its frames ([2742846](https://github.com/GabrielCpp/stablemate/commit/274284685786476532f80676d228e0225b8f0955))
* **ostler:** prepare two-way behavior audit packets ([efcdcbe](https://github.com/GabrielCpp/stablemate/commit/efcdcbe8d7fef6393fef5013c8f78b9973a4da34))
* **ostler:** query story and OKF provenance ([43e3d6e](https://github.com/GabrielCpp/stablemate/commit/43e3d6e9d3b1209daa8ef2e21e7c765e2e6291a0))
* **ostler:** read the qa stack from the book's ops nodes ([ff0a324](https://github.com/GabrielCpp/stablemate/commit/ff0a3243c2d1ada1bb3540d795c759a54b9db8c5))
* **ostler:** record owned stack processes and reap them across runs ([c9da94d](https://github.com/GabrielCpp/stablemate/commit/c9da94d886acd09ac6c2a4ac5026628515c7f32c))
* **ostler:** report duplicate-bullet instead of a locator collision ([6dd7acc](https://github.com/GabrielCpp/stablemate/commit/6dd7acc06e8efe961de0a1b85045ef4192462eac))
* **ostler:** report uncited exported files without building a packet ([ed273e0](https://github.com/GabrielCpp/stablemate/commit/ed273e07add93126ed8f43fe7d825f6e20eb7cba))
* **ostler:** resolve stories by external key ([51da445](https://github.com/GabrielCpp/stablemate/commit/51da445af0c58e99afcc4e9eaf9f101b4b416fcd))
* **ostler:** salvage the verdicts a short reply did answer ([ed807b1](https://github.com/GabrielCpp/stablemate/commit/ed807b1e227378c47b553a15b115b7652334e33c))
* **ostler:** seed reachability from the surface's root screen ([4cdcb34](https://github.com/GabrielCpp/stablemate/commit/4cdcb34cea097b68412315df42cfd9b79d07d16f))
* **ostler:** template-outside-repeat doctor check ([f6bff33](https://github.com/GabrielCpp/stablemate/commit/f6bff3342d61c7151d20b8169736ac0907270cac))
* **ostler:** trim audit packets to their scope and claim window ([4a2abd3](https://github.com/GabrielCpp/stablemate/commit/4a2abd3b7da905f30071f754ea71767fcd295e81))
* **ostler:** trim rows, import-graph walk, repo declaration ([7a99e80](https://github.com/GabrielCpp/stablemate/commit/7a99e808191877ccf9b450331a1ae6cb333a17a8))
* **ostler:** unspecified bullet class with grounded citation ([7b1a64f](https://github.com/GabrielCpp/stablemate/commit/7b1a64f7998d029207e46fe53cf493edcc0cb40b))
* **ostler:** verify source context freshness ([e6cf1d8](https://github.com/GabrielCpp/stablemate/commit/e6cf1d86b7622152434ac68632348459c41960ab))
* **ostler:** warn unminted-claim on a claim no obligation carries ([ce6bc00](https://github.com/GabrielCpp/stablemate/commit/ce6bc001c8f572d9d77d1506ee62a7ce2ffc94de))
* **ostler:** watermark the whole book, not only its cross-repo refs ([77b8049](https://github.com/GabrielCpp/stablemate/commit/77b80497ae3abb2a3df37767fd65dfbd3b8b71fa))


### Bug Fixes

* **ostler:** adopted stacks must still pass seed and health gates ([1f444c7](https://github.com/GabrielCpp/stablemate/commit/1f444c74e892a053a6e2d29cd492b0dd4dc2a53b))
* **ostler:** bound extract recursion and read text off the source ([190495e](https://github.com/GabrielCpp/stablemate/commit/190495e7e9968cf3dc56cb8cf5fab2a1e1c8ac08))
* **ostler:** brief step failures with the exit code and stdout tail ([fb58684](https://github.com/GabrielCpp/stablemate/commit/fb5868471acad0a2b0008138fa742cd5a2ef734b))
* **ostler:** competing-implementations needs a shared symbol ([592b33b](https://github.com/GabrielCpp/stablemate/commit/592b33b46a12086fb09759071940aefd65bdb01f))
* **ostler:** competing-implementations skips parts of one declared whole ([dafc9e5](https://github.com/GabrielCpp/stablemate/commit/dafc9e54e5e01ae2b349ce080e02a57bd65fdcc1))
* **ostler:** exempt a verb alternation from unstated-precondition ([a42ea79](https://github.com/GabrielCpp/stablemate/commit/a42ea7941aa45e0d1d8f6a618e39a1b176f3ce86))
* **ostler:** film a viewport recording at the viewport ([0a70a5c](https://github.com/GabrielCpp/stablemate/commit/0a70a5c2c662ed26ec796a68dc25399e4e4fc996))
* **ostler:** film the app under test, not the operator's desktop ([77852d1](https://github.com/GabrielCpp/stablemate/commit/77852d14171a25240896f2b4f590ebb743e10d4d))
* **ostler:** give every finding a ref that names one thing ([35fd203](https://github.com/GabrielCpp/stablemate/commit/35fd203892a6d0fb2e24c87a8c168e4c6379ce7b))
* **ostler:** ground Go struct fields and interface methods ([2f65f25](https://github.com/GabrielCpp/stablemate/commit/2f65f25bf08614ecd15d4bb071119b4d1a17d46d))
* **ostler:** guard the member-name walk against an empty field path ([3b313b3](https://github.com/GabrielCpp/stablemate/commit/3b313b31ffb4c4475dc4c54b5a7cff94b7caef2b))
* **ostler:** hold only stack runbooks to the stack shape ([5e75d5d](https://github.com/GabrielCpp/stablemate/commit/5e75d5d7dfeb861fcdc0bdc63185ec15d925c5d5))
* **ostler:** ignore state-dependent lifecycle alternatives ([d53cef7](https://github.com/GabrielCpp/stablemate/commit/d53cef7cbc200afd0083225599a113267ff59d12))
* **ostler:** judge a story by its sections, not by a shape stamp ([17619ea](https://github.com/GabrielCpp/stablemate/commit/17619ea104ec18ef53ad329dd53529cad682b085))
* **ostler:** keep audit packets under budget for long go functions ([1bea8d9](https://github.com/GabrielCpp/stablemate/commit/1bea8d970cb0635775851bc3a86e256ce715d8a4))
* **ostler:** let a whole and its own parts cite one symbol ([cc6ef89](https://github.com/GabrielCpp/stablemate/commit/cc6ef89b8bf5971508d1cc5bee771fb079275dfb))
* **ostler:** make the backlog and roadmaps configured doc roots ([21a4d10](https://github.com/GabrielCpp/stablemate/commit/21a4d10afa4a8c3e3aebfbaeea0b686c00d7be94))
* **ostler:** mint a node id from the anchor GitHub renders ([8e49593](https://github.com/GabrielCpp/stablemate/commit/8e49593d34628096faa36f0bb124391ff4d04908))
* **ostler:** name the claim in an unstated-precondition finding ([3f6d141](https://github.com/GabrielCpp/stablemate/commit/3f6d14119fb45030dea75d12f1c289f2d67b37f9))
* **ostler:** pin tree-sitter below 0.26 to stop the audit segfault ([bd8d0fd](https://github.com/GabrielCpp/stablemate/commit/bd8d0fd1b1dcbf54eda88343d268b180f7918d4e))
* **ostler:** read failure names out of code spans, not raw prose ([021d119](https://github.com/GabrielCpp/stablemate/commit/021d1198ec2c5cabc126cc4a1b1bc713b7a2740c))
* **ostler:** read the semicolon signal off prose, not code spans ([973c696](https://github.com/GabrielCpp/stablemate/commit/973c6965aaa53faa8be4b13d43180a7e200ed0ab))
* **ostler:** read the semicolon signal outside parentheticals ([949669b](https://github.com/GabrielCpp/stablemate/commit/949669bf35b1ab23d7c68d49bb18fa03db5e7141))
* **ostler:** refuse a named-key subscript anywhere in a QA plan ([b7298cf](https://github.com/GabrielCpp/stablemate/commit/b7298cf49499bf2248916e18e7262d91af7d8d1a))
* **ostler:** reject an excerpt whose bounds overrun its own text ([29804f2](https://github.com/GabrielCpp/stablemate/commit/29804f2fbbbc02557452f34783bb7120ccab24aa))
* **ostler:** report the missing Xvfb once, not twice ([6e9f994](https://github.com/GabrielCpp/stablemate/commit/6e9f994247a09e11ace4506ece726a6c93f4d5f2))
* **ostler:** retire pre-fix symbol tables from the index ([0e8321e](https://github.com/GabrielCpp/stablemate/commit/0e8321e351d8b0b903f9581fc23b5cd6cd00b958))
* **ostler:** scope extract_book's read, not just its result ([8bac76d](https://github.com/GabrielCpp/stablemate/commit/8bac76dd9efca41c5934ba20efe5cb1adddf4e7f))
* **ostler:** skip claims under duplicate node ids in the audit ([eb569d1](https://github.com/GabrielCpp/stablemate/commit/eb569d1cc100ba3dd592e1fde4df7c5bace4e496))
* **ostler:** stop probing "/" when a runbook declares no entry url ([86b1eda](https://github.com/GabrielCpp/stablemate/commit/86b1edafa6e88c2ad96a33c10aa17d1e2a590cec))
* **ostler:** stop scoring an aborted scenario as a caught defect ([7058cc0](https://github.com/GabrielCpp/stablemate/commit/7058cc036958ef3c5677486158e5af245ba4c5ae))
* **ostler:** stop the last section advertising a line it does not carry ([f7c6d1e](https://github.com/GabrielCpp/stablemate/commit/f7c6d1eced4774c56d84f1b70955b47f66e51072))
* **ostler:** stop two detectors reporting findings no edit can clear ([d3f8505](https://github.com/GabrielCpp/stablemate/commit/d3f85056a3e85da0793e38c4dd6fa5f567f27753))
* **ostler:** stop unstated-precondition firing where no edit clears it ([2aafe95](https://github.com/GabrielCpp/stablemate/commit/2aafe9533fe35690432182a6289824d813b4a12d))
* **ostler:** teach the relation-subject slug shape at every surface ([a2d3511](https://github.com/GabrielCpp/stablemate/commit/a2d35112c4ee17dd1b4935190795483598aee772))
* **ostler:** warn about a missing stack only where something is served ([5ccdb75](https://github.com/GabrielCpp/stablemate/commit/5ccdb75e8e6f43d38dc49f87954bd9dedf4b4452))
* **paddock:** skip .git when copying test fixtures ([379271f](https://github.com/GabrielCpp/stablemate/commit/379271f9b98095bf7b63eb654f9c152adcf85d5e))
* repoint the guards and this repo's install at the regrouped library ([4fc4e9e](https://github.com/GabrielCpp/stablemate/commit/4fc4e9e88d467ef847ad4e9b20859aed22954f34))
* **workhorse:** keep a handoff's START in its flow, colour END apart ([eb00514](https://github.com/GabrielCpp/stablemate/commit/eb00514755460c77f4b10ade8d20f9d4fdb503d8))


### Performance Improvements

* parallelize Python test suites ([ee2f9f2](https://github.com/GabrielCpp/stablemate/commit/ee2f9f27152cbdfca029b661cf761e95a3fd2121))


### Code Refactoring

* **base-library:** drop the group stutter from skill sources ([4681c89](https://github.com/GabrielCpp/stablemate/commit/4681c89b9988c10588bcdedeab41466aec200b95))
* **core:** bump stablemate config schema to v2 ([586d593](https://github.com/GabrielCpp/stablemate/commit/586d593134aad89d14d4f21f748a8c83ae6b4ad8))
* **core:** move the clock port into shared plumbing ([fa5a4f5](https://github.com/GabrielCpp/stablemate/commit/fa5a4f5a7323f0740ee775c6b6f40c8da8f6e64a))
* **ostler:** answer the findings basedpyright reports ([923de54](https://github.com/GabrielCpp/stablemate/commit/923de5494be0cdda19fa5f63fcdaf6b4ad6782a6))
* **ostler:** expose the served-surface predicate ([4820be9](https://github.com/GabrielCpp/stablemate/commit/4820be9d169ba5f1508cb4bbe4db0795a55888e8))
* **ostler:** inject daemon lifecycle timing ([e98cd61](https://github.com/GabrielCpp/stablemate/commit/e98cd61cdd5b374c13fc9735fc6e87cad253fb9e))
* **ostler:** move "what changed since" next to the catalog ([0defc23](https://github.com/GabrielCpp/stablemate/commit/0defc237dd202f0004f66ef15a17ec75f84c1520))
* **ostler:** own the durable QA stack, hard-cut workhorse.stack ([6191e5d](https://github.com/GabrielCpp/stablemate/commit/6191e5d5359c1675fd72fda7cf04e51a6e4a5486))
* **workflows:** give each okf_builder flow its own prompts ([232d552](https://github.com/GabrielCpp/stablemate/commit/232d552220c75c5084056353c1979d02e21585c5))

## [1.1.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v1.0.1...ostler-v1.1.0) (2026-08-14)


### Features

* **ostler:** add created/removed paired lifecycle checks ([6eaf82a](https://github.com/GabrielCpp/stablemate/commit/6eaf82aafba0e362d367265b825901202cd933d1))
* **ostler:** check a rendered region against its documented placement ([c20e489](https://github.com/GabrielCpp/stablemate/commit/c20e489110c0fc2e588ec6151c84555c3c1cb8f0))
* **ostler:** declare where a component sits on the screen ([cba4cfd](https://github.com/GabrielCpp/stablemate/commit/cba4cfd9a5a5d0139078bcd553b3b88b95ec478f))
* **ostler:** drive the browser from inside the scenario process ([765cd59](https://github.com/GabrielCpp/stablemate/commit/765cd595d12568b5e413501390665279d5051dab))
* **ostler:** expose fmt on the Ostler api ([e3b9646](https://github.com/GabrielCpp/stablemate/commit/e3b96466f00e7411a8fb736460d292c35b20adce))
* **ostler:** expose the QA sandbox on the Python API ([8aad923](https://github.com/GabrielCpp/stablemate/commit/8aad923cb78f838c44e11cda269cbd0f3f2d775f))
* **ostler:** flag a normative bullet too long to prove ([595ea9b](https://github.com/GabrielCpp/stablemate/commit/595ea9b81b7faf31833f92077077f3b7c9d0fe20))
* **ostler:** let a mid-journey photograph vet part of a screen ([fab484f](https://github.com/GabrielCpp/stablemate/commit/fab484f24e3792965993a7b1d4ebd8a72c164af7))
* **ostler:** let a scenario assert on the live browser diagnostics ([5d8c150](https://github.com/GabrielCpp/stablemate/commit/5d8c150bd91b26873da6ff13b61a0b4b49a91069))
* **ostler:** load a python QA plan through a describe pass ([37fa53f](https://github.com/GabrielCpp/stablemate/commit/37fa53fcc0e81af30801219523d52f97cb9003a0))
* **ostler:** make a UI scenario vet the screen it photographed ([a4c0d80](https://github.com/GabrielCpp/stablemate/commit/a4c0d80a4a676f2e3ad8447a1dfb0fc01e722597))
* **ostler:** make QA evidence declared, live and computable ([223a01e](https://github.com/GabrielCpp/stablemate/commit/223a01edaf75d1ff5acce1854712d29b872f587b))
* **ostler:** measure the layout beside every QA screenshot ([ea4de08](https://github.com/GabrielCpp/stablemate/commit/ea4de08a65373642fb6c9c72f01051d2cfcf1bfe))
* **ostler:** read the qa context packet in filtered, paged slices ([7cb3ed4](https://github.com/GabrielCpp/stablemate/commit/7cb3ed45d0ae85203c8a4b88c97f98ad53940c36))
* **ostler:** record every screenshot's regions in vet's own format ([fa2d893](https://github.com/GabrielCpp/stablemate/commit/fa2d893f73b57eed9fbcdbc049a96e5d443a96b3))
* **ostler:** record response status in the browser diagnostics ([a88591b](https://github.com/GabrielCpp/stablemate/commit/a88591b103c868b7f10fca9de904a4f462cda79c))
* **ostler:** record the whole console and network in the diagnostics ([79e7f91](https://github.com/GabrielCpp/stablemate/commit/79e7f917c46b747474dc5ddac346a4c47700f28c))
* **ostler:** record why a failed request failed, not just its url ([c7c0ddc](https://github.com/GabrielCpp/stablemate/commit/c7c0ddc921278710209ddc54d2e9fa963d9c92f9))
* **ostler:** refuse a UI scenario that vets nothing ([441451a](https://github.com/GabrielCpp/stablemate/commit/441451aab013633970f9158d7ae79dd79b4d3265))
* **ostler:** report checks that cannot go red ([e5cfe9c](https://github.com/GabrielCpp/stablemate/commit/e5cfe9c0f790d66f83b7493bf6fd0e32b15930a4))
* **ostler:** run a QA scenario as a python function ([ba333d7](https://github.com/GabrielCpp/stablemate/commit/ba333d76eec0017594e676b80c34f3abe77ca28f))
* **ostler:** run a QA scenario as a python function ([8f4797d](https://github.com/GabrielCpp/stablemate/commit/8f4797d2a46d7bd50f287ca3f2132dc1e68de905))
* **ostler:** run a single qa scenario into a scratch directory ([16f1acb](https://github.com/GabrielCpp/stablemate/commit/16f1acbd498331b8bb72d8f20fee3646ce4cb9e9))
* **ostler:** scan a mobile screen's regions from its view hierarchy ([bfe9563](https://github.com/GabrielCpp/stablemate/commit/bfe9563ac3f2e55f663eac8af60e9552d6e934ae))
* **ostler:** stamp a schema key on the browser diagnostics ([105cb82](https://github.com/GabrielCpp/stablemate/commit/105cb822c15f6c73c38bb86c5e72b4be1ee6e2b5))


### Bug Fixes

* **ostler:** bind each QA obligation to the assertion that proves it ([08580cb](https://github.com/GabrielCpp/stablemate/commit/08580cb944d29490004480565f14bdd309198d2b))
* **ostler:** catch a heading that re-parents its neighbour's fields ([a66d92d](https://github.com/GabrielCpp/stablemate/commit/a66d92dae5c91f6a898ac7e74e2630bf285b3ad6))
* **ostler:** fail a qa step when an upstream pipeline stage fails ([b02467c](https://github.com/GabrielCpp/stablemate/commit/b02467c28a348f1b86c79d0c4668a46f55e97a04))
* **ostler:** follow module helpers and constants when reading a plan ([70a70df](https://github.com/GabrielCpp/stablemate/commit/70a70dfcec1152375fa7aafe44c030c62636054a))
* **ostler:** ignore doctor waiver ledger in qa context ([77612cd](https://github.com/GabrielCpp/stablemate/commit/77612cdac17a61a384c1d0851e89014fb2d4822f))
* **ostler:** ignore opencode session artifacts in qa context ([4bba7c0](https://github.com/GabrielCpp/stablemate/commit/4bba7c0b2b6dbdd0cf82efe8e4ce039f7b03799a))
* **ostler:** keep a dry run out of the scored qa ledger ([f2e8040](https://github.com/GabrielCpp/stablemate/commit/f2e80400ec9eba22a849c0a5c9886c02fff969b4))
* **ostler:** keep the check a scenario verified on its ledger record ([1aa9d5c](https://github.com/GabrielCpp/stablemate/commit/1aa9d5c5c8d9d8af86b202f242ad3d050d24f33c))
* **ostler:** let a waiver reach a warn-level finding ([23ac850](https://github.com/GabrielCpp/stablemate/commit/23ac85066a0e7bb30139dc7abea972e73cd83e24))
* **ostler:** make a passing ready_check survive the daemon it describes ([f613b98](https://github.com/GabrielCpp/stablemate/commit/f613b980583f0d3d5ba0d2d1078051782a33f34b))
* **ostler:** make the recorded QA video playable ([41cfbeb](https://github.com/GabrielCpp/stablemate/commit/41cfbeba99c9533190008eba4b993801ed890b0d))
* **ostler:** name the near-miss call a declared check refusal is about ([df8fd5f](https://github.com/GabrielCpp/stablemate/commit/df8fd5feb5c0a00ef1b4f06b05fbd6e74fca7249))
* **ostler:** name the node behind a value-level covers id ([8f40092](https://github.com/GabrielCpp/stablemate/commit/8f40092c848613c25f23741210f1d712bfc3cefc))
* **ostler:** reach the QA harness by a path the platform spells ([a076fea](https://github.com/GabrielCpp/stablemate/commit/a076fea9fa4d1e569979556cfe5da02b502969bd))
* **ostler:** read a $-rooted json_path as the field it names ([f20cccd](https://github.com/GabrielCpp/stablemate/commit/f20cccd34ec031e1cd433e70257ec5c4b80c3d92))
* **ostler:** record an unmet expect_status as a failed assertion ([8541739](https://github.com/GabrielCpp/stablemate/commit/85417392510b87435582703ad91fdc75a7af1f17))
* **ostler:** register a loaded harness module under its own name ([980f72b](https://github.com/GabrielCpp/stablemate/commit/980f72b84fa932cbedc38a58df691161f538730b))
* **ostler:** reject a qa-evidence left over from an earlier run ([dcb4785](https://github.com/GabrielCpp/stablemate/commit/dcb4785216951b3ce6fb27bf38d5369a1efb7c4c))
* **ostler:** report a missing declared check once, not per obligation ([9f15b15](https://github.com/GabrielCpp/stablemate/commit/9f15b15640600574c23f9c29370ec37525aa2559))
* **ostler:** say a required section is missing, not empty ([809b18c](https://github.com/GabrielCpp/stablemate/commit/809b18cd56e44f3314b8d54cebbc46c9822ac06c))
* **ostler:** say why a device screen cannot be vetted yet ([ab8b593](https://github.com/GabrielCpp/stablemate/commit/ab8b5939d5b71fd5e7ba46f455259b37425964bc))
* **ostler:** say why a helper's checks read as no checks at all ([20f9c99](https://github.com/GabrielCpp/stablemate/commit/20f9c995eeef9b1677555b839aad30778f096e7b))
* **ostler:** sink a qa criterion its own run log disproves ([ecb7a5b](https://github.com/GabrielCpp/stablemate/commit/ecb7a5bf54e11950ad147b837423abcee7550bd8))
* **ostler:** sort obligations by natural index ([f6f2104](https://github.com/GabrielCpp/stablemate/commit/f6f2104704781393af19d20664555b2cefb377fb))
* **ostler:** stop a process-exit assertion from satisfying coverage ([d7577aa](https://github.com/GabrielCpp/stablemate/commit/d7577aa403c4daecb5ae9764f47375ef5b3cb136))
* **ostler:** stop a QA plan writing bytecode into the docs tree ([c77af2b](https://github.com/GabrielCpp/stablemate/commit/c77af2ba46c12a330dccc86df09dce84542e99e9))
* **ostler:** stop qa.by_text pinning an exact match nothing renders ([9f29f81](https://github.com/GabrielCpp/stablemate/commit/9f29f8176e79818254fe2cdc2aa4e5dd7a5ffda1))
* **ostler:** stop the grounding gate calling every binary file missing ([84faf4a](https://github.com/GabrielCpp/stablemate/commit/84faf4a1d6155f9183d095504316c9356678ef21))
* **ostler:** stop unstated-precondition inflecting an inflected verb ([79a998c](https://github.com/GabrielCpp/stablemate/commit/79a998c73a22ca05b344135e2115de8edb9ade70))
* **ostler:** stop vet demanding every state in one photograph ([afe0b82](https://github.com/GabrielCpp/stablemate/commit/afe0b824b2d21cd3c1e23dce9a39af32537ebc0c))
* **ostler:** tell an author the check they got wrong, not a canned one ([b3db085](https://github.com/GabrielCpp/stablemate/commit/b3db085cf91eea1e11ffcc35ac1966b7831c874b))


### Code Refactoring

* **ostler:** delete the shell-action vocabulary ([e88ffe4](https://github.com/GabrielCpp/stablemate/commit/e88ffe46227c57a2328a2f00069d989a2ba2318b))
* **ostler:** keep the scanned-element model beside the merge ([ea0295a](https://github.com/GabrielCpp/stablemate/commit/ea0295aa4e1f1a41ceb88d855e7d2c368fe68330))
* **ostler:** measure a bullet's prose with the markdown parser ([83346f6](https://github.com/GabrielCpp/stablemate/commit/83346f6ff0fb38f0607534c167761cc7d2ae7a03))
* **ostler:** point the leftover prose at the Dependencies section ([5ba0973](https://github.com/GabrielCpp/stablemate/commit/5ba097312350af09e4aaa82bddedbf5e7f911027))
* **ostler:** read a story's blockers from the story itself ([82e52ac](https://github.com/GabrielCpp/stablemate/commit/82e52ace4c9acd2e766b8694491a098ec24fcaa2))


### Reverts

* "docs(base-library): say one qa.verify can cover siblings" ([6fba5a6](https://github.com/GabrielCpp/stablemate/commit/6fba5a632b6ef2c76c437465f0d8bd472b5f28b1))

## [1.0.1](https://github.com/GabrielCpp/stablemate/compare/ostler-v1.0.0...ostler-v1.0.1) (2026-08-11)


### Bug Fixes

* **ostler:** capture an aria snapshot with an API playwright still has ([6836da6](https://github.com/GabrielCpp/stablemate/commit/6836da6a0da035670a3912bef358a11372558e36))
* **ostler:** state the role-name rule even when the element is gone ([d3dedbd](https://github.com/GabrielCpp/stablemate/commit/d3dedbdb07609a8769d88ea9dc6b55b891682d7c))

## [1.0.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v0.2.0...ostler-v1.0.0) (2026-08-11)


### ⚠ BREAKING CHANGES

* **ostler:** adopt every backlog bullet
* remove legacy gap and knowledge doc types
* installed skill names change for every repo that selects the `stablemate` pack — `<repo>-stablemate-ostler` becomes `<repo>-ostler`. An agents.yml selecting `stablemate/stablemate-ostler` by hand, a `localInstructions` entry, or a prompt naming an old skill has to be updated; farrier reports the miss with a suggestion rather than installing nothing. In the stablemate repo most installed names are unchanged, because the derived prefix restores them: `ostler` installs as `stablemate-ostler` exactly as before. The two that do move here are `stablemate-coder-workflow` -> `stablemate-workhorse-coder-workflow` and `stablemate-documentation` -> `stablemate-ostler-documentation`.

### Features

* **base-library:** state which platforms each tier of this repo runs on ([43a25eb](https://github.com/GabrielCpp/stablemate/commit/43a25ebd0dd8d9cecc5d8486c19686d5bbf91df6))
* **ostler:** add unblock to clear give-up stamps off stories ([9494861](https://github.com/GabrielCpp/stablemate/commit/9494861382a76520f8defd66512cd97e1ee2bb20))
* **ostler:** adopt every backlog bullet ([804a93c](https://github.com/GabrielCpp/stablemate/commit/804a93cf0462b6e28434ba44d0a9615991382546))
* **ostler:** classify seeds by layer and service ([60f6566](https://github.com/GabrielCpp/stablemate/commit/60f65666b924014290b48039f852651eca530585))
* **ostler:** support contains: for expect: url QA assertions ([6c169c1](https://github.com/GabrielCpp/stablemate/commit/6c169c11e3fd10732c91c64bc1b46dee5b062b24))
* **ostler:** support graph-safe epic reconciliation ([cbbefee](https://github.com/GabrielCpp/stablemate/commit/cbbefee94855ffb24416dfa20923ec86eefe766c))


### Bug Fixes

* **ostler:** accept counter-free id registries ([64e58cd](https://github.com/GabrielCpp/stablemate/commit/64e58cdd546c2edb6bea857f2eeb1b2e1badfe2f))
* **ostler:** drop the ~ deletion marker; deletions need no grounding ([8ca94b0](https://github.com/GabrielCpp/stablemate/commit/8ca94b0ce80d39d318e3fb190e4ab0b80dd2e7ec))
* **ostler:** grant the clipboard to a playwright scenario context ([23bae27](https://github.com/GabrielCpp/stablemate/commit/23bae275d3dc541272a29f5ff93c8f37df29255b))
* **ostler:** ground code bullets naming module-level bindings ([7492401](https://github.com/GabrielCpp/stablemate/commit/749240156757512a22c1c5c12a2044052779c049))
* **ostler:** honour the skip set when selecting the next story to author ([8a3f906](https://github.com/GabrielCpp/stablemate/commit/8a3f9062a1326b940c477ade2e704bbc1dbe212b))
* **ostler:** let a code: bullet ground a deleted symbol with a ~ mark ([23ebff9](https://github.com/GabrielCpp/stablemate/commit/23ebff9955bc12fb1aa9504b6dbe35de3140590a))
* **ostler:** name a typescript local for the declaration enclosing it ([c13c80d](https://github.com/GabrielCpp/stablemate/commit/c13c80d9428b5af2b943811aa06c102d1193520f))
* **ostler:** reject non-object assertion entries instead of crashing ([8c3e9e0](https://github.com/GabrielCpp/stablemate/commit/8c3e9e0d6b0aa2ea17d059e1604d77b456f9c2df))
* **ostler:** stop a shared container symbol obligating every control ([f70ac21](https://github.com/GabrielCpp/stablemate/commit/f70ac210559ba085b423ab00dffeac0c8829c4f1))
* **ostler:** stop a shared file citation from owing live QA evidence ([59b95f3](https://github.com/GabrielCpp/stablemate/commit/59b95f3fde6ed5165c8b624a36f8663e150fd8be))
* **ostler:** stop demanding live QA evidence for pure graph closure ([1e4cc61](https://github.com/GabrielCpp/stablemate/commit/1e4cc6157c0de3219d8482ed127727cec04658e0))
* **ostler:** stop reading EPERM from killpg as a fatal error ([a78dc84](https://github.com/GabrielCpp/stablemate/commit/a78dc842e2e975c72c3471a8af84b09e936d45ab))
* **ostler:** stop truncating a verify ref at a comma in its test name ([56e67c7](https://github.com/GabrielCpp/stablemate/commit/56e67c7306cf53ced70adc11a2693c9fd6a8cc3e))
* verify sibling packages before release ([a70c99a](https://github.com/GabrielCpp/stablemate/commit/a70c99abaddd9c195932a9da506519f473c42833))
* **workflows:** bound the doc and qa-plan reviewers to the story delta ([edb46f5](https://github.com/GabrielCpp/stablemate/commit/edb46f5d82310b7f06481c3987bac2fd47cddc11))


### Performance Improvements

* **ostler:** stop create_spec loading the graph for one directory ([8efe80a](https://github.com/GabrielCpp/stablemate/commit/8efe80a4898713e721253558a597e78955336660))


### Code Refactoring

* name base-library skills after their tool, not after stablemate ([2244a42](https://github.com/GabrielCpp/stablemate/commit/2244a420cfc0c837331f5e4b798dd784093d52c7))
* **ostler:** import the qa package at module scope ([208ca3a](https://github.com/GabrielCpp/stablemate/commit/208ca3a6b5e3a4d804db38a47b1dbcf8d29bc0e9))
* **ostler:** parse Go/TS/PHP/Twig instead of matching them ([1000937](https://github.com/GabrielCpp/stablemate/commit/1000937b07aeaeb08989167ec6292e4429536af3))
* **ostler:** read verify refs by splitting, not by pattern-matching ([22ed640](https://github.com/GabrielCpp/stablemate/commit/22ed640d7e0c0be445773dd6f673ae68957e31f1))
* remove legacy gap and knowledge doc types ([0dfb566](https://github.com/GabrielCpp/stablemate/commit/0dfb566862e77dfbf05f812c6cfbb82e02692021))

## [0.2.0](https://github.com/GabrielCpp/stablemate/compare/ostler-v0.1.0...ostler-v0.2.0) (2026-08-02)


### Features

* **ostler:** inventory package-level go values and named type aliases ([e1345b1](https://github.com/GabrielCpp/stablemate/commit/e1345b1eaae60155c11851b13942728659aa3b0f))
* **ostler:** mark untouched qa obligations as context-only ([7eaf351](https://github.com/GabrielCpp/stablemate/commit/7eaf3510d612c6e0bd03b05b0ccb482fcf15c3d7))


### Bug Fixes

* **ostler:** report a mapping operation instead of crashing on it ([98a806f](https://github.com/GabrielCpp/stablemate/commit/98a806f91b4284273c7e9e2b6efd66ce6698ed12))
* **ostler:** stop a flow reached from a flow becoming a contract ([ad64fd6](https://github.com/GabrielCpp/stablemate/commit/ad64fd6b3db0a39fb97f402c547337c37e6120a7))
* **ostler:** stop fmt duplicating soft-wrapped bullet lines ([729a205](https://github.com/GabrielCpp/stablemate/commit/729a2058f4908f47fcf1a2e17a5bd30248fc0538))
