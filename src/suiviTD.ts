// Avancement des TD : après chaque TD, Daniel note jusqu'à quel exo il est arrivé (et ce qu'il a compris).
// Ça sert à : 1) finir les exos restants avant le TD suivant (révision « Préparer le TD »),
// 2) prévoir jusqu'où la classe sera arrivée au DS, 3) refaire en priorité les exos « à revoir » avant le DS.
// Synchronisé entre appareils via le webhook /revisions (clé « prog:avancement-td », table cours_donnees).
import type { Cours } from './api'
import { cleDuType, nomModule } from './coursType'

/** fait = fait en classe (ou à la maison) · compris = fait et bien compris · revoir = pas bien compris */
export type EtatExo = 'fait' | 'compris' | 'revoir'
/** importants : exos que Daniel signale comme importants (à refaire en priorité avant le DS). */
export type InfoTD = { total?: number; exos: Record<string, EtatExo>; importants?: Record<string, true> }

export const ETATS_EXO: Record<EtatExo, { icone: string; libelle: string }> = {
    fait: { icone: '✏️', libelle: 'fait' },
    compris: { icone: '💡', libelle: 'compris' },
    revoir: { icone: '🔁', libelle: 'à revoir' },
}
export type SeanceTD = { cle: string; date: string; td: number; jusqua: number }
/** Avancement du cours écrit en texte libre (« on a fait le cours jusqu'à la partie 3.3.2 »), résumé par l'IA. */
export type NoteCours = { id: string; cle?: string; date: string; texte: string; partie?: string; resume?: string }
/** Ce que le prof a annoncé pour une évaluation (19/11/2026) : jusqu'où réviser, quels TD, quels chapitres. */
export type ProgrammeEval = { id: string; date: string; evaluation: string; quand?: string; jusqua?: string; tdMax?: number; chapitres?: string; texte: string }
export type SuiviMatiere = { nom: string; tds: Record<string, InfoTD>; seances: SeanceTD[]; cours?: NoteCours[]; programmes?: ProgrammeEval[] }
export type Avancement = { v: 1; updatedAt: number; matieres: Record<string, SuiviMatiere>; ignores: string[] }

const CLE_LOCALE = 'td.avancement'
const CLE_EN_LIGNE = 'prog:avancement-td'
const API = 'https://n8n-production-bdf5.up.railway.app/webhook/revisions'
const JOUR = 24 * 3600 * 1000
/** Nombre d'exos supposé pour un TD dont on ne connaît pas encore le total. */
const EXOS_PAR_DEFAUT = 5

const vide = (): Avancement => ({ v: 1, updatedAt: 0, matieres: {}, ignores: [] })

export const cleMatiere = (nom: string) =>
    nom
        .normalize('NFD')
        .replace(/[̀-ͯ]/g, '')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-+|-+$/g, '')

/** Matières sans exercices de TD (langues, communication). */
export const sansExos = (matiere: string) => /anglais|communication|ppp/i.test(matiere)

// ---------- Lecture / écriture ----------

let cache: Avancement | null = null
const abonnes = new Set<() => void>()

export function lireAvancement(): Avancement {
    if (cache) return cache
    try {
        const brut = localStorage.getItem(CLE_LOCALE)
        cache = brut ? { ...vide(), ...(JSON.parse(brut) as Avancement) } : vide()
    } catch {
        cache = vide()
    }
    return cache
}

function enregistrerLocal(a: Avancement) {
    cache = a
    try {
        localStorage.setItem(CLE_LOCALE, JSON.stringify(a))
    } catch {
        // stockage indisponible
    }
    abonnes.forEach((f) => f())
}

let minuteur: number | undefined
function envoyer(a: Avancement) {
    window.clearTimeout(minuteur)
    minuteur = window.setTimeout(() => {
        fetch(API, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action: 'ecrire', cle: CLE_EN_LIGNE, data: a }) }).catch(() => {
            // hors ligne : ce sera renvoyé à la prochaine synchro (la version locale est plus récente)
        })
    }, 600)
}

export function modifierAvancement(f: (a: Avancement) => Avancement): void {
    const a = { ...f(structuredClone(lireAvancement())), updatedAt: Date.now() }
    enregistrerLocal(a)
    envoyer(a)
}

export function abonnerAvancement(f: () => void): () => void {
    abonnes.add(f)
    return () => {
        abonnes.delete(f)
    }
}

let synchroEnCours: Promise<void> | null = null
/** Récupère la version en ligne (la plus récente gagne), ou envoie la version locale si elle est plus récente. */
export function synchroniserAvancement(): Promise<void> {
    synchroEnCours ??= fetch(API, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action: 'etat' }) })
        .then((r) => (r.ok ? r.json() : null))
        .then((d: { elements?: { cle: string; data: Avancement }[] } | null) => {
            const enLigne = d?.elements?.find((e) => e.cle === CLE_EN_LIGNE)?.data
            const local = lireAvancement()
            if (enLigne && (enLigne.updatedAt || 0) > (local.updatedAt || 0)) enregistrerLocal({ ...vide(), ...enLigne })
            else if (local.updatedAt && (!enLigne || local.updatedAt > (enLigne.updatedAt || 0))) envoyer(local)
        })
        .catch(() => {})
        .finally(() => {
            synchroEnCours = null
        })
    return synchroEnCours
}

