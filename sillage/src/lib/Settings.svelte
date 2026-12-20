<script lang="ts">
  import { onMount } from "svelte";
  import { invoke } from "@tauri-apps/api/core";
  import { listen } from "@tauri-apps/api/event";
  import Sidebar from "./Sidebar.svelte";
  import { nav, PAGES } from "./pages.svelte.js";
  import { synchroniserThemeFenetre } from "./theme";
  import Accueil from "./pages/accueil.svelte";
  import Historique from "./pages/historique.svelte";
  import Modeles from "./pages/modeles.svelte";
  import Micro from "./pages/micro.svelte";
  import Raccourcis from "./pages/raccourcis.svelte";
  import Securite from "./pages/securite.svelte";
  import Diagnostic from "./pages/diagnostic.svelte";
  import Parametres from "./pages/parametres.svelte";

  const map: Record<string, any> = {
    accueil: Accueil,
    historique: Historique,
    modeles: Modeles,
    micro: Micro,
    raccourcis: Raccourcis,
    securite: Securite,
    diagnostic: Diagnostic,
    parametres: Parametres,
  };

  let enPause = $state(false);

  const page = $derived({ Component: map[nav.current] ?? Accueil });
  const title = $derived(PAGES.find((p) => p.id === nav.current)?.label ?? "Sillage");

  onMount(() => {
    invoke<{ interface?: { theme: string; accent: string } }>("get_settings").then((s) => {
      const theme = s?.interface?.theme ?? "system";
      const accent = s?.interface?.accent ?? "blue";
      synchroniserThemeFenetre(theme, accent);
    });

    // « Sillage.exe --page nom » : revues et captures d'écran
    const unPage = listen<string>("ouvrir-page", (e) => {
      if (map[e.payload]) nav.current = e.payload;
    });

    const un = listen<{ theme: string; accent: string }>("theme-changed", (e) => {
      synchroniserThemeFenetre(e.payload.theme, e.payload.accent);
    });
    const unPause = listen("tray-pause-toggle", () => {
      enPause = !enPause;
      invoke("set_en_pause", { pause: enPause }).catch(() => {});
    });
    return () => {
      un.then((f) => f());
      unPage.then((f) => f());
      unPause.then((f) => f());
    };
  });
</script>

<div class="app">
  <Sidebar />
  <main class="content">
    <h1 class="page-title">{title}</h1>
    <section class="page-body">
      <page.Component />
    </section>
  </main>
</div>

<style>
  .app { display: flex; height: 100vh; }
  .content {
    flex: 1;
    padding: 24px 40px 40px;
    overflow-y: auto;
    height: 100vh;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    align-items: center;
  }
  .page-title {
    width: 100%;
    max-width: 860px;
    margin: 4px 0 18px;
    font-family: "Segoe UI Variable Display", "Segoe UI", sans-serif;
    font-size: 20px;
    font-weight: 600;
  }
  .page-body {
    width: 100%;
    max-width: 860px;
    display: flex;
    flex-direction: column;
    gap: 14px;
  }
</style>
