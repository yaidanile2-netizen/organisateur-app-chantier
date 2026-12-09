import { TYPES, changementsDu, coursSaute, effetsTexte, stockJours } from './jours'
import { BoutonRepli } from './Repliable'
import { useRepli } from './repli'
import { Fragment, useEffect, useMemo, useState } from 'react'
import {
    creerTache,
    categoriesEnCache,
    coursEnCache,
    getCategories,
    getCoursEntre,
    getTachesEntre,
    modifierTache,
    supprimerTache,
    tachesEnCache,
    type Categorie,
    type Cours,
    type ModificationTache,
    type NouvelleTache,
    type Tache,
} from './api'
import EventDetail, { type Item } from './EventDetail'
import { duree } from './temps'
import { LEGENDE, natureDe, nomModule, typeDe } from './coursType'
import { MARQUEUR_ETUDE } from './etudes'
import { seanceParCode } from './programme'
import { MARQUEUR, codeDeTache, debutDeSemaine } from './sport'
import TaskForm from './TaskForm'

const heureFormat = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' })
const dateLabelFormat = new Intl.DateTimeFormat('fr-FR', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
})

const JOURS = ['L', 'M', 'M', 'J', 'V', 'S', 'D']
const heureCourte = (d: Date) => `${d.getHours()}h${d.getMinutes() ? String(d.getMinutes()).padStart(2, '0') : ''}`

