BIN ?= $(HOME)/.local/bin
SOLITUDE ?= $(HOME)/.config/omarchy/themes/atlas-solitude
INK ?= $(HOME)/.config/omarchy/themes/atlas-ink
THEME ?= $(HOME)/.local/state/omarchy/current/theme
STYLE ?= cloud

.PHONY: install uninstall wallpapers lock plymouth

# Put the birds screensaver on PATH as `atlas-screensaver` (a link, so edits here apply).
install:
	mkdir -p $(BIN)
	chmod +x screensaver/launch build-wallpapers.sh
	ln -sfn $(CURDIR)/screensaver/launch $(BIN)/atlas-screensaver
	@echo "Installed $(BIN)/atlas-screensaver"

uninstall:
	rm -f $(BIN)/atlas-screensaver

# Re-render every plate into both themes: make wallpapers [STYLE=cloud|line] [SOLITUDE=dir] [INK=dir]
wallpapers:
	STYLE=$(STYLE) ./build-wallpapers.sh "$(SOLITUDE)" "$(INK)"

# Re-render only the lock screen image (lock.png) into both themes.
lock:
	@out=$$(mktemp -d) && python3 lock.py "$$out" >/dev/null && \
	  cp "$$out/dark/lock.png" "$(SOLITUDE)/lock.png" && cp "$$out/light/lock.png" "$(INK)/lock.png" && \
	  rm -rf "$$out" && echo "Atlas lock image rendered into $(SOLITUDE) and $(INK)"

# Boot screen (the disk password prompt) in the lock screen's style, from the
# current theme; needs sudo: make plymouth [THEME=dir]
plymouth:
	@out=$$(mktemp -d) && trap 'rm -rf "$$out"' EXIT && \
	  ./plymouth/build.sh "$(THEME)" "$$out" && sudo ./plymouth/install.sh "$$out"
