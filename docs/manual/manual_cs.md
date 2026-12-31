# 1. Co je Marvin

Marvin je soukromá desktopová aplikace pro Windows, která provozuje lokální jazykové modely jako obecný chat, výzkumného asistenta, partnera pro psaní, coding agenta a operátora počítače. Inference modelu běží na pracovní stanici přes `llama.cpp`; konverzace a projektové soubory zůstávají na lokálním disku.

Aplikace je navržena pro jednoho uživatele a jeden aktivní model. Nepoužívá paralelní modelové agenty. Aktivní model ale může paralelně spouštět nezávislé čtecí nástroje a může ponechat dlouhé příkazy běžet na pozadí.

> POZNÁMKA: Inference modelu je lokální. Když model použije `web_search` nebo `web_fetch`, aplikace provádí běžné internetové požadavky na vyhledávače a veřejné webové stránky. Pokud potřebujete zcela offline relaci, vypněte web v `config.yaml` nebo nepoužívejte výzkumné/webové požadavky.

## Hlavní schopnosti

- Běžná konverzace bez programátorského chování.
- Výzkum z více webových a dokumentových zdrojů se závěrečnou syntézou.
- Psaní a revize scénářů, článků, reportů, treatmentů a dalších dokumentů.
- Lokální vývoj projektů s nástroji pro soubory, Git, shell, testy, obrázky a rollback.
- Ovládání aplikací ve Windows podle screenshotů.
- Trvalé projekty, více chatů v projektu, třívrstvá paměť, připnuté soubory a volitelné skills.
- Anglické a české rozhraní, které lze přepnout bez ztráty aktivního chatu.

## Co model vidí

Výběr projektu dá modelu přístup k danému adresáři prostřednictvím nástrojů. Neznamená to, že se obsah všech souborů vloží do kontextového okna. Model dostane kompaktní mapu projektu a jednotlivé soubory čte podle potřeby. Výjimkou jsou připnuté soubory a tři vrstvy paměti, které jsou záměrně vkládány jako trvalý kontext.

# 2. Požadavky a instalace

## Doporučená pracovní stanice

| Součást | Doporučená konfigurace |
|---|---|
| Operační systém | Windows 11, 64 bitů |
| GPU | NVIDIA RTX 5090 s 32 GB VRAM |
| Ovladač | Aktuální NVIDIA ovladač kompatibilní s přibaleným CUDA buildem |
| Systémová RAM | Dost pro Windows, mapování modelu, projekty a nástroje; komfortní je 64 GB a více |
| Volné místo | Podle vybraných modelů; Mistral 5 Nano potřebuje asi 59 GB, Qwen4-35B-A3B Q5 asi 44 GB |
| Python | Full: vlastní Python 3.12 přibalený. Minimal: 64bitový Python 3.12 instalovaný samostatně |
| Desktopové okno | WebView2 se připraví automaticky; Full obsahuje offline runtime |
| Prohlížečové nástroje | Microsoft Edge, běžně součást Windows 11 |

Jiné NVIDIA karty mohou fungovat, ale dodané kontexty a kvantizace byly nastaveny a ověřeny pro RTX 5090 s 32 GB. Karty s menší VRAM potřebují menší kontext, nižší kvantizaci, méně GPU vrstev nebo CPU offload.

> POZNÁMKA: K dispozici jsou dva instalátory. **Minimal** stahuje balíčky a llama.cpp a vyžaduje samostatně nainstalovaný Python 3.12. **Full** obsahuje vlastní Python 3.12, uzamčené balíčky a llama.cpp/CUDA knihovny. Full vytvoří nové izolované venv místně, neregistruje Python a nemění systémový PATH. Obě varianty stahují modely samostatně; ovladač NVIDIA instaluje uživatel. Offline Backup zůstává samostatným balíčkem.

WebView2 se při instalaci automaticky rozpozná a připraví. Full obsahuje celý runtime; Minimal jej stáhne jen v případě potřeby. Existující kompatibilní runtime se použije beze změny. Pokud je WebView2 později odstraněn, Marvin jej znovu připraví při spuštění. Není potřeba navštěvovat stránky Microsoftu ani jej instalovat samostatně.

## Instalace pomocí Setup.exe

1. Pro soběstačné prostředí aplikace vyberte Full. Pouze pro Minimal nejprve nainstalujte 64bitový Python 3.12 a zapněte **Add Python to PATH**.
2. Spusťte `Marvin-Setup-<verze>.exe`.
3. Zvolte angličtinu nebo češtinu. Výchozí je angličtina.
4. Zvolte, zda chcete ikonu na ploše.
5. Při první instalaci ponechte zvolený setup prostředí a modelů po dokončení instalátoru.
6. Nechte konzolovou instalaci doběhnout. Vytvoří Python virtuální prostředí, nainstaluje závislosti, stáhne `llama.cpp` a nakonfigurované modely.
7. Spusťte **Marvin** z nabídky Start nebo z plochy.

Výchozí instalační adresář je:

```text
%LOCALAPPDATA%\QwenHarness
```

Objem stahování závisí na zvolených modelech. Přerušené stahování lze obnovit opětovným spuštěním **Instalace prostředí a modelů** z nabídky Start. Volitelné modely (Qwen4-35B-A3B, Mistral 5 Nano) se stahují až při výběru v aplikaci nebo v seznamu modelů instalátoru.

## Mistral 5 Nano (Infernix, RTX řady 50)

V nastavení modelu vyberte **Mistral 5 Nano · Infernix** na grafické kartě NVIDIA RTX řady 50 (Blackwell, 24 GB nebo 32 GB+ VRAM) s alespoň 64 GB systémové RAM a ovladačem 580 nebo novějším. Při prvním výběru Marvin připraví jádro `Infernix 2026.12.29.1` a stáhne i ověří dvousouborový artefakt o velikosti 58,6 GB (`Mistral-5-Nano-95B-A7B-Infernix`), který obsahuje nativní MXFP4 experty, FP8/BF16 husté váhy, vestavěný Pixtral vision i MTP spekulativní dekódování. Průběh se zobrazuje živě a přerušené stahování naváže tam, kde skončilo; další starty trvají přibližně 17 sekund.

Ovládání chatu, příloh, obrázků a nástrojů je stejné jako u ostatních modelů a mezi Mistral 5 Nano a jinými modely lze přepínat uprostřed chatu. Mistral 5 Nano je always-reasoning model: volba **Lehké** i **Vypnuto** používá jeho nejnižší úroveň uvažování (`low`), zatímco **Auto** volí `low` v režimech Diskuse/Psaní a `high` ve Výzkumu/Vývoji/Počítači.

## První spuštění

Marvin po spuštění automaticky načte naposledy úspěšně používaný model s jeho profilem KV cache. Platí to i při přímém spuštění webového rozhraní. Neúspěšné přepnutí nepřepíše poslední úspěšnou volbu. Tlačítko startu nebo restartu se okamžitě rozsvítí a během načítání jemně pulzuje. Panel modelu ukazuje fázi, uplynulý čas a využití paměti grafické karty. Stop zůstává během načítání dostupný.

Nahrávání příloh, export, změny nastavení, obnova a další požadavky mají okamžitou odezvu a následné potvrzení nebo chybu. Potvrzení znamená přijetí požadavku; zařazená práce modelu dále běží v přehledu konverzace. Zálohování ukazuje průběžný výpis i dokončení či selhání v sekci Data a zálohy.

Desktopový launcher kontroluje Python prostředí, závislosti, `llama.cpp` a potřebné soubory modelů. Chybějící části spustí instalační workflow. Po dokončení instalace se při běžném spouštění modely znovu nestahují.

Spuštění desktopové aplikace otevře nativní WebView okno, spustí Web UI a podle potřeby aktivuje `llama-server` s vybraným modelem. Zavření desktopové aplikace zastaví její Web UI i modelový server a uvolní grafickou paměť.

## Použití modelu z jiných programů

Dokud Marvin běží s načteným modelem, mohou tentýž model používat i další programy na stejném počítači, například AI Director v GoPrevis. V druhém programu vyberte Marvina nebo lokální server kompatibilní s OpenAI; adresa je `http://127.0.0.1:8080/v1` a klíč není potřeba. Model odpovídá vždy na jeden dotaz, takže chat a druhý program na sebe čekají. Zavření Marvina nebo přepnutí modelu práci druhého programu přeruší.

## Aktualizace

Nainstalujte nový Setup.exe přes existující instalaci. Uživatelská data, modely, relace, projekty, uživatelské skills a uložený stav UI zůstanou zachovány. Soubory aplikace a distribuované systémové skills se aktualizují. Model se znovu stahuje jen tehdy, když nakonfigurovaný soubor chybí.

## Odinstalace a odstranění všech dat

Odinstalace ve Windows odstraní nainstalované soubory aplikace. Velká runtime data a uživatelská data mohou zůstat, aby aktualizace nebo reinstalace nemusela vše znovu stahovat.

Chcete-li odstranit úplně vše, zkontrolujte a smažte zbývající instalační adresář pouze tehdy, když už nepotřebujete `runtime\models`, `sessions`, `projects`, `memory`, `user-skills` a `projects.json`.

> VAROVÁNÍ: Smazání těchto adresářů je nevratné. Nejdříve zálohujte projekty, relace, paměť a uživatelské skills.

## Spuštění ze zdrojového checkoutu

```text
py -3.12 -m venv .venv
.venv\Scripts\python scripts\setup_env.py --model auto
npm --prefix frontend ci
npm --prefix frontend run build
.venv\Scripts\python launcher\launcher_app.py
```

Pro terminál použijte `run_cli.bat` nebo `.venv\Scripts\python tui.py`.

Při práci ze zdrojů je potřeba Node.js pro sestavení frontendu. Běžná instalace Setup.exe už sestavený frontend obsahuje a Node.js nevyžaduje.

# 3. Prohlídka desktopového rozhraní

Vlevo je navigace projektů a chatů, uprostřed konverzace a vpravo zavíratelný panel detailů. Prompt zůstává dole pod konverzací. V menším okně se detail otevírá jako zásuvka.

Tato kapitola popisuje pracovní okno verze 1.8.0. Model a jeho stav najdete v horní liště. Pravý sloupec otevřete ikonou detailu nad konverzací nebo kliknutím na ukazatel kontextu pod zprávou. Obsah pravého sloupce se posouvá samostatně; jeho spodní patička **© Petr Sajner 2026** zůstává na místě. Stejný copyright je ve startovacím okně.

## První úloha krok za krokem

1. Klikněte na název modelu nahoře a zkontrolujte volbu v **Model a zařízení**. Pro běžnou práci ponechte automatickou detekci paměti. Počkejte na stav **Připraven**.
2. Vlevo vyberte projekt, připojte existující složku přes menu projektu nebo ponechte **Bez projektu**. Klikněte na **Nový chat**.
3. Vedle názvu chatu zvolte pracovní režim. Například **Psaní** pro dokument nebo **Vývoj** pro práci v repozitáři.
4. Napište požadovaný výsledek. Podle potřeby přidejte podklady tlačítkem **Attach**, přetažením nebo vložením ze schránky.
5. Odešlete zprávu. Průběh sledujte v konverzaci a v pravé záložce **Průběh**. Během práce lze upřesnit zadání, připravit další zprávu do fronty nebo úlohu zastavit.
6. Hotové soubory najdete v **Výsledky**. Otevřete náhled nebo jejich složku a ověřte výsledek. Běžná textová odpověď zůstává přímo v chatu.

