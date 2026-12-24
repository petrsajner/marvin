"""Pinned optional model specifications, reusable by setup and isolated validation."""

# Blackwell-accelerated (RTX 50-series, sm_120+) models on the Infernix engine.
# Measured on 2026-11-22 (docs/design/2026-11-22-inference-engine-evaluation.md)
# and 2026-12-24 (docs/design/2026-12-24-mistral5-nano-evaluation.md):
# - Qwen3.8-27B NVFP4-QAD: 184-448 tok/s decode, 5,087 tok/s prefill, 6.6 s load, 8.6 GiB RAM.
# - Mistral 5 Nano 95B-A7B (dense8 / exact BF16): 265/256 tok/s decode (32 GB), 166/184 tok/s
#   (24 GB), 6,125 tok/s 245K prefill, 0.15 s warm follow-up, built-in MTP + vision.
# Both entries stay optional and visibly disabled on non-Blackwell GPUs so every user sees
# what Marvin offers while older GPUs keep full llama.cpp and Seppia support.
QWEN27B_INFERNIX = {
    "backend": "infernix",
    "requires_gpu": "blackwell",
    "alias": "Qwen3.8-27B NVFP4 · Infernix (22.2 GB, Blackwell RTX 50-series)",
    "status_label": "Qwen 3.8 27B · NVFP4 (Infernix)",
    "family": "qwen",
    "repo": "Wallawalla47/Qwen3.8-27B-NVIDIA-NVFP4-QAD-Infernix-Exact",
    "revision": "f3c7808267b300886b2e33f1d743160da8119b58",
    "download_dir": "qwen3.8-27b-nvfp4",
    "download_transport": "range",
    "file": "qwen3.8-27b-nvfp4/Qwen3.8-27B-NVIDIA-NVFP4-QAD-Infernix-Exact.infernix",
    "assets": [
        {"path": "Qwen3.8-27B-NVIDIA-NVFP4-QAD-Infernix-Exact.infernix", "size": 22205138944,
         "sha256": "e89a7698166778c5bdeeb66dbc558d8f531ae476397d7e79dea4fb9c2a728b78"},
    ],
    "optional_download": True,
    "vision": True,
    "uses_system_ram": False,
    "image_tokens": 1024,
    "read_timeout": 900,
    "sampling": {
        "thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
    },
    "infernix": {
        "version": "2026.12.21",
        "model_id": "local-model",
        "chat_template": "chat_templates/qwen3_8.jinja",
        "spec": "dflash2",
        "draft_tokens": "auto",
        "lm_head_draft": True,
        "ngram_draft_tokens": "auto",
        "embedding_host": True,
        "host_context_mib": 4096,
        "kv_dtype": "int8",
        "vision": True,
    },
}

