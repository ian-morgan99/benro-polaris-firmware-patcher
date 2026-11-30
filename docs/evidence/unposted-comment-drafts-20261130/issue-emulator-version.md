# Observed

The ARM emulation release gate writes a machine-readable record whose `emulator_version` field is
`None`, so the run does not pin the engine version that produced the result.

Reproduced on `beast`, 2026-11-29, harness `a81b88df95cd986dbb91768a78574854a907715c`:

```
$ ./.venv/bin/python scripts/release/check-arm-emulation.py \
    --build out/astro-v121-companion-reporting-complete-kit-20261128 \
    --harness-src .../benro-polaris-test-harness/src --output /tmp/arm-gate-v121.json
binary sha256      : fcce947ff5525629 (matches install-manifest.json)
entry address      : 0x15ed8
loader result      : pass
instructions       : 100000 of 100000 budget
relocations        : 265 resolved / 0 unresolved
stub calls         : 0
REAL_EXIT=0

$ python3 -c "import json;d=json.load(open('/tmp/arm-gate-v121.json'));print(d['emulator_version'])"
None
```

The installed engine is Unicorn 2.1.4 (`python3 -c "import unicorn; print(unicorn.__version__)"`), and
the harness contract carries the version elsewhere — `tests/test_arm_emulator.py:184` and
`tests/test_lifecycle_partial.py:268` both construct results with `emulator_version="unicorn-2.1.4"`.
So the field exists in the contract and is populated by the test suites, but the release gate's own
record leaves it null.

## Why it matters

The gate's stated design property is that every run is bound to "input binary SHA-256, patcher
commit, harness revision, emulator version, fixture/stub profile, command, and full machine-readable
result" (`docs/ARM_EMULATION.md`). Of those, the record does capture `binary_sha256`,
`harness_revision`, `instructions_executed`, `instruction_budget`, `relocations_resolved` and
`relocations_unresolved`. `emulator_version` is the one that is missing.

This matters because the engine has already changed behaviour in ways that mattered to this project:
the VFP/NEON gap was resolved by setting `FPEXC.EN` and was previously misdiagnosed as an engine
limitation (`docs/emulator/CAPABILITY-MATRIX.md`, `pgphoto` row). A result recorded without the engine
version cannot be re-interpreted later if a Unicorn upgrade changes instruction coverage — which is
exactly the class of finding that record was meant to protect against.

## Proposed fix

Populate the field from the installed package rather than a literal, so it cannot drift:

```python
import unicorn
emulator_version = "unicorn-%s" % getattr(unicorn, "__version__", "unknown")
```

and write it into the record on failure paths too, consistent with the existing truthful-failure
policy ("`mode`, `instructions_executed`, `stub_calls` and best-effort `final_registers` are populated
on failure paths too, so a faulting run cannot report the defaults").

Low risk: one field in the output record, no change to emulation behaviour.

## Notes

Found while running the gate against the installed v121 bytes as part of establishing the K-1 II
PC-side ceiling. The gate itself passed on those bytes; this is a record-completeness gap, not an
emulation defect.

Evidence: `BenroPolarisPatcher/docs/evidence/k1ii-arm-harness-ceiling-20261129/FINDINGS.md` section 3
(commit 8e7933ec).
