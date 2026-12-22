#!/bin/sh
# LightGBM's macOS wheel looks for libomp in Homebrew's folder. This Mac has no
# Homebrew, so point LightGBM at the libomp that scikit-learn already bundles.
# Re-run after reinstalling lightgbm:  sh scripts/fix_lightgbm_libomp.sh
set -e
cd "$(dirname "$0")/.."
LIB=.venv/lib/python3.12/site-packages/lightgbm/lib/lib_lightgbm.dylib
install_name_tool -change @rpath/libomp.dylib @loader_path/../../sklearn/.dylibs/libomp.dylib "$LIB"
codesign --force --sign - "$LIB"
.venv/bin/python -c "import sklearn, lightgbm; print('lightgbm', lightgbm.__version__, 'OK')"
