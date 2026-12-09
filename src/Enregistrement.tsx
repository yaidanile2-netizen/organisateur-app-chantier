// Enregistrement des cours (09/12/2026) : au début, à la pause et à la fin d'un cours à enregistrer (d'après l'emploi
// du temps et les règles de Daniel), n8n envoie une notification. La toucher ouvre l'app sur cette fenêtre, qui lance
// le bon raccourci iPhone (Recorder Plus) : « Début TD », « Fin de td » ou « Coupure TD » (fin + début).
// Les règles (types de cours, salles des TP/SAE, matières ou salles exclues, coupure) se règlent dans
// Cours → Réviser → 🎙️ Séances.
import { useEffect, useState } from 'react'
import './enregistrement.css'

export type ActionEnreg = { quoi: string; titre?: string; genre?: string; lieu?: string }

const RACCOURCIS = { debut: 'Début TD', fin: 'Fin de td', coupure: 'Coupure TD' }

const lancer = (nom: string) => {
    window.location.href = `shortcuts://run-shortcut?name=${encodeURIComponent(nom)}`
}

function lireUrl(): ActionEnreg | null {
    try {
        const p = new URLSearchParams(window.location.search)
        const quoi = p.get('enreg')
        if (!quoi) return null
        const a = { quoi, titre: p.get('t') ?? undefined, genre: p.get('g') ?? undefined, lieu: p.get('s') ?? undefined }
        // On retire les paramètres pour ne pas rouvrir la fenêtre au prochain chargement.
        p.delete('enreg')
        p.delete('t')
        p.delete('g')
        p.delete('s')
        const reste = p.toString()
        window.history.replaceState(null, '', window.location.pathname + (reste ? `?${reste}` : '') + window.location.hash)
        return a
    } catch {
        return null
    }
}

export default function EnregistrementAction() {
    const [a, setA] = useState<ActionEnreg | null>(lireUrl)

    // L'app déjà ouverte reçoit l'action du service worker (sans rechargement).
    useEffect(() => {
        if (!('serviceWorker' in navigator)) return
        const ecoute = (e: MessageEvent) => {
            const d = e.data as { type?: string; action?: ActionEnreg } | null
            if (d && d.type === 'enreg' && d.action) setA(d.action)
        }
        navigator.serviceWorker.addEventListener('message', ecoute)
        return () => navigator.serviceWorker.removeEventListener('message', ecoute)
    }, [])

    if (!a) return null
    const quoi = a.quoi.split(',')
    const enchaine = quoi.includes('debut') && quoi.includes('fin')
    const coupure = quoi.includes('coupure') || enchaine
    const debut = !coupure && quoi.includes('debut')
    const titre = coupure ? (enchaine ? 'Fin d’un cours, début du suivant' : 'Pause : couper l’enregistrement') : debut ? 'Le cours commence' : 'Le cours est fini'
    const icone = coupure ? '✂️' : debut ? '🎙️' : '⏹️'
    const fermer = () => setA(null)

    return (
        <div className="modal-overlay en-overlay" onClick={fermer}>
            <div className="modal en-modal" role="dialog" aria-modal="true" aria-labelledby="en-titre" onClick={(e) => e.stopPropagation()}>
                <div className="en-icone" aria-hidden="true">
                    {icone}
                </div>
                <h2 id="en-titre">{titre}</h2>
                {a.titre && (
                    <p className="en-cours">
                        <b>{a.titre}</b>
                        {(a.genre || a.lieu) && (
                            <small>
                                {a.genre}
                                {a.genre && a.lieu ? ' · ' : ''}
                                {a.lieu}
                            </small>
                        )}
                    </p>
                )}
                {debut && (
                    <button type="button" className="btn-primary en-principal" onClick={() => { lancer(RACCOURCIS.debut); fermer() }}>
                        🎙️ Lancer l’enregistrement
                    </button>
                )}
                {!debut && !coupure && (
                    <button type="button" className="btn-primary en-principal" onClick={() => { lancer(RACCOURCIS.fin); fermer() }}>
                        ⏹️ Arrêter et envoyer
                    </button>
                )}
                {coupure && (
                    <>
                        <button type="button" className="btn-primary en-principal" onClick={() => { lancer(RACCOURCIS.coupure); fermer() }}>
                            ✂️ Envoyer et relancer
                        </button>
                        <button type="button" className="btn-secondary en-second" onClick={() => { lancer(RACCOURCIS.fin); fermer() }}>
                            ⏹️ Seulement arrêter et envoyer
                        </button>
                    </>
                )}
                <p className="muted en-aide">
                    {debut
                        ? 'Ensuite, verrouille l’iPhone et pose-le : l’enregistrement continue.'
                        : coupure
                          ? '« Envoyer et relancer » utilise ton raccourci « Coupure TD » (Fin de td puis Début TD) : un fichier par partie, sous la limite de 25 Mo.'
                          : 'Le texte et le résumé arrivent 1 à 3 minutes après, dans Cours → Réviser → 🎙️ Séances.'}
                </p>
                <button type="button" className="btn-link en-plus-tard" onClick={fermer}>
                    Pas cette fois
                </button>
            </div>
        </div>
    )
}
