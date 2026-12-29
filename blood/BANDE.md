# La bande

La petite plaque sombre qui dit ce que ZeDriver entend, fait et demande. Ce document dit ce
qu'elle montre, pourquoi, et ce qui ne doit jamais changer. L'identité (couleurs, lettres,
Rétro) est dans `../IDENTITE.md`.

| Fichier | Ce qu'il tient |
|---|---|
| `view/hud.blood` | `Moment` et `Hud` : les faits que l'app donne. Un champ faux, et la bande ment |
| `view/bar.blood` | tout le dessin et tout le mouvement |
| `view/mascot.blood` | Rétro : ses poses, son horloge |
| `view/overlay.blood` | la fenêtre, la phrase pour les lecteurs d'écran, la planche des états |
| `view/pointer.blood` | sa main, et la note, quand un texte est trop long pour la bande |
| `view/letters.blood` | la largeur des lettres, pour décider sans mesurer |
| `view/film.blood` | une conversation de 35 secondes, et une longue attente, pour les captures et les tests |

## L'idée

Chaque mot que tu dis pose un trait. Compris, les traits s'écartent et deviennent la route, qui
s'allume à mesure. Rétro pend au bord du haut, à gauche. Les points sous lui disent que le micro
est ouvert, jamais autre chose.

## Le contour dit à qui c'est le tour

On le lit du coin de l'œil, sans lire un mot.

| Contour | Il veut dire | Moments |
|---|---|---|
| rond | c'est à toi, ou c'est fini | `Waiting`, `Words`, `Rereading`, `Correcting`, `Arrived`, `Note`, `Blocked`, `Stopped`, `Pardon`, la dictée |
| pointu à droite | il roule | `Understood`, `DoingStep` |
| coins coupés, bord épais corail | il t'attend | `Asking`, et rien d'autre |

Le corail du bord ne sert qu'à `Asking`. « Contraste » n'a pas de corail : le bord passe de 2 à
5 points, et la forme suffit. Le vert ne paraît qu'une demi-seconde, après un « oui ».

## Les moments

| Moment | Petite ligne | Phrase | Rétro |
|---|---|---|---|
| `Waiting` | Je t'écoute. | On va où ? | écoute |
| `Words` | Je t'écoute. | tes mots ; trop longs, on voit les derniers | te regarde quand tu parles |
| `Rereading`, micro ouvert | Je t'écoute. | tes mots ; aucun encore : J'ai entendu, un instant. | pareil ; il cherche après 3 s |
| `Rereading`, micro fermé | Un instant. | tes mots ; aucun encore : J'ai entendu. | pareil, sans points |
| `Understood` | J'ai compris, on y va. | ta demande, trois lignes au plus | clin d'œil |
| `Correcting` | On change de route. | ta correction | te regarde |
| `DoingStep` | ta demande | ce qu'il fait | regarde sa main ; cherche après 8 s (`thinking`) |
| `Asking` | Ton feu vert ? | le geste, où, et le texte exact | tourné vers toi, immobile |
| `Arrived`, `Note` | On y est. | le résultat | content, une fois |
| `Blocked` | Ça bloque. | ce qui manque, et quoi faire | désolé |
| `Stopped` | Je m'arrête. | ce qui n'est pas fait | un coup de frein |
| `Pardon` | Pardon ? | quoi redire | penche la tête |
| `Dictating`, `Writing`, `Pause` | Je t'écoute. J'écris… En pause. | tes mots, ou la touche | selon le micro |

À côté :

- `reading` : une phrase finie attend d'être lue (`Controller.waiting`). `Waiting` se montre alors comme
  `Rereading`.
