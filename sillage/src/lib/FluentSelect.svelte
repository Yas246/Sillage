<script lang="ts">
  import { ChevronDown, Check } from "lucide-svelte";

  let {
    value,
    options,
    width = "180px",
    onchange,
  }: {
    value: string;
    options: { value: string; label: string }[];
    width?: string;
    onchange?: (v: string) => void;
  } = $props();

  let open = $state(false);
  const label = $derived(options.find((o) => o.value === value)?.label ?? value);

  function pick(v: string) {
    open = false;
    onchange?.(v);
  }
</script>

<svelte:window onclick={(e) => {
  const t = e.target as HTMLElement | null;
  if (open && t && !t.closest(".fselect")) open = false;
}} />

<div class="fselect" style="width: {width}">
  <button class="fbtn" aria-haspopup="listbox" aria-expanded={open} onclick={() => (open = !open)}>
    <span class="flabel">{label}</span>
    <ChevronDown size={14} strokeWidth={2} />
  </button>

  {#if open}
    <div class="fpop" role="listbox">
      {#each options as o}
        <button class={["fopt", { sel: o.value === value }]} role="option" aria-selected={o.value === value} onclick={() => pick(o.value)}>
          <span>{o.label}</span>
          {#if o.value === value}<Check size={13} strokeWidth={2.5} />{/if}
        </button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .fselect { position: relative; flex-shrink: 0; }
  .fbtn {
    width: 100%;
    min-height: 30px;
    padding: 4px 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    border: 1px solid var(--border);
    border-bottom-color: rgba(128, 128, 128, 0.35);
    border-radius: var(--r);
    background: var(--layer);
    color: var(--text);
    font-family: inherit;
    font-size: 13px;
    cursor: pointer;
  }
  .fbtn:hover { background: var(--layer-hover); }
  .flabel { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .fpop {
    position: absolute;
    top: calc(100% + 4px);
    left: 0;
    right: 0;
    z-index: 60;
    max-height: 240px;
    overflow-y: auto;
    background: var(--pop-bg);
    border: 1px solid var(--border);
    border-radius: var(--r-lg);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
    padding: 4px;
  }
  .fopt {
    width: 100%;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 7px 10px;
    border: none;
    border-radius: var(--r);
    background: transparent;
    color: var(--text);
    font-family: inherit;
    font-size: 13px;
    text-align: left;
    cursor: pointer;
  }
  .fopt:hover { background: var(--layer-hover); }
  .fopt.sel { color: var(--accent); font-weight: 600; }
</style>