## Navigace a pracovní režimy

Šířku navigace i pravého detailu změníte tažením za jejich vnitřní okraj. Dvojklik na okraj obnoví výchozí šířku; totéž provede restart nebo obnovení stránky. Seznam konverzací nejprve ukáže 20 nejnovějších chatů vybraného projektu. **Zobrazit starší** přidá dalších 20, **Jen nejnovější** seznam opět zkrátí.

Desktopový spouštěč používá data své vlastní instalace. Vývojová kopie a nainstalovaný Marvin neslučují konverzace. Pro výslovné otevření existujících dat z vývojové kopie slouží `python marvin_web.py --data-dir "C:\cesta\k\Marvinu"`. Data zůstávají na původním místě, bez převodu nebo kopírování.

Výběr projektu otevře jeho nejnovější chat. **Bez projektu** otevře samostatnou konverzaci. Přepnutí pohledu nepřesune ani nepřenastaví úlohu, která právě běží v jiném chatu.

Režimy mají vždy pořadí **Diskuze, Výzkum, Psaní, Vývoj, Počítač**. Režim patří konkrétnímu chatu. Probíhající požadavek si zachová konfiguraci, se kterou začal.

Tlačítko **Nový chat** vytvoří konverzaci. Název nad chatem přejmenujete zadáním textu a Enterem. Třítečkové menu chatu obsahuje přesun, vrácení posledního kola, větev, export a smazání. Výběr cílového projektu chat přesune a přepočítá jeho projektový kontext. Před přesunem nebo smazáním zastavte úlohu tohoto chatu.

Menu vedle výběru projektu vytvoří nový projekt, připojí existující složku nebo smaže projekt i jeho adresář. Vyhledávání vlevo prohledává uložené konverzace.

## Jak najít cokoli, co jste napsal

Pole v horní části panelu hledá **všude**, nejen v konverzacích: v chatech,
v textových souborech otevřeného projektu, ve všech třech vrstvách paměti
a v rozhodnutích projektu. Výsledky jsou rozdělené podle toho, kde leží, a
kliknutím se otevře právě to místo — konverzace, dokument, stránka paměti, panel
rozhodnutí.

Který projekt se prohledává, se řídí otevřenou konverzací. Bez projektu se hledá
jen v konverzacích a v globální paměti, protože jinde není co hledat.

## Přejít na — jedna klávesa

**Ctrl+K** otevře malé pole, do kterého se píše. Nabídne, co rozhraní umí — nový
chat, přepnutí režimu, katalog schopností, panely Kontext, Průběh a Změny,
jednotlivé stránky nastavení, diktování, když je připravené — a pod tím to, co
vaše slova našla ve vaší vlastní práci. Enter spustí první akci, Escape zavře.

Je to zkratka, ne samostatná funkce: vše, co nabízí, už v rozhraní někde je.

## Co si můžu říct?

Vedle tlačítka **Attach** je **Co si můžu říct?**. Otevře katalog zhruba dvaceti
věcí, které Marvin umí, napsaných jako požadavky, ne jako seznam funkcí, a u každé
je hotový příklad. **Použít** vloží příklad do promptu, kde ho lze upravit; samo
o sobě nic neodešle.

Katalog ukazuje, co nabízí aktuální pracovní režim. Položka z jiného režimu je
šedá, píše, který režim potřebuje, a tlačítkem do něj konverzaci přepne — pořádná
rešerše je například schopnost režimu Výzkum, ne způsob formulace otázky.
**Zobrazit vše** vypíše všechny bez ohledu na režim. Kde má schopnost vlastní
místo v rozhraní — paměť, rozhodnutí, změny úlohy, zdroje výzkumu — položka na ně
odkáže, místo aby je zdvojovala.

## Prompt, Attach a náhledy obrázků

Viditelné tlačítko **Attach** zůstává dole u promptu. Otevře výběr z disku a dovoluje vybrat více souborů. Obrázky lze také přetáhnout do pracovní plochy nebo vložit ze schránky přes Ctrl+V. Běžné vložení textu funguje dál.

Každý připravený obrázek má skutečný náhled a vlastní křížek pro odebrání. Odebráním jednoho obrázku nezmizí text ani ostatní přílohy. Kliknutí zvětší originál. Po odeslání jsou náhledy součástí uživatelské zprávy a zůstanou dostupné i po opětovném otevření chatu.

Přiložit lze také PDF, DOCX, XLSX, CSV, Markdown a text. Model dostane cesty k dokumentům a přečte je příslušnými nástroji. Textový model neumí obsah obrázku; pro obrazové vstupy zvolte model s vision. Při odmítnutém požadavku zůstanou text i přílohy v draftu.

Enter a Ctrl+Enter odešlou zprávu, Shift+Enter vloží nový řádek. Composer se vyčistí po přijetí identifikované zprávy službou. Rozepsaný text se ukládá pro každý chat zvlášť.

### Navržený další krok

Během konverzace si model průběžně skládá představu, o co vás pravděpodobně požádáte dál: k čemu směřujete, co se vyřešilo a co zůstává otevřené. Když chat nepracuje a pole pro zprávu je prázdné, ukáže se v něm tato představa šedým textem. Klikněte do pole a stiskněte šipku doprava (→) nebo Tab: z návrhu se stane skutečný text, který můžete upravit, nebo rovnou odeslat. Cokoli jiného, co napíšete, návrh nahradí. Když model žádný návrh nedá, dokončená úloha nabídne, co podle jejího stavu zůstává otevřené: neprošlou kontrolu, nedokončený krok plánu nebo první z dalších kroků v závěrečném shrnutí. Návrh je součástí běžných odpovědí modelu, takže nestojí žádný dotaz navíc a nic nezpomaluje. Vypnete ho v **Nastavení > Chování > Navrhovat další krok**; model ho pak přestane skládat a existující konverzace při dalším požadavku jednou znovu přečte svůj prompt.

## Diktování

V **Nastavení > Chování** zapněte **Hlasový vstup**. Poprvé se na pozadí stáhne
asi 556 MB: program pro rozpoznávání řeči a model, který umí česky. Pak vše běží
na procesoru, v tomto počítači, a nic se nikam neposílá.

Vedle Attach se objeví tlačítko **Diktovat**. Stisknete, mluvíte, stisknete znovu.
Text se zapíše do pole promptu, kde si ho přečtete a opravíte, než odešlete.
Samotným hlasem se nikdy nic neodešle.

V **Jazyk diktování** uveďte, jakým jazykem mluvíte; ponechat jazyk rozhraní je
běžné. Uvedený jazyk je zhruba dvakrát rychlejší než automatické rozpoznání,
protože rozpoznání jazyka je samostatný průchod nahrávkou.

Co čekat: běžná čeština se vrací čistá. Chyby dělají jména, cizí slova a odborné
termíny — proto text končí v poli k úpravě a neodesílá se rovnou. Přepis trvá
kolem čtyř sekund, ať mluvíte dvě sekundy nebo deset.

Když tlačítko stisknete a nic neřeknete, dostanete „Nic jsem neslyšel" místo věty,
kterou si program vymyslel — ticho se rozpozná ještě před přepisem.

## Generování obrázků

Všechno ostatní v Marvinovi běží na vašem počítači. Tahle jediná funkce ne: obrázky generuje přes OpenArt, na vašem účtu OpenArt, a každý obrázek stojí kredity. Dokud ji nezapnete, je vypnutá.

V **Nastavení > Chování** zapněte **Povolit placené generování obrázků**. Jednorázově se stáhne 4MB program. Pak stiskněte **Přihlásit k OpenArt**: přihlášení se otevře v prohlížeči a dokončíte ho tam. Marvin vaše heslo nikdy nevidí a žádný credential neukládá — program OpenArt si drží vlastní ve vašem uživatelském profilu a nic z něj se nedostane do nastavení Marvina, exportu ani zálohy. Není co vkládat jako API klíč, protože OpenArt žádný nepoužívá.

Jakmile je účet připojený, svítí zvýrazněný štítek se zůstatkem kreditů. **Přepínač je nezávislý na přihlášení**: když ho vypnete, generování se zastaví, i když účet zůstane připojený.

Model pak umí vygenerovat obrázek, když je opravdu potřeba — sprite, texturu, návrh — a ukládá ho do složky `generated-images` v aktuálním projektu, kde ho otevřete jako každý jiný soubor. Zná pět modelů: Google Nano Banana 2 (výchozí, 4K s přesným textem v obrázku), OpenAI GPT Image 2.5 ve verzi rychlejší a přesnější, Nano Banana Pro na dlouhý text a konzistentní postavy a Seedream 4.5 na anime a ilustraci.

Co čekat: jeden obrázek zhruba sedmnáct sekund a cena se napíše k výsledku vedle souboru. Obrázek z Nano Banana 2 stál v době psaní 20 kreditů. Marvin utrácení nestropuje; ovládáte ho tím přepínačem.

Bez připojení k internetu je tohle jediná věc, která fungovat nemůže. Řekne to a nic jiného to neovlivní.

## Ovládání Vividia / Vividia Pro (volitelné)

Pokud máte lokálně nainstalovanou **Vividii** nebo **Vividii Pro**, Marvin ji může přímo číst i ovládat přes její lokální bridge. Funkce je ve výchozím stavu vypnutá; zapíná se v **Nastavení > Chování** přepínačem **Povolit ovládání Vividie**. Zvolit lze výchozí aplikaci (`Automaticky (preferovat běžící / Pro)`, `Vividia Pro` nebo `Vividia`) i automatické spuštění při zavřené aplikaci.

Po zapnutí má Marvin k dispozici čtecí nástroj (`vividia_read`, včetně zjištění schémat nástrojů na vyžádání a automatického předání obrázků z `media_look`, Paint Studia, Mask Studia a 3D náhledů) a akční nástroj (`vividia_action`). Placené cloudové generování ve Vividii si v dohlíženém režimu stále vyžádá potvrzení.

## Sdílení běžícího modelu s lokálními programy

Ostatní lokální programy na stejném počítači (například GoPrevis) mohou přes `GET /api/assistant` zjistit adresu běžícího OpenAI-kompatibilního serveru, velikost kontextu, podporu vision a přesné presety přemýšlení a vzorkování (`marvin.assistant/1`). Na enginu Infernix navíc požadavky čistě čekají ve frontě (`--pending-timeout-ms 3600000`), takže doprovodné nástroje nezahodí požadavek timeoutem, když na jedné GPU zrovna běží jiná úloha.

## Běžící úloha a fronta zpráv

Během práce zvolte **Upřesnit nyní** pro steering nebo **Po dokončení** pro samostatný další požadavek. Úloha v jiném chatu pokračuje a nová zpráva čeká na jediný modelový worker. Text ve frontě lze upravit a čekající zprávu zrušit.

