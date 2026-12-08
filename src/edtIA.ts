// L'emploi du temps pour l'assistant (08/12/2026) : quand Daniel pose une question sur ses cours (« combien de TD
// de stats depuis le DS ? », « après les vacances ? »), on joint au contexte la liste datée des cours de la matière
// citée (et un résumé des autres), passés et à venir, pour que l'IA puisse compter et répondre avec les dates.
import { getCoursEntre, type Cours } from './api'
import { cleDuType, codeModule, nomModule } from './coursType'
import { coursSaute } from './jours'

const JOUR = 24 * 3600 * 1000
const LIBELLE: Record<string, string> = { ds: 'DS/éval', cm: 'CM', td: 'TD', tp: 'TP', autonomie: 'Autonomie', autre: 'Autre' }
const ORDRE = ['ds', 'cm', 'td', 'tp', 'autonomie', 'autre']

const sansAccents = (t: string) => t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/** La question parle-t-elle de l'emploi du temps ? */
export function questionEdt(message: string): boolean {
    return /\b(cours|cm|td|tp|ds|contr[oô]les?|[ée]val(uation)?s?|partiels?|examens?|emploi du temps|edt|s[ée]ances?|mati[eè]res?|combien|depuis|jusqu|avant|apr[eè]s|semaine|vacances|prochain|dernier|quand)\b/i.test(message)
}

/** Les matières citées dans la question (par un mot de leur nom ou leur code). */
function matieresCitees(message: string, noms: Map<string, string | null>): Set<string> {
    const m = ` ${sansAccents(message).replace(/[^a-z0-9.]+/g, ' ')} `
    const mots = m.split(' ').filter((w) => w.length >= 3)
    const res = new Set<string>()
    for (const [nom, code] of noms) {
        if (code && m.includes(sansAccents(code))) res.add(nom)
        const mn = sansAccents(nom)
            .split(/[^a-z0-9]+/)
            .filter((w) => w.length >= 4 && !['cours', 'module', 'calculs', 'introduction', 'projet', 'principes'].includes(w))
        if (mn.some((w) => mots.some((x) => x.length >= 4 && (x.startsWith(w.slice(0, 4)) || w.startsWith(x.slice(0, 4)))))) res.add(nom)
        const r = /\br\s?(\d)[.\s]?(\d{2})\b/.exec(m)
        if (r && code && sansAccents(code).replace(/[^a-z0-9]/g, '').startsWith(`r${r[1]}${r[2]}`)) res.add(nom)
    }
    return res
}

const jjmm = (d: Date) => `${String(d.getDate()).padStart(2, '0')}/${String(d.getMonth() + 1).padStart(2, '0')}`
const hh = (d: Date) => `${d.getHours()}h${d.getMinutes() ? String(d.getMinutes()).padStart(2, '0') : ''}`

