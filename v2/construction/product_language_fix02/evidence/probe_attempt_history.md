# FIX02 Probe Attempt Notes

These notes preserve harness/setup outcomes that preceded the final successful probes. They are not product failures and are not counted as GREEN evidence.

## Windows PowerShell 5.1 probe

1. The first invocation omitted the required `RepoRoot` argument. The script stopped at parameter binding; no parsing or fixture action occurred.
2. The second invocation parsed the product scripts with zero syntax errors but reported the uninstall phrase as unreadable. Inspection showed the helper probe itself was UTF-8 without a BOM and had been started by Windows PowerShell 5.1, so its embedded Chinese literal was decoded incorrectly before the child comparison.
3. The helper was saved with a UTF-8 BOM and the child comparison now receives the phrase as UTF-8 bytes. The final rerun used Windows PowerShell `5.1.26100.10068`, reported zero parser errors for both product scripts, read the uninstall phrase correctly, and passed the wrong/correct confirmation tests against a synthetic installation fixture.
4. The historical package source scripts were parsed only; they were never executed. The successful synthetic fixture and package round trip remain in `ps51_encoding_uninstall_probe.json`.

## Qt 6 visible composition probe

1. The first strengthened window-page assertion expected the disconnected-service copy unconditionally. The isolated official product session reported the actual service object as enabled and in live mode; the page correctly displayed the guarded “click refresh first” copy.
2. The probe was corrected to select the expected wording from the observed service properties. It still rejects internal engineering terms and does not click refresh, select a window, or invoke a switch.
3. The final run used the official venv and the Windows Qt platform plugin, produced 32 scenes, recorded four theme/density observations for automation, window switching, and the synthetic coordination editor, and exited normally.

## Evidence interpretation

Only the final JSON and console records are used as current candidate evidence. Earlier harness errors are retained here so they cannot be mistaken for product regressions or silently disappear from the work history.
