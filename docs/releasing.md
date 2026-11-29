# Releasing

The `voxx` package on PyPI and the skill in `skills/voxx/` are released together from one tag: the skill's launcher runs `uvx voxx@<version>`, so the package of that version must be on PyPI before anyone installs the skill from the tag.

The agent runs every step but the upload, which needs the user's PyPI credentials.

## 1. Set the version

Pick the version from what changed since the last tag (`git log v<last>..dev`): before 1.0, a new feature or a change users notice bumps the minor version (0.5.0 → 0.6.0), and fixes alone bump the patch (0.5.0 → 0.5.1). When the commits leave it open, ask the user.

Set the same version in all three places, then run `uv lock`:

- `version` in `pyproject.toml`
- `uvx voxx@<version>` in `skills/voxx/scripts/voxx`
- `version` in `.claude-plugin/plugin.json`

`tests/test_release.py` fails until they agree.

## 2. Check

```sh
uv run basedpyright
uv run pytest
VOXX_TEST_RELEASE=1 uv run pytest tests/test_release.py
```

`VOXX_TEST_RELEASE=1` also builds the wheel and the sdist and checks what they ship; the default `uv run pytest` skips that.

The real-model tests stay out of a release: a release commit changes only the version, and each commit that touched an Engine or a real Model already ran them, as `AGENTS.md` asks.

## 3. Build

```sh
rm -rf dist
uv build
```

This writes `dist/voxx-<version>.tar.gz` (the sdist) and `dist/voxx-<version>-py3-none-any.whl` (the wheel), and uploads nothing. Try the wheel the way the skill will run it, outside the source tree:

```sh
uvx --from ./dist/voxx-<version>-py3-none-any.whl voxx doctor
```

## 4. Publish

Upload before `main` moves: `main` is what `npx skills add` installs, so its launcher must never pin a version PyPI lacks ([git workflow](git-workflow.md)).

1. Commit the release on `dev` (or the hotfix branch) and push it.
2. Hand the upload to the user, as this exact command, and wait until they say it is done:

   ```sh
   uv publish dist/*
   ```

   They run it in their own terminal, where `uv publish` prompts for their PyPI credentials.
3. Check that `uvx --refresh voxx@<version> doctor` runs from PyPI.
4. Fast-forward `main` to the release commit, tag it, and push both:

   ```sh
   git switch main
   git pull --ff-only origin main
   git merge --ff-only dev
   git tag v<version>
   git push origin main v<version>
   git switch dev
   ```

5. Create a GitHub release from the tag, titled `voxx <version>`. Write its notes in the shape of the last release's (`gh release view v<last>`): a sentence on what the version brings, the `uvx voxx@<version> doctor` and skill-update lines, then **What's new** and **Changed**, from the commits and ADRs since the last tag.
