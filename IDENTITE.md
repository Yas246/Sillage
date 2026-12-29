# L'identité de ZeDriver

**Tu dis où, il conduit : chaque mot que tu prononces devient un trait de la route.**

Un conducteur écoute, répète la destination, roule, s'arrête quand il le faut et dit
quand on est arrivé. L'app fait la même chose dans le même ordre. On le montre par la
route, par sa façon de parler, et par une mascotte qui rend tout cela drôle : le
rétroviseur. L'app ouvre le micro et lit l'écran ; le regard de la mascotte dit donc
toujours ce qui se passe vraiment.

Montrée à Alade le 28 décembre 2026. Le dessin est dans `website/src/brand.ts` et
`website/src/mascot.ts`, les variables du site dans `website/src/styles/identity.css`.

## Les mots

« Quoi » est ce que dirait un conducteur, en quatre mots au plus. « Comment » dit la
même chose sans image. L'un ne va jamais sans l'autre.

| État | Quoi | Comment (exemple) |
|---|---|---|
| Il écoute | **On va où ?** | Je t'écoute. |
| Tu parles | *(tes mots, à mesure)* | |
| Ta phrase est finie, pas encore lue | **J'ai entendu, un instant.** | Je t'écoute. |
| Il relit ta phrase, micro fermé | **Un instant.** | tes mots |
| Il a compris | **On y va.** | « Réponds à Paul que j'arrive » |
| Il agit | **On y va.** | J'ouvre Telegram |
| Il attend ton accord | **Ton feu vert ?** | Envoyer « J'arrive » à Paul Mensah. Dis « c'est d'accord », ou non. |
| C'est fait | **On y est.** | Le message est envoyé à Paul. |
| Tu as refusé | **On n'y va pas.** | Rien n'est envoyé. |
| Tu l'as arrêté | **Je m'arrête.** | Rien de plus n'est fait. |
| Il n'y arrive pas | **Ça bloque.** | Je ne trouve pas Marc. Rien n'est parti. |
| Mal entendu | **Pardon ?** | J'ai mal entendu, redis-le. |
| Pas une demande | **Je n'ai pas bougé.** | J'ai entendu « … ». Dis-moi quoi faire en une phrase. |
| Tu corriges | **On change de route.** | « … » |
| La suite attend | **Ensuite.** | « … » |
| En pause | **En pause.** | Ctrl + Maj + P pour reprendre |
| Fin | **À la prochaine.** | |

- L'accord se dit toujours « c'est d'accord », pas « feu vert » (mesuré, voir `AGENTS.md`).
- La dictée n'est pas une course : « Je t'écoute. », « J'écris… », sans route.
- Un lecteur d'écran dit la phrase simple : « ZeDriver t'écoute », pas « On va où ? ».
- Le site garde « Dis-le, ton ordi le fait. » et dit de l'accord : « Rien ne part sans
  ton feu vert. »

## Le logo

**La mascotte est le logo** (Alade, 2026-12-28 : « the mascot should be the logo and the
favicon »). Elle est sur l'icône de l'app, dans l'onglet du navigateur, et à côté du nom.

- La tuile est jaune, coins de 112 sur 512. La mascotte pend à son bord du haut, les yeux
  ouverts, tournée vers toi. C'est un portrait : elle ne dit rien du micro. Ce qui le dit,
  c'est elle dans la bande et à côté de l'heure.
- À 16, 24 et 32 px, un autre dessin, calé sur les pixels : pas de rotule, la tête droite,
  les yeux plus gros. Ne réduis jamais le grand.

| Fichier (`website/public/marque/`) | Pour |
|---|---|
| `logo.svg` | la tuile et le nom, côte à côte : haut de page, présentation. Dès 100 px de large |
| `icone.svg`, `icone-petite.svg` | la tuile seule, au-dessus et jusqu'à 32 px |
| `marque.svg`, `marque-une-couleur.svg` | la mascotte sans tuile, à coller contre un bord du haut |
| `nom.svg` | le nom seul, dès 14 px de haut |
| `signature.svg` | le nom posé sur la route : fin de film, bas de page, affiche. 200 px de large au moins |