**Zastavit úlohu** funguje při zpracování promptu, přemýšlení, psaní, přípravě nástroje i synchronní akci. U viditelného textu může krátce dokončit větu; nečeká na dokončení celého reasoning bloku. Hotová práce i částečný text zůstanou zachované. Stop pozastaví také čekající frontu; **Spustit zprávy ve frontě** ji opět spustí. **Pokračovat** obnoví přerušenou úlohu s právě vybraným modelem a jeho aktuálním KV profilem. Po ručním přepnutí se již nenačítá původní model úlohy. Historie a rozpracovaná úloha zůstávají zachované; menší kontext používá běžnou kompresi historie.

Reload a obnovení spojení prohlížeče neruší běžící modelovou úlohu. Po restartu celé aplikace lze přerušenou práci obnovit. Když před pádem nebyl uložen výsledek nástroje, model dostane informaci, aby ověřil skutečný stav místo slepého opakování akce.

## Výsledky, Průběh a Kontext

**Výsledky** ukazují vytvořené dokumenty a změněné soubory, skutečně zaznamenané kontroly, výzkumné exporty a body obnovy. Soubor můžete prohlédnout, otevřít jeho složku nebo stáhnout. HTML výsledek lze zobrazit jako aplikaci a podporované programy mají také akci **Spustit**.

**Průběh** spojuje plán, trvale uložené provozní události, změny souborů, procesy na pozadí s výstupem a stav izolovaného browseru. Samostatné procesy podle potřeby zastavujete zvlášť.

**Kontext** zobrazuje odhad obsazení a fyzický limit, naměřenou spotřebu posledního dokončeného požadavku, pokud je dostupná, tři paměťové vrstvy, pins a načtené skilly. Můžete připnout či odepnout jednotlivé soubory, zrušit všechny pins, komprimovat kontext nebo předat práci novému chatu.

Při generování stavový řádek rozlišuje přípravu, uvažování, psaní odpovědi, přípravu nástroje a provádění. Ukazuje také uplynulý čas a výslovně přibližný počet právě generovaných tokenů.

## Nastavení

Klikněte na ikonu nastavení nebo stav modelu nahoře. Nastavení je rozdělené do kategorií:

- **Model a zařízení**: model, KV profil, vision, paměť GPU, provozní diagnostika a Start / Stop / Restart.
- **Chování**: autonomie a výchozí zacházení se zprávou přidanou během práce.
- **Paměť a skilly**: úprava globální, režimové a projektové paměti; čtení, použití a návrh skillu; otevření uživatelské i projektové složky skillů.
- **Data a zálohy**: volba složky pro nové projekty, export/import celého projektu, import JSONL chatu, vytvoření/výběr/kontrola lokální zálohy prostředí a stav údržby.
- **Vzhled a jazyk**: tmavý, světlý nebo systémový vzhled, rozestupy, angličtina a čeština.
- **Nápověda a manuály**: oba PDF manuály a reference lomítkových příkazů.

Myšlení zůstává také u promptu, protože ho můžete měnit mezi otázkami. Nastavení zvolené za běhu platí pro následující požadavky. Přepnutí jazyka a vzhledu nezahazuje konverzaci.

## Projektová rozhodnutí

**Přijatá rozhodnutí** evidují navržená, přijatá i neplatná rozhodnutí. Rozhodnutí lze přidat, upravit, změnit jeho stav a otevřít původní konverzaci. Do projektového kontextu automaticky vstupují jen přijaté položky. Doplňují tři paměti; návrh se sám nemění na závazný fakt.

# 4. Modely, KV cache, kontext a thinking

| Třída GPU | Model | Přesnost KV | Dostupné kontexty |
|---|---|---|---|
| 12 GB | Qwen Q2 (`Q2_K_XL`) | Q8 / Q4 | 32k / 16k (Q8), 48k (Q8/Q4), 64k / 32k (Q4) |
| 12 GB | **Bonsai 2.5 27B** (`Q2_0`) | Q8 / Q4 | **64k / 32k (Q8), 128k / 64k (Q4)** |
| 12 GB | **Qwen4-35B-A3B** (`UD-IQ4_XS`, RTX 30+, 32 GB+ RAM) | Q8 | **128k / 64k (Q8 + DFlash2, dynamický GPU vision)** |
| 16 GB | Qwen Q2 (`Q2_K_XL`) | Q8 / Q4 | 128k / 96k / 64k (Q8), 192k (Q4) |
| 16 GB | **Bonsai 2.5 27B** (`Q2_0`) | Q8 / Q4 | **160k / 128k / 96k (Q8), 256k / 192k (Q4)** |
| 16 GB | Qwen IQ3 | Q8 / Q4 | 64k / 48k (Q8), 96k (Q8/Q4), 128k (Q4) |
| 16 GB | **Qwen4-35B-A3B** (`UD-IQ4_XS`, RTX 30+, 32 GB+ RAM) | Q8 | **256k / 128k / 64k (Q8 + DFlash2, dynamický GPU vision)** |
| 24 GB | Bonsai 2.5 27B (`Q2_0`) | Q8 | 256k / 192k |
| 24 GB | Qwen IQ3 | Q8 | 128k / 96k |
| 24 GB | Qwen Q4 | Q8 | 96k / 64k |
| 24 GB | Qwen Q5 | Q8 | 96k / 64k |
| 24 GB | **Qwen4-35B-A3B** (`UD-IQ4_XS`, RTX 30+) | Q8 | **256k / 128k (Q8 + DFlash2, vidění na GPU)** |
| 24 GB | **Qwen4-35B-A3B** (`UD-Q5_K_M`, RTX 30+, 32 GB+ RAM) | Q8 | **256k / 128k (Q8 + DFlash2, vidění na GPU)** |
| 32 GB | Qwen Q4 | Q8 | 256k / 192k |
| 32 GB | Qwen Q4 | F16 | 128k / 96k |
| 32 GB | Qwen Q5 | Q8 | 192k / 128k |
| 32 GB | Qwen Q5 | F16 | 128k / 96k |
| 32 GB | **Qwen4-35B-A3B** (`UD-IQ4_XS`, RTX 30+) | Q8 / BF16 | **256k / 192k / 128k (Q8 + DFlash2)**, **256k (BF16 + DFlash2)** |
| 32 GB | **Qwen4-35B-A3B** (`UD-Q5_K_M`, RTX 30+) | Q8 | **256k / 192k / 128k (Q8 + DFlash2)** |
| 24–96 GB (RTX řady 50) | Qwen 27B NVFP4 (Infernix) | Q8 / NVFP4 | 256k / 192k / 128k (32 GB+); 64k Q8, 128k / 64k NVFP4 (24 GB) |
| 24–96 GB (RTX řady 50, 64 GB RAM) | **Mistral 5 Nano** (Infernix, MTP) | Q8 | **256k / 128k** (`dense8` výchozí; plus volitelné `BF16 dense` na 32 GB+) |

Na kartách třídy 32 GB je výchozí Qwen Q5 s Q8 KV a kontextem 192k. Menší karty (od 12 GB) dostanou odpovídající Q8 profil podle tabulky. F16 je volitelně pouze pro Qwen Q4/Q5 na 32GB kartách. IQ3 se nabízí pouze na 16/24GB kartách. Každá kombinace modelu a přesnosti KV nabízí dvě nejvyšší odpovídající velikosti kontextu.

Modely **Infernix** vyžadují grafickou kartu NVIDIA RTX řady 50 (Blackwell, compute capability 12.0+) a ovladač 580 nebo novější. Na starších kartách NVIDIA (RTX řady 20/30/40) zůstávají v nabídce modelů viditelné jako zašedlé položky s upozorněním na požadavek Blackwellu, zatímco všechny modely na `llama.cpp` i Seppii fungují normálně.

Karty se 48 GB a více (včetně 64 a 72GB karet) používají vlastní profily **48 GB** a karty s 96 GB profily **96 GB**. Jsou odhadnuté ze změřených hodnot pro 32 GB, nikoli změřené, protože taková karta nebyla k dispozici: vše, co se vejde na 32GB kartu, a navíc Qwen Q4/Q5 s Q8 256k (i s MTP) a F16 256k. Qwen zůstává nejvýš na 256k.

Qwen3.8 Q4/Q5 nabízejí také volitelné **MTP varianty** svých Q8 profilů (například „Q8 · 192k · MTP" nebo „Q8 · 256k · MTP"). MTP varianta generuje výrazně rychleji pomocí spekulativního dekódování při zachování stejné kvality odpovědí; potřebuje asi 2–2,9 GB dodatečné VRAM a při prvním spuštění automaticky stáhne 1,4 GB draft model. **Qwen4-35B-A3B** běží na enginu **Seppia (`cu134`)** s automaticky zapnutým **Tree-DFlash2 + Suffix** na kartách RTX 30/40/50 (při prvním spuštění stáhne 790 MB draft model, na 32 GB kartě dosahuje **~387–863 tok/s** a čtení **21 900–28 500 tok/s**). Na kartách třídy 24 GB mají volitelné MTP varianty pouze Qwen3.8 Q4. Pokud při běhu MTP relace dojde paměť, Marvin nejprve přepne na stejný kontext bez MTP, poté zkusí nižší kontext s MTP a nakonec bez MTP.

Když běží spekulativní profil, záhlaví zobrazuje odznak **MTP** nebo **DFlash2** vedle názvu modelu. Stavový řádek generování pod konverzací ukazuje aktuální rychlost (tokeny za sekundu) spolu s odhadem tokenů, takže rozdíl v rychlosti je při práci okamžitě vidět.

**Sémantické vyhledávání** (Nastavení > Model a zařízení) přidává hledání podle významu v projektových souborech i minulých konverzacích — česky i anglicky, včetně parafrází — kombinované s klíčovým hledáním. Ve výchozím stavu je vypnuté; zapnutí stáhne malý embedding model (~635 MB), který běží jen na CPU a grafickou kartu vůbec nevyužívá. První hledání v projektu staví index na pozadí; agent vidí průběh a hledání podle potřeby zopakuje.

**Qwen4-35B-A3B** je nová generace hybridního MoE modelu (~35B celkem, ~3B aktivních parametrů, nativní BF16 vision) běžící na enginu **Seppia (`cu134`) + Tree-DFlash2** na kartách NVIDIA RTX 30/40/50 (ovladač 580+). Druhý shard (PLE tabulka, 11,5–15,4 GB) se čte přímo přes zero-copy UVA paměť a elastická CUDA VMM drží aktivní experty i plnou přesnou KV cache ve VRAM (s automatickým přizpůsobením pro 32 / 48 / 64 GB RAM):