// ---------- Position, exos restants et à revoir ----------

export type Position = { td: number; jusqua: number; total?: number }

/** Dernière position notée (TD et dernier exo fini). */
export function positionDe(s: SuiviMatiere | undefined): Position | null {
    if (!s || s.seances.length === 0) return null
    const der = [...s.seances].sort((a, b) => a.date.localeCompare(b.date)).at(-1)!
    return { td: der.td, jusqua: der.jusqua, total: s.tds[der.td]?.total }
}

/** Le TD et l'exo à proposer pour la prochaine séance. */
export function suggestion(s: SuiviMatiere | undefined): { td: number; depuis: number } {
    const p = positionDe(s)
    if (!p) return { td: 1, depuis: 0 }
    if (p.total && p.jusqua >= p.total) return { td: p.td + 1, depuis: 0 }
    return { td: p.td, depuis: p.jusqua }
}

const nomExo = (td: number, exo: number) => `TD ${td} ex. ${exo}`

function regrouper(liste: [number, number][]): string {
    // [[2,4],[2,5],[3,1]] → « TD 2 ex. 4-5 · TD 3 ex. 1 »
    const parTd = new Map<number, number[]>()
    for (const [td, exo] of liste) parTd.set(td, [...(parTd.get(td) || []), exo])
    return [...parTd.entries()]
        .map(([td, exos]) => {
            const tri = [...new Set(exos)].sort((a, b) => a - b)
            const suite = tri.length > 1 && tri.every((x, i) => i === 0 || x === tri[i - 1] + 1)
            return `TD ${td} ex. ${suite ? `${tri[0]}-${tri.at(-1)}` : tri.join(', ')}`
        })
        .join(' · ')
}

/** Exos des TD déjà commencés qui ne sont pas encore faits (à finir avant le TD suivant). */
export function exosRestants(s: SuiviMatiere | undefined): [number, number][] {
    const p = positionDe(s)
    if (!s || !p) return []
    const res: [number, number][] = []
    for (let td = 1; td <= p.td; td++) {
        const info = s.tds[td]
        if (!info) continue
        const connus = Object.keys(info.exos).map(Number)
        const total = info.total ?? (td === p.td ? 0 : Math.max(0, ...connus))
        for (let e = 1; e <= total; e++) if (!info.exos[e]) res.push([td, e])
    }
    return res
}

export function exosARevoir(s: SuiviMatiere | undefined): [number, number][] {
    if (!s) return []
    const res: [number, number][] = []
    for (const [td, info] of Object.entries(s.tds)) for (const [e, etat] of Object.entries(info.exos)) if (etat === 'revoir') res.push([Number(td), Number(e)])
    return res.sort((a, b) => a[0] - b[0] || a[1] - b[1])
}

/** Exos signalés importants (⭐), dans l'ordre. */
export function exosImportants(s: SuiviMatiere | undefined): [number, number][] {
    if (!s) return []
    const res: [number, number][] = []
    for (const [td, info] of Object.entries(s.tds)) for (const e of Object.keys(info.importants ?? {})) res.push([Number(td), Number(e)])
    return res.sort((a, b) => a[0] - b[0] || a[1] - b[1])
}

export const texteExos = regrouper

// ---------- Noms de matières « proches » ----------
// Les noms n'ont pas besoin d'être exactement ceux de l'emploi du temps : « Régulation » ↔ « Régulation
// des installations », « Thermo » ↔ « Thermodynamique », « Réseaux hydro » ↔ « Réseaux hydro. & aéro. »,
// une faute ou un pluriel près, ou le même code de module (R3.08).

const MOTS_VIDES = new Set(['de', 'des', 'du', 'la', 'le', 'les', 'et', 'en', 'aux', 'au', 'un', 'une', 'pour', 'sur', 'dans', 'avec', 'cours', 'td', 'tp', 'ds', 'cm', 'semestre', 'module'])

const codesDe = (t: string) => [...t.matchAll(/\b([rs]\d)\s*[.,]?\s*(\d{2})\b/gi)].map((m) => (m[1] + m[2]).toLowerCase())
const motsDe = (t: string) => cleMatiere(t.replace(/\b[rs]\d\s*[.,]?\s*\d{2}\b/gi, ' ')).split('-').filter((w) => w.length >= 3 && !MOTS_VIDES.has(w) && !/^\d+$/.test(w))

