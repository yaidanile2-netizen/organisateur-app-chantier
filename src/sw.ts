/// <reference lib="webworker" />
import { precacheAndRoute } from 'workbox-precaching'
import { ecrireCle, lireCle, noterNotif } from './notifs'

declare let self: ServiceWorkerGlobalScope

// Précache généré par vite-plugin-pwa (chantier 1) — inchangé.
precacheAndRoute(self.__WB_MANIFEST)

// Mise à jour automatique (registerType: 'autoUpdate') : sans ces deux lignes,
// une nouvelle version reste « en attente » tant que l'app n'est pas
// entièrement fermée — on l'active tout de suite et elle prend le contrôle
// des pages déjà ouvertes (registerSW.js recharge alors la page).
self.addEventListener('install', () => {
    self.skipWaiting()
})

self.addEventListener('activate', (event: ExtendableEvent) => {
    event.waitUntil(self.clients.claim())
})

// Chantier 7 — notifications : le serveur envoie un push SANS contenu
// (juste pour réveiller le service worker), on va chercher le texte du
// rappel nous-mêmes auprès de n8n avant d'afficher la notification.
const RAPPEL_URL = 'https://n8n-production-bdf5.up.railway.app/webhook/prochain-rappel'

self.addEventListener('push', (event: PushEvent) => {
    event.waitUntil(reposOuRappel())
})

// Chrono de repos (27/11/2026) : le push de fin de repos est vide lui aussi ; on le reconnaît parce que
// l'app a noté l'heure de fin dans IndexedDB et qu'on est autour de cette heure-là.
type Minuteur = { id: string; fin: number; total: number; libelle?: string; notifie?: boolean }
async function reposOuRappel() {
    const m = await lireCle<Minuteur>('minuteur')
    if (m && !m.notifie && Math.abs(Date.now() - m.fin) < 150000) {
        await ecrireCle('minuteur', { ...m, notifie: true })
        const title = '⏱️ Repos terminé'
        const body = 'C’est reparti : série suivante !'
        await self.registration.showNotification(title, {
            body,
            icon: '/icon-192.png',
            badge: '/icon-192.png',
            tag: 'repos',
            requireInteraction: false,
            data: { vue: 'muscu' },
            // vibration (Android) ; sur iPhone c'est la sonnerie des notifications
            vibrate: [300, 120, 300, 120, 500],
        } as NotificationOptions)
        await noterNotif({ date: new Date().toISOString(), titre: title, texte: body })
        const pages = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
        pages.forEach((c) => c.postMessage({ type: 'notif' }))
        return
    }
    if (await afficherSeance()) return
    await afficherRappel()
}

// Enregistrement des cours (09/12/2026) : n8n envoie aussi un push au début, à la pause et à la fin des cours à
// enregistrer. On demande lesquels viennent d'être annoncés (8 dernières minutes) et on n'affiche que ceux pas encore vus.
const SEANCES_URL = 'https://n8n-production-bdf5.up.railway.app/webhook/seances'
type EvSeance = { cle: string; quoi: string; titre: string; genre?: string; lieu?: string; quand?: string; debut?: string }
const nomCours = (t: string) => String(t || '').replace(/^MT-(A-)?[RS]\d+\.[A-Z]+\.\d+-/, '').trim()