- **Qwen4-35B-A3B · Q5_K_M (`qwen4_q5`, 43,3 GB)** — nejsilnější volba pro **24–96 GB GPU**: na 32 GB zvládá **256k Q8 + DFlash2 + GPU vision** rychlostí **~387–421 / 639–796 tok/s** (čtení **~21 900 tok/s**, 248k za 11,2 s, navazující dotaz z cache za **92 ms**) a nově i na 24 GB (**~359 / 514 tok/s** při 64 GB RAM), se záložními profily 192k a 128k (vždy plná přesná Q8 KV cache).
- **Qwen4-35B-A3B · IQ4_XS (`qwen4_iq4`, 32,9 GB)** — rychlý univerzál pro **12–96 GB GPU**: na 32 GB běží **256k Q8 + DFlash2** (**~446 / 863 tok/s**, čtení **28 509 tok/s** — 249k za **8,7 s**, **68 ms** follow-up, **14,7 GiB RAM**, případně nekvantizované **BF16 · 256k** ~446 / 859 tok/s), na 24 GB **256k Q8 + GPU vision** (~435 / 828 tok/s), na 16 GB plných **256k přesného Q8 + dynamický GPU vision** a na 12 GB **128k / 64k Q8 + dynamický GPU vision** (12–16 GB vyžaduje 32 GB+ RAM). Obě varianty sdílejí jeden soubor `mmproj-BF16.gguf` a 790 MB DFlash2 draft model.

Qwen3.8 Q5/Q4 zůstávají úspornější hustou alternativou (16,5–19,8 GB, menší nároky na RAM). Q5 používejte pro náročný vývoj, architekturu a finální kvalitu; Q4 je vhodný pro vyšší rychlost nebo kontext 256k.

Všechny vestavěné modely (Qwen4-35B-A3B, Qwen3.8-27B, Bonsai 2.5 i Mistral 5 Nano) mají podporu obrazových vstupů. Nabídka modelů ukazuje dostupnost souborů a chybějící součásti si Marvin automaticky připraví při výběru modelu. Podle karty jsou u Qwenu dostupné také kompaktní profily pro 12–16 GB karty. Tabulka není příslibem, že každá kombinace poběží na každém počítači; přesný výběr najdete u zvoleného modelu v nastavení.

## Který model zvolit na 12 GB a 16 GB kartě: Qwen Q2 vs. Bonsai 2.5

Marvin nabízí **dva kompaktní 27B modely**, které se celé vejdou na 12 GB nebo 16 GB grafickou kartu v běžném jádru `llama.cpp` — každý z nich ale vyniká v jiné práci:

| Vlastnost | **Bonsai 2.5 27B · Q2_0** (PrismML Ternary) | **Qwen 3.8 27B · Q2** (`UD-Q2_K_XL`) |
|---|---|---|
| Velikost stažení (vč. vision) | **8,6 GB** (7,67 GB + 0,93 GB BF16 vision) | 9,8 GB (+ sdílený 0,93 GB vision) |
| Max kontext na **12 GB GPU** | **64k Q8 / 128k Q4** *(2× delší!)* | 32k Q8 / 64k Q4 |
| Max kontext na **16 GB GPU** | **160k Q8** (128k s GPU vision) / **256k Q4** | 128k Q8 (96k s GPU vision) / 192k Q4 |
| Rychlost | **o ~16–17 % rychlejší** generování, ~10 % rychlejší čtení | Základní |
| Kódování, nástroje a OCR | **Silnější** — cíleně laděný pro dlouhé agentní smyčky, volání nástrojů a přesné čtení ze screenshotů | Spolehlivý, ale potřebuje víc kroků a má o ~2 GiB menší prostor pro kontext |
| Volná česká próza a formální e-maily | **Slabší** — 1,76bitové ternární váhy byly trénované hlavně na anglické agentní úlohy, takže ve volné češtině občas použije kostrbatý obrat nebo zkomolené slovo | **Výrazně přirozenější a čistší čeština** |

> POZNÁMKA: **Jednoduché pravidlo pro 12 GB a 16 GB karty:** Zvolte **Bonsai 2.5 27B** vždy pro **kódování, vícekrokovou práci agenta s nástroji, dlouhé repozitáře/dokumenty, čtení screenshotů nebo práci v angličtině** — z 12 GB karty udělá plnohodnotnou 64k–128k vývojovou stanici. Zvolte **Qwen 3.8 27B · Q2** (na 16 GB kartě případně **Qwen IQ3_S**) vždy, když potřebujete **psát čistou češtinou — e-maily, články nebo delší české texty**. Mít nainstalované **oba** modely zabere dohromady jen asi 18,4 GB (méně než jediný model Q5) a můžete mezi nimi kdykoli přepnout i uprostřed rozpracovaného chatu.

Na kartách s 24 GB a 32 GB VRAM zůstávají jasnou volbou **Qwen4-35B-A3B**, **Qwen Q4 / Q5**, případně **Mistral 5 Nano / Qwen 27B NVFP4 na Infernixu**, které jsou silnější v češtině i v kódování — Bonsai 2.5 je určen hlavně pro 12–16 GB karty.

## Limit paměti GPU a automatická obnova

Pro běžnou práci ponechte **Nastavení > Model a zařízení > Limit paměti GPU** na **Automatická detekce**. Ruční hodnota omezuje paměť dostupnou Marvinovi; nezvětší skutečnou kapacitu karty. Měňte ji, když neběží úloha. Marvin uvolní předchozí model, vybere vhodný profil a podle potřeby model restartuje. Úspěšný model a kontext si pamatuje pro každý limit, takže návrat k automatické detekci obnoví její nastavení. Pokud změna selže, pokusí se vrátit předchozí funkční model i nastavení.

Qwen Q2 pokrývá 12 GB karty (Q8 32k/16k a Q4 64k/32k), Qwen IQ3 používá na 16 GB Q8 64k/48k a Qwen Q5 na 24 GB Q8 96k/64k. Všechny zachovávají vision se zpracováním obrázků na CPU. Tato rozložení byla změřena na RTX 5090, nikoli na fyzických 12/16/24GB kartách. Jiné programy mohou ovlivnit, zda se větší volba úspěšně spustí.

Pokud skutečná chyba alokace nebo trvající kritický nedostatek fyzické RAM přeruší úlohu, Marvin zkusí nejbližší menší kontext se stejným modelem, přesností cache i rozložením vah. Výsledky dokončených nástrojů zůstanou v historii. Obnova nepřepíná mezi Q8 a F16. Relace spuštěná s variantou MTP nejprve zruší draft na stejném kontextu a poté postupně zkouší nižší kontexty s MTP i bez něj. Pokud už menší podporovaný kontext nezbývá, úloha se zastaví s vysvětlením; můžete vybrat jiný model a použít **Pokračovat**. Úspěšné nastavení se pamatuje pro každý limit GPU.

## Mistral 5 Nano: nastavení a změřený výkon

**Mistral 5 Nano** (95B celkem / 7B aktivních parametrů, MoE) stahuje 58,6 GB ve dvou souborech `.infernix` s vestavěným vision i MTP spekulativním dekódováním. Nejčastější experty a celou 256k Q8 KV cache drží ve VRAM, studené experty streamuje ze systémové RAM (`--expert-ram-layout exclusive`) a vyžaduje **64 GB+ RAM** a kartu **RTX řady 50 (24 GB nebo 32 GB+)**.

Změřeno v prosinci 2026 na RTX 5090 (32 GB a simulovaný limit 24 GB, 64 GB RAM):

| Profil | Třída GPU | Generování (próza / kód) | 245k prefill | Navazující dotaz | Špička VRAM / RAM |
|---|---|---|---|---|---|
| `Q8 · 256k` (`dense8`, výchozí) | 32 GB+ | **265 / 256 tok/s** (69 % MTP) | **6 125 tok/s** (40 s) | **0,15 s** | 29,5 GiB / 38,4 GiB (14,7 GiB volno) |
| `Q8 · 256k · BF16 dense` (`exact`) | 32 GB+ | **205 / 193 tok/s** | **4 004 tok/s** (61 s) | **0,47 s** | 29,5 GiB / 39,8 GiB (13,4 GiB volno) |
| `Q8 · 256k` (`dense8`) | 24 GB | **166 / 184 tok/s** | **5 916 tok/s** (41,5 s) | **0,18 s** | 21,6 GiB / 44,8 GiB (9,5 GiB volno) |

Profily `dense8` a `BF16 dense` používají úplně stejné stažené váhy — přepnutí v **Pokročilém** nastavení nic dalšího nestahuje. Pokud během úlohy dojde paměť, Marvin sníží kontext z 256k na 128k při zachování stejné přesnosti vah a pokračuje; výsledky dokončených nástrojů zůstanou v historii.

Profily používají tradiční označení 128k/192k/256k pro 131 072 / 196 608 / 262 144 tokenů. Číselný ukazatel může tutéž kapacitu zaokrouhlit například na 262k.

## Přesnost KV

Kvantizace vah a KV cache jsou dvě různé věci: **Q5_K_M** nebo **dense8** popisuje váhy modelu, **Q8** jeho průběžnou paměť kontextu. F16 používá více paměti pro KV, Q8 ji šetří. Výslednou velikost okna určuje konkrétní profil a dostupná paměť. Změna KV restartuje server, nikoli chat.

## Thinking

**Auto** (výchozí) automaticky přizpůsobuje hloubku přemýšlení pracovnímu režimu u **Qwen4-35B-A3B** a **Mistral 5 Nano** (`low` v režimu Diskuse a Psaní, aby běžné odpovědi byly rychlé a bez zbytečného přemýšlení; `high` ve Výzkumu, Vývoji a Počítači), zatímco u Qwen 3.8 a Bonsai 2.5 ponechává `xhigh` (Hluboké). Ruční volba `xhigh` (Hluboké), `medium` (Vyvážené), `low` (Lehké) nebo `off` (Vypnuto) režim Auto vždy přepíše (u Mistral 5 Nano volba `off` používá nejnižší úroveň `low`, protože model vždy přemýšlí). Vestavěná ochrana proti cyklům a nadměrnému přemýšlení zastaví zaseknuté uvažování bez zneplatnění KV cache.

Reasoning tokeny používají čas i kontext; UI je živě odhaduje. Uložené uvažování lze rozbalit u odpovědi. Odhad persistentního kontextu zahrnuje i uvažování předávané zpět modelu.

Produkční agent nemá limit kroků ani aplikační limit výstupních tokenů.

# 5. Odesílání, steering, Stop a průběh

## Prompt a přílohy

Pište přirozeným jazykem a uveďte požadovaný výsledek, omezení a způsob ověření. Pomocí **Attach**, přetažení nebo Ctrl+V lze přidat BMP, GIF, JPEG, PNG nebo WebP: fotografie, diagramy, screenshoty, UI reference i chyby.

## Steering

Při volbě **Upřesnit nyní** další zpráva v právě běžícím chatu přesměruje aktivní úlohu. Hotový text zůstane uložen a práce pokračuje s upřesněním. **Po dokončení** vytvoří samostatný následující požadavek. Zpráva do jiného chatu čeká ve frontě na jediný model. Zpráva doručená těsně při dokončování se neztratí a přejde do čekající práce.

## Stop

**Stop** obchází běžnou frontu a měkce ukončí generování po nejbližší větě. Současně zruší právě čekající browser operaci nebo synchronní `run_command` a ukončí jeho procesní strom. Samostatný proces spuštěný na pozadí zastavte zvlášť v **Průběh > Procesy**.

Rozlišujte **Zastavit úlohu** u zprávy a **stop** v nastavení modelu. První ukončí aktuální práci a pozastaví frontu, ale model může zůstat připravený v paměti. Druhé zastaví modelový server a uvolní jeho prostředky. Stažené modely zůstávají na disku pro další spuštění.

