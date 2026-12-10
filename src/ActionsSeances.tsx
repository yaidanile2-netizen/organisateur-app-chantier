// « D'après tes cours » (09/12/2026) : ce que l'IA a entendu dans les séances enregistrées.
// - Créé tout seul : rappel que Daniel s'est dicté (« je vais faire un rappel… »), rendu / DS / chose à faire datés.
// - À décider : ce qui n'a pas de date ou n'est pas clair → Daniel choisit ici : rappel, au programme, ou ignorer.
// Affiché en haut de l'historique des notifications (bouton 🔔), d'où la notification « ❓ » ouvre directement.
import { useCallback, useEffect, useState } from 'react'
import './actions-seances.css'

const URL_SEANCES = 'https://n8n-production-bdf5.up.railway.app/webhook/seances'

export type ActionSeance = {
    id: string
    genre: string
    texte: string
    quand: string | null
    statut: 'fait' | 'a_demander' | 'repondu' | 'ignore' | 'annule'
    tache: string | null
    cree: string
    cours: string | null
}

async function poster<T>(corps: object): Promise<T> {
    const r = await fetch(URL_SEANCES, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(corps) })
    if (!r.ok) throw new Error(`Erreur ${r.status}`)
    return (await r.json()) as T
}

let cacheActions: ActionSeance[] = (() => {
    try {
        return JSON.parse(localStorage.getItem('seances.actions') || '[]') as ActionSeance[]
    } catch {
        return []
    }
})()
const abonnes = new Set<() => void>()

export async function chargerActions(): Promise<ActionSeance[]> {
    try {
        const l = await poster<ActionSeance[]>({ action: 'actions' })
        if (Array.isArray(l)) {
            cacheActions = l
            try {
                localStorage.setItem('seances.actions', JSON.stringify(l))
            } catch {
                // stockage plein
            }
            abonnes.forEach((f) => f())
        }
    } catch {
        // pas de réseau : on garde la dernière liste
    }
    return cacheActions
}

/** Les actions des séances, et le nombre de questions en attente (pour la pastille de la cloche). */
export function useActionsSeances() {
    const [l, setL] = useState(cacheActions)
    useEffect(() => {
        const f = () => setL(cacheActions)
        abonnes.add(f)
        chargerActions()
        const surVisible = () => document.visibilityState === 'visible' && chargerActions()
        document.addEventListener('visibilitychange', surVisible)
        const surMessage = (e: MessageEvent) => (e.data as { type?: string } | null)?.type === 'notif' && chargerActions()
        navigator.serviceWorker?.addEventListener('message', surMessage)
        return () => {
            abonnes.delete(f)
            document.removeEventListener('visibilitychange', surVisible)
            navigator.serviceWorker?.removeEventListener('message', surMessage)
        }
    }, [])
    return { actions: l, enAttente: l.filter((a) => a.statut === 'a_demander').length }
}

const deux = (n: number) => String(n).padStart(2, '0')
const versLocal = (d: Date) => `${d.getFullYear()}-${deux(d.getMonth() + 1)}-${deux(d.getDate())}T${deux(d.getHours())}:${deux(d.getMinutes())}`
function proposition(a: ActionSeance) {
    if (a.quand) return versLocal(new Date(a.quand))
    const d = new Date()
    d.setDate(d.getDate() + 1)
    d.setHours(18, 0, 0, 0)
    return versLocal(d)
}
const dateF = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const nettoyer = (t: string) => t.replace(/^Tu as dit : « (.*) »/, '$1').replace(/\s*\(\d{4}-\d{2}-\d{2}[^)]*\)$/, '').replace(/^[🔔📤📝✅]\s*/u, '').trim()

function Question({ a, onFini }: { a: ActionSeance; onFini: () => void }) {
    const [quand, setQuand] = useState(() => proposition(a))
    const [titre, setTitre] = useState(() => nettoyer(a.texte))
    const [occupe, setOccupe] = useState(false)
    const [erreur, setErreur] = useState('')
    async function repondre(choix: 'rappel' | 'programme' | 'echeance' | 'ignorer') {
        setOccupe(true)
        setErreur('')
        try {
            await poster({ action: 'repondre', id: a.id, choix, titre, quand: new Date(quand).toISOString() })
            await chargerActions()
            onFini()
        } catch {
            setErreur('Pas de réseau : réessaie.')
        } finally {
            setOccupe(false)
        }
    }
    return (
        <li className="as-question">
            <p className="as-texte">
                {a.texte}
                {a.cours && <small> · {a.cours}</small>}
            </p>
            <input className="as-titre" value={titre} onChange={(e) => setTitre(e.target.value)} aria-label="Intitulé" />
            <input className="as-quand" type="datetime-local" value={quand} onChange={(e) => setQuand(e.target.value)} aria-label="Quand" />
            <div className="as-boutons">
                <button type="button" className="btn-primary" disabled={occupe || !titre.trim()} onClick={() => repondre('rappel')}>
                    🔔 Rappel
                </button>
                <button type="button" className="btn-secondary" disabled={occupe || !titre.trim()} onClick={() => repondre('programme')}>
                    📌 Au programme
                </button>
                <button type="button" className="btn-secondary" disabled={occupe || !titre.trim()} onClick={() => repondre('echeance')} title="Relancé chaque jour, puis plus souvent, jusqu’à la date">
                    ⏳ Jusqu’à cette date
                </button>
                <button type="button" className="btn-link" disabled={occupe} onClick={() => repondre('ignorer')}>
                    Ignorer
                </button>
            </div>
            {erreur && <small className="as-erreur">{erreur}</small>}
        </li>
    )
}

export default function ActionsSeances() {
    const { actions } = useActionsSeances()
    const [, maj] = useState(0)
    const rafraichir = useCallback(() => maj((n) => n + 1), [])
    const questions = actions.filter((a) => a.statut === 'a_demander')
    const faites = actions.filter((a) => (a.statut === 'fait' || a.statut === 'repondu') && Date.now() - new Date(a.cree).getTime() < 7 * 864e5).slice(0, 8)
    if (!questions.length && !faites.length) return null

    async function annuler(a: ActionSeance) {
        if (!window.confirm(`Retirer « ${nettoyer(a.texte)} » de ton programme ?`)) return
        try {
            await poster({ action: 'annuler', id: a.id })
            await chargerActions()
        } catch {
            // pas de réseau
        }
    }

    return (
        <section className="as-zone">
            <h3>🎙️ D’après tes cours</h3>
            {questions.length > 0 && (
                <>
                    <p className="muted as-aide">Entendu pendant tes cours : choisis quoi en faire.</p>
                    <ul className="as-liste">
                        {questions.map((a) => (
                            <Question key={a.id} a={a} onFini={rafraichir} />
                        ))}
                    </ul>
                </>
            )}
            {faites.length > 0 && (
                <ul className="as-liste as-faites">
                    {faites.map((a) => (
                        <li key={a.id}>
                            <span>
                                ✅ {a.statut === 'repondu' ? nettoyer(a.texte) : a.texte}
                                {a.quand && <small> · {dateF.format(new Date(a.quand))}</small>}
                                <small className="muted"> · {a.statut === 'fait' ? 'ajouté tout seul' : 'ajouté'}</small>
                            </span>
                            {a.tache && (
                                <button type="button" className="btn-link" onClick={() => annuler(a)}>
                                    Annuler
                                </button>
                            )}
                        </li>
                    ))}
                </ul>
            )}
        </section>
    )
}