async function afficherSeance(): Promise<boolean> {
    let evs: EvSeance[] = []
    try {
        const res = await fetch(SEANCES_URL, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ action: 'rappel' }) })
        if (res.ok) {
            const j = await res.json()
            if (Array.isArray(j)) evs = j as EvSeance[]
        }
    } catch {
        return false
    }
    const vus = (await lireCle<string[]>('seances.vues')) ?? []
    const tous = evs.filter((e) => e && e.cle && !vus.includes(e.cle))
    if (!tous.length) return false
    await ecrireCle('seances.vues', [...vus, ...tous.map((e) => e.cle)].slice(-80))
    // Ce que l'IA a entendu pendant un cours : ajouté tout seul (✅) ou à décider (❓), ouvert dans l'historique 🔔.
    const actions = tous.filter((e) => e.quoi === 'action')
    if (actions.length) {
        const questions = actions.filter((e) => e.genre === 'a_demander')
        const titreA = questions.length ? `❓ D’après ton cours : ${questions.length} chose${questions.length > 1 ? 's' : ''} à décider` : `✅ Ajouté d’après ton cours`
        const corpsA = (questions.length ? questions : actions).map((e) => e.titre).slice(0, 3).join(' · ')
        await self.registration.showNotification(titreA, {
            body: corpsA,
            icon: '/icon-192.png',
            badge: '/icon-192.png',
            tag: 'seance-actions',
            data: { url: '/?notifs=1', ouvrir: 'notifs' },
        } as NotificationOptions)
        await noterNotif({ date: new Date().toISOString(), titre: titreA, texte: corpsA })
    }
    // Rappels à échéance (10/12/2026) : « au plus tard le 12 », relancés jusqu'à ce qu'ils soient cochés.
    for (const e of tous.filter((x) => x.quoi === 'echeance').slice(0, 3)) {
        const lim = e.debut ? new Date(e.debut) : null
        const jour = lim ? lim.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'Europe/Paris' }) : ''
        const hh = lim ? lim.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Paris' }) : ''
        const heure = hh && hh !== '23:59' ? ` avant ${hh.replace(':', 'h')}` : ''
        const n = Number(e.genre)
        const titre =
            e.genre === 'retard' ? `⚠️ En retard : ${e.titre}` : e.genre === 'jour' ? `⏰ Dernier délai aujourd’hui : ${e.titre}` : e.genre === 'veille' ? `⏳ Dernier délai demain : ${e.titre}` : `⏳ ${e.titre}`
        const corps =
            e.genre === 'retard'
                ? `C’était pour ${jour}. Coche-le quand c’est fait, ou change la date.`
                : e.genre === 'jour'
                  ? `À faire aujourd’hui${heure}. Coche-le dès que c’est fait.`
                  : e.genre === 'veille'
                    ? `À faire au plus tard demain${heure} (${jour}).`
                    : `À faire au plus tard ${jour}${n ? ` · encore ${n} jours` : ''}. Un petit bout aujourd’hui ?`
        await self.registration.showNotification(titre, {
            body: corps,
            icon: '/icon-192.png',
            badge: '/icon-192.png',
            tag: `ech-${e.cle.split('|')[1] || e.cle}`,
            data: { url: '/?rappels=1', ouvrir: 'rappels' },
        } as NotificationOptions)
        await noterNotif({ date: new Date().toISOString(), titre, texte: corps })
    }
    const nouveaux = tous.filter((e) => e.quoi !== 'action' && e.quoi !== 'echeance')
    if (!nouveaux.length) {
        const pages = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
        pages.forEach((c) => c.postMessage({ type: 'notif' }))
        return true
    }
    const quoi = [...new Set(nouveaux.map((e) => e.quoi))]
    const fin = nouveaux.find((e) => e.quoi === 'fin')
    const deb = nouveaux.find((e) => e.quoi === 'debut')
    const pause = nouveaux.find((e) => e.quoi === 'coupure')
    const ev = deb || pause || fin || nouveaux[0]
    const nom = nomCours(ev.titre)
    let title: string
    let body: string
    if (fin && deb) {
        title = `✂️ Fin de ${nomCours(fin.titre)}, début de ${nom}`
        body = 'Touche pour envoyer l’enregistrement et en relancer un.'
    } else if (deb) {
        title = `🎙️ ${nom} commence`
        body = `${[deb.genre, deb.lieu].filter(Boolean).join(' · ')} : touche pour lancer l’enregistrement.`
    } else if (pause) {
        title = `⏸️ Pause : ${nom}`
        body = 'Touche pour couper l’enregistrement en deux (limite de taille).'
    } else {
        title = `⏹️ Fin de ${nom}`
        body = 'Touche pour arrêter et envoyer l’enregistrement.'
    }
    const action = { quoi: quoi.join(','), titre: nom, genre: ev.genre, lieu: ev.lieu }
    const p = new URLSearchParams({ enreg: action.quoi, t: nom, g: ev.genre || '', s: ev.lieu || '' })
    await self.registration.showNotification(title, {
        body,
        icon: '/icon-192.png',
        badge: '/icon-192.png',
        tag: 'seance',
        requireInteraction: true,
        data: { url: `/?${p.toString()}`, action },
    } as NotificationOptions)
    await noterNotif({ date: new Date().toISOString(), titre: title, texte: body })
    const pages = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    pages.forEach((c) => c.postMessage({ type: 'notif' }))
    return true
}

async function afficherRappel() {
    let title = 'Organisateur'
    let body = "Tu as quelque chose de prévu — ouvre l'app pour voir."

  try {
        const res = await fetch(RAPPEL_URL)
        if (res.ok) {
                const data = await res.json()
                if (data && typeof data.titre === 'string' && data.titre) title = data.titre
                if (data && typeof data.texte === 'string' && data.texte) body = data.texte
        }
  } catch {
        // Pas de réseau ou n8n indisponible : on garde le message par défaut
      // plutôt que de ne rien afficher du tout.
  }

  await self.registration.showNotification(title, {
        body,
        icon: '/icon-192.png',
        badge: '/icon-192.png',
  })
  // Historique (bouton 🔔 de l'app) ; prévient aussi les pages ouvertes.
  await noterNotif({ date: new Date().toISOString(), titre: title, texte: body })
  const pages = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
  pages.forEach((c) => c.postMessage({ type: 'notif' }))
}

self.addEventListener('notificationclick', (event: NotificationEvent) => {
    event.notification.close()
    const data = (event.notification.data || {}) as { url?: string; action?: unknown; ouvrir?: string }
    event.waitUntil(
          (async () => {
                  const clientList = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
                  for (const client of clientList) {
                            if ('focus' in client) {
                                        // Enregistrement d'un cours : l'app ouverte affiche la fenêtre sans recharger.
                                        if (data.action) client.postMessage({ type: 'enreg', action: data.action })
                                        if (data.ouvrir === 'notifs') client.postMessage({ type: 'ouvrir-notifs' })
                                        if (data.ouvrir === 'rappels') client.postMessage({ type: 'ouvrir-rappels' })
                                        await (client as WindowClient).focus()
                                        return
                            }
                  }
                  if (self.clients.openWindow) {
                            await self.clients.openWindow(data.url || '/')
                  }
          })(),
        )
})
