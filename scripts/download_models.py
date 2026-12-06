"""Download configured GGUF weights and multimodal projectors.

Use --model auto for detected hardware, --model all for every model, --models q4,q5 for an explicit selection, or --model q5 for that model and its projector. Without arguments, use the configured default model."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness.config import load_config  # noqa: E402


def hf_download(repo: str, filename: str, models_dir: Path) -> Path:
    from huggingface_hub import hf_hub_download
    print(f"  → {repo}/{filename}")
    return Path(hf_hub_download(
        repo_id=repo,
        filename=filename,
        local_dir=str(models_dir),
    ))


def main() -> int:
    cfg = load_config()
    model_keys = list(cfg.data["models"])
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", choices=["default", "auto", "all", *model_keys],
                    default="default")
    ap.add_argument("--models", default=None,
                    help="comma-separated model keys (overrides --model; "
                         "used by the installer selection)")
    args = ap.parse_args()

    models_dir = cfg.path("paths.models_dir")
    models_dir.mkdir(parents=True, exist_ok=True)

    which: list[str]
    if args.models:
        selected = [k.strip() for k in args.models.split(",") if k.strip()]
        unknown = [k for k in selected if k not in model_keys]
        if unknown:
            print(f"[ERROR] Unknown model keys: {', '.join(unknown)} "
                  f"(available: {', '.join(model_keys)})")
            return 1
        which = selected
    elif args.model == "all":
        which = model_keys
    elif args.model == "auto":
        from harness.gpu import download_keys, effective_vram_gb
        vram = effective_vram_gb(cfg)
        which = download_keys(cfg, vram)
        if vram is None:
            print("[AUTO] GPU VRAM unknown - downloading all models")
        elif set(which) == set(model_keys):
            print(f"[AUTO] {vram} GB VRAM - all models fit, downloading all")
        else:
            skipped = [k for k in model_keys if k not in which]
            print(f"[AUTO] {vram} GB VRAM - downloading only: {', '.join(which)}")
            print(f"[AUTO] skipping (would not fit): {', '.join(skipped)}")
    elif args.model in model_keys:
        which = [args.model]
    else:
        which = [cfg.data["default_model"]]

    mmproj_done: set[tuple[str, str]] = set()
    for key in which:
        m = cfg.data["models"][key]
        if m.get("assets"):
            from harness.model_files import download_pinned_model
            download_pinned_model(cfg.model_root(key), m)
            if m.get("backend") == "infernix" and (m.get("infernix") or {}).get("draft_catalog"):
                from harness import infernix_runtime
                infernix_runtime.prepare_model(cfg, key)
            elif m.get("backend") == "strata" and (m.get("strata") or {}).get("dflash2_catalog"):
                from harness import model_catalog
                spec = getattr(model_catalog, str(m["strata"]["dflash2_catalog"]), None)
                if spec:
                    download_pinned_model(cfg.model_root(key), spec)
            continue
        target = models_dir / m["file"]
        if target.exists() and target.stat().st_size > 1 << 30:
            print(f"[OK] {key}: {m['file']} already downloaded")
        else:
            print(f"[DOWNLOAD] {key}: {m['alias']}")
            hf_download(m["repo"], m["file"], models_dir)
            print(f"[DONE] {key}: {m['file']}")
        if not m.get("mmproj"):
            continue
        mmproj_repo = cfg.mmproj_repo(key)
        mmproj_id = (mmproj_repo, m["mmproj"])
        if mmproj_id not in mmproj_done:
            mm = models_dir / m["mmproj"]
            if mm.exists() and mm.stat().st_size > 10 << 20:
                print(f"[OK] mmproj already downloaded: {m['mmproj']}")
            else:
                print(f"[DOWNLOAD] mmproj: {m['mmproj']}")
                hf_download(mmproj_repo, m["mmproj"], models_dir)
                print(f"[DONE] mmproj: {m['mmproj']}")
            mmproj_done.add(mmproj_id)

    # Always prepare the small CPU-only embedding model for built-in associative memory
    # whenever a built-in Marvin model is being installed.
    from harness.config import BUILTIN_MODELS
    if any(k in BUILTIN_MODELS for k in which):
        from harness.model_catalog import EMBEDDINGS_BGE_M3
        from harness.model_files import download_pinned_model
        if cfg.embeddings_model_ready():
            print("[OK] embeddings: bge-m3-Q8_0 already downloaded")
        else:
            print("[DOWNLOAD] embeddings: bge-m3 Q8_0 (635 MB, built-in associative memory)")
            download_pinned_model(models_dir, EMBEDDINGS_BGE_M3)
            print("[DONE] embeddings: bge-m3-Q8_0")

    print("\nEverything ready in:", models_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
