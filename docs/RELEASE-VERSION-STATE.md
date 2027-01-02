# Polaris display firmware-version release state

Benro Connect must receive the exact five-component version from code 780.
The release builder treats the value below as the last accepted display version
and refuses to build a candidate that is unchanged, lower, from another
version family, or missing the fifth build component.

## The v-number and the display version are the same number

For the Astro series `astro-vNNN-...` must ship as `6.0.0.54.NNN`. They are one
release carrying two names, not two counters: the v-number is what folders,
receipts and issues call it, and the fifth component is what `/app/FwVer` and
Benro Connect show. If they differ, the device cannot tell you which build is on
it, which defeats the purpose of printing a version at all.

**astro-v113 shipped as 6.0.0.54.111.** Cause: kit-only releases (astro-v111,
astro-v112) publish SD archives only, so they consume a v-number without ever
claiming a display version, and the two counters fell out of step. `build-astro-candidate.sh`
takes `--display-fwver` and `--build-id` as independent arguments and never
compared them; `build-release-candidate.sh` derives one from the other and so was
unaffected. 13 of 16 published Astro packets were already aligned.

Enforced fail-closed by `verify_display_fwver_monotonic.py --build-id`, wired
into `build-astro-candidate.sh`. A candidate id with no parseable v-number is
refused rather than skipped, because unreadable and drifted look identical to the
caller. Pinned by `tests/test_release_number_matches_display_fwver.py`.

Kit-only releases must therefore either claim a display version too, or not take
a v-number. Do not let the counters drift again to avoid a version bump.

`o-vNNN` with letter suffixes (`o-v12c`, `o-v12d`) is the **retired** naming
convention that predates the Astro flow. Registry rows using it are historical
records and must not be used as precedent: no new release may take that form.
The current convention is

    astro-vNNN-<slug>-<YYYYMMDD>   published as   6.0.0.54.NNN

one number, two renderings.

```text
last_display_fwver=6.0.0.54.148
```

`.108` was claimed and published 2026-11-13 by the Astro candidate flow by hand.
As of 2026-11-15, `build-astro-candidate.sh` checks the registry before building
and records the version plus both exact source commits after the shared gate
and identity checks pass. The manual-claim descriptions below are historical,
not instructions for new releases.

Backfilled 2026-11-07. `.97` and `.98` were both issued but never recorded here, so
`--next` offered `.96` while `.97` was already published *and* running on hardware --
issue #169's exact failure mode. A candidate built from a feature branch was then
labelled `.97`, colliding with the live build.

`.99` was claimed and published 2026-11-08 by the Astro candidate flow, which has no
version-claim step of its own -- `build-astro-candidate.sh` takes `--display-fwver` as an
argument and nothing writes back to this file. The entry below was added by hand for that
reason. Until the Astro flow claims versions itself, a `.99`-style collision stays possible
the moment anyone passes a number that was not checked against this registry.

## Consumed-version registry (authoritative)

Every display version ever issued is listed below. `verify_display_fwver_monotonic.py`
reads these lines and refuses to hand out any of them again, **regardless of what
`last_display_fwver` says**. The list is append-only: never delete or edit an
entry, only add one when a candidate is claimed.