function distance(a: string, b: string): number {
    const d = Array.from({ length: b.length + 1 }, (_, i) => i)
    for (let i = 1; i <= a.length; i++) {
        let prec = d[0]
        d[0] = i
        for (let j = 1; j <= b.length; j++) {
            const t = d[j]
            d[j] = Math.min(d[j] + 1, d[j - 1] + 1, prec + (a[i - 1] === b[j - 1] ? 0 : 1))
            prec = t
        }
    }
    return d[b.length]
}

function motsProches(a: string, b: string): boolean {
    if (a === b) return true
    let p = 0
    while (p < a.length && p < b.length && a[p] === b[p]) p++
    if (p >= 4 && p >= Math.min(a.length, b.length) - 1) return true // abréviation : « thermo », « clim », « maths »
    return Math.min(a.length, b.length) >= 5 && distance(a, b) <= (Math.min(a.length, b.length) >= 8 ? 2 : 1) // faute, pluriel
}

/** Ressemblance entre deux noms de matière, de 0 à 1 (1 = même code de module ou tous les mots retrouvés). */
export function similarite(x: string, y: string): number {
    const cx = codesDe(x)
    if (cx.length && codesDe(y).some((c) => cx.includes(c))) return 1
    const a = motsDe(x)
    const b = motsDe(y)
    if (!a.length || !b.length) return 0
    const [petit, grand] = a.length <= b.length ? [a, b] : [b, a]
    return petit.filter((w) => grand.some((v) => motsProches(w, v))).length / petit.length
}

/** Même matière ? (au moins les deux tiers des mots du nom le plus court retrouvés) */
export const memeMatiere = (x: string, y: string) => similarite(x, y) >= 0.66

export function trouverMatiere(a: Avancement, matiere: string): SuiviMatiere | undefined {
    const k = cleMatiere(matiere)
    if (a.matieres[k]) return a.matieres[k]
    let meilleur: SuiviMatiere | undefined
    let score = 0.66
    for (const m of Object.values(a.matieres)) {
        const sc = similarite(matiere, m.nom)
        if (sc >= score) {
            score = sc + 1e-9
            meilleur = m
        }
    }
    return meilleur
}

/** Prochain DS de la matière dans l'emploi du temps. */
export function prochainDS(cours: Cours[], s: SuiviMatiere, maintenant = new Date()): Date | null {
    const ds = cours
        .filter((c) => cleDuType(c.type) === 'ds' && new Date(c.date_debut) > maintenant && memeMatiere(nomModule(c.titre), s.nom))
        .map((c) => new Date(c.date_debut))
        .sort((x, y) => x.getTime() - y.getTime())
    return ds[0] ?? null
}

/** Pour l'onglet Cours : où la classe devrait en être au prochain DS de chaque matière. */
export function previsionsDS(cours: Cours[], maintenant = new Date()): Record<string, { td: number; exo: number; date: string }> {
    const res: Record<string, { td: number; exo: number; date: string }> = {}
    for (const [cle, s] of Object.entries(lireAvancement().matieres)) {
        const ds = prochainDS(cours, s, maintenant)
        const p = ds ? prevoirDS(s, ds, cours, maintenant) : null
        const an = programmeAnnonce(s, ds ?? undefined, maintenant)
        if (ds && an?.tdMax) res[cle] = { td: an.tdMax, exo: 0, date: ds.toISOString() }
        else if (ds && p) res[cle] = { td: p.td, exo: p.exo, date: ds.toISOString() }
    }
    return res
}

// ---------- Rythme et prévision pour le DS ----------

function totalTd(s: SuiviMatiere, td: number): number {
    const info = s.tds[td]
    if (info?.total) return info.total
    const connus = Object.values(s.tds).map((i) => i.total).filter((x): x is number => !!x)
    const moyenne = connus.length ? Math.round(connus.reduce((a, b) => a + b, 0) / connus.length) : EXOS_PAR_DEFAUT
    return Math.max(moyenne, ...Object.keys(info?.exos || {}).map(Number))
}

const indice = (s: SuiviMatiere, td: number, exo: number) => {
    let n = 0
    for (let t = 1; t < td; t++) n += totalTd(s, t)
    return n + exo
}

function depuisIndice(s: SuiviMatiere, n: number): { td: number; exo: number } {
    let td = 1
    while (n > totalTd(s, td) && td < 50) {
        n -= totalTd(s, td)
        td++
    }
    return { td, exo: Math.max(1, Math.round(n)) }
}

/** Exos faits par séance de TD (à partir de 2 séances notées). */
export function rythme(s: SuiviMatiere | undefined): number | null {
    if (!s) return null
    const seances = [...s.seances].sort((a, b) => a.date.localeCompare(b.date))
    if (seances.length < 2) return null
    const premier = seances[0]
    const dernier = seances.at(-1)!
    // Avant la 1re séance notée, on suppose qu'elle commençait au début de son TD.
    const debut = indice(s, premier.td, 0)
    const fin = indice(s, dernier.td, dernier.jusqua)
    return Math.max(0.5, (fin - debut) / seances.length)
}

