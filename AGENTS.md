# ZeDriver, pour qui modifie le code

`blood/` est l'application (Blood), `website/` la page de présentation
(Astro, site statique, sans React). L'interface et le site parlent français, tutoient,
et n'utilisent pas de tiret cadratin.

**Le code et les commits s'écrivent en anglais, et le code n'a pas de commentaires** (voir
les deux premières décisions).

`blood/` et `website/` viennent de github.com/Yas246/Flash-STT (commit 48a165b), où
l'app s'appelait Flash STT. Leur histoire y est restée, avec l'app Rust `app/` que
certaines notes ci-dessous citent.

## Décisions

- **Le code et les commits sont en anglais** (Alade, 2026-12-29 : « yes, switch to English
  and write the rule in AGENTS.md ») : messages de commit, noms de fichiers, de fonctions,
  de types, de variables et de classes CSS.
  - Restent en français, exprès : ce que la personne lit ou entend, les mots que l'app
    écoute, et les consignes du modèle local, car ses mesures ont été faites avec elles.
  - Un nom déjà enregistré ou en circulation ne change pas : réglages, base, adresses
    (`/telecharger/…`), ancres, et l'événement `telechargement` envoyé à Owlee.
  - Les anciens commits gardent leur texte : on ne réécrit pas un historique publié.
- **Pas de commentaires dans le code** (Alade, 2026-12-29 : « And we really don't need those
  comment. Remove them »). Un nom clair dit ce que fait le code ; le pourquoi va ici ou dans
  le message de commit. Ne restent que les lignes qu'un outil lit (`#!`, directives) et les
  fichiers des autres (`speech/vendor`). Les anciens commentaires sont dans l'historique git,
  avant ce jour.