- `overheard` : ce que tu dis pendant qu'il fait prend la petite ligne. **Jamais sur une question.**
- `reminder` : sur une question, ce qu'il faut faire d'abord (« Lis d'abord tout le texte. »), à la
  place de « Dis « c'est d'accord » ou « non » ».
- `misheard` : un « oui » trop court. « Pas « oui », dis « c'est d'accord » ».
- `answer_hint` : les touches, quand le micro est fermé.
- `up_next`, `others` : la demande qui attend, dans une petite plaque de l'autre côté du bord.

## Ce qui ne change jamais

1. **Les mots ne bougent pas de côté.** À pleine longueur, toute phrase commence au même point : 70
   du bord gauche dans Net, 82 dans Contraste. La pointe sort à droite, dans une place gardée pour elle.
2. **La vérité n'attend pas.** Une question, un arrêt, un micro fermé se voient dès l'image
   suivante, quoi qu'il y ait encore en route.
3. **« On va où ? » ne se dit que si rien de ce que tu as dit n'attend**, 200 ms ou 12 s, même si
   tu dis autre chose entre-temps. Sinon tu crois n'avoir pas été entendu.
4. **Les points disent le micro**, et seulement lui. Ses yeux sont fermés seulement si `awake` est
   faux.
5. **Ce à quoi tu dis oui se lit en entier.** `overflows` décide, par le compte des lettres et jamais
   trop peu. S'il dit oui, tout va dans la note et la bande dit « À lire en entier en haut à droite. »
6. **La note ne descend jamais sous 13 points.** Elle s'élargit d'abord, puis passe en colonnes. Si
   rien ne suffit, `note_fits` dit non et rien n'est envoyé.
7. **Une phrase qui apprend quelque chose à la personne ne se coupe pas** : elle prend jusqu'à
   quatre lignes.
8. **La route ne recule pas et ne promet rien.** Après n étapes finies, n / (n + 2) est allumé. Le
   dernier trait attend « On y est. »
9. **Rien ne bouge sans nouvelle**, sauf le trait qui respire quand il travaille, et Rétro qui bat
   des paupières quatre fois en 26 secondes. Devant une question, plus rien ne bouge.
10. **Les clics la traversent.** Donc aucun bouton : comment répondre est toujours du texte.
11. **Une seule phrase pour qui ne la voit pas**, la phrase simple (`spoken`) : ni la route, ni le
    feu, ni le nom de Rétro.

## Le mouvement

Tout est une fonction du temps : `Timeline` garde les dernières secondes, `draw` peint n'importe
quel instant. Rien ne s'accumule d'une image à l'autre. Les ressorts ne rebondissent pas ; changer
de cible en route garde la place et la vitesse. S'arrêter est plus vif que partir.

| Nom | Durée | Pour |
|---|---|---|
| `PLATE` | 0,30 s | la largeur, le contour quand il part |
| `BRAKE` | 0,22 s | la hauteur, les coins coupés, le bord épais |
| `ROAD` | 0,32 s | les traits qui s'écartent, une étape qui s'allume |
| `ARRIVAL` | 0,40 s | la route qui s'allume jusqu'au bout |
| `TRAVEL` | 0,30 s | ta phrase, qui monte et devient la destination |
| `SIGN` | 0,26 s | la coche, la croix, la barre |

- **Les mots** : l'ancien s'efface en 90 ms ; 70 ms après le début, le neuf paraît en 130 ms et
  monte de 5 points. Il attend 40 ms de plus si la plaque grandit de plus de 24.
- **Tes mots** ne passent pas : ils se remplacent. Leur trait se pose en 160 ms, 30 ms entre deux
  mots arrivés ensemble.
- **« J'ai entendu, un instant. »** : l'invitation part tout de suite, la phrase ne vient qu'après
  0,24 s. Une lecture plus rapide ne montre donc aucun éclair de texte. La plaque ne bouge pas.
- **Une étape de moins de 300 ms** cède la place sans passage : sinon, deux fondus se marchent dessus.
- **« C'est d'accord »** : le vert tient 0,5 s, puis il repart.
- **Le trait devant lui respire** en 1,8 s, après 0,5 s sans nouvelle, à 20 images par seconde.
- **Elle entre et sort** par le fondu de sa fenêtre, 140 ms. En sortant, les points s'éteignent et il
  ferme les yeux d'abord.
- **« Réduire les animations »** : la plaque, la route et Rétro prennent leur place d'un coup, le
  trait ne respire plus. Les mots se fondent, les points de la voix restent : c'est une mesure.
- **« Contraste »** garde les mouvements de la plaque et de la route ; Rétro y change de pose sans bouger.

## Les mesures

| En points | Net | Contraste |
|---|---|---|
| longueur, et la pointe | 468 + 16 | 520 + 18 |
| hauteur sans route, avec | 58, 62 | 70, 74 |
| une ligne de plus | 20 | 24 |
| la phrase, la petite ligne | 15, 12,5 | 17,5, 14,5 |
| « Ton feu vert ? » | 18 | 20 |
| Rétro, et son milieu | 44, à 35 | 55, à 42 |
| un trait, le vide, la hauteur sous lui | 4, 8, 10 | 5, 9, 13 |
| rayon rond, et pointu ou coupé | 18, 8 | 18, 8 |
| coins coupés | 15 | 15 |
| bord, et à l'arrêt | 1, 2,5 | 2, 5 |

La fenêtre fait 574 x 216, toujours. La plaque se pose à 20 points de son bord et grandit de
l'autre côté. Les couleurs sont dans `theme.bar_colors`.

## Ce qui se pose à côté

Même fond, même bord, même coin que la bande (`bar.card_style`), et ses couleurs : l'œil les relie.

- **Sa main** : un disque jaune, cerné de nuit, au bord blanc, 28 points ; noir et blanc, 34 points,
  dans Contraste. Son milieu est sur le point touché. Jamais de flèche : un concurrent en a une.
- **La note**, en haut à droite. Son bord devient celui de l'arrêt (corail, épais) quand elle porte
  le texte d'un accord, et seulement alors.
- **La durée d'une session** : une plaque de 34 points de haut, un point corail.

## Dans le code

Trois lignes à ne pas « simplifier » :

- Pas de triangles : `ui` les peint sous les traits et leurs bords laissent un fil. Tout est fait de
  traits, 230 au plus par image (`ui` s'arrête à 256).
- `at_most` et `sure_lines` comptent la place d'un texte sans la mesurer. `ui` ne connaît une
  largeur qu'une image plus tard, et n'en retient que mille : un long accord se couperait au hasard.
- `m.question` est la largeur de « Ton feu vert ? », connue d'avance pour la même raison.

Si Inter change de version, refais la table : `python3 view/letters.py` (il faut `fonttools`).

## Ce qu'elle coûte

Temps processeur du vrai programme, tous ses fils, en part d'un seul cœur (M4 Pro, 28 décembre
2026, apparence Net, médiane de six mesures de 12 s, trois au repos) :

| | app d'avant (59d2c01) | app avec celle-ci |
|---|---|---|
| au repos, bande cachée | 0,02 % | 0,02 % |
| quelqu'un parle, trois mots par seconde | 1,9 % | 2,1 % |
| il travaille, une étape toutes les 3 s | 1,8 % | 1,8 % |
| « Ton feu vert ? » | 1,3 % | 1,4 % |

Mesuré en mode sûr hors écran (`FLASH_SAFE`, `FLASH_SAFE_HEADLESS`), avec les évènements du moteur
et du pilote joués par un script, sans modèle chargé, les deux versions côte à côte. Le temps est celui
que compte le noyau (`proc_pid_rusage`). Hors écran, ce que macOS dépense à composer la fenêtre n'y est pas.

La bande en fait entre un tiers et deux cinquièmes. Une copie dont elle ne dessine rien, lancée en même
temps que la vraie, dépense encore 0,8 à 1 % micro ouvert (la vraie : 1,1 à 1,7 % ce jour-là) : c'est la
boucle, réveillée par le micro.

`ui` 0.0.24 rend chaque réveil de la boucle à la fenêtre de devant et la refait, même si rien n'a
changé : micro ouvert, la bande est redessinée 40 fois par seconde, 66 quand quelqu'un parle (l'ancienne :
80 dans tous les cas). Pour baisser le coût, réveiller moins souvent compte donc double.

