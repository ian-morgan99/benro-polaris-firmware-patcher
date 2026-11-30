# Fixtures for scripts/check-config-name-fix.py

`helpers-fixed.c` is a verbatim slice of the four `_confname_*` helpers from
libgphoto2 `9877ed72b` (the #369/#389 fix), extracted by brace matching -- not
hand-written. It exists so the checker's truth table runs against the real
shipped code, and so a future edit that changes helper behaviour fails here
rather than on a K-1 II.

The pre-fix tree (`9877ed72b^`, and v121's pin `089ae66c7`) contains **none** of
the four helpers; the checker must report them absent there. That is asserted in
`tests/test_pentax_config_name_regression.py` against the driver tree when
available, so this directory needs no pre-fix copy.

Measured on a K-1 II (25fb:0183): a section-qualified read costs 63 transactions
and ~8.27 s without the fix, 13 transactions and ~2.19 s with it, ~100 times per
boot on the astro build.