- **Une seule app, ZeDriver, sur tous les systèmes** (Alade, 2026-12-28) : « We are
  unifying here. Sillage should not exist anymore because the one we are building should
  be cross plateform. I mean, works accross all plateform. » Ce que Sillage, l'agent
  Windows de Yas246, savait faire est passé dans `blood/`, pour Mac et Windows ensemble.
  Son dernier état (Rust, prototype Python, voix d'essai) reste sous l'étiquette git
  `sillage-2026-12-28`. Une fonction n'est finie que quand elle marche sur chaque
  système livré. Linux vient après.
- **Une identité de conducteur** (Alade, 2026-12-28) : « We need a driver like identity ».
  Tout la suit : l'app, le site, le film de lancement.
  - Elle est écrite dans `IDENTITE.md` : la route, les phrases de la bande, les couleurs,
    le mouvement. Montrée à Alade le 2026-12-28.
  - « The dark bar that display the message of our agent » se dessine avec soin, états et
    petits mouvements compris.
  - « The landing page should change and follow accordingly to the driver them. » Cela
    remplace « Keep the current website » pour l'allure de la page.
  - Le film de lancement se fait avec Higgsfield : une personne à l'accent français
    d'Afrique parle à son ordinateur, « calm sound on the background ». Lui a donc des
    voix ; le film du site, non.
  - Le film de lancement est arrêté (Alade, 2026-12-28), après le premier brouillon
    (« On va où ? », cinq villes) : « This is the worst launch video that I've ever seen in
    my life. I will give you the direction later on. Leave the lunch video ». On n'y touche
    plus et on ne dépense rien chez Higgsfield avant sa direction. Ne pas repartir de ce
    brouillon.
  - Le lancement se fait avec la vidéo du site, `zedriver-demo-route` (Alade, 2026-12-28 :
    « I will use that video for launch too. »).
  - Des trois directions montrées, Alade a dit du rétroviseur (deux yeux qui regardent) :
    « The third onne look good in some way », puis « We can use it as a mascot to make it
    look fun » (2026-12-28). La route est donc l'identité, et le rétroviseur la mascotte.
    Puis « the mascot should be the logo and the favicon » : il remplace le Z partout,
    icône de l'app comprise. Il s'appelle Rétro (« call him Rétro »).
    Son regard dit vrai : yeux fermés quand le micro est fermé, sur toi quand tu parles
    ou qu'il attend ton feu vert, sur son travail le reste du temps.
- **La vidéo du site part de celle de Benson** (Alade, 2026-12-28) : « Download the video
  on Benson page and make it the basement of our. » On en garde la construction (un bureau
  filmé en entier, une petite barre qui écrit ce qu'elle entend, des ordres courts à la
  suite), jamais les images, le nom ni la marque : tout est redessiné pour ZeDriver.
  - La musique est un vrai morceau libre de droits (Alade, 2026-12-28 : « I don't like the
    backround sound. You can find a non license music online »), pas un son fabriqué :
    « Breath » de HoliznaCC0, domaine public (opengameart.org/content/funk-collection).
  - Aucune voix (Alade, 2026-12-28 : « We don't need a voice plz ») : les ordres se lisent
    à l'écran, mot après mot.
  - Elle a été refaite (Alade, 2026-12-28 : « We need to change the demo video on our
    landing page. ») : `zedriver-demo-route`, 29 s en boucle. Le fond d'écran est une
    route ; chaque ordre la fait rouler, et à la fin elle devient le Z de ZeDriver. Rétro
    dort, se réveille, conduit et te fait un clin d'œil. La bande est celle de l'app,
    dessinée par le même code ; l'ordre n'est écrit que là, et la caméra s'en approche.
- **Plus de thème papier** (Alade, 2026-12-28) : « We might need to remove the paper them
  that we have on zedriver. We don't need that theme anymore plz. »
- **La mission : tu parles, ZeDriver exécute** (Alade, 2026-12-28) : « That's the main
  mission of our app. You talk to zedrive and it execute. ZeDriver should execute
  instruction from first principles. » Un ordre passe d'abord par la fonction du système
  qui le fait (luminosité, mode sombre, Wi-Fi, Bluetooth, mode avion, son, musique,
  fenêtres, désinstaller), puis l'app relit l'état avant de dire « fait ». Cliquer dans
  les menus comme une personne ne vient qu'après, quand le système n'offre rien de direct.
  Pareil sur Mac et sur Windows.
  - Les réglages dits en premier se font sans modèle, et lui ne reçoit que la suite
    (`command.lead`). Lui donner un geste « régler » l'embrouillait : 26 demandes
    réussies sur 29, contre 28 sans. Ne le remets pas.
- **On travaille dans ce dépôt, et l'app s'appelle ZeDriver** (Alade, 2026-12-28) :
  « On devrait pas travaille sur ce repos. Le repos normal est ceci
  https://github.com/Yas246/Sillage. Nous allons l'appeler zedriver. » Le nom dit que
  l'app conduit l'ordinateur de la personne. On n'ajoute plus rien à Flash-STT.
- **On garde le site actuel et Blood** (Alade, 2026-12-28) : « Keep the current website
  and blooad usage plz. » Le site reste ce projet Astro, à la même adresse ; son allure
  suit depuis l'identité de conducteur (plus haut). L'app reste la version Blood.
- **ZeDriver reprend ce que Flash STT avait** (2026-12-28) : au premier lancement, le
  dossier « Flash STT » (modèles, réglages, historique) devient « ZeDriver »
  (`Paths.under`). L'identifiant est `com.zecreator.zedriver` : Mac redemande donc le
  micro et l'accord Accessibilité. Flash STT doit être quitté avant. Les noms internes
  (`flash.*`, `flash_*`, `FLASHSTT_*`, `flashstt.db`, `flashstt.log`) ne changent pas.
- **Le but principal est de piloter l'ordinateur à la voix** (2026-12-26), comme
  Skydive d'OpenAI (openai.com/index/meet-skydive) : on dit ce qu'on veut, l'app
  le fait dans les apps ouvertes. La dictée est une partie de ce but, pas le but.
  Devant un choix, ce qui fait avancer le pilotage passe avant.
- **Le but est de faire mieux que Skydive** (2026-12-27), pas de l'égaler : plus rapide
  et plus sûr. Cela se mesure (temps par geste, demandes réussies, gestes faits en
  trop) : on n'écrit nulle part « mieux que Skydive » sans un chiffre à nous.
- **La page du site doit être simple et comprise par tous ceux qui y arrivent**
  (2026-12-27) : on y parle à quelqu'un qui ne sait pas ce qu'est un modèle.
  Une seule idée : tu dis où aller, il t'y conduit. Six parties, un seul bouton, un aplat
  de couleur par partie, Gabarito et Figtree. Plus de cursive ni de trait de stylo.
- **Une seule route traverse toute la page** (2026-12-28) : la page est le Z de ZeDriver.
  La barre du haut naît sous le titre, un trait par mot ; la diagonale passe dans chaque
  partie (`Road.astro`, ses traits sont les mots d'une phrase) ; la barre du bas porte le
  téléchargement, « On y est. » Les traits s'allument quand on descend, en CSS.
  - À « Rien ne part sans ton feu vert. », la route s'arrête : la suite ne s'allume que si
    le visiteur répond « C'est d'accord » (`Approval.astro`, deux cases à cocher et du CSS).
  - La mascotte (`Mascot.astro`, animée par `gaze.ts`) a quatre moments : elle suit la
    route qui naît puis le film, te regarde à l'arrêt, dort là où le micro est fermé, est
    contente à l'arrivée. Une seule bouge à la fois ; au repos, rien ne tourne. En haut de
    page, elle et le nom font le logo : la page est jaune comme sa tuile, elle pend donc à
    son bord. Sur un téléphone, ce logo est la seule du premier écran.
  - Tout est complet sans script et avec « réduire les animations ».
  - La diagonale est droite parce que ses passages sont mesurés. Après un texte ou une
    hauteur changés : `npm run build && node road-line.mjs && npm run build`.
  - `animation-timeline` s'écrit propriété par propriété, jamais à côté du raccourci
    `animation` : la compression du CSS les fusionne et les navigateurs refusent la règle.
- **Le film du site ne ment pas** (2026-12-28) : il ouvre la page (`Film.astro`) et ne
  montre que des ordres que l'app sait faire, avec les phrases de sa bande (la liste et le code
  qui les prouve : `FILM.md` du film). Il tourne sans le son, un bouton met la musique. Ses
  sous-titres sont dans `public/film.vtt`, tirés des mêmes heures que l'image.
- **Le site vend, il ne liste pas les limites** (Alade, 2026-12-27) : « You oversell and
  you will meet the expectation of the market. » Pas de score d'essai, de prérequis ni de
  section sur ce qui manque. On dit fort ce que l'app fait ; on n'écrit pas qu'elle fait
  ce qu'elle ne fait pas : la case Linux dit « Bientôt ».
- **Le site ne parle pas du Mac** (Alade, 2026-12-27) : « we can't mentioned Mac because
  it's available on all system ». On y dit « ton ordi », « ton ordinateur ». Les systèmes
  ne sont nommés qu'au téléchargement et dans la réponse sur l'ouverture bloquée.
- **Rien de technique à faire, tout se clique** (Alade, 2026-12-27) : « They are not an
  engineer. » Ni commande, ni Terminal, ni nom de modèle, sur le site comme dans
  l'introduction. Ce qu'il faut installer, l'introduction l'installe.
- **Le site montre le pilotage, pas la dictée** (2026-12-26). « Ce n'est pas une app
  de dictée » : l'ouverture et la démonstration montrent un ordinateur qui obéit, et
  l'image de partage le dit. La dictée n'a qu'une réponse dans les questions. Le site est en Astro.
- **L'app passe en Blood** (2026-12-26), le langage d'Anomaly (blood-lang.org). Le
  portage est dans `blood/`, un paquet par domaine (`core`, `mac`, `speech`, `engine`,
  `pilot`, `view`, `app`), compilateur fixé à 0.0.24 dans `workspace.blood`. L'app Rust
  de `app/` reste la référence du comportement tant que la version Blood n'est pas
  validée par la personne : mêmes réglages, même historique, mêmes phrases. Blood est
  encore en pré-alpha : on ne change de compilateur qu'exprès. Le moteur de voix reste
  transcribe.cpp, et le peu d'Objective-C tient dans `native/`.
  - Vérifier, depuis `blood/` : `blood check`, `blood test <paquet>`, `blood lint <paquet>`.
    Le zip : `./bundle.sh`, qui ne laisse jamais de `.app` nu sur le disque.
  - Essayer le programme entier sans toucher au Mac : `FLASH_SAFE=1` (faux bureau,
    faux Mac, ni raccourci ni son), `FLASH_SAFE_HEADLESS=1` (aucune fenêtre) et
    `FLASH_SCRIPT` (`app/script.blood`), toujours avec un `HOME` d'essai.
  - Restent à voir pour de vrai : micro, collage, raccourcis, icône de la barre,
    glisser l'app dans Accessibilité, pilotage des vraies apps.
- **Mac, Windows et Linux** (Alade, 2026-12-27) : « This app should work on Mac, Window
  and Linux ». Une seule app, la version Blood, pour les trois ; l'app Rust ne sert
  Windows que jusque-là.
  - Vérifié ce jour-là : `ui` ouvre des fenêtres sur les trois systèmes, et le code se
    compile pour Linux et Windows. Il ne s'assemble pas depuis un Mac (il manque leurs
    outils) : Linux se construit dans Docker, Windows demande une vraie machine.
  - À refaire par système : `mac/` (micro, raccourcis, collage, frappe, lecture de
    l'écran), `app/native`, et les bibliothèques de `speech/vendor`.
  - Le site et le README ne promettent un système que le jour où sa version se
    télécharge.
  - Windows passe d'abord (Alade, 2026-12-27 : « We need windows and mac »). Même app :
    les fonctions `flash_*` de `mac/native`, `app/native` et `engine/native` se réécrivent
    pour Windows, sous les mêmes noms. Blood 0.0.24 et `llama-server` b12359 existent
    déjà pour Windows. La machine d'essai est celle que GitHub prête aux projets publics.
  - Comment l'app Windows est faite (2026-12-27). Le C est dans `blood/mac/native/win/`
    et dans les fichiers `*_win.c`, sous les mêmes noms que le Mac ; en Blood, on choisit
    avec `if std.os.windows()`, et toute fonction C doit exister des deux côtés.
    - Données dans `%APPDATA%\ZeDriver`. L'ancienne app garde `com.flashstt.app` : on
      n'y touche pas, les deux peuvent être installées.
    - `ui` ne sait surveiller aucun descripteur sur Windows : tout réveille son fil par
      un message (`flash_win_wake_ui`), jamais par une attente en boucle.
    - La voix passe par Vulkan (toutes les cartes graphiques), sinon par le processeur.
    - `zedriver.exe head …` veille sur `llama-server` et l'emporte avec l'app.
    - Pour défaire un chemin venu du système, `std.path.…_in(std.path.host_flavor(), p)` :
      `parent_view` et `file_name_view` ne connaissent que `/`, même sur Windows.
    - Brancher Claude Code, Codex ou OpenCode ne s'y propose pas (`flash.view.AGENTS`) :
      Blood n'y ouvre pas la prise dont ils ont besoin. Le modèle du PC, lui, y est.
    - Il y reste toujours une fenêtre, cachée au besoin. Sans carte graphique, Windows
      se fige parfois (1 fois sur 180) quand la dernière emporte le dessin : pile dans
      `d3d10warp`. `blood/freeze.ps1`, par `windows-freeze.yml`, rejoue ce cas sur huit machines.
    - Sans carte graphique, la page et la voix se disputent les processeurs : on en laisse
      un à la page (`flash_speech_threads`). Les petits modèles vont deux fois plus vite
      fenêtre ouverte (4,3 s à 2,3 s), Turbo allégé perd 8 % (48 s à 52 s pour un fichier).
    - Un modèle lent sur le PC (`Links.slow` : processeur seul, ou une lecture de plus de
      2 s) ne fait pas d'aperçu et ne lit qu'après 1,5 s de silence : une lecture commencée
      met jusqu'à 30 s à s'arrêter, et le vrai texte attendait derrière. Pour comparer
      deux versions : `windows-duel.yml`, tour à tour sur la même machine.
      0.4.6 contre 0.4.7, six machines, Turbo allégé : une dictée passe de 87 s à 54 s.
    - 0.4.5 est la première à essayer sur Windows (2026-12-27) : une version d'essai sur
      GitHub (`--prerelease`), sans lien sur le site pour l'instant.
      Sans carte graphique, Turbo allégé met 54 s pour 5,6 s de voix sur 4 processeurs.
    - Une version à essayer sort de `blood/bundle.ps1`, lancé par `.github/workflows/
      windows.yml`, qui ouvre aussi l'app et la photographie (`blood/app-trial.ps1`).
- **Un accord dit quoi et où** (2026-12-27, version Blood) : « Envoyer » dans « Paul » :
  « Bonne nuit » ? Le modèle avait écrit à Maman chez Paul, et « Cliquer sur
  « Envoyer » ? » ne le montrait pas. Un refus arrête la demande, sans autre essai, et
  un texte déjà dans le champ n'y est pas réécrit.
- **Rune, pas Tauri** (2026-12-26). L'interface est native, sans webview ni
  JavaScript. La révision de Rune est fixée dans `app/Cargo.toml`.
- **Aucun modèle dans le binaire ni dans l'installeur** (2026-12-26). La
  personne télécharge le sien, pour qu'on puisse en proposer plusieurs. Le
  premier lancement montre `models::SUGGESTED`, le conseillé en tête.
- **Deux apparences : Net, par défaut, et Contraste.** Le thème papier (« Cahier »,
  2026-12-26) a été retiré le 28 décembre 2026 à la demande d'Alade, avec ses lignes,
  sa cursive et ses polices : n'en remets rien dans l'app. Qui l'avait choisi retrouve
  l'app en Net. Pas de lueur, pas de dégradé, pas de cartes empilées. TerpPilot est la
  référence à dépasser, pas à copier.
- **L'icône est Rétro sur une tuile jaune** (Alade, 2026-12-28 : « the mascot should be
  the logo and the favicon »). Pas de flèche de curseur : un concurrent a déjà un disque
  bleu à flèche blanche. Le dessin est dans `website/src/mascot.ts`, `website/icons.mjs`
  en tire tous les fichiers, et `view/guide.blood` le trace pour la tuile à glisser.
- **La bande par-dessus les apps** laisse passer les clics et ne prend jamais
  le clavier. Elle ne se déplace donc pas à la souris : six places au choix.
- **Le texte est prêt à l'arrêt** (2026-12-26). `app/src/ahead.rs` transcrit à
  chaque pause pendant qu'on parle ; l'arrêt ne lit que ce qui manque. Un mot dit
  après la dernière pause fait toujours tout relire : la vitesse ne coûte jamais
  un mot. N'ajoute pas d'attente fixe entre l'arrêt et l'insertion.
- **Une dictée faite d'ordres agit au lieu d'écrire** (2026-12-26).
  `app/src/command.rs` reconnaît des tournures connues (ouvrir, quitter, cliquer
  sur un nom, touches, onglets, défilement, son, recherche), seules ou
  enchaînées ; le moindre reste en fait du texte. Aucun modèle n'interprète
  l'ordre. Il part après 0,6 s de silence, le temps d'ajouter « et écris… ».
  « Écris » seul est du texte. Réglage « Piloter à la voix », activé par défaut.
- **Agir passe par l'accord Accessibilité, pas par des images**
  (`app/src/platform/screen.rs`) : on lit les noms à l'écran, rien n'est
  photographié ni envoyé. Un bouton qui envoie, paie ou supprime n'est cliqué que
  si son nom a été dit en entier. Mac seulement ; Windows ne sait qu'ouvrir.
- **Une demande, des étapes** (2026-12-26). `app/src/pilot/` : un raccourci à part
  (voir plus bas), on dit ce qu'on veut, l'app regarde l'écran, fait un geste,
  regarde encore. Les mains (`Hands`) sont les mêmes pour tous et la tête se
  choisit : un modèle sur le Mac (par défaut), Claude Code, Codex
  ou OpenCode.
- **Sur Mac, le raccourci principal pilote** (2026-12-26) : `Maj+Cmd+Espace`
  parle au Mac, `Ctrl+Maj+A` dicte. L'introduction apprenait à dicter : « Can you
  please open telegram? » s'écrivait au lieu d'ouvrir Telegram.
- **On sait toujours où il en est** : « J'ai compris : … », des points pendant
  qu'il fait, une coche quand c'est fini, et une phrase quand il n'a pas compris.
  Rien n'est ignoré en silence.
- **Le silence est coupé avant de transcrire** (`ahead::voiced`) : le micro
  étant déjà ouvert, quatre secondes de silence faisaient répondre « ... » à Whisper.
- **La langue reste fixée au français** : l'anglais y est bien compris, et la
  détection automatique comprend moins bien les phrases courtes.
- **On ouvre une conversation, pas une demande** (2026-12-26), comme Skydive.
  Un appui, puis on parle : chaque pause finit une demande, et ce
  qui est dit pendant qu'il travaille attend son tour. « Stop » arrête le geste,
  « c'est tout » ou Échap ferme, et une minute sans rien ferme aussi.
  Il se souvient des six dernières demandes, le temps de la conversation.
- **Le modèle qui agit se charge à l'ouverture d'une conversation** (2026-12-28), une fois le
  modèle de voix en place, jamais au lancement ni pour une dictée : il prend 3 Go, rendus
  après cinq minutes sans demande.
- **Un petit modèle comprend d'abord, agit ensuite.** « Et à Maman aussi » est
  réécrit en demande entière (`local::whole`) avant le pilotage : donner tout
  l'historique au pilote ne réussissait qu'une suite sur trois.
- **À voix haute, l'accord est « c'est d'accord », pas « oui »** (`pilot/talk.rs`,
  2026-12-26). Mesuré : Whisper entend « Oui. » pour « hum » et « Louis »,
  et comprend mal « je confirme ». La
  phrase doit être exactement un accord, et le micro s'être ouvert après la question.
  Aucun modèle n'en décide. Pendant le pilotage, aucun ordre direct ne
  s'exécute : « entrée » passerait à côté du garde-fou.