## Regarder, avant de dire que c'est fini

    blood build flash.snap.main -o /tmp/snap
    /tmp/snap --scene bar --look net --theme dark --size 1722x1660 --headless-render planche.png --frames 3
    /tmp/snap --scene film --at 10400 --look contraste --theme light --headless-render image.png --frames 4
    /tmp/snap --scene waiting --at 6000 --look net --theme light --headless-render attente.png --frames 4
    /tmp/snap --scene note --look net --size 1280x720 --headless-render note.png --frames 3

La première montre tous les moments, la deuxième un instant du film (`--motion reduced`, `--edge top`),
la troisième l'attente d'une phrase qui n'est pas encore lue, la dernière le plus long texte que la
note accepte. Rien ne s'ouvre à l'écran.

`blood test view` tient les règles d'en haut. Les noms disent la règle : `the_words_never_move`,
`the_truth_is_never_late`, `what_was_heard_is_not_asked_again`, `dots_mean_the_microphone`,
`a_consent_is_never_half_shown`,
`the_longest_sentences_are_whole`, `the_road_only_grows_and_the_last_dash_waits`,
`silence_draws_nothing`, `less_motion_puts_everything_in_place`. Si l'un d'eux gêne, c'est la règle
qu'on change, avec Alade, pas le test.
