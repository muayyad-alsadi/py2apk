# Goals Log

Period-end roll-forward ledger. Each entry records the exact commits where the goal entered, was verified, and last existed.

* is-comparison: 2026-11-25 dbbcb88, 2026-11-25 e877355, 2026-11-25 eebc8e9
  * Compare with is and is not

* except-tuples: 2026-11-25 e877355, 2026-11-25 ae407e7, 2026-11-25 eebc8e9
  * Catch more than one exception type

* hashset-literals: 2026-11-25 e877355, 2026-11-25 4815f8b, 2026-11-26 549add6
  * Lower set literals to HashSet

* keyword-arguments: 2026-11-25 e877355, 2026-11-25 eebc8e9, 2026-11-25 eebc8e9
  * Allow keyword arguments on calls

* minsdk-api-check: 2026-11-25 e877355, 2026-11-25 8eabd0c, 2026-11-26 549add6
  * Reject APIs newer than minSdkVersion

* comparison-values: 2026-11-25 0d0d9b1, 2026-11-25 e18f983, 2026-11-25 eebc8e9
  * Store is and is not

* compiler-package: 2026-11-25 fb9de0f, 2026-11-25 867d226, 2026-11-25 eebc8e9
  * Split the Jasmin compiler into a package

* comparison-expressions: 2026-11-25 b555190, 2026-11-25 b05a695, 2026-11-26 549add6
  * Store comparisons and boolean tests

* true-division: 2026-11-25 702f2c8, 2026-11-25 b04dc94, 2026-11-26 549add6
  * Compile true division and float arithmetic

* slice-values: 2026-11-25 2be3b90, 2026-11-25 0aa3f09, 2026-11-26 549add6
  * Use a slice as a value

* tuple-for: 2026-11-25 b815168, 2026-11-25 b94758f, 2026-11-26 549add6
  * Unpack a pair in for

* math-time: 2026-11-25 4874d99, 2026-11-25 bb91a35, 2026-11-26 549add6
  * Lower math and time

* string-split-join: 2026-11-25 6c3bd2d, 2026-11-25 cac0495, 2026-11-26 549add6
  * Lower literal split and join

* function-values: 2026-11-26 937ff84, 2026-11-26 64c065d, 2026-11-26 549add6
  * Use a function as a value

* higher-order-builtins: 2026-11-26 cdd0393, 2026-11-26 549add6, 2026-11-26 549add6
  * Lower map, filter, and sorted with key

* byte-arrays: 2026-12-16 01996c7, 2026-12-16 01996c7, 2026-12-16 01996c7
  * Lower bytes to byte[]

* module-constants: 2026-12-16 01996c7, 2026-12-14 c286215, 2026-12-16 01996c7
  * Lower module-level constants

* dataclass-basic: 2026-12-16 01996c7, 2026-12-13 58180dc, 2026-12-16 01996c7
  * Lower a basic dataclass

* json-values: 2026-12-16 01996c7, 2026-12-14 6728b57, 2026-12-16 01996c7
  * Dump and load a dataclass as JSON

* byte-slice: 2026-12-16 01996c7, 2026-12-15 cdb3dcd, 2026-12-16 01996c7
  * Slice a byte array

* bytes-text: 2026-12-16 01996c7, 2026-12-13 b8b5487, 2026-12-16 01996c7
  * Decode bytes as text

* print-call: 2026-12-16 01996c7, 2026-12-15 cdb3dcd, 2026-12-16 01996c7
  * Lower print calls

* gzip-decompress: 2026-12-16 01996c7, 2026-12-15 cdb3dcd, 2026-12-16 01996c7
  * Decompress and compress gzip bytes

* function-import: 2026-12-16 01996c7, 2026-12-15 cdb3dcd, 2026-12-16 01996c7
  * Allow an import inside a function

* urlopen: 2026-12-16 01996c7, 2026-12-16 0466af9, 2026-12-16 01996c7
  * Basic urllib.request.urlopen