/** Le bloc de contexte « emploi du temps » (vide si la question n'en parle pas ou si rien n'est chargé). */
export async function contexteEdt(message: string): Promise<string> {
    if (!questionEdt(message)) return ''
    const maintenant = new Date()
    const debut = new Date(maintenant.getTime() - 160 * JOUR)
    const fin = new Date(maintenant.getTime() + 120 * JOUR)
    let cours: Cours[]
    try {
        cours = await getCoursEntre(debut, fin)
    } catch {
        return ''
    }
    if (!cours.length) return ''
    const parMatiere = new Map<string, Cours[]>()
    const codes = new Map<string, string | null>()
    for (const c of cours) {
        const nom = nomModule(c.titre)
        if (!parMatiere.has(nom)) parMatiere.set(nom, [])
        parMatiere.get(nom)!.push(c)
        codes.set(nom, codeModule(c.titre))
    }
    const citees = matieresCitees(message, codes)
    const lignes: string[] = []
    // Détail d'une matière, déjà découpé et compté pour l'IA (elle compte mal toute seule) :
    // chaque type est numéroté (n°1, n°2…) et coupé aux DS ; on donne les totaux « depuis le dernier DS »
    // et « d'ici le prochain DS ».
    const detail = (nom: string, liste: Cours[]) => {
        const tries = liste.filter((c) => !coursSaute(c)).sort((a, b) => a.date_debut.localeCompare(b.date_debut))
        const annules = liste.filter((c) => coursSaute(c))
        const passe = (c: Cours) => new Date(c.date_fin) <= maintenant
        const ds = tries.filter((c) => cleDuType(c.type) === 'ds')
        const dsPasse = ds.filter(passe).at(-1)
        const dsAVenir = ds.find((c) => !passe(c))
        const lignesM: string[] = [`- ${nom}${codes.get(nom) ? ` [${codes.get(nom)}]` : ''}`]
        if (ds.length) lignesM.push(`  DS/évals : ${ds.map((c) => `${jjmm(new Date(c.date_debut))} ${hh(new Date(c.date_debut))}${c.type ? ` (${c.type})` : ''}${passe(c) ? ' passé' : ' à venir'}`).join(', ')}`)
        const resumeDS: string[] = []
        for (const k of ORDRE.filter((x) => x !== 'ds')) {
            const l = tries.filter((c) => cleDuType(c.type) === k)
            if (!l.length) continue
            // segments entre les DS
            const bornes = ds.map((c) => new Date(c.date_debut).getTime())
            const segs: { titre: string; items: string[]; n: number; faits: number }[] = []
            l.forEach((c, idx) => {
                const t = new Date(c.date_debut).getTime()
                const s = bornes.filter((b) => b <= t).length
                const titre = s === 0 ? (ds.length ? `avant le DS du ${jjmm(new Date(bornes[0]))}` : 'tout') : s < bornes.length ? `entre le DS du ${jjmm(new Date(bornes[s - 1]))} et celui du ${jjmm(new Date(bornes[s]))}` : `après le DS du ${jjmm(new Date(bornes[s - 1]))}`
                let seg = segs.at(-1)
                if (!seg || seg.titre !== titre) segs.push((seg = { titre, items: [], n: 0, faits: 0 }))
                seg.items.push(`n°${idx + 1} ${jjmm(new Date(c.date_debut))}${passe(c) ? '✓' : ''}`)
                seg.n++
                if (passe(c)) seg.faits++
            })
            lignesM.push(`  ${LIBELLE[k]} (${l.length} au total, ${l.filter(passe).length} déjà faits) : ${segs.map((g) => `${g.titre} → ${g.n} (${g.faits} faits) : ${g.items.join(', ')}`).join(' | ')}`)
            const depuis = dsPasse ? l.filter((c) => c.date_debut > dsPasse.date_debut && passe(c)).length : null
            const dIci = dsAVenir ? l.filter((c) => !passe(c) && c.date_debut < dsAVenir.date_debut).length : null
            resumeDS.push(`${LIBELLE[k]} : ${depuis !== null ? `${depuis} faits depuis le DS du ${jjmm(new Date(dsPasse!.date_debut))}` : ''}${depuis !== null && dIci !== null ? ', ' : ''}${dIci !== null ? `${dIci} d’ici le DS du ${jjmm(new Date(dsAVenir!.date_debut))}` : ''}`)
        }
        if (resumeDS.some((x) => /\d/.test(x))) lignesM.push(`  Déjà compté : ${resumeDS.join(' ; ')}`)
        if (annules.length) lignesM.push(`  Annulés (ne comptent pas) : ${annules.map((c) => jjmm(new Date(c.date_debut))).join(', ')}`)
        return lignesM.join('\n')
    }
    const resume = (nom: string, liste: Cours[]) => {
        const compte = ORDRE.map((k) => [k, liste.filter((c) => cleDuType(c.type) === k)] as const).filter(([, l]) => l.length)
        const ds = liste.filter((c) => cleDuType(c.type) === 'ds').map((c) => jjmm(new Date(c.date_debut)))
        return `- ${nom} : ${compte.map(([k, l]) => `${l.length} ${LIBELLE[k]} (${l.filter((c) => new Date(c.date_fin) <= maintenant).length} passés)`).join(', ')}${ds.length ? ` · DS le ${ds.join(', ')}` : ''}`
    }
    const noms = [...parMatiere.keys()].sort()
    for (const nom of noms.filter((n) => citees.has(n))) lignes.push(detail(nom, parMatiere.get(nom)!))
    // Sans matière citée : le détail de toutes, si ça tient ; sinon un résumé par matière.
    const autres = noms.filter((n) => !citees.has(n))
    const detailsAutres = autres.map((n) => detail(n, parMatiere.get(n)!))
    if (!citees.size && detailsAutres.join('\n').length < 2600) lignes.push(...detailsAutres)
    else lignes.push(...autres.map((n) => resume(n, parMatiere.get(n)!)))
    let texte = lignes.join('\n')
    if (texte.length > 3600) texte = `${texte.slice(0, 3600)}…`
    return `[Emploi du temps] Aujourd’hui : ${maintenant.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}, ${hh(maintenant)}. Voici l’emploi du temps de Daniel du ${jjmm(debut)} au ${jjmm(fin)} (dates JJ/MM et heure de début ; ✓ = cours déjà passé ; « annulé » = noté comme n’ayant pas lieu). Les cours de chaque type sont numérotés (n°) et regroupés entre les DS, avec les totaux déjà calculés : utilise-les tels quels. Pour une autre période, compte avec les numéros (nombre = dernier n° − premier n° + 1). « faits » = cours déjà passés. Réponds avec le nombre et les dates. Si la période demandée sort de la liste, dis-le.\n${texte}`
}