Le Z du nom reste une route, vue par celui qui conduit : la barre du haut fait 1 quand
celle du bas fait 2,3. Quand la signature touche un bord, la route va jusqu'au bord. Tout
se refait par `node icons.mjs`, dans `website/`.

## La mascotte : Rétro

Le rétroviseur : il pend à un bord, il conduit, et vos regards se croisent. Vif, chaleureux,
un peu taquin, bon dans son métier. Il s'appelle **Rétro** (Alade, 2026-12-28 : « call him
Rétro »), avec l'accent. L'app, elle, s'appelle toujours ZeDriver : c'est à ZeDriver qu'on
parle, et Rétro est son visage.

**Un corps** nuit, plus large en haut, aux coins ronds. **Une tige** et une rotule. **Deux
grands yeux** blancs, une pupille nuit, un reflet. Pas de bouche, pas de sourcils : les
paupières, la tête et la tige jouent tout. Les paupières sont des arcs, jamais des droites :
droites, elles lui font un masque et l'air fâché.

**Il pend toujours à un bord** : celui de l'écran, de la bande, de la page, ou le dessous de
la route. C'est par là qu'il entre et qu'il sort.

### Son regard dit vrai

- **Yeux fermés vers le bas : le micro est fermé.** Jamais autrement, nulle part. Seul le
  logo garde les yeux ouverts : c'est un portrait.
- Yeux ouverts : il écoute ou il travaille. Il regarde la route, son travail, ou toi quand
  tu parles et quand il attend ta réponse.
- Un battement, un clin d'œil ou les yeux en arc du « On y est » durent moins d'une seconde.
- Il s'endort après la fermeture du micro, et se réveille avec son ouverture.

| Nom dans le code | Quand | Ce qu'il fait |
|---|---|---|
| `sleeping` | micro fermé, rien ne tourne ; en pause | yeux fermés, tête penchée |
| `listening` | **On va où ?** | il regarde la ligne où tes mots vont se poser |
| `hearing` | tu parles | il te regarde ; il revient à `listening` 600 ms après ta voix |
| `understood` | **On y va.**, au départ | un clin d'œil, une fois, puis la route |
| `working` | **On y va.**, une main à l'écran | il suit sa main (`towardHand`) |
| `thinking` | **On y va.**, rien à cliquer encore | d'un coin à l'autre |
| `asking` | **Ton feu vert ?** | tourné vers toi, les yeux ronds, immobile |
| `approved` | tu as dit oui | un petit saut, 520 ms |
| `arrived` | **On y est.** | les yeux en arc, puis il te regarde |
| `blocked` | **Ça bloque.** | désolé, il regarde à côté |
| `braking` | **Je m'arrête.**, **On n'y va pas.** | la tige se balance une fois |
| `pardon` | **Pardon ?**, **Je n'ai pas bougé.** | il penche la tête, un œil plus fermé |

### Son mouvement

Tout est dans `mascot.ts` : `animate(name, t)` rend la pose à la milliseconde `t`, sans rien
garder d'une image à l'autre. Les yeux partent d'abord, la tête suit 40 ms après.

| Mouvement | Durée | Courbe |
|---|---|---|
| Regarder ailleurs | yeux 140 ms, tête 300 ms | freiner |
| Battre des paupières | 70 fermer, 40 fermé, 130 rouvrir | rouler |
| Clin d'œil | 90 fermer, 170 fermé, 160 rouvrir | freiner, puis rouler |
| Entrer | 420 ms, yeux fermés ; un œil s'ouvre, puis l'autre | freiner |
| Sortir | 340 ms : les yeux se ferment, puis il remonte | en accélérant |
| Se réveiller | 340 ms, un œil 90 ms avant l'autre | rouler |
| S'endormir | yeux 260 ms, puis la tête, 700 ms en tout | rouler |
| Freiner | la tige part de 12 degrés, revient, s'arrête : 1 170 ms | amorti |

- Lui seul a le droit de dépasser un peu, une fois. La route ne rebondit jamais.
- **Au repos, il ne coûte rien.** `REPOS` dit quand il ne bouge plus : on arrête de
  redessiner. Endormi ou devant « Ton feu vert ? », il est une image fixe.
