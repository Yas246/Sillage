<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { Activity, FolderOpen, RefreshCw, Stethoscope } from "lucide-svelte";

  let statut = $state<any>(null);
  let journal = $state<string[]>([]);
  let sortieParite = $state("");

  async function lancerParite(suite: string) {
    sortieParite = `Exécution de parite ${suite}…`;
    try {
      sortieParite = await invoke<string>("lancer_parite_interne", { suite });
    } catch (e) {
      sortieParite = `Erreur : ${e}`;
    }
  }

  async function rafraichir() {
    const [st, logs] = await Promise.all([
      invoke<any>("get_statut_moteurs"),
      invoke<string[]>("lire_journal", { lignes: 80 }),
    ]);
    statut = st;
    journal = logs ?? [];
  }

  onMount(rafraichir);
</script>

<div class="group">
  <h2>Santé des moteurs</h2>
  <div class="barre">
    <button class="btn" onclick={rafraichir}><RefreshCw size={14} /> Actualiser</button>
    <button class="btn" onclick={() => invoke("ouvrir_dossier_logs")}><FolderOpen size={14} /> Dossier des logs</button>
    <button class="btn" onclick={() => invoke("afficher_capsule_test", { visible: true })}><Stethoscope size={14} /> Tester la capsule</button>
  </div>
  {#if statut}
    <div class="rows">
      <div class="row">
        <Activity size={16} strokeWidth={1.5} class="icon" />
        <div class="grow">
          <div class="label">Serveur cerveau (llama-server)</div>
          <div class="desc">
            Port {statut.port} ·
            {statut.prechauffe ? "Préchauffage en cours, la première commande attendra" : statut.llama_pret ? `Prêt (${statut.llama_ms} ms)` : "Arrêté (démarrera automatiquement)"}
          </div>
        </div>
      </div>
      <div class="row">
        <div class="grow">
          <div class="label">GPU</div>
          <div class="desc">
            {#if statut.gpu?.disponible}
              {statut.gpu.nom} · {statut.gpu.vram_utilisee_mo} / {statut.gpu.vram_totale_mo} Mo ({statut.gpu.utilisation_pct} %)
            {:else}
              Non détecté
            {/if}
          </div>
        </div>
      </div>
    </div>
  {/if}
</div>

<div class="group">
  <h2>Auto-vérification de parité</h2>
  <p class="sub">Exécute les contrôles contre les golden Python directement depuis l'application.</p>
  <div class="barre">
    <button class="btn" onclick={() => lancerParite("fonctions")}>Fonctions</button>
    <button class="btn" onclick={() => lancerParite("ancrage")}>Ancrage</button>
    <button class="btn" onclick={() => lancerParite("requetes")}>Requêtes</button>
    <button class="btn" onclick={() => lancerParite("vues")}>Vues</button>
    <button class="btn" onclick={() => lancerParite("semantique")}>Sémantique</button>
  </div>
  {#if sortieParite}<div class="desc">{sortieParite}</div>{/if}
</div>

<div class="group">
  <h2>Journal récent (sillage.log)</h2>
  <div class="rows">
    <div class="row log-box">
      {#if journal.length === 0}
        <span class="desc">Aucune ligne de journal pour le moment.</span>
      {:else}
        <pre>{journal.join("\n")}</pre>
      {/if}
    </div>
  </div>
</div>

<style>
  .barre { display: flex; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
  .grow { flex: 1; }
  .log-box { max-height: 320px; overflow-y: auto; align-items: flex-start; }
  pre {
    margin: 0;
    font-family: "Cascadia Code", Consolas, monospace;
    font-size: 11.5px;
    line-height: 1.45;
    white-space: pre-wrap;
    word-break: break-word;
    width: 100%;
    color: var(--text-2);
  }
</style>