- **La 0.4.4 est publiée** (Alade, 2026-12-27 : « yes, publish 0.4.4 and make it the Mac
  download »). Publier une version : `./bundle.sh`, commit, `gh release create` avec le
  `.dmg`, puis le lien dans `site.ts` et le README, puis le site. Elle demande macOS 15.
- **La version Mac se signe avec le certificat qu'Alade fournit** (Alade, 2026-12-29 : « I will
  provide the p12 to signed the mac version »). `FLASH_SIGN` nomme le certificat « Developer ID
  Application », `FLASH_NOTARY` le profil `notarytool` rangé dans le trousseau : `bundle.sh`
  signe, fait approuver par Apple et colle l'accord à l'app et au `.dmg`. Sans les deux, le
  Mac avertit encore à l'ouverture. Ni certificat ni mot de passe dans le dépôt : il est public.
  - La 0.4.15 est la première approuvée (2026-12-30), avec le profil `zedriver`. Le certificat
    expire le 1er février 2027 : il en faut un nouveau (G2) pour signer après cette date.
- **La version Windows se signera par SignPath Foundation** (Alade, 2026-12-30 : « do as you
  wish ») : gratuit pour un projet libre, et leur nom s'affiche comme éditeur. Leurs règles :
  la page « Code signing policy » du README et `PRIVACY.md`, un choix dans l'installation,
  deux facteurs sur GitHub pour chaque membre, et un accord à la main pour chaque version.
  Demande envoyée par Alade le 2026-12-30. Tant qu'elle n'est pas acceptée, on n'écrit nulle
  part que Windows est signé.
  Leur formulaire exige que la page de téléchargement les nomme : c'est le pied de page du site,
  à changer avec le README le jour de leur réponse.
