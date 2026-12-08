// Avancement des TD : la question après chaque TD (« jusqu'où es-tu arrivé ? ») et le suivi par matière.
import { useEffect, useMemo, useState, useSyncExternalStore } from 'react'
import { getCoursEntre, type Cours } from './api'
import {
    abonnerAvancement,
    ETATS_EXO,
    basculerImportant,
    changerTotal,
    definirExo,
    dernierCours,
    noterCours,
    noterPosition,
    noterProgramme,
    programmeAnnonce,
    supprimerProgramme,
    texteProgramme,
    resumerCours,
    supprimerNoteCours,
    texteCours,
    exosARevoir,
    exosImportants,
    exosRestants,
    ignorer,
    lireAvancement,
    maitrise,
    positionDe,
    prevoirDS,
    prochainDS,
    questionsEnAttente,
    repondre,
    suggestion,
    synchroniserAvancement,
    texteExos,
    type EtatExo,
    type Question,
    type SuiviMatiere,
} from './suiviTD'
import { ecouter, emettre } from './evenements'
import { demanderIA } from './ia'
import { appliquerProgrammeAnnonce } from './replanifier'
import { nomModule } from './coursType'
import Repliable from './Repliable'
import './avancement.css'

const JOUR = 24 * 3600 * 1000
const jourCourt = new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'short' })
const dateCourte = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short' })

export function useAvancement() {
    return useSyncExternalStore(abonnerAvancement, lireAvancement)
}

/** Cours d'une période, rechargés quand l'agenda change. */
function useCours(avant: number, apres: number): Cours[] | null {
    const [cours, setCours] = useState<Cours[] | null>(null)
    const [version, setVersion] = useState(0)
    useEffect(() => ecouter('organisateur:actualiser', () => setVersion((v) => v + 1)), [])
    useEffect(() => {
        let annule = false
        const maintenant = Date.now()
        getCoursEntre(new Date(maintenant - avant * JOUR), new Date(maintenant + apres * JOUR))
            .then((c) => !annule && setCours(c))
            .catch(() => !annule && setCours([]))
        synchroniserAvancement()
        return () => {
            annule = true
        }
    }, [avant, apres, version])
    return cours
}

function Compteur({ valeur, min, max, onChange, vide }: { valeur: number | undefined; min: number; max: number; onChange: (v: number | undefined) => void; vide?: string }) {
    return (
        <span className="av-compteur">
            <button type="button" onClick={() => onChange(valeur === undefined ? undefined : valeur - 1 < min ? (vide ? undefined : min) : valeur - 1)} aria-label="Moins">
                −
            </button>
            <b>{valeur ?? vide ?? min}</b>
            <button type="button" onClick={() => onChange(Math.min(max, (valeur ?? min - 1) + 1))} aria-label="Plus">
                +
            </button>
        </span>
    )
}

// ---------- La question après un TD ----------

