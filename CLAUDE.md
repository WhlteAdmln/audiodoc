# CLAUDE.md

@AGENTS.md

This file holds the development standards of the project. Project facts live in `README.md`, `CONTRIBUTING.md` and `pyproject.toml`, and the planned work lives in the GitHub issues of the repository.

## Language

Code, comments, documentation, `CHANGELOG.md`, GitHub issues, commits and pull requests are in English; a document with a `.ru.md` twin is updated in both languages.

## Issues

- An issue has a title prefix (`[Bug]:`, `[Feature]:`, `[Refactor]:` or `[Docs]:`), exactly one label (`bug`, `refactor`, `enhancement` or `documentation`) and the sections of the matching template in `.github/ISSUE_TEMPLATE/`.
- When several related issues are created together, each gets an `## Order` section with its step, the previous and next issue and its dependencies.
- The next issue is the first open one in the sequence of its `## Order` section whose previous issue and dependencies are closed. Issues without an `## Order` section go by label priority (`bug`, `refactor`, `enhancement`, `documentation`), then by ease.
- Do what the issue describes (for a bug: the expected behavior; otherwise: the proposed solution) and nothing else (rule 12 of `AGENTS.md`). Behavior and public APIs do not change unless the issue says so.
- One issue gets one pull request.

## Definition of done

1. `make check` (or `make -k check` to see every failure) is green. Never claim a gate passed without running it. After the final `make check`, run `make clean`, so no build, coverage or cache artifacts stay in the working tree.
2. `CHANGELOG.md` has entries under `[Unreleased]`, in the section order Added, Changed, Deprecated, Fixed, Removed, Security (`scripts/check_changelog.py` enforces it). Each entry is one short sentence that starts with a link to the issue (`[#<number>](<issue URL>)`); the details stay in the issue. A change to the agent instructions alone (`CLAUDE.md`, `AGENTS.md`) gets no entry, since it does not change the project.

## Pull requests

- The pull request text follows `.github/pull_request_template.md`, including the `Closes #<number>` line. An issue is closed by its pull request, never by hand.
- Branch names, commit messages and pull request titles and text follow the style of the repository history (`git log`, `gh pr list --state merged`) and add nothing that history does not use, such as issue numbers in titles.
- Commit, issue and pull request text carries no generated-by attribution line (never `🤖 Generated with [Claude Code](https://claude.com/claude-code)` or similar) and does not describe the local environment: no local paths, user names, machine names or operating system details.
- Pull requests are merged with a merge commit (`gh pr merge <number> --merge`).
- Files, CI workflows and CI jobs are renamed only when an issue asks for it.

## Standards

### General

- Use a mature, maintained library when one is already a dependency or the replacement is clearly smaller and safer; justify a new dependency in the answer.
- Verify facts against primary sources (installed package source, repository files, PyPI, official documentation), not memory.
- Python 3.11 syntax, line length 88. `ruff format` joins lines, so a split literal can come back on one line; `ISC004` requires parentheses around implicit concatenation. A very long line with an invisible character (for example the emoji variation selector) is fixed by writing the character as `\ufe0f`, not by a suppression.
- Never edit `requirements-lock.txt` by hand; use `make lock`. Do not run `uv pip compile` or `pip freeze` into it.

### Lint, types, coverage

- No new suppression. If one is unavoidable, use the narrowest code and a one-line reason on the same line.
- pylint: no blanket disables; only `# pylint: disable=<code>  # reason` or `# pylint: disable-next=<code>  # reason`. `I0021` (useless suppression) is fatal, and a duplicated pragma also raises it. A pragma counts towards the line length. `I0011` and `I0020` in the output are the normal report of allowed suppressions.
- Coverage never drops and `fail_under` is never lowered. A gate that was green does not turn red. The test count does not fall, except for tests of functionality that the issue deletes; list them.
- Replace `Any` only where a precise type is obvious.

### Tests

New and changed tests follow these rules even where older tests do not yet; open issues track the gap.

- One test file per production unit, at the mirrored path (`pkg/a/b.py` → `tests/unit/a/test_b.py`; a module with several classes gets one file per class). Tests that target no single module live in `tests/unit/project/` or `tests/unit/scripts/`. `scripts/check_test_layout.py` enforces this. Parametrize instead of expanding into files.
- Test names are sentences that start with a verb (`test_builds_html_page`). No comments (except tool pragmas with a reason) and no docstrings in test functions.
- One assert per test, with a failure message: `assert actual == expected, "what is wrong"`. Compare an empty result with a typed literal (`expected_empty = []`, then `assert value == expected_empty, "message"`), not with truthiness. Inputs are irregular and differ between tests, never `"foo"`. Literals are local variables, not inlined and not module constants.
- No `unittest.mock`, `MagicMock`, `AsyncMock` or `assert_called*`. Fakes live in `tests/support/`, one per external collaborator; no class is defined inside a test function; no inheritance to reuse test tools. `monkeypatch` is for environment variables and unavoidable seams.
- Test through the public interface; no private names, no `SLF001` or `protected-access`. Do not assert on logs unless the unit under test is logging. Do not test getters, setters or constructors.
- No shared mutable state: function-scoped fixtures only, with `@pytest.fixture(name=...)`. Temporary files only in `tmp_path`; never mock the file system; no arbitrary `sleep`. Clean up before a test, not after.
- No `pytest.fail` and no "does not raise" tests. A test that asserts wrong behavior is marked `pytest.mark.skip(reason=...)` and listed in the answer.
- Tests need no network, GPU or real secrets. Integration tests are marked and excluded from the default run. Child processes use `spawn` and import the test module, so keep modules import-safe. Do not add heavy imports to a `conftest.py`.

### Documentation

`README.md`, `CONTRIBUTING.md`, `docs/` and the changelog describe the behavior that exists. Update them in the same issue as the code. `scripts/check_docs.py` checks links, settings, commands and section parity of the Russian twins. Every paragraph and list item is one line (markdownlint `MD013` is off).

## Working economy

- Do mechanical changes with a throwaway script and run `python -m compileall -q` after a script that rewrites code.
- Run targeted tests while editing and the full gates once at the end.
