// 🧩 SAE : ce qu'il reste à faire (10/12/2026)
// Pendant une séance de SAE enregistrée, l'IA relève ce qui a été fait, ce qu'il reste à faire (avec l'échéance
// si elle est dite) et les livrables. On regroupe ici toutes les séances d'une même SAE : Daniel coche ce qui est
// fini (gardé sur le serveur, donc sur tous ses appareils) et peut mettre un point au programme (📌).
// Affiché dans l'Agenda (carte repliable) et dans le détail d'un cours de SAE (filtré sur cette SAE).
import { useEffect, useState } from 'react'
import Repliable from './Repliable'
import { creerTache } from './api'
import { cleSae, nomModule } from './coursType'
import './sae.css'

const URL_SEANCES = 'https://n8n-production-bdf5.up.railway.app/webhook/seances'

type Reste = { t: string; d: string }
type SeanceSae = {
    id: string
    debut: string
    titre: string | null
    nom: string | null
    sae: { fait?: string[]; reste?: Reste[]; livrables?: string[] } | null
}
type Donnees = { seances: SeanceSae[]; coches: Record<string, boolean> }

type Point = { cle: string; t: string; d: string; vu: string }
type Groupe = { cle: string; nom: string; seances: number; derniere: string; reste: Point[]; fait: string[]; livrables: string[] }

async function poster<T>(corps: object): Promise<T> {
    const r = await fetch(URL_SEANCES, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(corps) })
    if (!r.ok) throw new Error(`Erreur ${r.status}`)
    return (await r.json()) as T
}

function lire<T>(cle: string, defaut: T): T {
    try {
        const v = localStorage.getItem(cle)
        return v ? (JSON.parse(v) as T) : defaut
    } catch {
        return defaut
    }
}
function ecrire(cle: string, v: unknown) {
    try {
        localStorage.setItem(cle, JSON.stringify(v))
    } catch {
        // stockage plein
    }
}

let cache: Donnees = lire<Donnees>('sae.donnees', { seances: [], coches: {} })
let enCours: Promise<void> | null = null
const abonnes = new Set<() => void>()
const prevenir = () => abonnes.forEach((f) => f())

function charger(): Promise<void> {
    if (!enCours) {
        enCours = poster<Donnees>({ action: 'sae' })
            .then((d) => {
                if (d && Array.isArray(d.seances)) {
                    cache = { seances: d.seances, coches: d.coches || {} }
                    ecrire('sae.donnees', cache)
                    prevenir()
                }
            })
            .catch(() => {
                // pas de réseau : on garde la dernière version
            })
            .finally(() => {
                setTimeout(() => (enCours = null), 30000)
            })
    }
    return enCours
}

async function cocher(cle: string, fait: boolean) {
    cache = { ...cache, coches: { ...cache.coches, [cle]: fait } }
    ecrire('sae.donnees', cache)
    prevenir()
    try {
        await poster({ action: 'sae-cocher', cle, fait })
    } catch {
        // gardé sur l'appareil ; renvoyé au prochain coche
    }
}

const norm = (s: string) => s.toLowerCase().replace(/\s+/g, ' ').trim()

function grouper(d: Donnees): Groupe[] {
    const g = new Map<string, Groupe>()
    const tri = [...d.seances].sort((a, b) => b.debut.localeCompare(a.debut))
    for (const s of tri) {
        if (!s.sae) continue
        const titre = s.titre || s.nom || 'SAE'
        const cle = cleSae(titre)
        let x = g.get(cle)
        if (!x) {
            x = { cle, nom: nomModule(titre), seances: 0, derniere: s.debut, reste: [], fait: [], livrables: [] }
            g.set(cle, x)
        }
        x.seances++
        for (const r of s.sae.reste || []) {
            const t = String((r && r.t) || r || '').trim()
            if (!t) continue
            const c = `${cle}|${norm(t).slice(0, 120)}`
            if (!x.reste.some((p) => p.cle === c)) x.reste.push({ cle: c, t, d: /^\d{4}-\d{2}-\d{2}$/.test(r.d || '') ? r.d : '', vu: s.debut })
        }
        for (const f of s.sae.fait || []) if (f && !x.fait.some((y) => norm(y) === norm(f))) x.fait.push(f)
        for (const l of s.sae.livrables || []) if (l && !x.livrables.some((y) => norm(y) === norm(l))) x.livrables.push(l)
    }
    // Ce qui a une échéance d'abord (la plus proche), puis le plus récent.
    for (const x of g.values()) x.reste.sort((a, b) => (a.d && b.d ? a.d.localeCompare(b.d) : a.d ? -1 : b.d ? 1 : b.vu.localeCompare(a.vu)))
    return [...g.values()].sort((a, b) => b.derniere.localeCompare(a.derniere))
}

function useSae() {
    const [d, setD] = useState(cache)
    useEffect(() => {
        const f = () => setD(cache)
        abonnes.add(f)
        charger()
        return () => {
            abonnes.delete(f)
        }
    }, [])
    return d
}

const jourCourt = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })
const dateDe = (iso: string) => jourCourt.format(new Date(iso.length === 10 ? `${iso}T12:00:00` : iso))
const aujourdhui = () => new Date().toLocaleDateString('sv-SE')