Tlačítka v **Průběh > Procesy** se jmenují **Zastavit tento příkaz** a ukončí jen ten jeden příkaz na pozadí — úloha běží dál. Úlohu ukončíte tlačítkem u promptu.

**Přerušení během čtení kontextu.** Velký prompt se přečte jednou a pak se používá
znovu, takže každý další krok dopočítá jen nový kousek. Zkrátit to čtení znamená
zahodit všechno už přečtené a příští požadavek za to zaplatí znovu — u opravdu
velkého kontextu jsou to minuty. Připomínka proto počká, až se kontext dočte, a
uplatní se na odpověď hned potom; konverzace to po dobu čekání oznámí. **Stop**
čekat nenechává, protože je to výslovný pokyn — ale po zastavení během čtení
kontextu začne další zpráva to čtení od začátku.

## Když něco selže

Selhaná úloha po sobě nechá zprávu v **Průběh > Historie aktivit**, ne jen
oznámení, které zmizí. Ukáže, co selhalo, a tam, kde Marvin příčinu pozná, i co
s tím: projekt bez vlastního virtuálního prostředí, model, který se nespustil,
žádný model do limitu paměti, přesunutá složka projektu nebo došlá paměť.

Kde odpověď známa není, nic se nevymýšlí. **Zjistit, co s tím** vloží do promptu
připravenou otázku i s chybou a předá ji modelu, který na příčinu obvykle přijde.
Otázka se sama neodešle, takže si ji můžete přečíst a upravit.

Totéž nabídne chybný výsledek nástroje v konverzaci i kontrola projektu, která
selhala, vypršela nebo se vůbec nespustila.

## Živý průběh

Zatímco model čte kontext, řádek ukazuje, kolik konverzace měl server ještě
z předchozího požadavku - podíl z celého promptu - a odhad zbývajícího času podle
právě měřené rychlosti.

Vysoký podíl je normální stav: harness požadavek jen doplňuje na konci, takže
model nic nečte znovu. Nízký podíl znamená, že se změnilo něco blízko začátku
konverzace a zpracovává se celá. Záměrně to dělají dvě věci - komprese a vzdání
se starších snímků obrazovky, když se kontext plní. Obojí se v chatu ohlásí.

UI rozlišuje reasoning, viditelný text, přípravu velkých tool callů, provádění nástrojů/příkazů/testů a sekundy bez tokenů. Při tvorbě velkého souboru ukazuje jméno souboru a rostoucí množství připravovaného obsahu.

# 6. Pracovní režimy

| Režim | Použití |
|---|---|
| Diskuze | Běžný chat, analýza, učení a brainstorming bez coding procedur. |
| Výzkum | Web/dokumentové rešerše, persistentní ledger a závěrečná syntéza. |
| Psaní | Scénáře, články, reporty, textové revize a export dokumentů. |
| Vývoj | Repozitář, soubory, Git, shell, testy, checkpoint a rollback. |
| Počítač | Vývoj plus screenshot, myš, klávesnice a scrolling. |

Každý chat si pamatuje vlastní režim. Režimy jsou profily schopností stejného modelu, ne samostatní agenti.

# 7. Projekty a workspace

## Vytvoření a připojení

V třítečkovém menu vedle projektu vytvořte spravovaný projekt nebo pomocí **Připojit existující složku** zaregistrujte adresář bez kopírování.

Projekt může mít libovolný počet chatů. Každý má vlastní historii, režim, kompresi, pins, research a task state; sdílejí složku a projektovou paměť.

## Kde se zakládají nové projekty

V **Nastavení > Data a zálohy** zvolíte složku pro projekty zakládané podle jména.
Dokud není nastavená, vznikají vedle instalace. Složka musí existovat, být
zapisovatelná a ležet mimo modelový runtime i historii konverzací; cokoli jiného
se odmítne s uvedeným důvodem.

Změna nic nepřesouvá. Už existující projekty si svou složku nechají a dál z ní
fungují — nové místo platí až pro další projekt.

## Bez projektu a přesun chatu

**Bez projektu** používá samostatný chat; exporty jdou do relace. V třítečkovém menu chatu zvolte cílový projekt. Přesun přenastaví workspace, projektovou paměť a knihovnu dokumentů.

## Smazání projektu

Klikněte **Smazat projekt**, ověřte zobrazenou cestu a potvrďte v dialogu. U projektu vytvořeného v Marvinu se smaže registrace, všechny chaty projektu, složka i její obsah. U projektu připojeného z vlastní složky se smaže jen registrace a chaty projektu — **vaše složka a její obsah vždy zůstávají na disku**. Pokud by složku nešlo smazat, nic se neodebere a zobrazí se srozumitelná chyba.

## Přesunutá složka projektu

Pokud se složka projektu mimo aplikaci přesune do jiného adresáře nebo na jiný disk, Marvin spustí tříkrokovou obnovu:

1. **Automatické nalezení:** Marvin prohledá místní disky a blízké kořeny projektů podle uložené Git identity (remote URL, větev a kořenový commit) a automaticky přesměruje projekt, všechny jeho chaty, připnuté soubory i vyhledávací indexy.
2. **Výběr ve Windows Exploreru:** Pokud složku nenajde automaticky, otevře průvodce obnovou (i informační lištu nad zprávou), kde lze v dialogu Windows Exploreru vybrat existující složku nebo založit novou. Složku projektu lze kdykoli změnit i preventivně přes menu projektu (**Změnit složku projektu…**).
3. **Obnovení Gitu a GitHubu:** Při zvolení nové složky Marvin nabídne nedestruktivní obnovu uloženého vzdáleného repozitáře i lokálního Gitu (klonování do prázdné složky, případně inicializace a `git fetch` bez přepsání stávajících souborů).

# 8. Správa chatů

- **Nový chat** vytvoří transientní relaci, která se uloží po první zprávě.
- **Smazat chat** vyžaduje potvrzení v dialogu a odstraní relaci včetně příloh, research a session exportů; projektové soubory zůstanou.
- Přejmenování se potvrzuje Enterem.
- **Znovu** zopakuje odpověď na poslední prompt.
- **Vrátit** odstraní poslední konverzační kolo, nikoli souborové změny.
- **Větev** vytvoří kopii chatu u posledního promptu včetně projektu, režimu, obrázků a pins.
- **Hledat ve všech chatech** používá SQLite fulltextový index.
- Export podporuje čitelný Markdown a strukturální JSONL; JSONL se importuje jako nový chat.
- **Předat chatu** vytvoří nový chat se souhrnem cílů, rozhodnutí, stavu a dalších kroků.

# 9. Kontext, komprese a pins

Panel **Kontext** ukazuje odhad tokenů, viditelné/celkové zprávy, obrázky, stav komprese, **Prompt cache** (`cached / total` a procento zásahů z posledního tahu), **Zkrácené výstupy nástrojů** a pins. Rozpad zvlášť uvádí konverzaci/přílohy, aktuální projektový kontext a definice nástrojů. Celkový údaj proto zahrnuje i režii tool schemas.

Ve Vývoji model dostává kompaktní repo snapshot včetně hlavních symbolů napříč podporovanými jazyky; ostatní režimy katalog dokumentů. Snapshot, pins a aktivní projektové instrukce se skládají jen pro aktuální request a neukládají se jako stále nové kopie do historie.

Harness automaticky hledá `AGENTS.md`, `QWEN.md` a `CLAUDE.md` od kořene projektu po adresář právě čteného nebo měněného souboru. Hlubší dokument je konkrétnější. Jde o guidance; aktuální zadání uživatele má přednost.

**Připnout soubor** vloží text vybraného souboru do následujících úloh tohoto chatu. Vhodné jsou architektura, specifikace, handoff a projektová pravidla. Limit je 10 souborů a asi 40 000 znaků. Větev pins kopíruje, nový chat ne.

Při 85 % kontextu uvolňuje harness prostor ve třech postupných krocích:

1. **Starší snímky obrazovky:** Nejprve přestane posílat všechny snímky kromě čtyř nejnovějších. V režimu Počítač jsou zdaleka největší částí konverzace, takže to obvykle stačí a text zůstane celý. Obrázky zůstávají vidět v chatu.
2. **Nedestruktivní maskování výstupů:** Pokud kontext zůstává plný, nahradí se v pohledu modelu jen starší objemné výstupy nástrojů (velké výpisy souborů, dlouhé logy příkazů, webové stránky) stručným odkazem, zatímco nejnovější výstupy, uživatelské zprávy, odpovědi, paměti, projektová rozhodnutí, plán úlohy a diffy zůstávají nedotčené. Plné originály vždy zůstávají uložené na disku, v UI i dostupné přes `read_chat_history`.
3. **Shrnutí historie:** Teprve pokud ani to nestačí, starší část se automaticky shrne (se zachováním posledních 25 % kontextu). Viditelná historie se nikdy nemaže.

Ruční komprese je v **Kontext > Komprimovat**. Při overflow agent jednou automaticky komprimuje a request zopakuje.

# 10. Tři vrstvy paměti

| Vrstva | Rozsah | Umístění |
|---|---|---|
| Globální | Všechny režimy/projekty | `memory\GLOBAL.md` |
| Režimová | Všechny chaty daného režimu | `memory\MEMORY.md` nebo `memory\modes\*.md` |
| Projektová | Jeden workspace | `<projekt>\QWEN_MEMORY.md` |

Paměti otevřete v **Nastavení > Paměť a skilly** nebo řekněte modelu "zapamatuj si globálně", "pro Výzkum" či "pro tento projekt". Nástroj `memory` automaticky brání duplicitám a umí zastaralé záznamy přímo upravit (`replace`) nebo smazat (`remove`). Přesun chatu přepne projektovou paměť.

## Automatická asociativní paměť

Vedle tří upravitelných souborů paměti si Marvin automaticky na pozadí udržuje lokální asociativní paměť (`memory\brain.ncm.sqlite3`), která běží čistě na procesoru (`0 MB VRAM`). Zapamatovává si užitečné souvislosti, rozhodnutí a opakující se vzory z minulých chatů a vybaví je jen tehdy, když opravdu souvisejí s aktuálním dotazem — bez spotřeby grafické paměti a bez jakéhokoli nastavování. Pokud novější fakt nahradí starší pravidlo, Marvin automaticky upřednostní aktuální stav, aniž by přepisoval vaše původní Markdown soubory na disku; smazání chatu jeho záznamy z asociativní paměti okamžitě odstraní. Pokročilí uživatelé mohou v režimu **Pokročilé** pod **Nastavení > Paměť a skilly** prohlížet naučené vzory, řešit hraniční překryvy nebo obnovit nahrazené záznamy.

# 11. Volitelné skills

Skills jsou pomocné `SKILL.md` postupy. Nespouštějí druhý model a nepřebíjejí explicitní zadání. Model vidí jen jméno a trigger popis; celé tělo načte přes `read_skill` podle potřeby.

Priorita je projektový `.qwen-skills`, potom `user-skills`, potom distribuované `skills`.

| Skill | Účel |
|---|---|
| `systematic-debugging` | Reprodukce, trasování, hypotézy a příčina chyby. |
| `architecture-options` | Varianty architektury se zachováním zadání. |
| `implementation-verification` | Přiměřená kontrola výsledku, testů a releasu. |
| `performance-investigation` | Měřením řízená analýza výkonu. |
| `research-synthesis` | Úplná syntéza se zachováním rozporů. |

