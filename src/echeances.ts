// Rappels à échéance (10/12/2026) : « au plus tard le 12 ». Une tâche « ⏳ … » marquée #echeance, datée du dernier
// délai (date_fin = l'heure limite, 23:59 si pas d'heure). n8n la rappelle tant qu'elle n'est pas cochée « fait » :
// 1 fois par jour à un moment libre (pas pendant les cours), la veille matin et soir, le jour J matin, midi et soir,
// puis « en retard » 1 fois par jour pendant 3 jours (requête « Chercher rappels a envoyer », table seance_notifs).
// Création : carte Notes et rappels, assistant ✨ (ligne [ECHEANCE]), séances enregistrées (rendus annoncés).
import { creerTache, type Tache } from './api'

export const MARQUEUR_ECHEANCE = '#echeance'
export const estEcheance = (t: Tache) => !!t.description?.includes(MARQUEUR_ECHEANCE)

const jourLong = (d: Date) => d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
const JOUR = 86400000
const debutJour = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()

/** Crée le rappel à échéance. `jour` = AAAA-MM-JJ, `heure` = HH:MM (facultatif : sinon toute la journée). */
export async function creerEcheance(quoi: string, jour: string, heure?: string, origine = 'créé dans l’app'): Promise<Tache> {
    const h = heure && /^\d{1,2}:\d{2}$/.test(heure) ? heure.padStart(5, '0') : ''
    const fin = new Date(`${jour}T${h || '23:59'}:00`)
    if (Number.isNaN(fin.getTime())) throw new Error('Date limite invalide.')
    if (fin.getTime() < Date.now()) throw new Error('La date limite est déjà passée.')
    const debut = h ? new Date(fin.getTime() - 30 * 60000) : new Date(`${jour}T08:00:00`)
    return creerTache({
        titre: `⏳ ${quoi.trim().replace(/^⏳\s*/, '')}`.slice(0, 160),
        description: `${MARQUEUR_ECHEANCE} — à faire au plus tard ${jourLong(fin)}${h ? ` à ${h.replace(':', 'h')}` : ''} · rappels de plus en plus souvent jusqu’à ce que ce soit coché · ${origine}`,
        categorie_id: null,
        date_debut: debut.toISOString(),
        date_fin: fin.toISOString(),
        toute_la_journee: !h,
        statut: 'a_faire',
        priorite: 'haute',
    })
}

/** Où en est le rythme des rappels : « Encore 3 jours · 1 rappel par jour », « Demain · matin et soir »… */
export function rythmeEcheance(t: Tache, maintenant = Date.now()): { texte: string; niveau: 'calme' | 'proche' | 'jour' | 'retard' } {
    const fin = new Date(t.date_fin || t.date_debut || maintenant)
    const n = Math.round((debutJour(fin) - debutJour(new Date(maintenant))) / JOUR)
    const heure = t.toute_la_journee ? '' : ` à ${fin.getHours()}h${String(fin.getMinutes()).padStart(2, '0')}`
    if (fin.getTime() < maintenant) {
        const r = Math.max(1, -n)
        return { texte: `⚠️ En retard${r > 1 ? ` de ${r} jours` : ''} · rappel chaque jour (3 jours au plus)`, niveau: 'retard' }
    }
    if (n <= 0) return { texte: `Aujourd’hui${heure} · rappels matin, midi et soir`, niveau: 'jour' }
    if (n === 1) return { texte: `Demain${heure} · rappels matin et soir`, niveau: 'proche' }
    return { texte: `${jourLong(fin)}${heure} · encore ${n} jours · 1 rappel par jour`, niveau: n <= 3 ? 'proche' : 'calme' }
}

// ---------- Assistant ✨ ----------
export const CONSIGNE_ECHEANCE = () =>
    `[Échéance] Aujourd’hui : ${new Date().toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}. Si Daniel veut qu’on lui rappelle une chose à faire avant une date limite (« au plus tard le 12 », « avant vendredi », « d’ici le 15 », « pour le 20 », « dernier délai »), ajoute à la toute fin de ta réponse UNE ligne par chose au format exact « [ECHEANCE] quoi en quelques mots | AAAA-MM-JJ | HH:MM ou ? ». L’app le lui rappellera chaque jour, puis plus souvent à l’approche, jusqu’à ce qu’il le coche. Pour ça, ne propose pas d’autre action d’agenda. Dans ta réponse, dis simplement que c’est noté et qu’il sera relancé jusqu’à ce que ce soit fait.`

export type EcheanceIA = { quoi: string; jour: string; heure?: string }

export function extraireEcheances(reponse: string): { texte: string; echeances: EcheanceIA[] } {
    const garder: string[] = []
    const echeances: EcheanceIA[] = []
    for (const ligne of reponse.split('\n')) {
        const m = ligne.match(/^\s*\[?\s*[ÉE]CH[ÉE]ANCE\s*\]?\s*[:：-]?\s*(.+)$/i)
        if (!m || !m[1].includes('|')) {
            garder.push(ligne)
            continue
        }
        const [quoi, jour, heure] = m[1].split('|').map((x) => (x || '').trim().replace(/^[«"“]|[»"”]$/g, '').trim())
        const j = jour.match(/\d{4}-\d{2}-\d{2}/)?.[0]
        if (!quoi || !j) continue
        const h = heure.match(/\d{1,2}[:h]\d{2}/)?.[0]?.replace('h', ':')
        echeances.push({ quoi, jour: j, heure: h })
    }
    return { texte: garder.join('\n').trim(), echeances }
}