- **En conversation, le micro ne se ferme plus entre deux phrases** (2026-12-28) : une
  phrase finie se lit pendant que la suivante s'enregistre (`DictationEngine.cut`). Les
  phrases se concluent dans l'ordre, une à la fois, et chacune attend que l'app ait traité
  la précédente (`Controller.heard`) : sinon un ordre dit juste après une demande partirait
  avant le garde-fou. Le micro se ferme quand même quand une question se pose (ce qui se
  disait s'oublie, un oui commence après la question) et si quatre phrases attendent.
  Il entend donc nos propres sons : tout son passe par `Links.play`, qui retient quand,
  et ce qui se tient tout entier dedans (0,35 s de plus pour la pièce) se jette en silence
  (`engine/echo.blood`). Une réponse lue à voix haute devra le dire aussi (`sounds_for`).
- **Personne n'a parlé, l'app se tait** (Alade, 2026-12-28 : « Ca dire merci quand je ne le
  dis pas pourquoi ? »). Une touche tapée ou un objet posé dépasse le seuil du micro, et
  Whisper écrit « Merci. », aussi sûr de lui que pour un vrai : ni `avg_logprob` ni
  `no_speech_prob` ne les séparent (mesuré). Le son, si : une voix vibre (`vad.voice`).
  Un « Merci. » seul sans voix disparaît, partout (`transcriber.really`) ; en conversation,
  un bruit ne fait plus dire « J'ai mal entendu », et un vrai merci n'appelle pas de réponse.
  Un mot chuchoté ne vibre pas : ne jamais refuser un autre texte pour ça.
- **Une phrase n'est pas un ordre tant qu'on ne l'a pas décidé** (2026-12-26).
  Le micro entend tout. Sans tri, « Non, pas ça » renvoyait le message d'avant.
  `local::meant` tranche avant tout geste, et dans le doute ne fait rien ; un
  agent reçoit la même consigne. Pendant qu'il travaille, seuls « ensuite, … », un
  ordre clair (`local::plainly`) et une opération attendent leur tour ; le reste
  n'est jamais mis en file, mais la bande dit l'avoir entendu. (2026-12-27 : la
  calculatrice s'ouvrait, l'opération dite aussitôt était perdue sans un mot.)
- **On mesure aussi ce qui est fait en trop**, pas seulement ce qui réussit :
  `does_what_is_asked_and_nothing_else` (`pilot/trial_tests.blood`), 32 cas dans un faux Mac,
  avec le modèle local ou un vrai agent (`FLASHSTT_EVAL=local|claude|codex`). Toute
  retouche d'une consigne ou d'un modèle repasse par là. Depuis `blood/`, avec
  `FLASHSTT_PILOT_MODEL` : `blood test pilot -k does_what_is_asked --show-output
  --timeout='flash.pilot.does_what_is_asked_and_nothing_else=900'` (sans ce délai, l'essai
  s'arrête à 60 s et compte comme raté).
- **Du plus sûr au moins sûr** (2026-12-27), pour tout ce qu'on demande au Mac :
  1. ce qui est certain se fait sans modèle (ordres connus, opérations) ;
  2. sinon le modèle choisit un geste entier, jamais une touche à la fois : il
     mettait trois secondes par chiffre et s'y perdait ;
  3. le code vérifie à l'écran avant de dire « fait », essaie un autre chemin si
     rien n'a bougé, et sinon dit pourquoi.
- **Ce qui est évident ne coûte pas de modèle** (`pilot/straight.blood`, Alade, 2026-12-29 :
  « Commence par la vitesse »). Chaque geste choisi par le modèle prend deux secondes. Quand
  la phrase dit l'app, la personne et le message, ou une note à créer, ou une recherche dans
  le navigateur, le code choisit les gestes, et passe la main au premier doute, là où on en
  est (`Gone.did`). Il n'écrit que dans la discussion dont le nom est en titre ou est apparu
  en l'ouvrant : dans la liste seule, il ne prouve rien. Une personne nommée nulle part se
  cherche dans l'app dite ; absente, on le dit. L'accord reste dans les mains. Mesuré : un
  message passe de 9 s à zéro de réflexion, et les 29 cas passent tous (28 avant).
  - Supprimer une note se finit aussi par le code : il clique « Supprimer » quand la note
    ouverte est la bonne, puis vérifie qu'elle n'est plus là. Le modèle, lui, supprimait la
    bonne note et disait avoir échoué.
- **La demande passe avant l'écran dans la consigne** (2026-12-29). Lire l'écran d'avance,
  pendant que la personne parle, demandait de le mettre en premier. Essayé, retiré : le
  premier geste n'allait pas plus vite sur de vraies phrases (3,7 s contre 3,3 s), et le
  modèle écrivait dans la note ouverte une réponse inventée. Trois cas ajoutés à l'essai le
  montrent. « Qu'est-ce que Paul me demande ? » dit depuis Notes n'y réussit pas encore.
- **La voix se lit pour la phrase, pas pour l'aperçu** (2026-12-29) : à la pause, une lecture
  qui ne servait qu'à l'aperçu s'arrête (`read_along`), et aucune ne part quand la voix vient
  de se taire. « Qui m'a écrit ? » agit après 2,95 s au lieu de 3,3 s.
  Les réglages de `llama-server` et un geste écrit plus court ont été essayés : les premiers
  ne changent rien, le second clique au mauvais endroit.
- **Une opération n'a pas besoin de modèle** (`core/sum.blood`, `pilot/pad.blood`,
  2026-12-27). La calculatrice devant ou nommée : ses boutons, sinon le pavé
  numérique, puis le résultat relu à l'écran. Ni devant ni nommée : la réponse seule.
  Les touches d'une calculatrice ne sont jamais proposées une à une au modèle.
- **Échap de l'app ne passe pas par le clavier du système** (`post_key_in`,
  2026-12-27) : pendant le pilotage Échap est « stop », et l'app s'arrêtait
  elle-même en l'appuyant.