```text
consumed_display_fwver=6.0.0.54.108
consumed_display_fwver=6.0.0.54.148
consumed_display_fwver=6.0.0.54.147
consumed_display_fwver=6.0.0.54.146
consumed_display_fwver=6.0.0.54.145
consumed_display_fwver=6.0.0.54.144
consumed_display_fwver=6.0.0.54.143
consumed_display_fwver=6.0.0.54.142
consumed_display_fwver=6.0.0.54.141
consumed_display_fwver=6.0.0.54.140
consumed_display_fwver=6.0.0.54.139
consumed_display_fwver=6.0.0.54.138
consumed_display_fwver=6.0.0.54.137
consumed_display_fwver=6.0.0.54.136
consumed_display_fwver=6.0.0.54.135
consumed_display_fwver=6.0.0.54.134
consumed_display_fwver=6.0.0.54.133
consumed_display_fwver=6.0.0.54.132
consumed_display_fwver=6.0.0.54.131
consumed_display_fwver=6.0.0.54.130
consumed_display_fwver=6.0.0.54.129
consumed_display_fwver=6.0.0.54.128
consumed_display_fwver=6.0.0.54.127
consumed_display_fwver=6.0.0.54.126
consumed_display_fwver=6.0.0.54.125
consumed_display_fwver=6.0.0.54.124
consumed_display_fwver=6.0.0.54.123
consumed_display_fwver=6.0.0.54.122
consumed_display_fwver=6.0.0.54.121
consumed_display_fwver=6.0.0.54.120
consumed_display_fwver=6.0.0.54.119
consumed_display_fwver=6.0.0.54.118
consumed_display_fwver=6.0.0.54.117
consumed_display_fwver=6.0.0.54.116
consumed_display_fwver=6.0.0.54.115
consumed_display_fwver=6.0.0.54.114
consumed_display_fwver=6.0.0.54.113
consumed_display_fwver=6.0.0.54.111
consumed_display_fwver=6.0.0.54.110
consumed_display_fwver=6.0.0.54.109
consumed_display_fwver=6.0.0.54.107
consumed_display_fwver=6.0.0.54.99
consumed_display_fwver=6.0.0.54.106
consumed_display_fwver=6.0.0.54.105
consumed_display_fwver=6.0.0.54.104
consumed_display_fwver=6.0.0.54.103
consumed_display_fwver=6.0.0.54.102
consumed_display_fwver=6.0.0.54.101
consumed_display_fwver=6.0.0.54.100
consumed_display_fwver=6.0.0.54.67
consumed_display_fwver=6.0.0.54.98
consumed_display_fwver=6.0.0.54.97
consumed_display_fwver=6.0.0.54.95
consumed_display_fwver=6.0.0.54.94
consumed_display_fwver=6.0.0.54.92
consumed_display_fwver=6.0.0.54.90
consumed_display_fwver=6.0.0.54.89
consumed_display_fwver=6.0.0.54.88
consumed_display_fwver=6.0.0.54.87
consumed_display_fwver=6.0.0.54.86
consumed_display_fwver=6.0.0.54.85
consumed_display_fwver=6.0.0.54.78
consumed_display_fwver=6.0.0.54.77
consumed_display_fwver=6.0.0.54.76
consumed_display_fwver=6.0.0.54.75
consumed_display_fwver=6.0.0.54.74
consumed_display_fwver=6.0.0.54.73
consumed_display_fwver=6.0.0.54.72
consumed_display_fwver=6.0.0.54.71
consumed_display_fwver=6.0.0.54.70
consumed_display_fwver=6.0.0.54.69
consumed_display_fwver=6.0.0.54.68
consumed_display_fwver=6.0.0.54.66
consumed_display_fwver=6.0.0.54.53
consumed_display_fwver=6.0.0.54.65
consumed_display_fwver=6.0.0.54.64
consumed_display_fwver=6.0.0.54.63
consumed_display_fwver=6.0.0.54.62
consumed_display_fwver=6.0.0.54.61
consumed_display_fwver=6.0.0.54.60
consumed_display_fwver=6.0.0.54.59
consumed_display_fwver=6.0.0.54.58
consumed_display_fwver=6.0.0.54.57
consumed_display_fwver=6.0.0.54.56
consumed_display_fwver=6.0.0.54.54
consumed_display_fwver=6.0.0.54.55
version_commit_binding=6.0.0.54.108|libgphoto2=51f636d825013dcb87bab972a329114f12a7063a|patcher=4a412fff06df7cb04597d70f75a21a77a5340e40
version_commit_binding=6.0.0.54.107|libgphoto2=9ec24138d20e0779693d3e262c20f5426b5e82c5|patcher=8e6d9a2585c14ee0f0b420c2f2e2bfaece961806
version_commit_binding=6.0.0.54.99|libgphoto2=7e6dec95f383ba5902ed2a7ee6c11cd48a359188|patcher=caab172dcd1c245b21d552948acd3c9518e7c69d
version_commit_binding=6.0.0.54.98|libgphoto2=7e6dec95f383ba5902ed2a7ee6c11cd48a359188|patcher=24449f5a3a5f09b392014a1d0f8ddf575a2693d0
version_commit_binding=6.0.0.54.97|libgphoto2=3fb26e536ac169e4970d69516a9d45daf62563f5|patcher=5dbd19d81da9b29fa246bc94fb83708d63d496e9
version_commit_binding=6.0.0.54.68|libgphoto2=8e06d39aea9ff22be9a59a5962263bdf41fc76e7|patcher=36d72ae9ffaa0d234c80fbf935102dd58809a67c
version_commit_binding=6.0.0.54.69|libgphoto2=731d7fbd5b5c590490f2783dd549762fc5dc3b9d|patcher=437e0d3fac284ef8b1502d58bd4336e0bbff5ec8
version_commit_binding=6.0.0.54.70|libgphoto2=731d7fbd5b5c590490f2783dd549762fc5dc3b9d|patcher=f2c2e18a7631cead8686b56d2944a7f633e85221
version_commit_binding=6.0.0.54.71|libgphoto2=f95bc575309b7efe1724405aaea970bf0c9704cb|patcher=7d534319db315731cf4f6e1fac2b2feea2a44ebc
version_commit_binding=6.0.0.54.72|libgphoto2=749d38f6d7989579e43cdc5675a27a27956eb34d|patcher=cd892ba28e9de61e720cc4a25edc7f58f313fedd
version_commit_binding=6.0.0.54.73|libgphoto2=27540e12227c7fc94f054f2f86fca7dc7a543ff6|patcher=d5ba81ecffae619a83cd47984e5e64b6db76f856
version_commit_binding=6.0.0.54.74|libgphoto2=8db3785f7afbc5b38ff622690dc5198f785c35ec|patcher=ffb2e504df300767c21a823c86937ed28cd660d8
version_commit_binding=6.0.0.54.75|libgphoto2=e7d0cf1ddf40ce956c4aa62f8e505143555620a6|patcher=798bd11f5c2ff24bc05ffcc819032856685d5d8e
version_commit_binding=6.0.0.54.76|libgphoto2=df9d7274565a5c0ebf310b9e7bfec75c28a8dabc|patcher=27f01f5658f8a6b8c2499bbb19a202b84074aa09
version_commit_binding=6.0.0.54.77|libgphoto2=c7eeaeda90ecdff87a5bbd03a2cfc0e03ffcbcae|patcher=2799e90989e007b38b523fe8630af9e7c3d4afbe
version_commit_binding=6.0.0.54.78|libgphoto2=d4f2df913ae9b6eec6830f79465179554a75d366|patcher=09e72c81a4bd0b6b1af82020f96326992daff323
version_commit_binding=6.0.0.54.85|libgphoto2=3fe1c80e08e9ea66019700e07e1522b2ca9f7a06|patcher=006ab000fb9e884b3559a2455877bf633834dc31
version_commit_binding=6.0.0.54.86|libgphoto2=83240b36a8f128f67eb7e0f68dc10045547b0b47|patcher=02c71dabd7b4ee22dafb458c1955da83ea62ac15
version_commit_binding=6.0.0.54.87|libgphoto2=d03a948180592337337782858c6a72064b0938ab|patcher=7f0a3887cdbac23633dde2e3bf4408e062749ed8
version_commit_binding=6.0.0.54.88|libgphoto2=bd35b36e5062a2676116616006f47618fb025ddc|patcher=84999979f536ca90f6c7e77c5ef79f7bc70c8040
version_commit_binding=6.0.0.54.89|libgphoto2=63a894b0821a510fc40244c5cc4ef84a5220a91c|patcher=613b9d140299add55caee24c0a3ece4e46fa0a42
version_commit_binding=6.0.0.54.90|libgphoto2=63a894b0821a510fc40244c5cc4ef84a5220a91c|patcher=f344e41261a886f8f6107b9467095bc90b3835a1
version_commit_binding=6.0.0.54.92|libgphoto2=4fba11d81d948dd32520177e72ba266d3e444595|patcher=4649ae2319ae38de053d12df5b18bcde9732f9f7
version_commit_binding=6.0.0.54.94|libgphoto2=43dccb81b92b6b25f44957a4684f534393562028|patcher=ec22f3da6206a246910ba7528c3acf5a4936ed3b
version_commit_binding=6.0.0.54.95|libgphoto2=855f718e515d288adbc7e0ffe8b22b729570e7d8|patcher=7d138b9a79efd6c7e156889c914396d5b49e31b9
version_commit_binding=6.0.0.54.100|libgphoto2=7e6dec95f383ba5902ed2a7ee6c11cd48a359188|patcher=02e57dbb75f00cc2c6510dcedac7ec780e90f5e2
version_commit_binding=6.0.0.54.101|libgphoto2=d899cbeb865f0ab917c266d9b6ce7e69785e9c6e|patcher=e1f240f3792646b7378fb0cb72a5e1c07b37eacd
version_commit_binding=6.0.0.54.102|libgphoto2=806c3bda62d6c0c23ca7a3091fb42f3d7894172b|patcher=2b8731a4f80baf536dbc32da59e2dd312b6aa341
version_commit_binding=6.0.0.54.103|libgphoto2=806c3bda62d6c0c23ca7a3091fb42f3d7894172b|patcher=18218b3ea489fbac7ef383b6ba6d1f6e697928eb
version_commit_binding=6.0.0.54.109|libgphoto2=e4840f4290ad5acc4df5c228dc9520b044366b87|patcher=fcc2b5fa54e5c8a30893866c81c98531ba42e5ee
version_commit_binding=6.0.0.54.110|libgphoto2=4ef07e9209e827a3ab0013edd5ac1f874892c423|patcher=3b76afaa1769850db8f94042ea6f6f551af94f45
version_commit_binding=6.0.0.54.111|libgphoto2=4ef07e9209e827a3ab0013edd5ac1f874892c423|patcher=ae6aa3d970adfaffdca0a47a6aa3f804283d22a4
version_commit_binding=6.0.0.54.113|libgphoto2=4ef07e9209e827a3ab0013edd5ac1f874892c423|patcher=57dc1c6335f22eae494f2c11e87335c687914376
version_commit_binding=6.0.0.54.114|libgphoto2=4ef07e9209e827a3ab0013edd5ac1f874892c423|patcher=87032af4e2dd376274c5435857c07bd76c76ab72
version_commit_binding=6.0.0.54.115|libgphoto2=0f2f34e0004011136fa75bf43e215acc0c8b9fdb|patcher=f67c6baf5f572073c3fb0890f4e68b1d631de0fa
version_commit_binding=6.0.0.54.116|libgphoto2=be9da156f8adc0c1bf520c777636e50a712ea67a|patcher=65785529a87323e4ca19ba7d0b2f23410cedd5db
version_commit_binding=6.0.0.54.117|libgphoto2=f48a05e08b54d6d433a556c2df512987a51ce742|patcher=e0464f394603436424656d2a928f03437621d516
version_commit_binding=6.0.0.54.118|libgphoto2=f48a05e08b54d6d433a556c2df512987a51ce742|patcher=858edfd87be3681d26cbfee4810dff2c25c8696f
version_commit_binding=6.0.0.54.119|libgphoto2=089ae66c74f02f8b0305ffd5847ef18f56d880c4|patcher=d6b4bd49a99b4ffe225fb876f9179ce2f21fee34
version_commit_binding=6.0.0.54.120|libgphoto2=089ae66c74f02f8b0305ffd5847ef18f56d880c4|patcher=5cad2e4c31ccba91c176c79ccaf87a4a3caf7549
version_commit_binding=6.0.0.54.121|libgphoto2=089ae66c74f02f8b0305ffd5847ef18f56d880c4|patcher=9065600f1c764666ce75193d3a50b4e664700d86
version_commit_binding=6.0.0.54.122|libgphoto2=276ef74378e812237d3cbbaae86088c7387781bc|patcher=e572f7f6fc0db32090c103a0cf9bcde4a57e7c60
version_commit_binding=6.0.0.54.123|libgphoto2=b60d0e0a5f072dfbcb353855205a5ba0b414fd59|patcher=5287b63f491d1f572bd11a82bf8d8bd1d2983f2c
version_commit_binding=6.0.0.54.124|libgphoto2=a4d4ce0e433ed9d55cc743c515b69087ebc86a47|patcher=e532b4ae3dc74d32ca2d923d331e8a7fde5e2031
version_commit_binding=6.0.0.54.125|libgphoto2=a4d4ce0e433ed9d55cc743c515b69087ebc86a47|patcher=1addcb885eeaf1b1d242452a795934306e616bf4
version_commit_binding=6.0.0.54.126|libgphoto2=a7e9fc38b4b0fa83d4e8ffb2d62d60f2f3c9c466|patcher=784957e585d5b76b92152c3a74c06037acb706a1
version_commit_binding=6.0.0.54.127|libgphoto2=a7e9fc38b4b0fa83d4e8ffb2d62d60f2f3c9c466|patcher=78268e5773684ef7c2329f22d14e4eceb090ae5e
version_commit_binding=6.0.0.54.128|libgphoto2=dc2848f84ffecfe8f5a460e12e73929466e7a22d|patcher=97766131ea21fcc8e1c474ef2e3bef507f51a910
version_commit_binding=6.0.0.54.129|libgphoto2=866eca27c328bdca70d0d1e2376ccdf17be59793|patcher=11bd8c2dedfb46dede266bf0fccc807ccddef578
version_commit_binding=6.0.0.54.130|libgphoto2=866eca27c328bdca70d0d1e2376ccdf17be59793|patcher=0859d0a6d9015a045335d4ba1e819953d95dd3af
version_commit_binding=6.0.0.54.131|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=567af41c2f46e1153bbc533fb45bd2a6a1afed5b
version_commit_binding=6.0.0.54.132|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=e1229cb9485b18f407e2286f46d18c54861a1c13
version_commit_binding=6.0.0.54.133|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=0149d83964168d62bfdb7edc94da091f6ac152e8
version_commit_binding=6.0.0.54.134|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=e8a8b238a5d61822c9ca90e7d399113c75f21bf2
version_commit_binding=6.0.0.54.135|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=8d640a7743d7bbd9286f3fe88a5b074622ae7dfa
version_commit_binding=6.0.0.54.136|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=5b23e3079223ea86b43fbc2fb31e20c23889e80e
version_commit_binding=6.0.0.54.137|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=5cfe9f8cb8b58ced27a0205adcd5993d86e47133
version_commit_binding=6.0.0.54.138|libgphoto2=825d999b67aeb27c33284421a630a9eaacfbf046|patcher=365302149ddde8be3c605ee927372bd179cecc96
version_commit_binding=6.0.0.54.139|libgphoto2=34e1bb90f953e1fcc7ee07192103efa8c12c165d|patcher=c8a33a8034932f0e48a14151b681fa1ab8b3d34d
version_commit_binding=6.0.0.54.140|libgphoto2=34e1bb90f953e1fcc7ee07192103efa8c12c165d|patcher=b1cd50b2977475e93742348d203172f461de7ec7
version_commit_binding=6.0.0.54.141|libgphoto2=34e1bb90f953e1fcc7ee07192103efa8c12c165d|patcher=0ccba146a772fd89c32f1510eb4cb0427ace7426
version_commit_binding=6.0.0.54.142|libgphoto2=c87396031f77285e9b940038fcf2069e71b8a0cf|patcher=a16dc4013087fddd843db58c9a1a57802a562cec
version_commit_binding=6.0.0.54.143|libgphoto2=c87396031f77285e9b940038fcf2069e71b8a0cf|patcher=98b8f28cebbf056e87ead0a764d7fa1d3acd85b3
version_commit_binding=6.0.0.54.144|libgphoto2=bb692aaf1c8be280c4ed03e41a76f3c3f6664c22|patcher=70786941b5737fca959651cad92fbdcb09417886
version_commit_binding=6.0.0.54.145|libgphoto2=bb692aaf1c8be280c4ed03e41a76f3c3f6664c22|patcher=d982d6eca728b22e62771c05bd2bd294c7c4f7c9
version_commit_binding=6.0.0.54.146|libgphoto2=bb692aaf1c8be280c4ed03e41a76f3c3f6664c22|patcher=6b2c76031775f845829586e7e75d6d37b0222d6b
version_commit_binding=6.0.0.54.147|libgphoto2=bb692aaf1c8be280c4ed03e41a76f3c3f6664c22|patcher=dc9feb7ee0b97997af9e0453c3b0bc3e2014832c
version_commit_binding=6.0.0.54.148|libgphoto2=bb692aaf1c8be280c4ed03e41a76f3c3f6664c22|patcher=5a9b203a5a0632bbcfd77e9bb3a1432168af35f1
```

