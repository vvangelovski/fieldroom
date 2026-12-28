# The local workflow, see docs/local-verification.md. For example:
#
#     make verify
#     make test-installed CANDIDATE=example PLATFORM=android
#
# PLATFORM is linux, macos or android, CANDIDATE is example, a, b or c. Both take several, with quotes.
COMMANDS := doctor tools check build-all test-installed verify compare
.PHONY: help $(COMMANDS)

help:
	@python3 tools/local --help

$(COMMANDS):
	@python3 tools/local $@ $(if $(PLATFORM),--platform "$(PLATFORM)") $(if $(CANDIDATE),--candidate "$(CANDIDATE)") \
		$(if $(SCENARIOS),--scenarios "$(SCENARIOS)") $(if $(BASE),--base "$(BASE)") \
		$(if $(TRIALS),--trials "$(TRIALS)") $(if $(BUILDS),--builds "$(BUILDS)")
