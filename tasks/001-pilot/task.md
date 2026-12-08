# Equipment slug pilot

## Brief

Generate a slug from a string used as an equipment name. Convert ASCII letters to lowercase, keep ASCII digits, and turn each run of other characters into a single separator between groups. A name with no ASCII letters or digits returns an empty string. Keep the existing function and export.

The regression cases are in `pilot/equipment-slug.test.cjs`. The implementation assignment is limited to `pilot/equipment-slug.cjs`.

## Status

Architecture and independent baseline QA are complete. The task is **complete** after one implementation attempt and independent final QA. At intake for this checkpoint, HEAD was `d81d5639bdee89d6f9ad271306ee01b24d1bc7d0`. Only this task file was modified, and there were no untracked paths or changes under `pilot/`.

## Proposed correction

The named `dev-team-architect` agent reviewed the brief, implementation, and fixture. The sole assigned write path for `dev-team-implementer` is `pilot/equipment-slug.cjs`.

Replace the whitespace-only normalization inside `equipmentSlug` with extraction of contiguous ASCII alphanumeric groups (`[A-Za-z0-9]+`) from the original string. Lowercase the groups and join them with `-`. Return `''` when no groups match. Match before lowercasing so that `\u212A` and other non-ASCII input are treated as separators. Preserve the function and CommonJS export. The existing suite checks lowercasing and whitespace, digits and punctuation, empty output, and non-ASCII handling. No new dependencies are needed.

The plan assumes string input, as specified in the brief. After implementation, review the diff to confirm the assigned code path, signature, and export, then require exit code `0` and four passing cases from the fixture command below.

## Baseline evidence

The named `dev-team-qa` agent independently ran `node --test pilot/equipment-slug.test.cjs` from the repository root and confirmed that `pilot/` matched HEAD. Baseline verdict **FAIL**. The command exited with code `1` and reported four tests, one pass, three failures, zero skips, and zero cancellations. QA verified the existing function and CommonJS export through source inspection and the fixture import.

| Case | Expected | Actual |
| --- | --- | --- |
| Lowercase and whitespace | `enchanted-steel-sword` | `enchanted-steel-sword` |
| Digits and punctuation | `mk-2-steel-sword` | `mk.-2-/-steel---sword!` |
| No ASCII alphanumerics | `''` | `!!!-/` |
| Non-ASCII letter (`\u212A`) | `iron-plate` | `ironkplate` |

## First correction

The named `dev-team-implementer` completed the correction in blob `5c5a8777b245334cfeacbce23b9c7f968b93b08d`. Its fixture run exited with code `0` and four passing tests.

## Final QA

The named `dev-team-qa` independently reviewed the same implementation blob and returned **PASS**. From the repository root, `node --test pilot/equipment-slug.test.cjs` exited with code `0` and reported four passes, zero failures, zero skips, and zero cancellations. QA verified the ASCII matching and separator behavior, the `equipmentSlug(name)` signature, and the CommonJS export.

`git diff --check HEAD` passed. The regression fixture matches HEAD. Git status showed only `pilot/equipment-slug.cjs` and this task record modified, with no untracked paths.

## Next action

None. The task is complete.
