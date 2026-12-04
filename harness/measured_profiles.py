"""Owner-approved profiles from the 2026-09-15 qualification (see docs/design).

GPU classes describe the menu, while min_vram_gb records measured model allocation.
The latter excludes desktop usage and is not an invented capacity reservation.
Smaller-card placements were measured on a 5090, not on physical 16/24 GB cards.

Speculative ("MTP") variants reuse the 2026-09-15 plain measurements plus the
draft-model allocation measured on 2026-09-17; see docs/design/mtp-profiles.md.
"""
from __future__ import annotations

import copy

MEASUREMENT_ID = "profile-remeasurement-2026-09-15"
MTP_MEASUREMENT_ID = "mtp-speculative-2026-09-17"


SHORT = {"q8_0": "Q8", "f16": "F16", "q5_1": "Q5", "q4_0": "Q4"}


def profile(context, gpu_class, measured, *, precision="q8_0", value_precision=None,
            cpu_layers=0, cpu_vision=False, speculative=False, gpu_vision=False,
            min_ram_gb=None, measurement=None):
    """One approved placement. `measured` is what it really allocated on a GPU.

    Keys and values are separate because they do not tolerate quantisation
    equally: values take it far better, so a q8_0 key with a q4_0 value is a real
    middle step rather than a compromise in name only."""
    args = ["--fit", "off"]
    if cpu_layers:
        args += ["--n-cpu-moe", str(cpu_layers)]
    if cpu_vision:
        args += ["--no-mmproj-offload"]
    values = value_precision or precision
    label = SHORT.get(precision, precision)
    if values != precision:
        label += "/" + SHORT.get(values, values)
        label += " cache"
    label += f" · {context}k"
    if gpu_vision:
        # Worth saying only where the alternative is the processor, which is the
        # case on a 16 GB card and nowhere else.
        label += " · vision on GPU"
    if speculative:
        label += " · MTP"
    spec = {"cache_type": precision, "ctx_size": context * 1024,
            "gpu_class": gpu_class, "min_vram_gb": measured,
            "label": label, "server_args": args,
            "measurement_id": (measurement or
                               (MTP_MEASUREMENT_ID if speculative else MEASUREMENT_ID))}
    if values != precision:
        spec["value_cache_type"] = values
    if speculative:
        # The draft model is resolved and verified by servermgmt at launch time;
        # it is deliberately not part of server_args so recovery can toggle it.
        spec["speculative"] = "mtp"
    if min_ram_gb:
        spec["min_ram_gb"] = min_ram_gb
    return spec


SMALL_CARD_MEASUREMENT = "profiles-16gb-2026-09-19"
PROFILES_12GB_MEASUREMENT = "profiles-12gb-2026-11-22"
INFERNIX_MEASUREMENT_ID = "infernix-profiles-2026-11-22"
BONSAI25_MEASUREMENT = "bonsai25-profiles-2026-11-27"
QWEN4_35B_MEASUREMENT = "qwen4-35b-profiles-2026-12-04"

# Strata (docs/design/2026-10-05-strata-backend.md), approved by the owner on
# 2026-10-07 from docs/design/strata-qualification-2026-10-07.md.
STRATA_MEASUREMENT_ID = "strata-qualification-2026-10-07"


INFERNIX_SHORT = {"int8": "Q8", "nvfp4": "NVFP4", "fp8": "FP8", "bf16": "BF16"}


def infernix_profile(context, gpu_class, measured, *, kv_dtype="int8", kv_capacity="exact",
                     measurement=INFERNIX_MEASUREMENT_ID):
    """One measured Infernix placement for a Blackwell GPU class.

    `kv_capacity="exact"` passes `--kv-capacity <ctx>` so recovery steps genuinely
    shrink VRAM allocation; `"auto"` lets Infernix fill remaining VRAM with its
    expert cache (Flash-Next) or prefix block cache (48/96 GB cards).
    """
    prefix = INFERNIX_SHORT.get(kv_dtype, kv_dtype)
    return {
        "cache_type": kv_dtype,
        "ctx_size": context * 1024,
        "gpu_class": gpu_class,
        "min_vram_gb": measured,
        "label": f"{prefix} · {context}k",
        "measurement_id": measurement,
        "kv_capacity": kv_capacity,
    }


AUTO_CACHE_VRAM_RESERVE_MIB = 1100


