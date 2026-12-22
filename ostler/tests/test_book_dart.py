from __future__ import annotations

from pathlib import Path

import pytest

from book_fakes import commit_files, git

from ostler.book.codereach import CodeReach

APP = {
    "pubspec.yaml": "name: acme\n",
    "lib/home_screen.dart": """import 'package:acme/widgets/widgets.dart';
import 'package:http/format.dart';
import 'state/home_state.dart';
import 'words.dart' as words;

@immutable
class HomeScreen extends ConsumerWidget {
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final open = ref.watch(homeStateProvider);
    return CountCard(label: '${words.title('home')} $open');
  }
}

class Unrelated {}
""",
    "lib/words.dart": "String title(String of) => switch (of) { 'home' => \"Home's }\", _ => '' };\n\nconst unused = {'a': 1};\n",
    "lib/widgets/widgets.dart": "export 'count_card.dart';\n",
    "lib/widgets/count_card.dart": "class CountCard extends StatelessWidget {\n  const CountCard({required this.label});\n  final String label;\n}\n",
    "lib/state/home_state.dart": """import 'counting.dart';

part 'home_state.g.dart';

@Riverpod(keepAlive: true)
class HomeState extends _$HomeState {
  int build() => 4;
}
""",
    "lib/state/home_state.g.dart": "part of 'home_state.dart';\n\nfinal homeStateProvider = Provider(() => counted(HomeState()));\n",
    "lib/state/counting.dart": "int counted(Object from) {\n  return 4;\n}\n",
    "lib/format.dart": "String stray() => 'never used';\n",
}


@pytest.fixture
def app(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    commit_files(tmp_path, APP, "feat: app")
    return tmp_path


def reached(app: Path, name: str = "HomeScreen") -> set[str]:
    return set(CodeReach(str(app), "HEAD").reach("lib/home_screen.dart", name).symbols)


def test_a_screen_reaches_what_it_draws_through_exports_parts_and_a_named_import(app: Path) -> None:
    assert reached(app) == {
        "lib/home_screen.dart::HomeScreen",
        "lib/widgets/count_card.dart::CountCard",
        "lib/state/home_state.g.dart::homeStateProvider",
        "lib/state/home_state.dart::HomeState",
        "lib/state/counting.dart::counted",
        "lib/words.dart::title",
    }


def test_a_method_is_read_as_its_class_and_a_name_the_file_lacks_is_not_found(app: Path) -> None:
    code = CodeReach(str(app), "HEAD")

    assert "lib/state/counting.dart::counted" in code.reach("lib/home_screen.dart", "HomeScreen.build").symbols
    assert not code.reach("lib/home_screen.dart", "HomePage").found


@pytest.mark.parametrize(("path", "old", "new", "moved"), [
    pytest.param("lib/state/counting.dart", "return 4;", "return 5;", True, id="what a generated part calls"),
    pytest.param("lib/words.dart", "Home's", "House's", True, id="a text a filled string asks for"),
    pytest.param("lib/words.dart", "'a': 1", "'a': 2", False, id="a neighbour nobody uses"),
    pytest.param("lib/state/counting.dart", "return 4;", "// four\n  return 4;", False, id="a comment"),
])
def test_a_screen_is_stale_only_for_code_it_reaches(app: Path, path: str, old: str, new: str, moved: bool) -> None:
    before = CodeReach(str(app), "HEAD").reach("lib/home_screen.dart", "HomeScreen").digest
    commit_files(app, {path: APP[path].replace(old, new)}, "fix: change")

    after = CodeReach(str(app), "HEAD").reach("lib/home_screen.dart", "HomeScreen").digest

    assert (before != after) is moved
