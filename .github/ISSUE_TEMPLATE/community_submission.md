---
name: Community submission
about: Propose or discuss community content (strategy, pipeline, indicator, concept, repo)
title: "[community] "
labels: [community]
---

**What are you contributing?**
- [ ] Strategy (`community/strategies/<author>-<name>/`)
- [ ] Pipeline (`community/pipelines/<author>-<name>/`)
- [ ] Library indicator or concept (`community/library/...`)
- [ ] Repo (a PR to `library/repos.json`)

**Author (GitHub handle)**
The human credited for this content.

**Summary**
One or two lines on what it is.

**Does the repo already support this?**
If anything is missing (a pipeline runner, a data source, an engine option), describe it here
so it can be tracked. Link this issue from your PR's `requires:` where applicable.

**Checklist**
- [ ] I will run `tools/check_community.py` and it passes.
- [ ] `RESULTS.md` reports a costed, out-of-sample backtest with its data source and dates.
- [ ] No keys or secrets anywhere.
- [ ] I understand results are hypothetical and not investment advice.