# Mistral 5 Nano (95B total / 7B active MoE, native MXFP4 experts + BF16 dense + vision + MTP)
# on Infernix (Blackwell RTX 50-series, 24 GB+ VRAM, 64 GB+ RAM).
# Qualified on 2026-12-24 (docs/design/2026-12-24-mistral5-nano-evaluation.md):
# - 32 GB dense8 (default): 265/256 tok/s decode (69% MTP), 6,125 tok/s 245K prefill,
#   0.145 s warm follow-up, 29.49 GiB peak VRAM delta, 38.35 GiB RSS (14.7 GiB free RAM).
# - 32 GB exact (BF16 dense, same files): 205/193 tok/s decode, 4,004 tok/s 245K prefill,
#   29.53 GiB peak VRAM delta, 39.77 GiB RSS (13.4 GiB free RAM).
# - 24 GB dense8: 166/184 tok/s decode, 5,916 tok/s 245K prefill, 0.184 s warm follow-up,
#   21.55 GiB peak VRAM delta, 44.84 GiB RSS (9.46 GiB free RAM).
# Mistral 5 is an always-reasoning model: Infernix rejects enable_thinking=False and
# reasoning_effort="none", so Marvin maps off/summarization calls to reasoning_effort="low".
MISTRAL5_NANO_INFERNIX = {
    "backend": "infernix",
    "requires_gpu": "blackwell",
    "alias": "Mistral 5 Nano 95B-A7B · Infernix (58.6 GB, 24/32 GB+ RTX 50-series, 64 GB RAM)",
    "status_label": "Mistral 5 Nano · Infernix",
    "family": "mistral5",
    "repo": "wallawalla47/Mistral-5-Nano-95B-A7B-Infernix",
    "revision": "704897e1bad1b92a944aa8a1805b2f90b5c434d4",
    "download_dir": "mistral-5-nano",
    "download_transport": "range",
    "file": "mistral-5-nano/Mistral-5-Nano-95B-A7B-Infernix-00001-of-00002.infernix",
    "assets": [
        {"path": "Mistral-5-Nano-95B-A7B-Infernix-00001-of-00002.infernix", "size": 32000000000,
         "sha256": "db10a94ff4f565da9835f473e4415c8668d5e29a43586a3feab61015ce28ee39"},
        {"path": "Mistral-5-Nano-95B-A7B-Infernix-00002-of-00002.infernix", "size": 30908175616,
         "sha256": "24da6f2c8cf81652d6bb3418805f8579189cbdf3cdab33bd0a30b70607cd8104"},
    ],
    "optional_download": True,
    "vision": True,
    "uses_system_ram": True,
    "always_thinking": True,
    "image_tokens": 1024,
    "read_timeout": 1800,
    "reasoning_efforts": ["max", "high", "low"],
    "reasoning_effort_param": "top_level",
    "auto_reasoning_by_mode": {
        "discussion": "low",
        "writing": "low",
        "research": "high",
        "development": "high",
        "computer": "high",
    },
    # Mistral 5 Nano routinely thinks for 10k-25k chars even at low effort on coding tasks;
    # Infernix runs with --reasoning-loop conclude, so Marvin raises its soft ceilings
    # while keeping verbatim-repetition protection intact.
    "reasoning_loop_limits": {
        "low": {"max_chars": 32000, "doubt_min_chars": 16000, "max_doubts": 24},
        "medium": {"max_chars": 64000, "doubt_min_chars": 32000, "max_doubts": 36},
        "high": {"max_chars": 64000, "doubt_min_chars": 32000, "max_doubts": 36},
    },
    "sampling": {
        "thinking": {"temperature": 1.0, "top_p": 1.0, "top_k": None, "min_p": 0.005, "presence_penalty": 0.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.95, "top_k": None, "min_p": 0.005, "presence_penalty": 0.0},
    },
    "infernix": {
        "version": "2026.12.21",
        "model_id": "local-model",
        "weights": "dense8",
        "spec": "auto",
        "spec_label": "MTP",
        "expert_ram_layout": "exclusive",
        "host_context_mib": 2048,
        "kv_dtype": "int8",
        "reasoning_loop": "conclude",
        "vision": True,
    },
}

# Ternary Bonsai 2.5 27B (PrismML, Apache 2.0) in stock llama.cpp Q2_0 format.
# Measured on 2026-11-27 (docs/design/measurements/2026-11-27-bonsai25-profiles.json):
# - 7.67 GB weights + 0.93 GB BF16 vision projector, runs on stock llama.cpp b11556+ (we ship b12974).
# - ~1.7-2.4 GiB less VRAM than Qwen3.8-27B UD-Q2_K_XL -> 2x context on 12 GB GPUs (64k Q8 / 128k Q4)
#   and full 256k Q4 on 16 GB GPUs, +16-17% faster decode, stronger coding/tool-calling/OCR,
#   while UD-Q2_K_XL keeps cleaner free-form Czech prose. Both stay available side by side.
BONSAI_25_Q2 = {
    "backend": "llama",
    "alias": "Bonsai 2.5 27B Ternary Q2_0 (8.6 GB, 12/16 GB GPUs - 2x context & faster coding)",
    "status_label": "Bonsai 2.5 27B · Q2_0",
    "family": "bonsai",
    "repo": "prism-ml/Ternary-Bonsai-2.5-27B-GGUF",
    "revision": "28a7093cc25bc151cc2b284c5570f12ce343fdcf",
    "download_dir": "Bonsai-2.5-27B",
    "download_transport": "range",
    "file": "Bonsai-2.5-27B/Ternary-Bonsai-2.5-27B-Q2_0.gguf",
    "mmproj": "Bonsai-2.5-27B/Ternary-Bonsai-2.5-27B-mmproj-BF16.gguf",
    "assets": [
        {"path": "Ternary-Bonsai-2.5-27B-Q2_0.gguf", "size": 7673194848,
         "sha256": "84496171ca79d4d33fb45612a2afd8303ec494baf916281023b7dc9cb3b3b9fa"},
        {"path": "Ternary-Bonsai-2.5-27B-mmproj-BF16.gguf", "size": 931145856,
         "sha256": "e287342d92332fa3577ed1d42e921dac9370c08da58ba9337fa450f6cc76cfd7"},
    ],
    "optional_download": True,
    "vision": True,
    "server_args": ["-fa", "on"],
    "reasoning_efforts": ["xhigh", "medium", "low"],
    "sampling": {
        "thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
    },
}

