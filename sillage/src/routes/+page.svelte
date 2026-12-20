<script lang="ts">
  import { getCurrentWindow } from "@tauri-apps/api/window";
  import Capsule from "$lib/Capsule.svelte";
  import Settings from "$lib/Settings.svelte";

  // Chaque fenêtre Tauri charge la même SPA ; on route sur le label.
  // Hors de l'application (aperçu dans un navigateur), `?fenetre=capsule` choisit la vue.
  const estTauri = "__TAURI_INTERNALS__" in window;
  const label = estTauri
    ? getCurrentWindow().label
    : (new URLSearchParams(location.search).get("fenetre") ?? "main");
</script>

{#if label === "capsule"}
  <Capsule />
{:else}
  <Settings />
{/if}
