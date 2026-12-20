//! Filtre technique de langue (port exact de `stt.transcript_anglais`).

use regex::Regex;
use std::sync::OnceLock;

const FR: &[&str] = &[
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "est", "dans", "pour", "que", "qui",
    "ne", "pas", "je", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles", "sur", "avec",
    "au", "aux", "ca", // note : le Python garde "ça" avec accent dans son set !
    "ce", "cette", "ces", "mais", "ou", "se", "mon", "ma", "mes", "plus", "tres", "moi", "toi",
    "lui", "leur", "en", "son", "sa", "ses",
];

const FR_EXACT: &[&str] = &[
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "est", "dans", "pour", "que", "qui",
    "ne", "pas", "je", "tu", "il", "elle", "on", "nous", "vous", "ils", "elles", "sur", "avec",
    "au", "aux", "ça", "ce", "cette", "ces", "mais", "où", "se", "mon", "ma", "mes", "plus",
    "très", "moi", "toi", "lui", "leur", "en", "son", "sa", "ses",
];

const EN: &[&str] = &[
    "the", "a", "an", "and", "of", "to", "in", "is", "it", "that", "this", "you", "he", "she",
    "we", "they", "for", "with", "on", "not", "have", "has", "was", "are", "be", "my", "me", "do",
    "i", "what", "your", "or", "as", "at", "by", "from", "but", "so", "if", "then", "than",
    "there", "here", "just", "like", "get", "got", "don", "didn", "doesn", "isn", "wasn", "aren",
    "had", "were", "will", "would", "can", "could",
];

pub fn transcript_anglais(texte: &str) -> bool {
    static RE: OnceLock<Regex> = OnceLock::new();
    // Python : re.findall(r"[a-zà-ÿ]+", texte.lower().replace("'", " ").replace("’", " "))
    let re = RE.get_or_init(|| Regex::new(r"[a-zà-ÿ]+").unwrap());
    let prep = texte.to_lowercase().replace('\'', " ").replace('’', " ");
    let mut nf = 0usize;
    let mut ne = 0usize;
    for m in re.find_iter(&prep) {
        let j = m.as_str();
        if FR_EXACT.contains(&j) {
            nf += 1;
        }
        if EN.contains(&j) {
            ne += 1;
        }
    }
    let _ = FR;
    ne >= 2 && ne > 2 * nf
}