- En attente, il bat des paupières quatre fois en 26 secondes, puis plus du tout.
- Avec « réduire les animations », `posee(nom)` : il change d'expression sans bouger.

### Où il vit

| Lieu | Taille | Règle |
|---|---|---|
| La bande | 44 (55 en « Contraste ») | à gauche, pendu à son bord du haut, les points de ta voix juste sous lui |
| À côté de l'heure | l'icône | endormi sur jaune, yeux ouverts sur rouge, endormi sur gris avec deux barres |
| L'accueil | 190 | un par étape ; il se réveille quand le micro s'ouvre |
| Les pages vides | 96 | il dort |
| Le site | 200 et plus | il pend sous la route et suit sa main, ou le pointeur du visiteur |
| Le film | selon le plan | dans la bande, et à la fin : il descend de la route, un clin d'œil |

À 26 px on voit encore s'il dort ou non, mais plus ce qu'il ressent. Sous 56 px, le dessin
change tout seul. Il ne vit ni dans les Réglages, ni dans une liste pleine, ni sur une photo. Un seul à la fois ; dans une image de l'app, la bande garde le sien.

**Jamais** : les paupières plates ou penchées vers le nez, une bouche, des sourcils, des bras,
un corps jaune ou d'une autre couleur (sur la nuit : `SUR.nuit`, un liseré jaune), dans le
vide sans bord, penché de plus de 20 degrés, en blanc sur du noir.

## Les couleurs

| Nom | Valeur | Son travail | Contraste |
|---|---|---|---|
| Jaune | `#FFC91F` | l'app, et la route déjà faite | 10,5 avec la nuit ; 1,5 sur blanc |
| Nuit | `#161B4D` | la route, la bande, l'encre | 16,2 avec le blanc |
| Blanc | `#FFFFFF` | les traits, les mots sur la nuit | 16,2 sur la nuit |
| Corail | `#FF7A63` | l'arrêt : il t'attend, ou il est bloqué | 6,3 avec la nuit |
| Vert | `#2FD08A` | ton oui, une demi-seconde | 8,1 avec la nuit |
| Ciel | `#8AB6FF` | ce qui n'est pas ZeDriver : ton écran | 7,9 avec la nuit |
| Nuit douce | `#B9BDE0` | « comment », sur la nuit | 8,8 |
| Nuit qui reste | `#6B72B0` | la route à faire. Des traits, jamais des mots | 3,6 |
| Rouge, gris | `#D92D3A`, `#6B6F86` | la barre des menus seulement | 4,8 et 5,0 avec le blanc |

- **Sur du clair**, on écrit en nuit. Le jaune n'y est qu'un fond, jamais un mot ni un trait.
- **Sur du sombre**, la bande garde un liseré `#656888` : sur un écran noir, la nuit
  seule ne se voit pas (1,3). À « Ton feu vert ? », il devient corail et épais.
- Le corail ne décore pas. S'il est là, on attend quelqu'un.
- Dans l'app, la route prend la couleur choisie dans les Réglages ; le jaune devient
  celle par défaut. Le corail de l'arrêt ne change jamais. « Contraste » garde le même
  dessin en noir et blanc.

## Les lettres

Toutes en licence OFL, toutes déjà là.

- **Gabarito** : ce qu'il dit. 900 pour le nom et les titres, 700 pour « quoi »
  (`blood/app/assets/fonts/Gabarito-Bold.ttf`). Ce fichier
  n'a que le latin de base : n'y écris ni un nom de personne ni des mots dictés.
- **Figtree** : le reste du site, 500 et 600.
- **Inter** : le reste de l'app, et tes mots dans la bande.

## Les formes

- **Un mot, un trait.** Sa longueur est celle du mot, un mot d'une lettre est un point
  (`toDashes()` dans `brand.ts`). Au-delà de 24 mots, deux voisins font un seul trait.
- L'écart entre deux traits vaut deux fois leur épaisseur. Bouts toujours ronds.
- La voix reste en points. Un point, c'est ta voix ; un trait, c'est la route. Dans la bande,
  onze par cinq juste sous Rétro, toujours au même endroit : ils disent que le micro est
  ouvert. Micro fermé, il n'y en a aucun.
