"""Loaders for the self-contained Colab VM bootstrap & ComfyUI kit scripts."""

from __future__ import annotations

from pathlib import Path

VM_BOOT_SCRIPT: str = Path(__file__).with_name("vm_boot_script.py").read_text(encoding="utf-8")
VM_KIT_INIT_SCRIPT: str = Path(__file__).with_name("vm_kit_node.py").read_text(encoding="utf-8")
