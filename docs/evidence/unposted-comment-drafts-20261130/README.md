# Unposted comment drafts recovered from /tmp (2026-11-30)

Recovered because they existed only under `/tmp` and would be lost on reboot. Each was
checked against the target issue's **body plus all comments** using a distinctive mid-file
phrase (not just the first line, which is how an earlier check produced false negatives).
These five did NOT match anything posted, so they are either unsent drafts or content that
was revised before posting. Preserved here rather than deleted; **nothing has been posted
from this directory** -- sending them needs a decision on whether the analysis still holds.

| File | Likely target | Matched on issue? | Subject |
|---|---|---|---|
| `corr32.md` | #32 | no | correction to a packaging speculation; two pre-existing failures |
| `170-corr.md` | #170 | no | "the symptom I reported here is not what..." + fix currently unreachable |
| `170-idx.md` | #170 | no | concrete lead found re-reading own evidence; cross-check vs original observation |
| `issue-delete-file.md` | #392 | no | works with the stock system driver prefix |
| `issue-emulator-version.md` | #393 | no | run does not pin the engine version (`None`) |

## The "Likely target" column above is WRONG -- verified against the live repo (2026-11-30)

The targets were inferred by filename, never checked against issue content. Reading each issue's
body and all comments shows four of the five have no valid home:

| File | Guessed | Actual subject of that issue | Verdict |
|---|---|---|---|
| `corr32.md` | #32 | "Phase 3 cellular loader has incorrect driver-order assumptions" -- CLOSED, 4 comments | Wrong topic. Also the claim it retracts ("dependencies are incomplete") is **not present** in #32's body or comments, so there is nothing to correct. |
| `170-corr.md` | #170 | "No pre-flight gate for gimbal presence: bluez cache..." -- CLOSED | Wrong topic. #170 body+comments do not mention `delete-file` at all. |
| `170-idx.md` | #170 | same as above | Wrong topic, same reason. |
| `issue-delete-file.md` | #392 | "RAW+JPEG companion DELIVERY: v121 names companions via gp_camera_get_extra_capture_files" -- OPEN | Wrong topic. #392 body+comments do not mention `delete-file`. |
| `issue-emulator-version.md` | #393 | "release-fwpkt.sh verifies the astro kit in phase 6 but installs it in phase 7" -- OPEN, 0 comments | Plausibly related (both are release-gate hygiene) but a different defect: this draft is about `emulator_version: None` in check-arm-emulation.py output. |

`gh search issues "delete-file"` and `"delete-file K-1"` across the repo return no issue about
deleting files from a Pentax body. **The --delete-file finding has never been filed.** The three
related drafts (`issue-delete-file.md`, `170-corr.md`, `170-idx.md`) are one coherent thread --
index argument returns 0, filename argument returns -6/-108 -- and belong in a NEW issue together,
not scattered as comments on unrelated ones.

Recommendation: do not post any of these five as comments. If the delete-file finding is still
wanted, open one new issue from `issue-delete-file.md` and fold in the index-vs-name reconciliation
from `170-idx.md`; `corr32.md` is moot because the claim it retracts was never posted.

For completeness, these /tmp drafts WERE confirmed already posted and were left alone:
`i1.md` -> #394 body, `i2.md` -> #395 body, `issue-phase-ordering.md` -> #393,
`issue392-comment.md` and `issue392-followup.md` -> #392 comments.

Method note that matters: matching only issue **comments** produced false "NOT FOUND" for
#394/#395, which were filed as issues so their text lives in the **body**. Any future
duplicate check must search body + comments together.

Second method note, from the 2026-11-30 re-check above: inferring a target issue from a **filename**
is not evidence. `170-corr.md` and `issue-delete-file.md` were mapped to #170 and #392 purely by
name, and both mappings are wrong. Confirm a target by reading the issue's title and body before
posting anything to it.
