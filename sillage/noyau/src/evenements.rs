//! Événements émis par le noyau et traits d'interface (UI / CLI).

use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum StatutEtape {
    EnAttente,
    EnCours,
    Verifie,
    Echec,
    Ignore,
}

#[derive(Debug, Clone, Serialize)]
pub struct EtapeVue {
    pub action: String,
    pub resume: String,
    pub statut: StatutEtape,
}

#[derive(Debug, Clone, Serialize)]
#[serde(tag = "type", content = "donnees", rename_all = "snake_case")]
pub enum Evenement {
    Etat {
        etat: crate::etat::Etat,
    },
    NiveauAudio {
        niveau: f32,
    },
    /// Transcription en direct (témoin streaming).
    Apercu {
        texte: String,
    },
    Transcription {
        texte: String,
        temoin: String,
        accord: f32,
        motif: String,
        duree_s: f32,
    },
    /// Ex. : « Luminosité → 0 % ».
    Intention {
        resume: String,
    },
    Plan {
        etapes: Vec<EtapeVue>,
    },
    StatutEtape {
        index: usize,
        statut: StatutEtape,
        message: String,
    },
    /// Le « say » vérifié (jamais une action non faite).
    Dire {
        texte: String,
    },
    Confirmation {
        id: u64,
        question: String,
        delai_s: u32,
    },
    Erreur {
        message: String,
    },
    Mesures {
        stt_s: f32,
        decision_s: f32,
        action_s: f32,
    },
}

pub trait Emetteur: Send + Sync {
    fn emettre(&self, e: Evenement);
}

pub trait Confirmateur: Send + Sync {
    /// Bloquant. Refus par défaut à l'expiration du délai.
    fn confirmer(&self, question: &str, delai: std::time::Duration) -> bool;
}

/// Implémentations neutres (silencieuse / refus par défaut).
pub struct EmetteurMuet;
impl Emetteur for EmetteurMuet {
    fn emettre(&self, _e: Evenement) {}
}

pub struct ConfirmateurRefus;
impl Confirmateur for ConfirmateurRefus {
    fn confirmer(&self, _question: &str, _delai: std::time::Duration) -> bool {
        false
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn serialisation_apercu_exacte() {
        let e = Evenement::Apercu { texte: "ouvre".into() };
        let s = serde_json::to_string(&e).unwrap();
        assert_eq!(s, r#"{"type":"apercu","donnees":{"texte":"ouvre"}}"#);
    }
}