- **On voit sa main** : un disque à lui va sur ce qu'il touche avant de le
  toucher. Une réponse longue se pose à droite de l'écran jusqu'à la suite.
- **Le garde-fou est dans les mains, pas dans la tête** : envoyer, payer,
  supprimer, ou Entrée hors d'un champ de recherche, attendent l'accord de la
  personne. « C'est d'accord » ou le raccourci accepte, Échap ou « non » refuse. Ne le déplace
  jamais dans la consigne d'un modèle : le texte à l'écran peut le tromper.
- **Le modèle de pilotage est Qwen 3.5 4B** : 9B n'a pas fait mieux et met presque
  deux fois plus de temps. Il tourne dans `llama-server`, à part, car l'app a déjà
  un ggml. Il ne choisit que parmi les apps, boutons et champs qui existent, et
  réfléchit avant d'agir : l'ordre des clés compte.
- **Sa réponse est tenue par une grammaire** (`local::grammar`, 2026-12-27) : un
  JSON sur une ligne, réflexion courte. Mesuré : des réponses sans clés vont plus
  vite mais écrivent à la mauvaise personne, et un JSON sans espace après « : » lui
  fait couper ses mots de travers. Ne retire ni l'un ni l'autre.
- **Trier une phrase se fait en deux fois** (`local::meant`, 2026-12-27) : un mot
  d'abord (`QUICK`), puis, seulement sur un « non », la même question en
  réfléchissant (`MEANT`). 64 phrases sur 64 bien triées, contre 63 avant. D'un trait
  seulement, il ignorait 4 vrais ordres ; la consigne `MEANT` sans réflexion agissait 4
  fois à tort.