function MettreAuProgramme({ p, nom }: { p: Point; nom: string }) {
    const [etat, setEtat] = useState<'' | 'envoi' | 'ok' | 'erreur'>(() => (lire<string[]>('sae.programme', []).includes(p.cle) ? 'ok' : ''))
    if (etat === 'ok') return <span className="sae-prog-ok" title="Déjà dans ton programme">📌✓</span>
    const jour = p.d && p.d >= aujourdhui() ? p.d : aujourdhui()
    return (
        <button
            type="button"
            className="sae-prog"
            disabled={etat === 'envoi'}
            title={`Mettre au programme le ${dateDe(jour)}`}
            onClick={async () => {
                setEtat('envoi')
                try {
                    await creerTache({
                        titre: `🧩 ${p.t}`.slice(0, 160),
                        description: `SAE ${nom} — d’après une séance enregistrée`,
                        date_debut: new Date(`${jour}T08:00:00`).toISOString(),
                        date_fin: new Date(`${jour}T09:00:00`).toISOString(),
                        toute_la_journee: true,
                    })
                    ecrire('sae.programme', [...lire<string[]>('sae.programme', []), p.cle])
                    setEtat('ok')
                } catch {
                    setEtat('erreur')
                }
            }}
        >
            {etat === 'erreur' ? '⚠️ réessayer' : '📌'}
        </button>
    )
}

function CarteSae({ g, coches }: { g: Groupe; coches: Record<string, boolean> }) {
    const restant = g.reste.filter((p) => !coches[p.cle])
    const fini = g.reste.filter((p) => coches[p.cle])
    const auj = aujourdhui()
    const ligne = (p: Point) => (
        <li key={p.cle} className={coches[p.cle] ? 'fait' : p.d && p.d < auj ? 'retard' : ''}>
            <label>
                <input type="checkbox" checked={!!coches[p.cle]} onChange={(e) => cocher(p.cle, e.target.checked)} />
                <span>{p.t}</span>
            </label>
            {p.d && <span className="sae-date">📅 {dateDe(p.d)}</span>}
            {!coches[p.cle] && <MettreAuProgramme p={p} nom={g.nom} />}
        </li>
    )
    return (
        <div className="sae-carte">
            <div className="sae-tete">
                <span className="nature-badge" style={{ '--t': '#f59e0b' } as React.CSSProperties}>
                    SAE
                </span>
                <b>{g.nom}</b>
                <small>
                    {g.seances} séance{g.seances > 1 ? 's' : ''} · dernière {dateDe(g.derniere)}
                </small>
            </div>
            {g.reste.length > 0 && (
                <div className="sae-barre" aria-label={`${fini.length} sur ${g.reste.length} fait`}>
                    <span style={{ width: `${Math.round((100 * fini.length) / g.reste.length)}%` }} />
                </div>
            )}
            {restant.length ? (
                <>
                    <p className="sae-prochaine">
                        ➜ Prochaine étape : <b>{restant[0].t}</b>
                    </p>
                    <ul className="sae-liste">{restant.map(ligne)}</ul>
                </>
            ) : (
                <p className="muted sae-vide">{g.reste.length ? '✅ Tout ce qui était à faire est coché.' : 'Rien à faire relevé pour l’instant.'}</p>
            )}
            {g.livrables.length > 0 && (
                <p className="sae-livr">
                    📦 <b>À rendre :</b> {g.livrables.join(' · ')}
                </p>
            )}
            {fini.length > 0 && (
                <details className="sae-details">
                    <summary>✓ {fini.length} coché{fini.length > 1 ? 's' : ''}</summary>
                    <ul className="sae-liste">{fini.map(ligne)}</ul>
                </details>
            )}
            {g.fait.length > 0 && (
                <details className="sae-details">
                    <summary>🛠️ Fait en séance ({g.fait.length})</summary>
                    <ul className="sae-fait">
                        {g.fait.map((f) => (
                            <li key={f}>{f}</li>
                        ))}
                    </ul>
                </details>
            )}
        </div>
    )
}

type Props = { titreCours?: string; compact?: boolean }

export default function SaeReste({ titreCours, compact }: Props) {
    const d = useSae()
    const groupes = grouper(d)
    if (titreCours) {
        const cle = cleSae(titreCours)
        const g = groupes.find((x) => x.cle === cle) || groupes.find((x) => norm(x.nom) === norm(nomModule(titreCours)))
        return (
            <section className={`sae-zone${compact ? ' compact' : ''}`}>
                <h3 className="ev-h3">🧩 Reste à faire pour cette SAE</h3>
                {g ? (
                    <CarteSae g={g} coches={d.coches} />
                ) : (
                    <p className="muted">Enregistre une séance de cette SAE : ce qu’il reste à faire, les échéances et les livrables s’afficheront ici.</p>
                )}
            </section>
        )
    }
    const restants = groupes.reduce((n, g) => n + g.reste.filter((p) => !d.coches[p.cle]).length, 0)
    return (
        <Repliable cle="agenda.sae" className="card sae-zone" titre="🧩 SAE : reste à faire" resume={groupes.length ? (restants ? `${restants} à faire` : '✅ à jour') : undefined}>
            {groupes.length ? (
                <>
                    <p className="muted sae-aide">D’après tes séances de SAE enregistrées. Coche ce qui est fini, 📌 pour le mettre dans ton programme.</p>
                    {groupes.map((g) => (
                        <CarteSae key={g.cle} g={g} coches={d.coches} />
                    ))}
                </>
            ) : (
                <p className="muted">
                    Quand une séance de SAE est enregistrée, l’IA note ce qui a été fait, ce qu’il reste à faire avec les échéances, et ce qu’il faut rendre. Tout s’affichera ici, une carte par SAE.
                </p>
            )}
        </Repliable>
    )
}