export type Prevision = { td: number; exo: number; seances: number; rythme: number }

/** Où la classe devrait en être au DS, d'après le rythme et le nombre de TD d'ici là. */
export function prevoirDS(s: SuiviMatiere | undefined, dateDS: Date, cours: Cours[], maintenant = new Date()): Prevision | null {
    const r = rythme(s)
    const p = positionDe(s)
    if (!s || !r || !p) return null
    const seances = cours.filter((c) => {
        if (cleDuType(c.type) !== 'td') return false
        const d = new Date(c.date_debut)
        return d > maintenant && d < dateDS && memeMatiere(nomModule(c.titre), s.nom)
    }).length
    const fin = depuisIndice(s, indice(s, p.td, p.jusqua) + r * seances)
    return { ...fin, seances, rythme: Math.round(r * 10) / 10 }
}

// ---------- Questions après un TD ----------

export type Question = { cle: string; matiere: string; cleMat: string; fin: Date; coursIds: string[] }

/** TD terminés (7 derniers jours) sans réponse : seulement le plus récent de chaque matière. */
export function questionsEnAttente(cours: Cours[], a: Avancement, maintenant = new Date()): Question[] {
    const parSeance = new Map<string, Question>()
    for (const c of cours) {
        if (cleDuType(c.type) !== 'td') continue
        const fin = new Date(c.date_fin)
        if (fin > maintenant || maintenant.getTime() - fin.getTime() > 7 * JOUR) continue
        const matiere = nomModule(c.titre)
        if (sansExos(matiere)) continue
        const cleMat = cleMatiere(matiere)
        const cle = `${cleMat}|${fin.toISOString().slice(0, 10)}`
        const q = parSeance.get(cle)
        if (q) {
            q.coursIds.push(c.id)
            if (fin > q.fin) q.fin = fin
        } else parSeance.set(cle, { cle, matiere, cleMat, fin, coursIds: [c.id] })
    }
    const repondues = new Set([
        ...a.ignores,
        ...Object.values(a.matieres).flatMap((m) => [...m.seances.map((s) => s.cle), ...(m.cours ?? []).map((c) => c.cle).filter((c): c is string => !!c)]),
    ])
    const plusRecente = new Map<string, Question>()
    for (const q of parSeance.values()) {
        const derniere = [...(a.matieres[q.cleMat]?.seances.map((s) => s.date) ?? []), ...(a.matieres[q.cleMat]?.cours?.filter((c) => c.cle).map((c) => c.date) ?? [])].sort().at(-1)
        if (repondues.has(q.cle) || (derniere && derniere >= q.fin.toISOString())) continue
        const deja = plusRecente.get(q.cleMat)
        if (!deja || q.fin > deja.fin) plusRecente.set(q.cleMat, q)
    }
    return [...plusRecente.values()].sort((x, y) => y.fin.getTime() - x.fin.getTime())
}

/** etats / importants : pour les exos faits pendant la séance (après `depuis`). */
export type Reponse = { td: number; jusqua: number; total?: number; depuis: number; etats: Record<number, EtatExo>; importants: number[] }

export function repondre(q: Question, r: Reponse): void {
    modifierAvancement((a) => {
        const m: SuiviMatiere = a.matieres[q.cleMat] ?? { nom: q.matiere, tds: {}, seances: [] }
        const info: InfoTD = m.tds[r.td] ?? { exos: {} }
        if (r.total) info.total = r.total
        const importants = { ...info.importants }
        for (let e = 1; e <= r.jusqua; e++) {
            if (e > r.depuis) {
                info.exos[e] = r.etats[e] ?? 'fait'
                if (r.importants.includes(e)) importants[e] = true
                else delete importants[e]
            } else if (!info.exos[e]) info.exos[e] = 'fait'
        }
        info.importants = importants
        m.tds[r.td] = info
        m.seances = [...m.seances.filter((s) => s.cle !== q.cle), { cle: q.cle, date: q.fin.toISOString(), td: r.td, jusqua: r.jusqua }].slice(-60)
        a.matieres[q.cleMat] = m
        return a
    })
}

// ---------- Dire où j'en suis à tout moment (08/12/2026) ----------
// Sans attendre la question de fin de TD : depuis la carte Avancement, l'assistant ou l'onglet Cours.

export type PositionDite = { td: number; jusqua: number; total?: number; revoir?: number[]; importants?: number[]; compris?: number[] }