## Version-to-commit binding (one version, one set of commits)

A display version is a claim about a specific build, so uniqueness has to hold in
both directions:

| direction | what it prevents |
|---|---|
| version → commit set | two different builds reporting the same firmware version in Benro Connect |
| commit set → version | an unchanged source tree being rebuilt and re-issued as though it were new |

The consumed registry above gives the first. It cannot express the second, and the
second is what breaks quietly: rebuilding an unchanged tree "to try again" mints a
fresh number for identical commits, and the app then shows two firmwares that
cannot possibly behave differently.

So every version claimed from now on is recorded with the exact commits it was
built from:

Each entry is one line: the key, the version, then the two commits, separated by
`|`.

```text
…=<version>|libgphoto2=<sha>|patcher=<sha>
```

`build-release-candidate.sh` supplies both commits and refuses to claim a version
from a dirty patcher tree, so a binding describes the build instead of
approximately describing it. `verify_display_fwver_monotonic.py` enforces both
directions and fails closed on a malformed entry.

The latest bound candidate is `.90`; its exact source commits are recorded and
its published artifact identity is independently recorded below. `.68` through `.90`
have recorded commit bindings where the release evidence established them.
Earlier versions are deliberately left unbound when their commit sets are not
reliably recorded: an unbound historical version still blocks its number
forever, but is never used to infer what commits it contained. Re-issuing an
old build is therefore refused on its version, not accepted on a guessed commit
set.

