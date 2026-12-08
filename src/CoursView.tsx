import { useEffect, useRef, useState } from 'react'
import { getCoursEntre, getTachesEntre } from './api'
import { ecouter, type ItemRevision } from './evenements'
import { fournirContexte } from './ia'
import { programmeRevision } from './revision'
import { noterAvancementDit, QuestionsTD, type AvancementDit } from './AvancementTD'
import { previsionsDS, resumeAvancement, synchroniserAvancement } from './suiviTD'
import { ecouterTheme, estSombre, lireTheme } from './theme'

// L'app de révision vit dans public/cours/ (fichiers statiques, même origine) : on la charge
// dans un cadre et on lui parle directement via window.Cours (programme du jour, ouverture
// d'une matière, contexte pour l'assistant).
type ApiCours = {
    jour: (items: ItemRevision[]) => void
    actualiser?: () => void
    ouvrir: (it: ItemRevision) => void
    contexte: () => { vue: string; matiere: string | null; titre: string; texte: string }
    /** Mode sombre des révisions (true = sombre). */
    theme?: (sombre: boolean) => void
}

export default function CoursView({ actif }: { actif: boolean }) {
    const cadre = useRef<HTMLIFrameElement>(null)
    const [monte, setMonte] = useState(actif)
    const [pret, setPret] = useState(false)
    const [items, setItems] = useState<ItemRevision[]>([])
    const [version, setVersion] = useState(0)
    const enAttente = useRef<ItemRevision | null>(null)
    // Version HTML du Bureau : l'app de révision est intégrée au fichier (srcdoc, même origine que l'app).
    const [srcdoc, setSrcdoc] = useState<string | null>(null)
    useEffect(() => {
        if (import.meta.env.VITE_BUREAU) import('../public/cours/index.html?raw').then((m) => setSrcdoc(m.default))
    }, [])

    const api = (): ApiCours | null => {
        try {
            const w = cadre.current?.contentWindow as (Window & { Cours?: ApiCours }) | null | undefined
            return w?.Cours ?? null
        } catch {
            return null
        }
    }

    useEffect(() => {
        if (actif) setMonte(true)
    }, [actif])

    // « 📍 Dire où j'en suis » dans l'app de révision : c'est l'Organisateur qui note (avancement synchronisé).
    useEffect(() => {
        const w = window as Window & { Organisateur?: { noterAvancement: (d: AvancementDit) => string } }
        w.Organisateur = { ...w.Organisateur, noterAvancement: (d) => noterAvancementDit(d) }
    }, [])

    // Programme de révision : les blocs d'étude d'aujourd'hui (ou les prochains).
    useEffect(() => {
        if (!monte) return
        const debut = new Date()
        debut.setHours(0, 0, 0, 0)
        const fin = new Date(debut)
        fin.setDate(fin.getDate() + 4)
        getTachesEntre(debut, fin)
            .then((t) => setItems(programmeRevision(t)))
            .catch(() => setItems([]))
    }, [monte, version, actif])

    useEffect(() => {
        if (pret) api()?.jour(items)
    }, [pret, items])

    // « Quoi réviser pour le DS » : jusqu'où la classe sera arrivée au prochain DS de chaque matière.
    // L'app de révision lit td.avancement et td.previsions (même origine).
    useEffect(() => {
        if (!monte) return
        const debut = new Date()
        const fin = new Date(debut.getTime() + 90 * 24 * 3600 * 1000)
        Promise.all([getCoursEntre(debut, fin), synchroniserAvancement()])
            .then(([cours]) => {
                try {
                    localStorage.setItem('td.previsions', JSON.stringify(previsionsDS(cours)))
                } catch {
                    // stockage indisponible
                }
                api()?.actualiser?.()
            })
            .catch(() => {})
    }, [monte, version, pret])

    // Même apparence que l'app (bouton 🌓 du haut).
    useEffect(() => {
        if (pret) api()?.theme?.(estSombre(lireTheme()))
        return ecouterTheme((t) => api()?.theme?.(estSombre(t)))
    }, [pret])

    useEffect(() => ecouter('organisateur:actualiser', () => setVersion((v) => v + 1)), [])

    // « Ouvrir le cours » depuis l'agenda
    useEffect(
        () =>
            ecouter('organisateur:cours', (it) => {
                setMonte(true)
                const a = api()
                if (pret && a) a.ouvrir(it)
                else enAttente.current = it
            }),
        [pret]
    )

    // Ce que l'assistant voit quand l'onglet Cours est ouvert
    useEffect(
        () =>
            fournirContexte('cours', () => {
                const c = api()?.contexte()
                const av = resumeAvancement()
                if (!c) return `Onglet Cours (révisions) : la bibliothèque des matières.${av ? `\n${av}` : ''}`
                return `Onglet Cours (révisions)${c.matiere ? ` · matière : ${c.matiere}` : ''} · page : ${c.titre}${av ? `\n${av}` : ''}\n${c.texte}`
            }),
        []
    )

    return (
        <div className="cours-zone" hidden={!actif}>
            {actif && <QuestionsTD bandeau />}
            {monte && (!import.meta.env.VITE_BUREAU || srcdoc) && (
                <iframe
                    ref={cadre}
                    src={import.meta.env.VITE_BUREAU ? undefined : '/cours/index.html'}
                    srcDoc={import.meta.env.VITE_BUREAU ? (srcdoc ?? undefined) : undefined}
                    title="Mes cours"
                    onLoad={() => {
                        setPret(true)
                        const a = api()
                        if (a) {
                            a.theme?.(estSombre(lireTheme()))
                            a.jour(items)
                            if (enAttente.current) {
                                a.ouvrir(enAttente.current)
                                enAttente.current = null
                            }
                        }
                    }}
                />
            )}
        </div>
    )
}