Vlastní skill vytvořte přes **Nastavení > Paměť a skilly > Uživatelské skilly** jako `user-skills\nazev\SKILL.md`:

```markdown
---
name: muj-skill
description: S čím pomáhá a kdy ho má model načíst.
---

# Můj skill

Flexibilní doporučení a reference.
```

# 12. Internet a výzkum

## Běžná práce s webem

Všechny režimy mohou používat `web_search` a `web_fetch` pro aktuální informace, veřejnou dokumentaci, chybové zprávy a webové stránky. `web_fetch` zpracuje HTML a umí extrahovat text z podporovaných PDF a DOCX downloadů.

U dlouhých stránek může model vyhledat konkrétní výraz nebo načíst další pasáž bez opakovaného stahování. Celý načtený zdroj zůstává v evidenci výzkumu v rámci jejího technického limitu; užší výřez jej nenahrazuje. To pomáhá zvlášť u velkých modelů, které část výpočtu provádějí v systémové RAM.

Během načítání vstupu se zobrazuje **Načítám kontext**, průběh nového textu a počet tokenů použitých z cache. Jde o jinou fázi než generování přemýšlení a odpovědi. První dlouhý dokument může být pomalý, i když navazující otázka využije téměř celou historii z cache. Úroveň přemýšlení a zvolená kvantizace se tímto zrychlením nemění.

Procento na tomto řádku je označené jako **nové**, protože jde o postup tou částí promptu, kterou server modelu ještě nemá — ne o zaplněnost kontextu. Zaplněnost je vedle vstupního pole, jako `Kontext: ~132k / 197k`. Mezi požadavky je to odhad a sám se opravuje: server s každou odpovědí hlásí přesnou délku promptu, takže se odhad proti němu měří a upravuje. Nová konverzace začíná od změřených průměrů a postupně se zpřesňuje, protože česká próza, programový kód a snímky obrazovky stojí různý počet tokenů na znak.

Výchozí vyhledávač je Google; v `config.yaml` lze zvolit Google, Bing nebo automatický fallback. Fetching je read-only HTTP/HTTPS.

## Výzkumný workflow

Režim Výzkum automaticky:

1. Zaznamená otázku.
2. Před hledáním vytvoří trvalý research plán.
3. Uloží každý dotaz a kandidátní odkaz.
4. Uloží plný čitelný obsah webových i lokálních zdrojů.
5. Sleduje coverage a ID zdrojů.
6. Zachová rozpory a menšinové informace.
7. Vytvoří závěrečnou lidsky čitelnou syntézu.

Zdroje se neskrývají ani nevyhazují podle toho, zda je model považuje za důvěryhodné. Důvěryhodnost a relevanci posuzuje uživatel. Syntéza odlišuje tvrzení zdrojů od inference a uvádí nejistoty a chybějící důkazy.

## Panel výzkumu

V pravé záložce **Výsledky** otevřete sekci **Výzkum**. **Všechny zdroje** zobrazí podklady aktuální úlohy; tlačítka **PDF**, **DOCX** a **Zdroje** exportují hotovou syntézu nebo její zdrojový záznam. Obecný plán a provozní události jsou v záložce **Průběh**. Export již hotové odpovědi nespouští nový výzkum.

Podporované projektové dokumenty zahrnují Markdown, text, RST, CSV, JSON, YAML, PDF a DOCX. Když Výzkum přečte lokální dokument, zaznamená jej jako zdroj.

# 13. Psaní a export dokumentů

Režim Psaní zachovává záměr, hlas, strukturu a omezení uživatele. Umí číst a upravovat projektové soubory bez zavádění vývojové terminologie, pokud ji uživatel nepožaduje.

Model může v každém režimu exportovat finální text přirozeným požadavkem:

```text
Ulož finální odpověď jako PDF.
Vyexportuj to jako strukturovaný DOCX s názvem production-report.
Vytvoř Markdown soubor s touto syntézou.
```

Podporovány jsou Markdown, strukturovaný DOCX a PDF s Unicode/českým textem, základními tabulkami a inline formátováním.

S projektem se výstup ukládá do `<projekt>\exports`. Bez projektu jde do `sessions\<id-chatu>\exports`. Projektové exporty mohou být součástí task checkpointu a lze je podle situace rollbackovat.

# 14. Vývojový workflow

## Poznání projektu

Při každém requestu dostane model aktuální repo snapshot a platné hierarchické projektové instrukce. Může použít `project_info` (`overview`, `instructions`, `validation`), procházet/globovat soubory, hledat literal nebo regex, navigovat deklarace přes `find_symbol`/`document_symbols`, hledat použití přes `find_references` a číst relevantní rozsahy.

## Souborové operace

- `read_file` čte text s čísly řádků (výchozí okno je 400 řádků / 30 000 znaků s údajem pro plynulé pokračování, aby obří soubory nezahltily kontext).
- `search_files` používá ripgrep (případně fallback přes `git ls-files` respektující `.gitignore`), podporuje literal/regex, case sensitivity a glob názvu.
- `find_files` vrací soubory odpovídající globu.
- `write_file` vytvoří nebo přepíše celý soubor se syntaktickou kontrolou (`.py`, `.json`, `.toml`, `.xml`).
- `apply_patch` provádí atomické náhrady s bezpečným fallbackem pro mezery/CRLF a posunutou indentaci při jednoznačné shodě, hlídá externí změny od posledního čtení, vrací kompaktní diff a při nenalezení ukáže nejbližší řádky.
- `make_directory`, `move_file`, `delete_file` jsou strukturované operace zahrnuté do rollbacku.
- `view_image` vloží obrázek do vision kontextu.

## Izolovaný browser workflow

Vývoj a Počítač obsahují persistentní headless Microsoft Edge session oddělenou od běžného browser okna uživatele:

1. `browser_inspect` (`open`, `snapshot`, `console`, `network`, `screenshot`, `close`) načte lokální nebo veřejnou URL, vrátí viditelný text a interaktivní prvky s refs jako `e1`, zkontroluje konzoli a síť, pořídí screenshot pro vision a zavře Edge proces.
2. `browser_interact` (`click`, `fill`, `select`, `press`, `hover`, `scroll`, `wait`, `upload`, `download`, `viewport`) ovládá stránku přes čerstvé refs, přepíná desktop/tablet/mobilní rozměr a pracuje s uploady i downloady (zastaralé refs jsou odmítnuty).
3. Proces Edge lze zavřít také v UI přes **Browser session > Zavřít browser**.

Browser přežije jednotlivé agentní kroky. Režim Počítač použijte pro nativní desktopové aplikace nebo celou obrazovku Windows.

## Plán úlohy

U větší práce model vytvoří a aktualizuje operační plán pomocí `task_plan` (`status`, `set`, `update_step`, `record_validation`). Panel **Průběh úlohy** ukazuje cíl, pending/in-progress/completed kroky, poslední validaci a kontrolu diffu. Ledger je v `task-plan.json`, přežije restart i kompresi a neobsahuje soukromý chain-of-thought.

## Checkpoint a rollback

První zápis aktivuje change journal. **Změny této úlohy** vypíší vytvořené/upravené soubory. **Vrátit změny této úlohy** obnoví journalované soubory do stavu před úlohou a odstraní soubory, které úloha vytvořila.

Chatové **Vrátit** mění konverzaci. Task rollback mění souborový systém. Jde o dvě odlišné funkce.

## Git

Model umí číst status a diff a vytvořit lokální commit. `git_commit` staguje uvedené cesty nebo jen soubory aktuálního task journalu. Automaticky nepushuje. Commit i push požadujte výslovně.

## Příkazy a testy

Krátké příkazy běží synchronně s timeoutem. Úplný stdout/stderr se ukládá do `sessions\<id-chatu>\command-logs`; model dostane začátek i konec, takže neztratí závěrečnou chybu. Stop aktivní synchronní příkaz ihned ukončí. Dlouhé příkazy na pozadí vrátí process ID a lze je pollovat, posílat jim stdin nebo ukončit celý strom procesů.

`project_validation_profile` vypíše detekované test/lint/typecheck/build příkazy. `start_project_check` spustí primární nebo pojmenovanou kontrolu. Detekce pokrývá tento harness, složku `tests/` i moduly `test_*.py` v kořeni projektu, Node scripts, Rust, Go a .NET. Ve výchozím stavu se používá standardní `unittest`; pytest jen tehdy, když si ho projekt nakonfiguruje (`pytest.ini`, `conftest.py`, `[tool.pytest]`) a interpret ho umí naimportovat.

Projekt může detekci nahradit souborem `.qwen/project.yaml`:

```yaml
checks:
  - id: tests
    label: Kompletní testy
    command: npm test
    shell: powershell
    kind: test
    timeout: 900
    primary: true
```

Kontroly běží ve vlastním virtuálním prostředí projektu (`.venv` nebo `venv`),
pokud ho projekt má, takže vidí jeho závislosti. Bez něj je spustí interpret
Marvina a chybějící cizí závislost se ohlásí jako důvod selhání. Lint a typovou
kontrolu nabídne jen tehdy, když je nástroj nainstalovaný — detekovaná kontrola
tedy neselže už při startu.

**Stav projektu.** Panel **Průběh** vypíše detekované kontroly aktuálního
projektu ještě předtím, než kdy běžely, tlačítkem **Spustit kontroly projektu**
je všechny spustí bez modelu a výsledek uchová u projektu v
`.qwen/check-status.json`, takže přežije restart. Každý řádek ukazuje, zda
prošel nebo selhal, kdy běžel, a po najetí myší konec výstupu. **Nech agenta
opravit selhání** otevře v projektu chat ve Vývoji a zadá agentovi, ať kontroly
spustí, opraví co selhává a opakuje to, aniž by testy oslaboval. Obě tlačítka
srozumitelně oznámí, když projekt žádné detekovatelné kontroly nemá.

**Automatické commity úloh.** V dialogu projektu (třítečkové menu u výběru projektu)
přepínač **Automaticky commitnout každou dokončenou úlohu** způsobí, že každá
úspěšně dokončená úloha ve Vývoji nebo Počítači commitne právě své změněné
soubory — předmět z cíle úlohy, tělo z finálního souhrnu, závěr s odkazem zpět
do chatu. Přepínač je ve výchozím stavu vypnutý a Marvin nikdy nepushuje; v chatu
se zobrazí oznámení s hashem commitu.

Dokončená kontrola se zapíše do panelu. Pokud změněná úloha končí bez validace, dokončeného plánu nebo kontroly diffu, harness model jednou upozorní. Model užitečnou kontrolu provede, nebo vysvětlí, proč pro danou úlohu nemá smysl.

Finální kontrola je doporučení, ne omezení. Explicitní zadání uživatele na architekturu, formu, rozsah nebo single-file výsledek má přednost.

# 15. Ovládání počítače

Počítač přidává GUI nástroje ke kompletní sadě Vývoje.

## Cyklus

