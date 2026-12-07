// Bouton du haut : Automatique (comme le téléphone) / Clair / Sombre. Vaut aussi pour les Révisions.
import { useEffect, useRef, useState } from 'react'
import { choisirTheme, ecouterTheme, estSombre, lireTheme, type Theme } from './theme'

const CHOIX: { v: Theme; icone: string; libelle: string; aide: string }[] = [
    { v: 'auto', icone: '🌓', libelle: 'Automatique', aide: 'comme le téléphone' },
    { v: 'clair', icone: '☀️', libelle: 'Clair', aide: 'toujours' },
    { v: 'sombre', icone: '🌙', libelle: 'Sombre', aide: 'toujours' },
]

export default function ChoixTheme() {
    const [theme, setTheme] = useState<Theme>(() => lireTheme())
    const [ouvert, setOuvert] = useState(false)
    const zone = useRef<HTMLDivElement>(null)

    useEffect(() => ecouterTheme(setTheme), [])
    useEffect(() => {
        if (!ouvert) return
        const fermer = (e: PointerEvent) => {
            if (!zone.current?.contains(e.target as Node)) setOuvert(false)
        }
        const echap = (e: KeyboardEvent) => e.key === 'Escape' && setOuvert(false)
        document.addEventListener('pointerdown', fermer)
        document.addEventListener('keydown', echap)
        return () => {
            document.removeEventListener('pointerdown', fermer)
            document.removeEventListener('keydown', echap)
        }
    }, [ouvert])

    const icone = theme === 'auto' ? '🌓' : estSombre(theme) ? '🌙' : '☀️'
    return (
        <div className="theme-zone" ref={zone}>
            <button
                className="notif-cloche"
                onClick={() => setOuvert((o) => !o)}
                aria-label="Mode clair ou sombre"
                aria-expanded={ouvert}
                aria-haspopup="menu"
                title="Mode clair ou sombre"
            >
                {icone}
            </button>
            {ouvert && (
                <div className="theme-menu" role="menu" aria-label="Apparence">
                    <p className="theme-titre">Apparence (app et révisions)</p>
                    {CHOIX.map((c) => (
                        <button
                            key={c.v}
                            role="menuitemradio"
                            aria-checked={theme === c.v}
                            className={theme === c.v ? 'actif' : ''}
                            onClick={() => {
                                choisirTheme(c.v)
                                setTheme(c.v)
                                setOuvert(false)
                            }}
                        >
                            <span aria-hidden="true">{c.icone}</span>
                            <b>{c.libelle}</b>
                            <small>{c.aide}</small>
                            {theme === c.v && <span className="theme-coche" aria-hidden="true">✓</span>}
                        </button>
                    ))}
                </div>
            )}
        </div>
    )
}
