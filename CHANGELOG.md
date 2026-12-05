# Changelog

All notable changes to `lovarch-cli` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.13.0] — 2026-12-05

### Added
- **Unità imperiali (piedi/pollici, sq ft).** Chi sceglie «Imperiale» nel profilo Lovarch ora legge e digita in piedi, pollici e ft² anche nel CLI; il dato salvato resta metrico (si converte solo all'ingresso e all'uscita). Con il metrico non cambia niente.
  - Flag globale **`--units metric|imperial`** (come `--lang`) e `LOVARCH_UNITS`; senza flag vale la preferenza del profilo (`cli-user-context`), senza login il metrico.
  - **`cad genera`** in imperiale: DXF in pollici (`$INSUNITS = 1`), quote in piedi-pollici (12'-6"), etichette e cartiglio in sq ft, barra di scala 0–16 ft, scala predefinita 1/8" = 1'-0", appartamento tipo in piedi tondi. Il terminale mostra L/H in ft-in e la superficie in sq ft. `--rooms` accetta `width_ft`/`height_ft` (anche `12'6"`); `--brief` chiede il layout in piedi.
  - **`cad ifc`**: `--height 9ft` / `8'6"` / `270 cm` (numero nudo nella tua unità), `--rooms` in piedi; superficie in sq ft.
  - **`crea progetto --sqft 860`** (salvato in m²); `--mq` accetta anche «860 sq ft». **`dati progetto`** mostra la superficie in sq ft.
  - **Agenti** (`agent`, `progetto interni`, workflow) e **skills** (interior-designer, capitolato, progetto, direzione-lavori): in imperiale scrivono le misure in piedi/pollici e ft²; i dati del modello CAD/BIM arrivano in sq ft (con i m² tra parentesi).
  - **`verifica dati-modello`** riconosce le voci in sf/sq ft/ft² (convertite in m² prima del confronto) e in imperiale riporta in sq ft; **`verifica accessibilita`** tiene il limite di legge in metri (DM 236/89) e cita anche la conversione in piedi/pollici.

### Technical
- `lovarch_cli/units.py`: risoluzione dell'unità (flag > env > `cli-user-context` > metrico, best-effort: un errore di rete non blocca il comando), parsing (`12'6"`, `9 ft`, `860 sq ft`, `1,200 sqft`) e formattazione (`12'-6 1/2"`, `1,076 sq ft`). `get_user_context` accetta `timeout`.
- DXF imperiale: `DIMLUNIT = 4` con 1/16" e `$DIMLFAC = 1` (il setup di ezdxf mette 100, metri → cm); ezdxf non formatta le unità architettoniche, quindi la quota viene disegnata col testo ft-in e poi riportata a «misurata» (`<>`), così resta associativa nel CAD. Il DXF metrico è identico, entità per entità, a quello di prima.

## [0.12.3] — 2026-10-18

### Changed
- **L'indirizzo dell'API è ora `https://api.lovarch.com`**, un dominio di Lovarch, invece dell'indirizzo del server (`*.supabase.co`). Quando il server è passato da San Paolo a Londra, le installazioni con il vecchio indirizzo hanno continuato a chiamare il server vecchio: con un dominio nostro, il prossimo trasloco non richiede un aggiornamento del CLI. Funzioni, dati e accesso passano tutti da lì. Per saltare l'inoltro: `LOVARCH_API_URL=https://bmjmlugriutujmfbdzst.supabase.co`.

## [0.12.2] — 2026-10-10

### Added
- **`lovarch api` — qualsiasi operazione della piattaforma dal terminale.** La stessa superficie del connettore MCP di Claude e ChatGPT (Progetta, Progetti, CRM, Finanze, proposte, file, immagini, video, social, sito, ArchChat…): `lovarch api azioni` elenca le operazioni, `lovarch api call <azione> chiave=valore` le esegue (`--json` per i parametri complessi, `--wait` aspetta la fine dei job, `--raw` per gli script).
- **`--file campo=percorso`**: carica un file locale e lo passa all'operazione. Le piante del Progetta vanno nella cartella del progetto (con `project_id`; senza, nella bozza da passare a `create`) con il tipo che il server accetta (DWG/IFC/docx compresi); le presentazioni e i riferimenti nel deposito privato del workspace, cancellati dopo l'uso.
- **`lovarch proposte`** — `elenco` (con il link del cliente), `migliora FILE` (un PDF o PowerPoint diventa una proposta Lovarch, con lo stesso lettore dell'app: testo, foto e struttura; `--max-crediti` è il tetto), `pdf ID` (16:9 o `--a4`) e `stato JOB`.

## [0.12.1] — 2026-10-10

### Changed
- **Il server di Lovarch è passato da San Paolo a Londra.** L'indirizzo predefinito dell'API (`LOVARCH_API_URL`) e la chiave pubblica anon ora puntano al progetto di Londra (`bmjmlugriutujmfbdzst`), più vicino agli studi europei. Le versioni precedenti continuano a funzionare per qualche tempo grazie all'inoltro dal vecchio indirizzo, ma conviene aggiornare con `brew upgrade lovarch-cli`. Se il CLI chiede di accedere di nuovo, è normale: le sessioni del vecchio server non valgono sul nuovo.

## [0.12.0] — 2026-09-28

### Security
- **`lovarch signup` ora conferma l'email con un codice di 6 cifre.** Finora il server emetteva il token per qualunque email che avesse già una registrazione CLI (il percorso per chi aveva perso `~/.lovarch/credentials.json`) senza verificare che l'email fosse davvero tua — e con quel token si poteva cancellare l'account di un altro con `lovarch account delete`. Adesso, dopo i dati, il server manda un codice via email: il CLI lo chiede nel terminale e solo dopo la conferma (`cli-signup-verify`) salva il token. Il codice vale 15 minuti e ha 5 tentativi; un codice di formato sbagliato non consuma tentativi.
- Le versioni precedenti del CLI non ricevono più un token da `cli-signup`: il server risponde con l'istruzione `brew upgrade lovarch-cli`.

### Technical
- `cli-signup` riceve `verification: "email_code"`; `verify_email_code()` chiama `cli-signup-verify` con `{email, code, language}`. Se il server risponde ancora col token diretto (prima del deploy), il CLI lo accetta com'era.

## [0.11.0] — 2026-08-18

### Added
- **`lovarch workspace` — scegli in quale studio stai lavorando.** Chi collabora con più studi ha più workspace: il proprio e quello di ognuno che lo ha invitato. Il workspace attivo decide **di chi sono i dati** che leggi e scrivi e **da chi escono i crediti** — ma finora il terminale lo ereditava in silenzio dall'app: cambiarlo lì cambiava quello che il CLI faceva alla chiamata dopo, e da qui non c'era modo né di vederlo né di sceglierlo.
  - `lovarch workspace` (o `workspace list`) elenca i workspace e segna l'attivo con ●
  - `lovarch workspace use "<nome>"` — accetta nome parziale, email o uuid; `personal` torna al tuo
  - `lovarch workspace status` — solo l'attivo, utile negli script
- **Scelta del workspace subito dopo `lovarch login`** (premium): se l'account ha più di un workspace, il CLI chiede in quale lavorare. Saltabile con invio. Chi ne ha uno solo non vede niente.
- **I comandi `crea …` stampano `workspace: <nome>`** dopo il risultato — solo a chi ha più di un workspace, perché per chi ne ha uno sarebbe rumore su ogni comando. Creare un lead nello studio sbagliato è silenzioso e si scopre giorni dopo.

### Technical
- `LovarchAiGateway.workspace(action, **params)` → `api-v1` op `workspace.*`, lo STESSO core della tool MCP `lovarch_workspace` (`_shared/workspaceTool.ts`). Nessuna logica di workspace duplicata nel CLI.
- Lato server la precedenza è **pin della credenziale > contesto globale > personale**. Con la sessione premium del CLI il cambio vale per l'account (come il selettore dell'app); una chiave `lvk_` resta invece fissata sul suo workspace — è il modello "una chiave per cliente", per chi gestisce più studi e non vuole che uno script segua i cambi fatti da altri.
- Il picker del login è best-effort per costruzione: a quel punto il login è già riuscito e salvato, quindi un errore del picker non può romperlo.

## [0.10.0] — 2026-07-22

### Added
- **`lovarch crea` — il CLI adesso SCRIVE nel tuo account Lovarch** (finora scriveva solo creazioni: render, logo, agent run; i dati di gestione erano in sola lettura). 11 comandi, gli stessi 11 write del connettore MCP, senza aprire l'app:
  - CRM: `crea lead` · `crea task` · `crea proposta` · `crea contratto` · `aggiorna lead-stato`
  - Progetti: `crea progetto` · `crea fornitore`
  - Soldi: `crea spesa` · `crea entrata` · `crea categoria`
  - Marketing: `crea audience` · `crea campagna`
- La transazione finanziaria è esposta come due comandi parlanti (`spesa` = uscita, `entrata` = income) invece di un flag `--type`.
- Nessun credito addebitato (sono i tuoi dati). Scrittura owner-scoped lato server: un membro del team scrive nell'account del titolare, con il suo permesso di modifica.

### Technical
- Nuova EF `cli-write` (progetto Lovarch) — wrapper fino su `_shared/connectorWrite.ts`, lo STESSO core già usato da `mcp-server` e `api-v1`. Zero regole di scrittura duplicate: validazione per campo, permessi e INSERT owner-scoped restano nel `ACTION_REGISTRY`.
- `LovarchAiGateway.write(action, **params)` → `/functions/v1/cli-write`. Gli errori del server (`missing_field` + `field`, `rate_limited`) arrivano leggibili all'utente.
- Rate limit ereditato dal core: 120 scritture/ora per titolare.

## [0.8.0] — 2026-07-15

### Added
- **5 agenti specialisti di contenuto** (Agenti Studio, derivati dal squad Creative Studio, pattern agente+skills): `@lovarch-hook-strategist` (primi 0-3s, hook A/B), `@lovarch-screenwriter` (script + parlato TTS con framework RMBC/StoryBrand/McKee + audio tags), `@lovarch-storyboard-artist` (decomposizione in piani + continuità 180°/identity lock), `@lovarch-visual-director` (fotorealismo camera/lente/film stock + coerenza), `@lovarch-editorial-strategist` (pilastri, calendario, repurposing). Il `@lovarch-content-chief` ora delega a loro. Nessun brand ArchPrime; il dolore/pubblico viene dal `lovarch_context` + CRM del cliente.

## [0.7.1] — 2026-07-15

### Added
- **`lovarch mcp connect`** — collega Claude Code al MCP remoto in un comando (crea la chiave `lvk_` e la registra da solo, senza copia-incolla). Connessione permanente (la chiave non scade), a differenza dell'OAuth del browser che scade ogni ora.

## [0.7.0] — 2026-07-15

### Added
- **Subagent Lovarch per Claude Code (`lovarch agents`).** Nuovo pilastro: subagent installati in `~/.claude/agents` (sync automatico all'avvio, come le skill). Due agenti ufficiali:
  - **`@lovarch-content-chief`** — direttore creativo: riceve il brief, legge il contesto, stima i crediti PRIMA, dirige gli specialisti/skill (reel, video, carosello, storyboard, render, post, voce, branding) e consegna. È il "regista" che orchestra le skill di contenuto.
  - **`@lovarch-squad-creator`** — il costruttore self-service: aiuta il cliente a **creare, salvare e migliorare i PROPRI agenti e skill** su misura per il suo studio, con tono per non-programmatori (intervista sul metodo, 4 fasi). Segue il pattern "un agente carica più skill": precarica **`lovarch-crea-skill`** (craft per scrivere una skill dal processo dell'utente) e **`lovarch-crea-agente`** (craft per scrivere un agente che orchestra skill). 16 skill totali.
- **Crea i tuoi**: `lovarch agents new <nome>` e `lovarch skills new <nome>` generano lo scheletro (frontmatter valido) nel posto giusto. `lovarch agents list` elenca ufficiali + tuoi.
- **Sync manifest-guarded**: gli agenti/skill creati dall'utente sono SUOI — un `brew upgrade`/aggiornamento non li tocca né li cancella mai (il sync agisce solo sui file ufficiali, tracciati in `~/.lovarch/.agents-manifest.json`; rimuove solo gli agenti ufficiali ritirati). Opt-out: `LOVARCH_NO_AGENTS_SYNC=1`.

## [0.6.0] — 2026-07-15

### Added
- **7 nuove skill di contenuto per il conector Lovarch** (Creative Studio per i clienti): `lovarch-video`, `lovarch-storyboard`, `lovarch-carosello`, `lovarch-reel`, `lovarch-voce`, `lovarch-branding`, `lovarch-post`. Ognuna unisce il CRAFT (Seedance 2, linguaggio di camera, continuità, hook, narrativa) con le tool MCP del conector: il modello scrive la regia (zero crediti), la piattaforma genera sull'account del cliente (crediti + galleria). 14 skill totali.

## [0.5.0] — 2026-07-14

### Added
- **`lovarch credits`.** Non c'era modo di vedere il saldo dal terminale: l'unico segnale era un 402 a operazione già fallita. Ora `lovarch credits` mostra saldo e uso del mese, e `--required N` verifica (exit 1) se copre un'operazione. La logica esisteva già (`cli-credits-check`), mancava il comando.
- **Avviso di versione nuova.** Il CLI non aveva nessun update-check: chi installava una volta restava fermo per sempre. Ora, 1×/24h (timeout 2s, silenzioso se fallisce, cache in `~/.lovarch/.update-check`), avvisa se c'è una release più recente. Opt-out: `LOVARCH_NO_UPDATE_CHECK=1`.

### Fixed
- **`lovarch dati clienti` mostrava una colonna fantasma.** "Azienda" veniva dal campo `company`, che nella tabella `leads` **non esiste**: usciva sempre "—" e il backend andava in errore 500 selezionandola (corretto lato piattaforma il 14/07). Ora la tabella mostra Email e Telefono.
- **Timeout senza spiegazione.** Un `ReadTimeout` diventava un messaggio di rete generico, senza dire che l'operazione poteva essere ancora in corso né dove guardare. Ora indica `lovarch media list` / `lovarch jobs list` e ricorda che i crediti addebitati senza risultato vengono rimborsati. Nessun retry automatico: ripetere una chiamata che addebita rischierebbe il doppio addebito.
- **User-Agent e `cli_version` erano fissi a `0.1.0`** in `api.py`, `session.py` e `signup.py` — la telemetria lato piattaforma vedeva la versione sbagliata da mesi. Ora seguono `__version__`.

### Changed
- **`lovarch mcp serve`**: le instructions dichiarano la versione reale del CLI (FastMCP non espone `version` nel costruttore, quindi `serverInfo.version` resta quello della libreria).
- **Documentazione allineata al codice**: rimosso il fantasma `lovarch run` (rimosso nella 0.3.4) dalla guida per persona e dal docstring di `config_store.py`; README: 18 tool MCP (erano dichiarati 15), conteggio test reale.

## [0.4.7] — 2026-07-08

### Changed
- **Pagine di login ridisegnate col brand Lovarch.** Le schermate che il browser mostra durante `lovarch login --premium` (successo e errore, servite da `local_server.py`) ora hanno l'identità Lovarch: simbolo (SVG inline), oro del brand, tipografia Outfit/DM Sans — e **una sola lingua** (quella del CLI, `it/pt/en/es`), non più italiano + inglese insieme. La pagina di errore mostra il codice d'errore reale.

## [0.4.6] — 2026-07-08

### Fixed
- **Onboarding free rotto.** Dopo `lovarch signup` i "prossimi passi" indicavano `lovarch init` / `audit` / `run` — comandi **rimossi** nel refactor: vicolo cieco. Ora guidano alle azioni free reali: `lovarch skills install`, `lovarch cad genera`, `lovarch verifica misure`. CTA di upgrade → `app.lovarch.com/settings/credits` (Lovarch Premium).

### Added
- **I lead del CLI arrivano nel CRM.** Il `lovarch signup` (free) ora specchia il lead nel CRM ArchPrime (PrimeTeam), attribuito alla campagna **LOVARCH_CLI**, così il funnel di vendita li nutre (lato server: EF `cli-signup` → `cli-lead-ingest`).

## [0.4.5] — 2026-07-08

### Fixed
- **Link rotti verso pagine 404.** Audit di tutti i link del CLI (smoke test reali nel browser): diversi puntavano a pagine inesistenti. Corretti verso le rotte reali:
  - upgrade + ricarica crediti: `/cli-upgrade` e `/credits` (404) → **`/settings/credits`** (pagina reale con piani + acquisto crediti);
  - cancellazione account: `/settings/account/delete` (404) → **`/settings`**;
  - Termini di servizio (signup): `/legal/cli-tos` (404) → **`https://lovarch.com/terms-of-service`** (pagina reale);
  - rimosso il promo del **corso** (`/corso` era 404 su entrambi i domini — la pagina non esiste);
  - "Powered by" → `https://lovarch.com` (sito pubblico).

  Link verificati OK e lasciati invariati: login `/cli-auth`, dashboard `/settings/credits`, MCP `mcp.lovarch.com/mcp`, GitHub releases, Supabase API.

## [0.4.4] — 2026-07-08

### Fixed
- **Login apre il dominio sbagliato.** `lovarch login --premium` (e tutti i redirect del CLI) aprivano `lovarch.com` (sito marketing) invece di `app.lovarch.com` (l'app dove vive `/cli-auth`). Ora tutti i redirect — login, upgrade (`/cli-upgrade`, `/settings/credits`), signup ToS, cancellazione account, ricarica crediti, "Powered by", corso — puntano ad `app.lovarch.com`.

### Changed
- Il dominio web è ora centralizzato in `config.DEFAULT_WEB_URL` (single source of truth, così non può più divergere tra login/upgrade/signup) ed è sovrascrivibile con `LOVARCH_WEB_URL` per ambienti di staging/preview.

## [0.4.3] — 2026-07-08

### Added
- **Skill Lovarch automatiche** — al primo comando `lovarch` le skill (`/lovarch-*`) si installano da sole in `~/.claude/skills` e si aggiornano a ogni upgrade del CLI (versione allineata al bundle). Idempotente e version-gated (stamp in `~/.lovarch`), self-healing se la cartella viene rimossa, non invasivo (salta se non usi Claude Code), best-effort (non rompe mai un comando). Opt-out con `LOVARCH_NO_SKILLS_SYNC=1`. `lovarch skills install` resta per forzare/scegliere il target.

## [0.4.2] — 2026-07-08

### Changed
- **`lovarch cad floorplan` — planta DXF di qualità professionale.** Il generatore di floorplan ora cattura il valore del DWG editabile senza Design Automation né costi Flex:
  - cotas DIMENSION reali (linee di richiamo + frecce) per ambiente + catena totale;
  - pareti a doppia linea (spessore), boundary esterno doppio;
  - arco di apertura della porta (quarto di cerchio) + anta;
  - finestra a doppia linea con davanzale;
  - barra di scala (0–5m) + freccia nord con punta;
  - cartiglio CNAPPC con cornice, titolo e 2 colonne separate da divisore.

  Round-trip mantenuto: il default a 7 ambienti passa `verifica misure` (9/9 layer ISO); DXF tradotto in SVF2 e renderizzato nel viewer `/cad`.

## [0.4.1] — 2026-07-04

### Added
- **`lovarch agent run --cad <id>`** — computo/capitolato usano le QUANTITÀ REALI estratte da un modello CAD/BIM (aree per ambiente, superficie totale, materiali via Autodesk Model Derivative), non stime. `@computo-engineer` e `@capitolato-writer` ora ragionano sul modello.
- **`lovarch verifica dati-modello <computo> --cad <id>`** — cross-check deterministico (gratis): confronta le quantità a mq del computo con la superficie reale del modello; segnala quantità impossibili (più pavimento dell'intero appartamento).

### Changed
- `cad ifc` ora allega Pset_SpaceCommon + Qto_SpaceBaseQuantities (nome/area/altezza) a ogni IfcSpace — l'IFC ha dati leggibili da Revit/ArchiCAD/BIM, non solo geometria.

## [0.4.0] — 2026-07-04

### Added
- **Dati bidirezionali col tuo account Lovarch**: `lovarch media` (list/download/worlds/cad — la galleria nel terminale, download degli asset originali) e `lovarch dati` (progetti/progetto/finanze/prezzario/clienti/contratti, sola lettura, gratis).
- **Tutto ciò che generi dal terminale appare nell'app**: le immagini di `cli-ai-generate`/MCP ora persistono nella galleria; gli elaborati degli agenti e i dossier si salvano nell'account (`--save`, DEFAULT ON → progetto "Documenti CLI") e si riscaricano con signed URL.
- **`lovarch do world`** — mondo 3D navigabile (WorldLabs Marble 1.1) da testo o da un'immagine della tua galleria. 1200 crediti, rimborso automatico, appare anche nell'app (/mondi).
- **`lovarch cad view`** — carica DWG/DXF/RVT/IFC (upload diretto al S3 Autodesk, nessun limite via EF), traduzione SVF2 (RVT/IFC/NWD 1500 cr · DWG/DXF 300 cr) e viewer Autodesk nell'app (/cad/<id>).
- **`lovarch cad ifc`** — export BIM **IFC4 reale** (IfcSpace per ambiente + pareti, geometria estrusa): deterministico, gratis. Extra opzionale `pip install 'lovarch-cli[ifc]'`.
- **4 agenti nuovi (17 totali)**: `@studio-advisor` (analizza i DATI REALI dello studio — finanze/progetti/CRM), `@pratiche-writer` (bozza CILA/SCIA), `@gare-tender` (analisi bando D.Lgs 36/2023 con GO/NO-GO, usa `--file` per allegare il disciplinare), `@stime-immobiliari` (estimo MCA advisory).
- **`lovarch progetto completo --interactive`** — fase 0: il chief chiede i dati mancanti PRIMA di pianificare; il piano ora è **data-aware** (tiene conto di progetti/CRM/prezzario presenti nell'account).
- `lovarch agent run --file` — allega un documento (.pdf/.md/.txt) al brief.
- MCP locale: tools `lovarch_data` e `lovarch_world`.

### Changed
- `leads.stage` → `leads.status` (colonna reale) in `dati clienti` e nel digest del studio-advisor.

## [0.3.5] — 2026-07-04

### Added
- **8 nuovi agenti LLM** (`lovarch agent`, tutti advisory/BOZZA — la firma resta del tecnico abilitato):
  - Ingegneria: `@strutturista` (NTC 2018), `@impianti-engineer` (CEI 64-8/idraulico/termico), `@energia-engineer` (APE/L.10).
  - Progetto: `@progetto-chief` (orchestratore vero: dato un brief decide quali agenti far girare e consolida in dossier), `@capitolato-writer` (capitolato UNI 11337), `@computo-engineer` (computo metrico ragionato).
  - Interior: `@moodboard-curator` (direzione moodboard → `lovarch do render`), `@fornitori-scout` (selezione FF&E ragionata).
- **4 nuove verifiche adversarial** (Sonnet estrae → Opus refuta): `verifica strutturale` (NTC 2018), `verifica antincendio` (DM 03/08/2015), `verifica acustica` (DPCM 5/12/1997), `verifica energetica` (DM 26/06/2015 + L.10).
- `lovarch progetto completo <brief> [--esegui N]` — l'orchestratore `@progetto-chief` pianifica ed esegue i sotto-agenti in un unico dossier.

### Notes
- Copre ora anche l'ICP **ingegnere/impresa** (prima quasi assente). Totale: **13 agenti + 12 verificatori** reali, zero hard-coded.

## [0.3.4] — 2026-07-04

### Removed
- **Rimosso il pipeline demo hard-coded** (`lovarch run/init/audit/consolidate/dev`) e il squad vendored: era uno scaffold di test con contenuti pre-impostati ("Attico Brera"). Il lavoro reale si fa con gli **agenti LLM** (`lovarch agent`), i **workflow componibili** (`lovarch progetto`), le **verifiche** e le **skill** — nessun contenuto hard-coded.
- MCP locale: rimossi i 2 tool del demo (audit_input, list_projects) → 16 tool.

### Changed
- README riscritto sul prodotto reale (agenti LLM · workflow · verifiche · skill · CAD · ArchChat).

## [0.3.3] — 2026-07-04

### Added
- `lovarch verifica sicurezza` — pre-check adversarial di un PSC/POS (D.Lgs 81/2008): CSP/CSE, rischi per fase, costi sicurezza.
- `lovarch verifica accessibilità` — L.13/89 + DM 236/89 (livelli + parametri prescrittivi).
- `lovarch progetto cantiere` — check composto: cronoprogramma → pre-check sicurezza.
- Agente `@sicurezza-advisor` e skill `lovarch-progetto` (orchestratore del mini-dossier).

### Changed
- `lovarch verifica computo` ora funziona **offline/gratis senza login** (prezzario Lombardia integrato); con login usa i prezzari live.
- Tutte le 6 skill hanno il blocco **Free vs Premium** (senza login → procedi e indica `lovarch login --premium`).
- Messaggi **402/401 con CTA** (`lovarch upgrade`) coerenti — costo sempre in crediti.

## [0.3.2] — 2026-07-04

### Added
- `lovarch archchat list|read` — leggi le conversazioni ArchChat del tuo studio (sola lettura, **nessun credito**): non esegue l'IA di ArchChat, ti dà accesso a ciò che c'è già.
- `lovarch cad genera` — genera una **pianta DXF 2D reale** (9 layer ISO + cartiglio CNAPPC) da specifiche di ambienti o da un brief (`--brief`, IA→layout). Geometria deterministica gratis; passa `lovarch verifica misure`.

### Notes
- MCP remoto: OAuth 2.1 (conettori claude.ai senza chiave manuale) + tool `archchat_list`/`archchat_read`.

## [0.3.1] — 2026-07-04

### Added
- `lovarch do script <topic>` — script di contenuto strutturato via piattaforma (schema drift della EF scripts-generate corretto lato monorepo; refund resiliente).
- `lovarch verifica computo <file> [--region --version]` — confronto deterministico (gratis) delle voci di un computo col prezzario regionale (tabella `prezzari`, seed Lombardia): codici inesistenti, prezzi fuori tolleranza (±20%), unità incoerenti, totale.
- `lovarch verifica pratica <file> [--tipo CILA|SCIA]` — verifica adversarial (2 modelli) di una pratica edilizia: completezza (catasto, titolo, asseverazione) e coerenza titolo↔intervento.

### Notes
- Persistenza premium: il runner ora crea il progetto CRM completo nell'account dell'utente tramite la EF `cli-persist` (scrittura controllata lato server, nessuna scrittura cross-tenant).

## [Unreleased]

## [0.12.0] — 2026-09-28

(No unreleased changes yet — last release was v0.3.0.)

## [0.3.0] — 2026-07-04

### Added — MCP remoto, Skills, agenti, verifica, workflows

Il rilascio che porta agli utenti tutto ciò che è stato costruito dopo v0.2.1:

- **Skills** (`lovarch skills install`) — 6 skill (interior-designer, capitolato,
  preventivi, direzione-lavori, verifica-normativa, render) che il TUO agente
  (Claude Code) esegue col PROPRIO modello: il testo non consuma crediti Lovarch,
  la piattaforma addebita solo immagini/dati/deliverable/verifica. Regola
  architetturale: "il cervello è dell'utente, la piattaforma fa ciò che solo lei fa".
- **MCP remoto** `https://mcp.lovarch.com/mcp` (Streamable HTTP) + chiavi `lvk_`
  (`lovarch mcp key`) — connetti Lovarch a qualsiasi client MCP con URL + header,
  come le altre piattaforme.
- **Agenti** (`lovarch agent`) — interior-designer, direzione-lavori, preventivi,
  geometra-catasto, personalizzati col brand dell'utente (executor=Sonnet 5,
  verifier=Opus 4.8).
- **verifica** (`lovarch verifica`) — misure (DXF, gratis), normativa, contratto
  (regola QN_007), dossier: controllo adversariale a 2 modelli.
- **do** (`lovarch do`) — render, colors, copy, logo, site: workflow della
  piattaforma dal terminale.
- **context** (`lovarch context show [--json]`) — il bundle di personalizzazione.
- **jobs** (`lovarch jobs`) — job asincroni (video/export/upscale).
- **config** (`lovarch config`) — preferenze + API keys BYO per il Free.
- Runner v5: input reale dal progetto (fine del demo hardcoded), run faseadas
  (`--deliverables`), 3 agenti redigono via LLM, chief Opus sul REJECT,
  retry-loop reale del QA.

### Rules

- Costo sempre in crediti (mai USD). Lingua dell'utente sempre. Modello
  scegliibile dal catalogo. Il testo, con un agente proprio, gira in locale.


## [0.2.1] — 2026-07-03

### Fixed

- Python 3.11: f-string with a backslash escape in the expression part
  (verifica contratto) crashed the whole CLI at import time on 3.11
  (3.12+ tolerates it). Moved the escape out of the expression.
- Lint: unused import in tests.

## [0.2.0] — 2026-07-03

### Added — Premium billing, MCP server, platform workflows, verifica

The release that makes the premium CLI bill and behave like the platform:

- **Credit debit for real**: premium `lovarch run` now routes ALL paid AI
  through the `cli-ai-generate` / `cli-ai-text` Edge Functions, debiting the
  user's Lovarch credits (1000cr=$1) with refund on failure. The runner no
  longer needs the student's `OPENAI_API_KEY` nor a service_role key —
  persistence writes as the USER (RLS).
- **MCP server** — `lovarch mcp serve` (stdio; `pip install 'lovarch-cli[mcp]'`
  or bundled). 15 tools: whoami, credits, generate_image, ai_text (multi-model:
  executor=Sonnet 5 · verifier/chief=Opus 4.8, or explicit model from the
  platform catalog), context, render, colors, copy, audit_input, list_projects,
  verify_misure/normativa/contratto/dossier, job_status.
  Register: `claude mcp add lovarch -- lovarch mcp serve`.
- **`lovarch do render|colors|copy`** — platform workflows from the terminal
  (Render Studio 2D/3D with reference image, brand palettes, marketing copy).
- **`lovarch verifica misure|normativa|contratto|dossier`** — data checking for
  professionals: deterministic DXF checks (free) + ADVERSARIAL two-model
  document checks (Sonnet extracts → Opus refutes phantom articles; CNAPPC
  contract structure + compenso rule QN_007).
- **`lovarch context show`** — the personalization bundle agents use (brand,
  style, professional signature, fiscal data, output language).
- **`lovarch jobs list|status`** — async platform jobs (video/export/upscale).
- **`lovarch config`** — user preferences + BYO API keys for free mode.

### Changed

- User-facing cost is ALWAYS credits — provider USD amounts never appear in any
  CLI/MCP output.
- Output language strictly follows the user's configured language.

### Dependencies

- New: `pypdf` (PDF text extraction) · optional extra `[mcp]`.


## [0.1.2] — 2026-06-12

### Fixed

- `lovarch run` now maps the pipeline's `qa_rejected` exit code (3) to a
  distinct `last_run.status`, instead of collapsing it into a generic
  failure. A QA-rejected dossier is no longer reported as completed.
- Vendored squad snapshot refreshed with the 2026-06-12 audit corrections
  (pipeline no longer marks a run COMPLETED when a Tier 2 QA agent returns
  REJECT).

### Docs

- README version examples and test count aligned with the shipped release.

## [0.1.1] — 2026-05-11

### Added — Squad development loop

Unlocks the daily iteration cycle on squad-architettura-progetto agents
without refresh round-trips. Maintainer edits the monorepo, every
`lovarch run` invocation picks up the change immediately.

- `LOVARCH_SQUAD_SRC` environment variable and `--squad-src` flag on
  `lovarch run` and `lovarch init`. Resolution chain: flag > env var >
  bundled vendor. When an override is active, `lovarch run` prints
  `↳ squad: <path> (source)` so the user knows which payload is in use.
- New module `lovarch_cli/squad_loader.py` centralizes the resolution
  logic. Validates that the resolved path looks like a squad payload
  (has `scripts/pipeline_runner.py` + `agents/`) and raises
  `SquadNotFoundError` with an actionable message otherwise.
- `lovarch dev show-squad-root` prints which squad path is currently
  resolved, plus env var value and bundled fallback for debugging.
- `lovarch dev refresh-squad [--source PATH] [--target PATH] [--dry-run]`
  promotes monorepo edits into the vendored snapshot in this repo.
  Auto-detects target via `__file__` heuristic when running from a dev
  install (`pip install -e`).
- `docs/agent-development.md` documents the three-environment model
  (DEV / STAGED / PRODUCTION), the daily iteration loop, the promotion
  flow, release cadence, and common pitfalls.

### Other

- Initial v0.1.0 stable release infrastructure validated end-to-end
  (homebrew tap auto-bump after the secret-context fix in PR #7,
  GitHub Release attach workflow, brew install + smoke test working
  on Pablo's machine).

### Distribution strategy

`lovarch-cli` ships via three channels — **PyPI is NOT one of them** for v0.1:

1. **Homebrew tap** (`brew install lovarch-cli`) — primary install for
   macOS/Linux users
2. **pipx from GitHub** (`pipx install git+https://...`) — for Python-savvy
   users who prefer isolated venv
3. **Source clone + pip install -e** — for contributors

PyPI publication (`pip install lovarch-cli`) is deferred to v0.2+ to avoid
the token/2FA setup overhead. The `publish-pypi.yml` workflow is kept as
manual `workflow_dispatch` so it can be activated when wanted, without
running automatically on every tag.

### Deferred to Q3

- **Story 1.3 — `pipeline_runner.py` refactor**: split the 1821-line legacy
  runner into modular phases. Currently shelled out via subprocess; works
  but is hard to unit-test independently. Adding `--legacy-runner` flag
  to allow fallback during the migration.
- **PyPI publication**: re-enable `publish-pypi.yml` on `push: tags: [v*]`
  trigger once a PyPI account + project-scoped token are configured.

## [0.1.0-beta.1] — 2026-05-10

First public BETA. Repository extracted from the Lovarch monorepo into
`ArchPrime-official/lovarch-cli` via `git filter-repo`. 13 commits of
CLI-specific history preserved.

### Added — Commands (Fase A)

- `lovarch info` — version + squad + mode status panel
- `lovarch init <name>` — scaffold a project with `input/`, `output/`,
  `project.yaml`. `--sample` lazily downloads the villa-chianti starter
  from GitHub Releases (SHA256 verified, cached in `~/.lovarch/cache/`).
  `--workflow`, `--force`, `--home` overrides.
- `lovarch audit <name>` — 18-point input checklist in 3 tiers:
  REQUIRED (10 — failure means FAIL verdict), RECOMMENDED (4 — CONCERNS),
  BRIEFING DEPTH (4 — CONCERNS). `--json` flag for CI integration.
  Persists `last_audit` in `project.yaml`.
- `lovarch run <workflow> <project>` — pre-flight gates (project exists,
  input non-empty, last audit ≠ FAIL, credits for Premium).
  Free mode: subprocess `pipeline_runner.py --dry-run` (simulation, no API
  calls). Premium mode: subprocess `--real` (debits Lovarch credits).
  `--skip-audit`, `--skip-credits`, `--dry-run` escape hatches.
- `lovarch consolidate <name>` — filename-prefix → 6-folder routing
  (`00-validation/`, `01-bootstrap/`, `02-concept/`, `03-tier1/`,
  `04-tier2/`, `05-dossier/`) + `99-other/` fallback. ZIP includes a
  localized README in 4 languages. Persists `last_dossier` in
  `project.yaml`.
- `lovarch status [<name>]` — list view (all projects with workflow + audit
  verdict + dossier state + age) or detail view (audit breakdown, dossier
  path/size, output count). Reads only `project.yaml`, no backend.

### Added — Auth & Account

- `lovarch signup` — interactive Free signup with GDPR consent. Calls
  `cli-signup` Edge Function in the Lovarch monorepo; persists token
  via OS keyring.
- `lovarch login` — interactive mode selection (free/premium). Premium
  uses PKCE OAuth flow with local callback server; falls back to manual
  URL if browser cannot open.
- `lovarch account info` / `lovarch account delete` — GDPR right-to-erasure
  (pseudonymizes remote data, revokes token; optionally wipes
  `~/.lovarch/projects/`).
- `lovarch upgrade` — opens `/cli-upgrade` (Free) or `/settings/credits`
  (Premium) with `creds.language` preference.

### Added — Infrastructure

- 4 languages bundled (it/pt/en/es) with parity anti-drift tests
  (`tests/test_i18n_loader.py`). 120+ keys across `signup`/`account`/
  `login`/`info`/`errors`/`upgrade`/`init`/`audit`/`run`/`consolidate`/
  `status` namespaces. Italian is the default; detection via `--lang`
  flag → `LOVARCH_LANG` env → `LANG` env → `'it'`.
- `DataPersistenceClient` ABC with `LocalSqliteClient` (Free) and
  `LovarchSupabaseClient` (Premium) implementations. Mirrors the
  `pm_squad_executions` / `pm_squad_steps` / `pm_squad_qa_checks`
  monorepo tables.
- `CreditsClient` ABC with `FreeCreditsClient` (no-op) and
  `LovarchCreditsClient` (calls `cli-credits-check` Edge Function with
  auto-refresh-on-401).
- 142 pytest passing in 0.7s (smoke E2E + unit coverage for i18n,
  credits, persistence, audit, init, consolidate, status,
  sample_downloader).
- CI matrix Python 3.11/3.12/3.13 + pyflakes + smoke (lovarch info /
  arch alias).
- Bundled squad (architettura-progetto, ~830KB) — 17 agents, 6 tasks,
  1 workflow (`dal-brief-al-cantiere`), 5 checklists, 4 templates. Heavy
  sample-input villa-chianti (49MB) shipped as a GitHub Releases asset
  and downloaded lazily by `lovarch init --sample`.
- Build hook (`scripts/sync_squad.py`) two-mode behavior: NO-OP in
  standalone repo (preserves vendor); re-syncs from sibling
  `squads/architettura-progetto/` in monorepo dev.
- Manual vendor refresh: `scripts/refresh_squad_vendor.py`.
- Release infrastructure:
  - `.github/workflows/publish-pypi.yml` — verifies tag matches
    `lovarch_cli/version.py`, builds wheel + sdist, uploads to PyPI for
    final tags only (skip pre-release).
  - `.github/workflows/attach-to-release.yml` — attaches wheel + sdist
    to the GitHub Release for every `v*` tag.
  - `.github/workflows/bump-homebrew-formula.yml` — auto-opens bump PR
    in `ArchPrime-official/homebrew-lovarch` when a final tag is pushed.

### Documentation

- `docs/squad-vendoring.md` — what is vendored, what isn't, why, how to
  refresh.
- `docs/release-process.md` — semver bump policy, tag conventions
  (final vs pre-release), PyPI/Homebrew setup steps, rollback guide.
- `MIGRATION-PLAN.md` — executed runbook documenting the monorepo →
  standalone split (filter-repo, history preservation, etc.).

### Companion repositories

- [`ArchPrime-official/homebrew-lovarch`](https://github.com/ArchPrime-official/homebrew-lovarch)
  — Homebrew tap with `Formula/lovarch-cli.rb`. CI tested via
  `brew install --build-from-source` + `brew test` on macos-latest.

### Known limitations

- `pip install lovarch-cli` (from PyPI) is intentionally not supported
  in v0.1 — install via `brew tap` + `brew install` OR `pipx install git+...`
  (see README). PyPI deferred to v0.2+.
- `brew install lovarch-cli` requires the `brew tap archprime-official/lovarch`
  step first (no homebrew-core submission yet).
- `arch run` shells out to the legacy 1821-line `pipeline_runner.py` —
  Story 1.3 refactor deferred to Q3.
- Voice/avatar/render features depend on Edge Functions in the Lovarch
  monorepo — Free dry-run does NOT actually call them.

[Unreleased]: https://github.com/ArchPrime-official/lovarch-cli/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/ArchPrime-official/lovarch-cli/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/ArchPrime-official/lovarch-cli/compare/v0.1.0-beta.1...v0.1.0
[0.1.0-beta.1]: https://github.com/ArchPrime-official/lovarch-cli/releases/tag/v0.1.0-beta.1