def strata_profile(context, gpu_class, ram_class, measured, *, mode="normal", kv_resident=False,
                   expert_cache=None, measurement=STRATA_MEASUREMENT_ID):
    """One Strata placement: int8 KV with drafter, for one GPU class and one RAM class.

    Modes: "normal" keeps every expert in RAM; "resident" page-locks the experts
    the GPU does not hold, as far as the free RAM allows, and reads the rest from
    the GGUF files in place. `kv_resident` keeps the whole KV cache in RAM, which
    leaves a 12-16 GB card more room for experts. `expert_cache` fixes the GPU's
    expert cache (a byte budget in largest-expert units) at what was measured to
    fit the class; without it the engine fills the free VRAM.

    The label reads like any other 8-bit cache profile in the picker (owner's
    choice, 2026-10-06); cache_type keeps the engine's own name."""
    engine_args = ["--resident-experts"] if mode == "resident" else []
    if kv_resident:
        engine_args += ["--kv-resident", "32768"]
    spec = {"cache_type": "int8", "ctx_size": context * 1024, "gpu_class": gpu_class, "ram_class": ram_class,
            "min_vram_gb": measured, "label": f"Q8 · {context}k", "measurement_id": measurement,
            "engine_args": engine_args}
    if expert_cache:
        spec["expert_cache"] = expert_cache
    else:
        # The engine fills the free VRAM; at 256k with images it left 136 MiB on the
        # owner's desktop and asked for this reserve itself, so that a program taking
        # some VRAM does not push the model's allocations into system RAM (2026-10-08).
        spec["vram_reserve_mib"] = AUTO_CACHE_VRAM_RESERVE_MIB
    return spec


def strata_menu(rows):
    """Profiles from (RAM class, GPU class, mode, KV in RAM, ((context, measured GiB, cache), ...)) rows."""
    menu = {}
    for ram, gpu, mode, kv_resident, contexts in rows:
        measurement = PROFILES_12GB_MEASUREMENT if gpu == 12 else STRATA_MEASUREMENT_ID
        for context, measured, cache in contexts:
            menu[f"int8_{context}k_r{ram}g{gpu}"] = strata_profile(
                context, gpu, ram, measured, mode=mode, kv_resident=kv_resident,
                expert_cache=cache, measurement=measurement)
    return menu

