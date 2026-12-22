"""Pinned optional model specifications, reusable by setup and isolated validation."""

# Qwen3.8-Flash-Next on the Strata engine (docs/design/2026-10-05-strata-backend.md).
# Strata has no K-quant expert kernels, so it needs ISTA-DASLab's GSQ-RCO files
# instead of Unsloth's. It replaced the llama.cpp entry once it was qualified
# (owner, 2026-10-07). Paths are relative to paths.strata_data_dir,
# laid out as Strata's own data folder (models/, packs/, mtp/), so a folder that
# Strata's setup prepared can be used as it is.
#
# The engine is an implementation detail: names and labels describe the model
# and its weights only, so switching to it looks like switching any other model.
FLASH_NEXT_STRATA = {
    "backend": "strata",
    "alias": "Qwen3.8-Flash-Next IQ3_S (85 GB, text and vision)",
    "status_label": "Qwen 3.8 Flash-Next · IQ3_S",
    "family": "qwen4exp",
    "repo": "ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF",
    "revision": "ed59f92082b1e93c0e96d60a8b11aab089b52f09",
    "download_dir": "models",
    "download_transport": "range",
    "file": "models/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00001-of-00002.gguf",
    "mmproj": "models/mmproj-Qwen3.8-Flash-Next-BF16.gguf",
    "assets": [
        {"path": "IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00001-of-00002.gguf", "size": 54817524224,
         "sha256": "4c1eb2ceb4915e1192f4f386021897bde56a97f40a0bb78bb86465e0f7d2aca3"},
        {"path": "IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00002-of-00002.gguf", "size": 28800138432,
         "sha256": "316b46f3a2dbd68c900f43136ab9449f9dcc3725dfd8c794847c204bc161e113"},
        {"path": "mmproj-Qwen3.8-Flash-Next-BF16.gguf", "size": 907543008,
         "sha256": "b1a82259702816a5330d7bd7607cd9676b11780e79ff7348c21103ff3ce49bd0"},
    ],
    "optional_download": True,
    "vision": True,
    # Every expert stays in RAM; the GPU holds the dense weights and an expert cache.
    "uses_system_ram": True,
    # Strata reads an image in at most 1,024 tokens by default; the calibration
    # from each answer's usage corrects the estimate per conversation.
    "image_tokens": 1024,
    "read_timeout": 1800,
    "sampling": {
        "thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
    },
    "strata": {
        "version": "0.2.17",
        "model_name": "qwen3.8-flash-next-iq3_s",
        # The n-gram (PLE) table, read lazily from the SSD.
        "ple_gguf": "models/IQ3_S/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-00002-of-00002.gguf",
        "pack": "packs/iq3_s",
        "mtp": "mtp/rt",
        "dflash2": "dflash2/qwen3.8-flash-next-dflash2.strata1.q4_0-selq4.pack",
        "draft_vocab": "data/draft_vocab.bin",
        "dflash2_spec": 6,
        "dflash2_conf": 0.5,
        "expert_profile": "data/expert-profile.bin",   # relative to paths.strata_dir
        "kv": "int8",
        "spec": 4,
        "spec_min_p": 0.5,
        "vision": "gpu",
        "vision_max_tokens": 1024,
        "vram_reserve_mib": 700,
        "resident_experts": False,
        # A per-request effort change then keeps the cached prompt.
        "effort_position": "end",
    },
}

# The same model with IQ2_XS experts: 2-3x faster than IQ3_S on 48 and 32 GB of
# RAM, at a cost in weight quality the user takes on knowingly (owner,
# 2026-10-07; docs/design/strata-qualification-2026-10-07.md). The second shard
# and the projector are IQ3_S's files: a download links them instead of fetching
# them again, and its own receipt keeps the two entries from unverifying each other.
FLASH_NEXT_STRATA_IQ2 = {
    **FLASH_NEXT_STRATA,
    "alias": "Qwen3.8-Flash-Next IQ2_XS (69 GB, text and vision, faster on smaller PCs)",
    "status_label": "Qwen 3.8 Flash-Next · IQ2_XS",
    "receipt": ".marvin-verified-iq2_xs.json",
    "file": "models/IQ2_XS/Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00001-of-00002.gguf",
    "assets": [
        {"path": "IQ2_XS/Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00001-of-00002.gguf", "size": 39225954592,
         "sha256": "92cee27ae5bbadcd732416a0f7a7f0acc092399dbbe8f5a5efa707c2ec0a49d7"},
        {"path": "IQ2_XS/Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00002-of-00002.gguf", "size": 28800138432,
         "sha256": "316b46f3a2dbd68c900f43136ab9449f9dcc3725dfd8c794847c204bc161e113"},
        {"path": "mmproj-Qwen3.8-Flash-Next-BF16.gguf", "size": 907543008,
         "sha256": "b1a82259702816a5330d7bd7607cd9676b11780e79ff7348c21103ff3ce49bd0"},
    ],
    "strata": {
        **FLASH_NEXT_STRATA["strata"],
        "model_name": "qwen3.8-flash-next-iq2_xs",
        "ple_gguf": "models/IQ2_XS/Qwen3.8-Flash-Next-GSQ-RCO-IQ2_XS-00002-of-00002.gguf",
        "pack": "packs/iq2_xs",
    },
}

