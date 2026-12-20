<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { Play, Plus, Trash2, Search, Check } from "lucide-svelte";

  interface EntreeHistorique {
    id: number;
    horodatage: string;
    dicte: string;
    temoin: string;
    accord: number;
    duree_stt_s: number;
    duree_cerveau_s: number;
    duree_action_s: number;
    intention: string;
    statut: string;
    message: string;
    chemin_wav: string;
  }

  let entrees = $state<EntreeHistorique[]>([]);
  let filtre = $state("");
  let message = $state("");
  let rejouerId = $state<number | null>(null);
  let bancOuvert = $state<number | null>(null);
  let bancCategorie = $state("banc");
  let bancAttendu = $state("");

  async function charger() {
    entrees = await invoke<EntreeHistorique[]>("historique_lister", {
      filtre,
      limite: 150,
    });
  }

  onMount(charger);

  async function confirmerRejeu(id: number) {
    rejouerId = null;
    message = "Rejeu lancé…";
    await invoke("historique_rejouer", { id });
  }

  function ouvrirBanc(e: EntreeHistorique) {
    bancOuvert = bancOuvert === e.id ? null : e.id;
    bancAttendu = e.intention || e.dicte;
  }

  async function validerBanc(id: number) {
    const chemin = await invoke<string>("historique_ajouter_banc", {
      id,
      categorie: bancCategorie,
      attendu: bancAttendu,
    });
    bancOuvert = null;
    message = `Ajouté au banc : ${chemin}`;
  }

  async function vider() {
    await invoke("historique_vider");
    message = "Historique vidé";
    await charger();
  }
</script>

<div class="group">
  <h2>Historique des commandes</h2>
  <p class="sub">Base SQLite locale : recherchez, rejouez ou ajoutez un extrait au banc audio personnel.</p>
  <div class="barre">
    <div class="champ">
      <Search size={14} />
      <input type="search" bind:value={filtre} oninput={charger} placeholder="Filtrer par dictée, intention ou résultat…" />
    </div>
    <button class="btn" onclick={charger}>Actualiser</button>
    <button class="btn danger" onclick={vider} disabled={entrees.length === 0}><Trash2 size={14} /> Vider</button>
  </div>
  {#if message}<div class="note">{message}</div>{/if}
</div>

<div class="rows">
  {#if entrees.length === 0}
    <div class="row"><span class="desc">Aucune entrée dans l'historique pour l'instant.</span></div>
  {:else}
    {#each entrees as e (e.id)}
      <div class="bloc-entree">
        <div class="row">
          <div class="grow">
            <div class="ligne-haut">
              <strong>{e.dicte}</strong>
              <span class="statut {e.statut}">{e.statut}</span>
            </div>
            <div class="desc meta">
              <span>{e.horodatage}</span>
              {#if e.accord > 0}<span>accord {(e.accord * 100).toFixed(0)} %</span>{/if}
              {#if e.duree_stt_s > 0}<span>STT {e.duree_stt_s.toFixed(2)}s</span>{/if}
              {#if e.duree_cerveau_s > 0}<span>LLM {e.duree_cerveau_s.toFixed(2)}s</span>{/if}
              {#if e.duree_action_s > 0}<span>Act {e.duree_action_s.toFixed(2)}s</span>{/if}
            </div>
            {#if e.intention || e.message}
              <div class="desc">{e.intention}{e.message ? ` · ${e.message}` : ""}</div>
            {/if}
          </div>
          <div class="btns">
            <button class="btn" onclick={() => (rejouerId = rejouerId === e.id ? null : e.id)} title="Rejouer"><Play size={13} /> Rejouer</button>
            <button class="btn" onclick={() => ouvrirBanc(e)} title="Ajouter au banc"><Plus size={13} /> Banc</button>
          </div>
        </div>
        {#if rejouerId === e.id}
          <div class="banc-form">
            <span class="desc grow">Rejouer « {e.dicte} » ?</span>
            <button class="btn" onclick={() => (rejouerId = null)}>Annuler</button>
            <button class="btn primary" onclick={() => confirmerRejeu(e.id)}><Play size={13} /> Confirmer</button>
          </div>
        {/if}
        {#if bancOuvert === e.id}
          <div class="banc-form">
            <input type="text" bind:value={bancCategorie} placeholder="Catégorie (banc, aveugle…)" style="width:140px" />
            <input type="text" bind:value={bancAttendu} placeholder="Résultat attendu" class="grow" />
            <button class="btn primary" onclick={() => validerBanc(e.id)}><Check size={13} /> Ajouter</button>
          </div>
        {/if}
      </div>
    {/each}
  {/if}
</div>

<style>
  .barre { display: flex; gap: 8px; margin-bottom: 10px; }
  .champ { flex: 1; display: flex; align-items: center; gap: 6px; }
  .champ input { flex: 1; }
  .note { font-size: 12px; color: var(--accent); margin-bottom: 6px; }
  .bloc-entree + .bloc-entree { border-top: 1px solid var(--border); }
  .ligne-haut { display: flex; align-items: center; gap: 8px; }
  .statut {
    font-size: 11px;
    padding: 1px 6px;
    border-radius: 8px;
    border: 1px solid var(--border);
  }
  .statut.verifie, .statut.ok { color: var(--ok); border-color: var(--ok); }
  .statut.echec, .statut.erreur { color: var(--err); border-color: var(--err); }
  .meta { display: flex; gap: 10px; font-variant-numeric: tabular-nums; flex-wrap: wrap; }
  .btns { display: flex; gap: 6px; flex-shrink: 0; }
  .banc-form {
    display: flex;
    gap: 8px;
    padding: 8px 14px 12px;
    background: var(--layer);
  }
  .grow { flex: 1; }
</style>