- Une route est horizontale ou suit la diagonale du Z. Elle s'épaissit vers le bas.
- **La bande** : 468 x 62, fond nuit, et son contour dit à qui c'est le tour. **Rond** : c'est à
  toi. **Pointu à droite** : il roule. **Coins coupés, bord corail épais** : il t'attend, et rien
  d'autre n'a cette forme. À gauche, Rétro. Les mots commencent à 70 et ne bougent jamais de
  côté : ce qu'il dit en Gabarito 14, la phrase en Inter 15. À droite, à la fin seulement, un
  signe sans rond autour : une coche, une croix, une barre. En bas, la route, en traits de 4.
  Tout est dans `blood/BANDE.md`.
- **Sa main** à l'écran : un disque jaune cerné de nuit, au bord blanc, dont le milieu est sur
  ce qu'il touche. **La note** et la durée d'une session ont le fond, le bord et les coins de la
  bande ; la note devient corail quand elle porte ce à quoi tu vas dire oui.
- Boutons : coins de 16. Pas de pilule, elle ressemble à un trait.

## Le mouvement

Rouler `cubic-bezier(0.65, 0, 0.35, 1)`, freiner `cubic-bezier(0.23, 1, 0.32, 1)`.
Rien ne rebondit : un bon conducteur freine tôt. La mascotte a ses propres règles, plus haut.

1. **Un mot arrive** : son trait se pose dessous, de gauche à droite. 160 ms, freiner.
   Quand la phrase dépasse la bande, seuls les mots visibles ont leur trait.
2. **On y va** : tes mots restent, les traits s'écartent sur toute la largeur et la bande
   devient pointue, 320 ms. Puis ta phrase monte et devient la destination, 300 ms.
3. **Une étape finit** : la route s'allume jusqu'à n / (n + 2), n étant les étapes finies,
   320 ms. On ne sait jamais combien il en reste ; le dernier trait attend « On y est. »
4. **Il cherche** : le trait devant lui respire, 1,8 s, après une demi-seconde sans nouvelle.
5. **Ton feu vert ?** : les coins se coupent et le bord devient corail en 220 ms, puis plus
   rien ne bouge. L'immobilité est le signal.
6. **Tu dis oui** : le bord est vert 500 ms, puis ça repart.
7. **On y est** : les traits qui restent s'allument, 400 ms en tout.
8. **La bande** entre et sort par un fondu de 140 ms, sans glisser. En sortant, les points
   s'éteignent et Rétro ferme les yeux d'abord.

Avec « réduire les animations », les couleurs changent et rien ne se déplace.

## Le son

Calme, court, jamais un bruit de voiture. « On y va » se dit long, court, long : c'est
la signature, trois notes douces (90, 45 et 90 ms) qui montent au départ et se posent à
l'arrivée. « Ton feu vert ? » est deux notes qui restent en l'air, « Ça bloque » une
seule, grave. Même timbre partout, proche d'un piano électrique feutré. Dans le film, la
musique reste dessous et les trois notes tombent sur les trois traits de la signature.

## Interdit

- Volant, moteur, compteur, damier, lignes de vitesse, klaxon, flèche de curseur.
- Un autre visage que celui de la mascotte, ou des yeux sur le Z.
- Un vrai panneau de route, l'allure d'une marque de voiture ou d'une compagnie de taxi.
- Lueur, dégradé, ombre dure, papier, écriture à la main.
- Déguiser quelqu'un en conducteur, ou imiter un accent par écrit.
- Une image de conduite sans la phrase simple à côté.

## Le zémidjan

À Cotonou, le conducteur de tous les jours est le zémidjan, le taxi-moto, en chemise
jaune ([Afrik.com](https://www.afrik.com/benin-a-la-decouverte-des-zemidjans),
[Le Petit Journal](https://lepetitjournal.com/cotonou/zem-les-taxis-moto-du-benin-299763)).
La couleur change d'une ville à l'autre. Le mot veut dire à peu près « emmène-moi vite »,
en fon selon Afrik.com ; d'autres sources parlent du gungbe.

Notre jaune en est voisin et cela suffit. **On n'écrit nulle part que le nom ou la
couleur viennent de là** : Alade ne l'a pas dit. On ne reprend ni la chemise, ni le
numéro, ni la moto.
