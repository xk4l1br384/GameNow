"""Build stamp. CI overwrites both: BUILD_ID with the commit SHA and BUILD_NUMBER with the
workflow run number (which only ever grows). "dev" / 0 mean a source run."""
BUILD_ID = "dev"
BUILD_NUMBER = 0