1. Model zavolá `screenshot`.
2. Obrázek se podle potřeby zmenší a přiloží.
3. Model určí prvky v souřadnicích obrázku.
4. Klikne, pohne myší, scrolluje, píše nebo stiskne klávesy.
5. Dalším screenshotem ověří výsledek.

Harness přepočítá souřadnice obrázku na skutečné rozlišení primárního displeje.

## GUI akce

- Screenshot a informace o obrazovce.
- Pohyb myši pro hover.
- Levé, pravé, prostřední kliknutí a dvojklik.
- Scroll na volitelné pozici.
- Přímé psaní ASCII nebo vložení Unicode/dlouhého textu přes schránku.
- Vypsat otevřená okna a vyfotit jedno z nich podle jména, i když ho zakrývá jiný
  program. Tak model sleduje program, který spustil, aniž by vám bral obrazovku:
  běžný screenshot ukazuje to, co je vpředu, což obvykle není testovaný program.
- Poslat klávesy přímo do jednoho programu podle titulku okna, bez přepnutí do
  popředí. Změřeno na zakrytém herním okně: stisky, uvolnění i kombinace jako
  Ctrl+S dorazí, zatímco okno, ve kterém pracujete, nedostane nic. Tak model
  ovládá program, který spustil, a vy můžete dělat něco jiného.
- Přepnout okno do popředí podle jména a obnovit ho, pokud bylo minimalizované.
  To je záloha pro programy, které čtou klávesnici přímo místo přes okenní zprávy
  a jde k nim dostat jen ve popředí — bere vám to obrazovku, takže model zkouší
  nejdřív cestu výše. Když systém přepnutí odmítne, model se to dozví, místo aby
  hlásil úspěch.
- Spustit program na SDL nebo pygame úplně bez okna, když jde o chování a ne
  o vzhled: kreslí do paměti, uloží snímek jako obrázek, na který se model
  podívá, a vaší obrazovky se nedotkne.
- Klávesy a kombinace jako Enter, Escape, Ctrl+S, Alt+F4 nebo Win+D. Klávesy
  odcházejí jako hardwarové scancody, které hry a další okna na SDL nebo
  DirectInput vyžadují: rozlišují klávesy podle scancodu a klávesu bez něj
  ignorují, což je důvod, proč takové okno dřív nereagovalo na nic. Klávesa se
  navíc chvíli drží stisknutá, aby neproletěla mezi dvěma dotazy okna. Když hra
  pořád nereaguje, lze si vyžádat delší podržení; pro vzácné okno, které to
  preferuje, zůstává k dispozici i starší způsob. Failsafe levého horního rohu
  platí pro oba.

## Failsafe

Rychlým přesunutím fyzického kurzoru do levého horního rohu primární obrazovky aktivujete PyAutoGUI failsafe a přerušíte GUI akce.

> VAROVÁNÍ: Počítač vidí obrazovku a může provádět destruktivní akce. Pro e-mail, platby, účty, mazání a citlivé workflow používejte Supervised autonomii.

# 16. Autonomie a potvrzování

| Úroveň | Chování |
|---|---|
| Supervised | Každý zápis, shell akce a GUI akce vyžaduje potvrzení; čtení pokračuje. |
| Semi | První WRITE akce v úloze vyžádá potvrzení; potom úloha pokračuje. |
| Auto | WRITE akce pokračují bez potvrzení. |

V produkci není limit agentních kroků.

Při potvrzení chat vypíše čekající akce a zobrazí **Povolit** a **Zamítnout**. Zamítnutí se vrátí modelu, aby mohl zvolit jiný postup.

Přesměrování, instalace balíčků, libovolný Python, kopírování, mazání, síťové zápisy, Git commit/push a smíšené příkazy se konzervativně považují za WRITE.

# 17. Terminálové UI a CLI

Instalátor přidá **Marvin (CLI)** do nabídky Start. Spouští `run_cli.bat` a interaktivní TUI.

| Příkaz | Účel |
|---|---|
| `/memory` | Zobrazit globální, režimovou a projektovou paměť. |
| `/model q2\|bonsai25\|q3\|q4\|q5\|qwen4_iq4\|qwen4_q5\|qwen27b_infernix\|mistral5_infernix` | Přepnout model a restartovat server. |
| `/work discussion\|research\|writing\|development\|computer` | Zvolit pracovní režim. |
| `/mode chat\|agent\|computer` | Legacy kompatibilní režimová zkratka. |
| `/autonomy supervised\|semi\|auto` | Nastavit potvrzování. |
| `/thinking auto\|xhigh\|medium\|low\|off` | Nastavit hloubku uvažování. |
| `/ws [cesta]` | Zobrazit nebo nastavit workspace. |
| `/img <cesta>` | Přiložit obrázek k dalšímu promptu. |
| `/screenshot` | Zachytit obrazovku. |
| `/new`, `/sessions`, `/load <id>` | Spravovat relace. |
| `/server status\|start\|stop` | Ovládat inference server. |
| `/help`, `/exit` | Nápověda a ukončení. |

Při potvrzení `y` povolí, `n` zamítne a `a` povolí zbývající WRITE akce v úloze. Ctrl+C přeruší generování.

# 18. Úložiště, zálohy a logy

| Cesta | Obsah |
|---|---|
| `runtime\models` | GGUF modely a vision projektory |
| `runtime\llama` | CUDA binárky `llama.cpp` |
| `runtime\workspace-settings.json` | Aktuální nastavení webového pracovního okna a poslední úspěšný model |
| `runtime\application.sqlite3` | Fronta úloh, trvalé události a registr souborů |
| `runtime\seppia` | Jádro Seppia (`cu134`) pro Qwen4-35B-A3B |
| `runtime\models\infernix` | Artefakty modelů Infernix (RTX řady 50) |
| `runtime\infernix` | Binárky a šablony jádra Infernix, připravené automaticky |
| `sessions\<id>` | Zprávy, přílohy, task state, research, komprese a exporty |
| `projects` | Projekty vytvořené aplikací |
| `projects.json` | Registr projektů |
| `memory` | Globální a režimová paměť |
| `<projekt>\QWEN_MEMORY.md` | Projektová paměť |
| `skills`, `user-skills`, `<projekt>\.qwen-skills` | Tři vrstvy skillů |

Zálohujte projektové adresáře, `sessions`, `memory`, `user-skills`, `projects.json` a stavové soubory v `runtime`. Starší `webui-state.json` slouží pro kompatibilitu a převzetí dřívějších voleb; hlavní UI používá `workspace-settings.json`.

## Kompletní offline záloha instalace

Aplikace umí vytvořit přenosnou instalační zálohu přímo ze souborů, které už jsou na tomto počítači. Otevřete **Nastavení > Data a zálohy**, zvolte **Vytvořit zálohu** a vyberte nadřazený adresář, ideálně na jiném disku. Vznikne časově označená složka `QwenHarness-Offline-Backup-*`, která obsahuje:

- Všechny kompletní modely a vision projektory z `runtime\models`.
- Nainstalované `llama.cpp` a CUDA runtime z `runtime\llama`.
- Aktuální výběr modelů a `requirements.txt`.
- Kopii Python balíčků, které už jsou nainstalované v `.venv`.
- Odpovídající Setup.exe, pokud je dostupný v aktuálním build adresáři; verze 1.8 přednostně přikládá Full s vlastním Pythonem.
- `manifest.json` s velikostí a SHA-256 hashem každého zálohovaného souboru.

Modely, runtime i Python závislosti se kopírují přímo z aktuálního adresáře Marvin. Při tvorbě zálohy se nic z toho znovu nestahuje. Je potřeba přibližně tolik volného místa, kolik zabírá nainstalovaný runtime; operace může trvat, protože se každý soubor kontrolně hashujete.

## Instalace z offline zálohy

1. Zkopírujte celou offline složku, včetně `manifest.json`, `payload`, `python-dependencies` a přiloženého instalátoru. Kompletní balíček se všemi současnými modely potřebuje přes 200 GB místa.
2. Spusťte přiložený **Full** instalátor. Obsahuje vlastní Python a nevyžaduje jeho samostatnou instalaci. Jen pokud používáte **Minimal**, musíte mít 64bitový Python 3.12 připravený předem.
3. Použijte jednu z možností:
   - Pokud je Setup.exe uvnitř zálohy vedle `manifest.json`, spusťte ho přímo tam; zálohu rozpozná automaticky.
   - Položte zálohu vedle Setup.exe a přejmenujte ji přesně na `QwenHarness-Offline-Backup`; instalátor ji rozpozná automaticky.
   - Nainstalujte Marvin, v nabídce Start spusťte **Instalace z offline zálohy** a vyberte složku zálohy.
4. Když instalátor rozpozná zálohu vedle sebe, první příprava použije místní obnovu přednostně. Úplná obnova přenese všechny modely obsažené v balíčku, včetně Qwen4-35B-A3B, modelů Infernix a jejich jader, a kontroluje jejich SHA-256. Výběr modelů v průvodci řídí případné další stahování.
5. Příkaz **Instalace z offline zálohy** v nabídce Start také obnovuje místní data přednostně. Běžné nastavení bez této volby používá internet a zaregistrovanou zálohu jako náhradní zdroj. Pokud součást není ani místně, dokončení vyžaduje její získání.

Tlačítkem **Použít jako zálohu** zaregistrujete složku pro případ budoucího selhání downloadu, **Ověřit SHA-256** zkontroluje každý soubor podle manifestu a **Zapomenout výběr** tuto pojistku vypne. Výběr zálohy nezakazuje přístup k internetu. Setup.exe, `manifest.json`, `README-OFFLINE.txt`, `requirements.txt`, `python-dependencies` a `payload` musí zůstat společně v jedné záložní složce.

Offline instalační záloha neobsahuje chaty, projekty, paměť ani osobní skills. Tato nenahraditelná uživatelská data zálohujte samostatně podle seznamu výše.

| Log | Použití |
|---|---|
| `runtime\launcher.log` | Launcher a start aplikace |
| `runtime\app.log` | Nativní aplikace a crashe |
| `runtime\webapp.log` | Web UI a Python chyby |
| `runtime\llama-server.log` | Model, kontext, CUDA, inference a timing |
| `runtime\seppia-server.log` | Načítání a inference Seppia (Qwen4-35B-A3B) |
| `runtime\infernix-server.log` | Načítání a inference Infernix (Qwen 27B NVFP4 / Mistral 5 Nano, RTX řady 50) |

# 19. Řešení problémů

## Server nestartuje

Otevřete **Nastavení > Model a zařízení**, přečtěte hlášení a zkuste restart. Ověřte kompletní model, kompatibilní NVIDIA ovladač a volnou paměť. Velké MoE modely (např. Mistral 5 Nano nebo 12–16 GB profily Qwen4) využívají i systémovou RAM; další velké otevřené programy zmenšují, co mohou použít, a Seppia i Infernix vyžadují ovladač NVIDIA 580 nebo novější. Podrobnosti jsou v `runtime\llama-server.log`, u Seppie v `runtime\seppia-server.log` a u Infernixu v `runtime\infernix-server.log`.

## Chybí model nebo projektor

Spusťte **Instalace prostředí a modelů** z nabídky Start. Hotové soubory se přeskočí a podporovaný nedokončený download se obnoví.