/** Note « TD n, jusqu'à l'exo k » pour une matière. `cle` : la matière exacte si on la connaît. Renvoie sa clé. */
export function noterPosition(matiere: string, p: PositionDite, cle?: string, date = new Date()): string {
    const td = Math.max(1, Math.min(40, Math.round(p.td)))
    const jusqua = Math.max(0, Math.min(40, Math.round(p.jusqua)))
    const cleMat = (cle && lireAvancement().matieres[cle] ? cle : undefined) ?? (trouverMatiereCle(lireAvancement(), matiere) || cleMatiere(matiere))
    modifierAvancement((a) => {
        const m: SuiviMatiere = a.matieres[cleMat] ?? { nom: matiere, tds: {}, seances: [] }
        const info: InfoTD = m.tds[td] ?? { exos: {} }
        if (p.total && p.total > 0) info.total = Math.min(40, Math.round(p.total))
        for (let e = 1; e <= jusqua; e++) if (!info.exos[e]) info.exos[e] = 'fait'
        for (const e of p.compris ?? []) if (e > 0 && e <= 40) info.exos[e] = 'compris'
        for (const e of p.revoir ?? []) if (e > 0 && e <= 40) info.exos[e] = 'revoir'
        if (p.importants?.length) info.importants = { ...info.importants, ...Object.fromEntries(p.importants.filter((e) => e > 0 && e <= 40).map((e) => [e, true as const])) }
        m.tds[td] = info
        // Les TD d'avant sont finis.
        for (const [k, autre] of Object.entries(m.tds)) {
            const n = Number(k)
            if (n < td && autre.total) for (let e = 1; e <= autre.total; e++) if (!autre.exos[e]) autre.exos[e] = 'fait'
        }
        const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 5)
        m.seances = [...m.seances, { cle: `dit|${id}`, date: date.toISOString(), td, jusqua }].slice(-60)
        a.matieres[cleMat] = m
        return a
    })
    return cleMat
}

/** Compare deux repères de cours (« 3.3.2 » > « 3.2 ») ; 0 si on ne sait pas. */
export function comparerParties(x: string, y: string): number {
    const a = x.split('.').map(Number)
    const b = y.split('.').map(Number)
    if (a.some(Number.isNaN) || b.some(Number.isNaN)) return 0
    for (let i = 0; i < Math.max(a.length, b.length); i++) if ((a[i] ?? 0) !== (b[i] ?? 0)) return (a[i] ?? 0) - (b[i] ?? 0)
    return 0
}

/** « 3.3.2 », « partie 4 », « chapitre 2 » : le repère le plus avancé cité dans le texte. */
export function partieDe(texte: string): string | undefined {
    const num = [...texte.matchAll(/\b(\d+(?:[.,]\d+){1,4})\b/g)].map((m) => m[1].replace(/,/g, '.'))
    if (num.length) return num.sort((a, b) => a.split('.').map(Number).reduce((r, x, i) => r || x - (b.split('.').map(Number)[i] ?? 0), 0)).at(-1)
    const m = texte.match(/\b(?:partie|chapitre|chap\.?|section|paragraphe|§)\s*([IVX\d]+[a-z]?)/i)
    return m ? m[1] : undefined
}

/** Note l'avancement du cours (texte libre). `q` : la question de fin de TD à laquelle ça répond, s'il y en a une. */
export function noterCours(matiere: string, texte: string, q?: Question, date = new Date(), cle?: string): string {
    const t = texte.trim()
    const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
    const cleMat = q?.cleMat ?? (cle && lireAvancement().matieres[cle] ? cle : undefined) ?? (trouverMatiereCle(lireAvancement(), matiere) || cleMatiere(matiere))
    modifierAvancement((a) => {
        const m: SuiviMatiere = a.matieres[cleMat] ?? { nom: q?.matiere ?? matiere, tds: {}, seances: [] }
        m.cours = [...(m.cours ?? []), { id, cle: q?.cle, date: (q?.fin ?? date).toISOString(), texte: t.slice(0, 600), partie: partieDe(t) }].slice(-40)
        a.matieres[cleMat] = m
        return a
    })
    return id
}

/** Ajoute le résumé fait par l'IA à une note de cours. */
export function resumerCours(id: string, resume: string): void {
    modifierAvancement((a) => {
        for (const m of Object.values(a.matieres)) {
            const c = m.cours?.find((x) => x.id === id)
            if (c) c.resume = resume.trim().slice(0, 500)
        }
        return a
    })
}

export function supprimerNoteCours(cleMat: string, id: string): void {
    modifierAvancement((a) => {
        const m = a.matieres[cleMat]
        if (m?.cours) m.cours = m.cours.filter((c) => c.id !== id)
        return a
    })
}

// ---------- Programme annoncé pour une évaluation ----------

const JOUR_MS = 24 * 3600 * 1000

/** « TD 4 », « jusqu'au TD 3 », « TD 1 à 5 » → le dernier TD au programme. */
export function tdMaxDe(texte: string): number | undefined {
    const n = [...texte.matchAll(/\bTD\s*(?:n°\s*)?(\d{1,2})(?:\s*(?:à|-|–|au)\s*(?:TD\s*)?(\d{1,2}))?/gi)].flatMap((m) => [Number(m[1]), m[2] ? Number(m[2]) : 0])
    return n.length ? Math.max(...n) || undefined : undefined
}

