#!/bin/sh
# Set up LivePortrait for the pose renders, in one folder.   sh setup.sh <work dir>
#
# Makes <work dir>/LivePortrait (the code, at the version this skill was tested with, plus about 630 MB
# of model weights) and <work dir>/venv (its Python). Safe to run again: it skips what is already there.
# Use a Python that PyTorch publishes wheels for:   PYTHON=python3.12 sh setup.sh <work dir>
set -e
work="${1:?usage: sh setup.sh <work dir>}"
python="${PYTHON:-python3}"
mkdir -p "$work"
cd "$work"

[ -d LivePortrait/.git ] || git clone --quiet https://github.com/KwaiVGI/LivePortrait
git -C LivePortrait checkout --quiet 9b294b3d0536135442ea73cb01e6cb3ca7029dd3

[ -x venv/bin/python ] || "$python" -m venv venv
venv/bin/python -m pip install --quiet --upgrade pip
# The versions this was tested with (December 2026, Python 3.12, Apple silicon). If this Python has no
# wheels for them, the newest ones are installed instead: they worked too, but nobody has checked since.
tested="torch==2.15.0 numpy==2.5.5 opencv-python==5.1.0.95 onnxruntime==1.32.0 onnx==1.23.2 scikit-image==0.26.0 scipy==1.18.1 pyyaml==6.0.4 tyro==1.0.17 typing_extensions==4.16.0 tqdm==4.70.1 requests==2.34.2 imageio==2.38.2 pillow==13.0.0 rich==15.0.0 huggingface_hub==2.6.0"
newest="torch numpy opencv-python onnxruntime onnx scikit-image scipy pyyaml tyro typing_extensions tqdm requests imageio pillow rich huggingface_hub"
if ! venv/bin/python -m pip install --quiet $tested; then
  echo "The tested versions are not available for this Python. Installing the newest ones instead."
  venv/bin/python -m pip install --quiet $newest
fi

venv/bin/python - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download('KwaiVGI/LivePortrait', local_dir='LivePortrait/pretrained_weights', allow_patterns=['liveportrait/**', 'insightface/**'])
PY

venv/bin/python -c "import torch, cv2, onnxruntime, onnx; print('ready: torch', torch.__version__, '| opencv', cv2.__version__, '| run the scripts with', '$work/venv/bin/python')"