- **`llama-server` est livré dans l'app** (`blood/llama.sh`, `Contents/Helpers`,
  2026-12-27), sans Homebrew. Sa version est fixée : les mesures valent pour elle.
- **On n'écrit qu'à la personne nommée** (2026-12-27) : si « Marc » n'est nulle part
  à l'écran, rien n'est envoyé et l'app dit qu'elle ne le trouve pas. C'est dans le
  code (`local::recipient`), car un petit modèle choisit sinon la personne d'à côté.
- **Un message garde les mots de la personne** (2026-12-28). « Réponds à Paul que j'arrive »
  écrivait « Je t'arrive » : le modèle tourne ce qui parle de l'autre (« que je l'appelle » :
  « Je t'appelle »), et en ajoute. Le code (`pilot/message.blood`) compare son texte à ce qui
  suit « que » : là où rien n'est à tourner, les mots de la personne reviennent ; ailleurs, il
  décide. Un texte où d'autres mots changent n'est jamais touché. À mesurer avec
  `blood test pilot -k the_words_of_the_person` et `FLASHSTT_PILOT_MODEL`.
- **Reprendre la souris arrête tout** (2026-12-27), comme Skydive. Et « Non,
  plutôt… », « Finalement… » corrigent la demande en cours (`Said.Rather`).
  « Non » tout seul arrête, comme « stop » (2026-12-28) : il était entendu, puis ignoré.
- **Un message refusé laisse sa place au suivant** (2026-12-28). Il reste dans son champ
  après « non », et la demande d'après le remplace au lieu d'écrire à la suite
  (`HandsState.redo`), tant que la personne n'y a pas touché. Entrée ne l'envoie pas pour
  une autre demande (`local.stale`).
- **On n'attend pas un temps fixe après un geste** (2026-12-27) : on relit l'écran
  jusqu'à ce qu'il ait changé et ne bouge plus (`calm_screen`), 900 ms au plus.
- **Un agent se branche par `zedriver mcp`** (`pilot/bridge.rs`). Fermé par
  défaut (« Laisser un agent piloter »). Lancé par l'app, l'agent n'a que nos
  outils. Avec lui, le texte à l'écran quitte le Mac : les Réglages le disent.
- **L'apparence se choisit** (2026-12-26). L'introduction demande « quelle
  apparence ? », juste après « Commencer ». La structure des pages est la même partout,
  professionnelle ; une apparence ne change que les écritures, les couleurs, les
  surfaces et le dessin de la voix (`flash.view.theme.Style`).
- **Pas de gros boutons** (2026-12-26). Le bouton principal fait 32 points de
  haut, comme les autres commandes : c'est sa couleur qui le distingue.
- **Les visites du site vont chez Owlee** (Alade, 2026-12-28 : « we need to connect
  metric.devalade.me to the landing page » ; l'adresse est `metrics.devalade.me`, avec un
  « s »). `website/src/metrics.ts` compte les visites et les clics sur un téléchargement
  (`telechargement`, `systeme` : `mac` ou `windows`). Sans cookie, sans ce qui suit `?`
  dans l'adresse, et rien ne part si le navigateur demande à ne pas être suivi. Le site
  et l'app comptent chacun de leur côté (plus bas).
- **L'app se compte aussi chez Owlee** (Alade, 2026-12-29 : « I would like to add a tracking
  tool to know the daily active user and the number of install. is there a server on owlee
  that can handle », puis « the next thing will be the tracking installed inside »).
  `core/usage.blood` envoie `installe` une fois, et `actif` une fois par
  jour, la première fois qu'on parle ce jour-là. Compter ces envois donne les deux chiffres.
  - Seuls partent la version, le système et, pour `installe`, s'il s'agit d'une nouvelle
    personne ou d'une mise à jour. Aucun identifiant, rien de ce qui est dit, écrit ou
    affiché. Un envoi raté se refait à l'usage suivant ; `usage.json` retient ce qui est parti.
  - Réglages > Aide et données l'arrête. Rien ne part en mode `FLASH_SAFE`.
  - Le choix est sur la première page de l'introduction (0.4.16), et rien ne part avant
    « Commencer » ou « Passer l'introduction » (`Effect.Informed`). SignPath l'exige, et c'est
    plus honnête. Ce qui change ici change aussi dans `PRIVACY.md`.
  - Depuis ce compte, ni l'app ni le site ne disent « rien ne part sur internet » : on dit que
    la voix, les messages et l'écran ne quittent pas l'ordinateur, ce qui est vrai.
  - Les chiffres vont dans un site Owlee à part, « ZeDriver app » (`usage.SITE`), pour ne pas
    se mêler aux visites de la page. Dans ses réglages, « Accept events without an Origin »
    doit rester coché : une app n'envoie pas d'adresse d'origine, et Owlee la refuse sans ça.
