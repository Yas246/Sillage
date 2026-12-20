<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { ShieldCheck, Eye, RefreshCw, Lock } from "lucide-svelte";

  let delaiConfirmation = $state(15);
  let contexte = $state<{ fenetre: string; processus: string; contexte: string } | null>(null);
  let enregistre = $state(false);

  async function rafraichirContexte() {
    contexte = await invoke<typeof contexte>("lire_contexte_actif");
  }

  onMount(async () => {
    const s = await invoke<any>("get_settings");
    delaiConfirmation = s?.interface?.delai_confirmation_s ?? 15;
    await rafraichirContexte();
  });

  async function sauver() {
    const s = await invoke<any>("get_settings");
    await invoke("save_settings", {
      maj: {
        ...s,
        interface: {
          ...s.interface,
          delai_confirmation_s: delaiConfirmation,
        },
      },
    });
    enregistre = true;
    setTimeout(() => (enregistre = false), 1800);
  }
</script>

<div class="group">
  <h2>Gardes et confirmations</h2>
  <p class="sub">Toutes les actions destructrices ou irréversibles exigent une confirmation explicite (refus par défaut).</p>
  <div class="rows">
    <div class="row">
      <ShieldCheck size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Protection du Bloc-notes à onglets</div>
        <div class="desc">Lecture obligatoire avant toute frappe ; ouverture d'un onglet neuf si l'onglet actif n'est pas vide.</div>
      </div>
      <span class="badge ok">Actif</span>
    </div>
    <div class="row">
      <Lock size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Ancrage et contrôle croisé</div>
        <div class="desc">Aucun texte non dicté n'est tapé ; désinstallation winget confirmée par identifiant exact ; secondaire à l'épreuve du bruit.</div>
      </div>
      <span class="badge ok">Strict</span>
    </div>
      <div class="row">
        <div class="grow">
          <div class="label">Actions soumises à confirmation</div>
          <div class="desc">Désinstaller une application, fermer une fenêtre, touches système irréversibles, arrêt de la session (lecture seule).</div>
        </div>
        <span class="badge">4 règles</span>
      </div>
      <div class="row">
        <div class="grow">
          <div class="label">Délai de confirmation ({delaiConfirmation} s)</div>
        <div class="desc">Au-delà, la capsule refuse automatiquement l'action</div>
      </div>
      <input type="range" min="5" max="60" step="5" bind:value={delaiConfirmation} />
      <button class="btn" onclick={sauver}>Appliquer</button>
    </div>
  </div>
  {#if enregistre}<div class="note">Délai de confirmation enregistré</div>{/if}
</div>

<div class="group">
  <h2>Ce que le cerveau voit</h2>
  <p class="sub">Transparence complète sur le contexte de fenêtre transmis au cerveau local (jamais envoyé sur Internet).</p>
  <div class="barre">
    <button class="btn" onclick={rafraichirContexte}><RefreshCw size={14} /> Actualiser</button>
  </div>
  <div class="rows">
    <div class="row">
      <Eye size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Fenêtre au premier plan</div>
        <div class="desc">{contexte?.processus || "?"} · « {contexte?.fenetre || "aucune"} »</div>
      </div>
    </div>
    <div class="row">
      <pre class="ctx">{contexte?.contexte || "(aucun contexte supplémentaire)"}</pre>
    </div>
  </div>
</div>

<style>
  .grow { flex: 1; min-width: 0; }
  .badge { font-size: 11.5px; padding: 2px 8px; border-radius: 10px; border: 1px solid var(--ok); color: var(--ok); }
  .barre { margin-bottom: 8px; }
  .note { font-size: 12px; color: var(--ok); margin-top: 6px; }
  .ctx {
    margin: 0;
    font-family: "Cascadia Code", Consolas, monospace;
    font-size: 12px;
    white-space: pre-wrap;
    color: var(--text-2);
    width: 100%;
  }
</style>
