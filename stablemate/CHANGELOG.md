# Changelog

## [1.0.0](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.3.1...stablemate-v1.0.0) (2026-12-19)


### ⚠ BREAKING CHANGES

* **workflows:** the flows epic-edit, story-edit, epic-author, story-author, finalize, draft, pm-review and gap-answer are gone, and a milestone whose outcome holds no numbered request line is refused.

### Bug Fixes

* **stablemate:** require ostler 9.0.0 ([eacdd1c](https://github.com/GabrielCpp/stablemate/commit/eacdd1ca7547b201729d4349ea4eb37997e1d516))
* **stablemate:** require stablemate-groom 3.0.0 ([0802da2](https://github.com/GabrielCpp/stablemate/commit/0802da2b71d89f40f7295582d4159f675ff01b17))
* **stablemate:** require the newest release of each tool ([40c6307](https://github.com/GabrielCpp/stablemate/commit/40c6307096d65349cd6ef7917564af6667c6fbce))


### Code Refactoring

* **workflows:** move launch code into coder launch ([7de3536](https://github.com/GabrielCpp/stablemate/commit/7de3536764b59c4ca8a4bee0bc95b49d43412871))
* **workflows:** rebuild author as two judged splits ([ddfab3f](https://github.com/GabrielCpp/stablemate/commit/ddfab3f9af791c84290939d20836c4a4ca6fd4ec))

## [0.3.1](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.3.0...stablemate-v0.3.1) (2026-11-30)


### Bug Fixes

* **stablemate:** require the newest release of each tool ([87bf43a](https://github.com/GabrielCpp/stablemate/commit/87bf43a0d86c9f17a89830bd7920d01796003378))

## [0.3.0](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.2.5...stablemate-v0.3.0) (2026-11-27)


### Features

* **stablemate:** attach an Antigravity plugin to each release ([03d31f1](https://github.com/GabrielCpp/stablemate/commit/03d31f1b5f89ce7dc630638903573a1fa5baee0c))


### Bug Fixes

* **stablemate:** require the newest release of each tool ([b16b0e5](https://github.com/GabrielCpp/stablemate/commit/b16b0e5f3273d238cc8ff29a193b8eab584f865b))
* **stablemate:** require workhorse-workflows 5.1.1 ([c8fc375](https://github.com/GabrielCpp/stablemate/commit/c8fc375ccefff1e01483271091be0aa71969e992))
* **stablemate:** require workhorse-workflows 5.2.0 ([21a8572](https://github.com/GabrielCpp/stablemate/commit/21a857242d4132c5579c7b8d2d8fca384abcbd6d))


### Code Refactoring

* **farrier:** leave the Antigravity plugin to the library ([32ca058](https://github.com/GabrielCpp/stablemate/commit/32ca058b4770ca53fca0d191e7ed70a52a2e127d))

## [0.2.5](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.2.4...stablemate-v0.2.5) (2026-11-25)


### Bug Fixes

* **stablemate:** require the newest release of each tool ([a06e404](https://github.com/GabrielCpp/stablemate/commit/a06e40458b591bed68d81621b6ffce9f66934672))

## [0.2.4](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.2.3...stablemate-v0.2.4) (2026-11-25)


### Bug Fixes

* **stablemate:** require the newest release of each tool ([5b6c67a](https://github.com/GabrielCpp/stablemate/commit/5b6c67a0eef9bab47b87c6322879073f93b05d2c))

## [0.2.3](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.2.2...stablemate-v0.2.3) (2026-11-24)


### Bug Fixes

* **stablemate:** require the newest release of each tool ([d062107](https://github.com/GabrielCpp/stablemate/commit/d062107a86c7b3edea3bfd31744109fbd48d38f8))

## [0.2.2](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.2.1...stablemate-v0.2.2) (2026-10-29)


### Bug Fixes

* **stablemate:** allow farrier 5.x, ostler 5.x ([56e4899](https://github.com/GabrielCpp/stablemate/commit/56e4899abfd5d89d862e1a8c98322ba18e65a9c8))

## [0.2.1](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.2.0...stablemate-v0.2.1) (2026-10-26)


### Bug Fixes

* **stablemate:** allow ostler 5.x ([f4b2ca8](https://github.com/GabrielCpp/stablemate/commit/f4b2ca8f4a8bf907df792c125d6ab41ed365e416))


### Reverts

* **stablemate:** pin ostler 4.x again ([c4c9a53](https://github.com/GabrielCpp/stablemate/commit/c4c9a53a56d8a9e5c9b937f38a303c042c162c43))

## [0.2.0](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.1.1...stablemate-v0.2.0) (2026-10-26)


### Features

* **stablemate:** install saddlebag and put its command on PATH ([359177f](https://github.com/GabrielCpp/stablemate/commit/359177f015ec6fd61ea4497e1358be26c03120b9))
* **stablemate:** put every tool's commands on PATH from the umbrella ([b2ee428](https://github.com/GabrielCpp/stablemate/commit/b2ee42864df1a2b369e46f35401b5f6cd3c23c32))


### Bug Fixes

* **stablemate:** allow the new majors of its siblings ([f250d02](https://github.com/GabrielCpp/stablemate/commit/f250d02f2eca9323fe509999eac0ea919cecc55a))
* **stablemate:** expose workhorse-review-debt from the umbrella ([bf3f448](https://github.com/GabrielCpp/stablemate/commit/bf3f4486e45e29986c093eb6b85e27ee36ebf056))

## [0.1.1](https://github.com/GabrielCpp/stablemate/compare/stablemate-v0.1.0...stablemate-v0.1.1) (2026-10-15)


### Bug Fixes

* **stablemate:** allow each tool's major instead of one exact version ([0323d3d](https://github.com/GabrielCpp/stablemate/commit/0323d3d86679a610a765d1221df4e44dff07d748))
* **stablemate:** allow workhorse-workflows 3.x ([1adfe1f](https://github.com/GabrielCpp/stablemate/commit/1adfe1f72620aab755c344402e2d763a67fcd0e0))