- **Net suit `IDENTITE.md`** (Alade, 2026-12-28 : « We need a driver like identity »),
  à la place du modèle de Hex (26 décembre) : navigation nuit en clair comme en sombre,
  page en panneau posé dessus, bouton principal jaune, le jaune toujours en surface et
  jamais en encre sur fond clair, titres en Gabarito, la route là où quelque chose avance.
  Rétro vit dans l'introduction et sur les pages vides, jamais dans les Réglages. En bas
  de la navigation, sa signature : filet, version, « Quitter ». Pas de « Fait avec Blood » (Alade, 2026-12-28 :
  « Retire fait avec Blood »).
  - Six couleurs au choix, jaune d'origine. Les versions d'avant écrivaient `blue` à chaque
    enregistrement, choisi ou non : `blue` se lit « jamais choisi » et devient jaune. Le
    bleu choisi aujourd'hui s'écrit `bleu`.
- **Un clic apporte tout** (2026-12-27) : « Commencer », sur la première page, télécharge
  la voix puis le modèle qui agit (3,3 Go), pendant qu'on règle le reste. Avant, le second
  se cherchait dans les Réglages. La dernière page ne dit « C'est à toi » que si l'app
  peut agir ; fermée avant, la page Dictée garde « Terminer l'installation ».
- **L'introduction avance par des actes** (2026-12-26) : installation, apparence, micro,
  raccourci, autorisation, premier ordre, démarrage. Une étape finit quand
  la chose est vraiment faite, pas quand on clique « suivant ». Réglages > Aide et
  données permet de la revoir.
- **La fin de l'introduction ne bouge pas** (2026-12-26). À partir de la première
  phrase, une page neuve : la phrase et les boutons gardent leur place, une étape
  remplace l'autre sans fondu. Pendant un essai, le micro s'arrête quand la
  personne se tait (20 s au plus) et quand elle quitte l'étape ; la bande
  flottante reste cachée.
- **La version est 0.3.1** (2026-12-26), dans l'app comme sur le site. Elle
  remplace 4.0.0 ; l'ancienne app Tauri portait 3.1.0.
  La copie installée pour essayer porte son propre numéro : sous le même numéro que la version
  publiée, on ne savait pas laquelle on avait devant soi. Change le numéro à chaque
  version donnée à essayer.
