# Third-Party Notices & Attributions

`Stardust Atelier` (`stardust-atelier`) builds on or incorporates ideas and MIT/Apache-2.0 licensed open-source resources from the community. We gratefully acknowledge the following projects:

- **ComfyUI** (`comfyanonymous/ComfyUI`, GPL-3.0) — Installed dynamically inside the ephemeral Google Colab runtime at boot time (not vendored in this repository).
- **google-colab-cli** (Apache-2.0) — Official CLI & SSH proxy transport used as a Python dependency.
- **FireTable/comfy-colab-kit** (MIT) — Architectural inspiration for 8-thread HTTP Range cloud downloads, App Mode workflow ergonomics, VM idle watchdog, and Drive resumable archival.
- **DominikDoom/a1111-sd-webui-tagcomplete** (MIT) — Danbooru tag frequency & alias dataset merged into the bilingual tag index (`scripts/build_tag_library.py`).
- **Overstar66/prompt-workbench** (MIT) — Bilingual Chinese/English tag translations, character appearance/outfit metadata, and negative conflict rules merged into the tag index.
- **SmilingWolf/wd-swinv2-tagger-v3** (Apache-2.0) — Optional on-demand CPU ONNX image tagger downloaded dynamically inside Colab when invoked by the user.
- **Model Weights & Licenses** — All AI model checkpoints, DiTs, VAEs, text encoders, and LoRAs are downloaded directly from Hugging Face or Civitai at runtime under their respective licenses (CircleStone Non-Commercial, Open RAIL-M, Apache-2.0, Krea 2 Community License, Qwen Research License, MiniMax H3 Community License). No model weights are distributed in this repository.
