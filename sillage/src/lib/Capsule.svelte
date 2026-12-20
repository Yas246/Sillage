<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { listen } from "@tauri-apps/api/event";
  import { Check, X, Loader2, AlertTriangle, Clock, Circle, Pin } from "lucide-svelte";
  import { appliquerApparence, synchroniserThemeFenetre } from "./theme";

  interface EtapeVue {
    action: string;
    resume: string;
    statut: "EnAttente" | "EnCours" | "Verifie" | "Echec" | "Ignore";
  }

  interface Mesures {
    stt_s: number;
    decision_s: number;
    action_s: number;
  }

  let visible = $state(false);
  let epinglee = $state(false);
  let etat = $state("repos");
  let niveau = $state(0);
  let apercu = $state("");
  let transcription = $state("");
  let accord = $state(0);
  let intention = $state("");
  let etapes = $state<EtapeVue[]>([]);
  let dire = $state("");
  let erreur = $state("");
  let mesures = $state<Mesures | null>(null);

  let confirmation = $state<{ id: number; question: string; delai_s: number; reste_s: number } | null>(null);
  let timerConf: ReturnType<typeof setInterval> | null = null;
  let cleanups: Array<() => void> = [];
  let carte = $state<HTMLDivElement | null>(null);
  let contenu = $state<HTMLDivElement | null>(null);
  let observation: ResizeObserver | null = null;

  const libelles: Record<string, string> = {
    repos: "Prêt",
    ecoute: "Écoute…",
    transcription: "Transcription…",
    reflexion: "Réflexion…",
    confirmation: "Confirmation requise",
    execution: "Exécution…",
    pause: "En pause",
    erreur: "Erreur",
  };

  // Aperçu hors de l'application, dans un navigateur : l'ancre #etat=… fixe l'état montré.
  // Exemple : http://127.0.0.1:1420/?fenetre=capsule#etat=execution&transcription=Ouvre+les+paramètres
  const estApercu = !("__TAURI_INTERNALS__" in window);
  const ancre = estApercu ? new URLSearchParams(location.hash.slice(1)) : null;

  function arreterTimerConf() {
    if (timerConf) {
      clearInterval(timerConf);
      timerConf = null;
    }
  }

  async function repondre(accepte: boolean) {
    if (!confirmation) return;
    const id = confirmation.id;
    arreterTimerConf();
    confirmation = null;
    await invoke("repondre_confirmation", { id, accepte });
  }

  function normaliserEtat(brut: string): string {
    const b = (brut || "").toLowerCase();
    if (b === "enveille" || b === "en_veille") return "repos";
    return b;
  }

  function normaliserStatut(s: string): string {
    return String(s || "").toLowerCase();
  }

  function ouvrir() {
    visible = true;
  }

  function effacerContenu() {
    apercu = "";
    transcription = "";
    intention = "";
    etapes = [];
    dire = "";
    erreur = "";
    mesures = null;
    confirmation = null;
    arreterTimerConf();
  }

  /// La fenêtre épouse la carte : aucune bande vide sous le contenu. Côté Rust, la
  /// commande redimensionne puis replace la capsule en bas de l'écran.
  function transmettreHauteur() {
    if (!carte || !contenu) return;
    // hauteur du contenu + marges internes et contour de la carte
    const styles = getComputedStyle(carte);
    const hauteur =
      contenu.getBoundingClientRect().height +
      parseFloat(styles.paddingTop) +
      parseFloat(styles.paddingBottom) +
      2;
    if (hauteur > 0) invoke("ajuster_capsule", { hauteur: Math.ceil(hauteur) }).catch(() => {});
  }

  function chargerApercu(a: URLSearchParams) {
    const statuts: Record<string, EtapeVue["statut"]> = { ok: "Verifie", cours: "EnCours", att: "EnAttente", echec: "Echec" };
    etat = a.get("etat") ?? "repos";
    visible = a.has("etat");
    niveau = etat === "ecoute" ? Number(a.get("niveau") ?? 0.55) : 0;
    apercu = a.get("apercu") ?? "";
    transcription = a.get("transcription") ?? "";
    accord = Number(a.get("accord") ?? 0);
    intention = a.get("intention") ?? "";
    etapes = (a.get("etapes") ?? "")
      .split("|")
      .filter(Boolean)
      .map((e, i) => {
        const [resume, cle] = e.split("~");
        return { action: `etape${i}`, resume: resume ?? "", statut: statuts[cle ?? ""] ?? "EnAttente" };
      });
    dire = a.get("dire") ?? "";
    erreur = a.get("erreur") ?? "";
    const m = (a.get("mesures") ?? "").split(",").map(Number);
    mesures = m.length === 3 && m.every((x) => !Number.isNaN(x)) ? { stt_s: m[0], decision_s: m[1], action_s: m[2] } : null;
    const question = a.get("confirmation");
    if (question) {
      const delai = Number(a.get("delai") ?? 15);
      confirmation = { id: 0, question, delai_s: delai, reste_s: Number(a.get("reste") ?? Math.round(delai * 0.6)) };
    }
    epinglee = a.has("epinglee");
  }

  onMount(() => {
    observation = new ResizeObserver(transmettreHauteur);
    if (contenu) observation.observe(contenu);
    transmettreHauteur();
    if (estApercu) {
      if (ancre) chargerApercu(ancre);
      appliquerApparence(ancre?.get("theme") ?? "dark", "blue");
      // fond uni : la capture se coupe à la première ligne de fond sous la carte
      for (const element of [document.documentElement, document.body]) {
        element.style.background = "#5a5f66";
      }
      return;
    }

    invoke<{ interface?: { theme: string; accent: string } }>("get_settings").then((s) => {
      synchroniserThemeFenetre(s?.interface?.theme ?? "system", s?.interface?.accent ?? "blue");
    });

    listen<{ theme: string; accent: string }>("theme-changed", (e) => {
      synchroniserThemeFenetre(e.payload.theme, e.payload.accent);
    }).then((f) => cleanups.push(f));

    listen<any>("sillage-evenement", (e) => {
      const ev = e.payload;
      if (!ev || !ev.type) return;
      const d = ev.donnees ?? {};
      switch (ev.type) {
        case "etat": {
          const n = normaliserEtat(d.etat);
          etat = n;
          if (n === "ecoute") {
            effacerContenu();
            visible = true;
          } else if (n === "repos" || n === "en_veille") {
            niveau = 0;
            if (!confirmation && !epinglee) {
              visible = false;
            }
          } else {
            // Une réflexion qui part d'une carte cachée est une nouvelle commande :
            // on repart d'une carte vide, sans reste de la précédente.
            if (n === "reflexion" && !visible) {
              effacerContenu();
            }
            ouvrir();
          }
          break;
        }
        case "niveau_audio":
          niveau = Number(d.niveau ?? 0);
          break;
        case "apercu":
          apercu = d.texte ?? "";
          break;
        case "transcription":
          if (d.texte) {
            transcription = d.texte;
            accord = Number(d.accord ?? 0);
            apercu = "";
          }
          if (d.duree_s > 0) {
            mesures = {
              stt_s: d.duree_s,
              decision_s: mesures?.decision_s ?? 0,
              action_s: mesures?.action_s ?? 0,
            };
          }
          break;
        case "intention":
          intention = d.resume ?? "";
          ouvrir();
          break;
        case "plan":
          etapes = Array.isArray(d.etapes) ? d.etapes : [];
          ouvrir();
          break;
        case "statut_etape":
          if (typeof d.index === "number" && etapes[d.index]) {
            etapes[d.index] = {
              ...etapes[d.index],
              statut: d.statut ?? etapes[d.index].statut,
            };
          }
          break;
        case "dire":
          dire = d.texte ?? "";
          ouvrir();
          break;
        case "erreur":
          erreur = d.message ?? "Erreur inconnue";
          ouvrir();
          break;
        case "mesures":
          mesures = {
            stt_s: Number(d.stt_s ?? 0),
            decision_s: Number(d.decision_s ?? 0),
            action_s: Number(d.action_s ?? 0),
          };
          break;
        case "confirmation": {
          visible = true;
          etat = "confirmation";
          const delai = Number(d.delai_s ?? 15);
          confirmation = {
            id: Number(d.id ?? 0),
            question: d.question ?? "Confirmer cette action ?",
            delai_s: delai,
            reste_s: delai,
          };
          arreterTimerConf();
          timerConf = setInterval(() => {
            if (!confirmation) {
              arreterTimerConf();
              return;
            }
            confirmation = { ...confirmation, reste_s: Math.max(0, confirmation.reste_s - 1) };
            if (confirmation.reste_s <= 0) {
              arreterTimerConf();
            }
          }, 1000);
          break;
        }
      }
    }).then((f) => cleanups.push(f));

    listen("arreter-segment", () => {
      niveau = 0;
    }).then((f) => cleanups.push(f));
  });

  onDestroy(() => {
    arreterTimerConf();
    observation?.disconnect();
    for (const fn of cleanups) fn();
  });

  const barres = $derived(
    Array.from({ length: 28 }, (_, i) => {
      const base = Math.min(1, niveau * 4.5);
      const onde = 0.5 + 0.5 * Math.abs(Math.sin(i * 0.55 + base * 7));
      return Math.max(12, Math.min(100, Math.round(base * onde * 115)));
    }),
  );

  const statutEtape = (s: string) => normaliserStatut(s);

  /// Durées mesurées de la commande, en haut à droite : « STT 1.33 s · LLM 2.55 s ».
  const latences = $derived(
    [
      mesures && mesures.stt_s > 0 ? `STT ${mesures.stt_s.toFixed(2)} s` : "",
      mesures && mesures.decision_s > 0 ? `LLM ${mesures.decision_s.toFixed(2)} s` : "",
      mesures && mesures.action_s > 0 ? `Action ${mesures.action_s.toFixed(2)} s` : "",
    ]
      .filter(Boolean)
      .join(" · "),
  );
