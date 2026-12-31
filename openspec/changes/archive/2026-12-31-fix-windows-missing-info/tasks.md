# Tasks

- [x] 1.1 Harden `SubprocessRunner`: null stdin, hidden console on Windows, byte capture
  with encoding-tolerant decoding, and stderr detail decoding.
- [x] 1.2 Rewrite Windows PowerShell probes with UTF-8 preamble, `-Property` projection,
  30 s timeout, graphics PnP fallback, and firmware registry fallback.
- [x] 1.3 Teach Windows parsers to strip BOMs and merge registry firmware fields with
  `MM/DD/YYYY` date normalization.
- [x] 1.4 Add tests for decoding, runner invocation flags, Windows scripts/fallbacks,
  and parser variants; keep 100 % branch coverage.
- [x] 1.5 Update the `system-inventory` spec, bump the version to 0.1.3, run tests, and
  verify the installed-style PowerShell invocation on Linux fixtures.
- [x] 1.6 Commit, push, open and merge the PR, tag `v0.1.3`, watch CI including restarting
  a stalled macOS job, and verify the release assets.
