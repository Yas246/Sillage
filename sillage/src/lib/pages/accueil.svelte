<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { listen } from "@tauri-apps/api/event";
  import { Cpu, Mic, Pause, Play, Send, AlertTriangle, ExternalLink, Sparkles } from "lucide-svelte";

  interface StatutMoteurs {
    etat: string;
    en_ecoute: boolean;
    en_pause: boolean;
    llama_pret: boolean;
    prechauffe: boolean;
    llama_ms: number;
    port: number;
    micro: string;
    gpu: { disponible: boolean; nom: string; vram_utilisee_mo: number; vram_totale_mo: number; utilisation_pct: number };
    modeles_manquants: number;
  }

  let raccourci = $state("Ctrl+Alt+Space");
  let mode = $state("maintenir");
  let statut = $state<StatutMoteurs | null>(null);
  let commande = $state("");
  let retour = $state("");
  let derniereCommande = $state<{ dicte: string; intention: string; statut: string; horodatage: string } | null>(null);
  let dernieresMesures = $state<{ stt_s: number; decision_s: number; action_s: number } | null>(null);
  let timer: ReturnType<typeof setInterval> | null = null;
  let unlisten: (() => void) | null = null;

  async function rafraichir() {
    statut = await invoke<StatutMoteurs>("get_statut_moteurs");
  }

  async function rafraichirDerniere() {
    try {
      const liste = await invoke<any[]>("historique_lister", { filtre: "", limite: 1 });
      if (liste && liste.length > 0) derniereCommande = liste[0];
    } catch {
      // ignore
    }
  }

  onMount(() => {
    invoke<any>("get_settings").then((s) => {
      if (s?.interface) {
        raccourci = s.interface.raccourci ?? raccourci;
        mode = s.interface.mode_raccourci ?? mode;
      }
    });
    rafraichir();
    rafraichirDerniere();
    timer = setInterval(rafraichir, 3000);
    listen<any>("sillage-evenement", (e) => {
      const ev = e.payload;
      if (ev?.type === "dire") retour = ev.donnees?.texte ?? "";
      if (ev?.type === "erreur") retour = ev.donnees?.message ?? "Erreur";
      if (ev?.type === "mesures") {
        dernieresMesures = ev.donnees;
        rafraichirDerniere();
      }
      rafraichir();
    }).then((f) => (unlisten = f));
  });

  onDestroy(() => {
    if (timer) clearInterval(timer);
    if (unlisten) unlisten();
  });

  async function basculerPause() {
    const nv = !(statut?.en_pause ?? false);
    await invoke("set_en_pause", { pause: nv });
    await rafraichir();
  }

  async function basculerEcoute() {
    if (statut?.en_ecoute) {
      await invoke("arreter_ecoute");
    } else {
      await invoke("demarrer_ecoute");
    }
    await rafraichir();
  }

  async function envoyerTexte(e: Event) {
    e.preventDefault();
    if (!commande.trim()) return;
    const txt = commande.trim();
    retour = "Envoi au cerveau…";
    await invoke("envoyer_texte_test", { texte: txt });
    commande = "";
  }

  async function afficherCapsule() {
    await invoke("afficher_capsule_test", { visible: true });
  }
</script>

