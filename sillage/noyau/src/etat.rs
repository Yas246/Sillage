//! États de Sillage et machine d'états vérifiée.

use crate::evenements::{Emetteur, Evenement};
use serde::Serialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Etat {
    Repos,
    Ecoute,
    Transcription,
    Reflexion,
    Confirmation,
    Execution,
    Pause,
    Erreur,
}

pub fn transition_permise(de: Etat, vers: Etat) -> bool {
    use Etat::*;
    matches!(
        (de, vers),
        (Repos, Ecoute)
            | (Ecoute, Transcription)
            | (Ecoute, Repos)
            | (Transcription, Reflexion)
            | (Transcription, Repos)
            | (Reflexion, Execution)
            | (Reflexion, Confirmation)
            | (Reflexion, Repos)
            | (Confirmation, Execution)
            | (Confirmation, Repos)
            | (Execution, Repos)
            | (Execution, Confirmation)
            | (Execution, Reflexion)
            | (_, Pause)
            | (Pause, Repos)
            | (_, Erreur)
            | (Erreur, Repos)
    )
}

#[derive(Debug, Clone)]
pub struct MachineEtat {
    etat: Etat,
}

impl Default for MachineEtat {
    fn default() -> Self {
        Self::new()
    }
}

impl MachineEtat {
    pub fn new() -> Self {
        Self { etat: Etat::Repos }
    }

    pub fn etat(&self) -> Etat {
        self.etat
    }

    /// Tente la transition vers `vers`. Refuse et journalise si interdite ;
    /// sinon met à jour l'état et émet `Evenement::Etat`.
    pub fn aller(&mut self, vers: Etat, em: &dyn Emetteur) -> bool {
        if self.etat == vers {
            return true;
        }
        if !transition_permise(self.etat, vers) {
            log::warn!("transition d'état interdite refusée : {:?} -> {:?}", self.etat, vers);
            return false;
        }
        self.etat = vers;
        em.emettre(Evenement::Etat { etat: vers });
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Muet;
    impl Emetteur for Muet {
        fn emettre(&self, _e: Evenement) {}
    }

    #[test]
    fn transitions_regles_strictes() {
        assert!(!transition_permise(Etat::Repos, Etat::Execution));
        assert!(transition_permise(Etat::Reflexion, Etat::Confirmation));
        assert!(transition_permise(Etat::Execution, Etat::Pause));
        assert!(transition_permise(Etat::Pause, Etat::Repos));
        assert!(transition_permise(Etat::Erreur, Etat::Repos));
    }

    #[test]
    fn machine_refuse_interdite_et_accepte_permise() {
        let mut m = MachineEtat::new();
        let em = Muet;
        assert!(!m.aller(Etat::Execution, &em));
        assert_eq!(m.etat(), Etat::Repos);
        assert!(m.aller(Etat::Ecoute, &em));
        assert!(m.aller(Etat::Transcription, &em));
        assert!(m.aller(Etat::Reflexion, &em));
        assert!(m.aller(Etat::Confirmation, &em));
        assert!(m.aller(Etat::Execution, &em));
        assert!(m.aller(Etat::Repos, &em));
    }
}
