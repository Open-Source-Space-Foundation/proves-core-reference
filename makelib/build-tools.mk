##@ Build Tools

.PHONY: download-bin
download-bin: uv

TOOLS_DIR ?= $(shell pwd)/bin
$(TOOLS_DIR):
	mkdir -p $(TOOLS_DIR)

### Tool Versions
UV_VERSION ?= 0.8.13

### uv & uvx
UV_DIR ?= $(TOOLS_DIR)/uv-$(UV_VERSION)
UV ?= $(UV_DIR)/uv
UVX ?= $(UV_DIR)/uvx
.PHONY: uv
uv: $(UV) ## Download uv, or copy it from ~/.cache/proves-core/uv
$(UV): $(TOOLS_DIR)
	@tools/bin/install-uv $(UV_VERSION) $(UV_DIR)

UV_RUN ?= $(UV) run --active
