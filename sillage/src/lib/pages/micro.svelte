<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { Mic, Activity, Check } from "lucide-svelte";

  let micros = $state<string[]>([]);
  let microNom = $state("Intel");
  let vadThreshold = $state(0.5);
  let vadRelease = $state(0.35);
  let vadSilence = $state(0.55);
  let accordMin = $state(0.7);
  let testEnCours = $state(false);
  let resultatTest = $state("");
  let enregistre = $state(false);

  onMount(async () => {
    const [s, liste] = await Promise.all([
      invoke<any>("get_settings"),
      invoke<string[]>("lister_micros"),
    ]);
    micros = liste ?? [];
    const nom: string = s?.micro_nom ?? "Intel";
    // Le réglage peut n'être qu'un début de nom (« Intel ») : la liste montre le micro
    // correspondant ; s'il n'en existe aucun, le réglage reste visible tel quel.
    const cherche = nom.toLowerCase();
    const correspond = micros.find((m) => m.toLowerCase() === cherche)
      ?? micros.find((m) => m.toLowerCase().includes(cherche));
    if (correspond) {
      microNom = correspond;
    } else {
      microNom = nom;
      micros = [nom, ...micros];
    }
    vadThreshold = s?.vad_threshold ?? 0.5;
    vadRelease = s?.vad_release ?? 0.35;
    vadSilence = s?.vad_silence_s ?? 0.55;
    accordMin = s?.stt_accord_min ?? 0.7;
  });

  async function tester() {
    testEnCours = true;
    resultatTest = "Capture pendant 2 secondes…";
    try {
      const r = await invoke<{ ok: boolean; message: string; niveau_max: number }>("tester_micro", {
        nom: microNom,
        dureeMs: 2000,
      });
      resultatTest = r.message;
    } finally {
      testEnCours = false;
    }
  }

  async function sauver() {
    const s = await invoke<any>("get_settings");
    await invoke("save_settings", {
      maj: {
        ...s,
        micro_nom: microNom,
        vad_threshold: vadThreshold,
        vad_release: vadRelease,
        vad_silence_s: vadSilence,
        stt_accord_min: accordMin,
      },
    });
    enregistre = true;
    setTimeout(() => (enregistre = false), 1800);
  }
</script>

<div class="group">
  <h2>Microphone</h2>
  <p class="sub">Capture native cpal en 16 kHz mono (avec rééchantillonnage automatique si nécessaire).</p>
  <div class="rows">
    <div class="row">
      <Mic size={16} strokeWidth={1.5} class="icon" />
      <div class="grow">
        <div class="label">Périphérique d'entrée</div>
        <div class="desc">Sélection par nom (repli automatique sur le micro par défaut)</div>
        <div class="actions">
          {#if micros.length > 0}
            <select class="choix" bind:value={microNom} aria-label="Microphone">
              {#each micros as m}
                <option value={m}>{m}</option>
              {/each}
            </select>
          {:else}
            <input type="text" bind:value={microNom} style="width:220px" />
          {/if}
          <button class="btn" onclick={tester} disabled={testEnCours}>
            <Activity size={14} /> {testEnCours ? "Test…" : "Tester (2 s)"}
          </button>
        </div>
      </div>
    </div>
    {#if resultatTest}
      <div class="row"><span class="desc">{resultatTest}</span></div>
    {/if}
  </div>
</div>

<div class="group">
  <h2>Détection de parole et contrôle croisé</h2>
  <div class="rows">
    <div class="row">
      <div class="grow">
        <div class="label">Seuil de déclenchement VAD ({vadThreshold.toFixed(2)})</div>
        <div class="desc">Probabilité minimale pour ouvrir un segment de parole</div>
      </div>
      <input type="range" min="0.2" max="0.9" step="0.05" bind:value={vadThreshold} />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Seuil de maintien VAD ({vadRelease.toFixed(2)})</div>
        <div class="desc">Hystérésis pour maintenir la parole active</div>
      </div>
      <input type="range" min="0.1" max="0.8" step="0.05" bind:value={vadRelease} />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Silence de fin de phrase ({vadSilence.toFixed(2)} s)</div>
        <div class="desc">Durée de silence avant couper le segment</div>
      </div>
      <input type="range" min="0.3" max="1.5" step="0.05" bind:value={vadSilence} />
    </div>
    <div class="row">
      <div class="grow">
        <div class="label">Accord minimal Parakeet / témoin ({Math.round(accordMin * 100)} %)</div>
        <div class="desc">En dessous, la transcription est écartée par sécurité</div>
      </div>
      <input type="range" min="0.5" max="0.95" step="0.05" bind:value={accordMin} />
    </div>
  </div>
</div>

<div class="pied">
  <button class="btn primary" onclick={sauver}><Check size={14} /> Enregistrer</button>
  {#if enregistre}<span class="note">Réglages du microphone enregistrés</span>{/if}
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
  .grow { flex: 1; }
  .pied { display: flex; align-items: center; gap: 12px; }
  .note { font-size: 12px; color: var(--ok); }
</style>