# Companion DFlash2 speculative drafter for Qwen4-35B-A3B on PolyStrata.
# Shared by both UD-IQ4_XS and UD-Q5_K_M; downloaded automatically during model preparation.
QWEN4_DFLASH2 = {
    "alias": "Qwen4-35B-A3B DFlash2 drafter (790 MB, speculative decoding)",
    "repo": "RadixArk/Qwen4-35B-A3B-Dflash2",
    "revision": "cb9d9b21871526620506c9a6fb4d3f5ffff1bdc7",
    "download_dir": "Qwen4-35B-A3B/dflash2",
    "receipt": ".marvin-verified-dflash2.json",
    "download_transport": "range",
    "optional_download": True,
    "assets": [
        {"path": "config.json", "size": 2072,
         "sha256": "62812584d0cb5a1824a8141d7996cd546a97df952fe785a8e6e0c07e96a0801f"},
        {"path": "model.safetensors", "size": 790326352,
         "sha256": "50dd263ecee4e8e8ec26c1a7c3d3b9630450305483c35cad2f4b60cb7ad3dc9d"},
    ],
}

# Qwen4-35B-A3B (Unsloth Dynamic 2.0 GGUF, Apache 2.0) on Seppia (cu134).
# Hybrid MoE (35B MoE + Engram/PLE n-gram table in shard 2, ~3B active per token) with
# Tree-DFlash2 + Suffix speculative decoding and BF16 vision (resident on 24 GB+, dynamic
# on 12-16 GB). Qualified on 2026-12-22 (docs/design/2026-12-22-seppia-qwen4-evaluation.md):
# - 446/863 tok/s and 28,509 tok/s prefill (8.7 s @ 249K) on UD-IQ4_XS (14.7 GiB RSS).
# - 387-402/789-796 tok/s and 21,883 tok/s prefill (11.2 s @ 248K) on UD-Q5_K_M (16.3 GiB RSS).
# - Weights stay under paths.models_dir (Qwen4-35B-A3B/) so existing GGUFs and DFlash2 are reused as is.
# - The chat template accepts only xhigh/high/low (not medium); harness/llm.py maps the
#   UI's medium effort to high and resolves "auto" to low in Discussion/Writing and high in
#   Research/Development/Computer to prevent overthinking without breaking KV prefix caching.
QWEN4_35B_IQ4 = {
    "backend": "seppia",
    "requires_gpu": "ampere_plus",
    "models_root": "paths.models_dir",
    "alias": "Qwen4-35B-A3B UD-IQ4_XS (32.9 GB, 12–96 GB RTX 30/40/50 - fast MoE, DFlash2)",
    "status_label": "Qwen 4 35B · IQ4_XS",
    "family": "qwen4",
    "repo": "unsloth/Qwen4-35B-A3B-GGUF",
    "revision": "85a51187d937d87d799be9a10fa30732ee31432c",
    "download_dir": "Qwen4-35B-A3B",
    "receipt": ".marvin-verified-iq4_xs.json",
    "download_transport": "range",
    "file": "Qwen4-35B-A3B/UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf",
    "mmproj": "Qwen4-35B-A3B/mmproj-BF16.gguf",
    "assets": [
        {"path": "UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf", "size": 20516282464,
         "sha256": "513d029c8c267ee07c9d6742dd9958629bb73d4046604524ce3a6734b813120c"},
        {"path": "UD-IQ4_XS/Qwen4-35B-A3B-UD-IQ4_XS-00002-of-00002.gguf", "size": 11520258240,
         "sha256": "419b93856e79a6f2338160d98d3b6b75042c57786af92c3010405b7b808dc4b4"},
        {"path": "mmproj-BF16.gguf", "size": 902822144,
         "sha256": "db3ccef727493272bd338ca87a3e186caaf5fe442118de1c561f7e07ac15a70e"},
    ],
    "optional_download": True,
    "vision": True,
    "uses_system_ram": True,
    "image_tokens": 1024,
    "read_timeout": 1800,
    "reasoning_efforts": ["xhigh", "high", "low"],
    "auto_reasoning_by_mode": {
        "discussion": "low",
        "writing": "low",
        "research": "high",
        "development": "high",
        "computer": "high",
    },
    "sampling": {
        "thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
    },
    "seppia": {
        "version": "0.8.2",
        "model_id": "local-model",
        "model_name": "qwen4-35b-a3b-ud-iq4_xs",
        "drafter": "hybrid",
        "dflash2": "Qwen4-35B-A3B/dflash2",
        "dflash2_catalog": "QWEN4_DFLASH2",
        "vision": "resident",
        "vision_max_tokens": 1024,
        "kv_format": "int8",
        "ple_io": "ram",
        "kv_host_budget": "2gb",
        "thinking_loop_guard": "on",
    },
}

