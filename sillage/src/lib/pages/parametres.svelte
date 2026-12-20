<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { Palette, Sparkles, Sliders, Check } from "lucide-svelte";
  import FluentSelect from "../FluentSelect.svelte";
  import { ACCENTS, synchroniserThemeFenetre } from "../theme";

  let theme = $state("system");
  let accent = $state("blue");
  let llamaCtx = $state(12288);
  let llamaPort = $state(8317);
  let navMaxLignes = $state(26);
  let antiEchoS = $state(3.0);
  let tacheTimeoutS = $state(90);
  let saved = $state(false);

  const themeOptions = [
    { value: "system", label: "Système" },
    { value: "light", label: "Clair" },
    { value: "dark", label: "Sombre" },
  ];

  const accentOptions = Object.entries(ACCENTS).map(([value, v]) => ({
    value,
    label: v.label,
  }));

  onMount(async () => {
    const s = await invoke<any>("get_settings");
    if (s?.interface) {
      theme = s.interface.theme ?? "system";
      accent = s.interface.accent ?? "blue";
    }
    llamaCtx = s?.llama_ctx ?? 12288;
    llamaPort = s?.llama_port ?? 8317;
    navMaxLignes = s?.nav_max_lignes ?? 26;
    antiEchoS = s?.anti_echo_s ?? 3.0;
    tacheTimeoutS = s?.tache_timeout_s ?? 90;
  });

  async function enregistrerApparence(nouveauTheme: string, nouvelAccent: string) {
    theme = nouveauTheme;
    accent = nouvelAccent;
    await synchroniserThemeFenetre(theme, accent);
    await invoke("set_appearance", { theme, accent });
    saved = true;
    setTimeout(() => (saved = false), 1500);
  }

  async function enregistrerMoteur() {
    const s = await invoke<any>("get_settings");
    await invoke("save_settings", {
      maj: {
        ...s,
        llama_ctx: Number(llamaCtx),
        llama_port: Number(llamaPort),
        nav_max_lignes: Number(navMaxLignes),
        anti_echo_s: Number(antiEchoS),
        tache_timeout_s: Number(tacheTimeoutS),
      },
    });
    saved = true;
    setTimeout(() => (saved = false), 1800);
  }
</script>

<div class="group">
  <h2>Apparence</h2>
  <p class="sub">Appliqué immédiatement à la fenêtre principale et à la capsule.</p>
  <div class="rows">
    <div class="row">
      <Palette size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Thème</div>
        <div class="desc">Système, clair ou sombre (Mica Windows 11)</div>
      </div>
      <FluentSelect
        value={theme}
        options={themeOptions}
        width="150px"
        onchange={(v) => enregistrerApparence(v, accent)}
      />
    </div>
    <div class="row">
      <Sparkles size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Accent</div>
        <div class="desc">Couleur des contrôles actifs</div>
      </div>
      <FluentSelect
        value={accent}
        options={accentOptions}
        width="150px"
        onchange={(v) => enregistrerApparence(theme, v)}
      />
    </div>
  </div>
</div>

<div class="group">
  <h2>Comportement du cerveau et de la session</h2>
  <div class="rows">
    <div class="row">
      <Sliders size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Contexte llama-server (tokens)</div>
        <div class="desc">12 288 recommandé pour le prompt et la vue écran</div>
      </div>
      <input type="number" bind:value={llamaCtx} min="4096" max="32768" step="1024" style="width:100px" />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Port local llama-server</div>
        <div class="desc">Écoute uniquement sur 127.0.0.1</div>
      </div>
      <input type="number" bind:value={llamaPort} min="1024" max="65535" style="width:100px" />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Éléments affichés par vue écran</div>
        <div class="desc">Plafond de lignes après tri sémantique (défaut 26)</div>
      </div>
      <input type="number" bind:value={navMaxLignes} min="10" max="60" style="width:100px" />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Fenêtre anti-répétition (secondes)</div>
        <div class="desc">Ignore une dictée identique dans ce délai</div>
      </div>
      <input type="number" bind:value={antiEchoS} min="0" max="15" step="0.5" style="width:100px" />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Expiration d'une tâche en attente (secondes)</div>
        <div class="desc">Durée pendant laquelle Sillage attend un complément dicté</div>
      </div>
      <input type="number" bind:value={tacheTimeoutS} min="15" max="300" step="5" style="width:100px" />
    </div>
  </div>
</div>

<div class="pied">
  <button class="btn primary" onclick={enregistrerMoteur}><Check size={14} /> Enregistrer</button>
  {#if saved}<span class="savednote">Réglages enregistrés</span>{/if}
</div>

<style>
  .grow { flex: 1; }
  .pied { display: flex; align-items: center; gap: 12px; }
  .savednote { font-size: 12px; color: var(--ok); }
</style>