/** L'IA résume en arrière-plan ce qui a été vu en cours (et le garde avec la note). */
export function resumerParIA(id: string, matiere: string, texte: string) {
    const msg = `Daniel note où en est le cours de ${matiere} : « ${texte} ». Réponds en 2 phrases maximum, sans formule de politesse : 1) où en est le cours (partie et sujet, si tu peux le déduire) ; 2) ce qu'il doit relire avant la prochaine séance. N'ajoute aucune action, aucune ligne entre crochets.`
    demanderIA(msg, [], 'cours')
        .then((r) => {
            const t = (r.reponse || '').replace(/^\s*\[?\s*(RETENIR|PROGRAMME|AVANCEMENT)\b.*$/gim, '').trim()
            if (t) resumerCours(id, t)
        })
        .catch(() => {})
}

/** Avancement dit à tout moment (assistant, carte Avancement, onglet Cours). Renvoie une phrase de bilan. */
export type AvancementDit = { matiere: string; cle?: string; td?: number; jusqua?: number; total?: number; revoir?: number[]; importants?: number[]; cours?: string }
export function noterAvancementDit(d: AvancementDit): string {
    const morceaux: string[] = []
    let cle = d.cle
    if (d.td) {
        cle = noterPosition(d.matiere, { td: d.td, jusqua: d.jusqua ?? 0, total: d.total, revoir: d.revoir, importants: d.importants }, cle)
        morceaux.push(`TD ${d.td}${d.jusqua ? ` jusqu’à l’ex. ${d.jusqua}${d.total ? `/${d.total}` : ''}` : ' (pas encore d’exo fini)'}`)
        if (d.revoir?.length) morceaux.push(`à revoir : ex. ${d.revoir.join(', ')}`)
        if (d.importants?.length) morceaux.push(`importants ⭐ : ex. ${d.importants.join(', ')}`)
    }
    const c = d.cours?.trim()
    if (c) {
        const texte = /^jusqu/i.test(c) ? c : `jusqu’à ${c}`
        const id = noterCours(d.matiere, texte, undefined, new Date(), cle)
        resumerParIA(id, d.matiere, texte)
        morceaux.push(`cours ${texte}`)
    }
    emettre('organisateur:actualiser', { domaine: 'agenda' })
    return `📈 ${d.matiere} : ${morceaux.join(' · ') || 'noté'}`
}

type Mode = 'exos' | 'cours' | 'deux'

/** Saisie libre de l'avancement du cours. */
function ChampCours({ valeur, onChange }: { valeur: string; onChange: (v: string) => void }) {
    return (
        <label className="av-cours-champ">
            <span>📖 Où en est le cours ? Écris-le comme tu veux, l’IA s’occupe du reste.</span>
            <textarea
                rows={3}
                value={valeur}
                onChange={(e) => onChange(e.target.value)}
                placeholder="ex. On a fait du cours jusqu’à la partie 3.3.2 (régime transitoire), pas d’exos."
            />
        </label>
    )
}

function Formulaire({ q, s, onFini }: { q: Question; s: SuiviMatiere | undefined; onFini: () => void }) {
    const sug = suggestion(s)
    const [mode, setMode] = useState<Mode>('exos')
    const [texteCoursVu, setTexteCoursVu] = useState('')
    const [td, setTd] = useState(sug.td)
    const memeTd = (n: number) => (positionDe(s)?.td === n ? sug.depuis : 0)
    const depuis = memeTd(td)
    const [jusqua, setJusqua] = useState(depuis)
    const [total, setTotal] = useState<number | undefined>(s?.tds[sug.td]?.total)
    const [etats, setEtats] = useState<Record<number, EtatExo>>({})
    const [importants, setImportants] = useState<number[]>([])

    function changerTd(n: number | undefined) {
        const v = Math.max(1, n ?? 1)
        setTd(v)
        setJusqua(memeTd(v))
        setTotal(s?.tds[v]?.total)
        setEtats({})
        setImportants([])
    }

    const faitsIci = Array.from({ length: Math.max(0, jusqua - depuis) }, (_, i) => depuis + i + 1)

    const avecExos = mode !== 'cours'
    const avecCours = mode !== 'exos'
    return (
        <div className="av-form">
            <div className="av-mode" role="radiogroup" aria-label="Ce que vous avez fait">
                <span>Pendant la séance, vous avez fait :</span>
                {(
                    [
                        ['exos', '✏️ Des exos'],
                        ['cours', '📖 Du cours'],
                        ['deux', '✏️ + 📖 Les deux'],
                    ] as [Mode, string][]
                ).map(([m, l]) => (
                    <button key={m} type="button" role="radio" aria-checked={mode === m} className={mode === m ? 'actif' : ''} onClick={() => setMode(m)}>
                        {l}
                    </button>
                ))}
            </div>
            {avecCours && <ChampCours valeur={texteCoursVu} onChange={setTexteCoursVu} />}
            {avecExos && (
            <>
            <div className="av-ligne">
                <span>TD n°</span>
                <Compteur valeur={td} min={1} max={30} onChange={changerTd} />
            </div>
            <div className="av-ligne">
                <span>
                    Dernier exo fini
                    {depuis > 0 && <small>tu en étais à l’exo {depuis}</small>}
                </span>
                <Compteur
                    valeur={jusqua}
                    min={0}
                    max={total ?? 30}
                    onChange={(v) => {
                        setJusqua(v ?? 0)
                        setImportants((r) => r.filter((x) => x <= (v ?? 0)))
                    }}
                />
            </div>
            <div className="av-ligne">
                <span>
                    Nombre d’exos du TD
                    <small>si tu le connais</small>
                </span>
                <Compteur valeur={total} min={1} max={30} vide="?" onChange={(v) => setTotal(v === undefined ? undefined : Math.max(v, jusqua))} />
            </div>
            {faitsIci.length > 0 && (
                <div className="av-compris">
                    <span>Pour chaque exo : fait, compris ou à revoir ? Et ⭐ si c’est un exo important (pour le DS).</span>
                    <div className="av-exos-seance">
                        {faitsIci.map((e) => {
                            const etat = etats[e] ?? 'fait'
                            const imp = importants.includes(e)
                            return (
                                <div key={e} className="av-exo-ligne">
                                    <b>Ex. {e}</b>
                                    <div className="av-etats" role="radiogroup" aria-label={`État de l’exo ${e}`}>
                                        {(Object.keys(ETATS_EXO) as EtatExo[]).map((k) => (
                                            <button
                                                key={k}
                                                type="button"
                                                role="radio"
                                                aria-checked={etat === k}
                                                className={`av-etat ${k}${etat === k ? ' actif' : ''}`}
                                                onClick={() => setEtats((x) => ({ ...x, [e]: k }))}
                                            >
                                                {ETATS_EXO[k].icone} {ETATS_EXO[k].libelle}
                                            </button>
                                        ))}
                                    </div>
                                    <button
                                        type="button"
                                        className={`av-star${imp ? ' actif' : ''}`}
                                        aria-pressed={imp}
                                        aria-label={`Exo ${e} important`}
                                        title="Exo important"
                                        onClick={() => setImportants((x) => (imp ? x.filter((y) => y !== e) : [...x, e]))}
                                    >
                                        {imp ? '⭐' : '☆'}
                                    </button>
                                </div>
                            )
                        })}
                    </div>
                </div>
            )}
            {jusqua === 0 && depuis === 0 && <p className="muted av-note">0 = aucun exo fini (le TD vient de commencer).</p>}
            </>
            )}
            <div className="av-boutons">
                <button className="btn-secondary" type="button" onClick={() => (ignorer(q), onFini())}>
                    Pas eu ce TD
                </button>
                <button
                    className="btn-primary"
                    type="button"
                    disabled={avecCours && !texteCoursVu.trim()}
                    onClick={() => {
                        if (avecExos) repondre(q, { td, jusqua, total, depuis, etats, importants })
                        if (avecCours) {
                            const id = noterCours(q.matiere, texteCoursVu, q)
                            resumerParIA(id, q.matiere, texteCoursVu)
                        }
                        emettre('organisateur:actualiser', { domaine: 'agenda' })
                        onFini()
                    }}
                >
                    Enregistrer
                </button>
            </div>
        </div>
    )
}

/** Cartes « Jusqu'où es-tu arrivé ? » pour les TD terminés. `bandeau` : version compacte (onglet Cours). */
export function QuestionsTD({ bandeau = false }: { bandeau?: boolean }) {
    const a = useAvancement()
    const cours = useCours(7, 0)
    const [ouverte, setOuverte] = useState<string | null>(null)
    const [plusTard, setPlusTard] = useState<string[]>([])
    const questions = useMemo(() => (cours ? questionsEnAttente(cours, a) : []), [cours, a]).filter((q) => !plusTard.includes(q.cle))
    if (!questions.length) return null
    const liste = bandeau && !ouverte ? questions.slice(0, 1) : questions.slice(0, 3)

    return (
        <div className={bandeau ? 'av-bandeau' : 'av-questions'}>
            {liste.map((q) => {
                const s = a.matieres[q.cleMat]
                const ouvert = ouverte === q.cle || (!bandeau && questions.length === 1)
                return (
                    <section key={q.cle} className="card av-question">
                        <button className="av-question-tete" type="button" aria-expanded={ouvert} onClick={() => setOuverte(ouvert ? null : q.cle)}>
                            <span className="av-question-emoji">✏️</span>
                            <span>
                                <b>TD de {q.matiere} : jusqu’où es-tu arrivé ?</b>
                                <small>
                                    {jourCourt.format(q.fin)}
                                    {bandeau && questions.length > 1 ? ` · +${questions.length - 1} autre${questions.length > 2 ? 's' : ''}` : ''}
                                </small>
                            </span>
                            <span className="av-chevron">{ouvert ? '▴' : '▾'}</span>
                        </button>
                        {ouvert && (
                            <>
                                <Formulaire key={q.cle} q={q} s={s} onFini={() => setOuverte(null)} />
                                <button className="btn-link av-plus-tard" type="button" onClick={() => setPlusTard((p) => [...p, q.cle])}>
                                    Plus tard
                                </button>
                            </>
                        )}
                    </section>
                )
            })}
        </div>
    )
}

// ---------- Le suivi par matière (onglet Agenda) ----------

function Matiere({ cle, s, cours }: { cle: string; s: SuiviMatiere; cours: Cours[] | null }) {
    const p = positionDe(s)
    const restants = exosRestants(s)
    const revoir = exosARevoir(s)
    const importants = exosImportants(s)
    const [sel, setSel] = useState<{ td: number; e: number } | null>(null)
    const ds = cours ? prochainDS(cours, s) : null
    const prev = ds && cours ? prevoirDS(s, ds, cours) : null
    const tds = Object.keys(s.tds)
        .map(Number)
        .sort((x, y) => x - y)
    const [noter, setNoter] = useState(false)
    const [texte, setTexte] = useState('')
    const dc = dernierCours(s)
    const notes = (s.cours ?? []).slice().sort((x, y) => y.date.localeCompare(x.date))
    const m = maitrise(cle, s)
    return (
        <div className="av-matiere">
            <div className="av-matiere-tete">
                <b>{s.nom}</b>
                {p && (
                    <span className="av-pos">
                        TD {p.td} · ex. {p.jusqua}
                        {p.total ? `/${p.total}` : ''}
                    </span>
                )}
            </div>
            {m && (
                <div className="av-maitrise" title="Compris = 100 %, fait = 60 %, à revoir = 25 % ; un exo important compte 3 fois plus qu'un détail">
                    <div className="av-maitrise-ligne">
                        <span>
                            <b>{m.pct} %</b> des TD maîtrisés
                        </span>
                        <small>
                            ⚖️ {m.essentiels ? `${m.essentiels} exo${m.essentiels > 1 ? 's' : ''} clé${m.essentiels > 1 ? 's' : ''} ×3` : 'exos ⭐ ×3'} · normaux ×2{m.details ? ` · ${m.details} détail${m.details > 1 ? 's' : ''} ×1` : ''}
                        </small>
                    </div>
                    <div className="av-maitrise-barre">
                        <i style={{ width: `${m.pct}%` }} />
                    </div>
                </div>
            )}
            {tds.map((td) => {
                const info = s.tds[td]
                const n = Math.max(info.total ?? 0, ...Object.keys(info.exos).map(Number), p?.td === td ? p.jusqua : 0)
                const choisi = sel?.td === td ? sel.e : null
                const etatChoisi = choisi ? info.exos[choisi] : undefined
                return (
                    <div key={td} className="av-td-bloc">
                        <div className="av-td">
                            <span className="av-td-nom">TD {td}</span>
                            <div className="av-chips">
                                {Array.from({ length: n }, (_, i) => i + 1).map((e) => {
                                    const etat = info.exos[e]
                                    const imp = !!info.importants?.[e]
                                    return (
                                        <button
                                            key={e}
                                            type="button"
                                            className={`av-exo ${etat ?? 'afaire'}${choisi === e ? ' choisi' : ''}`}
                                            title={`Exo ${e} : ${etat ? ETATS_EXO[etat].libelle : 'pas fait'}${imp ? ', important' : ''}`}
                                            aria-expanded={choisi === e}
                                            onClick={() => setSel(choisi === e ? null : { td, e })}
                                        >
                                            {etat ? ETATS_EXO[etat].icone : e}
                                            {etat && <small className="av-exo-n">{e}</small>}
                                            {imp && <span className="av-exo-star">⭐</span>}
                                        </button>
                                    )
                                })}
                            </div>
                            <span className="av-total">
                                <small>sur</small>
                                <Compteur valeur={info.total} min={1} max={30} vide="?" onChange={(v) => changerTotal(cle, td, v)} />
                            </span>
                        </div>
                        {choisi && (
                            <div className="av-actions" role="group" aria-label={`Exo ${choisi} du TD ${td}`}>
                                <b>Ex. {choisi}</b>
                                <button type="button" className={`av-etat afaire${!etatChoisi ? ' actif' : ''}`} onClick={() => definirExo(cle, td, choisi, null)}>
                                    pas fait
                                </button>
                                {(Object.keys(ETATS_EXO) as EtatExo[]).map((k) => (
                                    <button key={k} type="button" className={`av-etat ${k}${etatChoisi === k ? ' actif' : ''}`} onClick={() => definirExo(cle, td, choisi, k)}>
                                        {ETATS_EXO[k].icone} {ETATS_EXO[k].libelle}
                                    </button>
                                ))}
                                <button type="button" className={`av-star${info.importants?.[choisi] ? ' actif' : ''}`} aria-pressed={!!info.importants?.[choisi]} onClick={() => basculerImportant(cle, td, choisi)}>
                                    {info.importants?.[choisi] ? '⭐' : '☆'} important
                                </button>
                            </div>
                        )}
                    </div>
                )
            })}
            {dc && (
                <details className="av-cours">
                    <summary>
                        📖 Cours : {texteCours(dc)}
                        {notes.length > 1 ? ` · ${notes.length} notes` : ''}
                    </summary>
                    {notes.map((c) => (
                        <div key={c.id} className="av-cours-note">
                            <small>{dateCourte.format(new Date(c.date))}</small>
                            <p>{c.texte}</p>
                            {c.resume ? <p className="av-cours-ia">✨ {c.resume}</p> : <p className="av-cours-ia muted">✨ résumé en cours…</p>}
                            <button type="button" className="btn-link" onClick={() => supprimerNoteCours(cle, c.id)}>
                                Supprimer
                            </button>
                        </div>
                    ))}
                </details>
            )}
            <ProgrammeEvalMatiere cle={cle} s={s} ds={ds} />
            {noter ? (
                <div className="av-cours-ajout">
                    <ChampCours valeur={texte} onChange={setTexte} />
                    <div className="av-boutons">
                        <button type="button" className="btn-secondary" onClick={() => setNoter(false)}>
                            Annuler
                        </button>
                        <button
                            type="button"
                            className="btn-primary"
                            disabled={!texte.trim()}
                            onClick={() => {
                                const id = noterCours(s.nom, texte)
                                resumerParIA(id, s.nom, texte)
                                setTexte('')
                                setNoter(false)
                                emettre('organisateur:actualiser', { domaine: 'agenda' })
                            }}
                        >
                            Enregistrer
                        </button>
                    </div>
                </div>
            ) : (
                <button type="button" className="btn-link av-noter-cours" onClick={() => setNoter(true)}>
                    📖 Noter où en est le cours
                </button>
            )}
            <ul className="av-infos">
                {restants.length > 0 && <li>📌 À finir avant le prochain TD : {texteExos(restants)}</li>}
                {revoir.length > 0 && <li>🔁 À revoir avant le DS : {texteExos(revoir)}</li>}
                {importants.length > 0 && <li>⭐ Exos importants : {texteExos(importants)}</li>}
                {ds && (
                    <li>
                        📝 DS le {dateCourte.format(ds)} :{' '}
                        {programmeAnnonce(s, ds)?.tdMax
                            ? `programme annoncé jusqu’au TD ${programmeAnnonce(s, ds)?.tdMax}.`
                            : prev
                            ? `vous devriez être vers le TD ${prev.td} ex. ${prev.exo} (${prev.seances} TD d’ici là, ≈ ${String(prev.rythme).replace('.', ',')} exos par séance).`
                            : 'note encore une séance de TD pour que je puisse estimer le programme.'}
                    </li>
                )}
            </ul>
        </div>
    )
}

/** Ce que le prof a annoncé pour une évaluation : noté ici ou en le disant à l'assistant. Les révisions suivent. */
function ProgrammeEvalMatiere({ cle, s, ds }: { cle: string; s: SuiviMatiere; ds: Date | null }) {
    const annonce = programmeAnnonce(s)
    const [ouvert, setOuvert] = useState(false)
    const [evaluation, setEvaluation] = useState('DS')
    const [quand, setQuand] = useState('')
    const [texte, setTexte] = useState('')
    const [etat, setEtat] = useState<'repos' | 'calcul' | 'fait'>('repos')
    const [bilan, setBilan] = useState<string[]>([])
    const jourDS = ds ? `${ds.getFullYear()}-${String(ds.getMonth() + 1).padStart(2, '0')}-${String(ds.getDate()).padStart(2, '0')}` : ''

    async function enregistrer() {
        const q = quand || (evaluation === 'DS' ? jourDS : '') || undefined
        noterProgramme(s.nom, { evaluation, quand: q, texte })
        setEtat('calcul')
        try {
            setBilan((await appliquerProgrammeAnnonce(s.nom, evaluation, q)).lignes)
        } catch (e) {
            setBilan([`Programme noté. ⚠️ Agenda pas mis à jour : ${e instanceof Error ? e.message : 'erreur'}`])
        }
        setEtat('fait')
        setOuvert(false)
        setTexte('')
        emettre('organisateur:actualiser', { domaine: 'agenda' })
    }

    return (
        <div className="av-prog">
            {annonce && (
                <p className="av-prog-ligne">
                    🎯 <b>{annonce.evaluation}{annonce.quand ? ` du ${dateCourte.format(new Date(`${annonce.quand}T12:00:00`))}` : ''}</b> : {texteProgramme(annonce)}
                    <button type="button" className="btn-link" onClick={() => supprimerProgramme(cle, annonce.id)}>
                        Retirer
                    </button>
                </p>
            )}
            {etat === 'calcul' && <p className="muted">Je mets à jour tes révisions…</p>}
            {etat === 'fait' && bilan.length > 0 && (
                <ul className="av-prog-bilan">
                    {bilan.map((l, i) => (
                        <li key={i}>{l}</li>
                    ))}
                </ul>
            )}
            {ouvert ? (
                <div className="av-cours-ajout">
                    <div className="av-prog-ligne2">
                        <label className="av-cours-champ">
                            <span>Évaluation</span>
                            <select value={evaluation} onChange={(e) => setEvaluation(e.target.value)}>
                                {['DS', 'TP noté', 'Oral', 'Projet'].map((x) => (
                                    <option key={x}>{x}</option>
                                ))}
                            </select>
                        </label>
                        <label className="av-cours-champ">
                            <span>Date {ds && evaluation === 'DS' && !quand ? `(DS le ${dateCourte.format(ds)})` : ''}</span>
                            <input type="date" value={quand} onChange={(e) => setQuand(e.target.value)} />
                        </label>
                    </div>
                    <label className="av-cours-champ">
                        <span>Ce que tu dois réviser</span>
                        <textarea rows={3} value={texte} onChange={(e) => setTexte(e.target.value)} placeholder="ex. Jusqu’à « retour sur investissement », ou jusqu’à la partie 3.3.2 et les TD 1 à 4" />
                    </label>
                    <div className="av-boutons">
                        <button type="button" className="btn-secondary" onClick={() => setOuvert(false)}>
                            Annuler
                        </button>
                        <button type="button" className="btn-primary" disabled={!texte.trim()} onClick={enregistrer}>
                            Mettre à jour mes révisions
                        </button>
                    </div>
                </div>
            ) : (
                <button type="button" className="btn-link av-noter-cours" onClick={() => setOuvert(true)}>
                    🎯 {annonce ? 'Changer le programme de l’éval' : 'Ce qui tombe à l’éval (dit par le prof)'}
                </button>
            )}
        </div>
    )
}

function NoterCoursLibre({ cours }: { cours: Cours[] | null }) {
    const a = useAvancement()
    const [ouvert, setOuvert] = useState(false)
    const [matiere, setMatiere] = useState('')
    const [td, setTd] = useState<number | undefined>(undefined)
    const [jusqua, setJusqua] = useState<number | undefined>(undefined)
    const [total, setTotal] = useState<number | undefined>(undefined)
    const [texte, setTexte] = useState('')
    const [bilan, setBilan] = useState<string | null>(null)
    const noms = useMemo(
        () => [...new Set([...Object.values(a.matieres).map((m) => m.nom), ...(cours ?? []).map((c) => nomModule(c.titre))])].slice(0, 50),
        [cours, a]
    )
    // Matière déjà suivie : on part de là où elle en était.
    const choisir = (nom: string) => {
        setMatiere(nom)
        const s = Object.values(a.matieres).find((m) => m.nom === nom)
        const p = positionDe(s)
        if (p && td === undefined) {
            setTd(p.td)
            setJusqua(p.jusqua)
            setTotal(p.total)
        }
    }
    if (!ouvert)
        return (
            <>
                {bilan && <p className="av-bilan">{bilan}</p>}
                <button type="button" className="btn-link av-noter-cours" onClick={() => {
                        setOuvert(true)
                        setBilan(null)
                    }}>
                    📍 Dire où j’en suis (TD, exos ou cours), quand je veux
                </button>
            </>
        )
    return (
        <div className="av-cours-ajout">
            <label className="av-cours-champ">
                <span>Matière</span>
                <input list="av-matieres" value={matiere} onChange={(e) => choisir(e.target.value)} placeholder="ex. Régulation" />
                <datalist id="av-matieres">
                    {noms.map((n) => (
                        <option key={n} value={n} />
                    ))}
                </datalist>
            </label>
            <div className="av-position">
                <span>📝 TD</span>
                <Compteur valeur={td} min={1} max={30} vide="—" onChange={setTd} />
                <span>jusqu’à l’ex.</span>
                <Compteur valeur={jusqua} min={0} max={30} vide="—" onChange={setJusqua} />
                <span>sur</span>
                <Compteur valeur={total} min={1} max={30} vide="?" onChange={setTotal} />
            </div>
            <ChampCours valeur={texte} onChange={setTexte} />
            <p className="muted av-aide">Remplis ce que tu sais : le TD, le cours, ou les deux. Tu peux aussi le dire à l’assistant ✨ (« en stats j’ai fini l’exo 4 du TD 3 »).</p>
            <div className="av-boutons">
                <button type="button" className="btn-secondary" onClick={() => setOuvert(false)}>
                    Annuler
                </button>
                <button
                    type="button"
                    className="btn-primary"
                    disabled={!matiere.trim() || (!td && !texte.trim())}
                    onClick={() => {
                        setBilan(noterAvancementDit({ matiere: matiere.trim(), td, jusqua, total, cours: texte.trim() || undefined }))
                        setTexte('')
                        setTd(undefined)
                        setJusqua(undefined)
                        setTotal(undefined)
                        setOuvert(false)
                    }}
                >
                    Enregistrer
                </button>
            </div>
        </div>
    )
}

export function SuiviTD() {
    const a = useAvancement()
    const cours = useCours(1, 90)
    const matieres = Object.entries(a.matieres)
    const aFinir = matieres.reduce((n, [, s]) => n + exosRestants(s).length, 0)
    const aRevoir = matieres.reduce((n, [, s]) => n + exosARevoir(s).length, 0)
    return (
        <Repliable
            cle="agenda.td"
            className="card av-suivi"
            titre="📈 Avancement des TD"
            resume={matieres.length ? [aFinir ? `${aFinir} à finir` : '', aRevoir ? `${aRevoir} à revoir` : ''].filter(Boolean).join(' · ') || '✅ à jour' : undefined}
        >
            {matieres.length === 0 ? (
                <p className="muted">
                    Après chaque TD, l’app te demandera jusqu’à quel exo tu es arrivé. Tu peux aussi le dire quand tu veux, ici, à l’assistant ✨ ou dans l’onglet Cours. Ton avancement s’affichera ici, avec les exos à finir, ceux à revoir, et le programme probable de chaque DS.
                </p>
            ) : (
                <>
                    <p className="muted av-legende">
                        <span className="av-exo afaire">1</span> pas fait · <span className="av-exo fait">✏️</span> fait · <span className="av-exo compris">💡</span> compris ·{' '}
                        <span className="av-exo revoir">🔁</span> à revoir · ⭐ important. Touche un exo pour le changer.
                    </p>
                    {matieres.map(([cle, s]) => (
                        <Matiere key={cle} cle={cle} s={s} cours={cours} />
                    ))}
                </>
            )}
            <NoterCoursLibre cours={cours} />
        </Repliable>
    )
}
