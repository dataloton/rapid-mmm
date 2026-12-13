## What this changes

<!-- One or two sentences. Link the issue it closes, if any. -->

## Checklist

- [ ] **Tests:** the default `pytest` passes from a fresh clone, and any
      marker suites this touches (`-m hb`, `-m pymc`, ...) pass too.
- [ ] **Fail-once:** each new test failed before the fix (or with the
      thing it checks broken on purpose). How I made it fail:
- [ ] **Docs:** the docs, CHANGELOG ([Unreleased]) and, for a fix or a
      decision, a LEARNINGS line are updated in this pull request.
- [ ] **No client data:** only synthetic or public data; no client names,
      exports or figures derived from client data.
- [ ] **No absolute paths:** no path from a drive letter or a home folder
      in code, data or exports; paths are relative to the repository.
- [ ] **Criteria unchanged,** or the change is stated here: no seed,
      threshold or synthetic data changed to make a test pass.