# Blackwell-accelerated (RTX 50-series, sm_120+) models on the Infernix engine.
# Measured on 2026-11-22 (docs/design/2026-11-22-inference-engine-evaluation.md):
# - Qwen3.8-27B NVFP4-QAD: 184-448 tok/s decode, 5,087 tok/s prefill, 6.6 s load, 8.6 GiB RAM.
# - Qwen3.8-Flash-Next IQ3_S + DFlash2: 197-282 tok/s decode, 7,288 tok/s prefill, 6.9 GiB free RAM.
# Both entries stay optional and visibly disabled on non-Blackwell GPUs so every user sees
# what Marvin offers while older GPUs keep full llama.cpp and Strata support.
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

# Companion DFlash2 drafter for Flash-Next on Infernix; downloaded automatically during model preparation.
FLASH_NEXT_INFERNIX_DFLASH2 = {
    "alias": "Qwen3.8-Flash-Next DFlash2 drafter (776 MB, Infernix)",
    "repo": "Wallawalla47/Qwen3.8-Flash-Next-DFlash2-Infernix",
    "revision": "9f450f303e07e087a8db1d56718e8f0e591701ba",
    "download_dir": "flash-next-dflash2",
    "download_transport": "range",
    "optional_download": True,
    "assets": [
        {"path": "Qwen3.8-Flash-Next-DFlash2-Infernix.infernix", "size": 776075776,
         "sha256": "8325b68b3790811754bc6a5f803c2f27b5daa868eb295efaa04ba88cc923d704"},
    ],
}

FLASH_NEXT_INFERNIX = {
    "backend": "infernix",
    "requires_gpu": "blackwell",
    "alias": "Qwen3.8-Flash-Next IQ3_S · Infernix (85.9 GB, Blackwell RTX 50-series)",
    "status_label": "Qwen 3.8 Flash-Next · IQ3_S (Infernix)",
    "family": "qwen4exp",
    "repo": "Wallawalla47/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-Infernix",
    "revision": "7552fca2c143b80fd3a8e34508baf9243162b681",
    "download_dir": "flash-next-iq3_s",
    "download_transport": "range",
    "file": "flash-next-iq3_s/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-Infernix-00001-of-00002.infernix",
    "assets": [
        {"path": "Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-Infernix-00001-of-00002.infernix", "size": 32000000000,
         "sha256": "98b1861995e1136d16b6221c6382b91a50c0386d0ec03a9dae02b06cdbc218f7"},
        {"path": "Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-Infernix-00002-of-00002.infernix", "size": 24755219968,
         "sha256": "ae501d462740f9aefb537fcdc3b8997346971796eab645534f6dfcb5302b9850"},
        {"path": "Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-Infernix.ngram", "size": 29127258112,
         "sha256": "5b0de8e2f86e391b60340a66ebe883cce527d231541b18e149847da8c8f04ccb"},
    ],
    "optional_download": True,
    "vision": True,
    "uses_system_ram": True,
    "image_tokens": 1024,
    "read_timeout": 1800,
    "sampling": {
        "thinking": {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 0.0},
        "non_thinking": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5},
    },
    "infernix": {
        "model_id": "local-model",
        "ngram_volume": "flash-next-iq3_s/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S-Infernix.ngram",
        "draft_model": "flash-next-dflash2/Qwen3.8-Flash-Next-DFlash2-Infernix.infernix",
        "draft_catalog": "FLASH_NEXT_INFERNIX_DFLASH2",
        "chat_template": "chat_templates/qwen3_8.jinja",
        "spec": "dflash2",
        "draft_tokens": "auto",
        "lm_head_draft": True,
        "expert_ram_layout": "exclusive",
        "host_context_mib": 2048,
        "kv_dtype": "int8",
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