/** « jusqu'à retour sur investissement » → « retour sur investissement » (repère sans numéro). */
export function jusquaDe(texte: string): string | undefined {
    const m = texte.match(/jusqu['’ ]?\s*(?:à|a|au|aux)\s+(?:la |le |l['’]|les )?(?:(?:partie|chapitre|notion|cours)\s+(?:sur |de |du |des )?(?:la |le |l['’]|les )?)?(.{3,80}?)(?:\s*(?:\(|,|;|\.|!|\?| et | inclus| compris|$))/i)
    const t = m?.[1]?.trim()
    return t && !/^(td|tp)\b/i.test(t) ? t : undefined
}

/** Note le programme d'une évaluation. Renvoie la clé de la matière. */
export function noterProgramme(matiere: string, p: Omit<ProgrammeEval, 'id' | 'date'>): string {
    const cleMat = trouverMatiereCle(lireAvancement(), matiere) || cleMatiere(matiere)
    const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
    const texte = p.texte.trim().slice(0, 600)
    const prog: ProgrammeEval = {
        ...p,
        id,
        date: new Date().toISOString(),
        texte,
        jusqua: p.jusqua || partieDe(texte) || jusquaDe(texte),
        tdMax: p.tdMax || tdMaxDe(texte),
    }
    modifierAvancement((a) => {
        const m: SuiviMatiere = a.matieres[cleMat] ?? { nom: matiere, tds: {}, seances: [] }
        // Un nouveau programme pour la même évaluation remplace l'ancien.
        const autres = (m.programmes ?? []).filter((x) => !(x.evaluation.toLowerCase() === prog.evaluation.toLowerCase() && (x.quand ?? '') === (prog.quand ?? '')))
        m.programmes = [...autres, prog].slice(-10)
        a.matieres[cleMat] = m
        return a
    })
    return cleMat
}

export function supprimerProgramme(cleMat: string, id: string): void {
    modifierAvancement((a) => {
        const m = a.matieres[cleMat]
        if (m?.programmes) m.programmes = m.programmes.filter((x) => x.id !== id)
        return a
    })
}

/** Le programme annoncé encore valable (évaluation pas encore passée) ; proche de `dateEval` si elle est connue. */
export function programmeAnnonce(s: SuiviMatiere | undefined, dateEval?: Date, maintenant = new Date()): ProgrammeEval | undefined {
    const auj = maintenant.getTime() - JOUR_MS
    return (s?.programmes ?? [])
        .filter((p) => {
            if (p.quand) {
                const q = new Date(`${p.quand}T12:00:00`).getTime()
                if (q < auj) return false
                if (dateEval && Math.abs(q - dateEval.getTime()) > 4 * JOUR_MS) return false
                return true
            }
            return new Date(p.date).getTime() > maintenant.getTime() - 60 * JOUR_MS
        })
        .sort((x, y) => x.date.localeCompare(y.date))
        .at(-1)
}

export function texteProgramme(p: ProgrammeEval): string {
    const morceaux = [
        p.jusqua ? (/^[\d.]+$/.test(p.jusqua) ? `cours jusqu’à la partie ${p.jusqua}` : `cours jusqu’à « ${p.jusqua} »`) : '',
        p.tdMax ? `TD 1 à ${p.tdMax}` : '',
        p.chapitres ? p.chapitres : '',
    ].filter(Boolean)
    return morceaux.length ? morceaux.join(' · ') : p.texte.slice(0, 120)
}

/** La dernière note de cours d'une matière. */
export function dernierCours(s: SuiviMatiere | undefined): NoteCours | undefined {
    return (s?.cours ?? []).slice().sort((x, y) => x.date.localeCompare(y.date)).at(-1)
}

export function texteCours(c: NoteCours): string {
    const quand = new Date(c.date).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
    return `${c.partie ? `jusqu’à la partie ${c.partie}` : c.texte.slice(0, 80)} (vu le ${quand})`
}

function trouverMatiereCle(a: Avancement, matiere: string): string | undefined {
    const s = trouverMatiere(a, matiere)
    return s ? Object.entries(a.matieres).find(([, v]) => v === s)?.[0] : undefined
}

export function ignorer(q: Question): void {
    modifierAvancement((a) => ({ ...a, ignores: [...a.ignores, q.cle].slice(-80) }))
}

/** État d'un exo changé depuis le suivi (null = pas fait). */
export function definirExo(cleMat: string, td: number, exo: number, etat: EtatExo | null): void {
    modifierAvancement((a) => {
        const info = a.matieres[cleMat]?.tds[td]
        if (!info) return a
        if (etat) info.exos[exo] = etat
        else delete info.exos[exo]
        return a
    })
}

/** Exo important (⭐) ou non. */
export function basculerImportant(cleMat: string, td: number, exo: number): void {
    modifierAvancement((a) => {
        const info = a.matieres[cleMat]?.tds[td]
        if (!info) return a
        const imp = { ...info.importants }
        if (imp[exo]) delete imp[exo]
        else imp[exo] = true
        info.importants = imp
        return a
    })
}

export function changerTotal(cleMat: string, td: number, total: number | undefined): void {
    modifierAvancement((a) => {
        const m = a.matieres[cleMat]
        if (!m) return a
        m.tds[td] = { ...(m.tds[td] ?? { exos: {} }), total }
        return a
    })
}

// ---------- Pour les révisions planifiées (etudes.ts) ----------

/** Consignes « avancement » pour la préparation du TD de demain. */
export function consignesTD(matiere: string): string[] {
    const s = trouverMatiere(lireAvancement(), matiere)
    if (!s) return []
    const restants = exosRestants(s)
    const revoir = exosARevoir(s)
    const p = positionDe(s)
    const res: string[] = []
    if (restants.length) res.push(`Finis les exos pas terminés en TD : ${regrouper(restants.slice(0, 6))}`)
    if (revoir.length) res.push(`Refais un exo « à revoir » : ${nomExo(...revoir[0])}`)
    const importants = exosImportants(s).filter(([td, e]) => !revoir.some(([t2, e2]) => t2 === td && e2 === e))
    if (importants.length) res.push(`Relis un exo important ⭐ : ${nomExo(...importants[importants.length - 1])}`)
    if (p) res.push(`Tu en étais à : ${nomExo(p.td, p.jusqua)}${p.total ? ` (sur ${p.total})` : ''}`)
    const c = dernierCours(s)
    if (c) res.push(`Relis le cours vu : ${texteCours(c)}${c.resume ? ` — ${c.resume}` : ''}`)
    return res
}

/** Consignes « avancement » pour un DS (étape Réviser ou Appliquer). */
export function consignesDS(matiere: string, etape: number, prevision: Prevision | null, dateEval?: Date): string[] {
    const s = trouverMatiere(lireAvancement(), matiere)
    if (!s) return []
    const p = positionDe(s)
    const revoir = exosARevoir(s)
    const res: string[] = []
    const annonce = programmeAnnonce(s, dateEval)
    if (etape <= 1 && annonce) res.push(`🎯 Programme annoncé pour le ${annonce.evaluation} : ${texteProgramme(annonce)}${annonce.texte && texteProgramme(annonce) !== annonce.texte.slice(0, 120) ? ` (« ${annonce.texte.slice(0, 140)} »)` : ''}`)
    if (etape === 0 && !annonce?.tdMax && (prevision || p)) {
        const jusqua = prevision ? `TD ${prevision.td} ex. ${prevision.exo} (prévu)` : `TD ${p!.td} ex. ${p!.jusqua}`
        res.push(`Programme probable du DS : du TD 1 jusqu’au ${jusqua}`)
    }
    const importants = exosImportants(s)
    if (etape === 0 && importants.length) res.push(`Exos importants ⭐ signalés en TD : ${regrouper(importants.slice(0, 8))}`)
    const dc = dernierCours(s)
    if (etape === 0 && dc) {
        const plusLoin = annonce?.jusqua && (!dc.partie || comparerParties(annonce.jusqua, dc.partie) > 0)
        res.push(
            annonce?.jusqua
                ? plusLoin
                    ? `Cours vu en classe : ${texteCours(dc)}. Le programme va jusqu’à la partie ${annonce.jusqua} : lis aussi la suite dans le poly.`
                    : `Cours vu en classe : ${texteCours(dc)}. Révise jusqu’à ${/^[\d.]+$/.test(annonce.jusqua) ? `la partie ${annonce.jusqua}` : `« ${annonce.jusqua} »`} (inclus), pas plus loin.`
                : `Cours vu en classe : ${texteCours(dc)}${dc.resume ? ` — ${dc.resume}` : ''}. Ne révise que jusque-là (sauf si le prof a annoncé plus).`,
        )
    } else if (etape === 0 && annonce?.jusqua) res.push(`Révise le cours jusqu’à ${/^[\d.]+$/.test(annonce.jusqua) ? `la partie ${annonce.jusqua}` : `« ${annonce.jusqua} »`} (inclus), pas plus loin.`)
    // Cours à revoir et à laisser : calculés par l'onglet Cours d'après les TD (si la matière y a été ouverte).
    const cle = Object.entries(lireAvancement().matieres).find(([, m]) => m === s)?.[0]
    const plan = cle ? lireJSON<Record<string, PlanCours>>('cours.ds', {})[cle] : undefined
    if (plan && etape <= 1) {
        if (plan.prio.length) res.push(`Cours à revoir en priorité : ${plan.prio.slice(0, 5).join(', ')}`)
        if (etape === 0 && plan.voir.length) res.push(`Chapitres du DS : ${plan.voir.join(', ')}`)
        if (etape === 0 && plan.laisser.length) res.push(`Pas besoin pour ce DS (pas encore vu en TD) : ${plan.laisser.join(', ')}`)
    } else if (etape === 0) res.push(annonce ? 'Onglet Cours → DS : la liste des cours à revoir et de ceux à laisser, d’après ce programme' : 'Onglet Cours → DS : la liste des cours à revoir et de ceux à laisser, d’après tes TD')
    if (etape === 1 && revoir.length) res.push(`Commence par tes exos « à revoir » : ${regrouper(revoir.slice(0, 8))}`)
    if (etape === 1 && importants.length) res.push(`Puis refais les exos importants ⭐ : ${regrouper(importants.slice(0, 8))}`)
    return res
}

type PlanCours = { sujet: string; T: number; prio: string[]; voir: string[]; laisser: string[]; at: number }

function lireJSON<T>(cle: string, defaut: T): T {
    try {
        const brut = localStorage.getItem(cle)
        return brut ? (JSON.parse(brut) as T) : defaut
    } catch {
        return defaut
    }
}

/** Résumé pour l'assistant IA. */
export function resumeAvancement(): string {
    const a = lireAvancement()
    const lignes = Object.values(a.matieres).map((m) => {
        const p = positionDe(m)
        const restants = exosRestants(m)
        const revoir = exosARevoir(m)
        const importants = exosImportants(m)
        const dc = dernierCours(m)
        return `- ${m.nom} : ${p ? `${nomExo(p.td, p.jusqua)}${p.total ? `/${p.total}` : ''}` : 'aucun exo noté'}${restants.length ? ` · à finir : ${regrouper(restants)}` : ''}${revoir.length ? ` · à revoir : ${regrouper(revoir)}` : ''}${importants.length ? ` · importants : ${regrouper(importants)}` : ''}${dc ? ` · cours : ${texteCours(dc)}${dc.resume ? ` (${dc.resume})` : ''}` : ''}${(() => {
            const an = programmeAnnonce(m)
            return an ? ` · programme annoncé (${an.evaluation}${an.quand ? ` du ${an.quand}` : ''}) : ${texteProgramme(an)}` : ''
        })()}`
    })
    return lignes.length ? `Avancement des TD :\n${lignes.join('\n')}` : ''
}

// ---------- Maîtrise des TD, pondérée par importance (08/12/2026) ----------
// Demande de Daniel : les exos importants comptent plus que les détails. Un exo ⭐ pèse 3 ; sinon on prend le poids
// donné par le module de révision de la matière (moyenne de l'importance de ses notions : essentiel 3, normal 2,
// détail 1), écrit dans « td.importance » quand la matière est ouverte dans l'onglet Cours ; à défaut, 2.
const CLE_IMPORTANCE = 'td.importance'
const CREDIT: Record<EtatExo, number> = { compris: 1, fait: 0.6, revoir: 0.25 }

function lireImportance(): Record<string, Record<string, Record<string, number>>> {
    try {
        return JSON.parse(localStorage.getItem(CLE_IMPORTANCE) || '{}') || {}
    } catch {
        return {}
    }
}

/** Poids d'un exo de TD : 3 = essentiel, 2 = normal, 1 = détail. */
export function poidsExo(cle: string, td: number, e: number, info: InfoTD | undefined, imp = lireImportance()): number {
    if (info?.importants?.[e]) return 3
    const w = imp[cle]?.[td]?.[e]
    return w && w >= 1 && w <= 3 ? w : 2
}

export type Maitrise = { pct: number; exos: number; essentiels: number; details: number; parModule: boolean }

/** Part maîtrisée des exos des TD notés : compris 100 %, fait 60 %, à revoir 25 %, pondérée par le poids des exos. */
export function maitrise(cle: string, s: SuiviMatiere | undefined): Maitrise | null {
    if (!s) return null
    const imp = lireImportance()
    const p = positionDe(s)
    let tot = 0,
        acquis = 0,
        exos = 0,
        essentiels = 0,
        details = 0
    for (const [tdTxt, info] of Object.entries(s.tds)) {
        const td = Number(tdTxt)
        const n = Math.max(info.total ?? 0, ...Object.keys(info.exos).map(Number), ...Object.keys(info.importants ?? {}).map(Number), p?.td === td ? p.jusqua : 0)
        for (let e = 1; e <= n; e++) {
            const w = poidsExo(cle, td, e, info, imp)
            const etat = info.exos[e]
            tot += w
            acquis += etat ? w * CREDIT[etat] : 0
            exos++
            if (w >= 3) essentiels++
            if (w <= 1) details++
        }
    }
    if (!tot) return null
    return { pct: Math.round((100 * acquis) / tot), exos, essentiels, details, parModule: !!imp[cle] }
}
