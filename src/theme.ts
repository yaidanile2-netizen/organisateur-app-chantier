// Mode sombre au choix (07/12/2026, demande de Daniel) : « Automatique » suit le téléphone (comme avant),
// « Clair » et « Sombre » le forcent. Les styles de l'app sont écrits avec @media (prefers-color-scheme: dark) :
// au lieu de tout réécrire, on allume ou on éteint ces blocs (règle média passée à « all » ou « not all »).
// La partie Révisions (cadre /cours) reçoit le même choix (window.Cours.theme).
export type Theme = 'auto' | 'clair' | 'sombre'

const CLE = 'app.theme'
const EVT = 'organisateur:theme'
const originaux = new WeakMap<CSSMediaRule, string>()
const systeme = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null

export function lireTheme(): Theme {
    try {
        const t = localStorage.getItem(CLE)
        return t === 'clair' || t === 'sombre' ? t : 'auto'
    } catch {
        return 'auto'
    }
}

/** Le thème réellement affiché (auto → celui du téléphone). */
export const estSombre = (t: Theme = lireTheme()) => t === 'sombre' || (t === 'auto' && !!systeme?.matches)

function regles(liste: CSSRuleList, t: Theme) {
    for (const r of Array.from(liste)) {
        if (r instanceof CSSMediaRule) {
            const avant = originaux.get(r) ?? r.media.mediaText
            if (/prefers-color-scheme/.test(avant)) {
                originaux.set(r, avant)
                const sombreVoulu = /prefers-color-scheme:\s*dark/.test(avant)
                const voulu = t === 'auto' ? avant : (t === 'sombre') === sombreVoulu ? 'all' : 'not all'
                if (r.media.mediaText !== voulu) r.media.mediaText = voulu
            }
            regles(r.cssRules, t)
        } else if ('cssRules' in r && (r as CSSGroupingRule).cssRules) {
            regles((r as CSSGroupingRule).cssRules, t)
        }
    }
}

export function appliquerTheme(t: Theme = lireTheme()) {
    for (const f of Array.from(document.styleSheets)) {
        try {
            regles(f.cssRules, t)
        } catch {
            // feuille d'un autre site (polices) : pas de mode sombre dedans
        }
    }
    const sombre = estSombre(t)
    document.documentElement.dataset.theme = sombre ? 'sombre' : 'clair'
    document.documentElement.style.colorScheme = t === 'auto' ? '' : sombre ? 'dark' : 'light'
    const meta = document.querySelector('meta[name="theme-color"]')
    meta?.setAttribute('content', sombre ? '#0b0b0f' : '#4f46e5')
}

export function choisirTheme(t: Theme) {
    try {
        localStorage.setItem(CLE, t)
    } catch {
        // stockage indisponible : le choix vaut pour cette ouverture
    }
    appliquerTheme(t)
    window.dispatchEvent(new CustomEvent(EVT, { detail: t }))
}

export function ecouterTheme(f: (t: Theme) => void) {
    const h = (e: Event) => f((e as CustomEvent<Theme>).detail)
    window.addEventListener(EVT, h)
    return () => window.removeEventListener(EVT, h)
}

/** À appeler une fois au démarrage : applique le choix, et le réapplique si une feuille de style arrive plus tard. */
export function demarrerTheme() {
    appliquerTheme()
    new MutationObserver((ms) => {
        if (ms.some((m) => Array.from(m.addedNodes).some((n) => n instanceof HTMLStyleElement || n instanceof HTMLLinkElement))) {
            appliquerTheme()
            document.querySelectorAll('link[rel="stylesheet"]').forEach((l) => l.addEventListener('load', () => appliquerTheme(), { once: true }))
        }
    }).observe(document.head, { childList: true })
    window.addEventListener('load', () => appliquerTheme(), { once: true })
    systeme?.addEventListener?.('change', () => {
        if (lireTheme() === 'auto') {
            appliquerTheme('auto')
            window.dispatchEvent(new CustomEvent(EVT, { detail: 'auto' }))
        }
    })
    // Choix fait dans un autre onglet
    window.addEventListener('storage', (e) => {
        if (e.key === CLE) {
            appliquerTheme()
            window.dispatchEvent(new CustomEvent(EVT, { detail: lireTheme() }))
        }
    })
}