| Version | Candidate | Notes |
| --- | --- | --- |
| `.106` | astro-v106-autonomous-harness-20261111 | **built 2026-11-11; shared camera gate GREEN (24 passed / 0 failed / 2 prerequisite skips: firmwareInfo manifest gate and provenance registry hash check, both for no stock FwPkt.zip in repo); `CANDIDATE IDENTITY: PASS (deployable)`; focused Astro tests 78 passed / 6 skipped. Driver pin `530c879fe`, patcher `73e3066`. FwPkt sha256 `273c697a3465b13bd0ba780f184ae7632c2d5b738688ccce2a92d0dfabc3415e`; astro-bundle sha256 `ab2d8f9e357285fc72241fdcf77afc1318d01552b872103945f4d71fe4d4c358`. Artifact verifier verdict `ARTIFACTS_INTERNALLY_CONSISTENT_WITH_UNKNOWN` (21 checks, 0 fail, 1 unknown: licence-reachability -- 5 licence files live outside COPY-TO-SD-CARD-ROOT, which is issue #331 and predates this build). **Published to PrivateResearch 2026-11-11 as `6.0.0.54.106--astro-v106-autonomous-harness-20261111`; FwPkt sha256 re-read from origin after the push and matches the manifest (`273c697a3465b13bd0ba780f184ae7632c2d5b738688ccce2a92d0dfabc3415e`, 68,407,830 bytes). NOT flashed, NOT installed, NOT hardware qualified -- the rig's active `ptp2.so` measures `90494fb5…`, which is `.105`'s driver, not this build's `35ca64e06f21f5a8…`. Contents since `.105`: webui #273 auto-join toggle, wifi #302 honest vfat permissions, driver #148 EV alias routing (changes `camlibs/ptp2/config.c`, a compiled file) plus the #140 executable harness (test-only). **`ptp2.so` therefore differs from `.105`'s** -- appfs sha256 `f84c3efcd654aa6bb2c39719...` in `.105` vs `6298ed0ea902c8d8ba1aef9a...` here. (An earlier revision of this row wrote `6298ed0e…` as though it were the driver hash; it is `appfs_sha256` from `astro-candidate-manifest.json`. The driver digests, read from `install-manifest.json` and confirmed against the built files on disk, are `.105` `90494fb5bb8bb69a…` / 1,203,040 bytes and `.106` `35ca64e06f21f5a8…` / 1,203,068 bytes.) The #140 commit on its own touched zero production files; #148 did not, and both are in this range. |
| `.105` | astro-v105-mmss-shutter-descriptors-20261110 | **registered retroactively 2026-11-11.** Built 2026-11-10 but never added to this registry, so `verify_display_fwver` would have re-issued it. Manifest on disk: status `candidate-build-only`, driver `49b67fa44c66`, patcher `17f78ae0dc06`, FwPkt sha256 `bbe675f469662b00...`. Contents: MM-SS shutter round-trip, driver #322 descriptor headers, #312. **Published to PrivateResearch 2026-11-11 as `6.0.0.54.105--astro-v105-mmss-shutter-descriptors-20261110`; FwPkt sha256 re-read from origin after the push and matches the manifest (`bbe675f469662b003c96fa4b2470b180c6e657230b7dc29dc5c1922b58cbcf97`, 68,404,827 bytes). NOT hardware qualified. An Astro bundle containing this build's driver *is* on the rig: `/app/lib/stage2/libgphoto2/2.5.34/ptp2.so` measures `90494fb5bb8bb69a…`, byte-identical to this build's and different from `.106`'s `35ca64e06f21f5a8…`. Which candidate was installed as a unit is recorded nowhere, and `/app/astro/*.sh` are identical between `.105` and `.106`, so only the driver distinguishes them. Confirmed independently by `release-fwpkt.sh`, whose identity gate read `FwVer:6.0.0.54.105;date:2026.11.10;` from the device before refusing to flash.** |
| `.104` | astro-v104-shutter-dispatch-20261110 | **registered retroactively 2026-11-11.** Built 2026-11-10 but never added to this registry. Manifest on disk: status `candidate-build-only`, driver `806c3bda62d6`, patcher `1e88637cf61d`, FwPkt sha256 `428db3d0334f8a3d...`. Superseded by `.105`. **NOT installed, NOT hardware qualified.** |
| `.103` | astro-v103-executable-kit-and-gate-20261110 | **built 2026-11-10; `build-doctor.sh` GREEN at preflight and now recorded as `build_doctor_status=green` in provenance; shared camera gate GREEN (19 passed / 0 failed / 2 prerequisite skips); recovered #292 artifact gate ran inside the build at step [2/7] with 21 checks, 0 fail, 1 unknown; `CANDIDATE IDENTITY: PASS (deployable)`. NOT installed on hardware — `install-status.txt` records `deployment=not-performed`.** Exact source commits: libgphoto2 `806c3bda62d6c0c23ca7a3091fb42f3d7894172b` (unchanged from `.102`, no driver delta), patcher `18218b3ea489fbac7ef383b6ba6d1f6e697928eb` — bound to the tree actually built, read from this candidate's own `build-source-provenance.txt` rather than from whatever HEAD happened to be when the claim was made. **Supersedes `.102`, which is defective and must not be installed.** Eight shell scripts shipped inside `.102`'s `polaris-astro.zip` at mode 0644 while carrying a shebang, because they are committed 100644 in `container/astro/ondisk` and the build faithfully preserves that mode: `aa_rehearsal.sh`, `autofocus.sh`, `inject_test.sh`, `polaris-astro-hook.sh`, `polaris-frame-watch.sh`, `polaris-goto-solve.sh`, `polaris-goto-watch.sh`, `polaris-pointing-model.sh`. On the device this is not cosmetic — `polaris-goto-solve.sh` is guarded by `[ ! -x ] && exit 2` so the goto solver aborts outright, while frame-watch, goto-watch and pointing-model are guarded by `[ -x ]` and silently disable instead, leaving features that quietly stop working while everything reports success. Verified in the shipped bytes rather than assumed: `unzip -Z` on this candidate's archive reports **0 non-executable `.sh` members across all 26**. **The #292 archive-level release gate was missing from this branch entirely** — `scripts/verify-published-astro-candidate.py` and its tests exist only on `fix/archive-level-release-gate-292`, and `git merge-base --is-ancestor 7baefa9 HEAD` returns false, so `.102` was built and published without ever running the check that exists to verify the archives a user receives rather than the build directory. Recovered, merged, and now invoked by both producers after every archive exists so it cannot pass vacuously, aborting via `die` rather than printing a verdict that gets discarded. A third test asserting both producers call the gate existed nowhere in git — it was an untracked file in a stale worktree, recovered and merged here. Added `test_every_shipped_shell_script_is_executable_in_git`, which asserts against git's recorded mode rather than the working tree so a locally chmod'd file cannot hide a commit that still ships 100644; mutation-tested (removing the bit fails it, restoring passes it) and covering 26 scripts so it is not vacuous. **What this build does NOT prove:** the exec-bit fix is verified by reading stored unix modes out of the finished archive, but no card has been flashed with this build — "the goto solver now runs" is an inference from the mode plus the existing `[ -x ]` guard, not an observed result; `.102` remains published and defective, superseded but not retracted; the recovered gate has never caught a defect in a build that then shipped, its one real finding so far came from running it by hand against an already-published candidate; and all of v101's and v102's limits carry forward (EV #233, `-2110` rate #274, Wi-Fi auto-join never associated, #303 unit-tested only, #265 hook tested against a simulated card root, WBS-04.6 has never produced a real verdict, physical qualification is a separate gate). FwPkt.zip sha256 `4e3391a1280ecb264a1c71325bd30c82a0098a1d25f4260217278dbe6ca61c30`, md5 `7e77e820033720b229b8cce9a9f0aedc`, size 68400913; `astro-bundle.tar.gz` sha256 `59f2be35510d85b172fb44b19ddd3a61ab78087337eab6712e4b090bee5ef8ae` (66908137 bytes, under GitHub's 100 MB limit); `polaris-astro.zip` sha256 `6e67dc9af700ea16525faa8a222f85727d21c3de789a308d085364f3f8229396`. **Published to PrivateResearch** at `firmware-packets/6.0.0.54.103--astro-v103-executable-kit-and-gate-20261110` (commit `707367a62`, pushed onto `main`); all 14 files verified present upstream via the contents API. |
| `.102` | astro-v102-focusdrive-and-astro-boot-20261109 | **⚠ DEFECTIVE — DO NOT INSTALL. Superseded by `.103`. Eight shell scripts ship in `polaris-astro.zip` at mode 0644, so `polaris-goto-solve.sh` exits 2 on the device and frame-watch/goto-watch/pointing-model silently disable. See the `.103` row.** Published 2026-11-09 and left in place rather than retracted, because published bytes must not silently change under the same candidate name; it is superseded, not deleted. **built 2026-11-09; `build-doctor.sh` GREEN at preflight (16 checks passed, 0 warnings; log retained as `doctor.log` in the candidate directory); shared camera gate GREEN with `CANDIDATE IDENTITY: PASS (deployable)`; focused Astro tests 78 passed / 6 skipped. NOT installed on hardware — no device was attached during this build, and `install-status.txt` records `deployment=not-performed`.** Exact source commits: libgphoto2 `806c3bda62d6c0c23ca7a3091fb42f3d7894172b`, patcher `2b8731a4f80baf536dbc32da59e2dd312b6aa341`. **Driver pin advanced** `d899cbeb865f` → `806c3bda62d6`; verified superset rather than assumed — `git merge-base --is-ancestor d899cbeb865f HEAD` succeeds and exactly one commit separates them (`806c3bda6`, ptp2/pentax honour the manualfocusdrive RANGE magnitude on old-focus bodies, #303), touching `camlibs/ptp2/config.c`, `pentax-utils.{c,h}` and `tests/test-pentax-utils.c` only. Carries the Astro boot hook (#265) so the stack starts itself from the SD-rooted bundle and chains any displaced hook first, and the WBS-04.6 harness fix (#305). **What this build does NOT prove:** #303 is unit-tested only — no old-focus body has been driven with a non-default magnitude on hardware; the #265 boot hook was verified against a simulated card root, never a physical SD card; WBS-04.6 now executes for the first time, so it has never produced a real verdict; and all four of v101's limits carry forward unchanged (EV #233, `-2110` rate #274, Wi-Fi auto-join never associated, physical qualification is a separate gate). **Process defects found while cutting this:** `--next` returned `.101`, which astro-v101 had already been built as and never recorded — the duplicate-version failure #169 exists to prevent, now recorded retroactively and bound to v101's real pins; `build-astro-candidate.sh` ran the doctor at step [2/7], *after* the long camera build at [1/7], so a broken host was discovered too late and reported by an unrelated script; and six separate scripts each probed for docker in their own way, presenting one root cause as three different errors. All six now inherit one absolute-path shim from `out/.build-env/bin`. FwPkt.zip sha256 `76cf282c0194cd39d716ba73a464a246907714b49bb08e9a26c7d5617526891e`, md5 `a7c6f15c500793539a17b7443a937797`, size 68400838; `astro-bundle.tar.gz` sha256 `4e220d0270739c17ad2aea9953e90b1299fa9f41bc52b254acfb90dacd0db528` (66908151 bytes; regenerated to drop the duplicated SD zips — see packaging defect below); `polaris-astro.zip` sha256 `2d458d6da69b3ecbd75c412226785e4e31aa90d7812327538acf1235769119ce`, `polaris-wifi.zip` sha256 `782a355f54c862a5022b705d485b8e138511c43b51b3ee80208fb188d040bfc4`, `astrometry-indexes.zip` sha256 `eeafc160383e7661bc8f30e5dcbc092a2a83d255ac6e0417d1bd7ccc0a13f24d`. **Published to PrivateResearch** at `firmware-packets/6.0.0.54.102--astro-v102-focusdrive-and-astro-boot-20261109` (commit `0d37339b8`, pushed onto `main` tip `3217ac5c6`); all 14 files verified present upstream via the contents API. **Packaging defect found and fixed while publishing:** the first push was rejected with GH001 because `astro-bundle.tar.gz` was 110.50 MB, over GitHub's 100 MB hard limit — not from new content, but because `COPY-TO-SD-CARD-ROOT/` stored every kit twice, once as the extracted trees that `ASTRO-MANIFEST.sha256` covers and the README tells users to drag onto the card, and again as the `.zip` copies. The tarball now excludes `./COPY-TO-SD-CARD-ROOT/*.zip` (63.8 MiB, 721 extracted entries intact) while all three SD archives publish as siblings beside `FwPkt.zip`, which is where a user is actually handed them; `astrometry-indexes.zip` had never been published at all before this, because the publish loop only listed astro and wifi. Nothing binds the bundle digest — identity check, candidate manifest and RELEASE-IDENTITY.md all ignore it — so regenerating it changed no provenance claim. |
| `.101` | astro-v101-lv-eoi-and-qualification-20261109 | **built 2026-11-09; `shared-camera-gate.txt` records GATE GREEN (18 passed / 0 failed / 3 skipped, skips being prerequisite gaps). NOT installed on hardware, never physically qualified. Row added 2026-11-09 while cutting `.102`: `.101` had been claimed in the consumed registry and commit binding but had no table row at all, which is the same defect noted for `.69` — a claimed version with no documented change set.** Exact source commits: libgphoto2 `d899cbeb865f0ab917c266d9b6ce7e69785e9c6e`, patcher `e1f240f3792646b7378fb0cb72a5e1c07b37eacd`. Carries the live-view EOI marker walk (#147), the consolidated camera qualification round and its operator runbook, and registers the independent Astro camera regression suite in the gate. **Discrepancy recorded, not resolved:** this candidate's own `release-change-manifest.json` says `lifecycle.offline_gated: false` while its `shared-camera-gate.txt` ends `GATE: GREEN`, and no `CANDIDATE IDENTITY` record exists in the directory — so either the identity check never ran for `.101` or its output was not retained. Do not treat `.101` as offline-qualified on the strength of the manifest flag alone; the gate log is the stronger evidence but the two disagree. FwPkt.zip sha256 `e4855b5ae5a93214b0909344c61efe15ac0ca7e84cabaf4f362ff77cf2891819`, md5 `7ba7c070b24dc6ce9d5e895635b12398`, appfs md5 `c3b0b18697fa5e907c83ddf71e2bbf50`, size 68401531. Not published to PrivateResearch (`lifecycle.published: false`). |
| `.99` | astro-v99-wifi-20261108 | **built 2026-11-08; pre-release gate GREEN (19 passed / 0 failed / 2 prerequisite skips); `CANDIDATE IDENTITY: PASS (deployable)`; published to PrivateResearch (`ff6875d`). NOT installed on hardware — no device was attached during this build.** This is the formal cut for work that accumulated after astro-v97 without ever being named a release: 58 patcher commits and one driver commit sat unnamed, and the driver pin had quietly drifted behind libgphoto2 main. Exact source commits: libgphoto2 `7e6dec95f383ba5902ed2a7ee6c11cd48a359188`, patcher `caab172dcd1c245b21d552948acd3c9518e7c69d`. **Driver pin advanced** `3fb26e536` → `7e6dec95f`; the delta is one documentation-only commit (`git log --oneline 3fb26e536..7e6dec95f` returns a single line touching no camlib or library source) and `pin-divergence-check.sh` reports ancestry OK with patch-equiv 0 genuinely missing. Verified rather than assumed: comparing this build's `install-manifest.json` against v97's published one, **9 of 11 payload files are byte-identical** — only `/app/FwVer` and `/app/openpolaris-libgphoto2-provenance.txt` differ, which is exactly the expected set. First release to ship **`polaris-wifi.zip`** as its own SD-rooted archive (`wpa_supplicant`, `wpa_cli`, `wpa_passphrase`, `iw`, plus `polaris-autojoin.sh`/`setup-wifi.sh` and three more): the device ships none of these, `/app/sd/polaris-wifi/` is where `polaris-astro-boot.sh` looks at boot, and no prior release had ever contained them (#272). Both SD archives were checked to unzip at the card root with no wrapper directory and to store every wifi binary executable, since a wrapped archive or a non-executable kit installs nothing while still reporting success. Also carries web UI fixes that stop the control page reporting a camera write succeeded when the head rejected it. ZIP MD5 `14e6e59784c29729ee74baea3dcc06d4`, SHA-256 `0f2745f5333c58b5ceaec358fb92af85192503e548632fe6ad3c2a4fd5b98d2c`, size 68400947; `polaris-astro.zip` SHA-256 `852a340f848adfe971181eff714aad9ac261d590b79214d10f592220e207507f`, `polaris-wifi.zip` SHA-256 `bd5f7db4f89377507411aa0cc3680819dde2e087b1fb1216c08b32197aad4b2d`; Astro tree SHA-256 `8fd0768fc0536fdb5100ce4fef01812f7dd30822ad5db4dda4a2c4cf5238621c`. **What this build does NOT prove:** EV (#233) still fails on the K-1 II; the `-2110` drop rate (#274) has never been measured on a current build with the raw `ret:` field retained; Wi-Fi auto-join has never associated with a real router. Two gate checks were failing for environmental reasons and were fixed by supplying prerequisites, not by relaxing the gate: the agent-sandbox check needed `~/.local/bin` on PATH (bwrap and slirp4netns are already installed there), and the REQUIRED Bulb cancellation-return diagnostic needed the immutable v90 binary at its expected `out/` path plus a python with unicorn and pyelftools (`/home/ian/v95-gate-venv`). **Process defect found while cutting this:** the Astro candidate flow has no version-claim step at all — `build-astro-candidate.sh` takes `--display-fwver` as an argument and nothing writes back to this registry, which is how `.97` and `.98` went unrecorded. The `.99` entry here was added by hand. Artifact: [PrivateResearch firmware packet](https://github.com/ian-morgan99/PrivateResearch/tree/main/firmware-packets/6.0.0.54.99--astro-v99-wifi-20261108). |
| `.90` | o-v18m-k1ii-pgphoto-readiness-20261029 | **published, installed, and runtime-verified on Polaris 2026-10-29.** Exact source commits: libgphoto2 `63a894b0821a510fc40244c5cc4ef84a5220a91c`, patcher `f344e41261a886f8f6107b9467095bc90b3835a1`. Device reports `FwVer:6.0.0.54.90;date:2026.10.29;`, build ID `6.0.0.54.90-o-v18m-k1ii-pgphoto-readiness-20261029`, uptime reset `3467 -> 29`, and the on-device provenance matches. ZIP MD5 `4c005b0acf50676fa7e1d32ffbac9cd6`, SHA-256 `829fd30e79a52b2155bd865e1fb584fc82f7785bfad31d4878de7fe31a01ab34`; appfs MD5 `d1e290f5509cee93f7e2d1b9b5666c36`. Pre-release gate GREEN: 16 passed / 0 failed / 1 prerequisite skip (stock firmwareInfo cross-check unavailable in the public checkout). Carries patcher issue #253: bounded pgphoto 8080 readiness window increased from the measured false-failure limit to 90 seconds; no libgphoto2 source change. The post-deployment qualification runner was correctly blocked before any shutter because no camera was attached (`286 state:-5`). Physical qualification remains pending. Install receipt: [PrivateResearch install-receipt.txt](https://github.com/ian-morgan99/PrivateResearch/blob/main/firmware-packets/6.0.0.54.90--o-v18m-k1ii-pgphoto-readiness-20261029/install-receipt.txt). Artifact: [PrivateResearch firmware packet](https://github.com/ian-morgan99/PrivateResearch/tree/main/firmware-packets/6.0.0.54.90--o-v18m-k1ii-pgphoto-readiness-20261029). |
| `.87` | o-v18j-k1ii-mainline-20261028-r2 | **published to PrivateResearch and installed/runtime-verified on Polaris 2026-10-28; device reports `FwVer:6.0.0.54.87;date:2026.10.28;`, exact on-device provenance matches libgphoto2 `d03a948180592337337782858c6a72064b0938ab` and patcher `7f0a3887cdbac23633dde2e3bf4408e062749ed8`.** Pre-release gate GREEN (16 passed / 0 failed / 1 prerequisite skip); ZIP MD5 `2ec045f6fc9ba860c7ebb2a2c293fbc6`, SHA-256 `8fb41c4cddae0483dac8ca960937e38ecb495d9b8bf8e225c1296c580138a4a9`. K-1 II Polaris canary PASS: 3/3 liveness, populated ISO/shutter/aperture lists, preview close, and one ordinary capture completing with lifecycle `[1,4,0]` and `SP_0479.jpg`. This is partial physical evidence, not full camera qualification: Bulb, persistent live view, focus, setting round-trips, and the complete widget tree remain pending. The first `.87` manifest attempt was rejected before publication; only the `-r2` artifact was tested and published. See `docs/evidence/o-v18j-k1ii-mainline-20261028-r2/SUMMARY.md`. |
| `.69` | o-v17d-darkframe-budget-20261023 | **built 2026-10-23; pre-release gate re-run GREEN against this artifact on 2026-10-24 (12 passed / 0 failed / 0 skipped); INSTALLED + VERIFIED byte-for-byte 2026-10-24 — device reports `FwVer:6.0.0.54.69;date:2026.10.23;`, provenance `build_id 6.0.0.54.69-o-v17d-darkframe-budget-20261023`, all 10 manifest files SHA-256 match the install manifest, `verify_installed_build.py` PASS. Current running build and current rollback target.** Row added 2026-10-24: `.69` was claimed in the consumed registry and commit binding but never given a table row, so its change set was undocumented here. Single behavioural purpose: libgphoto2 `23008c229` (`camlibs/ptp2/pentax-utils.c`) budgets the long-exposure noise-reduction dark frame in the capture wait — a 70 s bulb had given up at 107.4 s against a 101 s budget and a 40 s bulb at 71.6 s against 71 s, discarding a real photograph by arithmetic rather than a camera fault. Allowance is `exposure + (exposure + 30 s)`, scaled only from a *known* exposure so a proxy is never doubled. **Scope limit found later:** the scaling keys on `bulb_timer_seconds`, which the camera reports only in B mode, so a *timed* long exposure still falls through to the un-margined 60 s base — tracked as **#230** (P0, reproduced live on this build 2026-10-24). Manifest differential `.68`→`.69`: **4 of 10 files moved** — `ptp2.so` (the dark-frame fix), `libpolaris_stage2.so`, `FwVer`, and the provenance file. The loader change is patcher `76e0920` (#213: log each preview-backoff cooldown window once instead of once per poll — measured 617 of 621 Clog lines on one session); it adds log bookkeeping only and changes no control flow or return value, so `.69`'s original "only behavioural change is the dark-frame budget" claim stands. `container/build_ptp2.sh` also changed (`b1b7207`, #214 fail-closed sed anchor) — build path, not shipped bytes. `pentax.so`, `libgphoto2.so.6`, `libgphoto2_port.so.12`, `usb1.so`, `polestar_app` and the pgphoto wrapper are unchanged from `.68`. Artifact `out/o-v17d-darkframe-budget-20261023/FwPkt.zip` — sha256 `9dc904553923e3930082cb9055ff1df6f0b5759169ad2b5e75bd071d839eb7dc`, md5 `52a617302021a5dc167360f083bed122`, size 68392605; `install-manifest.json` present (10 mandatory files, `stage2_mandatory=true`, zip digest matches). **Open defect on this build:** #205 confirmed live 2026-10-24 — an app-side `state:1;bulb:40;c:-1;` on a timed dial is routed to `captureBulbImage` and refused with `state:-6` in ~2 s (21 occurrences in the archived logs, 7 of them at 40 000 ms). |
| `.68` | o-v17c-colortemp-formless | **built 2026-10-19, pre-release gate GREEN (10 passed / 0 failed / 0 skipped); published to PrivateResearch (`93d4d04df`); INSTALLED + VERIFIED + PHYSICALLY QUALIFIED PASS 2026-10-19 — device reports `FwVer:6.0.0.54.68;date:2026.10.19;`, provenance `build_id 6.0.0.54.68-o-v17c-colortemp-formless`, all 10 manifest files SHA-256 match (verdict verified), uptime reset 9373→79 confirms a real reboot. Current running build and current rollback target.** Single-purpose candidate: carries libgphoto2 `8e06d39ae` (PR #105, closes #104), which fixes the `0xd018` blocker found while qualifying `.67`. `_pentax_prop_get` no longer rejects every `FormFlag == PTP_DPFF_None` descriptor; a form-less descriptor is admitted only when it is `GetSet` **and** of a scalar datatype, so `Enumeration` with `NumberOfValues == 0` still fails closed and `0xd024`–`0xd026` stay withheld. No range is invented — the descriptor supplies none, so the control renders as the same plain integer widget the generic property path already produces (matches the capability matrix's descriptor-driven intent; IT2 has no color-temperature UI, so there is no source value list to take a range from). Everything else is identical to `.67` (same patcher tree, same stock base, same CI controls). Artifact `out/o-v17c-colortemp-formless/FwPkt.zip` — sha256 `14e5761ce06a5ddc5933bfa237771737ed52bd1ca21b13365eac50db8e2e604d`, md5 `12c7a5fc83295f28ea9a85d829a38b99`, size 68392387; `install-manifest.json` present (10 mandatory files, `stage2_mandatory=true`, zip digest matches). Gate detail: container harness 21, python regression 243, code-780 version patch, FwPkt structural validation, firmwareInfo manifest, install-manifest currency, polestar_app Bulb branch intact, pgphoto timed-Bulb dispatch present. **ACCEPTANCE GATE PASSED 2026-10-19** (`docs/evidence/o-v17c-physical-20261019/SUMMARY.md`): with WB in color-temperature-1, `pentaxcolortemperature` gets (`Readonly: 0`, `Current: 5000`) and sets (`=4000`, rc=0), and the named control and raw `other/d018` agree in both states — on `.67` the same pair returned `Error (-1)` and rc=1. Blast radius proven to be one control: `--list-all-config` with WB=auto vs WB=color-temp-1 differs by exactly the single added `pentaxcolortemperature` line, and none of the other nine properties served by the same function gained a widget. No regressions: the six working Custom Image controls still read and round-trip (`pentaxcisaturation` `0→+2→0`, confirmed from fresh processes); `0xd024`–`0xd026` still `Error (-1)` and absent from the tree; `pentaxpropd02b`/`pentaxpropd02d` still `Readonly: 1` and refuse writes; capture canary PASS twice (`lifecycle=[1,4,0]`, `SP_0355.dng`, and again `SP_0356.dng` after the daemon was stopped and restored); no segfault/OOM since boot. **Stability run 2026-10-19: 3/3 PASS** per the #180 bar (three consecutive captures, each recorded separately) — no first-shot divergence, identical `[1, 4, 0]` lifecycle on all three, `state:0` close each time, daemon pids unchanged (249 / 27532, so no restart), process RSS and fd counts flat, zero kernel faults, camera never dropped off USB; `memfree` fell only by the three DNGs' page cache. Runner `scripts/stability-3shot.sh`, evidence `docs/evidence/o-v17c-stability-20261019/` (`shots.txt`, `health.txt`, `SUMMARY.md`). Scope is one scenario (RAW, short exposure, NR off, Pixel Shift off) — the other five #180 scenarios and any long-duration soak are **not** covered. Separately: protocol code `823` is unanswered by the daemon, and always has been (0 of 475 requests across every archived Mlog, each logged `SP_sendMsg Fail`; neighbouring `824` answered 160 times), so it is a long-standing stock-protocol gap and **not** a `.68` regression. **`.68` is the first build release-qualified as Color Temperature support and supersedes `.67` for that purpose.** Remaining: K-1 II behaviour of the relaxed branch untested (expected unchanged — `GetSet`-scalar-only admission plus model gating — but untested); async-apply behaviour unchanged, so assertions must keep re-reading from a fresh process. See `out/build-ov17c.log`. |
| `.67` | o-v17b-ci-colortemp-20261018 | **built 2026-10-19, pre-release gate GREEN (10 passed / 0 failed / 0 skipped); INSTALLED + VERIFIED 2026-10-19 09:30 local — device reports `FwVer:6.0.0.54.67;date:2026.10.18;`, provenance `build_id 6.0.0.54.67-o-v17b-ci-colortemp-20261018`, all 10 manifest files SHA-256 match (verdict verified). Install path: the zip-only staging was silently ignored by the on-boot watcher (issue #58), so the tree was extracted on-device from the staged zip (`unzip`, all 6 firmwareInfo MD5s matched) and applied via a detached `setsid ... /sbin/reboot` (uptime reset 27872→17 confirms a real reboot; earlier `/sbin/reboot`/`812` attempts never actually rebooted — those were AP-link flaps, not boots). Physical qualification on a K-3 III outstanding.** First candidate exposing the K-3 III white-balance Color Temperature (`0xd018`) and detailed Custom Image parameters (`0xd021`–`0xd029`) as libgphoto2 controls, plus a read-only descriptor passthrough for the CI user filter (`0xd02d`). Model-gated to the K-3 III family (`pentax_model_supports_color_temperature` / `pentax_model_supports_ci_detail`); ranges/signedness come from the camera's own `GetDevicePropDesc` via `_get_INT`/`_put_INT` (no hard-coded table). Carries the two Codex P1 fixes from PR #103: bounded read-back verification after every write (a PTP `0x2001` acknowledges, does not apply — read the raw `GetDevicePropValue` back and fail on mismatch), and empty-descriptor controls fail closed instead of rendering a zero-choice widget (`0xd024`–`0xd026` return empty enums on the recorded K-3 III). libgphoto2 `6c6142625` (merged PR #103), patcher `8a7f2bf5` (`main`). Artifact `out/o-v17b-ci-colortemp-20261018/FwPkt.zip` — sha256 `bed0ef63c4e6554fae257fb2a2a2df4bc4086218087947584a2329efccda9efd`, md5 `537e42dce2c84fd67e542d19878c3a62`, size 68390567; `install-manifest.json` present (10 mandatory files, `stage2_mandatory=true`, zip digest matches). Gate detail: container harness 20, python regression 243, code-780 version patch, FwPkt structural validation, firmwareInfo manifest, install-manifest currency, polestar_app Bulb branch intact, pgphoto timed-Bulb dispatch present. **PHYSICALLY QUALIFIED PARTIAL 2026-10-19** (`docs/evidence/o-v17b-physical-20261019/SUMMARY.md`): capture path PASS (single-shot and two-shot, distinct files, no crash, pgphoto pid stable); Custom Image `0xd021`–`0xd023` and `0xd027`–`0xd029` all write and round-trip through their named widgets (verified by fresh-process value read-back; signed path correct; ranges come from the camera's own descriptor). Corrected oracle: the raw `/main/other/d0XX` nodes do NOT reliably track these CI properties (they lag or encode differently — `d027` disagreed even before any write), so the named widget read from a fresh process is the only reliable oracle; a raw/widget disagreement is not a control failure. Read-only descriptor passthroughs `0xd02b`/`0xd02d` render correctly and refuse writes as designed. `0xd024`-`0xd026` confirmed to enumerate nothing - **there is no 255 sentinel** - so the fail-closed withholding is correct and stays. **The headline control FAILS**: `0xd018` Color Temperature is unreachable through `pentaxcolortemperature` (both get and set return `Error (-1)`) while the raw property reads `5000` and accepts `4000`; root cause is the `FormFlag == PTP_DPFF_None` branch in `_pentax_prop_get` conflating a range-less writable scalar with an empty enumeration - filed as libgphoto2 #104. `.67` is the running build but is **not** release-qualified as Color Temperature support; `.55` remains the last *fully* physically tested rollback target. **Superseded 2026-10-19 by `.68`**, which carries the #104 fix and passes the Color Temperature acceptance gate; the `0xd018` root-cause analysis above stands and is what `.68` fixes. See `out/build-o-v17b.log`. |
| `.53` | o-v15p | withdrawn artifact |
| `.54` | o-v15q | installed; reported `6.0.0.54.54` on code 780 |
| `.55` | o-v15r-supervisor-preload-20261005 | installed 2026-10-05; reports `6.0.0.54.55`. Superseded as the running build by `.59` on 2026-10-06; still the last *physically* tested build, so it remains the rollback target. |
| `.56` | o-v15s-orphan-candidate-recovery-20261005 | **superseded by `.57`, do not flash** — built 2026-10-05 and never installed, so its version is consumed but its content is a strict subset of `.57`. |
| `.57` | o-v15t-admission-deadlock-and-durability-20261006 | **superseded by `.58`, do not flash** — same libgphoto2 (`e6b55ad09`) and never installed, so its content is a strict subset of `.58`. It carried `e65404f5f` (#175 orphan recovery), `e0742ce03` (#176 durable save), `98ee8e67a` (#173 stale-output-obligation release — the self-locking gate behind "Bulb still fails" on `.55`) and `e6b55ad09` (#176 review durability made non-optional). |
| `.58` | o-v15u-first-capture-crash-pinpoint-20261006 | **superseded by `.59`, do not flash** — gate was GREEN but it was never installed (device was still on `.55`). `.59`'s libgphoto2 (`f3a8ffebf`) and patcher (`8949d83`) are both verified descendants of `.58`'s inputs (`e6b55ad09`, `984d5eb`) by `git merge-base --is-ancestor`, so its content is a strict subset of `.59`. |
| `.66` | o-v17a-shutter-fallback-off-20261012 | **installed on the device 2026-10-17 00:41 local; reports `6.0.0.54.66`; all 10 mandatory files verified against `install-manifest.json` (SHA-256 + size, verdict "verified")** — adds a fail-closed `gp_camera_get_single_config` wrapper (SHIM #6) that can synthesize a minimal TEXT widget for the `shutterspeed` widget when the camera rejects it, so pgphoto's `updateCameraViewFinder` does not see `ret:-1` and trigger a restart loop; synthesis only happens when `STAGE2_SHUTTER_FALLBACK=1`, shipped wrapper exports `0`. Targets the #187 shutter-widget failure mode (SP_SET_SHUTTER FAIL / degenerate camera-state burst on K-3 III connect). Installed via the tree path (`/app/sd/FwPkt/` streamed + 6/6 firmwareInfo MD5 matches on-device + plain reboot) after the zip `.part` flow kept dying on AP-link flaps. On-device provenance: libgphoto2 `2cde4485b`, build_id `o-v17a-shutter-fallback-off-20261012`. Pre-release gate GREEN 2026-10-17 (10 passed / 0 failed / 0 skipped). **Physical qualification PENDING — no camera on the USB bus at install time; SHIM #6 A/B (`STAGE2_SHUTTER_FALLBACK=0` vs `1`) and K-1 II regression check still outstanding before enabling by default.** Toolchain note: camlib .so files rebuilt with GCC 13.3.0 (vs o-v16g's GCC 6.3.0) from identical libgphoto2 source `2cde4485b`. Supersedes `.65` as the running build; `.55` remains the last *physically* tested build and the rollback target. See `docs/evidence/o-v17a-offline-validation-20261012/RELEASE-20261016.md`. |
| `.65` | o-v16g-k3iii-timed-bulb-20261010 | **installed on the device 2026-10-11; runtime provenance verified** — routes positive-duration K-3 III capture requests through pgphoto's timed Bulb helper. Offline gates, package structure, and exact firmwareInfo manifest validation passed at build time; on-device `openpolaris-libgphoto2-provenance.txt` matches the candidate (libgphoto2 `2cde4485b`, patcher `9d0efe0`, build_id `6.0.0.54.65-o-v16g-k3iii-timed-bulb-20261010`). K-3 III timed-Bulb Layer B qualification (duration/file/idle trace) is still pending; do not claim Bulb fixed until it passes. **Superseded as the running build by `.66` on 2026-10-17.** See `docs/evidence/o-v16g-k3iii-timed-bulb-20261010/SUMMARY.md`. |
| `.64` | o-v16f-bulb-branch-audit-20261010 | **DIAGNOSTIC — DO NOT STAGE** — omits the retired zero-bulb patch and verifies the original app branch, but static pgphoto analysis shows code 264 still reaches `captureImage`; no K-3 III Bulb action/duration bridge is implemented or physically tested. See `docs/evidence/o-v16f-bulb-branch-audit-20261010/SUMMARY.md`. |
| `.63` | o-v16e-bulbstart98-20261010 | **candidate; not installed** — carries libgphoto2 #98 recovery admission fix. Built before PR #99 merged; no physical Bulb qualification. See the provenance registry. |
| `.62` | o-v16c-context-lifetime-20261009 | **installed 2026-10-09; runtime provenance verified** — manual canary and forced download-teardown checks passed; Bulb duration and pgphoto dispatch remain unqualified. See `docs/evidence/o-v16c-context-lifetime-20261009/SUMMARY.md`. |
| `.61` | o-v16b-empty-path-capture-20261008 | **installed on the device 2026-10-08 15:39 local; reports `6.0.0.54.61`; build_id `6.0.0.54.61-o-v16b-empty-path-capture-20261008` confirmed on-device** — first candidate carrying the #183 empty-path capture fix (`captureImage ret 0` with a blank `CameraFilePath` now returns `GP_ERROR_CAMERA_ERROR` and logs `capture-outcome=empty-path` instead of the false `264 state:2/5/0` success; default ON via `STAGE2_CAPTURE_EMPTY_PATH_CHECK`, escape hatch `0`). Gate GREEN 2026-10-08 (only skip: `libgphoto2:test-gp-port`, no host DTR/CTS fixture); container suite 18 pass / 2 env-skipped; #183 regression `test_stage2_capture_empty_path.sh` 7/7. libgphoto2 `678d0dc3a` (docs-only since `f3a8ffeb`, no code delta), patcher `4be4a5f/main`. Published to `ian-morgan99/PrivateResearch` `firmware-packets/6.0.0.54.61--o-v16b-empty-path-capture-20261008/`. Staged with 6/6 on-device MD5+size matches; rebooted 14:39 UTC, gimbal upgrade success, staged package auto-cleaned. **Physical qualification FAILED for bulb (2026-10-08 16:37): the camera never actuates — no shutter sound, no file, and Benro Connect's own bulb path fails identically while staying on the red button. On-device tracing shows libgphoto2 returns -10 (GP_ERROR_TIMEOUT), not GP_OK, so #183's premise and this build's empty-path check are both inert for this failure. See `docs/evidence/o-v16b-bulb-trace-20261008/SUMMARY.md` and #186.** Supersedes `.60` as the running build. |
| `.60` | o-v16a-captureguard-20261006 | **installed on the device 2026-10-07 11:09; reports `6.0.0.54.60`; build_id `6.0.0.54.60-o-v16a-captureguard-20261006` verified on-device; **live canary PASSED 2026-10-07 11:47–11:52 local: 16/16 captures clean (5 guard-off, 11 guard-on incl. rapid-fire), RAW+JPEG card so `--expected-files 2` — see `docs/evidence/o-v16a-ab-20261007/SUMMARY.md`** — staged to `/app/sd/FwPkt` via tar stream with 6/6 on-device MD5+size matches against the on-card `firmwareInfo`; rebooted 2026-10-07 10:09 UTC, back with new FwVer at 11:29 local. Guard (`STAGE2_CAPTURE_GUARD`) confirmed compiled into `/app/lib/stage2/libpolaris_stage2.so` and confirmed NOT set in the shipped wrapper (default off, as registered). Supersedes `.59` as the running build; **superseded by `.61` on 2026-10-08** (`.61` = `.60` plus the #183 empty-path check; the `STAGE2_CAPTURE_GUARD` default is unchanged, still off). |
| `.59` | o-v15v-k1ii-msc-pid-20261006 | **installed on the device 2026-10-06; reports `6.0.0.54.59`; live canary pending (no camera on USB); superseded as the running build by `.60` on 2026-10-07** — see `docs/evidence/o-v15v-install-20261006/SUMMARY.md`. Gate GREEN 2026-10-06 (only skip: `libgphoto2:test-gp-port`, no host DTR/CTS fixture). Everything `.58` carried (incl. `4a8359f` crash-handler re-assertion, #175, #176, #173), plus libgphoto2 `1b65cbe0a` / `15c6b9805` / `f3a8ffebf` (#179 — K-1 II `0x0182` identified as the MSC PID instead of autodetecting to nothing and silently adopting hardcoded K-3 III abilities, and the R0 containment guard re-keyed onto product IDs). md5 `2afb6e3b087af03e8d0d902626e7327a`, appfs `e31baa64438a8a2f934dbb9ddcadf5a2`, libgphoto2 `f3a8ffebf285b0f32d2bef366f1c5c4f1687077d`, patcher `8949d83/main`. Published to `ian-morgan99/PrivateResearch` `firmware-packets/6.0.0.54.59--o-v15v-k1ii-msc-pid-20261006/`. Staged to `/app/sd/FwPkt` with 6/6 on-device MD5+size matches against the on-card `firmwareInfo`; rebooted 2026-10-06 06:28:44Z. |

## Why the registry exists (#169)

`.54` is the failure case: the baseline was left at `.53` when o-v15q was
installed, so `--next` derived `.54` again — a duplicate of a version already
running on hardware. A single mutable baseline cannot detect that, because the
information "`.54` was used" was not recorded anywhere the tool read.

`--next` now derives from `max(baseline, registry) + 1` and then skips anything
already in the registry, so a stale baseline can no longer produce a duplicate.
`--record` advances the baseline **and** appends to the registry in one step, so
the two cannot drift apart during a release.

Keep the human cross-check anyway — it is a secondary defence, not the primary
one: confirm the derived value against what the device actually reports
(`canary-probe.py --probe --expected-sw <value>`) before building.

When the next candidate is promoted, let `--record` update both entries in the
same commit as its provenance row and release evidence.