## Port Web UI je obsazený

Launcher najde blízký volný port nebo znovu použije existující Marvin Web UI. URL je v `launcher.log`.

## Dlouhý chat je pomalý nebo přetekl

Zkontrolujte kontext, použijte Q5/Q8 192k nebo Q4/Q8 256k, ručně komprimujte, předejte do nového chatu nebo odstraňte nepotřebné pins/obrázky. Agent při overflow jednou automaticky komprimuje a zopakuje request.

## UI vypadá zamrzle

Sledujte fázi a uplynulý čas: může probíhat stahování, kontrola vah, zpracování dlouhého vstupu, thinking nebo nástroj. U velkých modelů (např. Mistral 5 Nano) může první zpracování dlouhého vstupu trvat desítky sekund. **Zastavit úlohu** ukončí aktuální požadavek; samostatný proces na pozadí zastavte v **Průběh > Procesy**. Modelový server se zastavuje zvlášť v **Model a zařízení**.

## Izolovaný browser nestartuje

- Microsoft Edge musí být nainstalován ve standardním umístění Windows.
- Po upgradu spusťte opravu/aktualizaci prostředí, aby se nainstaloval Python Playwright.
- Session je headless a nepoužívá běžné Edge/Chrome okno uživatele.

## Obnovení po restartu

V **Rozpracovaná úloha** zvolte **Pokračovat v úloze**. Podle možnosti se obnoví pending potvrzení, částečný text, journal a procesní metadata.

## Kde je PDF/DOCX

S projektem v `<projekt>\exports`, bez projektu v `sessions\<id>\exports`. Exportovaný soubor najdete také v pravé záložce **Výsledky**.

## Jazyk se nezměnil celý

Použijte **Nastavení > Vzhled a jazyk**. UI se přepne přímo a zachová chat. Nativní launcher může vyžadovat restart. Uložená UI volba má přednost před jazykem instalátoru.

# 20. Reference nástrojů

Nástroje běžně požadujete přirozeným jazykem. Související akce jsou pro úsporu kontextu sloučené do kompaktních nástrojů, přičemž starší názvy zůstávají nadále funkční jako zpětně kompatibilní aliasy.

## Všechny režimy

| Nástroj | Schopnost |
|---|---|
| `memory` | Ukládat, upravovat (`replace`), mazat (`remove`) a číst tři vrstvy paměti. |
| `web_search`, `web_fetch` | Hledat a číst veřejný web/dokumenty. |
| `manage_context` | Zkontrolovat stav kontextu a připínat či odepínat soubory v chatu. |
| `list_project_documents`, `read_project_document` | Katalog a čtení dokumentů. |
| `list_skills`, `read_skill` | Katalog a načtení skillů. |
| `export_document` | Export Markdown, DOCX nebo PDF. |
| `list_dir`, `read_file` | Procházet adresáře a číst rozsahy textu. |
| `search_files`, `find_files` | Rychlé literal/regex hledání a glob souborů. |
| `write_file`, `apply_patch` | Vytvářet a atomicky upravovat text s diffem a kontrolou syntaxe. |
| `make_directory`, `move_file`, `delete_file` | Strukturované změny s rollbackem. |
| `list_task_changes`, `undo_task_changes` | Task journal a rollback. |
| `view_image` | Vizuální analýza lokálního obrázku. |

## Sledování dokumentu, který se právě píše

V seznamu **Změněné soubory** má dokument, kterého se úloha dotkla, druhé tlačítko
vedle zobrazení rozdílů. Otevře dokument vysázený a **drží ho aktuální, zatímco
model píše**: náhled soubor znovu načítá a překresluje jen tehdy, když se obsah
opravdu změnil, takže neproblikává.

Tlačítko se objeví u toho, co jde vysázet — Markdown, text, DOCX, PDF, HTML, CSV
a tabulky. Zdrojový kód a binární soubory nemají co ukázat, takže u nich zůstává
jen zobrazení rozdílů.

To je odpověď na jedinou otázku, kterou režim Psaní během práce neumělo
zodpovědět: jak to teď vypadá.

## Psaní, Vývoj a Počítač

| Nástroj | Schopnost |
|---|---|
| `task_plan` | Číst, nastavit, aktualizovat kroky a zapisovat kontroly do plánu úlohy. |

## Vývoj a Počítač

| Nástroj | Schopnost |
|---|---|
| `project_info` | Mapa repozitáře, hierarchické instrukce a detekované kontroly projektu. |
| `start_project_check` | Spuštění primární nebo vybrané projektové kontroly. |
| `find_symbol`, `document_symbols`, `find_references` | Deklarace, symboly dokumentu a rychlá použití. |
| `browser_inspect` | Otevřít, udělat snapshot, číst konzoli/síť, screenshot nebo zavřít izolovaný Edge. |
| `browser_interact` | Klikat, vyplňovat, vybírat, stisk kláves, hover, scroll, upload/download a viewport. |
| `git_status`, `git_diff`, `git_commit` | Lokální Git operace bez automatického push. |
| `run_command` | Krátký Bash, PowerShell nebo cmd příkaz. |
| `start_command`, `poll_command`, `send_stdin`, `terminate_command` | Persistentní procesy na pozadí. |

## Počítač

| Nástroj | Schopnost |
|---|---|
| `screenshot`, `get_screen_info` | Obrazovka a souřadnice. |
| `move_mouse`, `click`, `scroll` | Myš a scrolling. |
| `type_text`, `press_key` | Text, klávesy a kombinace. |

# 21. Praktické příklady

```text
Diskuze: Porovnej tyto dva produkční postupy bez coding procedur.

Výzkum: Prozkoumej současný stav virtual production stages. Zachovej rozpory,
uveď nejistoty a vyexportuj finální syntézu jako PDF.

Psaní: Přečti treatment v projektu, přepiš druhý akt ve stejném hlasu a ulož DOCX.

Vývoj: Projdi repozitář, reprodukuj chybu, oprav příčinu, spusť testy a shrň změny.

Paměť: Zapamatuj si pro tento projekt, že rendery patří do D:\Show\Delivery.

Připnutí: Připni docs\ARCHITECTURE.md pro tento chat.

Počítač: Udělej screenshot, změň požadované nastavení a ověř výsledek dalším screenshotem.

Export: Ulož existující odpověď jako PDF. Neprováděj nový výzkum.
```

# 22. Provozní omezení

## Trvalé hranice produktu

Následující funkce jsou **výslovně mimo tento produkt a nikdy nebudou přidány**,
pokud vlastník osobně nezmění toto produktové rozhodnutí:

- Language servery nebo distribuční/runtime vrstva LSP. Určeným řešením je vestavěný
  lehký symbolový index.
- Persistentní interaktivní terminál jako hlavní workflow. Shell zůstává záložní nástroj.
- Paralelní modeloví agenti, subagenti nebo multi-model orchestrace. GPU používá jeden
  lokální model a pracuje sekvenčně.
- Kontext s jedním milionem tokenů. Kontext zůstává v praktických profilech lokální GPU.
- Obecný plugin host, MCP ekosystém nebo široký integrační framework.

Tyto body do Marvin nepatří. Nejsou odloženým roadmap backlogem.

- Jeden velký model zabere téměř celou GPU, proto je inference jednoslotová.
- Čtecí nástroje a procesy na pozadí mohou běžet souběžně.
- Přepnutí modelu/KV restartuje server a dočasnou prompt cache, nikoli historii.
- Kontextová čísla jsou odhady; tokenizace a cena obrázků závisejí na modelu.
- Model se může mýlit; ověřovací nástroje nezaručují správnost.
- Computer mode pracuje s primárním monitorem a viditelným UI.
- Web může selhat na login walls, JavaScript-only webech, CAPTCHA nebo blokovaných downloadech.
- Veřejné skills před instalací zkontrolujte, protože ovlivňují postup modelu.
- Git commit zůstává lokální bez výslovného požadavku na push.
- Pravidelně zálohujte nenahraditelné projekty a relace.

# 23. Rozšířené pracovní operace

## Čtení celých dokumentů

Modelu můžete zadat konkrétní stránku PDF, blok DOCX, list a oblast Excelu nebo rozsah řádků CSV. Čtecí nástroj vrací také údaj pro navazující část, takže se práce nemusí zastavit na prvních sto řádcích. Excel umí zobrazit uložené hodnoty nebo vzorce; čtecí nástroj sám nepřepočítává vzorce.

Skenované stránky PDF a diagramy lze přes `view_document_page` vykreslit a prohlédnout aktivním modelem s vision. Existující Word soubor upravuje `edit_word_document` se zachováním odstavců, tabulek a stylů textových úseků.

## Dohledání původního kontextu

Komprese odpovídá režimu Diskuze, Výzkum, Psaní, Vývoj nebo Počítač. Zpracují se všechny části vstupu a mezisouhrny se ukládají. Původní zprávy lze dohledat přes `search_chat_history` a `read_chat_history`, i když už nejsou v aktivním kontextu.

Výzkum ukládá průběžné poznámky k důkazům. Po přerušení je syntéza může znovu použít. Citace otevře text původního zdroje; nalezené, ale nenačtené položky zůstávají viditelné bez filtru důvěryhodnosti.

## Body obnovy

Otevřete **Výsledky > Body obnovy** nebo použijte `/checkpoint název`. Bod zachytí pracovní soubory, nikoli generované závislosti nebo modely a runtime. Úlohový snapshot eviduje také změny provedené příkazy modelu. **Obnovit** oznámí konflikt s pozdější úpravou a nepřepíše ji tiše. Částečné selhání se neoznačí za kompletní obnovení.

Tlačítko porovnání u bodu obnovy vypíše všechno, co se v projektu od jeho pořízení změnilo — upravené, smazané i nově vzniklé soubory — a každý řádek otevře prohlížeč rozdílů proti uložené verzi. Nevyžaduje to žádnou činnost modelu, takže bod obnovy slouží i k revizi vlastních úprav. Soubor vzniklý až po bodu obnovy za sebou uloženou verzi nemá: lze ho zobrazit, ale ne vrátit.

## Přenos projektu

Použijte **Nastavení > Data a zálohy > Exportovat projekt**. ZIP zahrnuje projektové soubory, projektovou paměť a skilly, historii chatů, přílohy a odkazy na rozhodnutí. **Importovat projekt** vytvoří nový adresář a nové identifikátory chatů a upraví uložené cesty příloh i odkazy na původní konverzace.

Projektový archiv je oddělený od zálohy modelů a runtime. Ta nadále funguje jako pojistka po selhání internetového zdroje; lze ji zvolit i přímo pro offline instalaci.

## Vývoj ze zdrojů a vydání

Běžný uživatel volí Minimal nebo Full; Full obsahuje Python 3.12 i závislosti. Node.js není nutný pro provoz aplikace. Vývojář sestaví frontend příkazy `npm --prefix frontend ci` a `npm --prefix frontend run build`. Python obsluhuje výsledný adresář `ui_dist`. Ověřené Windows verze balíčků drží `requirements-windows-py312.lock`.

Pracovní plocha je jediné rozhraní. Původní Gradio bylo ve verzi 1.16.0 odstraněno i se závislostí, kterou potřebovalo.
