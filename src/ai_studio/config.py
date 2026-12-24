"""Configuration, approved model roster, and cost-guard defaults for AI Studio.

Cross-platform by design (native Windows 11 + Linux / ChatGPT Dot cloud computer).
No WSL2, Docker, or Cloudflare dependencies are required.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# Strictly locked 6 model families (MiniMax H3-Image, NoobAI, Pony, Z-Image, Wan, LTX excluded).
APPROVED_MODEL_FAMILIES: tuple[str, ...] = (
    "anima",
    "illustrious-xl",
    "moss-image",
    "krea-2",
    "qwen-image-2.1",
    "minimax-h3-video",
)

FORBIDDEN_MODEL_IDS: tuple[str, ...] = (
    "minimax-h3-image",
    "noobai",
    "pony",
    "z-image",
    "wan",
    "wan-ltx-video",
    "ltx",
    "flux-klein",
    "sd-latest",
)

# Reference CU/hr rates (calibrated from Google Colab 2026-12 catalog).
DEFAULT_CU_RATES: dict[str, float] = {
    "CPU": 0.07,
    "CPU_HIGH_MEM": 0.14,
    "T4": 1.07,
    "T4_HIGH_MEM": 1.27,
    "L4": 1.54,
    "A100": 5.30,
    "A100_HIGH_MEM": 6.77,
    "G4": 8.90,
    "G4_HIGH_MEM": 8.90,
    "H100": 18.05,
    "H100_HIGH_MEM": 18.05,
}

# Architecture-isolated LoRA subdirectories under AI-Studio/models/loras/
LORA_ARCH_DIRS: dict[str, str] = {
    "anima": "anima",
    "illustrious-xl": "sdxl_illustrious",
    "moss-image": "moss",
    "krea-2": "krea2",
    "qwen-image-2.1": "qwen21",
    "minimax-h3-video": "minimax_h3",
}

DRIVE_SUBDIRS: tuple[str, ...] = (
    "models/checkpoints",
    "models/diffusion_models",
    "models/text_encoders",
    "models/vae",
    "models/loras/anima",
    "models/loras/sdxl_illustrious",
    "models/loras/moss",
    "models/loras/krea2",
    "models/loras/qwen21",
    "models/loras/minimax_h3",
    "models/controlnet",
    "models/upscale_models",
    "workflows",
    "profiles",
    "manifests",
    "prompt_packs",
    "references",
    "references/characters",
    "outputs",
    "environments",
    "backups",
)


@dataclass(frozen=True)
class BudgetPolicy:
    """User-approved Stage 1A/1B anti-burn guardrails."""

    idle_timeout_min: int = 15
    max_session_hours: float = 2.0
    extend_max_times: int = 2
    extend_hours: float = 1.0
    warn_before_min: int = 10
    boot_timeout_min: int = 20
    first_gpu_test_limit_min: int = 60
    daily_cu_budget: float = 15.0
    monthly_cu_budget: float = 150.0
    min_cu_balance: float = 5.0
    cu_rates: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CU_RATES))

    def cu_rate_for(self, accelerator: str, high_mem: bool = False) -> float:
        key = (accelerator or "CPU").strip().upper()
        if high_mem and f"{key}_HIGH_MEM" in self.cu_rates:
            return float(self.cu_rates[f"{key}_HIGH_MEM"])
        return float(self.cu_rates.get(key, 1.54))


def validate_model_family(family_id: str) -> str:
    """Ensure only the 6 approved model families are ever admitted."""
    norm = (family_id or "").strip().lower()
    if norm in FORBIDDEN_MODEL_IDS:
        raise ValueError(f"Model '{family_id}' is explicitly excluded by project policy.")
    if norm not in APPROVED_MODEL_FAMILIES:
        raise ValueError(
            f"Model '{family_id}' is not in the 6 approved model families: {APPROVED_MODEL_FAMILIES}"
        )
    return norm


def project_root() -> Path:
    """Resolve repository root cross-platform without hardcoded Linux paths."""
    cur = Path(__file__).resolve()
    for parent in cur.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd().resolve()


def default_secrets_dir() -> Path:
    return project_root() / "secrets"


def default_state_dir() -> Path:
    return project_root() / "data" / "state"