</script>

<div class={["capsule", visible ? "visible" : "", estApercu ? "apercu" : ""].join(" ")} bind:this={carte} role="status" aria-live="polite">
  <div class="contenu" bind:this={contenu}>
  <div class="ligne">
    <span class="dot {etat}"></span>
    <span class="titre">{libelles[etat] || "Prêt"}</span>
    {#if etat === "ecoute"}
      <span class="vu" aria-label="Niveau audio">
        {#each barres as h}
          <span class="barre" style="height: {h}%"></span>
        {/each}
      </span>
    {/if}
    {#if latences}
      <span class="latences">{latences}</span>
    {/if}
    <button
      type="button"
      class={epinglee ? "pin on" : "pin"}
      title={epinglee ? "Détacher la capsule" : "Garder la capsule affichée"}
      aria-pressed={epinglee}
      tabindex="-1"
      onclick={() => (epinglee = !epinglee)}
    >
      <Pin size={12} strokeWidth={1.6} />
    </button>
  </div>

  {#if etat === "ecoute" && apercu}
    <div class="secondaire italique tronque">{apercu}</div>
  {/if}

  {#if transcription && etat !== "ecoute"}
    <div class="secondaire tronque">
      « {transcription} »{#if accord > 0}<span class="accord" title="Accord Parakeet / témoin"> {Math.round(accord * 100)} %</span>{/if}
    </div>
  {/if}

  {#if intention}
    <div class="intention tronque">{intention}</div>
  {/if}

  {#if etapes.length > 0}
    <div class="etapes">
      {#each etapes as et, index (`et-${index}`)}
        <div class="etape {statutEtape(et.statut)}">
          <span class="ic">
            {#if statutEtape(et.statut) === "verifie"}
              <Check size={12} strokeWidth={2.2} />
            {:else if statutEtape(et.statut) === "echec"}
              <X size={12} strokeWidth={2.2} />
            {:else if statutEtape(et.statut) === "encours" || statutEtape(et.statut) === "en_cours"}
              <Loader2 size={12} strokeWidth={2} class="spin" />
            {:else}
              <Circle size={9} strokeWidth={1.6} />
            {/if}
          </span>
          <span class="tronque">{et.resume}</span>
        </div>
      {/each}
    </div>
  {/if}

  {#if dire && !confirmation}
    <div class="secondaire tronque">{dire}</div>
  {/if}

  {#if erreur}
    <div class="erreur tronque">{erreur}</div>
  {/if}

  {#if confirmation}
    <div class="confirm">
      <div class="conf-q">
        <AlertTriangle size={14} strokeWidth={2} />
        <span class="tronque">{confirmation.question}</span>
      </div>
      <div class="conf-barre">
        <div class="conf-prog" style="width: {(confirmation.reste_s / confirmation.delai_s) * 100}%"></div>
      </div>
      <div class="conf-actions">
        <span class="conf-temps"><Clock size={12} /> {confirmation.reste_s} s avant « Non »</span>
        <button class="btn" tabindex="-1" onclick={() => repondre(false)}>Refuser</button>
        <button class="btn primary" tabindex="-1" onclick={() => repondre(true)}>Confirmer</button>
      </div>
    </div>
  {/if}
  </div>
</div>

<style>
  /* Fond opaque à 100 % : lisible par-dessus n'importe quelle page. */
  .capsule {
    width: 100vw;
    /* la carte remplit toujours sa fenêtre : jamais de zone transparente en dessous */
    min-height: 100vh;
    box-sizing: border-box;
    padding: 8px 12px 9px 14px;
    background: var(--overlay-bg);
    border: 1px solid var(--overlay-border);
    border-radius: 10px;
    color: var(--text);
    font-family: "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif;
    font-size: 13px;
    line-height: 1.35;
    opacity: 0;
    transition: opacity 120ms ease-out;
    overflow: hidden;
  }
  .capsule.visible {
    opacity: 1;
  }
  .contenu {
    display: flex;
    flex-direction: column;
    gap: 3px;
  }
  .capsule.apercu {
    /* largeur fixe : le navigateur d'aperçu ne descend pas sous 500 px de fenêtre */
    width: 400px;
    min-height: 0;
    transition: none;
  }
  .tronque {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    min-width: 0;
  }
  .ligne {
    display: flex;
    align-items: center;
    gap: 8px;
    min-height: 20px;
    min-width: 0;
  }
  .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--text-3);
    flex-shrink: 0;
  }
  .dot.ecoute {
    background: var(--accent);
    animation: pulse 1.2s ease-in-out infinite;
  }
  .dot.transcription,
  .dot.reflexion,
  .dot.execution {
    background: var(--warn);
  }
  .dot.confirmation {
    background: var(--accent);
  }
  .dot.erreur {
    background: var(--err);
  }
  .titre {
    font-weight: 600;
    white-space: nowrap;
  }
  .vu {
    flex: 1;
    min-width: 0;
    height: 14px;
    display: grid;
    grid-template-columns: repeat(28, minmax(0, 1fr));
    align-items: center;
    justify-items: center;
    padding-left: 6px;
    overflow: hidden;
  }
  .barre {
    width: 3px;
    justify-self: center;
    border-radius: 2px;
    background: var(--accent);
    transition: height 65ms ease-out;
    opacity: 0.85;
    flex-shrink: 0;
  }
  .latences {
    flex: 1;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    text-align: right;
    font-size: 11px;
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .pin {
    background: transparent;
    border: none;
    color: var(--text-3);
    padding: 2px;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    border-radius: 4px;
    opacity: 0;
    transition: opacity 120ms ease-out;
    flex-shrink: 0;
  }
  /* L'épingle n'apparaît que quand la souris vient la chercher, ou quand elle est active. */
  .capsule:hover .pin,
  .pin.on {
    opacity: 1;
  }
  .pin:hover {
    color: var(--text);
    background: var(--layer-hover);
  }
  .pin.on {
    color: var(--accent);
  }
  .secondaire {
    font-size: 12.5px;
    color: var(--text-2);
  }
  .italique {
    font-style: italic;
  }
  .accord {
    font-size: 11px;
    color: var(--text-3);
  }
  .intention {
    font-weight: 600;
    color: var(--accent);
  }
  .etapes {
    display: flex;
    flex-direction: column;
    gap: 1px;
  }
  .etape {
    display: flex;
    align-items: center;
    gap: 7px;
    font-size: 12px;
    color: var(--text-2);
  }
  .etape.verifie {
    color: var(--ok);
  }
  .etape.echec {
    color: var(--err);
  }
  .etape.encours,
  .etape.en_cours {
    color: var(--text);
  }
  .ic {
    width: 13px;
    display: inline-flex;
    justify-content: center;
    flex-shrink: 0;
  }
  .erreur {
    font-size: 12.5px;
    color: var(--err);
  }
  .confirm {
    margin-top: 4px;
    padding: 7px 10px 8px;
    border-radius: var(--r-lg);
    border: 1px solid var(--border);
    background: var(--layer);
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .conf-q {
    display: flex;
    align-items: center;
    gap: 7px;
    font-weight: 600;
    color: var(--warn);
    font-size: 12.5px;
  }
  .conf-q span {
    color: var(--text);
  }
  .conf-barre {
    height: 3px;
    background: var(--border);
    border-radius: 2px;
    overflow: hidden;
  }
  .conf-prog {
    height: 100%;
    background: var(--accent);
    transition: width 1s linear;
  }
  .conf-actions {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 6px;
  }
  .confirm .btn {
    min-height: 26px;
    padding: 2px 12px;
  }
  .conf-temps {
    flex: 1;
    min-width: 0;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11.5px;
    color: var(--text-3);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    overflow: hidden;
  }
  .spin {
    animation: rot 1s linear infinite;
  }
  @keyframes rot {
    to {
      transform: rotate(360deg);
    }
  }
  @keyframes pulse {
    50% {
      opacity: 0.4;
    }
  }
</style>
