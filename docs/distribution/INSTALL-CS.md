# Marvin 1.30.0 - instalace pro Windows

Veřejné stažení: **[Full](https://github.com/petrsajner/marvin/releases/latest/download/Marvin-Setup-Full.exe)** · **[Minimal](https://github.com/petrsajner/marvin/releases/latest/download/Marvin-Setup-Minimal.exe)**.
Odkazy míří na nejnovější vydání. Veřejné soubory mají stálé názvy `Marvin-Setup-Full.exe` a `Marvin-Setup-Minimal.exe`; místní a offline balíčky obsahují také číslo verze v názvu.

## Minimal a Full

- `Marvin-Setup-1.30.0-Minimal.exe`: menší instalátor bez přibaleného prostředí. Vyžaduje samostatný 64bitový Python 3.12 s Python Launcherem (`py`); při nastavení sám stáhne balíčky, llama.cpp/CUDA i chybějící vybrané váhy modelů.
- `Marvin-Setup-1.30.0-Full.exe`: obsahuje kompletní prostředí — vlastní Python 3.12, uzamčené balíčky, ověřené `llama.cpp` (`b12974`, CUDA 13.5), balíček jádra Seppia `0.8.2` (`cu134`, sdílí CUDA 13 DLL s `llama.cpp`) pro Qwen4-35B-A3B, balíček jádra Infernix `2026.12.29.1` pro karty RTX řady 50 i offline WebView2. Systémový Python není potřeba. Mimo EXE jsou jen váhy modelů, které se stahují jen pokud nejsou na disku.
- `Marvin-Offline-Backup-1.30.0`: úplná místní sada s Full instalátorem, všemi přibalenými modely (Qwen4-35B-A3B UD-IQ4_XS a UD-Q5_K_M + BF16 vision + DFlash2, Qwen3.8-27B Q2/IQ3/Q4/Q5 + MTP, Bonsai 2.5 27B Ternary Q2_0 + BF16 vision, Qwen3.8-27B NVFP4 a Mistral 5 Nano 95B-A7B na Infernixu, diktování a vestavěná asociativní paměť / sémantické hledání `bge-m3`), všemi enginy (včetně Seppie `0.8.2` a Infernixu `2026.12.29.1`), snapshotem závislostí a manifestem SHA-256 — instaluje se kompletně bez internetu.

Obě varianty vyžadují podporované 64bitové Windows a ovladač NVIDIA nainstalovaný uživatelem (580 a novější pro Seppii a Infernix; RTX řady 30 a novější pro Seppii). WebView2 pro desktopové okno instalátor rozpozná a připraví automaticky. Minimal jej v případě potřeby stáhne; Full obsahuje celý runtime i pro instalaci bez internetu. Microsoft Edge je nadále potřeba pro volitelné prohlížečové nástroje. Samostatný CUDA Toolkit ani Node.js nejsou potřeba.

## Postup

1. Pouze pro Minimal nainstalujte Python 3.12 a zapněte Add Python to PATH. Pro Full tento krok přeskočte.
2. Spusťte vybraný instalátor, vyberte jazyk, adresář a modely podle paměti GPU (minimum 12 GB VRAM).
3. Full vytvoří nové izolované `.venv` z přibaleného Pythonu. Neregistruje Python a nemění systémový PATH. První příprava může chvíli trvat.
4. Ponechte zapnuté stažení modelů a dokončete nastavení. Již stažené modely na disku se zachovají a pouze ověří.
5. Spusťte Marvin z plochy nebo nabídky Start. Model se načte automaticky.

Při aktualizaci použijte stávající adresář aplikace a nejprve ukončete běžící úlohy i Marvin. Chaty, projekty, paměť, skilly a modely zůstávají zachované. Případná uložená volba odstraněných modelů se automaticky přepne (`flash_next_infernix` → `mistral5_infernix`, `flash_next_strata` → `qwen4_q5`, `flash_next_strata_iq2` → `qwen4_iq4`, Nemotron / Ornith → Qwen3.8-27B). Při změně venv na Full se původní prostředí uchová pod `runtime/environment-history` a nové vznikne čistě z přibalených balíčků.

## Offline Backup

Zachovejte celou offline složku pohromadě a spusťte její Full instalátor přímo vedle `manifest.json`. Průvodce zálohu rozpozná a první příprava obnoví místní soubory přednostně. Není potřeba internet, samostatný Python ani opakované stahování přibalených modelů. Úplná obnova kopíruje všechny modely obsažené v balíčku a vyžaduje přibližně 250 GB prostoru, pokud na cíli ještě nejsou.

Existující instalaci lze propojit se zálohou také přes nabídku Start **Instalace z offline zálohy** nebo přes **Nastavení > Data a zálohy**. Běžné online nastavení používá registrovanou zálohu jako náhradní zdroj. Modely či součásti, které záloha neobsahuje, je nutné získat zvlášť.

## Infernix (RTX řady 50 / Blackwell)

- **Mistral 5 Nano 95B-A7B · Infernix (RTX řady 50 Blackwell, 24/32 GB+ VRAM, 64 GB+ RAM, ovladač 580+):** volitelný v průvodci i v **Nastavení > Model a zařízení**. Stahuje 58,6 GB ve dvou souborech `.infernix` s nativními MXFP4 experty, FP8/BF16 hustými vahami, vestavěnou vision a MTP spekulativním dekódováním (bez samostatného drafteru nebo projektoru). Běží ~265 tok/s na 32 GB (`dense8`, plus volitelný profil `BF16 dense` ze stejných souborů při ~205 tok/s) a ~166–184 tok/s na 24 GB.
- **Qwen 3.8 27B · NVFP4 (Infernix):** 22,2 GB pro 24 GB+ RTX řady 50 s DFlash2 + n-gram spekulativním dekódováním.
- Na starších kartách NVIDIA (RTX 20/30/40) zůstávají položky Infernix v nabídce viditelné jako zašedlé s upozorněním na požadavek Blackwellu, zatímco všechny modely `llama.cpp` a Seppia (`Qwen4-35B-A3B`) fungují normálně.

Výchozím modelem nové instalace zůstává Qwen3.8-27B Q5/Q8/192k (na 24/16/12 GB kartách se automaticky zvolí Q4, IQ3 nebo Q2). Distribuce ani offline instalační sada neobsahují osobní chaty, projekty nebo paměť — ty zálohujte samostatně. Oba aktualizované PDF manuály jsou součástí instalátorů. Ovladač NVIDIA instaluje uživatel.
