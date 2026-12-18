"""STT : deux moteurs interchangeables.

- WhisperSTT : whisper.cpp (whisper-cli.exe) en sous-processus, un appel par segment.
  Modèles GGML réutilisés en lecture seule depuis le dossier de Flash STT.
- ParakeetSTT : NVIDIA Parakeet TDT 0.6B v3 int8 (25 langues dont le français)
  via sherpa-onnx, offline mais décodé par segments, rapide sur CPU, zéro VRAM.

Choix par config.json : "stt_engine": "parakeet" (recommandé) ou "whisper".
"""
import os
import re
import subprocess

import numpy as np
import soundfile as sf


def make_stt(cfg: dict):
    moteur = cfg.get("stt_engine", "whisper")
    if moteur == "whisper_server":
        return WhisperServerSTT(cfg)
    if moteur == "nemotron":
        return NemotronSTT(cfg)
    if moteur == "parakeet":
        return ParakeetSTT(cfg)
    return WhisperSTT(cfg)


class NemotronSTT:
    """Nemotron Streaming 3.5 (GGUF handy-computer) via transcribe-cli.

    CPU 8 threads : ~4x temps réel (0,5-0,6 s d'inférence pour 2 s d'audio,
    +0,4 s de chargement mmap). Détection de langue AUTOMATIQUE : ne PAS
    passer -l (fr-FR explicite = sortie en charabia, constaté)."""

    def __init__(self, cfg: dict):
        self.exe = os.path.abspath(cfg["nemotron_exe"])
        self.model = cfg["nemotron_model"]
        if not os.path.isfile(self.exe):
            raise FileNotFoundError(f"transcribe-cli introuvable : {self.exe}")
        if not os.path.isfile(self.model):
            raise FileNotFoundError(f"GGUF nemotron introuvable : {self.model}")

    def transcribe_array(self, audio_f32: np.ndarray, sr: int = 16000) -> str:
        import subprocess
        import tempfile

        pcm = np.clip(audio_f32, -1.0, 1.0)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = f.name
        try:
            sf.write(tmp, pcm, sr, subtype="PCM_16")
            r = subprocess.run(
                [self.exe, "-m", self.model, tmp],  # audio.wav en POSITIONNEL
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            return self._parse(r.stdout)
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    @staticmethod
    def _parse(stdout: str) -> str:
        """Les lignes « [ t -> t] texte » SANS p= sont les textes de segments ;
        on prend celle qui couvre la plus longue plage (la phrase complète)."""
        meilleure = ""
        meilleure_duree = 0.0
        for ligne in stdout.splitlines():
            if "p=" in ligne:
                continue
            ligne = ligne.strip()
            if not (ligne.startswith("[") and "->" in ligne):
                continue
            try:
                corps = ligne[1 : ligne.index("]")]
                debut, fin = corps.split("->")
                duree = float(fin) - float(debut)
                texte = ligne[ligne.index("]") + 1 :].strip()
                if duree > meilleure_duree and texte:
                    meilleure_duree = duree
                    meilleure = texte
            except (ValueError, IndexError):
                continue
        return meilleure

    def transcribe_file(self, path: str) -> str:
        audio, sr = sf.read(path, dtype="float32")
        if audio.ndim > 1:
            audio = audio[:, 0]
        if sr != 16000:
            import soxr
            audio = soxr.resample(audio, sr, 16000)
            sr = 16000
        return self.transcribe_array(audio.astype(np.float32), sr)


class WhisperServerSTT:
    """Whisper turbo via whisper-server RÉSIDENT : le modèle charge une seule
    fois (le cli rechargait 1,4 s de modèle à CHAQUE segment)."""

    def __init__(self, cfg: dict):
        import requests

        self._requests = requests
        self.exe = os.path.abspath(cfg["whisper_server_exe"])
        self.model = cfg["whisper_model"]
        self.lang = cfg.get("whisper_lang", "fr")
        self.threads = int(cfg.get("whisper_threads", 8))
        self.port = int(cfg.get("whisper_server_port", 8320))
        self.base = f"http://127.0.0.1:{self.port}"
        if not os.path.isfile(self.exe):
            raise FileNotFoundError(f"whisper-server introuvable : {self.exe}")
        if not self._sain():
            self._demarrer()

    def _sain(self) -> bool:
        try:
            return self._requests.get(f"{self.base}/", timeout=2).status_code == 200
        except Exception:
            return False

    def _demarrer(self):
        if not os.path.isfile(self.model):
            raise FileNotFoundError(f"modèle whisper introuvable : {self.model}")
        dossier_logs = os.path.dirname(self.exe)
        self._log = open(os.path.join(dossier_logs, "whisper-server.log"), "a", encoding="utf-8")
        self.proc = subprocess.Popen(
            [self.exe, "-m", self.model, "-l", self.lang, "-t", str(self.threads),
             "--host", "127.0.0.1", "--port", str(self.port)],
            stdout=self._log, stderr=subprocess.STDOUT,
        )
        import time
        t0 = time.time()
        while time.time() - t0 < 180:
            if self._sain():
                return
            if self.proc.poll() is not None:
                raise RuntimeError("whisper-server s'est arrêté immédiatement (VRAM ?)")
            time.sleep(1.5)
        raise TimeoutError("whisper-server ne répond pas après 180 s")

    def transcribe_array(self, audio_f32: np.ndarray, sr: int = 16000) -> str:
        import tempfile

        pcm = np.clip(audio_f32, -1.0, 1.0)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = f.name
        try:
            sf.write(tmp, pcm, sr, subtype="PCM_16")
            with open(tmp, "rb") as f2:
                r = self._requests.post(
                    f"{self.base}/inference",
                    files={"file": ("segment.wav", f2, "audio/wav")},
                    data={"temperature": "0.0", "response_format": "json"},
                    timeout=120,
                )
            r.raise_for_status()
            return (r.json().get("text") or "").strip()
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def transcribe_file(self, path: str) -> str:
        audio, sr = sf.read(path, dtype="float32")
        if audio.ndim > 1:
            audio = audio[:, 0]
        return self.transcribe_array(audio.astype(np.float32), sr)


_MOTS_NOMBRE = set("""zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze
quinze seize vingt trente quarante cinquante soixante septante huitante octante nonante cent cents
mille millions milliard milliards billion""".split())


def sans_accents(s: str) -> str:
    import unicodedata

    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")
    return s.lower()


def _nombres(texte: str) -> list:
    return [m for m in re.findall(r"\d+", texte)]


def sans_nombres(texte: str) -> str:
    """Texte sans les nombres (chiffres OU mots-nombres français) : Parakeet
    écrit « 220 » là où le témoin écrit « deux cent vingt », il faut comparer
    le reste."""
    mots = []
    for m in re.findall(r"[^\s]+", sans_accents(texte)):
        for partie in m.split("-"):  # dix-sept, quatre-vingt-dix
            partie = partie.strip(".,?!'’«»")
            if not partie or partie in _MOTS_NOMBRE or partie.isdigit() or partie == "et":
                continue
            mots.append(partie)
    return " ".join(mots)


def accord(a: str, b: str) -> float:
    """Similarité 0..1 entre deux transcriptions du même audio."""
    from rapidfuzz import fuzz

    na, nb = sans_nombres(a), sans_nombres(b)
    if na and nb:
        return fuzz.ratio(na, nb) / 100.0
    if not na and not nb:
        return 1.0 if _nombres(a) == _nombres(b) else 0.6  # que des nombres
    return 0.5  # l'un n'a que des nombres, l'autre autre chose


def transcript_anglais(texte: str) -> bool:
    """Filtre TECHNIQUE de langue (pas de sens) : la transcription est-elle
    essentiellement de l'anglais ? Une voix française qui bascule en anglais,
    c'est le modèle qui hallucine sur du bruit ou entend la télé : on ne
    réveille pas le cerveau pour ça."""
    fr = set("le la les de des du un une et est dans pour que qui ne pas je tu il elle on nous vous ils elles sur "
             "avec au aux ça ce cette ces mais où se mon ma mes plus très moi toi lui leur en son sa ses".split())
    en = set("the a an and of to in is it that this you he she we they for with on not have has was are be my me do "
             "i what your or as at by from but so if then than there here just like get got don didn doesn isn wasn "
             "aren had were will would can could".split())
    jetons = re.findall(r"[a-zà-ÿ]+", texte.lower().replace("'", " ").replace("’", " "))
    nf = sum(1 for j in jetons if j in fr)
    ne = sum(1 for j in jetons if j in en)
    return ne >= 2 and ne > 2 * nf


class ParakeetSTT:
    """Parakeet TDT 0.6B v3 int8 (25 langues) contrôlé par un TÉMOIN français.

    Mesure du 17/12 (scripts/calibre_controle_croise.py) : Parakeet est le
    meilleur sur le français propre, mais quand le bruit rattrape la voix il
    devine l'anglais (« We voil the blood notes… »). Le petit zipformer
    français streaming (71 Mo, 0,15 s) ne peut pas basculer. On les enchaîne :
      - témoin muet            -> bruit, on s'arrête (0,15 s, pas de LLM) ;
      - les deux d'accord      -> texte de Parakeet retenu ;
      - désaccord (accord < seuil) -> audio mal entendu, on ne retient RIEN.
    Deux architectures qui hallucinent différemment ne sont jamais d'accord
    sur du bruit : c'est le signal de confiance que aucun des deux ne donne.
    """

    SEUIL_ACCORD = 0.70

    def __init__(self, cfg: dict):
        import sherpa_onnx  # noqa: import paresseux pour garder whisper utilisable sans

        enc = cfg["parakeet_encoder"]
        dec = cfg["parakeet_decoder"]
        join = cfg["parakeet_joiner"]
        tok = cfg["parakeet_tokens"]
        for f in (enc, dec, join, tok):
            if not os.path.isfile(f):
                raise FileNotFoundError(f"modèle parakeet introuvable : {f}")
        self.recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=enc,
            decoder=dec,
            joiner=join,
            tokens=tok,
            num_threads=4,
            model_type="nemo_transducer",
        )
        self.temoin = None
        dossier = cfg.get("stt_temoin_dir", "")
        if dossier:
            d = os.path.abspath(dossier)
            fichiers = [os.path.join(d, n) for n in ("tokens.txt", "encoder.onnx", "decoder.onnx", "joiner.onnx")]
            if all(os.path.isfile(f) for f in fichiers):
                self.temoin = sherpa_onnx.OnlineRecognizer.from_transducer(
                    tokens=fichiers[0], encoder=fichiers[1], decoder=fichiers[2], joiner=fichiers[3], num_threads=2,
                )
        self.dernier: dict = {}  # détail du dernier segment (journal)

    def _témoin(self, pcm: np.ndarray) -> str:
        s = self.temoin.create_stream()
        s.accept_waveform(16000, pcm)
        s.accept_waveform(16000, np.zeros(16000, np.float32))  # laisse le décodage finir
        while self.temoin.is_ready(s):
            self.temoin.decode_stream(s)
        return self.temoin.get_result(s).strip()

    def transcrire(self, audio_f32: np.ndarray, sr: int = 16000) -> tuple:
        """Retourne (texte retenu, détail). Texte vide = rien de fiable."""
        import time

        t0 = time.perf_counter()
        pcm = np.clip(audio_f32, -1.0, 1.0).astype(np.float32)
        if sr != 16000:
            import soxr

            pcm = soxr.resample(pcm, sr, 16000).astype(np.float32)
        t = self._témoin(pcm) if self.temoin is not None else None
        if t == "":
            self.dernier = {"texte": "", "temoin": "", "accord": 1.0, "motif": "témoin muet (bruit)",
                            "s": round(time.perf_counter() - t0, 2)}
            return "", self.dernier
        stream = self.recognizer.create_stream()
        stream.accept_waveform(16000, pcm)
        self.recognizer.decode_stream(stream)
        p = stream.result.text.strip()
        if t is None:
            self.dernier = {"texte": p, "accord": 1.0, "motif": "sans témoin", "s": round(time.perf_counter() - t0, 2)}
            return p, self.dernier
        a = accord(p, t)
        fiable = bool(p) and a >= self.SEUIL_ACCORD
        self.dernier = {"texte": p, "temoin": t, "accord": round(a, 2),
                        "motif": "ok" if fiable else "désaccord des moteurs", "s": round(time.perf_counter() - t0, 2)}
        return (p if fiable else ""), self.dernier

    def transcribe_array(self, audio_f32: np.ndarray, sr: int = 16000) -> str:
        return self.transcrire(audio_f32, sr)[0]

    def prechauffer(self):
        """Première inférence de CHAQUE moteur (sinon la première commande paie
        ~2 s de démarrage à froid). Sur de la vraie parole : du silence ne
        réveille pas Parakeet, le témoin le laisse muet."""
        essai = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests", "banc_fr", "nav_onglet.wav")
        try:
            x, _sr = sf.read(essai, dtype="float32", always_2d=False)
            x = x[:, 0] if x.ndim > 1 else x
        except Exception:
            x = (np.random.default_rng(0).standard_normal(16000) * 0.05).astype(np.float32)
        try:
            self.transcrire(x.astype(np.float32))
        except Exception:
            pass

    def transcribe_file(self, path: str) -> str:
        audio, sr = sf.read(path, dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio[:, 0]
        return self.transcrire(audio.astype(np.float32), sr)[0]


class WhisperSTT:
    def __init__(self, cfg: dict):
        self.exe = os.path.abspath(cfg["whisper_exe"])
        self.model = cfg["whisper_model"]
        self.threads = int(cfg.get("whisper_threads", 8))
        self.lang = cfg.get("whisper_lang", "fr")
        if not os.path.isfile(self.exe):
            raise FileNotFoundError(f"whisper-cli introuvable : {self.exe}")
        if not os.path.isfile(self.model):
            raise FileNotFoundError(f"modèle whisper introuvable : {self.model}")

    def transcribe_array(self, audio_f32: np.ndarray, sr: int = 16000) -> str:
        """audio : float32 mono. Convertit en int16 wav temporaire puis transcrit."""
        import tempfile

        pcm = np.clip(audio_f32, -1.0, 1.0)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = f.name
        try:
            sf.write(tmp, pcm, sr, subtype="PCM_16")
            return self.transcribe_file(tmp)
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def transcribe_file(self, path: str) -> str:
        cmd = [
            self.exe,
            "-m", self.model,
            "-l", self.lang,
            "-t", str(self.threads),
            "-nt",       # pas d'horodatages (le texte part sur stdout)
            "-np",       # pas de logs verbeux
            path,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        text = (r.stdout or "").strip()
        if r.returncode != 0:
            raise RuntimeError(f"whisper-cli a échoué ({r.returncode}) : {r.stderr[:400]}")
        return text
