<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { CheckCircle2, XCircle, RefreshCw, Check, Play } from "lucide-svelte";

  interface EtatModele {
    id: string;
    nom: string;
    role: string;
    chemin: string;
    present: boolean;
    taille_mo: number;
  }

  let modeles = $state<EtatModele[]>([]);
  let ggufs = $state<string[]>([]);
  let ggufActif = $state("");
  let note = $state("");
  let redemarrage = $state(false);

  async function verifier() {
    modeles = await invoke<EtatModele[]>("verifier_modeles_cmd");
    ggufs = await invoke<string[]>("lister_modeles_gguf");
    const s = await invoke<any>("get_settings");
    ggufActif = ggufs.find((g) => g.toLowerCase().includes("1.7b")) ?? ggufs[0] ?? "";
    if (s?.llama_model) ggufActif = s.llama_model;
  }

  async function enregistrerGguf() {
    await invoke("choisir_modele_gguf", { cheminRelatif: ggufActif });
    note = "Modèle cerveau sélectionné (appliqué au prochain démarrage du serveur)";
    setTimeout(() => (note = ""), 2500);
  }

  async function redemarrer() {
    redemarrage = true;
    note = "Démarrage et préchauffage de llama-server…";
    try {
      note = await invoke<string>("redemarrer_serveur");
    } catch (e) {
      note = `Échec serveur : ${e}`;
    } finally {
      redemarrage = false;
    }
  }

  onMount(verifier);
</script>

<div class="group">
  <h2>Modèle du cerveau (GGUF)</h2>
  <div class="rows">
    <div class="row">
      <div class="grow">
        <div class="label">Fichier GGUF utilisé par llama-server</div>
        <div class="desc">Fichiers détectés dans <code>models/</code></div>
        <div class="actions">
          {#if ggufs.length > 0}
            <select class="choix" bind:value={ggufActif} aria-label="Modèle cerveau">
              {#each ggufs as g}
                <option value={g}>{g}</option>
              {/each}
            </select>
          {/if}
          <button class="btn primary" onclick={enregistrerGguf}><Check size={14} /> Appliquer</button>
          <button class="btn" onclick={redemarrer} disabled={redemarrage}>
            <Play size={14} /> {redemarrage ? "Préchauffage…" : "Préchauffer / Mesurer"}
          </button>
        </div>
      </div>
    </div>
    {#if note}<div class="row"><span class="desc">{note}</span></div>{/if}
  </div>
</div>

<div class="group">
  <h2>Modèles locaux et bibliothèques</h2>
  <p class="sub">Vérification de la présence des modèles sur disque (partagés sans duplication).</p>
  <div class="barre">
    <button class="btn" onclick={verifier}><RefreshCw size={14} /> Revérifier</button>
  </div>
  <div class="rows">
    {#each modeles as m (m.id)}
      <div class="row">
        {#if m.present}
          <CheckCircle2 size={16} class="ic ok" />
        {:else}
          <XCircle size={16} class="ic err" />
        {/if}
        <div class="grow">
          <div class="label">{m.nom} <span class="taille">{m.present ? `${m.taille_mo} Mo` : "Manquant"}</span></div>
          <div class="desc">{m.role} · <code>{m.chemin}</code></div>
        </div>
      </div>
    {/each}
  </div>
</div>

<style>
  /* Les options sont longues (nom de microphone, chemin d'un modèle) : la liste passe sous
     le texte de la ligne et s'arrête avec des points de suspension. */
  .actions {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 8px;
  }
  .choix {
    flex: 1 1 240px;
    min-width: 0;
    max-width: 100%;
    text-overflow: ellipsis;
  }
  .barre { margin-bottom: 10px; }
  .grow { flex: 1; min-width: 0; }
  .taille { font-size: 11.5px; color: var(--text-3); margin-left: 6px; font-variant-numeric: tabular-nums; }
  code { font-size: 11px; opacity: 0.8; word-break: break-all; }
</style>
