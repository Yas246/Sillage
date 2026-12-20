<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { Keyboard, Volume2, Power, Check } from "lucide-svelte";
  import FluentSelect from "../FluentSelect.svelte";

  let raccourci = $state("Ctrl+Alt+Space");
  let modeRaccourci = $state("maintenir");
  let demarrageAuto = $state(false);
  let sonsActifs = $state(true);
  let volumeSons = $state(70);
  let enregistre = $state("");
  let erreur = $state("");

  const modes = [
    { value: "maintenir", label: "Maintenir pour parler" },
    { value: "bascule", label: "Appuyer pour démarrer / arrêter" },
  ];

  onMount(async () => {
    const s = await invoke<any>("get_settings");
    if (s?.interface) {
      raccourci = s.interface.raccourci ?? "Ctrl+Alt+Space";
      modeRaccourci = s.interface.mode_raccourci ?? "maintenir";
      demarrageAuto = Boolean(s.interface.demarrage_auto);
      sonsActifs = Boolean(s.interface.sons_actifs ?? true);
      volumeSons = Number(s.interface.volume_sons ?? 70);
    }
  });

  function capturer(e: KeyboardEvent) {
    if (!e.ctrlKey && !e.altKey && !e.shiftKey) return;
    if (["Control", "Alt", "Shift", "Meta"].includes(e.key)) return;
    e.preventDefault();
    const parts: string[] = [];
    if (e.ctrlKey) parts.push("Ctrl");
    if (e.altKey) parts.push("Alt");
    if (e.shiftKey) parts.push("Shift");
    const k = e.key === " " ? "Space" : e.key.length === 1 ? e.key.toUpperCase() : e.key;
    parts.push(k);
    raccourci = parts.join("+");
  }

  async function sauver() {
    erreur = "";
    try {
      const s = await invoke<any>("get_settings");
      await invoke("save_settings", {
        maj: {
          ...s,
          interface: {
            ...s.interface,
            raccourci,
            mode_raccourci: modeRaccourci,
            demarrage_auto: demarrageAuto,
            sons_actifs: sonsActifs,
            volume_sons: volumeSons,
          },
        },
      });
      enregistre = "Raccourcis et sons enregistrés";
      setTimeout(() => (enregistre = ""), 2000);
    } catch (err) {
      erreur = String(err);
    }
  }
</script>

<div class="group">
  <h2>Déclenchement vocal</h2>
  <p class="sub">Fonctionne depuis n'importe quelle application Windows sans voler le focus.</p>
  <div class="rows">
    <div class="row">
      <Keyboard size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Raccourci clavier global</div>
        <div class="desc">Cliquez dans le champ puis pressez la combinaison souhaitée</div>
      </div>
      <input type="text" bind:value={raccourci} onkeydown={capturer} style="width:165px;text-align:center" />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Mode d'activation</div>
        <div class="desc">Maintenir la touche ou basculer à chaque appui</div>
      </div>
      <FluentSelect
        value={modeRaccourci}
        options={modes}
        width="220px"
        onchange={(v) => (modeRaccourci = v)}
      />
    </div>
    <div class="row">
      <Power size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Lancer Sillage au démarrage de Windows</div>
        <div class="desc">Désactivé par défaut</div>
      </div>
      <button
        type="button"
        class={demarrageAuto ? "toggle on" : "toggle"}
        aria-pressed={demarrageAuto}
        aria-label="Lancer Sillage au démarrage de Windows"
        onclick={() => (demarrageAuto = !demarrageAuto)}
      ></button>
    </div>
  </div>
</div>

<div class="group">
  <h2>Sons de retour</h2>
  <div class="rows">
    <div class="row">
      <Volume2 size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Retours sonores discrets</div>
        <div class="desc">Début d'écoute, fin, validation et erreur</div>
      </div>
      <button
        type="button"
        class={sonsActifs ? "toggle on" : "toggle"}
        aria-pressed={sonsActifs}
        aria-label="Activer les sons de retour"
        onclick={() => (sonsActifs = !sonsActifs)}
      ></button>
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Volume des sons ({volumeSons} %)</div>
      </div>
      <input type="range" min="0" max="100" step="5" bind:value={volumeSons} disabled={!sonsActifs} />
      <button class="btn" onclick={() => invoke("tester_son")} disabled={!sonsActifs}>Tester</button>
    </div>
  </div>
</div>

<div class="pied">
  <button class="btn primary" onclick={sauver}><Check size={14} /> Enregistrer</button>
  {#if enregistre}<span class="ok-msg">{enregistre}</span>{/if}
  {#if erreur}<span class="err-msg">{erreur}</span>{/if}
</div>

<style>
  .grow { flex: 1; }
  .pied { display: flex; align-items: center; gap: 12px; }
  .ok-msg { font-size: 12px; color: var(--ok); }
  .err-msg { font-size: 12px; color: var(--err); }
</style>
