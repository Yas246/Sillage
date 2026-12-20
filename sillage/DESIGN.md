# DESIGN.md — Sillage (hérité de flash-stt-v3)

**Monde visuel :** Fluent natif Windows 11 · icônes Lucide · densité compacte pro. Tout gradient de marque est interdit.

## Matériaux
- Fenêtre principale : **Mica** (tauri windowEffects), fond translucide par-dessus. Surfaces internes en blanc/noir alpha.
- Capsule : **carte opaque** (`#26262a` en sombre, `#fbfbfd` en clair), contour 1 px, radius 8 px. Aucune transparence : le texte doit rester lisible par-dessus n'importe quelle page. Sa fenêtre a la hauteur exacte de son contenu (une ligne pour « Écoute… », plus pour le plan ou la confirmation).

## Couleurs
- Accent : suit le réglage utilisateur, défaut **#60cdff** (sombre) / **#0067c0** (clair). Contrôle accent : fond accent, texte contrasté. Jamais en gradient.
- Séparateurs : 1 px (`rgba(255,255,255,.083)` sombre, `rgba(0,0,0,.09)` clair).

## Formes
- Radius : 4 px (contrôles), 8 px (cartes/menus/capsule). Jamais plus.
- Listes déroulantes aux options longues (microphone, modèle) : sous le texte de la ligne, jamais à côté.
- Focus ring : 2 px accent + 1 px extérieur.

## Typographie
- **Segoe UI Variable**, fallback `"Segoe UI"`. Body 13 px/20 · Titre page 20 px/28 semibold · Titre section 14 px/20 semibold.
- Chiffres tabulaires (`font-variant-numeric: tabular-nums`) pour durées, latences, compteurs.

## Structure des pages
- Chaque page = **groupes de réglages** : titre de section 14 px semibold, puis des **rows de 40 px** séparées par des séparateurs 1 px ; icône Lucide 16 px à gauche, label + description, contrôle à droite.
- Une seule carte autorisée : le statut de l'Accueil (layer + radius 8 px).

## Icônes
- **Lucide** (`lucide-svelte`), stroke 1.5, 16 px inline / 17 px sidebar. Aucun emoji.

## Mouvement
- Capsule : apparition par fondu de 120 ms. Ailleurs : 80 ms sur background.