{#if statut && statut.modeles_manquants > 0}
  <div class="banner warn">
    <AlertTriangle size={16} />
    <span>{statut.modeles_manquants} modèle(s) local(aux) introuvable(s). Consultez la page Modèles.</span>
  </div>
{/if}

<div class="card hero">
  <div class="hero-top">
    <span class="dot {statut?.en_pause ? 'pause' : statut?.en_ecoute ? 'ecoute' : 'ok'}"></span>
    <div class="grow">
      <h2>{statut?.en_pause ? "Sillage est en pause" : statut?.en_ecoute ? "Écoute en cours…" : "Sillage est prêt"}</h2>
      <p class="desc">
        Raccourci global : <span class="kbd">{raccourci}</span> ({mode === "bascule" ? "bascule" : "maintenir pour parler"})
      </p>
    </div>
    <div class="actions">
      <button class="btn" onclick={basculerPause}>
        {#if statut?.en_pause}<Play size={14} /> Reprendre{:else}<Pause size={14} /> Pause{/if}
      </button>
      <button class="btn primary" onclick={basculerEcoute}>
        <Mic size={14} /> {statut?.en_ecoute ? "Arrêter" : "Écouter"}
      </button>
    </div>
  </div>
  {#if dernieresMesures}
    <div class="mesures">
      Dernier cycle : STT <strong>{dernieresMesures.stt_s.toFixed(2)} s</strong> ·
      Décision <strong>{dernieresMesures.decision_s.toFixed(2)} s</strong> ·
      Action <strong>{dernieresMesures.action_s.toFixed(2)} s</strong>
    </div>
  {/if}
  {#if derniereCommande}
    <div class="mesures">
      Dernière commande : <strong>« {derniereCommande.dicte} »</strong>
      {#if derniereCommande.intention}· {derniereCommande.intention}{/if}
      ({derniereCommande.statut})
    </div>
  {/if}
</div>

<div class="group">
  <h2>Moteurs locaux</h2>
  <div class="rows">
    <div class="row">
      <Mic size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Reconnaissance vocale</div>
        <div class="desc">Parakeet v3 + témoin zipformer-fr · Micro : {statut?.micro || "par défaut"}</div>
      </div>
      <span class="badge ok">Local CPU</span>
    </div>
    <div class="row">
      <Cpu size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Cerveau (llama-server)</div>
        <div class="desc">
          Qwen3-1.7B (port {statut?.port ?? 8317})
          {#if statut?.prechauffe} · préchauffage en cours ({statut.llama_ms} ms){:else if statut?.llama_pret} · {statut.llama_ms} ms{:else} · préchauffage au lancement de Sillage{/if}
        </div>
      </div>
      <span class="badge {statut?.llama_pret && !statut.prechauffe ? 'ok' : ''}">
        {statut?.llama_pret && !statut.prechauffe ? "Prêt" : "Chauffe…"}
      </span>
    </div>
    {#if statut?.gpu?.disponible}
      <div class="row">
        <Sparkles size={16} strokeWidth={1.5} class="icon" />
        <div class="grow">
          <div class="label">Carte graphique</div>
          <div class="desc">{statut.gpu.nom} · VRAM {statut.gpu.vram_utilisee_mo} / {statut.gpu.vram_totale_mo} Mo ({statut.gpu.utilisation_pct} %)</div>
        </div>
      </div>
    {/if}
  </div>
</div>

<div class="group">
  <h2>Essai rapide</h2>
  <p class="sub">Tapez une commande en français pour tester le cerveau et les actions sans micro.</p>
  <form class="essai" onsubmit={envoyerTexte}>
    <input type="text" bind:value={commande} placeholder="Ex. : Ouvre les paramètres et va dans la section système" class="grow" />
    <button type="submit" class="btn primary"><Send size={14} /> Exécuter</button>
    <button type="button" class="btn" onclick={afficherCapsule}><ExternalLink size={14} /> Capsule</button>
  </form>
  {#if retour}
    <div class="retour">{retour}</div>
  {/if}
</div>

<style>
  .banner {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 10px 14px;
    border-radius: var(--r-lg);
    border: 1px solid var(--warn);
    background: var(--layer);
    color: var(--warn);
    font-size: 12.5px;
  }
  .hero { display: flex; flex-direction: column; gap: 10px; }
  .hero-top { display: flex; align-items: center; gap: 12px; }
  .hero h2 { margin: 0; font-size: 15px; font-weight: 600; }
  .grow { flex: 1; min-width: 0; }
  .dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
  .dot.ok { background: var(--ok); }
  .dot.ecoute { background: var(--accent); animation: pulse 1.2s ease-in-out infinite; }
  .dot.pause { background: var(--warn); }
  .actions { display: flex; gap: 8px; }
  .mesures { font-size: 12px; color: var(--text-3); font-variant-numeric: tabular-nums; }
  .badge {
    font-size: 11.5px;
    padding: 2px 8px;
    border-radius: 10px;
    border: 1px solid var(--border);
    color: var(--text-2);
  }
  .badge.ok { color: var(--ok); border-color: var(--ok); }
  .essai { display: flex; gap: 8px; }
  .retour {
    margin-top: 8px;
    padding: 8px 12px;
    border-radius: var(--r);
    background: var(--layer);
    border: 1px solid var(--border);
    font-size: 12.5px;
  }
  @keyframes pulse { 50% { opacity: 0.35; } }
</style>
