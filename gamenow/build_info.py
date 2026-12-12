"""Build stamp. CI overwrites this file: BUILD_ID with the commit SHA, BUILD_NUMBER with the
workflow run number (which only ever grows) and, where the workflow stamps it, BUILD_TIME with
the UTC time the package was built ("2026-12-12T15:40:00Z"). "dev" / 0 / "" mean a source run.
TEST_PROFILE is set only on disposable test packages ("test-stable" or "test-preview"): they keep
their data in a folder of their own and never touch a real profile (issue #22)."""
BUILD_ID = "dev"
BUILD_NUMBER = 0
BUILD_TIME = ""
TEST_PROFILE = ""