PROFILES = {
    # The smallest quant. Covers 12 GB cards (all layers on GPU with CPU vision)
    # and on 16 GB cards buys either twice the context or GPU vision.
    "q2": {
        "q8_0_32k_g12": profile(32, 12, 10.546, cpu_vision=True,
                                measurement=PROFILES_12GB_MEASUREMENT),
        "q8_0_16k_g12": profile(16, 12, 9.975, cpu_vision=True,
                                measurement=PROFILES_12GB_MEASUREMENT),
        "q8_0v4_48k_g12": profile(48, 12, 10.818, value_precision="q4_0", cpu_vision=True,
                                  measurement=PROFILES_12GB_MEASUREMENT),
        "q4_0_64k_g12": profile(64, 12, 10.791, precision="q4_0", cpu_vision=True,
                                measurement=PROFILES_12GB_MEASUREMENT),
        "q4_0_32k_g12": profile(32, 12, 10.086, precision="q4_0", cpu_vision=True,
                                measurement=PROFILES_12GB_MEASUREMENT),
        "q8_0_96k_vision": profile(96, 16, 14.19, gpu_vision=True,
                                   measurement=SMALL_CARD_MEASUREMENT),
        "q8_0_64k_vision": profile(64, 16, 12.96, gpu_vision=True,
                                   measurement=SMALL_CARD_MEASUREMENT),
        "q8_0_128k": profile(128, 16, 14.31, cpu_vision=True,
                             measurement=SMALL_CARD_MEASUREMENT),
        "q4_0_192k": profile(192, 16, 13.73, precision="q4_0", cpu_vision=True,
                             measurement=SMALL_CARD_MEASUREMENT),
        # On a large card the weights are small and the context fills it instead:
        # 256k with the projector on the GPU, at 97 tokens a second against 62 for
        # Q5. 384k and 512k were measured to fit and are deliberately not offered,
        # because no Qwen profile here has been approved beyond 256k.
        "q8_0_256k": profile(256, 32, 20.27, gpu_vision=True,
                             measurement=SMALL_CARD_MEASUREMENT),
    },
    # PrismML Ternary Bonsai 2.5 27B (Q2_0, 7.67 GB + 0.93 GB BF16 vision):
    # leaves ~1.7-2.4 GiB more VRAM than Qwen3.8 Q2_K_XL -> 2x context on 12 GB cards
    # and full 256k Q4 on 16 GB cards; measured 2026-11-27 on stock llama.cpp b12359.
    "bonsai25": {
        "q8_0_64k_g12": profile(64, 12, 10.099, cpu_vision=True,
                                measurement=BONSAI25_MEASUREMENT),
        "q8_0_32k_g12": profile(32, 12, 8.854, cpu_vision=True,
                                measurement=BONSAI25_MEASUREMENT),
        "q4_0_128k_g12": profile(128, 12, 10.531, precision="q4_0", cpu_vision=True,
                                 measurement=BONSAI25_MEASUREMENT),
        "q4_0_64k_g12": profile(64, 12, 9.087, precision="q4_0", cpu_vision=True,
                                measurement=BONSAI25_MEASUREMENT),
        "q8_0_160k": profile(160, 16, 13.746, cpu_vision=True,
                             measurement=BONSAI25_MEASUREMENT),
        "q8_0_128k_vision": profile(128, 16, 13.657, gpu_vision=True,
                                    measurement=BONSAI25_MEASUREMENT),
        "q8_0_96k_vision": profile(96, 16, 12.428, gpu_vision=True,
                                   measurement=BONSAI25_MEASUREMENT),
        "q4_0_256k": profile(256, 16, 13.405, precision="q4_0", cpu_vision=True,
                             measurement=BONSAI25_MEASUREMENT),
        "q4_0_192k": profile(192, 16, 11.959, precision="q4_0", cpu_vision=True,
                             measurement=BONSAI25_MEASUREMENT),
        "q8_0_256k_g24": profile(256, 24, 18.502,
                                 measurement=BONSAI25_MEASUREMENT),
        "q8_0_192k_g24": profile(192, 24, 16.087,
                                 measurement=BONSAI25_MEASUREMENT),
        "q8_0_256k": profile(256, 32, 18.502,
                             measurement=BONSAI25_MEASUREMENT),
    },
    "q3": {
        "q8_0_64k": profile(64, 16, 13.617, cpu_vision=True),
        "q8_0": profile(48, 16, 13.008, cpu_vision=True),
        "q8_0v4_96k": profile(96, 16, 14.08, value_precision="q4_0", cpu_vision=True,
                              measurement=SMALL_CARD_MEASUREMENT),
        "q4_0_128k": profile(128, 16, 14.05, precision="q4_0", cpu_vision=True,
                             measurement=SMALL_CARD_MEASUREMENT),
        "q8_0_128k": profile(128, 24, 17.162),
        "q8_0_96k": profile(96, 24, 16.147),
    },
    "q4": {
        "q8_0": profile(256, 32, 26.137),
        "q8_0_mtp": profile(256, 32, 28.982, speculative=True),
        "q8_0_192k": profile(192, 32, 23.502),
        "q8_0_192k_mtp": profile(192, 32, 26.033, speculative=True),
        "f16": profile(128, 32, 24.371, precision="f16"),
        "f16_96k": profile(96, 32, 22.363, precision="f16"),
        "q8_0_compact": profile(96, 24, 19.925),
        "q8_0_compact_mtp": profile(96, 24, 21.901, speculative=True),
        "q8_0_64k": profile(64, 24, 18.858),
        "q8_0_64k_mtp": profile(64, 24, 20.750, speculative=True),
    },
    "q5": {
        "q8_0": profile(192, 32, 26.580),
        "q8_0_mtp": profile(192, 32, 29.126, speculative=True),
        "q8_0_128k": profile(128, 32, 24.189),
        "q8_0_128k_mtp": profile(128, 32, 26.317, speculative=True),
        "f16_128k": profile(128, 32, 27.654, precision="f16"),
        "f16": profile(96, 32, 25.441, precision="f16"),
        "q8_0_96k": profile(96, 24, 21.923, cpu_vision=True),
        "q8_0_compact": profile(64, 24, 20.723, cpu_vision=True),
    },
    # Qwen4-35B-A3B UD-IQ4_XS (Unsloth Dynamic 2.0, embedded MTP, mmap Engram on CPU).
    # Measured 2026-12-04 on llama.cpp b12974 (docs/design/measurements/2026-12-04-qwen4-35b-phase0.json).
    # Full VRAM on 32 GB (and up to 128k on 24 GB); --n-cpu-moe outperforms -cmoe/--moe-cache-mib
    # by 1.5-2.7x on prefill across 12-24 GB cards. Embedded MTP is offered only on full-VRAM
    # placements because draft verification stalls when routed through CPU MoE layers.
    "qwen4_iq4": {
        "q8_0": profile(256, 32, 24.769, measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_mtp": profile(256, 32, 26.153, speculative=True, measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_192k": profile(192, 32, 23.220, measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_192k_mtp": profile(192, 32, 24.877, speculative=True, measurement=QWEN4_35B_MEASUREMENT),
        "f16_128k": profile(128, 32, 23.217, precision="f16", measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_256k_g24": profile(256, 24, 22.037, cpu_layers=6, min_ram_gb=32,
                                 measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_128k_g24": profile(128, 24, 21.120, cpu_vision=True,
                                 measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_64k_vision_g24": profile(64, 24, 20.973, gpu_vision=True,
                                       measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_128k_g16": profile(128, 16, 13.810, cpu_layers=18, cpu_vision=True, min_ram_gb=32,
                                 measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_64k_g16": profile(64, 16, 12.745, cpu_layers=18, cpu_vision=True, min_ram_gb=32,
                                measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_128k_g12": profile(128, 12, 9.816, cpu_layers=28, cpu_vision=True, min_ram_gb=32,
                                 measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_64k_g12": profile(64, 12, 9.443, cpu_layers=26, cpu_vision=True, min_ram_gb=32,
                                measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_32k_g12": profile(32, 12, 9.008, cpu_layers=26, cpu_vision=True, min_ram_gb=32,
                                measurement=QWEN4_35B_MEASUREMENT),
    },
    # Qwen4-35B-A3B UD-Q5_K_M (highest-quality 32 GB+ model, 192k full VRAM + GPU vision at
    # 160-163 tok/s, or 256k with 4 CPU MoE layers at 28.15 GiB / 128 tok/s).
    "qwen4_q5": {
        "q8_0": profile(192, 32, 29.200, measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_256k": profile(256, 32, 28.146, cpu_layers=4, min_ram_gb=32,
                             measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_128k": profile(128, 32, 28.204, measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_128k_mtp": profile(128, 32, 29.819, speculative=True, measurement=QWEN4_35B_MEASUREMENT),
        "q8_0_64k": profile(64, 32, 27.105, measurement=QWEN4_35B_MEASUREMENT),
    },
    # Measured server VRAM and the cache budgets of the 2026-10-07 record (16-32 GB)
    # and the 2026-11-22 record (12 GB). Below 64 GB of RAM the resident mode won
    # everywhere; with 64 GB a 12-16 GB card keeps the KV cache in RAM.
    "flash_next_strata": strata_menu(STRATA_IQ3_ROWS := [
        (64, 32, "normal", False, ((256, 30.535, None), (128, 30.56, None))),
        (64, 24, "normal", False, ((256, 21.943, 4110), (128, 21.945, 4882))),
        (64, 16, "normal", True, ((256, 14.344, 2240), (128, 14.345, 2330))),
        (64, 12, "normal", True, ((256, 8.919, 900), (128, 8.84, 950))),
        (48, 32, "resident", False, ((256, 30.468, None), (128, 30.346, None))),
        (48, 24, "resident", False, ((256, 21.941, 4118), (128, 21.942, 4890))),
        # 128k with its own larger cache ran out of memory on the long input; this
        # is the 256k placement with a smaller KV, as recovery from 256k runs it.
        (48, 16, "resident", False, ((256, 14.349, 1054), (128, 14.349, 1054))),
        (48, 12, "resident", False, ((128, 8.895, 500), (64, 8.844, 850))),
        (32, 32, "resident", False, ((256, 30.469, None), (128, 30.401, None))),
        (32, 24, "resident", False, ((256, 21.94, 4129), (128, 21.941, 4901))),
        (32, 16, "resident", False, ((256, 14.345, 1065), (128, 14.344, 1837))),
        (32, 12, "resident", False, ((128, 8.895, 500), (64, 8.844, 850))),
    ]),
    "flash_next_strata_iq2": strata_menu(STRATA_IQ2_ROWS := [
        (64, 32, "normal", False, ((256, 30.081, None), (128, 30.518, None))),
        (64, 24, "normal", False, ((256, 21.95, 7921), (128, 21.95, 9282))),
        (64, 16, "normal", True, ((256, 14.349, 4619), (128, 14.35, 4780))),
        (64, 12, "normal", True, ((256, 8.26, 1800), (128, 8.26, 1800))),
        # The 48 GB / 256k run lost its server's VRAM counter; the placement is the
        # 64 GB one, which RAM does not change.
        (48, 32, "normal", False, ((256, 30.081, None), (128, 30.411, None))),
        (48, 24, "normal", False, ((256, 21.95, 7921), (128, 21.95, 9282))),
        (48, 16, "normal", False, ((256, 14.348, 2517), (128, 14.348, 3878))),
        (48, 12, "resident", False, ((128, 8.076, 1000), (64, 8.034, 1600))),
        (32, 32, "resident", False, ((256, 30.332, None), (128, 30.342, None))),
        (32, 24, "resident", False, ((256, 21.952, 7940), (128, 21.946, 9300))),
        (32, 16, "resident", False, ((256, 14.349, 2535), (128, 14.349, 3896))),
        (32, 12, "resident", False, ((128, 8.076, 1000), (64, 8.034, 1600))),
    ]),
    # Blackwell-only Infernix profiles sized with infernix-serve --plan and validated
    # live on RTX 5090 (docs/design/2026-11-22-inference-engine-evaluation.md).
    "qwen27b_infernix": {
        "int8_256k": infernix_profile(256, 32, 27.638),
        "int8_192k": infernix_profile(192, 32, 25.575),
        "int8_128k": infernix_profile(128, 32, 23.513),
        "int8_64k_g24": infernix_profile(64, 24, 21.450),
        "nvfp4_128k_g24": infernix_profile(128, 24, 21.638, kv_dtype="nvfp4"),
        "nvfp4_64k_g24": infernix_profile(64, 24, 20.513, kv_dtype="nvfp4"),
    },
    # Flash-Next on Infernix adapts its VRAM expert cache to DXGI free budget and
    # dynamically balances RAM vs SSD expert tiers (--expert-ram-layout exclusive).
    "flash_next_infernix": {
        "int8_256k_g32": infernix_profile(256, 32, 28.767, kv_capacity="auto"),
        "int8_128k_g32": infernix_profile(128, 32, 28.768, kv_capacity="auto"),
        "int8_256k_g24": infernix_profile(256, 24, 20.766, kv_capacity="auto"),
        "int8_128k_g24": infernix_profile(128, 24, 20.768, kv_capacity="auto"),
        "int8_256k_g16": infernix_profile(256, 16, 12.768, kv_capacity="auto"),
        "int8_128k_g16": infernix_profile(128, 16, 12.768, kv_capacity="auto"),
        "int8_256k_g12": infernix_profile(256, 12, 8.767, kv_capacity="auto"),
        "int8_128k_g12": infernix_profile(128, 12, 8.767, kv_capacity="auto"),
    },
}


# Cards of 48 and 96 GB (owner, 2026-10-08). Not measured: the owner's PC has a
# 32 GB card and a larger one cannot be simulated. What fits a 32 GB card keeps its
# measured allocation; the larger placements are estimated from those measurements
# (KV per token at Q8, F16 at about twice that, the MTP draft's measured increment)
# and stop where the menu already stops: 256k for Qwen.
DERIVED_MEASUREMENT_ID = "derived-larger-cards-2026-10-08"
LARGER_CARDS = (48, 96)


def larger_card_profiles(gpu):
    def derived(context, measured, **kwargs):
        return profile(context, gpu, measured, measurement=DERIVED_MEASUREMENT_ID, **kwargs)

    menu = {
        "q2": {"q8_0_256k": derived(256, 20.27, gpu_vision=True)},
        "bonsai25": {"q8_0_256k": derived(256, 18.502)},
        "q4": {"q8_0_256k": derived(256, 26.137), "q8_0_256k_mtp": derived(256, 28.982, speculative=True),
               "q8_0_192k": derived(192, 23.502), "q8_0_192k_mtp": derived(192, 26.033, speculative=True),
               "f16_256k": derived(256, 34.3, precision="f16"), "f16_128k": derived(128, 24.371, precision="f16")},
        "q5": {"q8_0_256k": derived(256, 28.97), "q8_0_256k_mtp": derived(256, 31.52, speculative=True),
               "q8_0_192k": derived(192, 26.58), "q8_0_192k_mtp": derived(192, 29.126, speculative=True),
               "f16_256k": derived(256, 36.65, precision="f16"), "f16_128k": derived(128, 27.654, precision="f16")},
        "qwen4_iq4": {"q8_0_256k": derived(256, 24.769), "q8_0_256k_mtp": derived(256, 26.153, speculative=True),
                      "q8_0_192k": derived(192, 23.220), "q8_0_192k_mtp": derived(192, 24.877, speculative=True),
                      "f16_256k": derived(256, 29.4, precision="f16"), "f16_128k": derived(128, 23.217, precision="f16")},
        "qwen4_q5": {"q8_0_256k": derived(256, 29.830), "q8_0_256k_mtp": derived(256, 31.45, speculative=True),
                     "q8_0_192k": derived(192, 29.200), "q8_0_192k_mtp": derived(192, 30.82, speculative=True),
                     "f16_256k": derived(256, 35.1, precision="f16"), "f16_128k": derived(128, 31.1, precision="f16")},
    }
    return {model: {f"{name}_g{gpu}": spec for name, spec in profiles.items()} for model, profiles in menu.items()}


def larger_card_strata(rows_32):
    """Flash-Next on 48 and 96 GB cards: the 32 GB placements, whose expert cache fills the larger card."""
    rows = [(ram, gpu, mode, kv, contexts) for gpu in LARGER_CARDS
            for ram, cls, mode, kv, contexts in rows_32 if cls == 32]
    menu = strata_menu(rows)
    for spec in menu.values():
        spec["measurement_id"] = DERIVED_MEASUREMENT_ID
    return menu


for _gpu in LARGER_CARDS:
    for _model, _profiles in larger_card_profiles(_gpu).items():
        PROFILES[_model].update(_profiles)
    PROFILES["qwen27b_infernix"].update({
        f"int8_256k_g{_gpu}": infernix_profile(256, _gpu, 27.638, kv_capacity="auto", measurement=DERIVED_MEASUREMENT_ID),
        f"int8_192k_g{_gpu}": infernix_profile(192, _gpu, 25.575, kv_capacity="auto", measurement=DERIVED_MEASUREMENT_ID),
        f"int8_128k_g{_gpu}": infernix_profile(128, _gpu, 23.513, kv_capacity="auto", measurement=DERIVED_MEASUREMENT_ID),
    })
    PROFILES["flash_next_infernix"].update({
        f"int8_256k_g{_gpu}": infernix_profile(256, _gpu, 28.767, kv_capacity="auto", measurement=DERIVED_MEASUREMENT_ID),
        f"int8_128k_g{_gpu}": infernix_profile(128, _gpu, 28.768, kv_capacity="auto", measurement=DERIVED_MEASUREMENT_ID),
    })
PROFILES["flash_next_strata"].update(larger_card_strata(STRATA_IQ3_ROWS))
PROFILES["flash_next_strata_iq2"].update(larger_card_strata(STRATA_IQ2_ROWS))


def install_profiles(models):
    for key, profiles in PROFILES.items():
        models[key]["kv_cache_profiles"] = copy.deepcopy(profiles)
        models[key]["kv_cache"] = next(iter(profiles))
        models[key]["ctx_size"] = next(iter(profiles.values()))["ctx_size"]


def gpu_class(capacity):
    # Reported usable capacity is slightly below the card's nominal size; a 64 or
    # 72 GB card uses the 48 GB profiles.
    if capacity >= 90:
        return 96
    if capacity >= 44:
        return 48
    return 32 if capacity >= 31 else 24 if capacity >= 23 else 16 if capacity >= 15 else 12 if capacity >= 11 else 0


def ram_class(installed_gib):
    """The RAM class of the installed memory; Windows reports a little less than the modules' size.
    More than 64 GB uses the 64 GB profiles."""
    return 64 if installed_gib >= 60 else 48 if installed_gib >= 44 else 32 if installed_gib >= 30 else 0


def placement(cfg, key=None):
    key = key or cfg.model_key()
    override = cfg.data.get("_recovery_placement", {})
    if override.get("model") == key:
        return copy.deepcopy(override)
    values = cfg.kv_cache_profiles(key).get(cfg.kv_cache_mode(key), {})
    result = {"model": key, "server_args": list(values.get("server_args", []))}
    active = cfg.data.get("_active_placement", {})
    if active.get("model") == key:
        result = copy.deepcopy(active)
    return result


def freeze_placement(cfg, key=None):
    """Recovery changes cache length only, even when the next preset offloads less."""
    cfg.data["_recovery_placement"] = placement(cfg, key)
