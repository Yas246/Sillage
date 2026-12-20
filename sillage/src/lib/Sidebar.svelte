<script lang="ts">
  import { nav, PAGES } from "./pages.svelte.js";
  import {
    Home, History, Database, Mic, Keyboard, ShieldCheck, Activity, Settings,
  } from "lucide-svelte";

  const icons: Record<string, any> = {
    Home, History, Database, Mic, Keyboard, ShieldCheck, Activity, Settings,
  };
</script>

<nav class="sidebar">
  <div class="brand">
    <span class="name">Sillage</span>
  </div>
  {#each PAGES as p}
    {@const Icon = icons[p.icon]}
    <button
      class={["item", { active: nav.current === p.id }]}
      onclick={() => (nav.current = p.id)}
    >
      <Icon size={17} strokeWidth={1.6} />
      <span>{p.label}</span>
    </button>
  {/each}
  <div class="spacer"></div>
  <span class="version num">v0.1.0</span>
</nav>

<style>
  .sidebar {
    width: 196px;
    height: 100vh;
    position: sticky;
    top: 0;
    overflow-y: auto;
    background: var(--sidebar-bg);
    border-right: 1px solid var(--border);
    display: flex;
    flex-direction: column;
    gap: 1px;
    padding: 14px 8px;
    box-sizing: border-box;
    flex-shrink: 0;
  }
  .brand {
    display: flex;
    align-items: center;
    min-height: 28px;
    padding: 2px 10px 12px;
  }
  .name {
    font-family: "Segoe UI Variable Display", "Segoe UI", sans-serif;
    font-weight: 600;
    font-size: 13px;
  }
  .item {
    display: flex;
    align-items: center;
    gap: 11px;
    height: 34px;
    padding: 0 10px;
    border: none;
    border-radius: var(--r);
    background: transparent;
    color: var(--text-2);
    font-size: 13px;
    text-align: left;
    cursor: pointer;
    transition: background 80ms ease;
  }
  .item:hover { background: var(--layer-hover); color: var(--text); }
  .item.active {
    background: var(--accent-soft);
    color: var(--accent);
    font-weight: 600;
  }
  .spacer { flex: 1; }
  .version { font-size: 11px; color: var(--text-3); padding: 0 10px; }
</style>
