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

For completeness, these /tmp drafts WERE confirmed already posted and were left alone:
`i1.md` -> #394 body, `i2.md` -> #395 body, `issue-phase-ordering.md` -> #393,
`issue392-comment.md` and `issue392-followup.md` -> #392 comments.

Method note that matters: matching only issue **comments** produced false "NOT FOUND" for
#394/#395, which were filed as issues so their text lives in the **body**. Any future
duplicate check must search body + comments together.