function memeJour(a: Date, b: Date): boolean {
    return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

// Couleur et emoji d'un événement dans la bande de la semaine.
function visuel(it: Item): { couleur: string; emoji: string } {
    if (it.type === 'cours') {
        const t = typeDe(it.data)
        // Une SAE en « travail en autonomie » s'affiche SAE dans la semaine (plus parlant que AUTO).
        return { couleur: t.couleur, emoji: t.cle === 'autonomie' && natureDe(it.data)?.cle === 'sae' ? 'SAE' : t.court }
    }
    const code = it.data.description?.includes(MARQUEUR) ? codeDeTache(it.data) : null
    if (code) {
        const s = seanceParCode(code)
        return { couleur: s.couleur, emoji: s.emoji }
    }
    if (it.data.description?.includes(MARQUEUR_ETUDE)) return { couleur: '#6366f1', emoji: '📖' }
    return { couleur: it.data.categorie_couleur || '#4f46e5', emoji: '📌' }
}

// ---------- Bande de la semaine à l'échelle des heures (08/12/2026) ----------
// Chaque événement occupe la hauteur de sa durée : une journée de cours de 8h à 18h se voit jusqu'à 18h,
// même avec seulement deux cours (demande de Daniel : il avait l'impression de finir à midi).
const PX_HEURE = 22
const heureDe = (d: Date) => d.getHours() + d.getMinutes() / 60
const finDe = (it: Item): Date | null => it.fin ?? (it.debut ? new Date(it.debut.getTime() + 30 * 60000) : null)

/** Les heures à afficher pour la semaine : au moins 8h–18h, élargies aux événements. */
function bornesSemaine(items: Item[]): [number, number] {
    let min = 8
    let max = 18
    for (const it of items) {
        const f = finDe(it)
        if (!it.debut || !f) continue
        min = Math.min(min, Math.floor(heureDe(it.debut)))
        max = Math.max(max, memeJour(it.debut, f) ? Math.ceil(heureDe(f)) : 24)
    }
    return [Math.max(0, min), Math.min(24, max)]
}

/** Côte à côte quand deux événements se chevauchent : couloir de chacun et nombre de couloirs. */
function couloirs(items: Item[]): Map<Item, { n: number; sur: number }> {
    const res = new Map<Item, { n: number; sur: number }>()
    const fins: number[] = []
    const groupe: Item[] = []
    let finGroupe = 0
    const fermer = () => {
        const sur = Math.max(1, fins.length)
        for (const g of groupe) res.set(g, { n: res.get(g)!.n, sur })
        groupe.length = 0
        fins.length = 0
    }
    for (const it of items.filter((i) => i.debut).sort((a, b) => a.debut!.getTime() - b.debut!.getTime())) {
        const d = it.debut!.getTime()
        const f = finDe(it)!.getTime()
        if (groupe.length && d >= finGroupe) fermer()
        let n = fins.findIndex((x) => x <= d)
        if (n < 0) n = fins.length
        fins[n] = f
        res.set(it, { n, sur: 1 })
        groupe.push(it)
        finGroupe = Math.max(groupe.length > 1 ? finGroupe : 0, f)
    }
    fermer()
    return res
}

/** Résumé d'une journée de cours : de quelle heure à quelle heure, et les vraies pauses. */
function journeeDeCours(items: Item[]): { debut: Date; fin: Date; pauses: { de: Date; a: Date }[] } | null {
    const cours = items.filter((i) => i.type === 'cours' && !coursSaute(i.data)).sort((a, b) => a.debut!.getTime() - b.debut!.getTime())
    if (!cours.length) return null
    const pauses: { de: Date; a: Date }[] = []
    let fin = cours[0].fin!
    for (const c of cours.slice(1)) {
        if (c.debut!.getTime() - fin.getTime() >= 45 * 60000) pauses.push({ de: fin, a: c.debut! })
        if (c.fin! > fin) fin = c.fin!
    }
    return { debut: cours[0].debut!, fin, pauses }
}

/** Lundi 0h et dimanche 23h59 de la semaine d'un jour (la période chargée par le calendrier). */
function bornesDe(jour: Date): [Date, Date] {
    const lundi = debutDeSemaine(jour)
    const dimanche = new Date(lundi)
    dimanche.setDate(lundi.getDate() + 6)
    dimanche.setHours(23, 59, 59, 999)
    return [lundi, dimanche]
}

function estAujourdhui(date: Date): boolean {
    const auj = new Date()
    return (
        date.getFullYear() === auj.getFullYear() &&
        date.getMonth() === auj.getMonth() &&
        date.getDate() === auj.getDate()
    )
}

export default function DayView({ rafraichir = 0, onVoirSeance }: { rafraichir?: number; onVoirSeance?: () => void }) {
    const [date, setDate] = useState(() => new Date())
    // Dernière version connue de la semaine, affichée tout de suite ; le réseau la met à jour ensuite.
    const [taches, setTaches] = useState<Tache[]>(() => tachesEnCache(...bornesDe(new Date())) ?? [])
    const [cours, setCours] = useState<Cours[]>(() => coursEnCache(...bornesDe(new Date())) ?? [])
    const [categories, setCategories] = useState<Categorie[]>(() => categoriesEnCache() ?? [])
    const [chargement, setChargement] = useState(() => !(tachesEnCache(...bornesDe(new Date())) && coursEnCache(...bornesDe(new Date()))))
    const [maj, setMaj] = useState(false)
    // Ligne « maintenant » sur la colonne d'aujourd'hui, remise à jour chaque minute.
    const [mnt, setMnt] = useState(() => new Date())
    useEffect(() => {
        const id = window.setInterval(() => setMnt(new Date()), 60000)
        return () => window.clearInterval(id)
    }, [])
    const [erreur, setErreur] = useState<string | null>(null)
    // Changements de programme (bandeau du jour, cours barrés) : on se remet à jour quand ils changent.
    const [, setVersionJours] = useState(0)
    useEffect(() => stockJours.abonner(() => setVersionJours((v) => v + 1)), [])
    const [formOuvert, setFormOuvert] = useState(false)
    const [tacheEnEdition, setTacheEnEdition] = useState<Tache | null>(null)
    const [detail, setDetail] = useState<{ item: Item; maintenant: number } | null>(null)
    const [ouvert, basculer] = useRepli('agenda.jour')

    // On charge toute la semaine du jour affiché : la bande « semaine » et la liste du jour s'en servent.
    const cleSemaine = debutDeSemaine(date).toDateString()
    const lundi = useMemo(() => new Date(cleSemaine), [cleSemaine])

    async function recharger() {
        setErreur(null)
        const [, dimanche] = bornesDe(lundi)
        const tc = tachesEnCache(lundi, dimanche)
        const cc = coursEnCache(lundi, dimanche)
        const enCache = !!(tc && cc)
        if (enCache) {
            setTaches(tc)
            setCours(cc)
        }
        setChargement(!enCache)
        setMaj(true)
        try {
            const [t, c, cat] = await Promise.all([getTachesEntre(lundi, dimanche), getCoursEntre(lundi, dimanche), getCategories()])
            setTaches(t)
            setCours(c)
            setCategories(cat)
        } catch (err) {
            // Avec la dernière version affichée, on le dit discrètement au lieu de tout cacher.
            setErreur(enCache ? 'hors-ligne' : err instanceof Error ? err.message : 'Erreur de chargement.')
        } finally {
            setChargement(false)
            setMaj(false)
        }
    }

    useEffect(() => {
        recharger()
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [lundi, rafraichir])

    function changerJour(delta: number) {
        setDate((d) => {
            const nouvelle = new Date(d)
            nouvelle.setDate(nouvelle.getDate() + delta)
            return nouvelle
        })
    }

    const toutes: Item[] = [
        ...taches.map(
            (t): Item => ({
                type: 'tache',
                data: t,
                debut: t.date_debut ? new Date(t.date_debut) : null,
                fin: t.date_fin ? new Date(t.date_fin) : null,
            })
        ),
        ...cours.map(
            (c): Item => ({ type: 'cours', data: c, debut: new Date(c.date_debut), fin: new Date(c.date_fin) })
        ),
    ].sort((a, b) => {
        const ta = a.debut ? a.debut.getTime() : Infinity
        const tb = b.debut ? b.debut.getTime() : Infinity
        return ta - tb
    })
    const itemsDe = (jour: Date) => toutes.filter((i) => i.debut && memeJour(i.debut, jour))
    const items = itemsDe(date)
    const semaine = Array.from({ length: 7 }, (_, i) => {
        const jour = new Date(lundi)
        jour.setDate(lundi.getDate() + i)
        return { jour, items: itemsDe(jour) }
    })

    const [hMin, hMax] = bornesSemaine(toutes.filter((i) => i.debut && semaine.some((j) => memeJour(i.debut!, j.jour))))
    const hauteur = (hMax - hMin) * PX_HEURE
    const graduations = Array.from({ length: Math.floor((hMax - hMin) / 2) + 1 }, (_, i) => hMin + i * 2).filter((h) => h <= hMax)
    const journee = journeeDeCours(items)

    function ouvrirDetail(item: Item) {
        setDetail({ item, maintenant: Date.now() })
    }

    async function handleEnregistrer(data: NouvelleTache | ModificationTache) {
        if ('id' in data) {
            await modifierTache(data as ModificationTache)
        } else {
            await creerTache(data as NouvelleTache)
        }
        setFormOuvert(false)
        setTacheEnEdition(null)
        await recharger()
    }

    async function handleSupprimer(id: string) {
        await supprimerTache(id)
        setFormOuvert(false)
        setTacheEnEdition(null)
        await recharger()
    }

    function ouvrirCreation() {
        setTacheEnEdition(null)
        setFormOuvert(true)
    }

    function ouvrirEdition(t: Tache) {
        setDetail(null)
        setTacheEnEdition(t)
        setFormOuvert(true)
    }

    async function basculerFait(t: Tache) {
        setDetail(null)
        await modifierTache({ id: t.id, statut: t.statut === 'fait' ? 'a_faire' : 'fait' })
        await recharger()
    }

    return (
        <section className={`card day-view repliable${ouvert ? '' : ' replie'}`}>
            <div className="day-view-header">
                <button className="btn-icon" onClick={() => changerJour(-1)} aria-label="Jour précédent">
                    ‹
                </button>
                <div className="day-view-title">
                    <h2>
                        <BoutonRepli ouvert={ouvert} onClick={() => basculer()}>
                            {capitalize(dateLabelFormat.format(date))}
                        </BoutonRepli>
                    </h2>
                    {!ouvert && !chargement && (
                        <span className="repli-resume">
                            {items.length === 0 ? 'Rien de prévu' : `${items.length} élément${items.length > 1 ? 's' : ''}`}
                        </span>
                    )}
                    {maj && !chargement && (
                        <span className="day-maj-tourne" role="status" aria-label="Mise à jour du calendrier">
                            ↻ mise à jour…
                        </span>
                    )}
                    {!estAujourdhui(date) && (
                        <button className="btn-link" onClick={() => setDate(new Date())}>
                            Revenir à aujourd'hui
                        </button>
                    )}
                </div>
                <button className="btn-icon" onClick={() => changerJour(1)} aria-label="Jour suivant">
                    ›
                </button>
            </div>

            {ouvert && (
                <>
            <div className="sem sem2" role="list" aria-label="Semaine">
                <div className="sem-heures" aria-hidden="true">
                    <div className="sem-tete-vide" />
                    <div className="sem-corps" style={{ height: hauteur }}>
                        {graduations.map((h) => (
                            <span key={h} style={{ top: (h - hMin) * PX_HEURE }}>
                                {h}h
                            </span>
                        ))}
                    </div>
                </div>
                {semaine.map(({ jour, items: duJour }) => {
                    const choisi = memeJour(jour, date)
                    const places = couloirs(duJour)
                    const jc = journeeDeCours(duJour)
                    return (
                        <div key={jour.toDateString()} className={`sem-jour ${choisi ? 'choisi' : ''} ${estAujourdhui(jour) ? 'auj' : ''}`} role="listitem">
                            <button className="sem-tete" onClick={() => setDate(new Date(jour))} aria-label={`${dateLabelFormat.format(jour)}${jc ? `, cours de ${heureCourte(jc.debut)} à ${heureCourte(jc.fin)}` : ''}`}>
                                <span>{JOURS[(jour.getDay() + 6) % 7]}</span>
                                <b>{jour.getDate()}</b>
                            </button>
                            <div className="sem-corps" style={{ height: hauteur }} onClick={() => setDate(new Date(jour))}>
                                {graduations.map((h) => (
                                    <i key={h} className="sem-ligne" style={{ top: (h - hMin) * PX_HEURE }} />
                                ))}
                                {estAujourdhui(jour) && heureDe(mnt) >= hMin && heureDe(mnt) <= hMax && (
                                    <i className="sem-maintenant" style={{ top: (heureDe(mnt) - hMin) * PX_HEURE }} title={`Il est ${heureCourte(mnt)}`} />
                                )}
                                {jc && <i className="sem-journee" style={{ top: (heureDe(jc.debut) - hMin) * PX_HEURE, height: (heureDe(jc.fin) - heureDe(jc.debut)) * PX_HEURE }} title={`Cours de ${heureCourte(jc.debut)} à ${heureCourte(jc.fin)}`} />}
                                {duJour.map((it) => {
                                    const v = visuel(it)
                                    const f = finDe(it)!
                                    const debutH = Math.max(hMin, heureDe(it.debut!))
                                    const finH = memeJour(it.debut!, f) ? Math.min(hMax, heureDe(f)) : hMax
                                    const haut = Math.max(14, (finH - debutH) * PX_HEURE - 1)
                                    const pl = places.get(it) ?? { n: 0, sur: 1 }
                                    return (
                                        <button
                                            key={`${it.type}-${it.data.id}`}
                                            className={`sem-ev ${it.type === 'tache' && it.data.statut === 'fait' ? 'fait' : ''}${it.type === 'cours' && coursSaute(it.data) ? ' saute' : ''}`}
                                            style={
                                                {
                                                    '--ev': v.couleur,
                                                    top: (debutH - hMin) * PX_HEURE,
                                                    height: haut,
                                                    left: `calc(${(pl.n / pl.sur) * 100}% + 1px)`,
                                                    width: `calc(${100 / pl.sur}% - 2px)`,
                                                } as React.CSSProperties
                                            }
                                            onClick={(e) => {
                                                e.stopPropagation()
                                                setDate(new Date(jour))
                                                ouvrirDetail(it)
                                            }}
                                            title={`${heureCourte(it.debut!)}–${heureCourte(f)} · ${it.type === 'cours' ? nomModule(it.data.titre) : it.data.titre}`}
                                        >
                                            {haut >= 16 && <span className={it.type === 'cours' ? 'sem-type' : 'sem-emoji'}>{v.emoji}</span>}
                                            {haut >= 34 && pl.sur === 1 && <small>{heureCourte(it.debut!)}</small>}
                                        </button>
                                    )
                                })}
                            </div>
                            {jc ? (
                                <small className="sem-fin" title={`Fin des cours à ${heureCourte(jc.fin)}`}>
                                    {heureCourte(jc.fin)}
                                </small>
                            ) : (
                                <small className="sem-fin vide" aria-hidden="true">·</small>
                            )}
                        </div>
                    )
                })}
            </div>

            <div className="legende-types" aria-label="Légende des cours">
                {LEGENDE.map((t) => (
                    <span key={t.cle} style={{ '--t': t.couleur } as React.CSSProperties}>
                        {t.libelle}
                    </span>
                ))}
                <span className="legende-nature">
                    <span className="nature-badge" style={{ '--t': '#f59e0b' } as React.CSSProperties}>SAE</span>projet ·{' '}
                    <span className="nature-badge" style={{ '--t': '#64748b' } as React.CSSProperties}>RESS</span>matière
                </span>
            </div>

            {changementsDu(date).map((c) => (
                <p key={c.id} className="chg-bandeau">
                    {TYPES[c.type].emoji} {TYPES[c.type].court[0].toUpperCase() + TYPES[c.type].court.slice(1)}
                    {effetsTexte(c).length ? ` : ${effetsTexte(c).join(', ')}` : ''}
                    {c.note ? ` · ${c.note}` : ''}
                </p>
            ))}

            {chargement && <p className="muted">Chargement…</p>}
            {erreur === 'hors-ligne' ? (
                <p className="day-maj">📴 Pas de réseau : voici la dernière version connue.</p>
            ) : (
                erreur && <p className="form-error">{erreur}</p>
            )}

            {!chargement && (!erreur || erreur === 'hors-ligne') && items.length === 0 && (
                <p className="muted">Rien de prévu ce jour-là.</p>
            )}

            {!chargement && (!erreur || erreur === 'hors-ligne') && journee && (
                <p className="day-journee">
                    🎓 Cours de <b>{heureCourte(journee.debut)}</b> à <b>{heureCourte(journee.fin)}</b>
                    {journee.pauses.length > 0 && ` · pause ${journee.pauses.map((p) => `${heureCourte(p.de)}–${heureCourte(p.a)}`).join(', ')}`}
                </p>
            )}

            {!chargement && (!erreur || erreur === 'hors-ligne') && items.length > 0 && (
                <ul className="day-list">
                    {items.map((item, i) => (
                        <Fragment key={`${item.type}-${item.data.id}`}>
                        {(() => {
                            // Un trou d'au moins 45 min avant cet élément : on l'affiche (« pause de 4 h »).
                            if (!item.debut || i === 0) return null
                            const finAvant = Math.max(...items.slice(0, i).map((x) => finDe(x)?.getTime() ?? 0))
                            const trou = item.debut.getTime() - finAvant
                            if (finAvant <= 0 || trou < 45 * 60000) return null
                            return (
                                <li className="day-trou" aria-label={`Rien de ${heureFormat.format(new Date(finAvant))} à ${heureFormat.format(item.debut)}`}>
                                    <span>
                                        ⏸ {duree(trou / 60000)} sans rien · {heureCourte(new Date(finAvant))}–{heureCourte(item.debut)}
                                    </span>
                                </li>
                            )
                        })()}
                        <li
                            className={`day-item ${item.type === 'cours' ? 'day-item-cours' : ''}${item.type === 'cours' && coursSaute(item.data) ? ' ev-saute' : ''}`}
                            title={item.type === 'cours' && coursSaute(item.data) ? 'Tu as noté que ce cours n’a pas lieu (ou que tu n’y vas pas)' : undefined}
                            style={
                                item.type === 'cours'
                                    ? ({ '--chip-color': typeDe(item.data).couleur } as React.CSSProperties)
                                    : item.data.categorie_couleur
                                      ? ({ '--chip-color': item.data.categorie_couleur } as React.CSSProperties)
                                      : undefined
                            }
                            onClick={() => ouvrirDetail(item)}
                        >
                            <span className="day-item-heure">
                                <b>{item.debut ? heureFormat.format(item.debut) : '—'}</b>
                                {item.fin && <small>{heureFormat.format(item.fin)}</small>}
                            </span>
                            <span className="day-item-barre" />
                            <span className="day-item-corps">
                                <span className="day-item-titre">
                                    {item.type === 'cours' && (
                                        <span className="type-badge" style={{ '--t': typeDe(item.data).couleur } as React.CSSProperties}>
                                            {typeDe(item.data).court}
                                        </span>
                                    )}
                                    {item.type === 'cours' && natureDe(item.data) && (
                                        <span className="nature-badge" style={{ '--t': natureDe(item.data)!.couleur } as React.CSSProperties} title={natureDe(item.data)!.libelle}>
                                            {natureDe(item.data)!.court}
                                        </span>
                                    )}
                                    {item.type === 'cours' ? nomModule(item.data.titre) : item.data.titre}
                                </span>
                                {item.type === 'tache' && item.data.categorie_nom && (
                                    <span className="day-item-categorie">{item.data.categorie_nom}</span>
                                )}
                                {item.type === 'cours' && (
                                    <span className="day-item-categorie">
                                        {[item.data.lieu && `📍 ${item.data.lieu}`, duree((item.fin.getTime() - item.debut.getTime()) / 60000)]
                                            .filter(Boolean)
                                            .join(' · ')}
                                    </span>
                                )}
                                {item.type === 'tache' && item.data.statut === 'fait' && (
                                    <span className="day-item-fait">✓ fait</span>
                                )}
                            </span>
                            <span className="day-item-chevron" aria-hidden>
                                ›
                            </span>
                        </li>
                        </Fragment>
                    ))}
                </ul>
            )}

            <button className="btn-primary" onClick={ouvrirCreation}>
                + Ajouter une tâche
            </button>
                </>
            )}

            {detail && (
                <EventDetail
                    item={detail.item}
                    jour={detail.item.debut ? itemsDe(detail.item.debut) : items}
                    maintenant={detail.maintenant}
                    onFermer={() => setDetail(null)}
                    onModifier={ouvrirEdition}
                    onBasculerFait={basculerFait}
                    onVoirSeance={
                        onVoirSeance
                            ? () => {
                                  setDetail(null)
                                  onVoirSeance()
                              }
                            : undefined
                    }
                />
            )}

            {formOuvert && (
                <TaskForm
                    categories={categories}
                    tacheExistante={tacheEnEdition}
                    dateParDefaut={date}
                    onFermer={() => {
                        setFormOuvert(false)
                        setTacheEnEdition(null)
                    }}
                    onEnregistrer={handleEnregistrer}
                    onSupprimer={handleSupprimer}
                />
            )}
        </section>
    )
}

function capitalize(s: string): string {
    return s.charAt(0).toUpperCase() + s.slice(1)
}
