# The local workflow, see docs/local-verification.md. For example:
#
#     make verify
#     make test-installed CANDIDATE=example PLATFORM=android
#
# PLATFORM is linux, macos or android, CANDIDATE is example or a. Both take several, with quotes.
# ARCHIVED=1 also allows b and c, the Flutter clients of the closed study: experiments/renderers/archive.
COMMANDS := doctor tools check build-all test-installed verify benchmark compare
.PHONY: help $(COMMANDS)

help:
	@python3 tools/local --help

$(COMMANDS):
	@python3 tools/local $@ $(if $(PLATFORM),--platform "$(PLATFORM)") $(if $(CANDIDATE),--candidate "$(CANDIDATE)") \
		$(if $(SCENARIOS),--scenarios "$(SCENARIOS)") $(if $(BASE),--base "$(BASE)") \
		$(if $(TRIALS),--trials "$(TRIALS)") $(if $(BUILDS),--builds "$(BUILDS)") $(if $(filter 1,$(ARCHIVED)),--archived)