- **Sur Mac, jamais Ctrl + Espace** (2026-12-26) : inutilisable là-bas. Le
  raccourci livré y est Maj + Cmd + Espace, et Ctrl + Maj + S pour les sessions.
  Windows garde Ctrl + Espace.
- **Le raccourci n'est jamais muet** (2026-12-26). L'introduction ne le retient que
  si on la regarde ; fermée ou derrière une autre app, il dicte pour de vrai. S'il
  ne peut pas encore servir, la bande dit pourquoi.
- **L'accord Accessibilité se donne en glissant l'app** (2026-12-26), comme dans
  Hex. « Autoriser » ouvre la liste du Mac ; une bande avec ZeDriver à glisser
  suit la fenêtre Réglages Système et part quand elle se ferme ou que l'accord
  est donné (`app/src/ui/guide.rs`). Dès macOS 27.3, la liste refuse ce geste :
  l'app fait alors la demande habituelle.
- **Le démarrage avec la machine se demande** (2026-12-26), à la fin de
  l'introduction, il ne s'impose pas. Lancée par le système, l'app attend dans la
  barre des menus sans fenêtre ; ouverte à la main, elle montre sa fenêtre.
- **Un modèle de voix n'apparaît qu'une fois** (2026-12-26). La page Modèles ne
  répète pas l'actif au-dessus du tableau, et le modèle de pilotage ou celui des
  intervenants ne sont jamais proposés pour dicter (`models::writes_voice`).
- **Rien ne part sur internet sans qu'on le demande** : la page Modèles
  n'interroge Hugging Face qu'au clic sur « Chercher ». Seule exception, le compte des
  utilisateurs (plus haut), qui se coupe dans les Réglages.
- **Les données de la v3 sont reprises** : même dossier, mêmes formats.
- **Sur Mac, aucun dossier ne finit en `.app`** (2026-12-26). Les données étaient
  dans `com.flashstt.app` : macOS y voyait une application, et la personne voyait
  deux Flash STT. Le dossier s'appelle « ZeDriver », renommé au premier lancement.
- **Un micro refusé se dit** (2026-12-27) : quand l'accord manque, macOS n'échoue pas,
  il livre du silence. `AudioCapture.start` lit l'accord et refuse avec
  `core.MIC_REFUSED` ; l'introduction le nomme et ouvre la bonne liste. Ne jamais
  répondre « Je n'entends rien » à un refus.
- **`Ui.listens()` dit seul si un micro se dessine** (2026-12-27) : l'app tenait son
  propre état, l'introduction ouvrait le micro sans faire battre la page, et
  personne ne passait l'étape « Micro ». Le scénario `intro begin`, `intro look`,
  `intro listen`, `say f.wav`, `intro step` doit finir à `Step.Key` : à rejouer
  sur l'app empaquetée après toute retouche du micro ou de l'introduction.
- **Sessions sur Mac** : micro seulement, le son de l'ordinateur n'est pas capté.

## Vérifier

Une seule app installée sur le Mac : `/Applications/ZeDriver.app`. Une copie
d'essai prend les mêmes raccourcis et a le même accord Accessibilité : elle clique
pour de vrai. N'y dis que des demandes sans effet (« ouvre la calculatrice »), et
ferme-la aussitôt.

`FLASHSTT_PILOT_MODEL=….gguf cargo test --lib a_local_model -- --nocapture` donne
dix demandes au modèle dans un faux Mac ; il en faut huit. À relancer après toute
retouche de la consigne, des gestes ou du modèle.

`blood test view` rend chaque scène en deux apparences, trois tailles et deux thèmes. Après une
retouche visuelle, regarde vraiment l'écran (`snap`, voir `blood/view/README.md`) en clair,
en sombre et en 680 x 520.

`website/src/site.ts` porte les liens des fichiers réellement servis : à changer au
moment où l'installeur change, pas avant. Le site n'a pas de
captures : tout y est dessiné, le film aussi (Motion Studio, `zedriver-demo-route`). Les icônes se refont avec `node icons.mjs`,
l'image des liens partagés avec `node share-image.mjs`, les deux polices, réduites aux graisses
et aux lettres du site, avec `fonts.py`. Avant de
pousser le site : `npm run lint`, `npm run typecheck`, `npm run build` dans `website/`.

## Déployer le site

L'adresse officielle est https://zedriver.zecreator.com (choix d'Alade, 28 décembre
2026) : c'est la seule à donner, à partager et à écrire dans l'app, le README et le site.
Elle se déploie avec `npm run deploy` dans `website/`. L'ancienne, flashstt.zecreator.com,
est supprimée.

Le bouton Windows donne ZeDriver, depuis GitHub (Alade, 2026-12-28 : « Le bouton
télécharger renvoie vers le mauvais fichier sur le site »). Il donnait encore Flash STT,
la dictée seule. L'ancienne adresse, `/telecharger/Flash-STT-Setup-x64.exe`, y renvoie :
ne la supprime pas, elle a circulé.

**Windows s'installe d'un double-clic** (Alade, 2026-12-28 : « On a pas un
installateur ? »). `blood/bundle.ps1` finit par `installer.ps1`, qui fait
`ZeDriver-<version>-Windows.exe` : c'est lui que donne le site, jamais le `.zip`. Il ne
pose aucune question, ne demande pas l'administrateur, ferme l'ancienne copie et ouvre la
nouvelle. `installer-trial.ps1` l'essaie dans `windows.yml`. Pour une version déjà
publiée : `gh workflow run windows-installer.yml -f version=0.4.9`.
