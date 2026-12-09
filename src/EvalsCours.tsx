// ⏳ Séances restantes avant l'éval (10/12/2026)
// Dans le détail d'un cours : combien de séances de ce module il reste (celle-ci comprise) avant la prochaine
// évaluation — DS / contrôle / oral de l'emploi du temps, ou DS / oral / rendu ajouté dans l'agenda
// (à la main, à la voix ou d'après une séance enregistrée).
import { useEffect, useState } from 'react'
import { coursEnCache, getCoursEntre, getTachesEntre, tachesEnCache } from './api'
import type { Cours, Tache } from './api'
import { cleDuType, codeModule, natureDe, nomModule, typeDe } from './coursType'
import { TYPES_ECHEANCE, typeDeTache } from './etudes'

const JOUR = 86400000
const HORIZON = 150 * JOUR

const simple = (s: string) =>
    s
        .normalize('NFD')
        .replace(/[̀-ͯ]/g, '')
        .toLowerCase()
        .trim()

/** Même matière malgré les variantes de code : « R3.08 », « R3.OPTIM.08 », « A-R3.OPTIM.08 » → « R3.08 ». */
export function cleMatiere(titre: string): string {
    const c = codeModule(titre)
    if (c) {
        const m = c.match(/^([A-Z])(\d)(?:\/[A-Z]?\d)*\.(?:[A-Z]+\.)?(\d+)/)
        return m ? `${m[1]}${m[2]}.${+m[3]}` : c
    }
    return simple(nomModule(titre))
}

export type Eval = { cle: string; emoji: string; libelle: string; date: Date; seances: Cours[] }

function estEval(c: Cours): boolean {
    return cleDuType(c.type) === 'ds'
}

/** Prochaines évaluations du module de `c` (2 au plus), avec les séances d'ici là. */
export function evalsAVenir(c: Cours, tous: Cours[], taches: Tache[]): { evals: Eval[]; restantes: number } {
    const cle = cleMatiere(c.titre)
    const t0 = new Date(c.date_debut).getTime()
    const code = codeModule(c.titre)
    const mot = simple(nomModule(c.titre))
        .split(/[^a-z0-9]+/)
        .find((m) => m.length >= 5)
    const meme = new Map<string, Cours>()
    for (const x of [c, ...tous]) if (cleMatiere(x.titre) === cle && new Date(x.date_debut).getTime() >= t0) meme.set(String(x.id), x)
    const liste = [...meme.values()].sort((a, b) => a.date_debut.localeCompare(b.date_debut))

    const brut: Omit<Eval, 'seances'>[] = []
    for (const x of liste) {
        if (!estEval(x) || x.id === c.id) continue
        brut.push({ cle: `c${x.id}`, emoji: /soutenance|oral/i.test(x.type || '') ? '🎤' : '📝', libelle: x.type || 'Évaluation', date: new Date(x.date_debut) })
    }
    for (const t of taches) {
        const type = typeDeTache(t)
        if (!t.date_debut || !type || type === 'td' || type === 'tp' || t.statut === 'fait' || t.statut === 'annule') continue
        const date = new Date(t.date_debut)
        if (date.getTime() <= t0) continue
        const titre = simple(t.titre)
        if (!((code && titre.includes(simple(code))) || (mot && titre.includes(mot)))) continue
        brut.push({ cle: `t${t.id}`, emoji: TYPES_ECHEANCE[type].emoji, libelle: t.titre.replace(/^(📝|🎤|📦|📤)\s*/u, ''), date })
    }
    // Une seule éval par jour (l'emploi du temps et une tâche peuvent annoncer la même).
    const parJour = new Map<string, Omit<Eval, 'seances'>>()
    for (const e of brut.sort((a, b) => a.date.getTime() - b.date.getTime())) {
        const j = e.date.toDateString()
        if (!parJour.has(j)) parJour.set(j, e)
    }
    const cours = liste.filter((x) => !estEval(x))
    const evals = [...parJour.values()].slice(0, 2).map((e) => ({ ...e, seances: cours.filter((x) => new Date(x.date_debut).getTime() < e.date.getTime()) }))
    return { evals, restantes: cours.length }
}

const jourFr = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })

function parType(l: Cours[]): string {
    const n = new Map<string, number>()
    for (const x of l) {
        const ty = typeDe(x)
        const t = ty.cle === 'autonomie' && natureDe(x)?.cle === 'sae' ? 'SAE' : ty.court
        n.set(t, (n.get(t) || 0) + 1)
    }
    return [...n].map(([t, k]) => `${k} ${t}`).join(' · ')
}

export default function EvalsCours({ cours }: { cours: Cours }) {
    const debut = new Date(new Date(cours.date_debut).getTime() - JOUR)
    const fin = new Date(Date.now() + HORIZON)
    const [tous, setTous] = useState<Cours[] | null>(() => coursEnCache(debut, fin))
    const [taches, setTaches] = useState<Tache[]>(() => tachesEnCache(debut, fin) || [])
    useEffect(() => {
        let annule = false
        getCoursEntre(debut, fin)
            .then((l) => !annule && setTous(l))
            .catch(() => !annule && setTous((v) => v || []))
        getTachesEntre(debut, fin)
            .then((l) => !annule && setTaches(l))
            .catch(() => undefined)
        return () => {
            annule = true
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [cours.id])
    if (estEval(cours)) return null
    if (!tous) return <p className="muted ev-evals-charge">⏳ Calcul des séances avant l’éval…</p>
    const { evals, restantes } = evalsAVenir(cours, tous, taches)
    const passe = new Date(cours.date_fin).getTime() < Date.now()
    const auj = new Date().setHours(0, 0, 0, 0)
    return (
        <section className="ev-evals">
            <h3 className="ev-h3">⏳ Avant l’éval</h3>
            {evals.length ? (
                evals.map((e) => {
                    const n = e.seances.length
                    const j = Math.round((new Date(e.date).setHours(0, 0, 0, 0) - auj) / JOUR)
                    return (
                        <div key={e.cle} className={`ev-eval${n <= 1 ? ' urgent' : n <= 3 ? ' proche' : ''}`}>
                            <span className="ev-eval-n" aria-hidden="true">
                                {n}
                            </span>
                            <div>
                                <b>
                                    {n === 0 ? 'Plus aucune séance' : `séance${n > 1 ? 's' : ''}`} avant {e.emoji} {e.libelle}
                                </b>
                                <small>
                                    {jourFr.format(e.date)}
                                    {j >= 0 ? ` · ${j === 0 ? 'aujourd’hui' : j === 1 ? 'demain' : `dans ${j} j`}` : ''}
                                    {n > 0 ? ` · ${parType(e.seances)}${passe ? '' : ', celle-ci comprise'}` : ''}
                                </small>
                            </div>
                        </div>
                    )
                })
            ) : (
                <p className="muted">
                    Pas d’éval de ce module dans l’emploi du temps ni dans ton agenda d’ici 5 mois
                    {restantes > 1 ? ` · encore ${restantes} séances prévues` : ''}.
                </p>
            )}
        </section>
    )
}