QWEN4_35B_Q5 = {
    **QWEN4_35B_IQ4,
    "alias": "Qwen4-35B-A3B UD-Q5_K_M (43.3 GB, 24–96 GB RTX 30/40/50 - highest quality 256k MoE, DFlash2)",
    "status_label": "Qwen 4 35B · Q5_K_M",
    "receipt": ".marvin-verified-q5_k_m.json",
    "file": "Qwen4-35B-A3B/UD-Q5_K_M/Qwen4-35B-A3B-UD-Q5_K_M-00001-of-00002.gguf",
    "assets": [
        {"path": "UD-Q5_K_M/Qwen4-35B-A3B-UD-Q5_K_M-00001-of-00002.gguf", "size": 27017822816,
         "sha256": "413a0f1842e227860408ab126e40f484a9651b46710dc0d08f4383e8c5112d6e"},
        {"path": "UD-Q5_K_M/Qwen4-35B-A3B-UD-Q5_K_M-00002-of-00002.gguf", "size": 15360344256,
         "sha256": "936673997e4764f046df6db5b59875c26b2b7cd0dfeb4e369458b02bb9c2f25e"},
        {"path": "mmproj-BF16.gguf", "size": 902822144,
         "sha256": "db3ccef727493272bd338ca87a3e186caaf5fe442118de1c561f7e07ac15a70e"},
    ],
    "auto_reasoning_by_mode": dict(QWEN4_35B_IQ4["auto_reasoning_by_mode"]),
    "seppia": {
        **QWEN4_35B_IQ4["seppia"],
        "model_name": "qwen4-35b-a3b-ud-q5_k_m",
    },
}

# Auxiliary draft model for the speculative ("MTP") q4/q5 profiles. Selected via
# a profile, never a standalone model entry; same upstream repository as the
# Qwen3.8-27B weights so the tokenizer matches the target models exactly.
QWEN27B_MTP_DRAFT = {
    "alias": "Qwen3.8-27B MTP draft model (1.3 GB, speculative decoding)",
    "repo": "unsloth/Qwen3.8-27B-GGUF",
    "revision": "4ca720788d1e01f1bff70c033e0d0028fd02e502",
    "download_dir": "Qwen3.8-27B",
    "download_transport": "range",
    "optional_download": True,
    "assets": [
        {"path": "MTP/mtp-Qwen3.8-27B-Q4_0.gguf", "size": 1369590656,
         "sha256": "50d9ce5a6da381bbcfb31061cf73df94a90e6faf8efeddee379a9cb8f1501c6e"},
    ],
}

# Speech recognition for dictation, run by whisper-cli on the CPU. Measured on
# FLEURS cs_cz: 11.4% word error rate, 3.9 s per utterance. The full large-v3
# scored identically on the same clips and took 6.1 s, so turbo is the only one
# shipped - see docs/design/voice-input.md.
SPEECH_WHISPER_TURBO = {
    "alias": "Whisper large-v3-turbo Q5_0 (547 MB, dictation, CPU only)",
    "repo": "ggerganov/whisper.cpp",
    "revision": "5359861c739e955e79d9a303bcbc70fb988958b1",
    "download_dir": "Speech",
    "download_transport": "range",
    "optional_download": True,
    "assets": [
        {"path": "ggml-large-v3-turbo-q5_0.bin", "size": 574041195,
         "sha256": "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"},
    ],
}

# Voice activity detection. Not optional: without it, silence and faint hiss are
# both transcribed as an invented Czech subtitle credit.
SPEECH_SILERO_VAD = {
    "alias": "Silero VAD v5.1.2 (speech detection for dictation)",
    "repo": "ggml-org/whisper-vad",
    "revision": "9ffd54a1e1ee413ddf265af9913beaf518d1639b",
    # Its own directory: the download receipt is per directory, so two specs
    # sharing one would each report the other's as unverified.
    "download_dir": "Speech/vad",
    "download_transport": "range",
    "optional_download": True,
    "assets": [
        {"path": "ggml-silero-v5.1.2.bin", "size": 885098,
         "sha256": "29940d98d42b91fbd05ce489f3ecf7c72f0a42f027e4875919a28fb4c04ea2cf"},
    ],
}

# CPU-only embedding model for built-in associative memory and semantic search.
# Served by a dedicated llama-server sidecar with -dev none; never touches the GPU.
EMBEDDINGS_BGE_M3 = {
    "alias": "bge-m3 Q8_0 embedding model (635 MB, built-in memory & semantic search, CPU only)",
    "repo": "gpustack/bge-m3-GGUF",
    "revision": "2d48f1737679ad900d5c26c5aad5410e9c70fdca",
    "download_dir": "Embeddings",
    "download_transport": "range",
    "optional_download": False,
    "assets": [
        {"path": "bge-m3-Q8_0.gguf", "size": 634553760,
         "sha256": "950f4a8e5e19477a6d3c26d2f162233c20002c601f75e4b002e3239997821167"},
    ],
}
